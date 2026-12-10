# API đăng ký vân tay

Admin gọi `POST /api/doors/{door_id}/commands/enroll` với phiên đã xác thực, header web theo API hiện có và JSON gồm `requestId` (UUID idempotency), `userId` (UUID) và `fingerprintId` (số nguyên, giới hạn ứng dụng 1–65535). Cảm biến kiểm thêm capacity và trạng thái slot.

HTTP 202 trả `id`, `status`, `reason` và `expiresAt` (UTC epoch milliseconds). Dùng `GET /api/snapshot?door_id=…` và theo dõi `enrollment` sau WebSocket invalidation.

| Trạng thái | Ý nghĩa |
| --- | --- |
| `PENDING` | Chờ thiết bị tiếp nhận; `expiresAt` là hạn nhận 5 giây. |
| `ACCEPTED` | Thiết bị đang đăng ký; `expiresAt` là hạn hoàn tất. |
| `EXECUTED` | Thiết bị có bằng chứng đã lưu trong hạn và backend đã commit mapping. |
| `FAILED`, `DENIED` | Lỗi từ thiết bị, kết quả đối soát bị từ chối hoặc không đủ điều kiện phát lệnh. `reason` cho biết nguyên nhân. |
| `TIMEOUT` | Quá hạn nhận hoặc hoàn tất. Kết quả phục hồi hợp lệ có thể cập nhật trạng thái sau đó. |

Gửi lại cùng `requestId` và đúng tham số trả lệnh cũ. Dùng lại mã với tham số khác hoặc gửi lệnh mới khi thiết bị đang xử lý sẽ nhận HTTP 409. Slot `RESERVED` hoặc `QUARANTINED` trả `SLOT_RECONCILIATION_REQUIRED` khi đề nghị cấp lại. Việc giải phóng slot cách ly cần điều tra trên chính thiết bị và xác nhận quyền sở hữu. API này không gửi hoặc nhận mẫu vân tay. [Giao thức MQTT](MQTT_CONTRACT.md#đăng-ký-vân-tay)
