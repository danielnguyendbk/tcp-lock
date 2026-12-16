# Hướng dẫn Triển khai AIoT Edge (Localhost, LAN & Tunnel)

## 1. Nguyên tắc Bảo mật Triển khai

1. **Tách biệt port nội bộ và port phục vụ người dùng:** PostgreSQL (`55432`) và Mosquitto (`18884`) trong `tcp-lock-Infra/compose.yaml` luôn gắn cố định trên `127.0.0.1`. Tuyệt đối không mở cổng Database, MQTT nội bộ hoặc thư mục `output/ai-evidence/` ra Internet công cộng.
2. **Bảo vệ toàn bộ `/api/ai/*`:** Mọi endpoint đọc trạng thái, preview JPEG `/api/ai/preview.jpg`, xem bằng chứng `/api/ai/evidence/{filename}` và cấu hình `/api/ai/config` đều yêu cầu cookie phiên quản trị viên hợp lệ và header CSRF `X-TCP-Lock-Request: web` cho thao tác ghi.
3. **Biến môi trường tắt AI mặc định:** `.env.example` đặt `AI_ENABLED=false` để hệ thống chạy IoT thuần không tốn RAM/CPU AI nếu không bật.

## 2. Chế độ 1: Localhost (Mặc định khi phát triển)

```powershell
.\start-aiot-demo.ps1 -EnableAI -CameraSource video_file
```

- FastAPI chạy trên `http://127.0.0.1:18080`
- Vite Frontend proxy `/api` & `/api/ws` tại `http://127.0.0.1:5174`

## 3. Chế độ 2: Mạng LAN nội bộ (Truy cập từ điện thoại/laptop cùng Wi-Fi)

```powershell
.\start-aiot-demo.ps1 -EnableAI -CameraSource video_file -Lan
```

- FastAPI và Vite lắng nghe trên `0.0.0.0:18080` và `0.0.0.0:5174`.
- Mở trang Web bằng địa chỉ IP LAN của laptop (ví dụ `http://192.168.1.50:5174/ai`).
- Khi dùng trên mạng LAN thực tế cần đảm bảo mật khẩu quản trị mạnh trong `.env` và kiểm soát firewall Windows chỉ cho phép subnet nội bộ truy cập cổng `5174` (Frontend proxy chuyển tiếp an toàn tới `127.0.0.1:18080` nội bộ máy chủ).

## 4. Chế độ 3: HTTPS Tunnel tùy chọn (Demo từ xa qua Internet)

Không mở port router (port forwarding) cho Database/MQTT. Nếu cần demo giao diện Web qua HTTPS tạm thời bằng Cloudflare Tunnel (`cloudflared`):

```powershell
.\start-aiot-demo.ps1 -EnableAI -NoBrowser -Tunnel
# Sau đó chạy riêng tiến trình tunnel tới đúng cổng Frontend đã proxy:
cloudflared tunnel --url http://127.0.0.1:5174
```

- Chỉ tunnel duy nhất HTTP frontend (`5174`), mọi API đều đi qua lớp xác thực session FastAPI.
- Dừng `cloudflared` ngay sau khi kết thúc phiên demo.

