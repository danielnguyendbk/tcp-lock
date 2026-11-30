# Python Simulator · M4

Thiết bị ảo Python giao tiếp qua Mosquitto. Cửa và chốt thay đổi độc lập. Buzzer được biểu diễn bằng log và bộ đếm. Simulator dùng ID vị trí mẫu để kiểm tra luồng enrollment, quét và quyết định.

## Chạy cùng web

Khởi động broker và FastAPI theo [Backend README](../tcp-lock-Backend/README.md). Từ root workspace, mở PowerShell thứ hai.

```powershell
. .\tcp-lock-Infra\scripts\mqtt-env.ps1
$env:PYTHONPATH = Join-Path $TcpLockRoot 'tcp-lock-Simulator/src'
Set-Location tcp-lock-Simulator
..\tcp-lock-Backend\.venv\Scripts\python.exe -m tcp_lock_sim
```

Có thể dùng venv riêng đã cài `requirements.lock`. Thêm `--daemon` để chạy nền, hoặc `--db <path>` để chọn file SQLite. Mỗi tiến trình mô phỏng tương ứng một thiết bị MQTT. Nếu SIM-001 đang chạy ở terminal khác, dừng tiến trình đó trước khi mở REPL cho cùng thiết bị.

- `status` xem phiên, cửa, chốt, phiên bản cache, số log chờ và kết quả quét gần nhất.
- Tạo người dùng trên web, đăng ký slot ở trang **Vân tay**, cấp quyền và đặt lịch. Gõ `scan 12` nếu đã đăng ký slot 12 hoặc `scan unknown` để thử vân tay lạ.
- `open` và `close` điều khiển cảm biến mẫu. Chốt tự khóa lại 5 giây sau khi mở.
- `offline` ngắt MQTT. Sau ngưỡng heartbeat, web hiển thị dữ liệu cũ. Khi cache và đồng hồ còn hợp lệ, quét ngoại tuyến ghi log vào SQLite. `online` nối lại và gửi hàng đợi.
- `enroll fail` / `enroll ok` chọn kết quả enrollment. `ack drop` / `ack ok` thử lệnh không có ACK và khôi phục xử lý bình thường.
- `quit` đóng phiên. Test M4 sử dụng SIM-TEST, broker riêng và SQLite tạm.

Chạy `tcp-lock-Infra/scripts/test-m4.ps1` bằng PowerShell từ root sau khi đã bật Mosquitto test và PostgreSQL test.
