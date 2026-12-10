# M5.9 · Flash và nghiệm thu trên ESP32

## Trạng thái triển khai

Lần kiểm tra 10/12/2026 (UTC+7), branch `feature/arduino-iot-integration` tại `ceb32a7a95297c590a4802069f6da5f72fd14796`. Baseline M5 Final ghi 47 ca hồi quy và 124 kiểm tra C++ đạt; đây là kết quả laptop. [Báo cáo Final](M5_FINAL_INTEGRATION_REPORT.md)

| Hạng mục | Kết quả M5.9 |
| --- | --- |
| Erase và nạp ESP32 | **PASS** · Đã nạp một lần sau phê duyệt A/D. Esptool kiểm hash cả ba vùng ghi; boot log xác nhận app tại `0x10000`. |
| Provisioning | **PASS cho lưu và đọc lại qua USB** · Sau phê duyệt B và cho phép lấy profile Wi-Fi Lab đã lưu cục bộ, gửi từ RAM. Board báo `PROVISION_SAVED` và sau reset báo `PROVISION nvs=1 saved=1`. |
| LAN/TLS/UTC | **PASS** · ESP32 nhận DHCP trên 2,4 GHz, giao tiếp với laptop 5 GHz và đạt UTC/TLS/MQTT. Sau khi đấu toàn mạch và cấp adapter, Dashboard nhận Heartbeat và Policy Sync của board thật. TCP/UDP giới hạn đúng IP board. |
| Ngoại vi và nghiệp vụ | **PARTIAL** · Đã kiểm LCD khởi động, Exit, servo, reed, buzzer, enrollment và SC-01 trên firmware đang chạy. Xem ma trận bên dưới. |
| Heap/stack/watchdog/latency | **PARTIAL** · Có số đo USB tại giai đoạn Wi-Fi. Latency, watchdog dài hạn và tải thật chưa đo. |

Phê duyệt thực tế: người dùng duyệt **A, B, C**, xác nhận **D** (board USB-only, ngắt ngoại vi/adapter/VIN) và cho phép đọc credential của Wi-Fi Lab laptop đang dùng. Phạm vi C chỉ áp dụng cho đúng IP của ESP32 đã xác minh.

## Pre-flash đã kiểm

- **PASS** · `verify-preflash.ps1` chạy ở chế độ mặc định, không có `-ReadChip`. Xác minh hai backup đúng 4.194.304 byte và SHA-256 `518530df80eb2e3a943a9377f0474b3bcd1884f827ae05e55409e89f7cbe1a47`, manifest bốn artifact, offsets, DIO/40 MHz/4 MiB và decoded layout.
- **PASS** · Kiểm app theo hash ghim M5.9 `ffc41547569085f581951600366de6e0cfcfca29581cccbaf5352616ed7d13db`. Đọc trực tiếp partition table binary, đối chiếu checksum, alignment, ranh giới partition và kích thước từng file. Đây là hash artifact đích.
- **PASS** · Sau xác nhận USB-only, chạy `verify-preflash.ps1 -ReadChip` và đọc các word cờ bảo mật qua ROM. COM3/CH340, ESP32-D0WD-V3 rev v3.1, 4 MiB và JEDEC `68:4016` khớp; Secure Boot v1/v2 và Flash Encryption tắt, UART download khả dụng. [Báo cáo sao lưu](M5_FIRMWARE_BACKUP_REPORT.md)

| File thực trong `final-artifacts` | Byte ghi `[đầu, cuối)` | Dải sector có thể bị erase theo file `[đầu, cuối)` |
| --- | --- | --- |
| `bootloader.bin` | `0x1000–0x76C0` | `0x1000–0x8000` |
| `partition-table.bin` | `0x8000–0x8C00` | `0x8000–0x9000` |
| `tcp_lock_integrated.bin` | `0x10000–0x115630` | `0x10000–0x116000` |

Erase riêng **`0x150000`, length `0x3E000`** thành công trong 1,0 giây. Esptool 4.5.1 ghi lần lượt 26.304, 3.072 và 1.070.640 byte (baud 460800), xác minh hash cho từng mục và hard-reset. Các sector ghi khớp bảng trên. Boot ESP-IDF 5.5.2 báo board v3.1 và nạp factory từ offset `0x10000`. Bảng boot liệt kê đủ `factory`, `nvs`, `iotdata`, `provision`. Binary đã xác minh lên board trong lần nạp này có SHA-256 `ffc41547569085f581951600366de6e0cfcfca29581cccbaf5352616ed7d13db`. Log đã lọc nằm trong `final-artifacts/m5_9-flash-log.txt`, `m5_9-boot-log.txt` và `m5_9-standalone-config-boot.txt` (Git-ignore).

Lần provision đầu board trả `PROVISION_INVALID`. Kiểm cùng parser C++ trên host, chuẩn hóa PEM một dòng JSON và thử lại thành công. Chưa cô lập nguyên nhân chính xác của lần từ chối đầu tiên. Sender hiện chuẩn hóa PEM và hỗ trợ gửi frame từ RAM, không tạo file secret. Mẫu USB khi chờ Wi-Fi báo free heap 213.852 B, min heap 213.420 B, network stack high-water 8.004 B và sensor stack high-water 1.896 B, NVS IoT `1/1/1` và journal `0/24`. Chưa nghiệm thu AS608 hoặc watchdog dưới tải.

## Phạm vi Lab đã gửi xin phê duyệt

Laptop báo Wi-Fi `<LAB_HOST_IP>/24`. PostgreSQL 55436 đã migrate `0005 (head)`, registry xác nhận ESP32-001 / DOOR-HW-001. API `18082` và Vite `5175` chỉ bind loopback, đều trả health OK. Kiểm ACL hardware có `enrollment/ack` đúng chủ thể. Chứng chỉ SAN `localhost` và `<LAB_HOST_IP>` cùng CA Lab đã tạo cục bộ. TLS loopback 18887 đạt handshake theo cả hai SAN và từ chối hostname sai (62) cùng CA sai (20). Kiểm đồng hồ host lệch khoảng hai giây so với công cụ UTC trong cùng lượt; truy vấn trạng thái W32Time trong sandbox bị từ chối. Chưa xác nhận UTC bootstrap hoặc MQTT trên board.

Auto-review từ chối cấu hình có thêm listener hết hạn TCP 18888 vì ngoài phạm vi C. Đã thay bằng cấu hình riêng chỉ chạy 18887 loopback; bài thử cert hết hạn chưa chạy, cần phê duyệt riêng nếu muốn bật fixture đó. Băng tần 2,4 GHz, client isolation, định tuyến và IP ESP32 còn cần xác minh trước khi mở đúng TCP 18887 và UDP 18901 cho board. Chưa mở LAN hay sửa Firewall.

## Tiếp quản sau Copilot · chẩn đoán Wi-Fi

- Đã kiểm Git branch/HEAD, thời điểm file và hai bộ artifact. Copilot đã tạo `wifi-diagnostic-artifacts/tcp_lock_integrated.bin` (1.071.392 byte). `esptool verify_flash` ở `0x10000` từ chối bản final cũ và **khớp bản chẩn đoán** với SHA-256 `109ed4f9163c072f509667530cef0eeededf0af883aefec0aa44494dcab1dc1b`. Đây là hash ứng dụng thực đang chạy. Có log chẩn đoán trong binary và trên board. Chưa đối chiếu được bản source riêng mà Copilot dùng để build. Không nạp lại trong lượt tiếp quản.
- Sau reset qua USB, board báo `PROVISION nvs=1 saved=1`, khởi tạo event handler chẩn đoán và báo `disconnected reason=201` nhiều lần. Không có `associated` hoặc `got_ip` trong cửa sổ lấy log. Theo ESP-IDF, 201 là `NO_AP_FOUND`, lỗi trước association/DHCP. [Mã nguyên nhân ESP-IDF 5.5.2](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/api-guides/wifi.html#wi-fi-reason-code)
- Windows đang nối Wi-Fi tại 5 GHz, kênh 149, WPA2-Personal/CCMP. Lần quét hiện tại không thấy SSID đã chọn trên 2,4 GHz. ESP32-D0WD-V3 chỉ hỗ trợ Wi-Fi 2,4 GHz. Bằng chứng chỉ ra board không thấy AP tương thích, chưa xác nhận router đang tắt 2,4 GHz hay tên mạng băng 2,4 GHz khác. Đã đề nghị người dùng bật 2,4 GHz trên cùng LAN hoặc chọn mạng Lab 2,4 GHz. [Thông số Espressif](https://products.espressif.com/product-selector)
- Laptop vẫn dùng `<LAB_HOST_IP>`. PostgreSQL hardware, API, Dashboard và broker TLS chỉ bind loopback. API health/Frontend health đều OK. DB ghi `online=false`, `last_seen=null`, `heartbeat_at=null`, `applied_policy_version=0`. Chưa xác minh IP ESP32, chưa mở listener LAN/Firewall và chưa đấu ngoại vi. Sau khi có IP từ log `WIFI_DIAG got_ip`, tiếp tục UTC/TLS/MQTT thật trước khi chuyển sang VIN.

## Lab dùng hai băng tần

- Người dùng xác nhận router có Wi-Fi 2,4 GHz riêng. Laptop tiếp tục dùng 5 GHz kênh 149 tại `<LAB_HOST_IP>`. Người dùng nhập profile 2,4 GHz ẩn qua PowerShell; mã DPAPI tạm được xóa sau khi gửi thành công qua COM3. Không lưu credential trong repo. Lần gửi đầu trả `PROVISION_INVALID`; frame sau đó qua parser host và được gửi theo các khối nhỏ trong một dòng UTF-8, nhận `PROVISION_SAVED`. Chưa cô lập nguyên nhân từ chối đầu tiên.
- Sau reset USB, board khôi phục cấu hình và báo association kênh 5, `auth=3`, DHCP `<ESP32_IP>/24` qua gateway `<LAB_GATEWAY_IP>`. Laptop 5 GHz ping board 2,4 GHz đạt 2/2. Firewall chỉ cho board này vào TCP 18887 và UDP 18901 trên Wi-Fi `<LAB_HOST_IP>`, có quy tắc chặn địa chỉ nguồn khác tại hai cổng. Mosquitto TLS bind `127.0.0.1:18887` và `<LAB_HOST_IP>:18887`; UTC UDP chỉ bind `<LAB_HOST_IP>:18901` và trả lời peer `<ESP32_IP>`. PostgreSQL, API và Dashboard giữ loopback. Không mở 18888.
- Board đi qua `state=3/fault=3` rồi về backoff `state=1/fault=4`; Dashboard chưa có heartbeat trong phép thử này. Nguồn ESP-MQTT trong SDK 5.5.2 từ chối CONNECT Maximum Packet Size khi vượt buffer nhận. Ứng dụng công bố 8.448 byte, trong khi chưa cấp `mqtt.buffer.size` và thư viện mặc định 1.024 byte. Lỗi xảy ra trước khi client MQTT được khởi động. Đã đồng bộ buffer nhận với giới hạn công bố, đặt buffer gửi riêng và đưa chẩn đoán Wi-Fi/MQTT không chứa credential vào source. [Tham chiếu ESP-MQTT](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/api-reference/protocols/mqtt.html)
- Bộ kiểm thử C++ trên laptop chạy lại **124/124 PASS**; hai backup và artifact gốc kiểm lại đạt. Build sửa buffer đạt, app 1.071.296 byte tại `m59-mqtt-buffer-artifacts/tcp_lock_integrated.bin`, SHA-256 `13cf00ed80cd0a3066e1ab1ee5d8b82c8d3f97ca1403eaa7941e68c4ff6a7da4`. Dải sector dự kiến `[0x10000, 0x116000)`, nằm hoàn toàn trong factory. Đã xin phê duyệt ghi app-only và xác nhận USB-only.
- Người dùng đã phê duyệt app-only và xác nhận board chỉ nối USB. Esptool ghi đúng 1.071.296 byte tại `0x10000`, hash verified, sector đến `0x116000` exclusive. Bootloader, partition table, NVS/IoT/provision nằm ngoài phạm vi ghi. SHA-256 trên là app đã ghi; log ở `m59-mqtt-buffer-artifacts/m5_9-app-only-flash.txt`.
- **PASS các lớp transport với USB-only**: `PROVISION nvs=1 saved=1`; DHCP vẫn `<ESP32_IP>`; log qua state UTC (3), TLS (4), SUBACK (5), clock MQTT (6) và ready (7), `clock=1`. Điều này xác nhận trao đổi giữa laptop 5 GHz và board 2,4 GHz. Mẫu ready báo free heap 160.928 B, min heap 152.768 B, stack high-water network 8.012 B, sensor 1.888 B và control 6.588 B. Log: `m59-mqtt-buffer-artifacts/m5_9-app-first-boot.txt`.
- **Heartbeat/Policy Sync đang chờ trạng thái phần cứng ban đầu**. Board trần kéo GPIO4 HIGH, FSM chưa có lệnh actuator và telemetry yêu cầu trường này để phát heartbeat. Chưa báo Dashboard ONLINE. Đã yêu cầu thử riêng reed thật với nam châm ở vị trí đóng, USB-only và servo rời, nhằm kiểm heartbeat mà chưa cấp VIN. NVS/provision được phục hồi sau lần nạp/reset; phép thử reconnect có heartbeat sau reset còn chờ.
- Người dùng muốn bỏ bước reed riêng và đấu toàn bộ một lượt. Đã hướng dẫn ngắt USB và adapter khi đấu theo sơ đồ TV3, đặt reed ở vị trí cửa đóng, rồi chỉ cấp adapter 5 V–2 A. Theo đề nghị người dùng, đã theo dõi Dashboard/API trong 340 giây lúc đấu, không thấy heartbeat hoặc phiên bản policy. Chưa có xác nhận đã cấp VIN hoặc quan sát LCD. Chờ phản hồi vật lý trước khi kích hoạt bất kỳ test mở khóa nào. Tiếp tục dùng Dashboard/API trên laptop, không đọc Serial qua USB khi có VIN.

## Nghiệm thu full hardware qua adapter

- **PASS cold boot bằng adapter và transport đến Dashboard**. Người dùng xác nhận đã rút USB, cấp adapter, LCD hiện `TCP Lock`, bấm Exit thấy servo quay và xác nhận cảm biến hoạt động. API Dashboard và PostgreSQL cho `ESP32-001 online=true`, `virtual=false`, firmware `tcp-lock-m5-integration`, heartbeat 13:32:28 UTC, policy version 9 đã áp dụng, `sensorOk=true`, `actuatorOk=true`, reed `CLOSED`, trạng thái lệnh PWM `LOCKED`. Không dùng Serial hay USB trong phép thử VIN. Đã bắt đầu theo dõi vòng Exit → tự khóa, reed và cảnh báo để tách quan sát cơ khí khỏi ACK/trạng thái logic.
- Backend đánh dấu OFFLINE lúc 13:34:21 UTC sau khi quá hạn heartbeat. Có sự kiện phục hồi lúc 13:35:09 và 13:35:20, rồi nhận heartbeat liên tục khoảng 10 giây/lần, policy ACK `APPLIED` ở version 22–24. Chưa xác nhận nguyên nhân mất heartbeat. TCP từ `<ESP32_IP>` đã có lại khi kiểm, không thay đổi firmware hay Firewall.
- Chrome headless trên Vite loopback xác nhận Dashboard hiện `Kết nối API`, `Trực tuyến` và `ESP32-001`. Snapshot cùng phiên ghi `online=true`, `virtual=false` và policy version 123.
- Subscriber chỉ đọc ghi nhận reed `OPEN → CLOSED` lúc 13:35:47–13:35:48 UTC. Sau đó ghi nhận actuator `UNLOCKED` lúc 13:35:52, cửa mở rồi đóng, actuator về `LOCKED` lúc 13:35:58. Backend đang báo ONLINE, reed CLOSED/PWM LOCKED. Chờ người dùng xác nhận chuyển động vật lý, buzzer và LCD/keypad trong lần thao tác này. Cảnh báo giữ cửa mở cũ xuất hiện và được tự resolve trong DB từ trước phép thử; chưa thấy cảnh báo mới gắn với lần giữ mở có chủ đích.
- Đã tạo hồ sơ tổng hợp `M59-LAB-A` trong DB hardware để chuẩn bị đăng ký thử, không chứa thông tin cá nhân và chưa cấp quyền. Backend có 0 mapping vân tay trên ESP32; slot 1 chưa gán trên backend, vẫn cần kiểm occupancy thật của AS608 trước khi lưu.
- **PASS vòng mở → giữ mở → đóng**. Người dùng bấm Exit khi reed báo đóng rồi đưa nam châm ra xa. Sau khoảng 7 giây servo vẫn giữ vị trí mở; khoảng 25 giây buzzer phát cảnh báo. Khi đặt nam châm lại gần, buzzer tắt và servo quay về. Code khóa lại sau 5 giây chỉ khi cửa chưa từng mở trong chu kỳ; sau khi reed đã báo mở, FSM chờ cửa đóng ổn định 1,5 giây. Ngưỡng buzzer cửa mở trong firmware là 20 giây; thời điểm nghe 25 giây là ước lượng của phép thử. DB ghi `DOOR_LEFT_OPEN` lúc 13:39:05 UTC, reed CLOSED và cảnh báo được giải quyết ngay sau đó. Không lấy thời gian quan sát bằng mắt làm bằng chứng độ trễ SC/NFR chính xác. [FSM cửa](firmware/esp32-arduino/integrated/main/embedded.h#L13) · [Buzzer](firmware/esp32-arduino/integrated/main/embedded.cpp#L287)

### Enrollment trên AS608

| Slot | Kết quả | Correlation ID |
| --- | --- | --- |
| 1 | `TIMEOUT / ACK_TIMEOUT` trong lần đầu. Người dùng báo LCD chưa hiện lời nhắc. Backend giữ slot ở `RESERVED`; trạng thái vật lý của slot chưa xác minh. | `ee91042b-2f9b-445c-91eb-f4ca99068e5b` |
| 2 | `PENDING → ACCEPTED → FAILED / SLOT_OCCUPIED` lúc 13:48:34 UTC sau khi khởi động backend Lab đã sửa. AS608 từ chối ghi và backend không tạo mapping. | `6373aa50-4d3e-4be1-91eb-1fb1e375c77b` |
| 64 | `PENDING → ACCEPTED → EXECUTED` lúc 13:49:18 UTC. Snapshot xác nhận một mapping cho `M59-LAB-A` trên `ESP32-001`, khớp slot 64. | `c966b1a7-e5e8-41c1-bace-e380210405d8` |
| 65 | `PENDING → ACCEPTED → EXECUTED` lúc 13:54:42 UTC với ngón khác được người dùng đồng ý thử. Snapshot xác nhận mapping slot 65 trên `ESP32-001` cho cùng tài khoản thử. | `ceed4633-8e71-4a75-acec-e98b897ca9c2` |

- Đo kết nối riêng của tiến trình gửi lệnh đến broker TLS trên Windows: 1.074–1.090 ms tới CONNACK trong ngân sách 1.250 ms. Ràng buộc nguồn IPv4 loopback giảm còn 56–69 ms, giữ hostname `localhost` để xác minh SAN. Sau sửa backend, board ACK hai lệnh thực và slot 64 tạo mapping. Dữ liệu ở lần đầu chưa đủ để khẳng định độ trễ là nguyên nhân duy nhất của `ACK_TIMEOUT`. [Backend MQTT](tcp-lock-Backend/app/mqtt/bridge.py#L429)
- Hai ca `pytest tests/test_mqtt.py -m mqtt -k enrollment -q` đạt trên DB và broker kiểm thử riêng, gồm reconnect/replay và timeout/slot bận. Chúng bổ sung cho bằng chứng phần cứng ở bảng trên. Ruff trên `app/mqtt/bridge.py` đạt.
- Ca quét sau đăng ký lúc 13:50:17 UTC trả `DENIED / UNKNOWN_FINGERPRINT`, Postgres ghi `fingerprint_id=NULL` và người dùng xác nhận servo không quay. Hai bản ghi lúc 13:51:37 và 13:51:44 UTC có slot 4, một slot trên AS608 chưa có mapping Lab; lần 13:51:47 UTC lại không có ID. Chưa xác định được tại sao lần quét không trả slot 64. Firmware kiểm occupancy của slot đích và so khớp hai mẫu để tạo model; chưa kiểm trùng model với các slot khác lúc đăng ký. [Đăng ký và nhận diện trên ESP32](firmware/esp32-arduino/integrated/main/embedded.cpp#L124)
- PostgreSQL ghi ba từ chối liên tiếp `UNKNOWN_FINGERPRINT` lúc 13:36:56–13:37:02 UTC, cảnh báo `MULTIPLE_FAILED_ATTEMPTS` và `RISK_HIGH` lúc 13:37:02 UTC, tiếp đó có audit `RISK_ELEVATED`. Trạng thái lúc đối chiếu là `ELEVATED`, với mốc hết cooldown đã lưu 13:37:32 UTC. Chưa có kiểm thử có kiểm soát một lượt quét trong chính cửa sổ cooldown để xác minh servo và lý do từ chối.
- Người dùng quan sát LCD báo tạm khóa quét sau khi thử mẫu đầu. DB ghi `DEVICE_LOCKOUT` hai lượt lúc 13:51:56–13:51:57 UTC. Sau khi đăng ký slot 65, AS608 nhận diện đúng slot mới tại 13:54:59 và 13:55:02 UTC; backend trả `NO_PERMISSION` khi quyền còn trống. Các lần từ chối liên tiếp đưa Lab vào cooldown đến 13:55:39 UTC. Quyền `allow=true` được cấp riêng cho tài khoản thử trên DOOR-HW-001 sau chuỗi từ chối, trong lúc mode vẫn là `ELEVATED`.
- Khi đã cấp `Allow` và chưa có lịch, lượt nhận diện lúc 13:57:19 UTC bị từ chối với `OUTSIDE_SCHEDULE`, correlation ID `727de25b-e829-4ad2-a5f3-fdc977e26f64`. Sau đó tạo lịch ngắn cho tài khoản thử vào thứ Năm 20:55–21:17 giờ Việt Nam qua API quản trị.
- Trong lịch thử và mode `ELEVATED`, cùng một người quét lúc 13:58:15, 13:58:19 và 13:58:28 UTC. Cả ba lượt trả `PENDING / SECOND_APPROVER_REQUIRED` với đúng một approver, chốt báo `LOCKED`. Hai lượt đầu có correlation ID `59c65b56-13d1-48ee-8c6d-9dbf86c42f55` và `6e85e0af-2b12-42cd-b6f5-e3f7a2975d5b`. Chưa có lượt xác nhận của một người thứ hai.
- Phiên dual bắt đầu lúc 13:58:55 UTC hết hạn lúc 13:59:25 UTC dù cùng người đã quét lại. Backend ghi `DENIED / DUAL_APPROVAL_TIMEOUT` (`982670ce-49cd-4953-9268-fa16e7814ae5`). Snapshot 14:00:22 UTC xác nhận ESP32 vẫn ONLINE, reed CLOSED, trạng thái lệnh chốt LOCKED, mode `ELEVATED`.

### SC-01 · Quét hợp lệ ở NORMAL · Lượt review TV3-first

- API Hardware Lab xác minh `M59-LAB-A` active, slot 65 có mapping, `Allow=true`, lịch thứ Năm 20:55–21:17 giờ Việt Nam, cooldown đã hết. Admin tạm chuyển `NORMAL`, dual tắt, có audit lúc 14:11:34 UTC. `policy/sync` 236 có đúng mode và `policy/ack` trả `APPLIED`.
- Không tính vòng servo đầu có thao tác nút Exit. Lượt đã đối chiếu dùng slot 65 và request `cf53583b-fb7d-499d-bdce-19d7990947d5`. MQTT nhận request 14:15:25.055 UTC, response `GRANTED/ACCESS_GRANTED` 14:15:25.102, actuator `UNLOCKED` 14:15:26.127 và `LOCKED` 14:15:30.236. Reed giữ `CLOSED`. Người dùng xác nhận chỉ quét, không bấm Exit, servo mở rồi tự quay về. PostgreSQL ghi `ONLINE/GRANTED` cùng request; Chrome thật hiển thị đúng lượt `Cho phép` trong Nhật ký và Dashboard báo chốt đã khóa sau thử.
- Admin khôi phục `ELEVATED`, dual tắt, lúc 14:16:28 UTC. Snapshot sau đó có policy đã áp dụng 261, ESP32 ONLINE, reed CLOSED, trạng thái chốt LOCKED. Đã quan sát một số policy REJECTED và recovery trong phiên, cùng một số grant không ghép được với vòng servo mới. Ca hợp lệ có đối chiếu đạt; chưa xác nhận độ lặp trong điều kiện mạng gián đoạn hoặc vị trí chốt chịu tải. [Đối chiếu và correlation ID](TV3_FIRMWARE_COMPATIBILITY_REPORT.md#sc-01-trên-firmware-đang-chạy)

## Ma trận nghiệm thu trên thiết bị

**PASS/FAIL** dùng khi đã quan sát kết quả thực tế; **PARTIAL** khi mới đạt một phần của ca; **BLOCKED** khi thiếu điều kiện; **NOT RUN** khi chưa thực hiện ca. Ma trận dưới đây chỉ phản ánh lượt M5.9, bao gồm Enrollment, Access Control, Remote Unlock, Offline/Re-sync và health. Các hàng sẽ được cập nhật bằng log đã lọc/correlation ID sau khi chạy. [DOCX nghiệp vụ](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx) · [Test Plan](docs/TEST_PLAN.md)

### UC

| ID | Hạng mục | Kết quả trên ESP32 trong M5.9 |
| --- | --- | --- |
| UC-01 | Quản lý người dùng | PARTIAL: đã tạo và đọc lại hồ sơ thử tổng hợp trong Hardware Lab; các ca sửa/vô hiệu hóa chưa chạy |
| UC-02 | Đăng ký và quản lý vân tay | PARTIAL: đăng ký và ánh xạ slot 64, 65 đạt trên board thật, từ chối ghi đè slot 2 đạt; reconciliation sau mất kết nối mới qua ca hồi quy, chưa tạo gián đoạn trên phần cứng |
| UC-03 | Xác thực và mở cửa | PASS cho ca NORMAL đã đối chiếu: AS608 nhận slot 65, backend GRANTED, servo thực mở và tự quay về; độ lặp khi reconnect và ca offline cần kiểm riêng |
| UC-04 | Phân quyền truy cập | PARTIAL: `NO_PERMISSION` trước khi cấp quyền, `GRANTED` sau `Allow` và lịch trong NORMAL; thu hồi quyền trên thiết bị chưa kiểm |
| UC-05 | Cấu hình lịch truy cập | PASS trong phạm vi Lab: thiếu lịch bị từ chối, lịch ngắn có hiệu lực đưa lượt quét qua bước kiểm lịch; chưa đo đúng biên giờ |
| UC-06 | Quyền truy cập tạm thời | NOT RUN |
| UC-07 | Tự động khóa cửa | PASS: giữ mở khi reed OPEN, servo quay về khi reed CLOSED; nhánh cửa chưa từng mở chưa đo riêng |
| UC-08 | Theo dõi trạng thái cửa realtime | PASS: reed thật phát OPEN/CLOSED qua MQTT và backend ghi lại; chưa đạt kết luận độ trễ |
| UC-09 | Cảnh báo cửa mở quá lâu | PASS: buzzer kêu khi giữ mở và tắt sau khi đóng, backend ghi rồi giải quyết cảnh báo |
| UC-10 | Phát hiện truy cập trái phép | NOT RUN |
| UC-11 | Cảnh báo quét sai nhiều lần | PASS: các từ chối thật dẫn đến cảnh báo, người dùng thấy LCD tạm khóa quét và DB có `DEVICE_LOCKOUT` trong cửa sổ cooldown |
| UC-12 | Lịch sử truy cập và Audit Log | PARTIAL: snapshot/DB có các lượt từ chối thật, audit enrollment và chuyển mode; lọc, phân trang và các luồng còn lại chưa chạy trên Lab |
| UC-13 | Dashboard quản trị | PARTIAL: Chrome và snapshot xác nhận board thật ONLINE và policy đã áp dụng; các luồng quản trị khác đang chờ |
| UC-14 | Mở cửa từ xa | NOT RUN |
| UC-15 | Dual Authorization - hai người xác nhận | PARTIAL: chờ người thứ hai và chặn tự xác nhận lặp đạt; chưa thử thành công với hai người khác nhau |
| UC-16 | Adaptive Security Mode / Lockdown | PARTIAL: tự nâng ELEVATED và yêu cầu người thứ hai đã kiểm trên Lab; chưa kiểm LOCKDOWN |
| UC-17 | Risk-based Anomaly Detection | PARTIAL: đã thấy RISK_HIGH do chuỗi từ chối thật; các nhánh và cách hạ rủi ro chưa kiểm |
| UC-18 | Offline Access & Re-sync | NOT RUN |
| UC-19 | Device Health & Heartbeat Monitoring | PASS: cold boot VIN, heartbeat, ACK policy, health, OFFLINE khi quá hạn và tự phục hồi được ghi nhận |

### SC

| ID | Hạng mục | Kết quả trên ESP32 trong M5.9 |
| --- | --- | --- |
| SC-01 | Truy cập hợp lệ | PASS trên app M5.9: slot 65, quyền và lịch hiệu lực, mode NORMAL, GRANTED, servo mở/tự khóa và Nhật ký Chrome. Chưa chạy trên ứng viên UI TV3-first. |
| SC-02 | Ngoài lịch | PASS: AS608 nhận diện mẫu của người có `Allow`, backend từ chối `OUTSIDE_SCHEDULE` khi chưa có lịch hiệu lực |
| SC-03 | Vân tay lạ | PASS: AS608 không trả ID hoặc trả slot chưa được ánh xạ, backend từ chối và servo không quay trong ca người dùng xác nhận |
| SC-04 | Sai liên tiếp | PASS: cảnh báo và `DEVICE_LOCKOUT` ghi trong DB; người dùng thấy LCD tạm khóa quét |
| SC-05 | Cửa mở lâu | PASS: giữ reed OPEN, buzzer kêu, đưa nam châm về thì buzzer tắt và báo động được giải quyết |
| SC-06 | Quyền tạm thời | NOT RUN |
| SC-07 | Remote unlock | NOT RUN |
| SC-08 | Thiết bị offline | NOT RUN |
| SC-09 | Dual Authorization | PARTIAL: lượt thứ nhất ở trạng thái chờ; chưa có người thứ hai |
| SC-10 | Chống tự xác nhận hai lần | PASS: lặp cùng người khi còn phiên dual giữ `PENDING`, chỉ có một approver và chốt báo khóa |
| SC-11 | Adaptive Security | PASS trong phạm vi Lab: tự nâng ELEVATED sau rủi ro cao và tiếp theo yêu cầu người thứ hai trước khi mở |
| SC-12 | Lockdown | NOT RUN |
| SC-13 | Offline Re-sync | NOT RUN |

### NFR

| ID | Hạng mục | Kết quả trên ESP32 trong M5.9 |
| --- | --- | --- |
| NFR-01 | Hiệu năng | PARTIAL: có mốc nhận bản tin MQTT trong một ca hợp lệ; chưa đo từ chạm cảm biến hoặc lặp đủ số lần |
| NFR-02 | Realtime | PARTIAL: nhận telemetry thay đổi và xác minh Nhật ký cùng trạng thái khóa trên Chrome; chưa đo latency reed đến render |
| NFR-03 | Offline | NOT RUN |
| NFR-04 | Bảo mật API | NOT RUN |
| NFR-05 | Bảo mật dữ liệu | NOT RUN |
| NFR-06 | Audit | NOT RUN |
| NFR-07 | Tin cậy | NOT RUN |
| NFR-08 | Khả dụng demo | NOT RUN |
| NFR-09 | Quan sát | PARTIAL: health và heartbeat trên adapter đã xác minh; đo dài hạn chưa chạy |
| NFR-10 | Khả năng mở rộng | NOT RUN |
| NFR-11 | Fail-secure | NOT RUN |
| NFR-12 | Idempotency | NOT RUN |
| NFR-13 | Giải thích được | NOT RUN |

## Chạy lại và tắt Lab

- Sau A và D, xác nhận lại USB-only và COM3, đọc định danh/cờ bảo mật, rồi erase và nạp theo phạm vi được phê duyệt. Lưu log esptool và serial đã lọc. Sau C và IP board đã xác nhận, triển khai listener/TLS/UTC đúng phạm vi. Sau B, dùng sender để lưu credential Lab, rồi thử transport USB trước khi tắt nguồn và đấu lại toàn mạch theo TV3. Chi tiết lệnh và thứ tự ở [runbook M5.9](docs/PREFLASH_M5_9.md).
- Khi kết thúc, dừng các tiến trình frontend/backend/UDP helper của Lab. Dùng `docker compose stop` với các file Compose và service hardware/TLS của phiên đã khởi động. Giữ volume PostgreSQL và backup. Gỡ các rule Firewall riêng đã tạo, nếu có, và kiểm lại listener đã dừng. Giữ môi trường local/test.
- Bàn giao kết thúc phiên giữ credential, provisioning, template và dữ liệu hiện có. Khi thành viên dựng Lab mới, tạo credential và PKI riêng, sau đó provision lại khi nhóm duyệt chuyển board sang Lab đó. [Bàn giao TV2](TV2_FINAL_HANDOVER.md#hardware-lab-provisioning-và-utc)

## File và kết luận hiện tại

**M5.9 PARTIAL.** Transport, vòng Exit/reed/servo/buzzer, enrollment và SC-01 trên app đang chạy đã có bằng chứng. Lab đã khôi phục `ELEVATED` sau SC-01. Lịch thử `M59-LAB-A` thứ Năm 20:55–21:17 giờ Việt Nam vẫn lưu trong Lab. Ca mở từ xa, xác nhận thành công với hai người khác nhau và offline/re-sync còn chờ nghiệm thu. Người dùng chọn giữ app M5.9. Kết quả build ứng viên khôi phục tương tác TV3 nằm trong [báo cáo TV3-first](TV3_FIRMWARE_COMPATIBILITY_REPORT.md).
