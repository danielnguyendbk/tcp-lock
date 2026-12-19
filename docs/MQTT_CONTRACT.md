# MQTT theo thiết bị sở hữu dữ liệu

Prefix `iot/v1/devices/{device_id}/`, MQTT 5 QoS 1, retain false, session sạch, credential/ACL riêng. Firmware dùng TLS, simulator cho phép loopback không TLS khi kiểm thử chức năng không có PIN web. Đổi PIN web bắt buộc TLS và HTTPS.

Envelope gồm schema_version=1, device_id, connection_id UUID và timestamp UTC mới của phiên truyền. Lệnh kiểm đúng connection, hạn và freshness. Actuator có thể null trước lệnh servo đầu tiên, kể cả khi reed OPEN lúc boot; heartbeat/health vẫn phát bình thường. Giờ UTC chỉ cần cho kênh mạng và lệnh từ xa. Xác thực cục bộ dùng đồng hồ đơn điệu.

| Topic | Chiều | Nội dung |
| --- | --- | --- |
| heartbeat | Device → backend | event_id, firmware, sensor_ok, actuator_ok, position, actuator, edge, journal |
| command | Backend → device | kind=EDGE, command_id, action, args, expected_revision, expires_at, complete_by |
| events/ack | Backend → device | event_ids đã commit |
| clock/request | Device → backend | nonce, device/session |
| clock/response | Backend → device | UTC/nonce ký HMAC dùng key provisioning |

`edge` gồm revision, people, fingerprints, mode, dual, operating, loss, queued, cooldown còn lại, receipts và approval tùy chọn. People chứa id/code/name/active. Fingerprints chỉ chứa slot/userId. Không có PIN, verifier, salt hoặc template. Snapshot đầy đủ với revision mới thay thế projection, snapshot cũ hoặc cùng revision khác nội dung bị từ chối.

`journal` tối đa 20 event, firmware chia lô vừa gói 8192 byte. Event gồm id, sequence, revision, kind ACCESS/AUDIT/ALERT, method, result, reason, at UTC hoặc null, user/slot/approvers/command_id khi có. Risk bổ sung score và evidence UUID, audit cấu hình có old/new không bí mật. Backend chống trùng event và sequence theo device. Chỉ ACK sau transaction commit. Gửi lại event cũ không kích hoạt risk.

Action hỗ trợ SAVE_USER, ENROLL, DELETE_PRINT, SECURITY, OPERATING, PIN, RESOLVE, REMOTE_UNLOCK. Thời hạn tiếp nhận 5 giây loại trừ. Enroll/delete hoàn tất trước complete_by 60 giây. PIN args chỉ đi trong publish đang xử lý, không ghi DB/audit. Device phải lưu command ID trước side effect và trả receipt gồm id/status/revision/reason. Mất ACK đọc lại receipt qua heartbeat, không tự phát lại.

Mã LegacyBridge/LegacySimulator và các kênh cấp quyền cũ đã được gỡ sau rà soát cuối. Bridge production chỉ nhận heartbeat có edge và clock probe, không cấp GRANTED cho thao tác tại cửa.

## Audit cấu hình từ bản sửa ngày 19/12/2026

Event AUDIT có `reason=SECURITY` bổ sung `old` và `new`, mỗi giá trị chỉ gồm `{mode, dual}`. Cả thay đổi tại menu và lệnh web đều lưu trạng thái trước/sau cùng revision, source và command_id nếu có. `OPERATING` tiếp tục dùng old/new với năm tham số vận hành. Không thêm PIN/verifier hoặc dữ liệu bí mật vào hai cấu trúc này.

Hai trường vẫn tùy chọn để đọc log cũ; không backfill hoặc thay đổi event đã lưu. Backend chấp nhận cả định dạng cũ và mới, không cần migration DB/NVS. Khi đưa bản sửa lên hệ thống đang chạy, cập nhật backend hỗ trợ định dạng mới trước firmware phát audit SECURITY mới.
