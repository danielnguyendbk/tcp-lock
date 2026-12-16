# Hợp đồng MQTT v1 · M4–M5

Prefix `iot/v1/devices/{device_id}/` dùng MQTT 5, JSON và QoS 1. Gói tin gồm `schema_version=1`, `device_id`, `connection_id` UUID của phiên MQTT và `timestamp` UTC. Thiết bị đổi connection ID mỗi lần kết nối. Backend đối chiếu topic, thiết bị đăng ký, phiên và timestamp. Broker yêu cầu credential riêng theo thiết bị, giới hạn topic bằng ACL và tắt retained message. Môi trường ngoài loopback yêu cầu cấu hình CA và TLS.

| Suffix | Chiều | Payload ngoài envelope |
|---|---|---|
| heartbeat | Thiết bị → Backend | `event_id`, `firmware`, `sensor_ok`, `actuator_ok`, `position`, `actuator` |
| access/request | Thiết bị → Backend | `request_id`, `fingerprint_id` số hoặc null, `pin_digest` chuỗi HMAC-SHA256 hex (64 ký tự) hoặc null |
| access/response | Backend → Thiết bị | `request_id`, `result`, `reason`, `expires_at`, `cooldown_until` tùy trạng thái |
| door/state | Thiết bị → Backend | `event_id`, `position` OPEN/CLOSED, `actuator` LOCKED/UNLOCKED |
| command | Backend → Thiết bị | `command_id`, `kind` REMOTE_UNLOCK/REMOTE_LOCK/ENROLL/DELETE_FINGERPRINT, `fingerprint_id` cho ENROLL/DELETE_FINGERPRINT, `expires_at` |
| command/ack | Thiết bị → Backend | `command_id`, `status` ACCEPTED/EXECUTED/FAILED, `reason` tùy kết quả |
| policy/sync | Backend → Thiết bị | `policy_version`, `issued_at`, `expires_at`, `mode`, `dual`, `offline_allowed`, `cooldown_until`, `entries`, `pins`, `signature` |
| policy/ack | Thiết bị → Backend | `policy_version`, `status` APPLIED/REJECTED |
| events/sync | Thiết bị → Backend | `events` tối đa 20 phần tử theo thứ tự hàng đợi |
| events/ack | Backend → Thiết bị | `event_ids` các UUID đã commit |

M5 bổ sung `clock/request` và `clock/response` trong cùng prefix. `clock/request` gửi `schema_version`, `device_id`, `connection_id` và một `nonce` UUID trước khi thiết bị có UTC. Broker xác thực thiết bị và backend trả envelope có UTC, cùng nonce và chữ ký HMAC. Gói này chỉ xác minh thời gian, không đổi trạng thái cửa. ESP32 chỉ tin phản hồi khớp nonce và phiên trong 2 giây, rồi dùng đồng hồ monotonic và chừa khoảng sai số khi xét hạn.

Heartbeat mặc định mỗi 10 giây, stale sau 30 giây. Heartbeat mang quan sát cửa và chốt để phục hồi trạng thái nếu mất gói chuyển tiếp. Báo cáo `door/state` phát ngay khi trạng thái thay đổi. Cả hai kênh dùng timestamp để giữ quan sát mới nhất. ACK lệnh báo thực thi, còn trạng thái chốt và cảm biến lấy từ telemetry.

- Backend commit quyết định trước khi publish. Chỉ `GRANTED` khớp request ID, phiên và còn hạn mới được simulator thực thi. Một request ID có một access log. Một gói retry trong hạn vẫn phải qua policy hiện tại.
- Lệnh được giữ tối đa 5 giây. HTTP nhận `requestId` để retry không tạo lệnh mới. Backend kiểm tra online, policy và phiên tại thời điểm phát. Mỗi lệnh đi qua một kết nối publish riêng không reconnect. MQTT Message Expiry, connection ID và thời hạn payload bảo vệ phía nhận. Simulator lưu ID đã xử lý trước khi tác động. Backend tạo mapping vân tay theo thiết bị sau ACK thành công và kiểm tra xung đột.
- Policy ký HMAC-SHA256 bằng key tách khỏi mật khẩu MQTT. Chuỗi ký là JSON UTF-8 với key sắp xếp, không khoảng trắng giữa phần tử và bỏ trường `signature`. Version tăng dần theo thiết bị. Mỗi entry theo fingerprint slot trong `entries` và mỗi khóa digest `HMAC-SHA256("pin:" + pin, policy_key)` trong `pins` đều chứa `user_id`, `active`, `allow`, `windows` và `temporary`. Policy local có hạn tối đa 120 giây.
- Mỗi phần tử `events` gồm `event_id`, `occurred_at` UTC, `policy_version`, `fingerprint_id`, `auth_method` (`FINGERPRINT` hoặc `PIN`), `user_id`, `result` và `reason`. Backend kiểm tra phạm vi mapping, lưu `received_at` riêng rồi ACK. Khi ACK bị mất, simulator gửi lại cùng ID và PostgreSQL giữ một bản ghi. Hàng đợi lưu trên NVS/SQLite và chỉ xóa ID đã ACK.
- Mã PIN không bao giờ được lưu, truyền hay ghi log ở dạng rõ trên MQTT, REST snapshot hay database. Backend chỉ lưu `pin_digest = HMAC-SHA256("pin:" + pin, TCP_LOCK_MQTT_POLICY_KEY)` theo `(door_id, user_id)` và thiết bị tự băm trước khi gửi/kiểm tra ngoại tuyến.

M4 áp dụng quyết định ngoại tuyến từ policy đã ký trong NORMAL và không bật dual. Bản cache lưu qua khởi động lại. Thiết bị cần nhận policy hợp lệ mới trong tiến trình hiện tại để xác minh đồng hồ trước khi có thể cấp quyền ngoại tuyến. Giới hạn 500 access events bảo vệ bộ nhớ. Khi hàng đợi đầy, simulator từ chối yêu cầu mới. Quan sát cửa/chốt ngoại tuyến được gửi dưới dạng trạng thái hiện tại khi kết nối lại. Tham số đầy đủ ở [DECISIONS.md](DECISIONS.md#m4).
## Phần mở rộng Wokwi M5

- `iot/v1/devices/{device_id}/availability` báo `{"schema_version":1,"device_id":"SIM-WOKWI","connection_id":"<uuid>","status":"OFFLINE"}` qua Last Will QoS 1, retain false. Backend chỉ áp dụng khi UUID khớp phiên hiện tại. Heartbeat vẫn là lease và xác nhận trạng thái sau khi kết nối lại.
- `REMOTE_LOCK` dùng topic command và ACK như `REMOTE_UNLOCK`. Backend và ESP32 yêu cầu cửa đóng. `DOOR_OPEN` là lý do từ chối khi cửa mở. `EXECUTED` xác nhận firmware đã đặt PWM mô phỏng. Tín hiệu cửa và trạng thái actuator tiếp tục đi qua báo cáo trạng thái riêng.
- `events/sync` chấp nhận mục `{"kind":"LOCAL_EGRESS","event_id":"<uuid>","occurred_at":null}` hoặc `occurred_at` UTC nếu có đồng hồ đáng tin. Backend dùng cùng ID trong bảng audit và ACK sau khi commit. Khi không có giờ tại edge, audit ghi giờ tiếp nhận và target có hậu tố `received-time`. Mục này ghi nhận thoát bên trong và không tính vào lượt xác thực vân tay.
- Khi cảm biến chuyển từ CLOSED sang OPEN trong lúc báo cáo actuator là LOCKED, backend lưu cảnh báo `DOOR_OPEN_WHILE_LOCKED` kèm ID tín hiệu cửa. Cảnh báo `DOOR_LEFT_OPEN` dùng thời gian từ tín hiệu mở đầu tiên và tự resolve khi cửa đóng.
- Thiết bị báo firmware `as608-esp32/*` hoặc `wokwi-esp32/as608-*` dùng TTL lệnh `ENROLL` tối đa 60 giây (đặt, nhấc, đặt lại ngón trên AS608) và hỗ trợ `DELETE_FINGERPRINT` với TTL tối đa 10 giây. Backend giữ mapping `Fingerprint` sau `EXECUTED` của `ENROLL`, gỡ mapping sau `EXECUTED` của `DELETE_FINGERPRINT`, và lưu `RetiredFingerprint` để các sự kiện offline đã xếp hàng trước khi xóa vẫn đồng bộ hợp lệ. Không truyền ảnh vân tay hay biometric template qua MQTT.
