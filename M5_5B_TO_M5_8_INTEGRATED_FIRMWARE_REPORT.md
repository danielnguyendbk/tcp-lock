# M5.5B–M5.8 · Firmware tích hợp TCP Lock

## 1. Tóm tắt

Ngày 10/12/2026 (UTC+7). Branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`. Các thay đổi local và cấu hình từ những mốc trước được giữ lại.

| Hạng mục | Kết quả |
| --- | --- |
| Ứng viên tích hợp | **BUILD PASS** cho ESP32 và flash 4 MiB. Binary ứng dụng 1.051.536 byte. |
| Hồi quy và kiểm tra C++ | **HOST TEST PASS**. 44 ca baseline, 56 kiểm tra C++ có sẵn, 38 kiểm tra mới. |
| Firmware | **IMPLEMENTED** trong ứng viên với driver/FSM TV3, MQTT/TLS, clock HMAC, telemetry, access online, remote unlock và policy offline có re-sync. |
| Enrollment | **BLOCKED**. Khoảng 5 giây hiện áp dụng cho toàn bộ command. Firmware trả lỗi có chủ đích và giữ nguyên slot/template. |
| Backup và layout gốc | **BLOCKED**. Người dùng xác nhận chỉ rút VIN, ngoại vi vẫn nối. COM3 chưa được mở trong đợt này. |
| Nghiệm thu | **NOT RUN** cho ứng viên trên board. Chưa flash, chưa thử Wi-Fi/TLS qua LAN và chưa đổi Firewall. |

Phạm vi bằng chứng của từng trạng thái nằm ở mục 15–18. **HARDWARE TEST PASS** dành cho ca trực tiếp chạy ứng viên trên thiết bị có kết quả ghi lại. TV3 và người dùng xác nhận bản gốc đã chạy các ngoại vi với adapter. Bằng chứng đó áp dụng cho firmware và cách nối của TV3. Nguồn nghiệp vụ là [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx) và [MQTT Contract](docs/MQTT_CONTRACT.md).

## 2. Kết quả backup firmware

**BLOCKED / NOT RUN**. Đã có phê duyệt có điều kiện cho việc đọc toàn flash. Khi xác nhận COM3 thuộc đúng board, đã ngắt adapter, VIN và mọi ngoại vi, chỉ nối USB, dùng esptool 4.5.1 tại `%LOCALAPPDATA%\Arduino15\packages\esp32\tools\esptool_py\4.5.1\esptool.exe`. Đóng Serial Monitor và kiểm lại `flash_id` cùng các cờ bảo mật qua phép đọc. Dừng nếu khác kết quả M5.5B.1.

1. Dùng thư mục cục bộ `%LOCALAPPDATA%\TCP-Lock\FirmwareBackups` sau khi kiểm đường dẫn thực nằm ngoài Git và OneDrive, không qua junction hoặc reparse point đến đường dẫn đồng bộ. Kiểm ACL để giới hạn cho tài khoản vận hành và các tài khoản hệ thống phù hợp. Thư mục và binary chưa được tạo trong đợt này.
2. Dùng file đích mới, không ghi đè. Với esptool v4, thao tác dự kiến là `--chip esp32 --port COM3 --baud 115200 read_flash 0x000000 0x400000 <đường-dẫn-file-cục-bộ>`. Stub của thao tác này chạy từ RAM. Kiểm exit code 0, `Get-Item` đúng 4.194.304 byte và `Get-FileHash -Algorithm SHA256`. Đọc lại vào file khác nếu khả thi, ưu tiên giữ cùng phiên bootloader để firmware TV3 không ghi dữ liệu giữa hai lần đọc. Điều tra mọi sai khác trước khi công nhận backup.
3. Lưu metadata cạnh file, gồm ngày giờ, board, flash ID, cờ bảo mật, số byte, phiên bản tool và SHA-256. Giữ raw flash riêng trên laptop với ACL giới hạn. Dump có thể chứa NVS ở dạng plaintext. Sau backup, chỉ đọc partition table để lập bản đồ offset, kiểu và kích thước. Giữ riêng dữ liệu NVS, không đưa raw dump lên repository hay dịch vụ bên ngoài.
4. Raw dump bao phủ flash ESP32. Bộ nhớ template của AS608 và eFuse thuộc phạm vi khác. Nếu Flash Encryption hay Secure Boot có thay đổi, đánh giá lại khả năng đọc, ảnh, khóa và ràng buộc offset trên đúng chip trước khi xem xét khôi phục. [Hồ sơ xác minh USB và bảo mật](M5_5B_1_HARDWARE_VERIFICATION_REPORT.md)

## 3. Hardware Profile và đính chính

| Nguồn | Dữ liệu |
| --- | --- |
| Đọc trực tiếp ở M5.5B.1 | COM3 qua USB–UART dòng CH340, esptool 4.5.1. ESP32-D0WD-V3 rev v3.1, hai lõi 240 MHz. Flash JEDEC `68:4016`, phát hiện 4 MiB. UART download khả dụng. Flash Encryption và Secure Boot v1/v2 tắt theo phép đọc eFuse. PSRAM chưa xác minh. |
| TV3, ảnh và sơ đồ | ESP32 DevKit V1 30 chân USB-C, CH340C, bộ ổn áp 1117 3.3V, breadboard MB-102, tụ lọc, AS608, LCD1602 I2C với level shifter, MG90S, MC-38, buzzer ba chân active-low, keypad 4x4, Exit Button. Core hiển thị trên máy TV3 là 4.0.0, chưa biết core đã build image gốc. |
| TV3 và người dùng | TV3 thay cách cấp nguồn và giữ nguyên sketch. Hai bên xác nhận thiết bị chạy ngoại vi với adapter. Adapter 5V–2A cấp VIN, servo, LCD và HV. 3V3 của board cấp AS608, buzzer và LV. GND chung. Chưa đo rail hoặc sụt áp khi servo chuyển động. Nguồn USB-C và VIN dùng riêng. |
| Đính chính trong lượt này | Tại M5.5B.1 board nối USB và chỉ rút VIN. Ngoại vi vẫn nối. Phát hiện USB và ROM không xác nhận mức điện áp, cách ly hoặc an toàn của cách cấp nguồn. Đợt này chỉ dùng laptop. |

| Ngoại vi | GPIO trong sketch TV3 và ứng viên | Điều khiển trong ứng viên |
| --- | --- | --- |
| AS608 | ESP32 RX2 16, TX2 17 | UART2 57600, 8N1. Dây UART chéo phía cảm biến. |
| LCD1602 I2C | SDA 21, SCL 22 | Wire + level shifter. Dò dải PCF8574 0x20–0x27 và PCF8574A 0x38–0x3F; chọn địa chỉ phản hồi đầu tiên trong dải. |
| Servo MG90S | 13 | PWM ESP32Servo. 0° đóng chốt theo lệnh, 90° mở theo lệnh. |
| Reed MC-38 | 4 | INPUT_PULLUP, HIGH biểu thị mở, debounce 60 ms. |
| Exit button | 5 | INPUT_PULLUP, LOW khi nhấn, debounce 40 ms. |
| Buzzer | 23 | Active-low. Ngưỡng cửa mở 20 giây và âm phản hồi nghiệp vụ. |
| Keypad 4x4 | Hàng 27,14,19,18; cột 32,33,25,26 | Phím `*` hiện nhắc quét; ứng viên không có luồng nhập PIN. |

Các chân trong bảng không trùng nhau theo khai báo. GPIO5 là chân strapping của ESP32; nghiệm thu cần kiểm cold boot với mạch TV3 và trạng thái nút. Căn cứ GPIO: [sketch gốc](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino) và [embedded.cpp](firmware/esp32-arduino/integrated/main/embedded.cpp#L17).

## 4. Kiến trúc firmware tích hợp

- **Vòng điều khiển phần cứng** chạy reed, exit, keypad, LCD, buzzer và FSM servo. Task UART riêng nhận ảnh, nhận dạng trong AS608 và đẩy kết quả slot qua queue. Vòng điều khiển đọc intent cho phép, kiểm epoch và deadline monotonic lần cuối rồi báo completion. Observation được ghi vào mailbox một phần tử.
- **Task mạng** sở hữu Wi-Fi, MQTT, session, clock, telemetry, policy và nhật ký. Quyết định online do backend trả về, offline do policy HMAC áp dụng cục bộ. Callback chỉ tiếp nhận message và báo gián đoạn. Servo được điều khiển trong vòng phần cứng.
- **Lưu trữ** dùng NVS phân vùng `iotdata` riêng cho policy đã ký, queue offline và ID lệnh remote. Config và UTC bootstrap từ serial ở RAM. Rollback khởi tạo/ghi NVS cần hiểu đúng ranh giới phân vùng mục 7.
- **Giao diện trạng thái** biểu diễn reed OPEN/CLOSED, lệnh actuator LOCKED/UNLOCKED, health sensor/PWM, phiên online/stale phía backend và security mode theo policy backend. Xác nhận chốt đã đi tới vị trí cơ khí cần quan sát hoặc cảm biến bổ sung.

Căn cứ [app.cpp](firmware/esp32-arduino/integrated/main/app.cpp#L39), [embedded.cpp](firmware/esp32-arduino/integrated/main/embedded.cpp#L99) và [MQTT Contract](docs/MQTT_CONTRACT.md).

## 5. Cây thư mục và module

```text
firmware/esp32-arduino/
├── IoT_ESP32/IoT_ESP32.ino         # sketch TV3 làm baseline
├── transport-probe/
│   ├── main/iot_{client,wire,clock,buffer,telemetry,config}.*
│   ├── dependencies.lock          # một nguồn lock cho hai project
│   └── tests/                     # kiểm tra clock và telemetry có sẵn
└── integrated/
    ├── CMakeLists.txt, sdkconfig.defaults, partitions.csv
    ├── fetch_tv3_libraries.py     # bốn gói TV3, extract vào cache Git-ignore
    ├── main/{CMakeLists.txt,idf_component.yml}
    ├── main/app.cpp               # task mạng, NVS, policy, điều phối intent
    ├── main/access.{cpp,h}        # kiểm session/expiry, policy, queue, dedup
    ├── main/embedded.{cpp,h}      # driver, FSM, queue, data observation
    ├── main/provision.{cpp,h}     # USB RAM-only và UTC bootstrap
    ├── tests/integration_test.cpp # kiểm tra source C++ dùng bởi ứng viên
    └── build/                    # cache, artifacts và log cục bộ
```

`integrated/main/CMakeLists.txt` biên dịch trực tiếp module transport/clock/telemetry chung. `integrated` và `transport-probe` là hai entry point build riêng. [CMake của ứng viên](firmware/esp32-arduino/integrated/main/CMakeLists.txt)

## 6. Toolchain và dependency

IDF 5.5.2, target `esp32`, Arduino ESP32 3.3.5, Xtensa GCC 14.2.0. Image `espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99`. Lock SHA-256 `6a5fce3db1a8a0d5d6762aa1f6a7dc23d7155988163c960afb97dc5fc6c44fe0`, so sánh byte sau build. Docker dùng 27 component đã có trong cache của probe, không nâng core trên Windows. Toolchain TV3 4.0.0 chỉ là phiên bản hiển thị khi được cung cấp thông tin. [Build M5.4](M5_4_IOT_TRANSPORT_REPORT.md)

| Gói Arduino Library Manager | Kiểm tra build / giấy phép | SHA-256 |
| --- | --- | --- |
| [Adafruit Fingerprint Sensor Library 2.1.4](https://downloads.arduino.cc/libraries/github.com/adafruit/Adafruit_Fingerprint_Sensor_Library-2.1.4.zip) | UART và API nhận dạng build thành công. Gói có BSD License. | `04e2570c985c9069cfc8c2377d9ab8d55e5b01cf5232d2c8c2753453cbfeceba` |
| [ESP32Servo 3.2.1](https://downloads.arduino.cc/libraries/github.com/madhephaestus/ESP32Servo-3.2.1.zip) | Biên dịch bằng Arduino ESP32 3.3.5; source khai LGPL 2.1 hoặc mới hơn. | `2fdebd81b1fb17cc52737ed1412ef23cd475ddec44e3a298f12d88cc881d9fa6` |
| [Keypad 3.1.1](https://downloads.arduino.cc/libraries/github.com/Chris--A/Keypad-3.1.1.zip) | Build thành công. Header khai LGPL 2.1, file `LICENSE` là GPL v3. Cần làm rõ trước khi phân phối. | `816e366073a7ca0353b962a973ba3a7c6852f73f8cc2ccb8a6c5223807e5faf5` |
| [LiquidCrystal I2C 1.1.2](https://downloads.arduino.cc/libraries/github.com/johnrickman/LiquidCrystal_I2C-1.1.2.zip) | Metadata tên Frank de Brabander, `architectures=avr`. CMake build source trực tiếp cho Xtensa thành công, LCD thật chưa chạy. Chưa xác minh giấy phép từ archive. | `7f288f4aa7ad33a25122727b057e49c48ef5f0d3a4943b7aca33ed2b78982adb` |

Gói được tải theo phê duyệt, kiểm SHA-256 với chỉ mục Arduino Library Manager rồi giữ trong `integrated/build/vendor`. [Script tải](firmware/esp32-arduino/integrated/fetch_tv3_libraries.py)

## 7. Partition layout ứng viên

| Tên / loại | Offset | Dung lượng |
| --- | ---: | ---: |
| Bootloader / file build | `0x1000` | file 26.304 byte |
| Partition table / file build | `0x8000` | file 3.072 byte |
| `phy_init` / data | `0xF000` | 4 KiB |
| `factory` / application | `0x10000` | 1.920 KiB, đến `0x1F0000` exclusive |
| `nvs` / data | `0x300000` | 24 KiB |
| `iotdata` / data | `0x306000` | 192 KiB, đến `0x336000` exclusive |

Ứng viên chọn DIO, 40 MHz, 4 MiB, một factory app và PSRAM tắt trong cấu hình. Layout có cả vùng trống. Mặc định Arduino có thể thử erase NVS nếu init lỗi; ứng viên dùng `app_main` kiểm trước và dừng khi `nvs_flash_init()` lỗi, sau đó mới gọi `initArduino()`. `Store` dùng partition riêng, ghi blob kèm commit và dừng cấp quyền phụ thuộc vào vùng lưu trữ nếu init/đọc/ghi lỗi. Chuyển NVS mặc định lên vùng cao giảm khả năng chạm offset thường gặp của NVS cũ. Mọi dải cần so với partition **thực tế** của bản gốc trước khi flash. File ghi đè bootloader, bảng partition và app có thể đè dữ liệu cũ; khi chốt layout phải xét cả các vùng driver sẽ ghi lúc boot. Buffer, tuổi thọ ghi và phục hồi của NVS vẫn cần nghiệm thu board. [Bảng phân vùng](firmware/esp32-arduino/integrated/partitions.csv) · [Khởi tạo trong app.cpp](firmware/esp32-arduino/integrated/main/app.cpp#L386)

## 8. M5.5B · Hardware integration

**IMPLEMENTED / BUILD PASS**. Khởi tạo servo ở vị trí khóa nếu reed báo cửa đóng. FSM khóa lại sau 5 giây nếu cửa chưa mở, hoặc sau 1,5 giây kể từ lúc đóng lại, tránh phát lệnh khóa khi reed đang mở. Reed/button debounce riêng. LCD phản hồi trạng thái, buzzer có cảnh báo mở lâu tại thiết bị. Exit tác động cục bộ kể cả khi mạng mất. Exit Button điện tử phụ thuộc firmware, nguồn và servo. Nghiệm thu lối thoát hiểm cần cơ cấu cơ khí độc lập.

Heartbeat mỗi 10 giây. Khi hai health flag đều tốt và đã có trạng thái actuator, `door/state` báo thay đổi reed hoặc actuator. Health AS608 dựa trên verifyPassword và lỗi UART, capacity đọc từ sensor. Health actuator dựa trên PWM attach. Reed chưa phân biệt được cửa mở với đứt dây, PWM attach không phát hiện kẹt chốt. Backend hiện dùng `sensor_ok` làm điều kiện cập nhật vị trí cửa; do ứng viên dùng cờ đó cho chẩn đoán AS608, khi UART hỏng backend có thể giữ vị trí cũ dù reed vẫn đọc được. Cần TV1 thống nhất semantics health theo từng loại cảm biến. Kết nối mới sinh connection ID; clock challenge/refresh HMAC, timestamp/telemetry đi theo clock tin cậy. Backend dùng heartbeat/last_seen để xác định online và stale; những trạng thái này cần xác minh với Wi-Fi thật. [FSM và driver](firmware/esp32-arduino/integrated/main/embedded.cpp#L132) · [Module telemetry](firmware/esp32-arduino/transport-probe/main/iot_telemetry.cpp#L78) · [Backend bridge](tcp-lock-Backend/app/mqtt/bridge.py#L236)

## 9. M5.6 · Access control

**IMPLEMENTED / HOST TEST PASS** ở lớp C++ protocol. AS608 so mẫu tại thiết bị rồi gửi slot qua `access/request`. Vân tay không khớp template dùng slot 0 nội bộ, gửi `fingerprint_id: null` theo API. Host kiểm UUID, thiết bị, connection, timestamp, hạn, clock uncertainty và một request đang chờ tối đa 2 giây. Lệnh mở chỉ được phát cho GRANTED hợp lệ qua queue có deadline. `PENDING` hiện nhắc người thứ hai. Backend duy trì cửa sổ dual và xác minh hai user khác nhau theo policy. Firmware chờ GRANTED cho lượt quét tiếp theo; từ chối khi DENIED, ERROR, quá hạn hoặc sai session. Request online timeout chỉ báo lỗi và nếu còn UTC tin cậy, có thể ghi sự kiện DEVICE_TIMEOUT với UUID riêng. Offline đòi hỏi lượt quét mới trong epoch offline hợp lệ.

Cooldown online, security mode và risk do backend quyết định. Firmware phản hồi `DEVICE_LOCKOUT`, `PENDING` và từ chối tương ứng. Ngoại tuyến có đếm lỗi cục bộ theo semantics simulator. Các trường hợp UART lỗi, không chuyển ảnh hoặc scan queue đầy cần đo trên board; code chỉ báo slot 0 nếu AS608 trả NOTFOUND. [PendingAccess](firmware/esp32-arduino/integrated/main/access.cpp#L228) · [Điều phối](firmware/esp32-arduino/integrated/main/app.cpp#L203)

## 10. M5.7 · Device commands

- **Remote unlock · IMPLEMENTED / HOST TEST PASS** ở lớp kiểm command/dedup. Kiểm session, UTC và TTL, policy đã áp dụng cùng phiên, NORMAL, dual tắt, hết cooldown cục bộ và PWM khả dụng. Lưu command UUID trước khi đưa intent cho task điều khiển. Công việc đang chờ có epoch và deadline ngắn, bị vô hiệu khi mất phiên hoặc policy thay đổi. Nhận lại UUID đã ghi không phát lệnh lần hai. ACK `ACCEPTED` báo đã nhận lệnh vào quy trình. `EXECUTED` báo FSM đã phát lệnh PWM. `FAILED` báo lỗi phát hiện được; backend tự timeout khi hết hạn hoặc không nhận được ACK cuối. Có khả năng mất ACK sau khi đã phát lệnh lúc đứt kết nối; không phát lại lệnh cũ sau reconnect.
- **Enrollment · BLOCKED**. Backend giới hạn khoảng 5 giây cho toàn bộ command và chỉ tạo mapping khi nhận `EXECUTED` đúng hạn. Quy trình AS608 `getImage` hai lần, yêu cầu nhấc/đặt lại, tạo model và kiểm slot cần thêm thời gian. Nếu ghi xong trên AS608 nhưng ACK muộn/mất, backend có thể thiếu mapping. Ứng viên đọc capacity nếu kết nối được, từ chối `SENSOR_UNAVAILABLE`, `INVALID_SLOT` hoặc `ENROLLMENT_DISABLED`. Không gọi `storeModel` hay xóa template. Kịch bản timeout/reconciliation chưa có lifecycle chính thức để nghiệm thu. TV1 cần thống nhất hai mốc thời hạn (nhận và hoàn tất), trạng thái đang lấy mẫu có session/command ID và cơ chế xác nhận mapping. Nếu mất ACK sau khi ghi slot, cách ly slot khỏi quyền truy cập và đối soát theo command, user, device và slot trước khi cho phép sử dụng hay xóa theo quy trình nhóm.

Căn cứ [kiểm tra command](firmware/esp32-arduino/integrated/main/access.cpp#L207), [ACK thiết bị](firmware/esp32-arduino/integrated/main/app.cpp#L169) và [lifecycle backend](tcp-lock-Backend/app/mqtt/commands.py#L61).

## 11. M5.8 · Offline access và re-sync

- `policy/sync` có HMAC canonical JSON, device/session, version, issued/expires. Kiểm giới hạn payload và cấu trúc, không rollback version. Chỉ phát APPLIED sau commit NVS và kích hoạt bản mới. Bản lưu qua reboot làm mốc version và phát hiện lỗi; một phiên boot mới phải nhận policy phù hợp và có UTC tin cậy trước khi cấp quyền. Policy phiên mới không kế thừa quyền của phiên trước.
- Policy offline dùng slot, user enabled, deny ưu tiên, quyền tạm thời và lịch tuần theo UTC+7. Mốc lịch tuần đầu bao gồm và cuối loại trừ; quyền tạm thời bao gồm đến cuối khi clock bảo đảm. Clock uncertainty phủ qua biên thì từ chối. Chỉ NORMAL, non-dual, cache đúng phiên còn hạn và cooldown đã qua. Giữ clock monotonic có giới hạn, vô hiệu sau reboot hoặc mất độ tin cậy. Đạt ba lỗi nghiệp vụ đủ điều kiện trong cửa sổ 60 giây thì cooldown 30 giây offline.
- Journal chứa UUID, UTC, slot, phiên bản policy, verdict/reason và user nếu biết. Tối đa 24 bản ghi với tối đa 10 mỗi batch (dưới giới hạn contract 20), payload tối đa 4096 byte. Persist trước khi gửi intent mở, từ chối khi queue đầy/lỗi lưu hoặc clock không tin cậy. `GRANTED` trong queue là quyết định quyền, có thể đã bền vững nhưng cửa vẫn không mở nếu intent hết hạn hoặc phần cứng lỗi sau khi ghi.
- Boot phục hồi blob đã commit và từ chối khi dữ liệu hỏng. Chỉ xóa ID đã gửi thuộc phiên hợp lệ và có application ACK, rồi commit. Gửi lại cùng ID sau reconnect. Backend kiểm mapping, payload trùng ID và làm ACK sau commit. Ca re-sync với Mapping thay đổi cần thử đầu-cuối, đặc biệt bản ghi bị backend từ chối, vì firmware giữ các ID chưa ACK; cần quy trình đối soát cho hàng đợi bị kẹt. Khi queue đầy, hoặc chưa có UTC tin cậy, nhật ký mới có thể không ghi được. Host test kiểm mô hình ghi thất bại, nhưng cúp nguồn trong lúc commit và độ bền flash thuộc M5.9.
- Backend hiện phát policy theo mỗi heartbeat và có thể tăng version mỗi 10 giây. Nếu mọi bản được nhận và commit, chỉ riêng policy có thể tạo khoảng 8.640 lượt commit mỗi ngày khi online liên tục. Cần đo lượng ghi thực tế và chốt tần suất refresh/commit với TV1 trước khi chạy dài ngày.

Căn cứ [Policy/Journal/OfflineClock](firmware/esp32-arduino/integrated/main/access.cpp#L259), [lưu trước khi grant](firmware/esp32-arduino/integrated/main/app.cpp#L234), [backend bridge](tcp-lock-Backend/app/mqtt/bridge.py) và [simulator](tcp-lock-Simulator).

## 12. Provisioning và UTC bootstrap

Ứng viên đợi một dòng JSON tối đa 8 KiB trong 120 giây trên UART/USB 115200 baud. Chín trường gồm `device_id` (ESP32-001, dùng làm MQTT username), `ssid`, `wifi_password`, `host`, `port` (số nguyên), `mqtt_password`, `signing_key`, `ca_pem` và `utc` (ISO 8601 UTC). Thông tin provisioning ở RAM đến khi mất nguồn. Dùng sender cục bộ kiểm soát terminal và bộ nhớ, tắt echo/log payload và giữ dữ liệu ngoài repository. Clock bootstrap phục vụ kiểm hạn chứng chỉ lúc TLS bắt đầu, giới hạn 30 phút theo monotonic; nghiệp vụ chỉ dùng clock đồng bộ HMAC. Sau power loss, credential và UTC phải được thiết lập lại, mỗi việc cần thiết kế riêng.

Phương án đề xuất với TV3: trong chế độ VIN, dùng adapter UART TTL **mức 3,3 V** độc lập, GND/TX/RX phù hợp, bỏ dây cấp nguồn và rút USB-C khỏi board. Cần sơ đồ đấu và kiểm tra tranh chấp với USB–UART trên board trước khi áp dụng, cũng như thử cold boot, cấp lại UTC từ laptop và nhận clock HMAC. Nếu nhóm cần tự khởi động khi không có máy provisioning thì TV1/TV3 cần chốt cách lưu credential có kiểm soát và nguồn UTC đáng tin cậy (ví dụ RTC có quy trình thiết lập hoặc dịch vụ bootstrap xác thực). NVS hiện có thể ở plaintext khi Flash Encryption tắt. Không quyết định đổi eFuse trong đợt này. [USB provisioning](firmware/esp32-arduino/integrated/main/provision.cpp)

## 13. Kế hoạch LAN/TLS

| Thành phần | Profile hiện tại |
| --- | --- |
| Thiết bị / cửa | `ESP32-001` / `DOOR-HW-001` |
| DB | `127.0.0.1:55436` |
| MQTT hardware lab | `127.0.0.1:18886` |
| TLS lab | `127.0.0.1:18887` hợp lệ, `127.0.0.1:18888` chứng chỉ hết hạn dành cho test |
| Backend / frontend | `127.0.0.1:18082` / `127.0.0.1:5175` |

1. Sau phê duyệt LAN, giữ loopback cho các profile đang dùng. Tạo listener TLS riêng ở đúng IP/DNS máy lab ESP32 có thể tới. Cấp leaf với SAN tương ứng host hoặc IP, kiểm CA/hostname/date, giữ private key cục bộ. Giữ listener hết hạn trên loopback. Không dùng listener plaintext cho nghiệm thu.
2. Giới hạn inbound TCP đến listener LAN từ mạng lab hoặc địa chỉ thử đã được duyệt, giữ backend, DB và frontend loopback. Không mở WAN. Bật xác thực thiết bị, tắt anonymous, ACL subscribe/publish đúng topic allowlist và đúng device ID, giữ HMAC key riêng. Phương án dùng CA lab và username/password thiết bị trên TLS phù hợp với profile hiện có.
3. Kiểm positive/negative TLS, ACL chéo, heartbeat, clock, policy ack trước khi nối vào quy trình mở cửa. M5.5A có loopback Paho TLS trên laptop; ứng viên ESP32 chưa chạy Wi-Fi/TLS. [Profile Hardware M5.3](M5_3_HARDWARE_PROFILE_REPORT.md) · [TLS loopback](M5_5A_TELEMETRY_PREPARATION_REPORT.md)

## 14. File thêm và sửa

| Nhóm | Thay đổi trong đợt này |
| --- | --- |
| Firmware mới | `integrated/CMakeLists.txt`, `sdkconfig.defaults`, `partitions.csv`, `fetch_tv3_libraries.py`, `main/CMakeLists.txt`, `main/idf_component.yml`, `main/access.{cpp,h}`, `main/app.cpp`, `main/embedded.{cpp,h}`, `main/provision.{cpp,h}` và `tests/integration_test.cpp`. |
| Transport chung | `iot_client.{cpp,h}` công bố cờ mất kết nối cho gate phần cứng; `iot_clock.{cpp,h}` sở hữu hàm định dạng UTC; `iot_telemetry.{cpp,h}` dùng hàm này từ clock. |
| Tài liệu | Báo cáo này, README, `docs/PROGRESS.md`, đính chính điều kiện cách ly ở `M5_5B_1_HARDWARE_VERIFICATION_REPORT.md`. |
| Local Git-ignore | Cache bốn thư viện, log, ELF/BIN và bảng partition. |
| Đối chiếu | Sketch TV3, DOCX, backend policy và MQTT contract vẫn ở bản trước khi tích hợp. Các file local có sẵn vẫn được giữ riêng. |

## 15. Kết quả regression

| Lệnh PowerShell ở root | Kết quả |
| --- | --- |
| `./tcp-lock-Infra/scripts/test-m2.ps1` | Exit 0. 19 backend, 2 Chrome API, 10 Vitest, 4 Chrome mock. Lint, typecheck và frontend build đạt. Bộ M2 skip có chủ đích 3 test MQTT. |
| `./tcp-lock-Infra/scripts/test-m4.ps1` | Exit 0. 19 backend trùng bộ M2, 3 MQTT thật qua broker local và 6 Python Simulator đạt. |
| Tổng không trùng | **44/44 PASS** sau khi tính ba MQTT ở M4. Backend test dùng PostgreSQL loopback 55434 và Mosquitto loopback 18885. |

Cảnh báo Starlette TestClient/HTTPX và tự động hóa Chrome về màu xuất hiện trong log; hai script trả exit 0. Chrome mock chỉ là kiểm tra UI với dữ liệu thử. M4 dùng backend, DB, MQTT/SIM thật trong môi trường local; không có ESP32 tích hợp. [Baseline M5.2](M5_2_BASELINE_TEST_REPORT.md) · [Test Plan](docs/TEST_PLAN.md)

## 16. Kiểm thử C++

| Bộ test và source dùng chung | Kết quả |
| --- | --- |
| `clock_test` từ probe | 31/31, UTC, HMAC, freshness, refresh và ràng buộc clock. |
| `telemetry_test` từ probe | 25/25, heartbeat, thay đổi trạng thái, phiên, clock và publication. |
| `integration_test` | 38/38. Request/response, sai session/request, expiry, duplicate, PENDING/GRANTED, command replay, receipt khôi phục/lỗi ghi, enrollment fail-closed, HMAC/time/policy, mode/dual, lịch/tạm thời, đầy queue, ACK idempotent, phục hồi blob, deadline clock và FSM relock. |

Dùng GCC cho cJSON của IDF, G++ C++17 với `-Wall -Wextra -Werror -pedantic`, OpenSSL cho HMAC host. Kiểm thử locale UTC+7 bằng timestamp xác định. Biên dịch `transport-probe/main/iot_clock.cpp`, `iot_wire.cpp`, `iot_telemetry.cpp` và `integrated/main/access.cpp` cùng từng file test. FSM nằm trong header dùng chung và có kiểm trực tiếp. Phục hồi xài serialization được firmware dùng, backend/NVS thật, mất điện, UART, PWM, và TLS ESP32 cần chạy riêng. [Test C++ mới](firmware/esp32-arduino/integrated/tests/integration_test.cpp)

## 17. Kết quả build và bộ nhớ

**BUILD PASS, exit 0**. Docker chạy từ image đã có, `--pull never`, `--network none`, không attach thiết bị. Lượt đầu gặp lỗi cảnh báo/lỗi kiểu dữ liệu C++ trong module mới, đã sửa trước lượt cuối. `idf.py build`, `size` và `size-components` thành công. Môi trường cuối dùng Linux riêng trong container để giới hạn lỗi filesystem Windows. Có thể dựng lại từ root PowerShell khi image, `transport-probe/managed_components`, lock và cache thư viện đã sẵn sàng:

```powershell
$fw = (Resolve-Path firmware/esp32-arduino).Path
$idf = 'espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99'
@'
set -eu
. /opt/esp/idf/export.sh
base=/tmp/tcp-lock
out=/workspace/integrated/build/artifacts
mkdir -p "$base/transport-probe" "$base/integrated/build" "$out"
cp -r /workspace/transport-probe/main "$base/transport-probe/"
cp -r /workspace/integrated/main /workspace/integrated/CMakeLists.txt /workspace/integrated/sdkconfig.defaults /workspace/integrated/partitions.csv "$base/integrated/"
cp /workspace/transport-probe/dependencies.lock "$base/integrated/dependencies.lock"
cp -r /workspace/transport-probe/managed_components "$base/integrated/"
cp -r /workspace/integrated/build/vendor "$base/integrated/build/"
cd "$base/integrated"
idf.py -D IDF_TARGET=esp32 -D SDKCONFIG="$base/integrated/build/sdkconfig.integrated" build >"$out/build.log" 2>&1
idf.py size >"$out/size.txt"
idf.py size-components >"$out/components.txt"
cp build/tcp_lock_integrated.elf build/tcp_lock_integrated.bin build/bootloader/bootloader.bin build/partition_table/partition-table.bin build/flasher_args.json "$out/"
python "$IDF_PATH/components/partition_table/gen_esp32part.py" build/partition_table/partition-table.bin >"$out/partitions.decoded.txt"
cmp /workspace/transport-probe/dependencies.lock dependencies.lock
sha256sum "$out"/*.bin "$out"/*.elf
'@ -replace "`r", '' | docker run --rm -i --pull never --network none --mount "type=bind,source=$fw,target=/workspace" $idf bash -s
```

Nếu cần tạo lại cache thư viện đã duyệt, chạy `python firmware/esp32-arduino/integrated/fetch_tv3_libraries.py`. Lệnh này cần truy cập Arduino Library Manager. Lệnh Docker phía trên sao chép lock và cache sẵn có, không chạy cập nhật dependency.

| Chỉ số tĩnh | Giá trị cuối |
| --- | --- |
| BIN app | 1.051.536 byte (`0x100B90`); `size` báo image 1.051.415 byte trước padding. |
| Factory app / margin | 1.966.080 byte, còn 914.544 byte (`0xDF470`, 47% theo tool). |
| IRAM | 95.611/131.072 byte (72,95%). |
| DRAM | 49.360/180.736 byte (27,31%). |
| Flash Code / Flash Data | 783.360 / 155.468 byte. |

Cảnh báo dependency gồm header FreeRTOS cũ, thiếu field initializer trong Arduino network/audio, cảnh báo PSK không bật của lớp `NetworkClientSecure`, constant LCD deprecated và biến không dùng trong ESP32Servo. Thiết kế MQTT/TLS của ứng viên dùng CA với ESP-MQTT. Heap tối thiểu, stack high-water mark, watchdog và handshake TLS thực tế chưa đo trên chip.

Artifacts tại [integrated/build/artifacts](firmware/esp32-arduino/integrated/build/artifacts), được Git-ignore. `flasher_args.json` liệt kê offsets build, `partitions.decoded.txt` giải mã table đã build. SHA-256 từ lượt cuối:

| File | SHA-256 |
| --- | --- |
| `tcp_lock_integrated.bin` | `a28386dd950b9f5c6dcb4a9a50bf44412af8abffff4077fa4a3672672bf30ba5` |
| `tcp_lock_integrated.elf` | `6811c4342a64cb00ebe41002ef8344e4d8c56496e454fd66e6d6f82213a3662c` |
| `bootloader.bin` | `3104f9a7da1c319dce90ad7003ce3d221f75e8f5e88f615db674ebc7bd95a5ad` |
| `partition-table.bin` | `8ba8103b1634d6d58b694bbed08e5d768246a74877770e2805ad984f99ec8862` |

## 18. Ma trận DOCX · 19 use case, 13 scenario, 13 NFR

**IMPLEMENTED** chỉ xác nhận có code trong phạm vi ghi ở dòng. **BUILD PASS** là build/link. **HOST TEST PASS** là lớp laptop, chỉ áp dụng cho tập test nêu tại mục 15–16. **PARTIAL** còn hạng mục code, đo lường hoặc tích hợp. **BLOCKED** có điều kiện bên ngoài cần giải quyết. **NOT RUN** dành cho kịch bản chưa thực hiện. Toàn bộ cột Board là nghiệm thu trên **ứng viên** này.

Tên nguồn ngắn trong bảng. [Backend](tcp-lock-Backend/app) · [Simulator](tcp-lock-Simulator) · [Policy, journal, dedup](firmware/esp32-arduino/integrated/main/access.cpp) · [Driver/FSM](firmware/esp32-arduino/integrated/main/embedded.cpp) · [Điều phối](firmware/esp32-arduino/integrated/main/app.cpp) · [Regression Test Plan](docs/TEST_PLAN.md) · [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx)

| Use case | Trạng thái và căn cứ | Board |
| --- | --- | --- |
| UC-01 · Quản lý người dùng | **IMPLEMENTED** ở backend/UI baseline, có role, cập nhật/vô hiệu hóa và lưu lịch sử. Code ESP32 dùng user mapping qua policy. | NOT RUN |
| UC-02 · Đăng ký và quản lý vân tay | **BLOCKED** cho enrollment vật lý. Backend có command/mapping, TV3 có quy trình lấy hai mẫu; ứng viên chỉ đọc capacity và trả FAILED an toàn. Mục 10. | NOT RUN |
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

| Scenario | Kết quả laptop / code liên quan | Board |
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

| NFR | Trạng thái và bằng chứng | Board |
| --- | --- | --- |
| NFR-01 · <2 giây đến quyết định | **PARTIAL**. PendingAccess chờ tối đa 2 giây; đo từ nhận dạng thật đến quyết định và PWM với Wi-Fi ổn định. | NOT RUN |
| NFR-02 · Dashboard 1–2 giây | **PARTIAL**. Publish door/state khi đổi trạng thái; cần đo end-to-end từ reed tới UI. | NOT RUN |
| NFR-03 · Offline ngắn và log | **HOST TEST PASS** cache/clock/journal. Kiểm NVS/ACK với Wi-Fi thật. | NOT RUN |
| NFR-04 · Auth API, remote chỉ Admin | **IMPLEMENTED** ở backend/API và MQTT thiết bị riêng. Đánh giá end-to-end credential, role và ACL tại lab. | NOT RUN |
| NFR-05 · Dữ liệu vân tay | **IMPLEMENTED**. Firmware gửi slot, backend lưu mapping ID; template thuộc AS608. Enrollment thật đang blocked. | NOT RUN |
| NFR-06 · Access log không sửa qua UI | **IMPLEMENTED** trong API/UI baseline, audit tách trạng thái command. | NOT RUN |
| NFR-07 · Command ID/ACK/timeout | **HOST TEST PASS** command dedup/expiry. ACK cuối theo PWM; enrollment blocked. | NOT RUN |
| NFR-08 · Demo bằng policy cục bộ | **PARTIAL**. Offline có smoke logic; khởi động độc lập sau mất nguồn cần provisioning/UTC. | NOT RUN |
| NFR-09 · Heartbeat/last_seen/health | **HOST TEST PASS** telemetry; cần đo TTL, stale, reconnect và mất sensor. | NOT RUN |
| NFR-10 · Door/device ID | **IMPLEMENTED** ở schema MQTT/backend; profile hiện dùng một board/một cửa. | NOT RUN |
| NFR-11 · Fail-secure | **HOST TEST PASS** với clock/cache/policy/load lỗi, xác nhận egress cơ khí với TV3. | NOT RUN |
| NFR-12 · Idempotency | **HOST TEST PASS** UUID command, receipt, re-sync ACK. Kiểm DB một bản ghi và tác động servo khi broker retry thực. | NOT RUN |
| NFR-13 · Risk giải thích được | **IMPLEMENTED** ở backend rule-based, cần đối chiếu chuỗi event nguồn trên UI khi thử board. | NOT RUN |

## 19. Blocker và phụ trách

| Ưu tiên | Phụ trách | Việc và phụ thuộc |
| --- | --- | --- |
| P0 | TV2 + người dùng + TV3 | Xác nhận cách ly board và đúng COM3. Sao lưu 4 MiB, xác minh digest, trích partition gốc. Chốt layout và rollback trước khi xin phép flash. |
| P0 | TV1 | Thống nhất enrollment lifecycle và đối soát mapping với TV2/TV3 theo mục 10. Quyết định cách theo dõi timeout từ ứng viên, các bản ghi re-sync bị từ chối và ý nghĩa health khi reed hoạt động nhưng AS608 lỗi. |
| P0 | TV3 + TV2 | Xác nhận wiring nguồn, chuyển sang VIN và provision UART khi USB-C rút, nguồn UTC sau power loss, egress cơ khí. Xác minh servo/reed và cold boot. |
| P1 | TV2 + người dùng | Xin phép riêng LAN/TLS, đặt IP/DNS/SAN, phạm vi Firewall/ACL. Kiểm broker và provisioning trước khi thử bất kỳ lệnh mở qua mạng. |
| P1 | TV1 + TV2 + TV3 | Chạy M5.9, lưu log đã lọc, đối chiếu DB/UI, đo latency/RAM/stack và lượng ghi policy NVS, power-cycle và đánh dấu từng hàng Hardware. |
| P2 | TV2 + TV3 | Xác nhận nguyên trạng package/liên kết tĩnh và giấy phép Keypad/LCD trước khi phân phối ảnh; thu log build gốc từ TV3 nếu còn. |

## 20. Hướng dẫn flash dự kiến

Chỉ sau khi người dùng xem báo cáo, phê duyệt flash riêng và có backup đã kiểm ở mục 2. So vùng `0x1000`, `0x8000`, `0x10000` và vùng sẽ được firmware ghi lúc boot với partition gốc. Nếu phát hiện chồng lấn dữ liệu cần giữ hoặc mục bảo mật khác M5.5B.1, dừng và chốt phương án lưu giữ/khôi phục trước. Xác nhận lại COM3, USB độc lập, không adapter/VIN/ngoại vi, boot mode, Flash ID, security và SHA-256 artifacts. Dùng esptool theo cú pháp v4.5.1 với file offsets trong `flasher_args.json`: bootloader `0x1000`, partition table `0x8000`, app `0x10000`, build mode `DIO`, `40m`, `4MB`. Phê duyệt và bản đồ gốc phải thống nhất trước khi dựng lệnh `write_flash`. Sau ghi được duyệt, xác minh tool báo thành công, đối chiếu image và log boot, rồi tắt USB trước khi đấu lại nguồn/ngoại vi. Không chạy erase toàn flash hoặc ghi eFuse. Đợt này dừng ở artifact.

## 21. Hướng dẫn rollback

Dùng raw dump đã kiểm cho đúng board, đủ 4.194.304 byte, đúng digest, cờ bảo mật tương thích và có phê duyệt ghi riêng. Board phải cách ly và COM được nhận diện lại. Khôi phục ảnh gốc từ offset `0x000000` bằng tham số bảo toàn header/mode flash của ảnh gốc; không tự chọn lại flash mode hoặc frequency. Xác minh đọc lại/digest trong cùng phiên trước khi boot nếu điều kiện cho phép. Kiểm boot firmware gốc, partition, ngoại vi và cấu hình TV3. Full restore đưa NVS và dữ liệu flash về thời điểm backup, có thể làm mất log phát sinh sau đó. AS608 vẫn có cơ sở mẫu riêng. Bản ứng viên không thay đổi template. Nếu chưa có dump chuẩn hoặc eFuse đã thay đổi, dừng để xác minh đường khôi phục. [Báo cáo xác minh USB](M5_5B_1_HARDWARE_VERIFICATION_REPORT.md)

## 22. M5.9 · Hardware Acceptance Testing

| Thứ tự | Kịch bản | Điều kiện đạt / bằng chứng |
| --- | --- | --- |
| 1 | Xác minh USB-only, backup, partition và rollback | Hai digest giống nhau nếu đọc hai lần được. Ảnh gốc và vùng ghi đã đối chiếu, có phê duyệt flash riêng. |
| 2 | Boot ứng viên ở vị trí thử an toàn | Đúng image/phiên bản, NVS khỏe, boot ổn. Ghi log reset reason, heap hiện tại/tối thiểu và stack từng task khi chạy tải. |
| 3 | Ghép ngoại vi và cấp nguồn VIN theo TV3 | Cold boot, không brownout khi servo tải, reed/button đúng cực tính, LCD/phím/buzzer hoạt động, egress cơ khí kiểm riêng. Có số đo nguồn nếu có công cụ. |
| 4 | Provision Wi-Fi/TLS ở lab được duyệt | TLS CA, SAN, thời gian và credential đúng; CA/hostname sai, cert hết hạn hoặc ACL khác device đều thất bại. Xác minh cold-boot bootstrap và reconnect. |
| 5 | Heartbeat và trạng thái | 10 giây một heartbeat, connection ID đổi khi reconnect, stale đúng contract, `APPLIED` sau commit, reed đổi đến UI trong mục tiêu 1–2 giây. So trạng thái vật lý với reed và PWM. |
| 6 | Online, lịch, dual, risk/lockdown | Chạy SC-01–SC-07 và SC-09–SC-12 đủ deny/grant. GRANTED đến từ đúng phiên, duplicate và timeout không mở. Mục tiêu <2 giây từ nhận dạng tới quyết định trong điều kiện thường. |
| 7 | Remote và idempotency | Role Admin, policy/mode hợp lệ, log ACK và audit. Duplicate, lần đến muộn, ngắt phiên sau ACCEPTED và reconnect không tự chạy lại. Kiểm chốt bằng quan sát. |
| 8 | Offline/re-sync | SC-08 và SC-13. Ngắt sóng sau khi đã áp policy, thử ngoài lịch/cache cũ/hết hạn/clock mất tin cậy, queue đầy, ACK muộn/lặp/sai phiên và power loss có kiểm soát. Log cũ phục hồi, không cấp quyền dựa trên UTC của lần boot trước và không nhân bản trong DB. |
| 9 | Enrollment sau khi TV1 xử lý blocker | Hai lần lấy mẫu, capacity và slot đã có template, timeout từng pha, mất ACK và mapping reconciliation. Ghi bằng chứng cùng correlation ID, không lưu ảnh/mẫu ra ngoài AS608. |

Mỗi ca ghi thời gian, commit/hash ứng viên, trạng thái nguồn, input, observed result, log correlation đã lọc và trạng thái PASS/FAIL. Kịch bản thiếu phép hoặc thiết bị ghi BLOCKED/NOT RUN. Báo cáo này dừng trước thao tác serial, flash, LAN và nghiệm thu board.
