# Backend theo nghiệp vụ hiện hành

Chạy app.main:app, Alembic head 0011, PostgreSQL và Mosquitto có xác thực. Backend lưu snapshot khóa và edge_events, chỉ gửi lệnh tới thiết bị online qua POST /api/doors/{door}/commands/local. Auth cookie Admin, CSRF header và expected_revision được kiểm tra server.

GET /api/snapshot và /api/logs đọc dữ liệu đã xác nhận. Remote/user/enroll/delete/security/operating/PIN/resolve trả PENDING rồi được đối soát bằng receipt. PIN không nằm trong database. Đổi PIN yêu cầu xác thực lại tài khoản, HTTPS và MQTT TLS.

TCP_LOCK_DOOR_ID chọn cửa mặc định. Không dùng các API ghi user/policy cũ trong ứng dụng hiện hành. Mã runtime cũ đã được gỡ sau rà soát cuối.
