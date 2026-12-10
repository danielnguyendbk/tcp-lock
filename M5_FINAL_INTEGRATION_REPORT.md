# M5 · Chốt tích hợp trước khi nạp TCP Lock

## 1. Tóm tắt

Ngày 10/12/2026, UTC+7. Branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`. Đã kiểm lại hai backup 4 MiB, bố trí layout tránh NVS/SPIFFS gốc, tích hợp provisioning RAM và bền vững, chuẩn bị bootstrap UTC xác thực và profile TLS Lab với phạm vi hẹp. Chưa nạp ứng viên hoặc vận hành AS608 thật trong đợt này.

## 2. Source review và phát hiện

Đối chiếu DOCX, AGENTS, kiến trúc, quyết định, MQTT/API, test plan, tiến độ và báo cáo M5 với code ESP32/transport-probe/sketch TV3, bridge/policy/migration Backend, Simulator, Frontend và hạ tầng. UC-02 yêu cầu hai mẫu và mapping duy nhất. UC-18/NFR-11 yêu cầu cache/clock đáng tin; sau mất điện cần UTC và policy mới. Chưa thấy lý do nghiệp vụ để giữ OTA trong ứng viên hiện tại.

- Callback MQTT queue có mutex và buffer hữu hạn. Task mạng sở hữu session/clock. Khi đóng MQTT, cờ lỗi cũ được reset trước khi epoch điều khiển ở task mạng cập nhật. Intent có cửa sổ nhìn thấy kết nối khả dụng giả. Clock và policy ở gần biên cũng yêu cầu kiểm deadline khi gửi intent.
- Giới hạn MQTT advertised cũ khiến một policy lớn hơn khả năng parse của ứng viên có thể bị broker loại trước khi firmware ghi nhận lỗi. Policy bị loại trong firmware, mất qua queue hoặc HMAC sai có thể để cache cũ còn hiệu lực. Cả hai trường hợp khác nhau về khả năng quan sát.
- Bootstrap USB mất khi cold boot, và reconnect sau khi USB anchor hết 30 phút có thể mắc kẹt dù MQTT đã xác thực giờ trong lần chạy hiện tại. Mỗi lần `Clock::invalidate` đúng với session nghiệp vụ; TLS reconnect cần nguồn bootstrap riêng.
- Tác vụ cảm biến sở hữu UART, thời gian lấy mẫu giới hạn, receipt và journal dùng NVS. Ứng viên chỉ ghi AS608 sau hai lần đọc index occupancy và sau commit trạng thái WRITING. Mất điện giữa Store và commit vẫn là case UNKNOWN cần cách ly. NVS chưa được thử mất điện thật.
- Nghiệp vụ cửa cần test vật lý. Tác vụ network, sensor và control có stack độc lập. Kích thước stack đã cấu hình khác số đo high-water mark. Chưa thể công nhận watchdog, heap thoát rò dài hạn hoặc latency phần cứng chỉ từ build/host.
- `sensor_ok` đang phản ánh AS608. Backend đọc cờ đó làm điều kiện nhận reed trong heartbeat/`door/state`. Migration 0005 và topic `enrollment/ack` giữ đúng phạm vi chức năng đã thống nhất. Không sửa Backend Policy Engine trong đợt này.

## 3. Lỗi đã sửa

- `Client` có cờ sống của phiên riêng, hạ trước khi dừng MQTT. Callback lỗi và cờ sống đều được gate điều khiển. TTL remote vẫn 5 giây, hạn intent còn bị chặn bởi policy expiry.
- Nhận MQTT packet trong phạm vi wire để phát hiện payload quá ngân sách. Drop do chiều dài/fragment/queue hoặc policy không xác thực làm vô hiệu policy hiện hành và thu hồi intent liên quan, có log Serial. Version hợp lệ nhưng không áp dụng được tiếp tục ACK REJECTED theo luồng hiện tại. Gói quá ngưỡng wire mà broker không chuyển sẽ tiếp tục chịu giới hạn lease hiện hành.
- Bổ sung RAM anchor TLS sau clock MQTT xác thực cho reconnect trong cùng boot, tối đa 1 giờ và giới hạn drift bất định. Mỗi phiên MQTT vẫn chạy challenge riêng. Nếu anchor hết hạn, lấy bootstrap mới khi Lab sẵn sàng. Cold boot không dùng anchor từ lần trước.
- Provision cấu hình có schema/kích thước giới hạn, cert phải parse được. Chế độ ghi chỉ chạy với frame opt-in và partition riêng. Bổ sung chẩn đoán không có secret.

## 4. Partition cuối

| Partition | Dải offset, địa chỉ cuối loại trừ | Kích thước / nguồn gốc |
| --- | --- | --- |
| factory | `0x10000–0x150000` | 1.280 KiB, bằng biên app0 gốc và đúng alignment app 64 KiB |
| nvs | `0x150000–0x156000` | 24 KiB, app1 gốc |
| iotdata | `0x156000–0x186000` | 192 KiB, app1 gốc |
| provision | `0x186000–0x18E000` | 32 KiB, app1 gốc |

Firmware chọn factory-only và PHY init mặc định từ firmware. Build tắt phân vùng PHY init riêng và core dump tới flash. Vùng ghi lúc chạy là ba partition NVS mới. Data flash không mở các partition gốc theo tên. Tất cả offset data căn sector 4 KiB.

## 5. Bảo toàn dữ liệu và rollback

Backup gốc đã kiểm lại hai file đủ 4.194.304 byte, cùng SHA-256 `518530df80eb2e3a943a9377f0474b3bcd1884f827ae05e55409e89f7cbe1a47`. Giữ ở AppData Local có ACL. Đợt này không đọc lại COM hay raw flash từ board. Khi nạp, ba vùng ghi file là bootloader tại 0x1000, partition table tại 0x8000 và app tại 0x10000. Các sector NVS mới cần chuẩn bị là `0x150000–0x18E000` (62 sector, erase vùng riêng có phê duyệt), vì bytes app1 cũ có thể là app đang hoạt động. Không suy ra app1 trống từ metadata đã đọc. Vùng NVS gốc, OTA metadata, SPIFFS và coredump gốc nằm ngoài các dải ghi dự kiến. Bootloader/partition table/app0 vẫn bị thay bởi lần nạp. Rollback dùng toàn ảnh đúng board và đối soát riêng template AS608. [Backup](M5_FIRMWARE_BACKUP_REPORT.md) · [Quy trình chi tiết](docs/PREFLASH_M5_9.md)

## 6. Provisioning

Dev dùng USB để gửi JSON và giữ config trong RAM. Standalone yêu cầu frame `persist:true`, `time_host` IPv4 Lab, bỏ `utc`; ESP32 chỉ commit blob hợp lệ vào partition `provision` / namespace `credentials`. Không in frame lên console, dùng cửa sổ UART vật lý lúc boot để cập nhật, giữ config cũ nếu update không hợp lệ. Firmware chưa nhận credential thật. Flash Encryption đang tắt, blob credential có thể đọc ở plaintext trực tiếp từ flash. Có sender dry-run và cờ phê duyệt plaintext riêng. ESP32 khởi động lại qua VIN có thể dùng bản lưu để kết nối sau khi mô hình UTC và mạng Lab được duyệt, triển khai và nghiệm thu. [Cách dùng](docs/PREFLASH_M5_9.md#provisioning-thử-và-lab)

## 7. UTC bootstrap

Chuẩn bị helper Lab UDP 18901 độc lập, chưa bind LAN và chưa tích hợp vào Backend. ESP32 gửi device ID và nonce v4 ngẫu nhiên. Server ký HMAC-SHA256 miền `tcp-lock-utc-v1` ràng buộc ID, nonce và UTC microsecond. Không truyền credential hoặc key. Thiết bị kiểm địa chỉ/port nguồn, khớp nonce, chữ ký hằng thời gian và RTT tối đa 800 ms, tuổi nonce theo thời gian gửi monotonic. Helper giới hạn một IP board được duyệt và không quá hai phản hồi/giây. Nguồn UTC Laptop phải được xác nhận tin cậy. Sau đó ESP32 kết nối MQTT TLS có CA/hostname và hạn cert, chạy MQTT clock challenge theo phiên cho nghiệp vụ. Không dùng SNTP không xác thực. Khi không có nguồn UTC tin cậy, task giữ trạng thái chờ và từ chối cấp quyền phụ thuộc mạng/clock.

## 8. Policy cache và NVS

Giữ MQTT payload 4.096 byte, wire 8.192 byte và parser giới hạn node. Không cắt user/quyền. Giữ version floor bền vững, lease 120 giây, explicit deny và clock validity, APPLIED sau commit/áp dụng. Cơ chế hiện hành vẫn có thể commit policy 8.640 lần/ngày nếu backend đổi phiên bản mỗi heartbeat. Đề xuất TV1 tách revision nội dung khỏi lease để gửi lại lease còn hạn của cùng revision, lưu bền chỉ khi revision đổi. Design cần thống nhất canonical signature, semantics chống rollback, revoke/expiry và tương thích Simulator. Chưa duyệt thay đổi, nên chương trình tiếp tục cơ chế từ bản M5.8. Journal offline vẫn giới hạn 24, batch 10 và xóa sau ACK commit. NVS lỗi, blob hỏng, clock mất hoặc queue đầy chặn grant phụ thuộc vào thành phần lỗi.

## 9. Enrollment và Access Control

Giữ lifecycle 5 giây nhận, mặc định 60 giây hoàn tất, xác minh phiên, proof lưu, NVS receipt, backend reservation/quarantine, ACK và mapping audit một lần. AS608 dùng UART2, không có luồng nhập PIN và không tự mở từ slot match. Kiểm ReadIndexTable về status, độ dài, checksum và address trước khi lưu; driver cảm biến chưa chạy trên module TV3. Slot indexing kiểm capacity zero-based, boundary board thật là test M5.9. Access online chỉ nhận GRANTED gắn đúng request/phiên/deadline; PENDING đòi scan tiếp phía backend. Timeout online không fallback offline. Offline chờ clock/policy hợp lệ mới khi reboot, lưu nhật ký trước grant. Remote không replay sau reconnect. [Enrollment](M5_ENROLLMENT_INTEGRATION_REPORT.md)

## 10. Hardware health

GPIO giữ nguyên AS608 16/17, LCD 21/22, servo 13, reed 4, exit 5, buzzer 23 active-low, keypad hàng 27/14/19/18 và cột 32/33/25/26. Reed debounce 60 ms, Exit 40 ms, servo góc 0°/90°, auto-lock 5 giây hoặc 1,5 giây sau đóng. Chẩn đoán Serial có reset, Wi-Fi/MQTT state, clock, heap/min, stack control/network/sensor và trạng thái NVS, policy, enrollment, độ đầy journal. PWM attach là health driver; lệnh LOCKED/UNLOCKED là trạng thái mong muốn; chưa có phản hồi vị trí chốt. Đề xuất tách AS608 health và reed observation quality khỏi gate backend sau khi TV1 duyệt. GPIO5 ở boot và exit cơ khí là ca bắt buộc khi thử mạch.

## 11. LAN/TLS

Laptop báo `<LAB_HOST_IP>/24` trên Wi-Fi. Cần xác nhận 2,4 GHz, IP ESP32 và client isolation. Overlay giới hạn MQTT TLS vào IP Lab duyệt và giữ TLS loopback/fixture cert hết hạn. Generator có chế độ tạo PKI riêng với SAN IP. MQTT credentials/ACL hardware giữ scope ESP32-001, thêm ACL Enrollment đã triển khai. Giữ DOOR-HW-001, DB 55436, backend 18082 và frontend 5175 loopback. Chỉ dự kiến mở TCP 18887 và UDP 18901 theo IP board. Mọi thay đổi LAN, Windows Firewall, phát hành cert và bật UTC Lab còn chờ phê duyệt. Không bỏ kiểm TLS.

## 12. Kiểm thử

**47/47 hồi quy PASS** gồm 19 backend, 5 MQTT/Simulator qua Mosquitto, 6 simulator offline, 11 Vitest, 4 Chrome mock và 2 Chrome API. Lint/typecheck và build web hai profile đạt. Migration test dùng schema riêng trên PostgreSQL loopback. Hai dịch vụ test còn bind loopback.

**108/108 C++ baseline và 16/16 C++ mới PASS**. Kiểm parser provisioning, HMAC/nonces, domain, RTT, kích thước wire, ký policy sát giới hạn MQTT với nhiều slot/lịch/quyền tạm thời và từ chối quá nhiều cửa sổ. Bốn smoke check Python, UDP loopback với test key và rate limit, cùng Compose overlay config đạt. Hai script PowerShell qua kiểm cú pháp. Verifier mặc định **PASS** khi so hai backup, manifest và bảng phân vùng; COM3 không được mở. Các test chưa đo heap/stack, watchdog, Wi-Fi, TLS hoặc NVS flash thật. Cảnh báo Starlette/pytest cache và Chrome console xuất hiện trong lượt đạt.

## 13. Build và bộ nhớ

**BUILD PASS, exit 0**. ESP-IDF 5.5.2, Arduino ESP32 3.3.5, Xtensa GCC 14.2.0, target `esp32`, image Digest M5.4 và cache bốn thư viện đã duyệt. Docker `--pull never --network none`. `idf.py build`, `size`, `size-components`, kiểm linker, giải mã partition binary và so khớp lockfile/source staging đều đạt. Build xác nhận DIO/40 MHz/4 MiB, PHY init partition tắt, core dump không ghi flash. Cảnh báo dependency gồm FreeRTOS header cũ, initializer Arduino, PSK và constant LCD/biến Servo. Bộ artifact trước được giữ.

| Chỉ số | Giá trị |
| --- | ---: |
| App BIN | 1.070.640 byte (`0x105630`) |
| Factory | 1.310.720 byte (`0x140000`); còn 240.080 byte, khoảng 18% |
| IRAM tĩnh | 95.707/131.072 byte |
| DRAM tĩnh | 50.152/180.736 byte |

[Artifact](firmware/esp32-arduino/integrated/build/final-artifacts) có `build.log`, `size.txt`, `components.txt`, `flasher_args.json`, `partitions.decoded.txt` và `SHA256SUMS`.

| Artifact | SHA-256 |
| --- | --- |
| `bootloader.bin` | `e019d64a218eef09da93ed8b66b752e3a1751d03d4e04e973104f3f94c7ba1f8` |
| `partition-table.bin` | `28024e431122fd109a1c3eae5c148512172fbb0bb0fa9ed77012ff50a1cd4216` |
| `tcp_lock_integrated.bin` | `ffc41547569085f581951600366de6e0cfcfca29581cccbaf5352616ed7d13db` |
| `tcp_lock_integrated.elf` | `5475d425072f2de55935a727fecd02adafa18e5fcc6965c9d3b2b51b1dcf74e2` |

## 14. File thêm và sửa

Đã sửa `integrated/main/{app,embedded,provision}`, CMake, SDK config, partitions, shared `transport-probe/main/iot_client.{cpp,h}`; thêm `codec.{cpp,h}` và `tests/final_test.cpp`. Thêm helper UTC, sender provision, verifier preflash và overlay Compose, mở rộng generator PKI. Cập nhật README, PROGRESS và runbook. Backend, Simulator, Frontend và app TV3 gốc giữ source đầu đợt này. Các thay đổi local có sẵn được giữ.

## 15. Ma trận 19 UC, 13 SC và 13 NFR

Các kết quả laptop theo ma trận và bộ kiểm thử đã chạy. Toàn bộ cột board chỉ nói về firmware ứng viên. Kết quả backup/ROM không xác nhận vận hành ứng viên.

| ID | Bằng chứng và phạm vi | Board |
| --- | --- | --- |
| UC-01 · Quản lý người dùng | **IMPLEMENTED** ở backend/UI baseline, có role, cập nhật/vô hiệu hóa và lưu lịch sử. Code ESP32 dùng user mapping qua policy. | NOT RUN |
| UC-02 · Đăng ký và quản lý vân tay | **IMPLEMENTED / HOST + SIM PASS**. Deadline tách, proof STORED, mapping, retry, quarantine. AS608 thật chưa chạy. | NOT RUN |
| UC-03 · Xác thực và mở cửa | **IMPLEMENTED / HOST TEST PASS** cho PendingAccess online và các kiểm tra grant. AS608 và servo cần chạy cùng backend. | NOT RUN |
| UC-04 · Phân quyền truy cập | **IMPLEMENTED** ở Backend Policy Engine; ứng viên thực thi GRANTED online, bản offline áp deny ưu tiên theo cache. HOST TEST PASS ở lớp offline. | NOT RUN |
| UC-05 · Lịch truy cập | **IMPLEMENTED** ở backend/UI và đánh giá lịch UTC+7 offline; kiểm bao gồm/loại trừ biên trong host C++. | NOT RUN |
| UC-06 · Quyền tạm thời | **IMPLEMENTED** qua policy backend và cache offline. Host kiểm hết hạn và biên UTC có uncertainty. | NOT RUN |
| UC-07 · Tự động khóa | **IMPLEMENTED / HOST TEST PASS** ở `DoorFsm`. Kiểm PWM, reed và chuyện chốt thật ở M5.9. | NOT RUN |
| UC-08 · Trạng thái cửa realtime | **PARTIAL** cho board. Telemetry và đường simulator/backend đã có. Khi AS608 mất UART, cờ health còn ảnh hưởng cập nhật reed phía backend. End-to-end và độ trễ board chưa đo. | NOT RUN |
| UC-09 · Cửa mở quá lâu | **IMPLEMENTED** ở backend/alert M4, buzzer cục bộ 20 giây trong `embedded_loop`. Resolve khi đóng cần nghiệm thu đầu-cuối. | NOT RUN |
| UC-10 · Truy cập trái phép | **PARTIAL** cho board. Backend đánh giá từ chối, thiết bị gửi `fingerprint_id: null` khi NOTFOUND. Cần kiểm các tình huống reed đổi ngoài lần mở hợp lệ và phân biệt với lối thoát từ trong. | NOT RUN |
| UC-11 · Quét sai nhiều lần | **IMPLEMENTED**. Backend M4 có rule/lockout, firmware hiển thị cooldown/buzzer; offline đếm theo cửa sổ simulator. | NOT RUN |
| UC-12 · Access log và Audit Log | **IMPLEMENTED** trong backend; journal/ACK C++ đã host test. Mapping lỗi và mất ACK sau disconnect cần kiểm cùng backend/hardware. | NOT RUN |
| UC-13 · Dashboard admin | **IMPLEMENTED** ở UI/API M1–M4. Hồi quy phân biệt Vitest/Chrome mock và Chrome API. | NOT RUN |
| UC-14 · Remote unlock | **IMPLEMENTED / HOST TEST PASS** kiểm TTL, session, dedup và FSM. ACK EXECUTED báo lệnh PWM, cần kiểm chuyển động chốt/audit khi thử. | NOT RUN |
| UC-15 · Dual Authorization | **IMPLEMENTED**. Backend lưu hai user khác nhau, firmware xử lý PENDING/GRANTED và offline/remote không vượt dual. Cần thử hai ngón đã map trên board. | NOT RUN |
| UC-16 · Adaptive Security / Lockdown | **IMPLEMENTED** ở policy/risk backend, firmware áp policy ký số và offline fail-closed ngoài NORMAL. | NOT RUN |
| UC-17 · Risk-based Anomaly Detection | **IMPLEMENTED** bằng rule backend với sự kiện nguồn. Cần feed sự kiện ESP32 thật. | NOT RUN |
| UC-18 · Offline Access & Re-sync | **IMPLEMENTED / HOST TEST PASS** policy/journal/ACK/restore. Mất điện lúc commit, mạng thật và NVS chưa thử. | NOT RUN |
| UC-19 · Device Health & Heartbeat | **IMPLEMENTED / HOST TEST PASS** telemetry và chuyển phiên. Health PWM là attach, AS608 là verify/UART; chưa có phản hồi chốt vật lý. | NOT RUN |

| Scenario | Bằng chứng và phạm vi | Board |
| --- | --- | --- |
| SC-01 · Truy cập hợp lệ | **HOST TEST PASS** cho GRANTED hợp lệ và đường backend/simulator. Đo thời gian quét đến PWM và dashboard. | NOT RUN |
| SC-02 · Ngoài lịch | **HOST TEST PASS** quyết định lịch/biên; offline `OUTSIDE_SCHEDULE`; online do Backend Policy Engine quyết định. | NOT RUN |
| SC-03 · Vân tay lạ | **PARTIAL**. Có xử lý `fingerprint_id: null` và theo dõi attempt; đầu vào NOTFOUND từ UART thật chưa thử. | NOT RUN |
| SC-04 · Sai ba lần | **PARTIAL**. Rule/cooldown, alert `MULTIPLE_FAILED_ATTEMPTS` và âm tại firmware đã có. Cần một lượt đủ cả buzzer và dashboard. | NOT RUN |
| SC-05 · Cửa mở lâu | **PARTIAL**. `door/state` và logic buzzer, backend alert có code. Giữ cửa mở rồi đóng để xác nhận tạo/resolve cùng correlation. | NOT RUN |
| SC-06 · Quyền tạm thời | **HOST TEST PASS** cho cửa sổ/expiry bảo thủ, bổ sung ca trước, trong và ngay sau 15:00 trên bộ thật. | NOT RUN |
| SC-07 · Remote unlock | **HOST TEST PASS** lớp command/dedup/FSM. UI admin, audit, servo và tự khóa cần kiểm trong cùng phiên. | NOT RUN |
| SC-08 · Thiết bị offline | **HOST TEST PASS** lớp cache/clock/journal. Cần thử mất Wi-Fi ngắn, dashboard stale, quyền valid; sau reboot phải từ chối cho tới UTC/policy mới. | NOT RUN |
| SC-09 · Hai người | **PARTIAL**. C++ kiểm PENDING không mở và GRANTED hợp lệ; backend sở hữu cửa sổ 30 giây và hai user khác nhau; thử hai mẫu thật. | NOT RUN |
| SC-10 · Tự xác nhận hai lần | **PARTIAL**. Backend xử lý identity còn firmware chờ GRANTED; xác minh cùng user dù quét hai ngón khác slot. | NOT RUN |
| SC-11 · Adaptive Security | **PARTIAL**. Rule M4 và mode gate có code. Xác minh HIGH → ELEVATED với chuỗi lỗi thật. | NOT RUN |
| SC-12 · Lockdown | **HOST TEST PASS** gate mode C++, backend có policy/audit. Kiểm reason `LOCKDOWN_ACTIVE` và đường exit trong buổi nghiệm thu. | NOT RUN |
| SC-13 · Offline re-sync | **HOST TEST PASS** vòng đời journal/ACK cùng event ID. Kiểm reconnect, mất ACK, DB ghi một lần và NVS queue giảm sau ACK. | NOT RUN |

| NFR | Bằng chứng và phạm vi | Board |
| --- | --- | --- |
| NFR-01 · <2 giây đến quyết định | **PARTIAL**. PendingAccess chờ tối đa 2 giây; đo từ nhận dạng thật đến quyết định và PWM với Wi-Fi ổn định. | NOT RUN |
| NFR-02 · Dashboard 1–2 giây | **PARTIAL**. Publish door/state khi đổi trạng thái; cần đo end-to-end từ reed tới UI. | NOT RUN |
| NFR-03 · Offline ngắn và log | **HOST TEST PASS** cache/clock/journal. Kiểm NVS/ACK với Wi-Fi thật. | NOT RUN |
| NFR-04 · Auth API, remote chỉ Admin | **IMPLEMENTED** ở backend/API và MQTT thiết bị riêng. Đánh giá end-to-end credential, role và ACL tại lab. | NOT RUN |
| NFR-05 · Dữ liệu vân tay | **IMPLEMENTED**. Firmware gửi slot, backend lưu mapping ID; template thuộc AS608. Enrollment thật đang blocked. | NOT RUN |
| NFR-06 · Access log không sửa qua UI | **IMPLEMENTED** trong API/UI baseline, audit tách trạng thái command. | NOT RUN |
| NFR-07 · Command ID/ACK/timeout | **HOST + SIM PASS**. Remote TTL, mapping Enrollment và re-sync proof. Đầu ra servo/AS608 chưa nghiệm thu. | NOT RUN |
| NFR-08 · Demo bằng policy cục bộ | **PARTIAL**. Offline cache và UDP bootstrap đã host-test. Standalone, nguồn cấp và Lab TLS chưa chạy. | NOT RUN |
| NFR-09 · Heartbeat/last_seen/health | **HOST TEST PASS** telemetry; cần đo TTL, stale, reconnect và mất sensor. | NOT RUN |
| NFR-10 · Door/device ID | **IMPLEMENTED** ở schema MQTT/backend; profile hiện dùng một board/một cửa. | NOT RUN |
| NFR-11 · Fail-secure | **HOST TEST PASS** với clock/cache/policy/load lỗi, xác nhận egress cơ khí với TV3. | NOT RUN |
| NFR-12 · Idempotency | **HOST TEST PASS** UUID command, receipt, re-sync ACK. Kiểm DB một bản ghi và tác động servo khi broker retry thực. | NOT RUN |
| NFR-13 · Risk giải thích được | **IMPLEMENTED** ở backend rule-based, cần đối chiếu chuỗi event nguồn trên UI khi thử board. | NOT RUN |

## 16. Quyết định kỹ thuật

Bố trí factory bằng biên app0 để không ghi sang app1; dùng đầu app1 cho NVS mới và bỏ PHY riêng. Chọn UDP HMAC nhẹ cho thiết kế Lab độc lập; yêu cầu IP xác định và sender vật lý UART. Giữ write semantics policy trong khi chờ TV1. Tách trạng thái sống của phiên khỏi cờ sự cố transport.

## 17. Các phê duyệt còn cần

1. Duyệt phạm vi erase 0x150000/0x3E000, một lần nạp theo manifest và cách phục hồi app1; xác nhận chuyển nguồn theo TV3 trước nghiệm thu trên mô hình.
2. Duyệt lưu credential plaintext trên board nếu cần standalone.
3. Duyệt mô hình UTC Lab và phạm vi LAN/Firewall TCP 18887, UDP 18901 theo IP laptop/ESP32 cụ thể; cấp chứng chỉ SAN theo địa chỉ đã chốt.
4. TV1 duyệt riêng nếu muốn đổi semantics health/policy để tách reed khỏi AS608 hoặc giảm ghi theo revision/lease. Hai đề xuất được giữ ngoài phần thay đổi này.

## 18. Hướng dẫn flash

Chạy verifier mặc định dry-run, chỉ đọc chip khi đã xác định COM3. Sau phê duyệt riêng, dùng các dải và file theo manifest, xác minh kết quả boot trước khi gắn tải. [Runbook từng bước](docs/PREFLASH_M5_9.md#kiểm-tra-trước-khi-ghi)

## 19. Kịch bản M5.9

Một lần nạp đã duyệt, test USB và transport trước, sau đó tắt nguồn để chuyển sang VIN theo TV3. Thử cold boot, UTC/TLS positive/negative, heartbeat/clock/reconnect, timed enroll/slot conflict/power loss, access normal/dual/lockdown, exit/reed/servo/buzzer, offline cache và re-sync. Ghi log đã lọc, high-water mark và latency. Đi theo thứ tự tại [runbook M5.9](docs/PREFLASH_M5_9.md#trình-tự-nghiệm-thu-sau-một-lần-nạp).

## 20. GO / NO-GO

**GO cho review artifact và quy trình pre-flash. NO-GO cho thao tác ghi, erase hoặc mở LAN trong lượt này.** Điều kiện của bước ghi là phê duyệt scope app1 và các thao tác nạp; điều kiện standalone là phê duyệt lưu credential, UTC Lab, phạm vi LAN/TLS và nghiệm thu mạch. Chưa tuyên bố HARDWARE TEST PASS.
