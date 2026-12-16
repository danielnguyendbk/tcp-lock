# Hướng dẫn Tích hợp ESP32-CAM Vật lý (Phase 7 · Trạng thái DEFERRED)

> **Trạng thái hiện tại:** Phase 7 (kết nối phần cứng ESP32-CAM thật) **tạm hoãn theo yêu cầu dự án** (`SIMULATION-ONLY MODE`). Firmware khóa cửa `tcp-lock-Firmware/` và sơ đồ chân GPIO (`ESP32 DevKit V1 + AS608 + LCD 1602 I²C + MG90S + Keypad 4×4 + MC-38`) **không bị chỉnh sửa** khi tích hợp camera.

## 1. Kiến trúc Giao tiếp Đã Chuẩn bị Sẵn

Adapter camera cho ESP32-CAM đã được lập trình và đóng gói sẵn tại [esp32_cam.py](../tcp-lock-AI/src/tcp_lock_ai/camera/esp32_cam.py) (`Esp32CamCamera`, `source_type = "LIVE_CAMERA"`).

Nguyên tắc tách rời (Decoupled Edge AI):
- **ESP32 DevKit V1 (Khóa cửa):** giữ nguyên kết nối Wi-Fi + MQTT 5 tới EMQX/Mosquitto; chỉ xử lý AS608, Keypad 4×4, MC-38, LCD, Servo và offline NVS cache/queue.
- **ESP32-CAM (Nút camera độc lập):** chạy riêng trên nguồn 5V ổn định, cấp luồng ảnh HTTP JPEG snapshot (`http://<ip-esp32-cam>/capture`) hoặc MJPEG stream (`http://<ip-esp32-cam>:81/stream`).
- **Laptop/Edge Server (Backend + AI Worker):** lấy khung hình từ `Esp32CamCamera`, thực thi YuNet/SFace/YOLOX trên CPU, đồng bộ kết quả với `PolicyService` trước khi Backend gửi quyết định mở khóa qua MQTT xuống ESP32 DevKit V1.

## 2. Cấu hình Nạp ESP32-CAM Chuẩn bị cho Phase 7

1. Nạp firmware `CameraWebServer` (AI-Thinker ESP32-CAM) giữ độ phân giải **VGA (`640×480`)** hoặc **QVGA (`320×240`)** để giảm băng thông Wi-Fi và độ trễ giải mã JPEG.
2. Cấp nguồn riêng **5V ≥ 1A** cho ESP32-CAM (không lấy nguồn từ chân 3.3V của ESP32 DevKit V1 để tránh sụt áp gây brownout reset).
3. Gắn địa chỉ cố định (DHCP Reservation trên router) cho ESP32-CAM, ví dụ `http://192.168.1.120/capture` (ưu tiên HTTP snapshot polling có kiểm soát nhịp 2–10 FPS hoặc `:81/stream`).

## 3. Chuyển từ Mô phỏng sang ESP32-CAM mà Không Sửa Code Nghiệp vụ

Chỉ cần đổi cấu hình trên Web App (`/ai` → **Điều khiển mô phỏng**) hoặc biến môi trường khi khởi động:

```powershell
.\start-aiot-demo.ps1 -EnableAI -CameraSource esp32_cam -CameraUrl "http://192.168.1.120/capture"
```

Hoặc gọi API `PUT /api/ai/config`:
```json
{
  "aiEnabled": true,
  "sourceMode": "esp32_cam",
  "sourceUri": "http://192.168.1.120/capture",
  "faceVerificationMode": "FINGERPRINT_AND_FACE"
}
```

`Esp32CamCamera` đã tích hợp sẵn timeout (`2.5s`), backoff kết nối lại (`2.0s`), thread-safe `RLock` và chuyển worker sang trạng thái `CAMERA_OFFLINE` (fail-closed với xác thực khuôn mặt 1:1) nếu ESP32-CAM mất nguồn hoặc mất Wi-Fi.

