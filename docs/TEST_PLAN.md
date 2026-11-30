# Nghiệm thu TCP Lock

Kết quả dưới đây là M4 với Python Simulator, Mosquitto 2.0.22 và PostgreSQL 17.11 trên loopback. Wokwi và thiết bị thật vẫn chờ nghiệm thu. Xem [PROGRESS.md](PROGRESS.md#m4--30112026) để biết lệnh và số test.

| SC | Kịch bản | Bằng chứng kiểm tra ở Python M4 | Kết quả |
|---|---|---|---|
| SC-01 | Truy cập hợp lệ | Quét slot hợp lệ qua MQTT có GRANTED, log và chốt UNLOCKED, cửa vẫn CLOSED | PASS |
| SC-02 | Ngoài lịch | Slot đúng và ngày ngoài lịch nhận DENIED/OUTSIDE_SCHEDULE | PASS |
| SC-03 | Vân tay lạ | Slot null nhận DENIED/UNKNOWN_FINGERPRINT | PASS |
| SC-04 | Sai liên tiếp | Ba lần sai liên tiếp tạo cảnh báo, buzzer mô phỏng và DEVICE_LOCKOUT | PASS |
| SC-05 | Cửa mở lâu | OPEN vượt 20 giây tạo DOOR_LEFT_OPEN, telemetry CLOSED giải quyết cảnh báo | PASS |
| SC-06 | Quyền tạm thời | GRANTED trong khoảng hiệu lực, DENIED/TEMP_ACCESS_EXPIRED sau hạn | PASS |
| SC-07 | Mở khóa từ xa | ACK EXECUTED, audit REMOTE_UNLOCK_BY_ADMIN, telemetry mở chốt rồi tự khóa | PASS |
| SC-08 | Thiết bị offline | Ngắt MQTT, vượt ngưỡng heartbeat test, API báo offline, lệnh từ xa bị từ chối và quét với cache hợp lệ thực thi tại thiết bị ảo | PASS |
| SC-09 | Dual | Hai người khác nhau xác nhận, GRANTED ghi đủ hai ID | PASS |
| SC-10 | Tự xác nhận | Lặp cùng người vẫn PENDING, chốt giữ LOCKED đến khi có người thứ hai | PASS |
| SC-11 | Adaptive security | HIGH có điểm và sự kiện nguồn, chế độ chuyển ELEVATED | PASS |
| SC-12 | Lockdown | Bật phong tỏa qua API, chặn quét và mở từ xa. Chrome xác nhận thay đổi tồn tại sau tải lại và có audit | PASS |
| SC-13 | Đồng bộ sau mất mạng | Log SQLite còn sau khi khởi động lại simulator. Giả lập mất ACK khiến gửi lại. PostgreSQL giữ đúng một bản ghi và queue chỉ giảm sau ACK | PASS |

Các ca bổ sung đã chạy bao gồm timeout ACK, lệnh trùng, enrollment lỗi và slot trùng, MQTT từ chối anonymous và ghi ngoài ACL, WebSocket thiếu phiên hoặc sai origin, cache hết hạn/bị sửa, sai đồng hồ và queue đầy. Biên lịch, deny, user disabled và timeout dual được kiểm tra ở lớp policy. Cài đặt thiết bị, cảm biến sinh trắc học, buzzer vật lý, Wi-Fi thật và egress thuộc các mốc tích hợp phần cứng.

Mẫu cuối trên loopback đo **0,071 giây** từ quét đến quyết định Python, **0,454 giây** từ báo cảm biến đến WebSocket/API và **0,339 giây** từ nhấn gửi lệnh đến khi Chrome thấy ACK. Đây là ba mẫu của ba phép đo riêng. Đo phân bố độ trễ trên Wokwi và thiết bị thật ở các mốc sau.

## M5 · Wokwi

Build ESP32, đối chiếu layout flash, lint sơ đồ và kiểm thử policy trên host đã đạt. Probe Python qua broker riêng xác minh challenge thời gian và policy có chữ ký. Trong Chrome, dashboard nhận snapshot của `DOOR-WOKWI` ở trạng thái ngoại tuyến và vô hiệu hóa mở từ xa. Test `test_clock_challenge_before_heartbeat` chạy qua broker test và PostgreSQL, bao phủ payload sai định danh hoặc nonce, chữ ký, hạn phản hồi và snapshot giữ nguyên trước heartbeat. Test ACL xác minh thiết bị không có quyền ghi `clock/request` của thiết bị khác hoặc tự ghi `clock/response`.

Chưa có kết quả chạy ESP32 trong Wokwi. Khi có quyền sử dụng dịch vụ Wokwi, kiểm tra boot khóa và từ chối quét trước provisioning bằng `wokwi/boot-gpio.yaml`. Qua Private IoT Gateway, kiểm tra heartbeat và policy ACK, quét slot hợp lệ/từ chối, servo mở rồi tự khóa, reed báo trạng thái độc lập, ACK mở khóa từ xa và đồng bộ queue sau mất mạng. Các kết quả SC ở trên được ghi theo Python Simulator. Xem [PROGRESS.md](PROGRESS.md#m5--30112026) để biết điều kiện chạy còn thiếu.
