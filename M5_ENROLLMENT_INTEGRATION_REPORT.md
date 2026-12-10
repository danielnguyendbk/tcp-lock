# M5 · Tích hợp vòng đời đăng ký vân tay

Ngày 10/12/2026 (UTC+7). Branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`. Phạm vi Backend được TV1 phê duyệt gồm vòng đời Enrollment, mapping và xử lý mất đồng bộ liên quan. UC-02 của DOCX yêu cầu hai lần lấy mẫu theo cảm biến, liên kết duy nhất với người dùng và xử lý lỗi/mất kết nối. [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx)

## Kết quả và giới hạn

- **BACKUP PASS**. Hai lượt đọc ESP32 4 MiB trùng SHA-256. Bảng phân vùng gốc có SPIFFS chồng vùng NVS của ứng viên. Đây là điều kiện cần giải quyết trước khi nạp. [Báo cáo backup](M5_FIRMWARE_BACKUP_REPORT.md)
- **IMPLEMENTED**. Enrollment đi qua backend, MQTT, frontend, simulator và ứng viên firmware. Nhận lệnh trong 5 giây. Hoàn tất mặc định trong 60 giây kể từ lúc tạo lệnh. Remote Unlock vẫn dùng một hạn 5 giây.
- **HOST TEST PASS** cho 94 kiểm tra C++ đã có và 14 kiểm tra bổ sung. Baseline 44 ca và 3 ca bổ sung MQTT/UI đạt trên laptop.
- **NOT RUN** trên AS608 thật. Đợt này chỉ đọc flash gốc và build artifact. Chưa nạp flash, đổi eFuse, xóa template, mở LAN, thay Firewall hoặc đẩy code.

## Nguyên nhân và vòng đời mới

Ở bản M5.5B–M5.8, backend dùng cùng `expires_at` cho nhận lệnh và ACK hoàn tất. Firmware TV3 phải chờ đặt ngón, nhấc ngón, quét lần hai, so mẫu, tạo model và ghi vào AS608. Nếu mẫu đã lưu sau giây thứ năm, backend vẫn từ chối completion, gây nguy cơ có template mà không có mapping.

| Pha | Xử lý |
| --- | --- |
| Tạo lệnh | Admin đã xác thực chọn user và slot. Backend kiểm thiết bị online, sensor health, user đang hoạt động, slot chưa map hoặc còn bị khóa. HTTP `requestId` idempotent. DB đặt reservation trước khi publish, lưu phiên gốc. |
| Tiếp nhận | MQTT `expires_at` sau 5 giây, `complete_by` theo `TCP_LOCK_ENROLLMENT_SECONDS`, mặc định 60 giây (phạm vi 10–120). Firmware/simulator lấy mốc từ chính command. Firmware kiểm session, timestamp, clock, capacity và lưu receipt cùng journal. `ACCEPTED` biểu thị đã tiếp nhận trong hạn. |
| Lấy mẫu | Task UART duy nhất sở hữu AS608. LCD hướng dẫn đặt tay, nhấc tay và đặt lại. Cho thử lại khi mẫu chất lượng thấp hoặc hai mẫu không khớp. Task mạng, FSM, reed switch, Exit Button, auto-lock và buzzer vẫn có vòng xử lý riêng. Enrollment không sinh intent mở khóa; một lần chạm mới được yêu cầu sau khi kết thúc. |
| Lưu | Ứng viên đọc index occupancy kiểu ReadIndexTable `0x1F` trước khi lấy mẫu và trước Store, kiểm loại gói, địa chỉ và checksum. Nếu chưa chứng minh slot trống, không ghi. Ghi journal WRITING trước lệnh Store. Kết quả EXECUTED yêu cầu phản hồi AS608 thành công, còn hạn, và proof STORED đã commit NVS. Deadline runtime giữ dư địa cho clock uncertainty và phản hồi UART. |
| Công nhận | Backend kiểm người dùng, phiên gốc, slot, timestamp và trạng thái reservation, sau đó commit mapping và audit một lần. Frontend hiển thị `ACCEPTED` đang đăng ký, chỉ dùng `EXECUTED` để báo đã liên kết. `FAILED` và `TIMEOUT` có reason. |

Nguồn triển khai [Backend commands](tcp-lock-Backend/app/mqtt/commands.py) · [MQTT Contract](docs/MQTT_CONTRACT.md#đăng-ký-vân-tay) · [API](docs/API_ENROLLMENT.md) · [Task AS608](firmware/esp32-arduino/integrated/main/embedded.cpp) · [Enrollment ledger](firmware/esp32-arduino/integrated/main/access.cpp)

## Đối soát và idempotency

| Tình huống | Xử lý cuối |
| --- | --- |
| Mất ACK cuối sau khi AS608 đã lưu | Thiết bị giữ bằng chứng STORED. Sau đăng nhập MQTT mới và heartbeat được xác nhận, gửi lại `command/ack` với envelope phiên hiện tại, timestamp mới và proof phiên gốc. Backend commit một lần rồi gửi `enrollment/ack` cho ID/phiên gốc. Dọn journal sau khi ACK khớp và commit cục bộ thành công. |
| Mất Wi-Fi trước khi ghi hoặc reboot lúc lấy mẫu | Hủy lấy mẫu. Không tự tiếp tục lệnh cũ. Khi còn journal, báo FAILED/UNCHANGED. Có thể giải phóng reservation sau khi backend ghi nhận. |
| Mất nguồn trong khoảng gửi Store mà chưa ghi STORED | Trạng thái NVS WRITING được phục hồi thành FAILED/UNKNOWN. Backend cách ly slot. Không suy luận thành công chỉ từ việc slot có dữ liệu. |
| Backend timeout trước khi nhận kết quả | Reservation vẫn giữ để tránh cấp lại slot khi chưa biết cảm biến đã ghi gì. Proof hợp lệ về thời điểm tiếp nhận/lưu có thể hoàn tất sau timeout. Kết quả đến muộn mà không có proof hợp lệ bị từ chối. Nếu thiết bị chưa hề nhận command và không có journal trả kết quả, slot giữ RESERVED cho đến khi có đối soát bảo trì. |
| User bị vô hiệu hóa | API đánh dấu các reservation liên quan khi giữ khóa user. Completion kiểm lại user và dấu hủy, kể cả user được bật lại trước khi proof tới. Mẫu có thể còn trong AS608, nhưng backend không map và cách ly slot nếu đã lưu hoặc chưa rõ. |
| Slot có mẫu, capacity ngoài phạm vi hoặc sensor lỗi | Từ chối. Slot đã có mẫu hoặc không xác minh được occupancy được cách ly ở backend khi nhận evidence. Slot chưa tác động có thể được giải phóng. |
| Duplicate command hoặc duplicate ACK | Firmware dùng receipt bền vững và một ledger. Simulator dùng receipt SQLite và virtual slot. Backend dùng command ID, khóa slot theo thiết bị, unique mapping theo device/slot, trạng thái terminal và ID khớp để tránh tạo mapping/audit lần hai. |

AS608 giữ template. Backend nhận ID, timestamp và kết quả. Với slot cách ly, TV1/TV3 cần đối soát command, thiết bị, user, slot và hồ sơ cảm biến tại chỗ trước bất kỳ giải phóng hay xóa mẫu nào. Ứng viên và API không tự xóa hoặc tự cấp quyền. Giới hạn giao tiếp hardware cần thử gồm hỗ trợ ReadIndexTable, quy ước capacity/slot của module TV3, checksum trên UART, LCD và nguồn thực.

## Migration và cấu hình

Alembic `0005_enrollment_lifecycle` thêm hai cột nullable trong `device_commands`: `enrollment_deadline`, `enrollment_slot_state`, và unique index một phần trên `(device_id, fingerprint_id)` cho RESERVED/QUARANTINED. Không sửa dữ liệu/mapping cũ. Lệnh ENROLL cũ thiếu lifecycle có thể timeout theo mốc gốc; không công nhận kết quả legacy thiếu proof. Backend, simulator/ESP32 và ACL phải nâng đồng bộ để đăng ký. Đặt biến trong tiến trình backend trước khi chạy API để đổi mặc định. Dùng `alembic upgrade head` trong môi trường được duyệt. PostgreSQL test chạy migration qua fixture pytest.

ACL tĩnh và generator hardware chỉ thêm quyền backend gửi và thiết bị nhận `enrollment/ack` đúng prefix. Chuẩn bị ACL hardware từ generator khi sắp chạy lab, giữ credential local có sẵn. Chưa khởi động profile LAN/TLS hoặc thay config hệ thống. [Migration](tcp-lock-Backend/alembic/versions/0005_enrollment_lifecycle.py) · [ACL](tcp-lock-Infra/mosquitto/acl)

## File thêm và sửa

| Thành phần | Thay đổi |
| --- | --- |
| Backend | `app/mqtt/commands.py`, `bridge.py`; `app/models/mqtt.py`; `app/api/device.py`, `access.py`; `alembic/versions/0005_enrollment_lifecycle.py`; `tests/test_mqtt.py`. |
| Firmware | `integrated/main/access.{cpp,h}`, `app.cpp`, `embedded.{cpp,h}`, `tests/integration_test.cpp`; shared `transport-probe/main/iot_client.{cpp,h}` và `iot_wire.cpp`. |
| Simulator | `src/tcp_lock_sim/device.py`, `storage.py`. |
| Frontend | `src/types/access.ts`, `components/ui.tsx`, `pages/Dashboard.tsx`, `pages/Modules.tsx`, `styles.css`; test phản hồi enrollment. |
| Infra và docs | `mosquitto/acl`, `scripts/init-hardware-env.py`, README, PROGRESS, DECISIONS, MQTT_CONTRACT, API_ENROLLMENT, UI_SPEC, TEST_PLAN và hai báo cáo đợt này. |

Sketch TV3, GPIO, partition CSV ứng viên và toolchain được giữ nguyên. Các thay đổi đã có trước đợt này vẫn hiện trong Git status.

## Hồi quy và kiểm thử mới

| Cấp kiểm thử | Kết quả |
| --- | --- |
| Baseline backend | 19 pytest trên PostgreSQL test với migration 0005. |
| Baseline MQTT | 3 ca thật qua Mosquitto/Backend/Python Simulator. Có hồi quy Remote Unlock, expiry/ACL và policy. |
| Baseline simulator | 6 pytest offline. |
| Baseline frontend | 10 Vitest, 4 Chrome mock, 2 Chrome FastAPI/PostgreSQL. Lint, typecheck, build mock và build API đều đạt. |
| Baseline C++ | 31 clock + 25 telemetry + 38 regression, bao gồm kiểm capacity theo chức năng mới và giữ nguyên hiệu lực kiểm timeout. |
| Enrollment mới | 14 kiểm tra C++ (parser, deadline, TTL Remote, ghi journal và chống song song, reboot, ACK/idempotency); 2 ca MQTT/Simulator thật mở rộng; 1 Vitest cho trạng thái UI. Tổng C++ 108. |
| Board | Đã kiểm USB, JEDEC/security và backup. Enrollment, bộ nhớ runtime, UART với AS608, điện áp, relay/servo và latency chưa chạy trên board. |

Hai ca MQTT mới dùng PostgreSQL test, Mosquitto loopback và Simulator. Chúng kiểm enrollment hơn 5 giây trong khi heartbeat vẫn chạy, kết quả mất khi disconnect rồi phục hồi qua lần mở simulator tiếp theo với cùng SQLite, ACK sai phiên/thiếu proof, duplicate, timeout nhận/hoàn tất, slot có mẫu, mất sensor và user đã bị vô hiệu hóa giữa quy trình. C++ kiểm thêm lỗi ghi và các điểm reboot trước/sau thao tác Store. Bằng chứng simulator về một mapping và audit; không có thao tác sensor thật trong các ca này.

Đã chạy `ruff check`, `pytest -m "not mqtt"`, `pytest -m mqtt` tại backend, `pytest -q` tại simulator, `npm.cmd run lint`, `typecheck`, `test`, `build`, `test:ui`, `build:api`, `test:ui:api`. Bộ backend/MQTT dùng schema mới trong `tcp_lock_test` để cách ly dữ liệu test tồn tại từ lượt trước. Dùng `--basetemp` trong thư mục build tránh lỗi quyền tạm Windows. Chrome API dùng URL test loopback mặc định theo guard của Playwright. Có cảnh báo Starlette TestClient, pytest không ghi được cache Simulator và Chrome NO_COLOR trong các lượt đạt. C++ biên dịch g++ C++17 cùng mã Access/Clock/Wire/Telemetry, cJSON và OpenSSL với `-Wall -Wextra -Werror -pedantic`. Giữ hai service test PostgreSQL/Mosquitto trên loopback; không xóa schema, DB hoặc volume.

## Build và artifact

Dùng image `espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99` đã có, ESP-IDF 5.5.2, Xtensa GCC 14.2.0, Arduino ESP32 3.3.5 và lock probe. Bốn gói đã xác minh giữ ở cache (Adafruit 2.1.4, ESP32Servo 3.2.1, Keypad 3.1.1, LiquidCrystal I2C 1.1.2). Docker chạy target `esp32`, `--pull never --network none`, staging file trong Linux, xuất ra `firmware/esp32-arduino/integrated/build/enrollment-artifacts`. Dùng lệnh build trong báo cáo tích hợp, với output dir đổi thành `enrollment-artifacts` để giữ bộ artifact trước đợt này. Đã chạy `idf.py -D IDF_TARGET=esp32 -D SDKCONFIG=/tmp/tcp-lock/integrated/build/sdkconfig.integrated build`, `idf.py size`, `idf.py size-components`, giải mã partition bằng `gen_esp32part.py` và kiểm lockfile. [Quy trình build và checksum thư viện](M5_5B_TO_M5_8_INTEGRATED_FIRMWARE_REPORT.md#17-kết-quả-build-và-bộ-nhớ)

**BUILD PASS, exit 0**. So sánh source staged của MQTT client và `app.cpp` với source workspace. Hai thư mục artifact cũ/mới giữ riêng và được Git-ignore.

| Thông số | Bản build cuối |
| --- | ---: |
| Binary app | 1.058.528 byte (`0x1026E0`); số công cụ size trước padding là 1.058.415 byte |
| Factory app | 1.966.080 byte |
| Còn lại | 907.552 byte (`0xDD920`, 46%) |
| IRAM | 95.611/131.072 byte (72,95%) |
| DRAM tĩnh | 49.592/180.736 byte (27,44%) |
| Flash Code / Data | 790.024 / 155.788 byte |

| File trong [enrollment-artifacts](firmware/esp32-arduino/integrated/build/enrollment-artifacts) | SHA-256 |
| --- | --- |
| `tcp_lock_integrated.bin` | `97d18161e9b60529d3ac34e76e5f16c1347339cdeea825f936dbcc650e2016d3` |
| `tcp_lock_integrated.elf` | `1021ba92b32b9ce765005e62afb8971d52d98710e57a9fcafa57883f242b7038` |
| `bootloader.bin` | `d31b56963ee9b652dcbe110016ba4123e02e76f4f4351d86017ae4a32d17690c` |
| `partition-table.bin` | `8ba8103b1634d6d58b694bbed08e5d768246a74877770e2805ad984f99ec8862` |

Cảnh báo dependency gồm header FreeRTOS cũ, field initializer ở Arduino Wi-Fi/I2S, PSK trong `NetworkClientSecure`, constant deprecated của LCD và biến không dùng trong ESP32Servo. Phân vùng có cùng SHA-256 với ứng viên trước. `flasher_args.json` khai DIO, 4 MiB, 40 MHz và offsets bootloader `0x1000`, partition `0x8000`, app `0x10000`. Với binary hiện tại, app kết thúc tại `0x1126E0` exclusive, trong `app0` gốc. `partitions.decoded.txt` xác nhận hai vùng NVS ứng viên vẫn nằm trong SPIFFS gốc. [Đối chiếu toàn bộ dải flash](M5_FIRMWARE_BACKUP_REPORT.md#bảng-phân-vùng-gốc-và-ứng-viên)

## Điều kiện trước flash và rollback

1. Chốt với TV3 vùng dữ liệu gốc cần giữ, đặc biệt SPIFFS xung đột với NVS mới. Duyệt lại `flasher_args.json` và bảng partition trước khi nạp. Xác minh hai bản backup cục bộ, đúng board/COM3, nguồn cách ly và hash artifact. Xin phê duyệt flash riêng.
2. Chốt provisioning UART khi chạy VIN, trusted UTC sau mất nguồn và TLS/ACL lab. Chỉ thay Firewall/LAN sau phê duyệt tương ứng. Kiểm cảm biến thật, hai mẫu, mất điện gần lệnh Store, trường hợp slot có mẫu và khả năng đọc index. Nghiệm thu heartbeat, Wi-Fi, reed, exit, auto-lock và cảnh báo khi đang enroll.
3. Nếu cần rollback ESP32, dùng bản raw đã xác minh cho đúng board, giữ thông số header gốc và phục hồi toàn flash theo phê duyệt riêng. Việc này không phục hồi template AS608. Nếu các mẫu đã đổi khi chạy ứng viên, TV3 phải xác minh lại trước khi vận hành sketch gốc. Rollback backend cân nhắc export/giữ lịch sử reservation trước `alembic downgrade 0004`; downgrade bỏ dấu reservation, deadline và index, không xóa mapping đã commit. Chỉ chạy sau khi đối soát enrollment đang dở và tạm dừng phát lệnh đăng ký. [Bản đồ flash và rollback](M5_FIRMWARE_BACKUP_REPORT.md)

## Blocker giữ lại ngoài Enrollment

| Blocker | Trạng thái |
| --- | --- |
| USB sang VIN | Thiết kế UART 3,3 V không cấp nguồn cần TV3 xác nhận dây và luồng provisioning độc lập. |
| UTC sau mất nguồn | Credential và bootstrap vẫn ở RAM. Cần nguồn UTC đáng tin và kiểm sau cold boot. |
| LAN/TLS | Chưa mở LAN. Cần phê duyệt, SAN đúng, TLS listener/ACL scoped và kiểm Wi-Fi thực. |
| Giới hạn policy | Payload ESP32 vẫn 4096 byte; cần đo nhiều user/lịch và hành vi cache quá cỡ. |
| Ghi NVS policy | Backend vẫn tạo policy version mỗi heartbeat. Cần đo wear và chốt tần suất cùng TV1. |
| Health | `sensor_ok` đang phản ánh AS608 nhưng backend dùng cho vị trí reed. `actuator_ok` cho biết PWM attach, chưa đo vị trí chốt. Hai vấn đề thuộc mốc nghiệm thu riêng. |

Dừng đợt này sau báo cáo, kiểm thử và build. Mọi thao tác nạp hoặc thay đổi nguồn phải thuộc lượt được người dùng duyệt tương ứng.
