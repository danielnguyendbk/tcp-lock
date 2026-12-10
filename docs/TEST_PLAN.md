# Nghiệm thu TCP Lock

Kết quả SC dưới đây là kiểm thử M4 với Python Simulator, Mosquitto 2.0.22 và PostgreSQL 17.11 trên loopback; không phải kết quả của phần cứng Arduino. Sketch Arduino chính nằm ở `../firmware/esp32-arduino/` nhưng chưa được tích hợp hoặc nghiệm thu trên thiết bị. Xem [PROGRESS.md](PROGRESS.md) để biết phạm vi.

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

## Kiểm thử Enrollment tích hợp

- `test-m4.ps1` chạy pytest với PostgreSQL, Mosquitto thật và Python Simulator. Các ca enrollment mới kiểm tra lấy mẫu mô phỏng kéo dài hơn 5 giây, heartbeat trong khi đợi, timeout hai giai đoạn, receipt sai phiên, replay, slot có mẫu, sensor unavailable, vô hiệu hóa user và mất kết quả/reconnect. Kiểm mapping và audit qua DB hoặc API.
- `firmware/esp32-arduino/integrated/tests/integration_test.cpp` chạy code parse deadline, kiểm ACK và journal C++ dùng chung với ứng viên. Bao gồm mô phỏng reboot trước ghi, trong lúc ghi và sau khi lưu, sai phiên/ID và lỗi commit.
- Nghiệm thu trên board cần kiểm phiên bản AS608 có ReadIndexTable, checksum và địa chỉ thực, quy trình hai lần lấy mẫu/nhấc ngón, ranh giới timeout và mạng mất trước/sau Store. Kiểm UART bất thường, quyền trước mapping, heartbeat/reed/Exit/auto-lock/cảnh báo trong enrollment, số mẫu AS608 và trạng thái slot cách ly. Kết quả host và simulator ghi riêng với kết quả hardware.

Mẫu cuối trên loopback đo **0,071 giây** từ quét đến quyết định Python, **0,454 giây** từ báo cảm biến đến WebSocket/API và **0,339 giây** từ nhấn gửi lệnh đến khi Chrome thấy ACK. Đây là ba mẫu của ba phép đo riêng. Chúng không đại diện cho độ trễ của thiết bị Arduino.

## Nghiệm thu firmware ESP32 Arduino · NOT RUN

Sketch hiện có thao tác vân tay, keypad, reed switch, servo, LCD và buzzer cục bộ. Chưa có luồng tích hợp web/backend/MQTT. Các ca dưới đây đều cần chạy và ghi kết quả trên board, sensor và cơ cấu thực; chưa ca nào được xem là PASS từ kết quả Python Simulator.

| Hạng mục phần cứng | Trạng thái | Bằng chứng cần có |
|---|---|---|
| Build sketch với đúng board package và thư viện | NOT RUN | Lệnh build, phiên bản board package/thư viện và kết quả compile |
| Nhận dạng và enrollment qua AS608 | NOT RUN | Đăng ký hai lần, nhận đúng ID, từ chối mẫu không khớp, kiểm tra mất nguồn |
| Quyền và lịch truy cập | NOT IMPLEMENTED | Sketch chưa liên kết ID cảm biến với người dùng/quyền/lịch backend |
| Servo, cảm biến cửa và tự khóa | NOT RUN | Thử cửa mở/đóng, không khóa khi cửa mở, tự khóa và kiểm tra cơ cấu thực |
| Cảnh báo, log và đồng bộ web | NOT IMPLEMENTED | Sketch chưa gửi telemetry hoặc log tới backend |
| Mất mạng/mất điện và egress | NOT RUN | Ghi kết quả trên phần cứng; lối thoát khẩn cấp phải độc lập với phần mềm |
