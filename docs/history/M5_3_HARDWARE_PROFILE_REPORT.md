# M5.3 · Hardware Integration Profile

## 1. Kết luận M5.3

| Phạm vi | Kết quả | Bằng chứng |
|---|---|---|
| Hardware Profile trên laptop | **PASS** | PostgreSQL và broker riêng trên loopback, registry hợp lệ, FastAPI/Vite/Chrome hoạt động, kiểm tra ACL MQTT 5 và clock HMAC đạt. Profile local và test vẫn truy cập được, hồi quy đạt 44/44 ca duy nhất. |
| Build firmware Arduino | **NOT RUN / NEED_VERIFICATION** | Đã xác định Arduino core và FQBN ứng viên từ máy này. Chưa xác minh đủ thư viện, board vật lý hoặc lệnh build có thể tái lập. |
| Kết nối và nghiệm thu ESP32 thật | **NOT RUN** | ESP32 chưa phát heartbeat vào Hardware Profile. Chưa flash, thử Wi-Fi/TLS hoặc nghiệm thu AS608, servo, reed switch và các SC trên board. |

## 2. Môi trường, branch và commit

- Kiểm chứng ngày **06/12/2026** · Windows PowerShell, workspace `<REPO_ROOT>`, branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`.
- Python 3.13.6, Node 24.14.0, npm 11.9.0, Docker Engine 29.2.1 và Compose v5.1.0 theo baseline M5.1/M5.2. Xác minh trong M5.3 bằng PostgreSQL 17.12, Mosquitto image 2.0.22, Vite 7.3.8 và Chrome 158.0.8127.108.
- Trước M5.3, README và PROGRESS đã có thay đổi chưa commit. Bốn file bàn giao và báo cáo M5.1/M5.2 chưa được Git theo dõi. Nội dung lần này được thêm vào README/PROGRESS, giữ các mục cũ. HEAD vẫn tại baseline.

Nguồn nghiệp vụ gốc là [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx). Đối chiếu cách triển khai với [kiến trúc](docs/ARCHITECTURE.md), [quyết định](docs/DECISIONS.md), [hợp đồng MQTT](docs/MQTT_CONTRACT.md), [kế hoạch triển khai](docs/IMPLEMENTATION_PLAN.md), [kế hoạch kiểm thử](docs/TEST_PLAN.md), [báo cáo M5.1](M5_1_SETUP_REPORT.md) và [baseline M5.2](M5_2_BASELINE_TEST_REPORT.md).

## 3. Kiến trúc Hardware Profile

Docker Compose project `tcp-lock-hardware` bật profile `hardware` trong file riêng. Project tạo network `tcp-lock-hardware_default`, volume `tcp-lock-hardware_pgdata` và hai container PostgreSQL/Mosquitto. Broker nạp ACL từ bind mount chỉ đọc, bản cấu hình làm việc nằm trong tmpfs. Đã kiểm tra bốn cổng trước khi chọn và không tìm thấy tài nguyên Wokwi còn dùng chúng. Dùng lại `postgres:17-alpine` và `eclipse-mosquitto:2.0.22` theo cấu hình hiện hành.

FastAPI chạy trên Windows, đọc PostgreSQL qua 55436 và kết nối Mosquitto qua 18886 bằng bridge hiện tại. Mỗi bridge chỉ subscribe topic của một device ID. Vite dùng `TCP_LOCK_API_TARGET` để proxy REST/WebSocket và `VITE_TCP_LOCK_DOOR_ID` để chọn cửa khi gọi snapshot. Trình duyệt nhận dữ liệu qua FastAPI. Luồng ESP32 thật sẽ kết nối vào broker qua listener TLS riêng sau khi thiết kế LAN được duyệt. [Bridge](tcp-lock-Backend/app/mqtt/bridge.py) · [Vite](tcp-lock-Frontend/vite.config.ts) · [Adapter API](tcp-lock-Frontend/src/services/api-access.ts)

## 4. File thêm và sửa

| File | Vai trò |
|---|---|
| [compose.hardware.yaml](tcp-lock-Infra/compose.hardware.yaml) | Project, network, volume, cổng và image riêng cho hardware. |
| [hardware.conf](tcp-lock-Infra/mosquitto/hardware.conf) | Cấu hình Mosquitto Dynamic Security, chặn anonymous/retain, giới hạn packet 65.536 byte. |
| [init-hardware-env.py](tcp-lock-Infra/scripts/init-hardware-env.py) | Bổ sung credential còn thiếu, tạo ACL và verifier cho broker. |
| [hardware-env.ps1](tcp-lock-Infra/scripts/hardware-env.ps1) | Nạp cấu hình hardware cho tiến trình PowerShell. |
| [hardware_registry.py](tcp-lock-Backend/app/mqtt/hardware_registry.py) | Provisioning registry có kiểm tra DB, broker và device ID trước khi ghi. |
| [hardware_probe.py](tcp-lock-Backend/app/mqtt/hardware_probe.py) | Smoke test MQTT 5 và clock trên laptop, đọc trạng thái DB trước/sau. |
| [.env.example](.env.example), [README](README.md), [PROGRESS](docs/PROGRESS.md) | Mô tả biến cấu hình, hướng dẫn chạy và kết quả đã kiểm chứng. |
| `M5_3_HARDWARE_PROFILE_REPORT.md` | Kết quả, hướng dẫn tái hiện và kế hoạch M5.4. |

## 5. Endpoint của ba profile

Mọi cổng host bên dưới dùng `127.0.0.1`. Cột API và web của profile test là các tiến trình chạy trong suite kiểm thử.

| Profile | Device chính | Door | PostgreSQL | MQTT | FastAPI | Web API |
|---|---|---|---|---|---|---|
| Local | `SIM-001` | `DOOR-001` | `tcp_lock` · 55432 | 18884 | 18080 | 5174 |
| Testing | `SIM-TEST` | Fixture tùy ca | `tcp_lock_test` · 55434 | 18885 | 18081 | 4174 |
| Hardware | `ESP32-001` | `DOOR-HW-001` | `tcp_lock_hardware` · 55436 | 18886 | 18082 | 5175 |

Playwright mock dùng 4173 và adapter mô phỏng trong frontend. [Cấu hình API Playwright](tcp-lock-Frontend/playwright.api.config.ts) · [Compose local/test](tcp-lock-Infra/compose.yaml)

## 6. Biến môi trường và secret

- `init-hardware-env.py` phát sinh năm giá trị ngẫu nhiên còn thiếu dưới tiền tố `TCP_LOCK_HARDWARE_` với hậu tố `DB_PASSWORD`, `MQTT_BACKEND_PASSWORD`, `MQTT_DEVICE_PASSWORD`, `MQTT_POLICY_KEY` và `ADMIN_PASSWORD`. Script kiểm tra trùng khóa, trùng credential và tái sử dụng secret local/test. Khóa HMAC tách khỏi mật khẩu MQTT.
- Hai lượt khởi tạo lần lượt bổ sung 5 và 0 giá trị. Đã kiểm tra 1.192 byte gốc của `.env` giữ nguyên và đầu ra của lượt thứ hai giống lượt đầu. `git check-ignore .env .env.hardware-mqtt.json` xác nhận Git bỏ qua cả hai.
- `.env.hardware-mqtt.json` chứa role, salt và verifier PBKDF2-HMAC-SHA512. Broker dùng bản sao quyền `0600` trong tmpfs. Hiện hai tài khoản MQTT là `backend` và `ESP32-001`. Username backend theo quy ước của bridge, mật khẩu sinh riêng cho broker hardware. Tài khoản đăng nhập web `hardware-admin` dùng CLI hiện có với Argon2.
- Dùng các PowerShell riêng cho từng profile. `hardware-env.ps1` đặt DB, host/port, device ID, credential và MQTT enabled cho tiến trình hiện tại. Tài khoản web và mật khẩu MQTT có mục đích riêng. Khi cấp credential lên board ở mốc sau, chỉ cấp credential dành cho thiết bị và khóa HMAC ứng với thiết bị.

## 7. Registry Door, Device và DoorSecurity

`provision()` thực hiện các insert trong một transaction và xác minh liên kết Device–Door. Chạy lặp giữ nguyên dữ liệu hiện có. Nếu device ID hoặc cửa đã gán trái cấu hình, transaction dừng. CLI được xác minh từ chối chạy khi nạp profile local. [Registry](tcp-lock-Backend/app/mqtt/hardware_registry.py)

| Thành phần | Kết quả đọc từ DB hardware |
|---|---|
| `doors` | `DOOR-HW-001`, tên **Cửa phần cứng**, vị trí **Phòng Lab**. |
| `devices` | `ESP32-001` gắn cửa trên, `active=true`, `online=false`. `last_seen`, `connection_id`, `position`, `actuator` đều null. |
| `door_security` | `NORMAL`, `dual_required=false`. Đây là cấu hình ban đầu của cửa. Việc cấp quyền vào vẫn cần người dùng, mapping và quyền/lịch hợp lệ. |
| `fingerprints` | 0 mapping của `ESP32-001`. |
| Migration seed | `SIM-001` có mặt trong DB hardware do migration `0002` chạy trên DB mới. Bridge và broker hardware chỉ phục vụ `ESP32-001`. Vite chọn `DOOR-HW-001`. DB local/test không có `ESP32-001`. |

## 8. MQTT authentication và ACL

ACL dùng `subscribeLiteral` để từ chối ngay SUBSCRIBE không hợp lệ qua SUBACK, cùng `publishClientSend` và `publishClientReceive` để kiểm soát phát và nhận. Mặc định từ chối cả ba quyền. Hai role chỉ có các topic dưới `iot/v1/devices/ESP32-001/` và đảo chiều giữa thiết bị/backend. [Mosquitto Dynamic Security](https://mosquitto.org/documentation/dynamic-security/) · [Định nghĩa role](tcp-lock-Infra/scripts/init-hardware-env.py)

| Chiều | Suffix được cấp quyền |
|---|---|
| Device phát, backend subscribe/nhận | `heartbeat`, `access/request`, `door/state`, `command/ack`, `policy/ack`, `events/sync`, `clock/request` |
| Backend phát, device subscribe/nhận | `access/response`, `command`, `policy/sync`, `events/ack`, `clock/response` |

| Kiểm tra bằng Paho MQTT 5 trên laptop | Kết quả |
|---|---|
| Hai credential hợp lệ | CONNACK `0`. Hai kết nối nhận `RetainAvailable=0`. |
| Anonymous và sai mật khẩu | Cả hai CONNACK `135` (`Not authorized`). |
| Subscribe đúng chiều | Backend nhận SUBACK `1` cho clock request, thiết bị nhận SUBACK `1` cho clock response. |
| Subscribe ngoài quyền | SUBACK `135` với topic của SIM-001/SIM-TEST đã thử, `ESP32-001/#` và topic đúng ID nhưng sai chiều. |
| Publish đúng chiều | Clock request QoS 1 nhận PUBACK `0`, subscriber dùng identity backend nhận đúng payload. Bridge thật gửi clock response và probe nhận được. |
| Publish ngoài quyền | PUBACK `135` khi thiết bị gửi sang topic SIM-001 hoặc gửi clock response, và khi identity backend gửi clock response cho SIM-TEST. |

## 9. Backend và frontend hardware

- `alembic upgrade head`, `alembic current` và `alembic check` thành công với `0004 (head)` và không phát hiện chênh lệch schema. Chạy provisioning hai lần thành công. CLI tạo admin riêng. `GET /api/health` trả 200 cả trực tiếp qua 18082 và qua Vite 5175.
- Chrome đăng nhập vào API mode, tải `GET /api/snapshot?door_id=DOOR-HW-001` và mở WebSocket `/api/ws` có phiên đăng nhập. UI hiện `ESP32-001`, **Chưa nhận telemetry**, **Chưa nhận heartbeat** và nút **Mở khóa từ xa** bị vô hiệu hóa. Snapshot cho biết cửa/chốt chưa xác định, không có mapping cho ESP32 và `virtual=false`.
- PostgreSQL và Mosquitto đều làm việc qua cấu hình hardware. Clock response hợp lệ từ bridge chứng minh bridge đã subscribe, đọc registry DB và gửi phản hồi. [Xử lý clock](tcp-lock-Backend/app/mqtt/bridge.py#L215) · [Snapshot](tcp-lock-Backend/app/api/access.py#L304) · [Dashboard](tcp-lock-Frontend/src/pages/Dashboard.tsx#L30)

## 10. Smoke test và clock probe

1. Probe laptop gửi `clock/request` có UUID `connection_id` và `nonce` mới, kèm version và device ID, trước mọi heartbeat. Backend trả đúng nonce, ID phiên, dấu thời gian UTC và chữ ký HMAC-SHA256 theo canonical JSON.
2. Đã kiểm tra HMAC, độ mới trong cửa sổ 5 giây của probe, QoS 1, `retain=false` và `MessageExpiryInterval` không quá 2 giây. Probe dùng đồng hồ laptop để kiểm tra độ mới của phản hồi.
3. Trạng thái thiết bị và số mapping giống nhau trước/sau. PostgreSQL ghi nhận 0 access log và 0 device command trong DB hardware mới. Probe chỉ dùng các topic clock, không gửi heartbeat, scan, trạng thái cửa hoặc lệnh cơ cấu chốt.
4. Xác minh PostgreSQL 17.12 và Alembic `0004` bằng truy vấn chỉ đọc trên cả ba DB. Local vẫn có `SIM-001`, test có seed `SIM-001` và fixture `SIM-TEST`. Hai network và volume có tên riêng, các container local/test giữ thời gian chạy. Regression thực hiện trên test DB theo fixture của suite.

**Phạm vi kết quả.** Probe là một MQTT client trên laptop và chỉ kiểm tra clock/ACL. Python Simulator chạy các kịch bản nghiệp vụ trong profile test. Kết nối ESP32 thật, bootstrap TLS trên board và truyền telemetry thật vẫn ở trạng thái NOT RUN. [Probe](tcp-lock-Backend/app/mqtt/hardware_probe.py) · [Hợp đồng clock](docs/MQTT_CONTRACT.md)

## 11. Hồi quy 44 ca baseline

| Lệnh hoặc nhóm | Kết quả kiểm chứng | Ca duy nhất |
|---|---|---:|
| `test-m2.ps1` với `TCP_LOCK_MQTT_ENABLED=0` | Ruff đạt, backend 19 pass, 3 skip theo cấu hình lượt M2. Build API đạt, Chrome API 2 pass. | 19 + 2 |
| `test-m4.ps1` | Ruff đạt, backend non-MQTT 19 pass đã đếm ở M2. MQTT 3 pass, 19 deselected, **0 skip**. Simulator offline 6 pass. | 3 + 6 |
| `npm.cmd run lint` và `npm.cmd run typecheck` | Cả hai đạt, exit `0`. | 0 |
| `npm.cmd run test` và `npm.cmd run build` | Vitest 10 pass. Build mock và tạo PWA đạt. | 10 |
| `npm.cmd run test:ui` | Chrome mock 4 pass. | 4 |
| **Tổng** | **44 PASS, đủ ba ca MQTT trong M4.** | **44** |

Ba ca MQTT chạy broker Mosquitto test 18885 và PostgreSQL test 55434 gồm E2E Python Simulator, clock trước heartbeat và ACL/WebSocket. Ruff cũng đạt đối với các module provisioning, probe và script khởi tạo hardware. Một lần M4 trong shell dùng cho Chrome gặp quyền thư mục tạm pytest ở bước setup. Chạy lại M4 trong shell test thường đạt đủ ca. Cảnh báo Starlette TestClient về `httpx` và cảnh báo màu Playwright vẫn xuất hiện. [Lệnh baseline đầy đủ](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression)

## 12. Kiểm kê firmware và toolchain

| Hạng mục | Kết quả |
|---|---|
| Board/module | ESP32 DevKit V1 theo mô tả đồ án. Arduino core có FQBN `esp32:esp32:esp32doit-devkit-v1` cho DOIT ESP32 DEVKIT V1 và `esp32:esp32:esp32` cho ESP32 Dev Module. TV3 cần xác nhận module, flash/PSRAM, model USB–UART và cổng COM của board đang dùng. |
| Core trên máy | Arduino ESP32 **2.0.17**, SDK ESP-IDF **4.4.7** theo `esp_idf_version.h`. SDK ESP32 có `mqtt_client.h` và `libmqtt.a`. Không tìm thấy `mqtt5_client.h`, `MQTT_PROTOCOL_V_5` hoặc `CONFIG_MQTT_PROTOCOL_5` trong các header/cấu hình SDK đã kiểm tra. |
| Thư viện core | `Wire 2.0.0`, `Preferences 2.0.0` theo `library.properties` của package. |
| Include bên ngoài | `LiquidCrystal_I2C`, `Adafruit_Fingerprint`, `ESP32Servo`, `Keypad`. Chưa tìm thấy đủ thư viện tương ứng trong các thư mục đã kiểm tra và chưa xác minh phiên bản trên máy TV3. Arduino CLI/PlatformIO chưa xác minh có sẵn trên `PATH`. Chưa biên dịch hoặc thay đổi dependency firmware. |

| Phần cứng | GPIO và hành vi trong sketch |
|---|---|
| Servo MG90S | GPIO **13**. `lockDoor()`/`unlockDoor()` đặt góc servo và đổi trạng thái phần mềm. GPIO này chưa cung cấp phản hồi vị trí chốt vật lý. |
| Reed MC-38 | GPIO **4** `INPUT_PULLUP`, HIGH được coi là OPEN. Debounce trên 60 ms. `handleDoorSensor()` phát cảnh báo cục bộ khi mở 5 phút. |
| Nút thoát | GPIO **5** `INPUT_PULLUP`, nhấn LOW, debounce trên 40 ms. Đây là strapping pin trên ESP32 cổ điển. Kiểm tra boot khi nút bị giữ, mạch kéo và phương án thoát cơ khí. [Bảng GPIO Espressif](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32/api-reference/peripherals/gpio.html#gpio-summary) |
| Buzzer | GPIO **23**, active-low. `buzzer.update()` chạy theo nhịp không chặn bằng thời gian trong `loop()`. |
| AS608 | UART2 RX **16**, TX **17**, **57600 8N1**; Serial log USB **115200**. Cần kiểm tra GPIO16/17 theo đúng module, đặc biệt module có PSRAM. |
| LCD 1602 I²C | SDA **21**, SCL **22**. `scanI2C()` dò địa chỉ khi khởi động. Sketch không xác nhận dây nối, mạch level shifter hoặc điện áp kéo lên bus ngoài thực tế. |
| Keypad 4×4 | Hàng **27/14/19/18** và cột **32/33/25/26**. `handleKeypad()` điều khiển giao diện cục bộ và còn đường mở bằng PIN mặc định. Cần gỡ quyền mở bằng PIN và lọc log phím trước khi dùng mô hình này qua mạng. |

**Interface và nguy cơ chặn.** `lockDoor()` (356), `unlockDoor()` (365), `handleAutoLock()` (401), `handleExitButton()` (426), `handleDoorSensor()` (444) và `handleFingerprint()` (487) là điểm nối với phần embedded. UART `getImage`, `image2Tz`, `fingerFastSearch`, `createModel` và `storeModel` chờ giao dịch với sensor. Quét I²C, cập nhật LCD và `runStartupCheck()` có thao tác đồng bộ và delay khi khởi động. Cần đo thời gian vòng lặp, giữ xử lý nút/servo/cảm biến khi mạng bận và tránh truy cập AS608 từ nhiều task. `handleAutoLock()` tránh khóa khi cửa mở, khóa sau 5 giây nếu cửa chưa mở và chờ 1,5 giây sau khi cửa đóng. [Sketch](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino#L356)

**Điểm lệch khi nối nghiệp vụ.** Sketch gọi `unlockDoor()` trực tiếp khi AS608 match ở dòng 603–608. BR-01–03, BR-13–15 và các SC chính yêu cầu mapping, trạng thái user, quyền/lịch, dual và lockdown. Sketch chưa thực hiện các yêu cầu đó. Cần đưa slot hoặc `null` vào `access/request` và để kết quả `GRANTED` hợp lệ hoặc policy offline đáng tin mới kích hoạt actuator. BR-05/08/11/12/17/18 còn cần log, heartbeat, cache có hạn và hàng đợi có event ID. Sketch khóa phạt sau 5 lần sai trong 15 giây và cảnh báo cửa mở sau 5 phút. SC-04 và các giá trị hiện hành của M4 dùng ngưỡng 3 lần, cooldown 30 giây, cửa mở lâu 20 giây. TV1/TV3 cần thống nhất hành vi trước nghiệm thu. [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx) · [Quyết định M3/M4](docs/DECISIONS.md#m3) · [Nhánh match cảm biến](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino#L585)

## 13. Phương án MQTT client

| Phương án | MQTT 5, QoS 1 và Message Expiry | TLS, reconnect và payload | Arduino, Windows và license |
|---|---|---|---|
| ESP-MQTT của Espressif | MQTT 5 khi bật cấu hình phù hợp. Publish/subscribe đều hỗ trợ QoS 1. Có thuộc tính publish `message_expiry_interval`. | Xác thực CA và tên broker qua TLS, reconnect theo cấu hình. Có buffer vào/ra, gói lớn có thể đến theo nhiều event. Ứng dụng phải ráp có giới hạn và thực thi hạn của payload. | Apache-2.0. SDK Arduino 2.0.17 trên máy thiếu MQTT 5. Có thể dùng Arduino làm ESP-IDF component với cặp phiên bản tương thích hoặc dựng lại SDK Arduino. Espressif có toolchain Windows. Chưa build thử cho sketch này. [ESP-MQTT API](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/api-reference/protocols/mqtt.html) · [ESP Component Registry](https://components.espressif.com/components/espressif/mqtt) · [Arduino component](https://docs.espressif.com/projects/arduino-esp32/en/latest/esp-idf_component.html) · [Windows](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/get-started/windows-setup.html) |
| wolfMQTT | MQTT 5 qua `WOLFMQTT_V5`, QoS 0–2, ví dụ publish có `MQTT_PROP_MSG_EXPIRY_INTERVAL`. | TLS qua wolfSSL. Cần cấu hình CA, kiểm tra tên broker và lớp I/O/reconnect. Buffer và giới hạn xử lý do bản build và ứng dụng quyết định. | GPL-3.0 theo repo upstream. Có port wolfSSL cho Arduino. Chưa xác minh build kết hợp wolfMQTT, wolfSSL và core này trên Windows. [wolfMQTT](https://github.com/wolfSSL/wolfMQTT) · [Ví dụ MQTT 5](https://github.com/wolfSSL/wolfMQTT/blob/master/examples/mqttclient/mqttclient.c) · [wolfSSL Arduino](https://github.com/wolfSSL/Arduino-wolfSSL) |
| PubSubClient | MQTT 3.1.1/3.1. Subscribe QoS 1, publish QoS 0. Thiếu MQTT 5 Message Expiry. | Dựa trên transport `Client` cho TLS, ứng dụng quản lý reconnect. Packet mặc định 256 byte, chỉnh được. | MIT, hỗ trợ Arduino/ESP32. Không đáp ứng hợp đồng M4 do thiếu publish QoS 1 và MQTT 5. [README và giới hạn](https://github.com/knolleary/pubsubclient/blob/master/README.md) |

Đề xuất M5.4 thử **ESP-MQTT + Arduino làm ESP-IDF component**, chốt cặp version sau khi TV3 xác nhận các thư viện phần cứng. Giữ API Arduino cho điều khiển hiện có. Bật MQTT 5 trong SDK và khóa phiên bản để build lại trên Windows. Dùng đường dẫn build không có dấu cách nếu toolchain yêu cầu. Broker giới hạn packet ở 65.536 byte. Đo heap, stack và kích thước policy lớn nhất trước khi chốt giới hạn firmware. Dùng `git show e1fc490:tcp-lock-Firmware/sdkconfig.defaults` để tham khảo cấu hình MQTT 5 và đọc `src/main.cpp`, `src/wire.hpp` cùng commit để đối chiếu chữ ký, đồng hồ monotonic và NVS. Kết quả build Wokwi lịch sử áp dụng cho mã cũ. [Arduino Static Library Builder](https://github.com/espressif/esp32-arduino-lib-builder)

## 14. Kiến trúc module đề xuất cho TV2

| Module | Ranh giới và kiểm thử dự kiến |
|---|---|
| Wi-Fi/MQTT transport | State machine với backoff có giới hạn, subscribe đúng topic và chờ SUBACK, UUID phiên mới sau reconnect. Dùng session sạch, QoS 1, Message Expiry và không giữ lệnh mở từ xa trong hàng đợi replay. Callback mạng đưa message vào queue hữu hạn, không trực tiếp điều khiển servo. |
| Wire | Envelope UTF-8, kiểm ID thiết bị, phiên, schema, timestamp, UUID, giới hạn packet và fragment. Canonical JSON và HMAC theo test vector từ backend. Duy trì ACK riêng với telemetry. |
| Clock | Lấy thời gian tin cậy cho TLS, xác minh challenge có nonce, phiên và HMAC. Dùng monotonic, chặn drift và bảo thủ khi gần biên hết hạn. Mất tin cậy thì dừng cấp quyền. |
| Policy | Online chỉ chấp nhận `GRANTED` khớp request/phiên và còn hạn. Offline chỉ dùng cache đúng HMAC/version, trong lease tối đa 120 giây và cho phép offline theo policy. Deny ưu tiên. Giữ biên lịch tuần `[start,end)` trong `Asia/Ho_Chi_Minh` và quyền tạm `[start_at,end_at]` tính theo UTC. |
| Storage | Thử NVS cho cache/receipt và hàng đợi có giới hạn, có kiểm tra toàn vẹn và lưu trước khi mở offline. Từ chối khi queue đầy, replay batch tối đa 20 sự kiện cùng `event_id`, chỉ xóa record khi có ACK sau commit. Đo sức bền flash và thử mất điện. |
| Embedded I/O · TV3 | Trả slot cảm biến/health và đọc reed/button qua interface; thực hiện actuator trong state machine cục bộ. Kiểm thử watchdog, auto-lock và egress khi mạng hoặc cảm biến lỗi. |

Tham chiếu logic hiện hành tại [wire](tcp-lock-Backend/app/mqtt/wire.py), [cache](tcp-lock-Backend/app/mqtt/cache.py), [commands](tcp-lock-Backend/app/mqtt/commands.py), [simulator device](tcp-lock-Simulator/src/tcp_lock_sim/device.py), [policy](tcp-lock-Simulator/src/tcp_lock_sim/policy.py) và [storage](tcp-lock-Simulator/src/tcp_lock_sim/storage.py).

## 15. Kế hoạch kết nối LAN/TLS

1. Khi được phép, chuẩn bị mạng Lab riêng hoặc VLAN tin cậy. Chọn đúng NIC Private và IP/DNS ổn định của laptop mà ESP32 có thể truy cập. Chỉ bind listener MQTT TLS dành cho Lab vào NIC này. Giữ PostgreSQL, Vite và FastAPI trên loopback. Windows Firewall chỉ cho inbound TCP listener TLS từ IP thiết bị hoặc subnet lab đã duyệt và chỉ trên interface/profile đã chọn.
2. Dùng CA riêng cho Lab và server certificate có SAN trùng DNS/IP kết nối. Giữ khóa riêng CA ngoài repo. ESP32 và backend xác minh CA và tên broker. Cấp Wi-Fi, CA, credential MQTT thiết bị và khóa HMAC qua kênh provisioning cục bộ được bảo vệ, chẳng hạn USB serial trong phiên setup có kiểm soát. Không echo secret trong log. Xác nhận quy trình lưu trữ và xoay credential trước thử thiết bị thật.
3. Giải quyết thời gian trước TLS bằng nguồn đáng tin, chẳng hạn RTC đã cấp giờ và kiểm tra qua mất nguồn hoặc cấp giờ lúc provisioning qua kênh cục bộ tin cậy. Kiểm hạn chứng chỉ ngay từ lần mở TLS đầu tiên. SNTP không xác thực chỉ có thể dùng làm tín hiệu tham chiếu. Thiết bị thiếu mốc UTC tin cậy phải dừng kết nối cho tới khi có cách bootstrap đã xác minh.
4. Sau TLS và SUBACK, gửi clock request với `nonce` và `connection_id` mới. Kiểm HMAC, độ trễ và thời gian phản hồi rồi suy ra UTC từ monotonic. Từ chối phản hồi sai phiên, sai chữ ký, quá muộn hoặc không nằm trong sai số cho phép. Khi cache hoặc thời gian thiếu tin cậy, chặn cấp quyền offline và lệnh hết hạn. Egress thực phải độc lập với nguồn điện, firmware và mạng theo phương án cơ khí được TV3 xác nhận.

Thiết kế LAN/TLS chưa được triển khai trong M5.3. [Yêu cầu transport](docs/MQTT_CONTRACT.md) · [Xác thực TLS qua ESP-MQTT](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/api-reference/protocols/mqtt.html)

## 16. Chạy lại Hardware Profile

Chuẩn bị Docker Engine đang chạy, `.env` theo M5.1, backend `.venv` và frontend `node_modules`. Tất cả terminal mới bắt đầu tại root repository. Nếu PowerShell chặn script, dùng `Set-ExecutionPolicy -Scope Process Bypass -Force` trong terminal chạy profile. [Cài môi trường M5.1](M5_1_SETUP_REPORT.md)

**Terminal 1 · hạ tầng, DB và backend.** Kiểm tra exit code từng bước trước khi chạy tiếp. Lệnh admin giữ tài khoản hiện có nếu đã tạo.

```powershell
python -B tcp-lock-Infra/scripts/init-hardware-env.py
docker compose -p tcp-lock-hardware --env-file .env -f tcp-lock-Infra/compose.hardware.yaml --profile hardware up -d --wait postgres-hardware mosquitto-hardware
. .\tcp-lock-Infra\scripts\hardware-env.ps1
Set-Location tcp-lock-Backend
.\.venv\Scripts\python.exe -B -m alembic upgrade head
.\.venv\Scripts\python.exe -B -m alembic current
.\.venv\Scripts\python.exe -B -m alembic check
.\.venv\Scripts\python.exe -B -m app.mqtt.hardware_registry
try {
    $env:TCP_LOCK_ADMIN_PASSWORD = $TcpLockHardware.ADMIN_PASSWORD
    .\.venv\Scripts\python.exe -B -m app.cli create-admin hardware-admin
} finally {
    Remove-Item Env:TCP_LOCK_ADMIN_PASSWORD -ErrorAction SilentlyContinue
}
.\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 18082
```

**Terminal 2 · frontend.** Mở `http://127.0.0.1:5175/` và đăng nhập `hardware-admin` bằng mật khẩu hardware trong `.env` local. Xem `ESP32-001`, **Chưa nhận telemetry**, và nút mở khóa bị vô hiệu khi setup mới.

```powershell
$env:TCP_LOCK_API_TARGET = 'http://127.0.0.1:18082'
$env:VITE_TCP_LOCK_DOOR_ID = 'DOOR-HW-001'
Set-Location tcp-lock-Frontend
npm.cmd run dev:api -- --port 5175 --strictPort
```

**Terminal 3 · kiểm thử loopback.** Chạy probe khi chưa kết nối board để phép so sánh trạng thái trước/sau phản ánh riêng traffic của probe.

```powershell
Invoke-RestMethod http://127.0.0.1:18082/api/health
Invoke-RestMethod http://127.0.0.1:5175/api/health
. .\tcp-lock-Infra\scripts\hardware-env.ps1
Set-Location tcp-lock-Backend
.\.venv\Scripts\python.exe -B -m app.mqtt.hardware_probe
```

Ctrl+C ở hai terminal ứng dụng để dừng web/API. Lệnh `docker compose -p tcp-lock-hardware --env-file .env -f tcp-lock-Infra/compose.hardware.yaml --profile hardware stop` dừng các container hardware và giữ dữ liệu. Khi chạy regression, dùng shell riêng và các lệnh M5.2 với test DB. [Cách chạy hồi quy](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression)

## 17. TV1 và TV3 cần xác nhận

| Ai | Quyết định hoặc bằng chứng cần cung cấp | Ảnh hưởng |
|---|---|---|
| TV1 | Xác nhận ngân sách payload policy, giới hạn slot và cách đồng bộ registry khi sensor đã có mẫu. Sketch giới hạn 1–20, wire nhận tối đa 65.535. Cần chốt quy trình cho enroll/xóa và tình huống ghi mẫu thành công nhưng backend từ chối ACK. TTL command hiện 5 giây, cần đo với enrollment hai lần chạm trên AS608. | Điều kiện cho enrollment và mapping thật. Hành vi ngoài hợp đồng hiện tại cần thống nhất trước khi sửa. |
| TV1 | Xác nhận ưu tiên policy, ngưỡng cảnh báo, phạm vi audit và trạng thái UI khi thiết bị chưa áp dụng policy hoặc báo lỗi sensor/actuator. Chốt cách kiểm ACK trùng/muộn, sai phiên và lệnh cũ sau reconnect. | Điều kiện trước Remote Unlock và đối chiếu SC-04/05/07–13. |
| TV3 | Gửi model/module/flash và sơ đồ dây thực, FQBN, phiên bản Arduino core cùng bốn thư viện ngoài. Kiểm GPIO5 lúc boot, GPIO16/17, nguồn servo, trạng thái reed, mức logic LCD/level shifter và cách thoát cơ khí. Xác nhận cách quan sát vị trí chốt thay vì chỉ suy từ lệnh servo. | Build tái lập và nghiệm thu hành vi vật lý. |
| TV3 + TV2 | Chọn CA provisioning và nguồn UTC tin cậy khi ESP32 mất nguồn, thống nhất phân chia task để UART/I²C không trì hoãn egress/telemetry. Chốt test reboot, Wi-Fi mất và reconnect. | Điều kiện thử TLS và clock trên board. |

## 18. Điều kiện chuyển sang M5.4

M5.3 đã đạt điều kiện hạ tầng laptop, registry, ACL, clock probe và regression. Bắt đầu M5.4 bằng build transport có phiên bản khóa, sau khi nhận inventory của TV3 hoặc thống nhất bộ phần cứng dùng để build. Soạn test vector wire/HMAC, kiểm MQTT 5, QoS 1, Message Expiry, reconnect sạch và các ca clock/TLS thất bại. Xác nhận phê duyệt LAN và nguồn UTC trước khi thử kết nối board trên mạng Lab.

**Đề xuất M5.4 · IoT Transport.** TV2 triển khai Wi-Fi/MQTT, wire và clock với broker hardware. TV3 xác minh build và tín hiệu trên board. TV1 kiểm snapshot/heartbeat thật, trạng thái stale và các giới hạn contract. Lần thử đầu tập trung vào telemetry và kết nối. Tích hợp đường cấp quyền, enrollment và Remote Unlock theo các điều kiện kiểm thử ở trên trong các bước tiếp theo.
