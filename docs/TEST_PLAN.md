# Nghiệm thu theo bản nghiệp vụ ngày 17/12/2026

Các báo cáo milestone và test của hợp đồng trước đã lưu theo lịch sử. Mã runtime và test chỉ dành cho quyền/lịch/cache cũ đã được gỡ. Bộ test hiện tại kiểm tra app.main, LocalLock và Simulator. Số ca trước lần dọn được ghi trong docs/history/PROGRESS_BEFORE_FINAL_REVIEW.md.

## Phần mềm

| Nhóm | Lệnh | Bằng chứng |
| --- | --- | --- |
| Frontend | npm run lint, typecheck, test, build, build:api | Lint/type/build và 11 unit |
| Trình duyệt demo | npm run test:ui | 5 Chrome desktop/mobile/PWA |
| Trình duyệt tích hợp | npm run test:ui:api với môi trường test riêng | 3 Chrome HTTPS, backend/PostgreSQL/MQTT TLS/simulator |
| Backend và MQTT | python3 tcp-lock-Infra/scripts/test-local.py | PostgreSQL thật và Mosquitto thật trên loopback |
| PIN TLS | python3 tcp-lock-Infra/scripts/test-local.py --tls-ca PATH --mqtt-port 18889 tests/test_local_first.py | Đổi PIN mở cửa/Admin, sai PIN Admin, bí mật không có trong snapshot/audit |
| Simulator | ../tcp-lock-Backend/.venv/bin/pytest -q trong tcp-lock-Simulator | Core mới và hồi quy offline trước đây |
| Firmware | idf.py build trong image ghim | Build ESP32 và kiểm kích thước partition |

Để chạy backend test, mở postgres-test/mosquitto-test của tcp-lock-Infra/compose.yaml với .env. Script không in bí mật. Ca TLS yêu cầu broker test có certificate SAN loopback và credential SIM-TEST. Browser test yêu cầu Admin test, TCP_LOCK_DOOR_ID, simulator đã ghép và TEST_DATABASE_URL ở loopback 55434/tcp_lock_test.

## Đối chiếu 32 SC

| SC | Bằng chứng phần mềm hoặc công việc còn cần nghiệm thu |
| --- | --- |
| 01 | MQTT scan grant cục bộ + sync, unit simulator |
| 02 | Unit Disabled cục bộ, reset chuỗi biometric |
| 03–04 | Unit unknown/cooldown/risk, giới hạn PIN riêng |
| 05 | Logic held-open firmware/simulator. Còn ca đo đủ 300 giây trên board |
| 06 | Unit slot mất mapping không tăng chuỗi unmatched |
| 07 | MQTT command remote, actuator simulator và audit |
| 08 | Unit đồng hồ tiến 31 ngày và reboot. Còn thử 24 giờ liên tục thực tế |
| 09–10 | Unit dual offline hai người, cùng người, reboot hủy pending |
| 11 | Unit rule HIGH nâng ELEVATED và evidence |
| 12 | Unit/MQTT LOCKDOWN, Exit grant, Admin hạ mode |
| 13 | MQTT reconnect, xóa local thắng snapshot web, chống trùng |
| 14–15 | DoorFsm và logic simulator giữ reed guard. Cần đo servo/reed thật |
| 16 | Unit recognized Disabled reset biometric |
| 17 | Unit không giờ, log đầy/ghi log lỗi vẫn grant, verifier hỏng từ chối PIN |
| 18–20 | Validator dải giá trị, code chụp deadline theo chu kỳ. Cần đo các chu kỳ trên board |
| 21 | MQTT từ chối web offline và stale revision |
| 22–23 | Unit setup không web, user và enroll mô phỏng cục bộ |
| 24 | Unit delete lỗi sensor vẫn thu hồi qua reboot, MQTT delete/reconnect |
| 25–26 | Unit PIN đổi/giới hạn riêng/reboot, hai loại không trùng |
| 27 | Chrome HTTPS tạo user/enroll/delete qua MQTT thật |
| 28 | Chrome đổi PIN, MQTT TLS kiểm PIN cũ/mới và Admin hiện tại |
| 29 | Unit reboot giữ mode/verifier/mapping/cooldown, hủy dual |
| 30 | MQTT revision conflict, ID trùng không phát lại, receipt snapshot |
| 31 | Unit vòng log hữu hạn/mất log, PIN cooldown và journal insert lỗi |
| 32 | Unit Exit trong LOCKDOWN/cooldown. Còn nút Exit và egress vật lý |

Các hàng mô tả phạm vi bằng chứng, không phải toàn bộ SC đã được nghiệm thu trên board. Cần thực hiện tất cả SC-01–32 trên firmware vừa build để chốt demo vật lý, ghi UTC/sequence, hash artifact, quan sát LCD/buzzer/sensor và số liệu latency.

## Hồi quy ba lỗi ngày 19/12/2026

`test-web-local.py --tls-dir PATH` (Python trong virtualenv backend) chuẩn bị simulator tạm và tài khoản ngẫu nhiên trên DB test sạch, rồi chạy Chrome HTTPS qua API/MQTT TLS thật. Runner không xóa SIM-TEST có sẵn; cần stack test riêng. Bộ browser API hiện có 5 ca, bổ sung sai mật khẩu reauth không logout/không gửi command, Dual audit trước/sau trên mobile, timeout vẫn heartbeat và không apply/replay bản chỉnh sửa. Chạy ngoài runner sẽ skip riêng ca timeout vì thiếu điều khiển simulator; HTTP sẽ skip PIN. Kết quả và điều kiện lần chạy đủ 5/5 tại FIXES_20261219.md.

Unit/host bổ sung tương thích audit cũ, audit OPERATING cũ, old/new SECURITY, từ chối trường bí mật, audit local/web qua reboot và firmware. Không backfill giá trị lịch sử thiếu old/new. Firmware thay đổi chỉ được nghiệm thu trên board sau nạp/bảo toàn dữ liệu theo quy trình hiện hành.
