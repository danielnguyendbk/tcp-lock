# M5.5B.1 · Xác minh phần cứng ESP32

**Ngày 10/12/2026 · PASS nhận diện board qua USB.** Esptool xác nhận ESP32 của dự án ở **COM3**, chip **ESP32-D0WD-V3 v3.1** và flash **4 MiB**. PSRAM và runtime Wi-Fi/TLS/MQTT trên board chưa xác minh.

**Đính chính điều kiện phép thử.** Người dùng xác nhận sau đó rằng lúc kiểm tra đã rút VIN nhưng vẫn giữ dây ngoại vi. Kết quả nhận diện qua USB và đọc thông tin chip được giữ nguyên. Phép thử đó chưa xác nhận điều kiện cách ly ngoại vi hoặc an toàn nguồn.

## 1. Git và môi trường

| Hạng mục | Kết quả |
|---|---|
| Branch | `feature/arduino-iot-integration` |
| HEAD | `ceb32a7a95297c590a4802069f6da5f72fd14796` |
| `origin/main` cục bộ | Cùng hash với HEAD tại lúc kiểm tra. Người dùng xác nhận đã fetch và không có commit mới. |
| Workspace | Đã có thay đổi tài liệu, cấu hình VS Code và hạ tầng/firmware thử nghiệm từ các mốc trước. Nội dung M5.5B.1 được bổ sung vào report, README và PROGRESS. |
| Môi trường | Windows PowerShell. Docker Engine 29.2.1, không có container đang chạy khi kiểm tra. Broker/backend không cần cho phép thử này. |
| Toolchain TV2 | Image ESP-IDF 5.5.2 đã có, digest `sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99`. Lockfile SHA-256 `6a5fce3db1a8a0d5d6762aa1f6a7dc23d7155988163c960afb97dc5fc6c44fe0`. |

Đối chiếu BR-07, BR-08/18 và NFR-09/11 với DOCX gốc. Phép thử USB xác nhận danh tính và cấu hình chip. Trạng thái cửa, trạng thái chốt và online/stale cần bằng chứng riêng trong bước tích hợp. [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx) · [Hợp đồng MQTT](docs/MQTT_CONTRACT.md) · [M5.4](M5_4_IOT_TRANSPORT_REPORT.md) · [M5.5A](M5_5A_TELEMETRY_PREPARATION_REPORT.md)

## 2. Hardware Profile

| Nguồn bằng chứng | Thông tin |
|---|---|
| Ảnh/sơ đồ do TV3 cung cấp, theo mô tả của người dùng | ESP32 DevKit V1 30 chân, USB-C, USB–UART CH340C, ổn áp 1117 3,3 V, adapter 5 V–2 A, breadboard MB-102 và tụ lọc. Ngoại vi gồm AS608, LCD1602 I²C với level shifter, servo MG90S, reed switch, buzzer 3 chân active-low, keypad 4×4 và nút Exit. Tên module, biến thể CH340C và IC ổn áp lấy từ thông tin phần cứng được cung cấp. |
| TV3 báo cáo | Các linh kiện đã được thử với nguồn adapter. TV3 xác nhận chưa sửa firmware. |
| Sơ đồ nguồn vận hành độc lập | Adapter 5 V cấp VIN, servo, LCD và shifter HV. ESP32 3V3 cấp AS608, buzzer và shifter LV. GND chung. Theo quy trình TV3, tách USB khi dùng VIN. |
| Phép thử trực tiếp M5.5B.1 | COM3 qua USB được người dùng xác nhận. Lúc thử đã rút VIN, ngoại vi vẫn nối theo đính chính của người dùng. Windows nhận cầu USB–UART dòng CH340. ROM trả chip và flash qua esptool. |
| Chưa đo | Điện áp thực, dòng, sụt áp khi servo chạy và mức logic tại các chân. Người dùng chưa có đồng hồ vạn năng. Phép thử này không xác nhận nguồn hoặc ngoại vi. |

## 3. GPIO đối chiếu với sketch TV3

| Kết nối | Sơ đồ TV3 | Sketch hiện có | Kết quả |
|---|---:|---|---|
| AS608 RX2 phía ESP32 | 16 | `HardwareSerial mySerial(2)`, RX là đối số thứ ba của `begin(57600, SERIAL_8N1, 16, 17)` | Khớp, nối tới TX cảm biến |
| AS608 TX2 phía ESP32 | 17 | TX là đối số thứ tư của `begin` | Khớp, nối tới RX cảm biến |
| LCD SDA | 21 | `Wire.begin(21, 22)` | Khớp |
| LCD SCL | 22 | `Wire.begin(21, 22)` | Khớp |
| Servo MG90S | 13 | `SERVO_PIN` và `doorServo.attach(SERVO_PIN)` | Khớp, góc lệnh chưa phải phản hồi vị trí chốt |
| Reed | 4 | `DOOR_SENSOR_PIN`, `INPUT_PULLUP`, mức HIGH là OPEN | Khớp |
| Exit button | 5 | `EXIT_BTN_PIN`, `INPUT_PULLUP`, nhấn ở mức LOW | Khớp |
| Buzzer | 23 | `BUZZER_PIN`, output, `BUZZER_ACTIVE_LOW = true` | Khớp |
| Hàng keypad | 27, 14, 19, 18 | `rowPins` | Khớp cả thứ tự |
| Cột keypad | 32, 33, 25, 26 | `colPins` | Khớp cả thứ tự |

GPIO5 là chân strapping trên ESP32 cổ điển. Cần thử boot khi nút Exit được giữ và xác minh đường thoát cơ khí độc lập ở lần ghép thật. GPIO16/17 cần đối chiếu module, vì một số module dùng chúng cho PSRAM. [Khai báo sketch](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino#L11) · [Khởi tạo I²C và UART](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino#L1040) · [Bảng GPIO Espressif](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32/api-reference/peripherals/gpio.html)

## 4. COM port và USB–UART driver

| Thuộc tính trực tiếp từ Windows | Kết quả |
|---|---|
| Device | `USB-SERIAL CH340 (COM3)`, trạng thái `OK`, PnP ProblemCode 0 |
| Hardware IDs | `USB\VID_1A86&PID_7523&REV_8134`, `USB\VID_1A86&PID_7523` |
| Driver | Provider `wch.cn`, version `3.9.2024.9`, INF `oem134.inf`, Windows báo đã ký |
| Truy cập serial | **PASS** · Esptool giao tiếp được ở 115200, dùng reset tự động vào ROM bootloader. |

Truy vấn CIM trong sandbox trả Access denied. Chạy lại PnP và truy vấn đúng thiết bị với quyền công cụ rồi đọc được metadata. Tên thiết bị trên Windows xác nhận họ CH340, còn hậu tố CH340C dựa vào TV3.

## 5. Esptool

Đã dùng executable sẵn có trong `%LOCALAPPDATA%\Arduino15\packages\esp32\tools\esptool_py\4.5.1\esptool.exe`. Lệnh `version` trả **4.5.1**. Không tìm thấy `arduino-cli`, `esptool` hoặc `espefuse` trên PATH. Python hiện tại cũng không có module `esptool`/`espefuse`. Giữ driver và các công cụ hiện có.

## 6. Chip model và revision

| Lệnh đọc qua COM3 | Kết quả |
|---|---|
| `--baud 115200 --before default_reset --after hard_reset --no-stub flash_id` | Exit 0. Dò tự động thử giao thức đầu, sau đó fallback và nhận đúng ESP32. Reset ra khỏi bootloader qua RTS. |
| Model và revision | **ESP32-D0WD-V3**, **revision v3.1** |
| Tính năng CPU theo esptool | Dual Core, 240 MHz, Wi-Fi, Bluetooth, VRef calibration in eFuse, Coding Scheme None |
| Crystal | 40 MHz |

MAC được che trước khi hiện đầu ra và lược khỏi báo cáo. Thông tin CPU là nhận diện từ công cụ, Wi-Fi/Bluetooth chưa chạy thử ở mốc này.

## 7. Flash size thực tế

Esptool đọc JEDEC manufacturer **`0x68`**, device **`0x4016`**, detected flash size **4 MiB** tương ứng **4.194.304 byte**. Bảng ID flashrom ánh xạ `0x68` tới Boya/BOHONG. Mã model đầy đủ của IC chưa có xác minh từ nhãn vật lý. Kết quả 4 MiB là dung lượng chip flash trên board. Layout partition và cờ flash mode/size của firmware đang chạy chưa được đọc. Cấu hình ứng viên M5.5A từng build với flash 2 MiB và app partition 1 MiB vẫn là giá trị của bản thử nghiệm. [Bảng JEDEC flashrom](https://github.com/flashrom/flashrom/blob/main/include/flashchips.h) · [Báo cáo build M5.5A](M5_5A_TELEMETRY_PREPARATION_REPORT.md#3-flash-partition-và-heap)

## 8. PSRAM

**NEED_VERIFICATION.** `flash_id` xác minh SPI flash, còn kết quả này không đủ để khẳng định có hay không có PSRAM ngoài chip. Bước phù hợp là đọc mã module trên vỏ shield và đối chiếu datasheet, hoặc dùng log chẩn đoán có sẵn từ TV3. Chưa cần flash chỉ để xác minh mục này. Build ứng viên tạm thời chưa được tính thêm ngân sách PSRAM.

## 9. Security configuration

`get_security_info` thoát 1 vì ROM ESP32 cổ điển trả `Invalid (unsupported) command 0x14`. Fallback đọc hai thanh ghi trạng thái eFuse dùng `read_mem` với `--no-stub` và `--after hard_reset`. Cả hai lượt đọc thành công. Chỉ các cờ đã giải mã được ghi lại.

| Cờ | Kết quả trực tiếp | Căn cứ |
|---|---|---|
| Flash Encryption | **Tắt** | Thanh ghi đọc `0x3FF5A000`, `FLASH_CRYPT_CNT` có 0 bit bật. Esptool xác định bật khi số bit bật là lẻ. |
| Secure Boot v1 / v2 | **Tắt / Tắt** | Thanh ghi đọc `0x3FF5A018`, `ABS_DONE_0` và `ABS_DONE_1` đều 0. |
| UART download | **Khả dụng** | `UART_DOWNLOAD_DIS` bằng 0. Các lệnh ROM qua COM3 đã thành công. |
| Cấm mã hóa thủ công khi download | **Cờ disable chưa set** | Bit `DISABLE_DL_ENCRYPT` bằng 0. |

Đây là kết quả cho các cờ được đọc tại thời điểm thử, không phải kiểm kê toàn bộ eFuse. Không ghi flash/eFuse hay đọc NVS. [Bộ giải mã ESP32 của esptool 4.5.1](https://raw.githubusercontent.com/espressif/esptool/v4.5.1/esptool/targets/esp32.py) · [Bảng eFuse ESP32 của ESP-IDF 5.5.2](https://raw.githubusercontent.com/espressif/esp-idf/v5.5.2/components/efuse/esp32/esp_efuse_table.csv)

## 10. Tương thích toolchain và thư viện

TV3 báo Arduino ESP32 Core **4.0.0** đang hiện installed. Phiên bản dùng để build binary hiện chạy trên board chưa xác minh. Trên laptop, cây Arduino15 hiện có core **2.0.17**. Build ứng viên TV2 tiếp tục dùng **ESP-IDF 5.5.2 + Arduino ESP32 3.3.5**, target `esp32`, image và dependency lock M5.4–M5.5A. Hai FQBN Arduino đã ghi nhận trước đây là `esp32:esp32:esp32doit-devkit-v1` và `esp32:esp32:esp32`. Cần log build từ TV3 để xác nhận profile gốc. [Manifest TV2](firmware/esp32-arduino/transport-probe/main/idf_component.yml)

| Thư viện TV3 báo | Điểm đối chiếu với sketch và toolchain TV2 |
|---|---|
| Adafruit Fingerprint Sensor Library 2.1.4 | Sketch dùng `HardwareSerial`, `begin(57600)` và giao thức AS608. Cần compile với bản 2.1.4 đúng nguồn, rồi xác minh UART2/đáp ứng sensor khi ghép board. [Upstream Adafruit](https://github.com/adafruit/Adafruit-Fingerprint-Sensor-Library) |
| ESP32Servo 3.2.1 | Bản upstream có hỗ trợ nhánh Arduino-ESP32 3.x dùng LEDC. Kiểm trước `attach`, `write`, cấp kênh/timer và tần số PWM khi ghép với Arduino 3.3.5 dưới dạng IDF component. [Release 3.2.1](https://github.com/madhephaestus/ESP32Servo/releases/tag/3.2.1) · [Mã LEDC](https://github.com/madhephaestus/ESP32Servo/blob/f728221/src/ESP32PWM.cpp) |
| Keypad 3.1.1 | Sketch dùng API ma trận, GPIO số và thứ tự chân như bảng. Rủi ro tích hợp chủ yếu ở mapping, debounce và cách driver GPIO chạy cùng task mạng. [Metadata Keypad 3.1.1](https://raw.githubusercontent.com/Chris--A/Keypad/master/library.properties) |
| LiquidCrystal I²C Frank de Brabander 1.1.2 | Khóa đúng package để giữ constructor theo địa chỉ/kích thước, `init()` và `backlight()`. Có các fork trùng tên. Cần compile thử với core 3.3.5 và đối chiếu địa chỉ I²C/level shifter khi ghép. [Arduino Library](https://docs.arduino.cc/libraries/liquidcrystal-i2c/) |
| Wire và Preferences | Có trong Arduino core. Cần kiểm I²C và hành vi đọc dữ liệu cấu hình cũ từ NVS khi đổi build. |

Đây là review API và dependency. Lượt này chưa biên dịch sketch TV3 cùng bốn thư viện và chưa chạy ngoại vi.

## 11. Phương án sao lưu firmware gốc

**Trạng thái NOT RUN · chờ cách ly board.** Người dùng đã phê duyệt có điều kiện việc đọc toàn bộ flash. Vị trí đề xuất là **`%LOCALAPPDATA%\TCP-Lock\FirmwareBackups`**. Đã xác nhận đường dẫn dự kiến nằm ngoài checkout và OneDrive. Thư mục chưa được tạo. Trước khi đọc, giữ ACL theo tài khoản Windows đang vận hành, kiểm tra không có junction sang vùng đồng bộ, và dùng tên file mới chứa ngày/giờ hoặc UUID.

1. Xác nhận board vẫn là COM3 và chỉ nối USB. Kiểm lại flash ID và đóng Serial Monitor trước khi đọc.
2. Dùng esptool 4.5.1, 115200 baud, `default_reset` và `hard_reset`. Lệnh dự kiến là `read_flash 0x000000 0x400000 <file-cục-bộ>`. Dùng stub mặc định để đọc SPI flash. Stub chỉ chạy trong RAM ở phép thử đọc này.
3. Kiểm exit 0, file đúng **4.194.304 byte**, sau đó tính SHA-256 bằng `Get-FileHash -Algorithm SHA256 -LiteralPath $backup`. Lưu metadata bên cạnh file, gồm timestamp, số byte, SHA-256, model/revision, flash ID, esptool và trạng thái eFuse đã kiểm. Nếu cần độ tin cậy cao hơn, đọc lần hai trong cùng phiên được duyệt và so hai digest, bảo đảm giữ nguyên nguồn và điều kiện thử.
4. File raw có thể gồm bootloader, partition table, app, NVS, tùy chọn OTA và dữ liệu cấu hình. Giữ file trên máy. Khi cần khôi phục, dùng đúng board, offset, dung lượng và bản sao đã kiểm SHA-256. Xác minh cờ bảo mật, giữ nguyên cấu hình image gốc và chỉ ghi sau khi có phê duyệt riêng. Khôi phục toàn flash sẽ trả NVS về thời điểm backup. Sau ghi, kiểm byte/đọc lại theo phương án được duyệt và kiểm boot firmware gốc.

Flash Encryption hiện tắt, nên phải coi dump có thể chứa dữ liệu plaintext. Nếu trạng thái sau này thay đổi, dump có thể chứa ciphertext gắn với khóa và offset của thiết bị, hoặc UART download bị hạn chế. Secure Boot có thể yêu cầu ảnh đúng chữ ký/khóa, và dump flash không sao lưu eFuse để hoàn tác trạng thái khóa. Khi cờ bảo mật hoặc đường download thay đổi, dừng để đánh giá khả năng khôi phục theo tài liệu Espressif. [Lệnh đọc flash esptool v4](https://docs.espressif.com/projects/esptool/en/release-v4/esp32/esptool/basic-commands.html#read-flash-contents-read-flash) · [Flash Encryption](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32/security/flash-encryption.html) · [Secure Boot v2](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/security/secure-boot-v2.html)

## 12. Blocker và đề xuất M5.5B.2

- **Chờ cách ly board.** Người dùng báo chỉ rút VIN và vẫn nối ngoại vi. Sau khi xác nhận đã ngắt adapter, VIN, toàn bộ ngoại vi và chỉ nối USB, có thể sao lưu cục bộ 4 MiB, kiểm kích thước và SHA-256 rồi xác nhận phương án khôi phục.
- **Cần TV3 xác nhận** mã module hoặc bằng chứng PSRAM và log compile/upload gốc để biết core, FQBN, flash mode và partition profile. Công việc song song sau khi thống nhất dependency là compile sketch ứng viên với bốn thư viện đúng version, đo kích thước và chốt partition có margin cho flash 4 MiB.
- **Chưa nghiệm thu ngoại vi, Wi-Fi/TLS/MQTT, clock hoặc heartbeat trên board.** Thử nguồn/servo cần setup đúng sơ đồ TV3 và điều kiện an toàn. LAN và mọi thao tác flash thuộc bước được phê duyệt riêng.
