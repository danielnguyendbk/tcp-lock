# Hợp đồng MQTT v1 · Backend, Python Simulator và firmware tích hợp

> Backend, Python Simulator và ứng viên `firmware/esp32-arduino/integrated/` dùng hợp đồng này. Mức nghiệm thu board được ghi trong báo cáo milestone.

Prefix `iot/v1/devices/{device_id}/` dùng MQTT 5, JSON và QoS 1. Gói tin gồm `schema_version=1`, `device_id`, `connection_id` UUID của phiên MQTT và `timestamp` UTC. Thiết bị đổi connection ID mỗi lần kết nối. Backend đối chiếu topic, thiết bị đăng ký, phiên và timestamp. Broker yêu cầu credential riêng theo thiết bị, giới hạn topic bằng ACL và tắt retained message. Môi trường ngoài loopback yêu cầu cấu hình CA và TLS.

| Suffix | Chiều | Payload ngoài envelope |
|---|---|---|
| heartbeat | Thiết bị → Backend | `event_id`, `firmware`, `sensor_ok`, `actuator_ok`, `position`, `actuator` |
| access/request | Thiết bị → Backend | `request_id`, `fingerprint_id` số hoặc null |
| access/response | Backend → Thiết bị | `request_id`, `result`, `reason`, `expires_at`, `cooldown_until` tùy trạng thái |
| door/state | Thiết bị → Backend | `event_id`, `position` OPEN/CLOSED, `actuator` LOCKED/UNLOCKED |
| command | Backend → Thiết bị | `command_id`, `kind` REMOTE_UNLOCK/ENROLL, `expires_at`; ENROLL thêm `user_id`, `fingerprint_id`, `complete_by` |
| command/ack | Thiết bị → Backend | `command_id`, `status` ACCEPTED/EXECUTED/FAILED, `reason` tùy kết quả; kết quả cuối của ENROLL phải có `enrollment` |
| enrollment/ack | Backend → Thiết bị | `command_id`, `original_connection_id` của kết quả enrollment đã xử lý bền vững |
| policy/sync | Backend → Thiết bị | `policy_version`, `issued_at`, `expires_at`, `mode`, `dual`, `offline_allowed`, `cooldown_until`, `entries`, `signature` |
| policy/ack | Thiết bị → Backend | `policy_version`, `status` APPLIED/REJECTED |
| events/sync | Thiết bị → Backend | `events` tối đa 20 phần tử theo thứ tự hàng đợi |
| events/ack | Backend → Thiết bị | `event_ids` các UUID đã commit |

Backend và ứng viên ESP32 hỗ trợ `clock/request` và `clock/response`. Request gửi `schema_version`, `device_id`, `connection_id` và một `nonce` UUID trước khi thiết bị có UTC. Backend trả envelope có UTC, nonce tương ứng và chữ ký HMAC. Gói này dành cho xác minh thời gian. Python Simulator dùng UTC từ máy chạy.

Heartbeat mặc định mỗi 10 giây, stale sau 30 giây. Heartbeat mang quan sát cửa và chốt để phục hồi trạng thái nếu mất gói chuyển tiếp. Báo cáo `door/state` phát ngay khi trạng thái thay đổi. Cả hai kênh dùng timestamp để giữ quan sát mới nhất. ACK lệnh báo thực thi, còn trạng thái chốt và cảm biến lấy từ telemetry.

- Backend commit quyết định trước khi publish. Chỉ `GRANTED` khớp request ID, phiên và còn hạn mới được simulator thực thi. Một request ID có một access log. Một gói retry trong hạn vẫn phải qua policy hiện tại.
- Lệnh chỉ được tiếp nhận trong 5 giây. Remote Unlock vẫn hoàn tất trong cùng hạn đó. HTTP nhận `requestId` để retry cùng lệnh và kiểm tra xung đột dữ liệu. Backend kiểm tra online, policy và phiên tại thời điểm phát. Mỗi lệnh đi qua một kết nối publish riêng không reconnect. MQTT Message Expiry, connection ID và thời hạn payload bảo vệ phía nhận. Thiết bị lưu ID trước khi tác động.
- Policy ký HMAC-SHA256 bằng key tách khỏi mật khẩu MQTT. Chuỗi ký là JSON UTF-8 với key sắp xếp, không khoảng trắng giữa phần tử và bỏ trường `signature`. Version tăng dần theo thiết bị. Mỗi entry theo fingerprint slot có `user_id`, `active`, `allow`, `windows` và `temporary`. Policy local có hạn tối đa 120 giây.
- Mỗi phần tử `events` gồm `event_id`, `occurred_at` UTC, `policy_version`, `fingerprint_id`, `user_id`, `result` và `reason`. Backend kiểm tra phạm vi mapping, lưu `received_at` riêng rồi ACK. Khi ACK bị mất, simulator gửi lại cùng ID và PostgreSQL giữ một bản ghi. Hàng đợi lưu trên SQLite và chỉ xóa ID đã ACK.

M4 áp dụng quyết định ngoại tuyến từ policy đã ký trong NORMAL và không bật dual. Bản cache lưu qua khởi động lại. Thiết bị cần nhận policy hợp lệ mới trong tiến trình hiện tại để xác minh đồng hồ trước khi có thể cấp quyền ngoại tuyến. Giới hạn 500 access events bảo vệ bộ nhớ. Khi hàng đợi đầy, simulator từ chối yêu cầu mới. Quan sát cửa/chốt ngoại tuyến được gửi dưới dạng trạng thái hiện tại khi kết nối lại. Tham số đầy đủ ở [DECISIONS.md](DECISIONS.md#m4).

## Đăng ký vân tay

- `expires_at` là thời điểm tạo command + 5 giây; `complete_by` là thời điểm tạo + `TCP_LOCK_ENROLLMENT_SECONDS` (mặc định 60 giây, cấu hình backend 10–120 giây). Cả hai mốc đều loại trừ. Device/Simulator đọc trực tiếp mốc tuyệt đối từ payload. `ACCEPTED` đi trên đúng phiên gốc và phải đến backend trong hạn tiếp nhận. Enrollment là tác vụ nối tiếp trên một cảm biến.
- Kết quả cuối gửi tới `command/ack` có `enrollment.original_connection_id`, `user_id` (UUID), `fingerprint_id` (số), `accepted_at` (UTC thiết bị nhận và ghi journal), `slot_state` và `stored_at` (UTC, chỉ khi đã lưu với bằng chứng hợp lệ). `EXECUTED` yêu cầu `STORED` và `accepted_at <= stored_at < complete_by`. `FAILED` sử dụng `UNCHANGED` khi chưa tác động slot, `OCCUPIED` khi đã có mẫu, hoặc `UNKNOWN` khi chưa xác minh được. Thiết bị không gửi ảnh hay template.
- Khi gửi lại kết quả, envelope sử dụng phiên hiện tại đã xác thực và timestamp mới. Bằng chứng chứa phiên gốc để backend khớp thiết bị, command, user, slot và hai deadline đã lưu. Kết quả thành công ghi trong hạn có thể tới sau timeout hoặc mất ACK ACCEPTED. Backend kiểm lại user còn hiệu lực, khả năng liên kết slot và ghi mapping/audit đúng một lần trước khi phát `enrollment/ack`.
- Thiết bị lưu journal trước khi lấy mẫu và trước lệnh ghi AS608, lưu trạng thái STORED sau phản hồi cảm biến hợp lệ, chỉ dọn journal sau `enrollment/ack` khớp cả hai ID. Nếu reboot ở trạng thái đang ghi hoặc slot không xác minh được, gửi FAILED/UNKNOWN. Backend bảo lưu hoặc cách ly slot chưa đối soát; việc xóa template và giải phóng slot cách ly cần xử lý riêng có kiểm tra tại thiết bị. ACL chỉ thêm downstream `enrollment/ack` cho thiết bị tương ứng. Backend và thiết bị cần nâng cùng phiên bản để enrollment hoạt động.
