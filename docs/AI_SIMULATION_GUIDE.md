# Hướng dẫn Mô phỏng AI (Simulation Mode)

> **Lưu ý quan trọng:** Giai đoạn hiện tại vận hành ở **chế độ mô phỏng (`VIDEO_SIMULATION` & `SYNTHETIC_SIMULATION`)** nhằm kiểm thử hoàn chỉnh quy trình AIoT mà **chưa cần gắn webcam hoặc ESP32-CAM vật lý**. Kết quả phân tích trên video/ảnh được chạy bằng mô hình ONNX thật trên CPU; kết quả tiêm sự kiện kịch bản được gắn nhãn tách biệt là `SYNTHETIC_SIMULATION`.

## 1. Tải tài nguyên mô hình & video kiểm thử

Các tệp nhị phân `.onnx` và video không đưa vào Git. Tải bản chính thức từ OpenCV Zoo bằng script đã chuẩn hóa checksum:

```powershell
.\tcp-lock-Backend\.venv\Scripts\python.exe tcp-lock-AI\scripts\fetch_assets.py
```

Tệp nhận được trong `tcp-lock-AI/models/` và `tcp-lock-AI/assets/`:
- `face_detection_yunet_2023mar.onnx`, `face_recognition_sface_2021dec.onnx`, `object_detection_yolox_2022nov.onnx`
- Video hành lang `vtest.avi` (`768x576`, `10.0 fps`, `795 frames`) và ảnh chân dung mẫu `lena.jpg`, `messi5.jpg`, `sface_demo.jpg`.

## 2. Khởi động nhanh Stack AIoT mô phỏng

```powershell
# Khởi động Postgres, Mosquitto, Backend (mặc định AI_ENABLED=false) & Frontend:
.\start-aiot-demo.ps1

# Hoặc bật AI ngay từ khi khởi động với nguồn video_file:
.\start-aiot-demo.ps1 -EnableAI -CameraSource video_file
```

Truy cập `http://127.0.0.1:5174/ai` sau khi đăng nhập tài khoản quản trị.

## 3. Các kịch bản kiểm thử trên giao diện `/ai`

1. **Giám sát Camera (`VIDEO_SIMULATION`):**
   - Trong tab **Điều khiển mô phỏng**, bật `AI_ENABLED = true`, chọn `sourceMode = video_file`, lưu cấu hình.
   - Chuyển sang tab **Giám sát Camera** để xem luồng hình ảnh JPEG `/api/ai/preview.jpg` vẽ khung nhận diện người thật từ YOLOX, vạch ảo, Track ID và số người theo thời gian thực.
   - Nhấn **Ngắt Camera** để xác nhận trạng thái chuyển ngay sang `CAMERA_OFFLINE` (và chính sách 1:1 từ chối fail-closed nếu đang bật xác thực khuôn mặt).
2. **Đăng ký & Đối chiếu Khuôn mặt 1:1:**
   - Mở tab **Khuôn mặt (1:1)**, chọn người dùng đang hoạt động và ảnh mẫu (`lena.jpg`), nhấn **Đăng ký khuôn mặt**.
   - Kiểm tra **Kiểm tra 1:1** với cùng ảnh mẫu (`FACE_MATCHED`) và thử đổi sang ảnh khác (`messi5.jpg` → `FACE_MISMATCHED`).
3. **Kịch bản Tailgating & Loitering (`SYNTHETIC_SIMULATION`):**
   - Chuyển `sourceMode = synthetic_events`, lưu cấu hình.
   - Nhấn **Mở phiên (1 người)** rồi **Bơm Tailgating (2 người)** hoặc **Bơm Loitering (18s)**.
   - Kiểm tra tab **Sự kiện AI** (`sourceType = SYNTHETIC_SIMULATION`) và trang **Cảnh báo** (`/alerts`) xuất hiện cảnh báo tương ứng kèm tăng điểm Risk Engine.

## 4. Chạy bộ test tự động AI

```powershell
# Unit & pipeline test module AI (9 test):
.\tcp-lock-Backend\.venv\Scripts\python.exe -m pytest tcp-lock-AI/tests -q

# Integration test toàn Backend + PostgreSQL + AI + MQTT + Simulator:
.\tcp-lock-Infra\scripts\test-m4.ps1

# Chrome E2E trên chế độ Sandbox M1 và chế độ API PostgreSQL:
.\tcp-lock-Infra\scripts\test-m2.ps1
```

