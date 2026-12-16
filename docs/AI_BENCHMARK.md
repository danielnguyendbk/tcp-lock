# Đánh giá Hiệu năng AI Edge (Baseline vs Optimized)

Tất cả số liệu trong tài liệu này được đo thực tế trên CPU máy chủ phát triển (Windows 11, CPU laptop đa nhân) bằng script chuẩn hóa [benchmark.py](../tcp-lock-AI/src/tcp_lock_ai/benchmark.py) (`.\tcp-lock-Backend\.venv\Scripts\python.exe -m tcp_lock_ai.benchmark`) với tập video hành lang OpenCV chính thức (`vtest.avi`, 768×576 @ 10 FPS) và ảnh chân dung mẫu (`lena.jpg`, `messi5.jpg`, `sface_demo.jpg`). Không có số liệu tự bịa hoặc nội suy.

Kết quả thô được lưu tại [benchmark_results.json](../tcp-lock-AI/benchmark_results.json).

## 1. So sánh Mô hình & Runtime Phát hiện Người (50 frame đầu `vtest.avi`)

| Mô hình / Runtime | Kích thước | Cold start | Latency TB | P50 | P95 | FPS hiệu dụng | Số người TB/frame | Delta RAM | CPU tiến trình |
|---|---|---|---|---|---|---|---|---|---|
| **YOLOX-FP32 (`onnxruntime`, 4 luồng, tắt spin-wait)** | **34.2 MB** | 844.6 ms | 265.73 ms | 266.97 ms | 403.99 ms | **3.75 FPS** | **4.32** | +124.5 MB (Peak 234.6 MB) | 303.8% |
| YOLOX-FP32 (`opencv_dnn`) | 34.2 MB | 699.5 ms | 675.64 ms | 576.00 ms | 1616.14 ms | 1.48 FPS | 4.32 | 0.0 MB* | 286.5% |
| YOLOX-INT8BQ (`opencv_dnn`) | 9.29 MB | 650.6 ms | 327.45 ms | 307.73 ms | 476.04 ms | 3.04 FPS | 4.34 | 0.0 MB* | 391.0% |
| MPPersonDet-224 (`opencv_dnn`) | 11.43 MB | 147.6 ms | 42.65 ms | 37.27 ms | 78.79 ms | 23.01 FPS | **0.42** | 0.0 MB* | 210.7% |

\* *Ghi chú đo lường:* các mô hình chạy nối tiếp trong cùng tiến trình benchmark nên delta RAM phản ánh phần tăng thêm so với `YOLOX-FP32` đã nạp trước đó. Khi chạy độc lập ở chế độ Baseline, RSS đỉnh đo riêng là `185.9 MB`.

**Kết luận chọn mô hình:**
- Chọn **YOLOX-FP32 + ONNX Runtime CPU (`intra_op=4`, `allow_spinning=0`)** vì phát hiện đa người tin cậy (`4.32` người/frame, tương đương YOLOX Full FP32), nhanh hơn `opencv_dnn` ~2.5× (latency 265.7 ms so với 675.6 ms trong cùng điều kiện đo) và tránh được lỗi `DequantizeLinear block_size != 0` khi chạy `YOLOX-INT8BQ` trên ORT 1.32.
- `MPPersonDet-224` rất nhanh (`23 FPS`) nhưng tỷ lệ sót cao trên cảnh hành lang nhiều người ở khoảng cách trung/xa (`0.42` vs `4.32` người/frame), không đáp ứng tốt bài toán Tailgating/Loitering.

## 2. Baseline (Continuous Inference) vs Optimized (Event-Driven Edge Pipeline · 80 frame)

| Chỉ số | Baseline (Chạy liên tục mọi frame) | Optimized (ROI + Motion Gate + Adaptive FPS 2→10Hz + Latest Buffer) | Ghi chú |
|---|---|---|---|
| Tổng số frame đầu vào | 80 | 80 | Video `vtest.avi` resized 640×480 |
| Số lần chạy YOLOX inference | 80 | **30** | Bỏ qua **62.5%** lượt suy luận ngay cả trên video đông người |
| Inference Skip Rate | 0.0% | **62.5%** | Tăng cao hơn nữa khi cửa vắng người (`IDLE`) |
| Latency inference TB / P50 | 488.71 ms / 451.00 ms | **406.67 ms / 322.04 ms** | Giảm tải contention nhờ tắt ORT `allow_spinning` |
| Stream FPS thực tế | 2.01 FPS | **2.38 FPS** | Không tích tụ hàng đợi trễ (`dropped_frames = 0` ở cadence 10Hz) |
| Tổng CPU time tiến trình | 73.516 s | **63.219 s** | Giảm ~14% CPU ngay trên video có người liên tục |
| RAM đỉnh tiến trình (Peak RSS) | 185.9 MB | **188.8 MB** | Sai khác +2.9 MB nhờ giải phóng tensor & buffer kích thước 1 |

> *Ghi chú môi trường đo:* Lượt đo này chạy trên laptop đồng thời khi tác vụ biên dịch frontend nền đang hoạt động, do đó latency tuyệt đối của YOLOX cao hơn so với lúc CPU nhàn rỗi hoàn toàn (~169–188 ms/frame khi chạy riêng lẻ). Quan trọng nhất, việc cấu hình `session.intra_op.allow_spinning = 0` và `session.inter_op.allow_spinning = 0` trên ONNX Runtime là yếu tố quyết định để triệt tiêu tình trạng các luồng ORT tự spin 100% CPU giữa các frame bị Motion Gate/Adaptive FPS bỏ qua.

## 3. Đánh giá Xác minh Khuôn mặt 1:1 (YuNet + SFace FP32 CPU)

- Kích thước mô hình: `face_detection_yunet_2023mar.onnx` (`0.22 MB`) + `face_recognition_sface_2021dec.onnx` (`36.90 MB`).
- Mô hình `face_recognition_sface_2021dec_int8bq.onnx` (`10.17 MB`) bị loại ở Phase 2 vì OpenCV 5.1 `FaceRecognizerSF` báo lỗi đồ thị `setMainGraphInput (ninputs == 1)`.
- Kết quả trên tập cặp thử chuẩn hóa (`face_threshold = 0.40`):
  - **4/4 cặp cùng người** (biến đổi độ sáng/mờ nhẹ): Chấp nhận **4/4** (**FRR = 0.0**).
  - **4/4 cặp khác người**: Chấp nhận giả **0/4** (**FAR = 0.0**).
  - **Độ trễ trung bình 1 lượt đối chiếu (detect + align + embed + cosine):** **`25.46 ms`**.

