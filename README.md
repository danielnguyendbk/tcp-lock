# TCP Lock

Web App tiếng Việt quản lý truy cập cửa. M1 cung cấp bản mô phỏng trong trình duyệt. M2 kết nối web với FastAPI và PostgreSQL. M3 thêm quyết định truy cập, quyền tạm thời, xác nhận hai người, phong tỏa và cảnh báo. M4 kết nối thiết bị ảo Python qua MQTT và cập nhật web qua WebSocket. M5 thêm firmware ESP32 và sơ đồ Wokwi cho cảm biến, servo và buzzer. Xem phạm vi kiểm chứng trong [PROGRESS.md](docs/PROGRESS.md).

## Chạy chế độ API trên Windows

Làm theo hướng dẫn khởi tạo PostgreSQL, migration và tài khoản trong [Backend README](tcp-lock-Backend/README.md). Sau khi FastAPI chạy ở cổng 18080, mở terminal thứ hai.

```powershell
cd tcp-lock-Frontend
npm.cmd ci
npm.cmd run dev:api -- --port 5174
```

Mở [http://127.0.0.1:5174](http://127.0.0.1:5174/) và đăng nhập bằng tài khoản quản trị đã tạo. Chế độ này lưu người dùng, quyền, lịch, chính sách và kiểm toán vào PostgreSQL. Mở **Bảo mật** để đổi chế độ hoặc bật xác nhận hai người. **Quyền tạm thời** yêu cầu người dùng có ID vân tay liên kết với thiết bị. Khi chạy [Python Simulator](tcp-lock-Simulator/README.md), dashboard hiển thị heartbeat, cảm biến, chốt và ACK qua MQTT. Mở **Vân tay** để gán ID vị trí mẫu, sau đó thử quét từ console simulator.

## Chạy hồ sơ Wokwi trên Windows

[Hướng dẫn firmware](tcp-lock-Firmware/README.md) có lệnh build ESP32 và khởi động Mosquitto, PostgreSQL, FastAPI và [dashboard Wokwi local](http://127.0.0.1:5175/) với dữ liệu riêng. Dashboard hiển thị ngoại tuyến cho đến khi thiết bị gửi heartbeat. Xem [PROGRESS.md](docs/PROGRESS.md) để biết tình trạng nghiệm thu Wokwi.

## Chạy M1 trên Windows

Đã kiểm tra trên Node.js 22.20.0 và npm. Kiểm thử giao diện tự động dùng Google Chrome.

```powershell
cd tcp-lock-Frontend
npm.cmd ci
npm.cmd run build
npm.cmd run preview -- --port 5173
```

Mở [http://127.0.0.1:5173](http://127.0.0.1:5173/) và chọn **Vào với vai trò quản trị viên mẫu**. Mở **Bộ mô phỏng** để đổi phản hồi ACK, ngắt thiết bị, đổi trạng thái cửa hoặc quét vân tay mẫu. Trong bản build, trình duyệt hỗ trợ PWA có thể hiện nút cài đặt sau khi tải trang. Dữ liệu mẫu được khởi tạo lại khi tải lại ứng dụng.

Dùng `npm.cmd run dev` khi phát triển. Lệnh kiểm tra và kết quả theo milestone nằm trong [docs/PROGRESS.md](docs/PROGRESS.md).

## Cấu trúc

- `tcp-lock-Frontend/` chứa React, TypeScript, Vite, adapter mô phỏng và adapter API.
- `tcp-lock-Backend/` chứa FastAPI, SQLAlchemy, migration Alembic và API tests với PostgreSQL.
- `tcp-lock-Simulator/` chứa thiết bị ảo Python qua MQTT, cache và hàng đợi SQLite.
- `tcp-lock-Firmware/` chứa firmware ESP32, [cách build và chạy Wokwi](tcp-lock-Firmware/README.md).
- `tcp-lock-Infra/` chứa Docker Compose cho PostgreSQL và Mosquitto, với môi trường test riêng.
- `docs/` chứa đặc tả nghiệp vụ gốc, kế hoạch, hợp đồng MQTT và tiêu chí nghiệm thu.
- `.claude/`, `AGENTS.md` và `CLAUDE.md` chứa hướng dẫn phát triển. `certs/` dành cho chứng chỉ local.

Mốc nghiệp vụ đối chiếu theo [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx). Thiết kế TCP Lock dùng thương hiệu riêng và tham khảo bố cục tại [docs/references/ttlock/](docs/references/ttlock/README.md).
