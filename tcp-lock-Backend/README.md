# TCP Lock Backend

FastAPI, SQLAlchemy, Alembic và PostgreSQL. `0001` tạo schema, `0002` đăng ký Cửa chính và SIM-001, `0003` thêm chính sách, quyền tạm thời, phiên dual, trạng thái cảm biến và cảnh báo. `0004` thêm metadata heartbeat và bảng lệnh thiết bị. `0005` thêm vòng đời enrollment, reservation và đối soát. Quản trị viên được tạo qua CLI. Biến môi trường `APP_ENV=development` chỉ dành cho HTTP loopback. Khi staging dùng HTTPS, cookie phiên mặc định có thuộc tính Secure.

## Chạy local

Từ root workspace, tạo `.env` theo `.env.example` với mật khẩu riêng. Biến `TCP_LOCK_DB_PASSWORD` dùng chuỗi ngẫu nhiên URL-safe dài ít nhất 24 ký tự. Dùng PowerShell.

```powershell
python tcp-lock-Infra/scripts/init-m4-env.py
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d --wait postgres mosquitto
. .\tcp-lock-Infra\scripts\mqtt-env.ps1
Set-Location tcp-lock-Backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.cli create-admin admin
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18080
```

CLI yêu cầu mật khẩu qua prompt ẩn và giữ nguyên tài khoản đã có. Có thể cấp `TCP_LOCK_ADMIN_PASSWORD` qua biến môi trường tiến trình khi tự động hóa. Để mở web, dùng `npm.cmd run dev:api -- --port 5174` trong frontend. API và UI dùng chung origin qua proxy `/api`.

## API

- `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` quản lý phiên. Trình duyệt lấy cookie HttpOnly. Backend lưu digest của token và hash Argon2 của mật khẩu.
- `GET /api/snapshot` trả hồ sơ và cấu hình đang dùng cho dashboard. `GET /api/users`, `POST /api/users`, `PUT /api/users/{id}` đọc và thay đổi hồ sơ. `DELETE /api/users/{id}` vô hiệu hóa mềm.
- `PUT` và `DELETE /api/doors/{door_id}/permissions/{user_id}` lưu hoặc gỡ quyền. `POST` vào route này với suffix `/schedules` thêm lịch. `PUT` và `DELETE /api/schedules/{id}` sửa hoặc xóa lịch.
- `GET /api/logs` lọc theo `actor`, `day`, `door_id`, `result`; `GET /api/audit` lấy kiểm toán. Cả hai nhận `limit` và `offset`. Thời điểm lưu bằng `timestamptz`. Biên ngày truy cập tính theo Asia/Ho_Chi_Minh.
- `GET /api/health` kiểm tra kết nối DB; mô tả API ở `http://127.0.0.1:18080/api/docs`. Phương thức ghi cần header `X-TCP-Lock-Request: web`. Ghi audit và thay đổi cấu hình trong cùng transaction.

## Policy M3

- `POST /api/doors/{door_id}/temporary-access` cấp quyền cho người dùng đang hoạt động có vân tay liên kết ở cửa đó. `DELETE /api/temporary-access/{id}` thu hồi và giữ lịch sử.
- `PUT /api/doors/{door_id}/security` đổi NORMAL, ELEVATED, LOCKDOWN và yêu cầu hai người. `POST /api/alerts/{id}/resolve` xác nhận cảnh báo. Cảnh báo cửa mở lâu tự giải quyết khi cảm biến báo đóng. Snapshot mang trạng thái chính sách, cooldown, phiên chờ dual và bằng chứng rủi ro.
- `PolicyService` nhận sự kiện từ lớp ứng dụng tin cậy trong một transaction PostgreSQL. Truyền thời điểm có múi giờ và ID yêu cầu ổn định. Lớp gọi phải commit trước khi gửi quyết định. Tạo hàng `DoorSecurity` khi thêm cửa. Các khóa hàng giữ thứ tự cửa rồi người dùng. Lớp ghi mapping thiết bị sẽ dùng cùng thứ tự.
- Bộ xử lý nền ghi timeout dual và cảnh báo mở lâu từ dữ liệu đã commit. Bridge M4 nhận sự kiện thiết bị qua MQTT và phát phản hồi có hạn sau khi commit. Chính sách M3 chưa có nhóm được miễn LOCKDOWN. Xem [quy tắc và ngưỡng M3](../docs/DECISIONS.md#m3).

## Python Simulator và realtime M4

- `POST /api/doors/{door_id}/commands/unlock` nhận `requestId`. `POST /api/doors/{door_id}/commands/enroll` nhận thêm `userId` và `fingerprintId`. Python Simulator và app ESP32 tích hợp nhận lệnh qua MQTT. Enrollment đã kiểm trên AS608 thật, remote unlock còn chờ ca phần cứng. Theo dõi ACK, từ chối và timeout qua snapshot. Cửa và chốt cập nhật từ báo cáo thiết bị. [API Enrollment](../docs/API_ENROLLMENT.md) · [Bàn giao Hardware Lab](../TV2_FINAL_HANDOVER.md)
- `/api/ws` xác thực cookie và kiểm tra origin. Server báo invalidation sau commit, web tải snapshot qua REST `no-store`.
- Khởi động [Python Simulator](../tcp-lock-Simulator/README.md) để SIM-001 gửi telemetry. Đọc [hợp đồng MQTT](../docs/MQTT_CONTRACT.md) để xem payload và ranh giới đồng bộ. Khởi động với `local-env.ps1` khi chỉ cần API cấu hình và giữ MQTT tắt.

## Kiểm thử với PostgreSQL riêng

Từ root workspace, sau khi cài dependency backend và chạy `npm.cmd ci` trong frontend.

```powershell
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile test up -d --wait postgres-test
.\tcp-lock-Infra\scripts\test-m2.ps1
```

Script chạy Ruff, pytest trên `tcp_lock_test`, build frontend API và chạy Chrome qua FastAPI test. Các ca quét/cảm biến dùng fixture và gọi trực tiếp dịch vụ policy. Chrome kiểm tra đổi chế độ và xác nhận phong tỏa trên DB test. DB test dùng tmpfs và cổng loopback 55434. Preview test dùng 4174 và FastAPI test dùng 18081. Với M4, bật cả `postgres-test` và `mosquitto-test` rồi chạy `.\tcp-lock-Infra\scripts\test-m4.ps1` từ root. Script chạy pytest backend, test Mosquitto thật và test đơn vị simulator.
