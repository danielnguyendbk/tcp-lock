# Kiến trúc theo DOCX ngày 17/12/2026

```mermaid
flowchart TD
    K[Keypad và LCD] <--> E[ESP32 quyết định cục bộ]
    E <--> N[(NVS user PIN verifier policy revision)]
    E <--> F[AS608 template]
    E --> A[Servo buzzer]
    R[Reed và Exit] --> E
    E <-->|MQTT TLS khi ghép nối| M[Mosquitto ACL theo device]
    S[Python Simulator] <-->|Cùng hợp đồng| M
    M <--> B[FastAPI Admin auth]
    B <--> P[(PostgreSQL snapshot và journal)]
    W[React responsive] <-->|HTTPS và WebSocket| B
```

Entry point backend là `app.main:app`, firmware là `integrated/main/local_app.cpp`, simulator là `tcp_lock_sim.device.Simulator`. Chức năng cục bộ khởi chạy trước provisioning mạng. Cấu hình mạng chỉ được nhận khi Admin mở ghép nối tại khóa. Template, salt và verifier không đồng bộ.

Migration 0010 thêm snapshot xác nhận vào devices, command có action/revision và bảng edge_events với khóa duy nhất theo device/event ID và device/sequence. Migration 0011 lưu metadata không bí mật của yêu cầu để phát hiện dùng lại command ID khác nội dung. Schema cũ được giữ để bảo toàn lịch sử. Entry point production chỉ đăng ký API đọc, auth, realtime và lệnh local có xác thực. Mã cấp quyền/lịch và hợp đồng runtime cũ đã được gỡ sau rà soát cuối.

Đổi PIN yêu cầu HTTPS phía web và TLS phía broker. Backend chỉ giữ PIN trong RAM của request/publish. Giá trị bí mật không nằm trong DeviceCommand hoặc audit. Proxy phải chỉ tin header forwarded từ loopback hoặc reverse proxy đã cấu hình tin cậy.

Chi tiết đồng bộ tại MQTT_CONTRACT.md. Cơ cấu thoát khẩn độc lập phần mềm/nguồn vẫn cần nghiệm thu trên phần cứng thực tế.
