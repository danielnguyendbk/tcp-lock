# Kiến trúc AIoT Edge Intelligence (TCP-Lock)

## 1. Mục tiêu và nguyên tắc thiết kế

Module AI trong `tcp-lock-AI/` mở rộng hệ thống kiểm soát ra vào IoT hiện tại theo kiến trúc **Event-driven Edge Computing** trên CPU máy chủ/laptop (`AI_ENABLED=false` mặc định):

- **Tương thích ngược tuyệt đối:** Khi `AI_ENABLED=false`, FastAPI không khởi chạy `EdgeAIWorker`, không nạp mô hình ONNX và mọi luồng vân tay/PIN/MQTT/auto-lock hoạt động nguyên trạng như M1–M6.
- **Không phá vỡ phần cứng/firmware hiện tại:** `tcp-lock-Firmware/` và sơ đồ GPIO khóa cửa không đổi. ESP32 tiếp tục gửi `access/request` (slot vân tay hoặc HMAC PIN digest) và nhận `access/decision` qua MQTT 5; xác minh khuôn mặt 1:1 và phân tích luồng video thực thi ở máy chủ Edge gần cửa.
- **Fail-closed với sinh trắc học, không khóa cưỡng bức servo bởi phân tích đám đông:**
  - Nếu cửa cấu hình `FINGERPRINT_AND_FACE` (hoặc `ADAPTIVE_FACE_REQUIRED` khi cửa ở chế độ `ELEVATED`) mà dịch vụ AI hoặc camera ngoại tuyến (`CAMERA_OFFLINE`, `AI_UNAVAILABLE`), `PolicyService.access()` trả `DENIED`.
  - Phát hiện `LOITERING_SUSPECTED` hoặc `TAILGATING_SUSPECTED` chỉ kích hoạt cảnh báo, nâng điểm rủi ro trong Risk Engine và lưu ảnh bằng chứng (nếu bật `evidence_enabled`); AI **không** đóng chốt cửa cưỡng bức khi người dùng đã đi qua cửa để đảm bảo thoát hiểm an toàn.
- **Quyền riêng tư dữ liệu sinh trắc học:** Không lưu ảnh khuôn mặt gốc vào bảng `face_templates` — chỉ lưu vector embedding 128 chiều chuẩn hóa L2 từ SFace (`FLOAT32` 512 byte/mẫu). Ảnh sự kiện bất thường được ghi cục bộ trong `output/ai-evidence/` khi bật cờ và chặn path traversal ở endpoint `/api/ai/evidence/{filename}`.

## 2. Lựa chọn mô hình & Runtime CPU

| Tác vụ | Mô hình & Định dạng | Kích thước | Runtime được chọn | Lý do lựa chọn |
|---|---|---|---|---|
| Face Detection + Landmarks (5 điểm) | `face_detection_yunet_2023mar.onnx` | 0.22 MB | OpenCV `FaceDetectorYN` (`cv2.dnn`) | Rất nhẹ, phát hiện mặt cùng 5 điểm mốc chuẩn để căn chỉnh SFace |
| Face Recognition (1:1 Embedding) | `face_recognition_sface_2021dec.onnx` | 36.90 MB | OpenCV `FaceRecognizerSF` (`cv2.dnn`) | API căn chỉnh + trích vector 128D + Cosine similarity ổn định trên OpenCV 5.1; bản `int8bq` bị loại do lỗi `setMainGraphInput` trên OpenCV 5.1 |
| Person Detection | `object_detection_yolox_2022nov.onnx` | 34.20 MB | ONNX Runtime CPU (`onnxruntime`, `intra_op=4`, `allow_spinning=0`) | Phát hiện đa người ổn định (`4.32 người/frame` trên `vtest.avi`), nhanh và ít CPU hơn `opencv_dnn`; bản `MPPersonDet-224` chỉ đạt `0.42 người/frame` |
| Multi-Object Tracking | `ByteStyleTracker` (`tcp_lock_ai.tracking.tracker`) | Rule/IoU + Kalmansimplified | Python/NumPy | Ghép nối hai pha (high-conf + low-conf), dự đoán vận tốc, phát hiện ROI và cắt vạch ảo có trễ chống rung |

## 3. Luồng xử lý Event-Driven & Trạng thái Worker

```
CameraSource (VideoFile / ImageSeq / Synthetic / Webcam / Esp32Cam)
   │  _capture_loop() (thread-safe RLock)
   ▼
LatestFrameBuffer (max_size=1 -> bỏ frame cũ, chống trễ tích tụ)
   │  _inference_loop() + _step_once_locked()
   ├─► IDLE (idle_fps = 2 Hz): MotionGate (SAI khác khung trong ROI) + Keyframe định kỳ
   │       └─ Không có chuyển động -> bỏ qua YOLOX inference
   ├─► PERSON_PRESENT / ALERT_ACTIVE (active_fps = 10 Hz)
   ├─► AUTHENTICATING / ENROLLING -> chạy FacePipeline (YuNet + alignCrop + SFace)
   └─► ACCESS_ACTIVE (khi AccessSession mở sau mở khóa hợp lệ) -> TailgatingMonitor
           │
           ▼
    AIManager -> PostgreSQL (ai_events, inference_metrics, access_sessions)
              -> Risk Engine & SecurityAlert (PolicyService)
              -> WebSocket /api/ws & FastAPI /api/ai/*
```

## 4. Lược đồ Cơ sở dữ liệu (`alembic 0008`)

Migration [0008_aiot_edge_intelligence.py](../tcp-lock-Backend/alembic/versions/0008_aiot_edge_intelligence.py) tạo 8 bảng trong PostgreSQL:
- `cameras`, `ai_configurations` (liên kết `doors.id`)
- `face_templates` (duy nhất theo `(door_id, user_id, sample_index)`), `face_enrollment_sessions`, `face_verification_attempts`
- `access_sessions` (gắn `access_request_id` và đếm `expected_entries` / `actual_entries` / `actual_exits`)
- `ai_events` (`source_type` phân biệt `VIDEO_SIMULATION`, `SYNTHETIC_SIMULATION`, `LIVE_CAMERA`)
- `inference_metrics` (lưu lịch sử CPU%, RAM MB, FPS, latency, dropped frames)

