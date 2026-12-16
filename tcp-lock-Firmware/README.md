# TCP-Lock trên Wokwi và ESP32 DevKit V1

Wokwi là bộ mô phỏng phần cứng chính của demo. Dự án giữ nguyên ESP-IDF, C++17 và PlatformIO với 3 profile trên cùng business logic, MQTT contract, PostgreSQL và Web App:

- `wokwi-esp32` (mặc định): chạy `wokwi-esp32-devkit-v1` (30 chân) + `wokwi-lcd1602` I²C + **mock fingerprint bằng 3 nút nhấn** (`Slot 12`, `Slot 13`, `Unknown`). Phù hợp chạy trực tiếp trên Wokwi Web với `diagram.json` chuẩn.
- `wokwi-as608`: chạy `wokwi-esp32-devkit-v1` + `wokwi-lcd1602` I²C + **Wokwi Custom Chip AS608** (`wokwi/as608/as608.chip.c`, `as608.chip.json`, `as608.chip.wasm`) giao tiếp UART2 thật trên phần mềm mô phỏng.
- `hardware-esp32`: chạy phần cứng thật ESP32 DevKit V1 + AS608 UART2 + LCD 1602 I²C 5 V (qua chuyển mức) + MG90S. Xem chi tiết BOM, nguồn và đấu dây an toàn tại [docs/HARDWARE.md](../docs/HARDWARE.md).

## Đấu nối GPIO (`board.hpp`)

| Linh kiện | GPIO | Nhãn DevKit V1 | Nối dây và tác dụng |
| --- | --- | --- | --- |
| Servo MG90S | 18 | D18 | PWM 50 Hz. Wokwi dùng `VIN`; phần cứng thật dùng nguồn 5 V riêng + GND chung |
| AS608 UART RX (ESP RX2) | 16 | RX2 | Nối tới `TX` của AS608 (`wokwi-as608` & `hardware-esp32`) |
| AS608 UART TX (ESP TX2) | 17 | TX2 | Nối tới `RX` của AS608 (`wokwi-as608` & `hardware-esp32`) |
| LCD 1602 SDA | 21 | D21 | I²C 100 kHz, địa chỉ `0x27`. Phần cứng thật qua mạch chuyển mức 3,3 V ↔ 5 V |
| LCD 1602 SCL | 22 | D22 | I²C 100 kHz, tắt internal pull-up trên `hardware-esp32` |
| Buzzer | 26 | D26 | PWM 2,2 kHz cảnh báo cửa mở trái phép / mở lâu / sai nhiều lần |
| Cảm biến cửa (Reed) | 27 | D27 | Nối GND khi cửa đóng, bật pull-up. `LOW` là `CLOSED`, `HIGH` là `OPEN` |
| Nút Exit | 23 | D23 | Kéo xuống GND khi nhấn, debounce 30 ms, ghi nhận `LOCAL_EGRESS` |
| LED đỏ (Locked) | 19 | D19 | Điện trở 220 Ω nối anode, cathode về GND. Sáng khi `LOCKED` |
| LED xanh (Unlocked) | 25 | D25 | Điện trở 220 Ω nối anode, cathode về GND. Sáng khi `UNLOCKED` |
| Mock Slot 12, Slot 13, Unknown | 32, 33, 14 | D32, D33, D14 | Chỉ dùng ở `wokwi-esp32` (`TCP_LOCK_WOKWI_MOCK`); kéo xuống GND khi nhấn |
| Keypad 4×4 hàng R1–R4 *(PIN)* | 4, 5, 15, 2 | D4, D5, D15, D2 | Chỉ bật ở `wokwi-as608` và `hardware-esp32` (`!MockFingerprint`) để quét ma trận 4×4 |
| Keypad 4×4 cột C1–C4 *(PIN)* | 32, 33, 14, 13 | D32, D33, D14, D13 | Bật `INPUT_PULLUP` nội; nhấn `0–9`, `*` xóa 1 số, `#` gửi xác thực, `A–D` xóa hết |

- Giao thức AS608 thật nằm trong `include/as608_packet.hpp` và `src/as608.cpp` (chạy trên FreeRTOS task riêng). Không gửi ảnh vân tay hay biometric template lên MQTT/cloud; backend chỉ đồng bộ slot theo thiết bị và xóa slot qua `DELETE_FINGERPRINT`.
- Mã PIN (4–8 chữ số) được băm `HMAC-SHA256("pin:" + pin, policy_key)` ngay trên ESP32 trước khi gửi `access/request` (`pin_digest`) hoặc đối chiếu `policy.pins` ngoại tuyến; lệnh serial `pin <digits>` được hỗ trợ thêm trên `wokwi-esp32` và `wokwi-as608`.
- Màn hình LCD cập nhật từ task `lcd` qua queue non-blocking (`src/lcd.cpp`), hiển thị các trạng thái tối đa 16 ký tự/dòng (`TCP-Lock`, `WiFi connecting`, `Place finger/PIN`, `Enter PIN:`, `Checking PIN...`, `PIN too short`, `Scanning...`, `Access granted`, `Access denied`, `Door locked`, `Door unlocked`, `Door open`, `Offline`).
- Firmware chờ cửa đóng nếu hết thời gian tự khóa khi cửa đang mở. `AutoLockMs` (5 s) và `DoorOpenMs` (20 s) nằm trong [board.hpp](include/board.hpp). Cơ cấu thoát khẩn cấp thật cần hoạt động độc lập với ESP32.

## Build trên Windows

Chạy từ root workspace.

```powershell
.\tcp-lock-Firmware\build.ps1                     # mặc định: wokwi-esp32 (mock buttons)
.\tcp-lock-Firmware\build.ps1 -Target wokwi-as608 # build firmware + as608.chip.wasm
.\tcp-lock-Firmware\build.ps1 -Target hardware-esp32
```

Script dùng venv PlatformIO riêng và staging không dấu cách tại `%LOCALAPPDATA%\TcpLockM5`. Ảnh flash hợp nhất nằm tại `tcp-lock-Firmware/.pio/build/<target>/firmware.merged.bin` (gồm bootloader, partition table và application). Khi `-Target wokwi-as608`, script đồng thời biên dịch `wokwi/as608/as608.chip.c` sang `.pio/build/wokwi-as608/as608.chip.wasm` bằng `wokwi-cli chip compile`. Firmware khởi động ở trạng thái khóa và đọc provisioning từ NVS; build không nhúng thông tin xác thực.

## Giả lập AS608 bằng Wokwi Custom Chip (`wokwi/as608/`)

Thư mục `wokwi/as608/` chứa `as608.chip.json`, `as608.chip.c`, `diagram.json` và `wokwi.toml` dùng bộ mô phỏng UART 57600 bps theo gói tin chuẩn AS608 (`0xEF 0x01`):

- `finger = 0`: không có ngón tay (`0x02`).
- `finger = 1`: vân tay khớp sẵn ở **Slot 12** (để test quét slot hợp lệ/policy nhanh hoặc xóa rồi đăng ký lại).
- `finger = 2`: vân tay khớp sẵn ở **Slot 13**.
- `finger = 3`: vân tay mới/không hợp lệ (`NoMatch` -> `UNKNOWN_FINGERPRINT` khi chưa đăng ký; dùng để test `ENROLL` vào slot trống như Slot 14 rồi `DELETE_FINGERPRINT`).
- `fault = 0 | 1 | 2`: bình thường / lỗi timeout (`SENSOR_TIMEOUT`) / lỗi checksum (`SENSOR_PACKET_ERROR`).

> **Lưu ý phân biệt Mock vs Driver thật:** Profile `wokwi-esp32` dùng `MockFingerprint = true` (3 nút nhấn GPIO32/33/14 và lệnh serial `scan`/`enroll ok|fail`). Profile `wokwi-as608` và `hardware-esp32` cùng chạy driver `As608` UART2 (`MockFingerprint = false`). Vì `as608.chip.c` nạp sẵn template ở Slot 12 và 13 để test quét nhanh, khi thử lệnh **Đăng ký vân tay** trên Web UI với `wokwi-as608`, hãy đặt `finger = 3` và chọn slot trống (ví dụ Slot 14), hoặc xóa slot cũ trước khi đăng ký lại.

## Nạp qua Wokwi Web

1. Mở [mẫu ESP32 Custom Application](https://wokwi.com/projects/305457271083631168). Trong tab `diagram.json`, thay nội dung bằng [sơ đồ TCP-Lock](diagram.json). Dùng bản nháp trong trình duyệt hoặc lưu bản sao riêng khi đã đăng nhập.
2. Từ trình soạn thảo, nhấn **F1** và chọn **Upload Firmware and Start Simulation…**. Chọn `firmware.merged.bin` vừa build. Wokwi chạy ảnh nạp từ máy của bạn. Mở lại bản sao cần nạp lại ảnh nếu phiên trình duyệt đã kết thúc.
3. Chờ `ACTUATOR LOCKED`, `SENSOR CLOSED` và `PROVISION_REQUIRED` trong Serial Monitor. Nếu phần mạch bị cắt, đưa chuột lên mạch rồi cuộn xuống để thu nhỏ. Có thể thử servo, nút Exit, công tắc và buzzer tại đây. Để thử Web ↔ ESP32, chọn một trong hai gateway dưới đây.

Tham khảo [nạp firmware ESP32 tùy chỉnh](https://docs.wokwi.com/guides/esp32#custom-application-firmware) và [định dạng sơ đồ](https://docs.wokwi.com/diagram-format).

## Khởi động stack demo trên Windows

Chuẩn bị Docker Desktop, Python và Node. Ở checkout mới, tạo `.env` từ mẫu với mật khẩu PostgreSQL ngẫu nhiên, tạo `tcp-lock-Backend/.venv` và cài `tcp-lock-Backend/requirements.lock`. Chạy `npm.cmd ci` trong frontend. Từ root, chạy:

```powershell
.\tcp-lock-Infra\scripts\start-wokwi-demo.ps1
```

Script khởi động PostgreSQL, Mosquitto, FastAPI và Vite trên loopback, chạy migration rồi mở dashboard và mẫu Wokwi. Dùng `-WokwiUrl` để mở URL dự án đã lưu và `-NoBrowser` để chỉ khởi động dịch vụ. Lệnh in PID của hai tiến trình và thư mục logs. Dừng hai PID mà lệnh in ra trước khi đổi broker. Thư mục logs cục bộ chứa `api.stderr.log` với thời điểm FastAPI nhận MQTT và publish lệnh, cùng log frontend.

Các bước dưới đây hữu ích khi cần chạy từng dịch vụ trong terminal riêng:

```powershell
python tcp-lock-Infra/scripts/init-m4-env.py
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile wokwi up -d --wait postgres-wokwi mosquitto-wokwi
. .\tcp-lock-Infra\scripts\mqtt-env.ps1 -Wokwi
Set-Location tcp-lock-Backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.mqtt.wokwi_registry
$env:TCP_LOCK_ADMIN_PASSWORD = $TcpLockValues.TCP_LOCK_WOKWI_ADMIN_PASSWORD
.\.venv\Scripts\python.exe -m app.cli create-admin admin
Remove-Item Env:TCP_LOCK_ADMIN_PASSWORD
```

Nếu broker Wokwi đang chạy từ bản cũ, nạp lại ACL bằng `docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile wokwi up -d --force-recreate --no-deps --wait mosquitto-wokwi`.

Với Private Gateway, chạy Uvicorn ngay trong terminal backend. Với Public Gateway, cấu hình broker TLS ở phần sau trước khi chạy cùng lệnh:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18082
```

Trong terminal frontend, từ root:

```powershell
Set-Location tcp-lock-Frontend
$env:TCP_LOCK_API_TARGET = 'http://127.0.0.1:18082'
$env:VITE_TCP_LOCK_DOOR_ID = 'DOOR-WOKWI'
npm.cmd run dev:api -- --port 5175 --strictPort
```

Đăng nhập [dashboard Wokwi local](http://127.0.0.1:5175/) bằng `admin` và `TCP_LOCK_WOKWI_ADMIN_PASSWORD` khi DB demo mới được bootstrap. Nếu admin đã được tạo trước đó, CLI giữ mật khẩu hiện có.

### Private Gateway và broker local

Chạy Wokwi Private IoT Gateway nếu tài khoản có quyền. Trên Wokwi Web, bật **Enable Private Wokwi IoT Gateway** từ menu F1 và đợi gateway báo `Client connected`. Trong VS Code, mở `tcp-lock-Firmware` và chạy **Wokwi: Start Simulator** với gateway riêng. ESP32 dùng `Wokwi-GUEST` với mật khẩu rỗng và MQTT tới `host.wokwi.internal:18886`. Tại `PROVISION_REQUIRED`, nhập trong Serial Monitor:

```text
provision <TCP_LOCK_WOKWI_MQTT_DEVICE_PASSWORD> <TCP_LOCK_WOKWI_MQTT_POLICY_KEY>
```

### Public Gateway và broker demo qua TLS

Public Gateway truy cập Internet. Để chạy đủ luồng, dùng broker MQTT 5 riêng đã được cấp quyền sử dụng, có DNS, cổng TLS và chứng chỉ đúng hostname do CA trong ESP-IDF bundle cấp. Trên broker demo, tạo hai tài khoản `backend` và `SIM-WOKWI`, dùng hai mật khẩu `TCP_LOCK_WOKWI_MQTT_*_PASSWORD` tương ứng từ `.env` và áp dụng [ACL](../tcp-lock-Infra/mosquitto/acl). Cô lập broker hoặc ACL backend theo đúng namespace `iot/v1/devices/SIM-WOKWI/`. Backend và ESP32 dùng cùng khóa `TCP_LOCK_WOKWI_MQTT_POLICY_KEY` để xác minh policy và challenge giờ. Dùng dữ liệu và credential riêng cho demo.

EMQX Cloud Serverless hỗ trợ TLS trên cổng 8883 và có quota miễn phí khi đặt **Spend Limit = 0**. Trong Deployment Overview, lấy hostname và tải CA. Trong Access Control, tạo hai tài khoản và cấp từng quyền publish/subscribe theo [ACL local](../tcp-lock-Infra/mosquitto/acl), thay wildcard `+` và `%u` bằng đúng `SIM-WOKWI` khi chuyển các rule sang console. Sau cùng thêm rule All Users deny `#` cho cả publish và subscribe. Đăng nhập tại [EMQX Console](https://cloud.emqx.com/). [Tạo deployment](https://docs.emqx.com/en/cloud/latest/create/serverless.html) · [Giới hạn chi tiêu](https://docs.emqx.com/en/cloud/latest/deployments/spend_limit.html) · [ACL EMQX](https://docs.emqx.com/en/cloud/latest/deployments/default_authz.html)

Khởi động toàn bộ stack demo từ root bằng một lệnh:

```powershell
.\start-demo.ps1
```

Script tự đọc `TCP_LOCK_MQTT_HOST`, `TCP_LOCK_MQTT_PORT`, `TCP_LOCK_MQTT_CA_FILE` từ `.env` (hoặc nhận `-BrokerHostName`, `-BrokerCaFile`, `-WokwiUrl`, `-LocalBroker`, `-NoBrowser`, `-Hardware`) rồi gọi [start-wokwi-demo.ps1](../tcp-lock-Infra/scripts/start-wokwi-demo.ps1). Với Public Gateway, dùng `TCP_LOCK_PACKET_SKEW=15` (đã đặt sẵn trong script) để bù độ trễ CPU mô phỏng trên trình duyệt; với phần cứng thật `-Hardware` dùng `5` giây.

### Các bước người dùng cần thực hiện thủ công

1. **Mạng Public Gateway:** đảm bảo kết nối Internet hiện tại truy cập được `netwi.wokwi.com:443` (nếu mạng di động/hotspot chặn tuyến tới Fly.io `66.241.124.23:443`, cần chuyển sang Wi-Fi/mạng thông suốt trước khi provision Wi-Fi trên Wokwi Web).
2. **Mở & nạp trên Wokwi Web:** chạy `.\start-demo.ps1` để mở [Web App](http://127.0.0.1:5175/) và [mẫu ESP32 Wokwi](https://wokwi.com/projects/305457271083631168). Dán nội dung [diagram.json](diagram.json) (hoặc upload thêm `wokwi/as608/as608.chip.json`, `wokwi/as608/as608.chip.c` và `wokwi/as608/diagram.json` nếu thử profile `wokwi-as608`), nhấn **F1** → **Upload Firmware and Start Simulation…** và chọn `.pio/build/<target>/firmware.merged.bin`.
3. **Provision trong phiên chạy:** khi Serial Monitor báo `PROVISION_REQUIRED`, chỉ nhập lệnh `provision ...` trực tiếp vào Serial Monitor của phiên đang chạy (không lưu `provision` hay secrets vào mã nguồn hay project Wokwi công khai).
4. **Lưu bản sao Wokwi (tùy chọn):** đăng nhập tài khoản Wokwi nếu muốn bấm **SAVE** (gói miễn phí chỉ hỗ trợ Public project; tuyệt đối không lưu NVS/credentials vào project chia sẻ).
5. **Token cho Wokwi CLI (tùy chọn khi chạy scenario CLI):** lấy token tại [Wokwi CI Dashboard](https://wokwi.com/dashboard/ci) và đặt `$env:WOKWI_CLI_TOKEN = 'wok_...'` trong shell hiện tại.
6. **Kiểm tra giới hạn chi phí EMQX:** giữ `Spend Limit = $0.00` trên [EMQX Console](https://cloud.emqx.com/).

Sau khi đã nạp profile local và đăng ký thiết bị, đổi kết nối MQTT trong terminal backend trước khi chạy Uvicorn. PostgreSQL và Web App có thể tiếp tục chạy loopback:

```powershell
$env:TCP_LOCK_MQTT_HOST = '<hostname broker demo>'
$env:TCP_LOCK_MQTT_PORT = '8883'
$env:TCP_LOCK_MQTT_CA_FILE = '<đường dẫn tới CA của broker>'
```

Khởi động một phiên Wokwi chưa provision, giữ Public Gateway và nhập:

```text
provision <device-password> <policy-key> mqtts://<broker-hostname>:8883
```

Firmware kiểm tra TLS sau khi SNTP cung cấp giờ hệ thống. Challenge MQTT ký riêng cung cấp giờ dùng để xét hạn lệnh và cache. URI và credential được lưu trong NVS của phiên đã provision. Dùng ảnh flash ban đầu cho một phiên khác để đổi broker. Giữ credential trong Serial Monitor của phiên demo riêng. Xem [mạng ESP32, giới hạn Public Gateway và Private Gateway](https://docs.wokwi.com/guides/esp32-wifi).

## Kịch bản demo

1. Chờ `WIFI GOT IP`, `MQTT CONNECTED`, `CLOCK VERIFIED`, `POLICY APPLIED`. Xác nhận dashboard có firmware Wokwi và trạng thái cửa/chốt riêng.
2. Giữ cửa đóng, bảo mật NORMAL và dual tắt. Xác nhận mở từ xa trên Web App. Quan sát servo và LED xanh, ACK trên dashboard, dòng `REMOTE_UNLOCK_BY_ADMIN` ở Kiểm toán. Trong 5 giây, dùng **Khóa từ xa** hoặc chờ tự khóa.
3. Nhấn Exit. Servo và LED đổi tại edge, Kiểm toán nhận `LOCAL_EGRESS`. Thử lại sau `wifi off` rồi `wifi on` để xem NVS giữ và đồng bộ sự kiện.
4. Dùng switch báo cửa mở trong lúc chốt khóa. Buzzer phát và dashboard hiện **Cửa mở khi chốt đang khóa**. Thử mở khóa trước rồi đổi switch sang OPEN. Giữ trên 20 giây để thấy cảnh báo cửa mở quá lâu và buzzer. Đóng switch để resolve cảnh báo mở lâu và cho tự khóa.
5. Dừng simulation hoặc gửi `wifi off`. Dashboard báo offline qua Last Will hoặc TTL heartbeat. Lệnh thiếu ACK hết hạn. Dùng `wifi on` hoặc khởi động lại để xem trạng thái và policy đồng bộ. Lệnh `restart` khởi động lại ESP32 trong cùng phiên flash.
6. Tạo hai user thử nghiệm. Enroll slot 12 và 13, cấp quyền và lịch vào cửa, rồi dùng các nút slot để kiểm tra từng chính sách. Thử Unknown ba lần để kiểm tra cảnh báo và cooldown. Serial hỗ trợ `status`, `scan <slot|unknown>`, `enroll fail`, `enroll ok`. Quyền ngoại tuyến yêu cầu đồng hồ từ challenge, cache còn hạn và policy cho phép. NVS giữ tối đa 50 sự kiện và loại mục khỏi queue sau ACK của backend.

## Kiểm thử

- `test/edge_test.cpp` chạy logic C++ trên host với C++17.
- `python -m app.mqtt.wokwi_probe` chạy trong backend với profile Wokwi kiểm tra Mosquitto local, nonce thời gian, heartbeat và chữ ký policy bằng Python.
- `wokwi-cli lint .` kiểm tra sơ đồ từ thư mục firmware. `wokwi-cli . --scenario wokwi/boot-gpio.yaml` kiểm tra boot, từ chối quét và nút Exit. Scenario dùng `WOKWI_CLI_TOKEN` lấy từ [dashboard Wokwi CI](https://wokwi.com/dashboard/ci).
- Codex có thể đăng ký MCP bằng `codex mcp add wokwi -- wokwi-cli mcp` khi CLI có trên PATH. Khởi động phiên Codex từ thư mục firmware với token trong môi trường để MCP đọc serial và tương tác linh kiện. Wokwi Agent Skills hỗ trợ CLI từ 0.29.0 và dùng cùng token. Xem [cài CLI](https://docs.wokwi.com/wokwi-ci/cli-installation), [MCP](https://docs.wokwi.com/wokwi-ci/mcp-support) và [Agent Skills](https://docs.wokwi.com/wokwi-ci/agent-skills).
- Kết quả và phạm vi nghiệm thu trong [PROGRESS.md](../docs/PROGRESS.md).

### Chẩn đoán Public Gateway

Tạo một dự án ESP32 Arduino riêng trên Wokwi Web và dán [sketch.ino](wokwi/network-check/sketch.ino) cùng [diagram.json](wokwi/network-check/diagram.json) của bài chẩn đoán. Mở bằng Chrome, xem Network → WS trong DevTools và Serial Monitor. Tìm handshake `101` từ `netwi.wokwi.com`, rồi `WIFI ASSOCIATED`, `DHCP OK`, `DNS OK`, `TCP OK` và `INTERNET OK`. Bài này chứng minh đường mạng của ESP32 bằng HTTP tới `example.com`.

Trong firmware TCP-Lock, `TLS CLOCK READY` báo SNTP đã cấp giờ. Nghiệm thu MQTT cần thêm `MQTT CONNECTED`, `CLOCK VERIFIED`, `POLICY APPLIED` từ ESP32 cùng log MQTT của API. Khi lưu log serial, bỏ dòng lệnh provisioning có thông tin xác thực.

Tham khảo [Wokwi PlatformIO](https://docs.wokwi.com/vscode/platformio), [Private IoT Gateway](https://docs.wokwi.com/guides/esp32-wifi) và [Wokwi CLI](https://docs.wokwi.com/wokwi-ci/cli-usage).
