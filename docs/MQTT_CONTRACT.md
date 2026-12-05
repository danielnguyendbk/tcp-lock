# Hợp đồng MQTT v1 · Backend và Python Simulator

> Hợp đồng này hiện được backend và Python Simulator sử dụng. Firmware ESP32 Arduino trong `firmware/esp32-arduino/` chưa triển khai MQTT; không xem các luồng dưới đây là đã chạy trên thiết bị thật.

Prefix `iot/v1/devices/{device_id}/` dùng MQTT 5, JSON và QoS 1. Gói tin gồm `schema_version=1`, `device_id`, `connection_id` UUID của phiên MQTT và `timestamp` UTC. Thiết bị đổi connection ID mỗi lần kết nối. Backend đối chiếu topic, thiết bị đăng ký, phiên và timestamp. Broker yêu cầu credential riêng theo thiết bị, giới hạn topic bằng ACL và tắt retained message. Môi trường ngoài loopback yêu cầu cấu hình CA và TLS.

| Suffix | Chiều | Payload ngoài envelope |
|---|---|---|
| heartbeat | Thiết bị → Backend | `event_id`, `firmware`, `sensor_ok`, `actuator_ok`, `position`, `actuator` |
| access/request | Thiết bị → Backend | `request_id`, `fingerprint_id` số hoặc null |
| access/response | Backend → Thiết bị | `request_id`, `result`, `reason`, `expires_at`, `cooldown_until` tùy trạng thái |
| door/state | Thiết bị → Backend | `event_id`, `position` OPEN/CLOSED, `actuator` LOCKED/UNLOCKED |
| command | Backend → Thiết bị | `command_id`, `kind` REMOTE_UNLOCK/ENROLL, `fingerprint_id` cho ENROLL, `expires_at` |
| command/ack | Thiết bị → Backend | `command_id`, `status` ACCEPTED/EXECUTED/FAILED, `reason` tùy kết quả |
| policy/sync | Backend → Thiết bị | `policy_version`, `issued_at`, `expires_at`, `mode`, `dual`, `offline_allowed`, `cooldown_until`, `entries`, `signature` |
| policy/ack | Thiết bị → Backend | `policy_version`, `status` APPLIED/REJECTED |
| events/sync | Thiết bị → Backend | `events` tối đa 20 phần tử theo thứ tự hàng đợi |
| events/ack | Backend → Thiết bị | `event_ids` các UUID đã commit |

Backend cũng hỗ trợ `clock/request` và `clock/response`, đã được kiểm tra trong test MQTT riêng. Request gửi `schema_version`, `device_id`, `connection_id` và một `nonce` UUID trước khi thiết bị có UTC. Backend trả envelope có UTC, nonce tương ứng và chữ ký HMAC. Gói này chỉ xác minh thời gian, không đổi trạng thái cửa. Python Simulator không dùng challenge này; sketch Arduino cũng chưa triển khai. Đây là giao thức có thể dùng khi tích hợp firmware sau này, chưa phải bằng chứng thiết bị đang đồng bộ thời gian theo cách này.

Heartbeat mặc định mỗi 10 giây, stale sau 30 giây. Heartbeat mang quan sát cửa và chốt để phục hồi trạng thái nếu mất gói chuyển tiếp. Báo cáo `door/state` phát ngay khi trạng thái thay đổi. Cả hai kênh dùng timestamp để giữ quan sát mới nhất. ACK lệnh báo thực thi, còn trạng thái chốt và cảm biến lấy từ telemetry.

- Backend commit quyết định trước khi publish. Chỉ `GRANTED` khớp request ID, phiên và còn hạn mới được simulator thực thi. Một request ID có một access log. Một gói retry trong hạn vẫn phải qua policy hiện tại.
- Lệnh được giữ tối đa 5 giây. HTTP nhận `requestId` để retry không tạo lệnh mới. Backend kiểm tra online, policy và phiên tại thời điểm phát. Mỗi lệnh đi qua một kết nối publish riêng không reconnect. MQTT Message Expiry, connection ID và thời hạn payload bảo vệ phía nhận. Simulator lưu ID đã xử lý trước khi tác động. Backend tạo mapping vân tay theo thiết bị sau ACK thành công và kiểm tra xung đột.
- Policy ký HMAC-SHA256 bằng key tách khỏi mật khẩu MQTT. Chuỗi ký là JSON UTF-8 với key sắp xếp, không khoảng trắng giữa phần tử và bỏ trường `signature`. Version tăng dần theo thiết bị. Mỗi entry theo fingerprint slot có `user_id`, `active`, `allow`, `windows` và `temporary`. Policy local có hạn tối đa 120 giây.
- Mỗi phần tử `events` gồm `event_id`, `occurred_at` UTC, `policy_version`, `fingerprint_id`, `user_id`, `result` và `reason`. Backend kiểm tra phạm vi mapping, lưu `received_at` riêng rồi ACK. Khi ACK bị mất, simulator gửi lại cùng ID và PostgreSQL giữ một bản ghi. Hàng đợi lưu trên SQLite và chỉ xóa ID đã ACK.

M4 áp dụng quyết định ngoại tuyến từ policy đã ký trong NORMAL và không bật dual. Bản cache lưu qua khởi động lại. Thiết bị cần nhận policy hợp lệ mới trong tiến trình hiện tại để xác minh đồng hồ trước khi có thể cấp quyền ngoại tuyến. Giới hạn 500 access events bảo vệ bộ nhớ. Khi hàng đợi đầy, simulator từ chối yêu cầu mới. Quan sát cửa/chốt ngoại tuyến được gửi dưới dạng trạng thái hiện tại khi kết nối lại. Tham số đầy đủ ở [DECISIONS.md](DECISIONS.md#m4).
