# TCP Lock · Bàn giao TV2 cho TV1 và TV3

**M5.9 PARTIAL trên ESP32 thật.** Phần transport, một lượt SC-01, enrollment và các phép thử cửa ghi bên dưới đã có bằng chứng. ESP32 tiếp tục chạy firmware M5.9. Ứng viên phục hồi tương tác TV3 đã build và đang lưu cục bộ để xem xét. Lab trở về `ELEVATED` sau SC-01.

Branch bàn giao `feature/arduino-iot-integration`, phát triển từ `ceb32a7a95297c590a4802069f6da5f72fd14796`. Bằng chứng M5.9 và review TV3 ghi ngày 10/12/2026, múi giờ `Asia/Ho_Chi_Minh`. Các timestamp sự kiện đối chiếu dùng UTC. [Nghiệp vụ gốc v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx) · [Tiến độ](docs/PROGRESS.md) · [M5.9](M5_9_HARDWARE_INTEGRATION_REPORT.md) · [Review TV3](TV3_FIRMWARE_COMPATIBILITY_REPORT.md)

## 1. Phạm vi TV2 và các mốc đã thực hiện

| Mốc | Công việc và mức kiểm chứng |
| --- | --- |
| M5.1–M5.2 | Dựng PostgreSQL, Mosquitto, FastAPI, web API và thiết bị ảo trên laptop. Baseline 44 ca riêng biệt; log từ simulator không tính là bằng chứng phần cứng. [Thiết lập](M5_1_SETUP_REPORT.md) · [Baseline](M5_2_BASELINE_TEST_REPORT.md) |
| M5.3 | Tách Hardware Lab với device `ESP32-001`, door `DOOR-HW-001`, PostgreSQL 55436, ACL và probe clock. [Hardware Profile](M5_3_HARDWARE_PROFILE_REPORT.md) |
| M5.4–M5.5A | Ghim ESP-IDF/Arduino, xây ESP-MQTT 5/TLS, wire HMAC, clock theo phiên, provisioning và heartbeat/door state. Kiểm build Xtensa và probe loopback trên laptop. [Transport](M5_4_IOT_TRANSPORT_REPORT.md) · [Telemetry](M5_5A_TELEMETRY_PREPARATION_REPORT.md) |
| M5.5B.1 và backup | COM3/CH340C, `ESP32-D0WD-V3` revision v3.1, JEDEC 4 MiB, PSRAM chưa xác minh. Hai bản sao full flash gốc 4.194.304 byte có cùng SHA-256. TV2 giữ binary riêng có ACL ngoài Git/OneDrive. [Xác minh](M5_5B_1_HARDWARE_VERIFICATION_REPORT.md) · [Backup](M5_FIRMWARE_BACKUP_REPORT.md) |
| M5.5B–M5.8 | Ghép task Arduino điều khiển TV3 với transport, policy, remote, cache và nhật ký offline. Cấu hình GPIO giữ theo TV3. [Tích hợp](M5_5B_TO_M5_8_INTEGRATED_FIRMWARE_REPORT.md) |
| Enrollment và M5 Final | Tách nhận lệnh và thời gian lấy mẫu. Bổ sung reservation/quarantine, proof lưu bền vững và ACK đối soát, migration `0005`, phản hồi web và xử lý Simulator. Chốt layout factory/NVS, UTC bootstrap xác thực và runbook flash. [Enrollment](M5_ENROLLMENT_INTEGRATION_REPORT.md) · [Final](M5_FINAL_INTEGRATION_REPORT.md) |
| M5.9 | Nạp sau phê duyệt, provision Wi-Fi 2,4 GHz, sửa buffer MQTT, thử giao tiếp với laptop 5 GHz và vận hành toàn mạch qua adapter. Nghiệm thu một phần nghiệp vụ trên AS608/servo/reed/buzzer thật. [M5.9](M5_9_HARDWARE_INTEGRATION_REPORT.md) |
| Review TV3-first | Chạy SC-01 trên app M5.9, sau đó đối chiếu sketch TV3 và build một ứng viên UI/phản hồi cục bộ. **129/129** kiểm tra C++ trên laptop; ứng viên chưa được nạp. [Đối chiếu TV3](TV3_FIRMWARE_COMPATIBILITY_REPORT.md) |

## 2. Kiến trúc và code map

```mermaid
flowchart LR
    S[AS608 · reed · Exit] --> F[ESP32 · Arduino và ESP-IDF]
    F --> L[Servo · buzzer · LCD]
    U[UTC Bootstrap UDP HMAC] -.-> F
    F <-->|MQTT 5 QoS 1 qua TLS| M[Mosquitto]
    P[Python Simulator · SQLite] <-->|Broker local hoặc test| M
    M <-->|Access · policy · heartbeat · command · events| B[FastAPI · Policy Service]
    B <--> D[(PostgreSQL · Alembic)]
    B <-->|REST và WebSocket| W[React Dashboard]
```

| Module | Trách nhiệm và nơi đọc |
| --- | --- |
| `firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino` | Sketch gốc TV3, baseline hành vi local. `runStartupCheck`, `handleDoorSensor`, `handleAutoLock`, `handleFingerprint`, `handleKeypad`. Menu PIN và thao tác template cục bộ ở sketch gốc nằm ngoài đường cấp quyền tích hợp. [Source](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino) |
| `firmware/esp32-arduino/integrated/` | App ESP32. `main/embedded.{cpp,h}` điều khiển GPIO/PWM/FSM/LCD/AS608, `app.cpp` điều phối mạng, gate intent và vòng đời lệnh, `access.cpp` kiểm response/cache/schedule/journal/enrollment ledger, `provision.cpp` nạp cấu hình, `codec.cpp` parse frame, `partitions.csv` định nghĩa layout. `tests/` chạy host. [Entry point](firmware/esp32-arduino/integrated/main/app.cpp) · [Phần cứng](firmware/esp32-arduino/integrated/main/embedded.cpp) |
| `firmware/esp32-arduino/transport-probe/` | Build probe riêng và thư viện dùng chung `iot_client`, `iot_clock`, `iot_wire`, `iot_telemetry`. Chịu trách nhiệm Wi‑Fi, MQTT TLS, session, queue/fragment, UTC đã xác thực và heartbeat. `dependencies.lock` là lock chung. [Client](firmware/esp32-arduino/transport-probe/main/iot_client.cpp) · [Lock](firmware/esp32-arduino/transport-probe/dependencies.lock) |
| `tcp-lock-Backend/` | FastAPI, SQLAlchemy, PostgreSQL. `app/api` xử lý auth cookie, người/quyền/lịch, policy, snapshot, command và WS. `app/engines/policy.py` chứa ngưỡng và rule tập trung; `app/services/policy.py` thực thi và ghi audit/risk. `app/mqtt/{bridge,cache,commands}.py` nối broker, policy HMAC, expiry/ACK và đối soát. `0005_enrollment_lifecycle.py` thêm trạng thái enrollment và reservation. [Backend](tcp-lock-Backend/README.md) · [API Enrollment](docs/API_ENROLLMENT.md) |
| `tcp-lock-Frontend/` | React/TypeScript/Vite, API adapter trong `src/services/api-access.ts`, Dashboard/Modules/Logs, WS invalidation cập nhật snapshot. `src/mocks` dùng riêng cho demo. UI enrollment phân biệt `ACCEPTED` đang lấy mẫu với `EXECUTED` đã lưu mapping. [Frontend](tcp-lock-Frontend/README.md) |
| `tcp-lock-Simulator/` | Thiết bị Python MQTT và SQLite, mô phỏng reed/chốt, offline queue, command ACK và enrollment proof. SIM-TEST dùng broker/DB test riêng. [Simulator](tcp-lock-Simulator/README.md) |
| `tcp-lock-Infra/` và `docs/` | Compose/hạ tầng, script env/PKI/UTC/provision/preflight; tài liệu gốc, test plan, MQTT contract, quyết định nghiệp vụ và runbook. [Infra](tcp-lock-Infra/README.md) · [MQTT](docs/MQTT_CONTRACT.md) · [Runbook](docs/PREFLASH_M5_9.md) |

ESP32 gửi slot hoặc `null`; AS608 giữ template. Backend commit quyết định trước khi phát `access/response`, kiểm device, phiên và định danh. Firmware chỉ tác động servo khi intent đúng phiên và còn hạn. Dashboard phân biệt trạng thái reed, lệnh PWM, online/stale và security mode. Offline chỉ cấp từ cache hiện hành trong `NORMAL` không dual, clock còn tin cậy và lưu journal trước grant. Remote unlock có expiry/ACK, không dùng hàng đợi nạp lại lệnh cũ. [Rule nghiệp vụ](docs/DECISIONS.md) · [Code grant/edge](firmware/esp32-arduino/integrated/main/app.cpp)

## 3. Bằng chứng trên board và phần còn thiếu

- USB-only đã qua association/DHCP, UTC bootstrap, TLS, MQTT SUBACK và đồng hồ phiên. Sau khi chuyển sang adapter và đấu toàn mạch, Dashboard/Chrome xác nhận board thật ONLINE, heartbeat, policy `APPLIED`, LCD, trạng thái cảm biến và PWM. Có mất heartbeat rồi phục hồi. Laptop giữ băng 5 GHz và ESP32 dùng 2,4 GHz trên cùng router. [Transport và cold boot](M5_9_HARDWARE_INTEGRATION_REPORT.md#nghiệm-thu-full-hardware-qua-adapter)
- Exit kích servo, reed thực gửi OPEN/CLOSED, servo giữ mở khi cửa mở và quay về khi reed đóng. Buzzer và `DOOR_LEFT_OPEN` hoạt động, backend resolve khi đóng. Các giá trị PWM/telemetry là lệnh tới servo. Vị trí chốt chịu tải và lối thoát cơ khí cần thử riêng. [FSM](firmware/esp32-arduino/integrated/main/embedded.h#L14)
- Enrollment slot 1 hết hạn ACK và còn `RESERVED`. Slot 2 trả `SLOT_OCCUPIED`, cảm biến giữ mẫu có sẵn. Slot 64/65 thành công và map `M59-LAB-A`. Có lượt trả slot 4 chưa map hoặc `null` khi thử lại mẫu đầu. Nguyên nhân slot 64 còn mở. Slot 65 nhận diện đúng. [Enrollment](M5_9_HARDWARE_INTEGRATION_REPORT.md#enrollment-trên-as608) · [Phân tích AS608](TV3_FIRMWARE_COMPATIBILITY_REPORT.md#as608--slot-64-phạm-vi-và-mẫu-cũ)
- Từ chối `UNKNOWN_FINGERPRINT`, `NO_PERMISSION`, `OUTSIDE_SCHEDULE`, `DEVICE_LOCKOUT` từ board đã được ghi. `RISK_HIGH` nâng `ELEVATED`. Một người quét lặp vẫn chỉ có một approver, trả `SECOND_APPROVER_REQUIRED` rồi `DUAL_APPROVAL_TIMEOUT` khi thiếu người thứ hai.

**SC-01 mới nhất đạt trên app M5.9.** Tài khoản tổng hợp `M59-LAB-A` active, slot 65, `Allow`, lịch hiệu lực `[start, end)` và hết cooldown. API quản trị chuyển riêng cửa Lab sang `NORMAL`, dual tắt và MCU ACK policy 236. Request `cf53583b-fb7d-499d-bdce-19d7990947d5` phát lúc 14:15:25 UTC. MQTT ghi `GRANTED/ACCESS_GRANTED`, reed giữ CLOSED và actuator chuyển UNLOCKED → LOCKED. Cùng đồng hồ ESP32, vòng lệnh chốt khoảng 4,98 giây. Người dùng xác nhận chỉ quét, servo mở rồi quay về. PostgreSQL và Chrome hiện đúng log. Lab trả về `ELEVATED` qua API có audit. Một số policy bị reject/reconnect và có grant khác chưa ghép với một vòng servo, vì vậy cần đo độ lặp. [Chuỗi MQTT, servo và Dashboard](TV3_FIRMWARE_COMPATIBILITY_REPORT.md#sc-01-trên-firmware-đang-chạy)

| Nhóm nghiệm thu phần cứng | Cần làm tiếp |
| --- | --- |
| UC chưa chạy | UC-06 quyền tạm thời, UC-10 ca trái phép có kiểm soát theo ma trận, UC-14 remote unlock, UC-18 offline/re-sync. Có bằng chứng các lượt từ chối thật, sẽ dùng để thiết kế ca UC-10 riêng. |
| UC mới một phần | UC-01 sửa/disable, UC-02 mất mạng hoặc nguồn lúc Store và reconciliation, UC-04 thu hồi và ACK policy, UC-12 bộ lọc/audit theo ca, UC-13 các luồng quản trị còn lại, UC-15 hai người khác nhau, UC-16 LOCKDOWN, UC-17 các nhánh risk và reset. UC-03/05/07/08/09/11/19 đạt trong phạm vi ca đã ghi, biên và độ lặp vẫn cần đo. |
| Scenario | SC-06, 07, 08, 12 và 13 chưa chạy trên board; SC-09 mới kiểm chờ người thứ hai. SC-01 đến 05, SC-10 và 11 có bằng chứng trong phạm vi Lab. |
| NFR | NFR-01/02/09 mới một phần. NFR-03 đến 08 và NFR-10 đến 13 chưa nghiệm thu chính thức trên board. Cần đo latency từ nhận dạng tới quyết định, reed tới giao diện, soak reconnect/heap/watchdog và fault matrix. |

Trước lần bàn giao, nhóm có **47/47 hồi quy laptop** gồm 19 Backend, 5 MQTT với broker thật và Simulator, 6 test Simulator, 11 Vitest, 4 Chrome mock và 2 Chrome API. Sau bản sửa publish, 2 ca enrollment MQTT đạt riêng. Ứng viên TV3 có **129/129 C++ host** gồm 57 integration, 16 final, 31 clock và 25 telemetry. Kết quả này tách khỏi board và khỏi UCs chưa nghiệm thu. [Hồi quy Final](M5_FINAL_INTEGRATION_REPORT.md#12-kiểm-thử) · [Test Plan](docs/TEST_PLAN.md) · [Ma trận M5.9](M5_9_HARDWARE_INTEGRATION_REPORT.md#ma-trận-nghiệm-thu-trên-thiết-bị)

## 4. Firmware, khác biệt TV3 và artifact

| Vai trò | Artifact cục bộ và hash |
| --- | --- |
| **Đang chạy**, `tcp-lock-m5-integration` | `firmware/esp32-arduino/integrated/build/m59-mqtt-buffer-artifacts/tcp_lock_integrated.bin`, 1.071.296 byte, `13cf00ed80cd0a3066e1ab1ee5d8b82c8d3f97ca1403eaa7941e68c4ff6a7da4`. Phiên ghi app-only đã kiểm kết quả esptool. |
| **Ứng viên chưa flash**, `tcp-lock-tv3-compat` | `firmware/esp32-arduino/integrated/build/tv3-compat-final-20261210-142317/tcp_lock_integrated.bin`, 1.073.024 byte, `f83627533644f2e869c304b9253ff64dccbf185a75d8a7d6b62dbd34d7245780`. Thư mục có `flasher_args.json`, `partitions.decoded.txt`, `SHA256SUMS`, ELF và kết quả size. |
| Bảng phân vùng khớp hai app | `partition-table.bin` có SHA-256 `28024e431122fd109a1c3eae5c148512172fbb0bb0fa9ed77012ff50a1cd4216`. Factory `0x10000–0x150000`, NVS `0x150000–0x156000`, IoT data `0x156000–0x186000`, provision `0x186000–0x18E000`, điểm cuối loại trừ. Hai app đều dùng phạm vi erase/write app-only `[0x10000, 0x116000)`. |
| Backup gốc | Hai bản 4 MiB đều có SHA-256 `518530df80eb2e3a943a9377f0474b3bcd1884f827ae05e55409e89f7cbe1a47`. Tên và cách xác minh ở báo cáo Backup. TV2 quản lý nơi lưu ngoài Git/OneDrive vì raw flash có thể chứa bí mật. |

Các thư mục `build/` là dữ liệu cục bộ bị Git ignore. Clone sẽ tái lập được build ứng viên qua source và lock. Hash trên xác định đúng artifact đã dùng/tạo ở mốc trước. Timestamp build, môi trường và hotfix cục bộ có thể làm hash bản rebuild khác. Để phục hồi đúng app M5.9, dùng binary hash khớp do TV2 giữ và trao đổi riêng theo phạm vi nhóm. [Artifact và partition M5.9](M5_9_HARDWARE_INTEGRATION_REPORT.md#lab-dùng-hai-băng-tần) · [Ứng viên TV3](TV3_FIRMWARE_COMPATIBILITY_REPORT.md#kiểm-thử-và-build) · [Backup](M5_FIRMWARE_BACKUP_REPORT.md)

- Giữ GPIO reed 4, Exit 5, servo 13, buzzer active-low 23, AS608 UART2 RX 16/TX 17, I²C SDA 21/SCL 22, keypad hàng 27/14/19/18 và cột 32/33/25/26. Servo 0°/90°, relock 5 giây nếu cửa chưa mở và 1,5 giây sau khi reed báo đóng nếu đã mở. Giữ nguồn theo sơ đồ TV3 và chỉ một nguồn cho ESP32 tại một thời điểm.
- TV3 gốc có UI/PIN/menu local và mở trực tiếp khi match. Firmware tích hợp tách task, chọn grant online/offline kiểm quyền, lịch, mode, clock và phiên. Enrollment do Admin điều phối, nhận trong **5 giây**, hoàn tất mặc định **60 giây** từ khi tạo lệnh, kiểm occupancy hai lần, proof và ACK; remote giữ expiry 5 giây. `TCP_LOCK_ENROLLMENT_SECONDS` nhận 10–120. Ngưỡng Lab hiện hành là cửa mở lâu 20 giây, 3 lần sai/60 giây, cooldown 30 giây và cửa sổ dual 30 giây. TV3 gốc dùng 300 giây, 5 lần sai và khóa quét 15 giây. Các ngưỡng khác nhau cần TV1/TV3 chốt trước khi đồng bộ cấu hình.
- Ứng viên phục hồi LCD hai dòng chống chớp, hướng dẫn đặt/nhấc tay, bật/tắt phản hồi theo trạng thái, còi không chặn theo pattern TV3, phím `D` xem trạng thái và `*` nhắc quét. Quét lại đòi nhấc ổn định 200 ms, bước giữa hai mẫu tối thiểu 600 ms. `D` là chỉ đọc, menu PIN/enroll/xóa local nằm ngoài profile tích hợp. Policy Engine, MQTT Contract, GPIO, layout và toolchain giữ theo M5.9. [Bảng đối chiếu](TV3_FIRMWARE_COMPATIBILITY_REPORT.md#đối-chiếu-và-phạm-vi-khôi-phục)

## 5. Lỗi đã xử lý và hạn chế kỹ thuật

| Vấn đề | Xử lý và giới hạn |
| --- | --- |
| `NO_AP_FOUND` khi thử 5 GHz | Provision SSID Lab riêng 2,4 GHz. Tách băng tần cùng router, DHCP và giao tiếp liên băng tần đạt. |
| ESP-MQTT không lên READY | Giá trị CONNECT Maximum Packet Size 8.448 vượt input buffer mặc định 1.024. Đồng bộ buffer/payload, giữ giới hạn parser, app-only đã ghi và xác minh hash. |
| Enrollment `ACK_TIMEOUT` sớm | Bản sửa đường publish MQTT/TLS Windows ghim nguồn IPv4 loopback khi hostname `localhost`, giữ xác minh SAN. Kết nối CONNACK mẫu giảm từ khoảng 1,08 giây xuống 56–69 ms. Sau đó board ACK slot 2/64/65. Lần đầu thiếu đủ bằng chứng quy nguyên duy nhất. |
| Vòng đời enrollment và lỗi mất ACK | Reservation/quarantine, hai deadline, proof và ACK idempotent. Phải đối soát trước giải phóng slot 1/xử lý template. Đo mất mạng/mất điện quanh Store trên thiết bị vẫn thiếu. |
| Cache và health | TTL policy 120 giây. Firmware có thể ghi NVS mỗi lần backend nâng version theo heartbeat. Tách revision nội dung khỏi gia hạn lease cần thiết kế với TV1. Cờ `sensor_ok` đang phản ánh AS608 và backend còn dùng để gate reed, cần đồng thuận trước đổi wire contract. |
| AS608 | `fingerFastSearch()` thư viện khóa tìm 163 slot đầu, còn giới hạn menu TV3 1–20. Chưa đo tổ hợp sensor capacity/search boundary, chưa kết luận trùng sinh trắc cho slot 64, không gắn mẫu cũ tự động. |
| Reconnect, fail-secure, payload | Có `DEVICE_RECOVERED`, policy `REJECTED` xen kẽ và vài grant thiếu vòng servo ghép được. Cần phép đo có kiểm soát. Kiểm lâu dài NVS, cache hết hạn, clock không tin cậy, journal đầy, mất nguồn và TLS trên board còn thiếu. |

## 6. Thiết lập lại trên máy thành viên

Chuẩn bị Git, PowerShell, Docker Desktop/Compose Linux containers, Python 3.13 và Node 22/24 theo môi trường đã kiểm, npm và Chrome nếu chạy Playwright. Tạo `.env` từ `.env.example` với credential riêng từng profile. Không dùng lại credential của TV2. `requirements.lock` và `package-lock.json` là nguồn phiên bản application. Flash mới cần driver CH340C và esptool 4.5.1; tên COM thực tế phải kiểm lại. [Thiết lập local](M5_1_SETUP_REPORT.md#6-hướng-dẫn-khởi-động-lại) · [Xác minh phần cứng](M5_5B_1_HARDWARE_VERIFICATION_REPORT.md)

Các lệnh từ root repository ở PowerShell. Tạo DB password ngẫu nhiên URL-safe dài tối thiểu 24 ký tự trong `.env` trước khi dùng Compose. Script init giữ giá trị hợp lệ đã có. Shell riêng cho mỗi profile.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
python -m venv tcp-lock-Backend/.venv
.\tcp-lock-Backend\.venv\Scripts\python.exe -m pip install -r tcp-lock-Backend/requirements.lock
python tcp-lock-Infra/scripts/init-m4-env.py
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d --wait postgres mosquitto
. .\tcp-lock-Infra\scripts\mqtt-env.ps1
Set-Location tcp-lock-Backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.cli create-admin admin
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18080
```

Terminal frontend từ root dùng `Set-Location tcp-lock-Frontend`, `npm.cmd ci` và `npm.cmd run dev:api -- --port 5174`. URL `http://127.0.0.1:5174/`, proxy qua FastAPI 18080. Với Simulator, nạp `mqtt-env.ps1` ở shell riêng, thiết lập `PYTHONPATH` tới `tcp-lock-Simulator/src`, dùng venv backend chạy `-m tcp_lock_sim`. Với mock, chạy `npm.cmd run dev` không dùng API và đặt nhãn dữ liệu mô phỏng khi báo cáo. [Backend](tcp-lock-Backend/README.md) · [Simulator](tcp-lock-Simulator/README.md)

Để hồi quy, bật `--profile test` với `postgres-test mosquitto-test` trong Compose chính. `tcp-lock-Infra/scripts/test-m2.ps1` chạy lớp backend và Chrome API; `test-m4.ps1` chạy backend/MQTT và Simulator. Các ca frontend dùng `npm.cmd run lint`, `typecheck`, `test`, `build`, `build:api`, `test:ui` và `test:ui:api` theo README và cấu hình riêng. Chỉ dùng DB test 55434/broker 18885 cho test tự động. [Lệnh hồi quy](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression)

### Build firmware

1. Pull image `espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99` trên máy có mạng đã được phép. Ghim ESP-IDF 5.5.2, Arduino ESP32 3.3.5, target `esp32`. Dùng lệnh build probe M5.4 để tải component theo `transport-probe/dependencies.lock`, giữ `managed_components` cục bộ. [Lệnh probe](M5_4_IOT_TRANSPORT_REPORT.md#21-lệnh-build-và-test-lại)
2. Chạy `python firmware/esp32-arduino/integrated/fetch_tv3_libraries.py` để tải và xác minh Adafruit Fingerprint 2.1.4, ESP32Servo 3.2.1, Keypad 3.1.1 và LiquidCrystal I2C 1.1.2 vào thư mục ignore. Các SHA-256 gói có trong báo cáo và script. [Phiên bản](M5_5B_TO_M5_8_INTEGRATED_FIRMWARE_REPORT.md)
3. Dùng script dưới đây trong Docker, với thư mục output mới để giữ artifact cũ. Script staging phần source/cache cần thiết, chạy `idf.py build`, `size`, `size-components`, kiểm lockfile, giải mã partition và ghi SHA-256. Kiểm lại offset, flash mode và kích thước trong `flasher_args.json`/`partitions.decoded.txt` trước mọi thao tác ghi. [Script build](firmware/esp32-arduino/integrated/build-idf.sh) · [Đợt build tích hợp](M5_5B_TO_M5_8_INTEGRATED_FIRMWARE_REPORT.md#17-kết-quả-build-và-bộ-nhớ)

```powershell
$fw = (Resolve-Path firmware/esp32-arduino).Path
$idf = 'espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99'
docker run --rm --pull never --network none --mount "type=bind,source=$fw,target=/workspace" $idf bash /workspace/integrated/build-idf.sh tv3-rebuild
```

### Hardware Lab, provisioning và UTC

1. Từ root chạy `python tcp-lock-Infra/scripts/init-hardware-env.py`. Bật riêng PostgreSQL bằng `docker compose -p tcp-lock-hardware --env-file .env -f tcp-lock-Infra/compose.hardware.yaml --profile hardware up -d --wait postgres-hardware`. Nạp `hardware-env.ps1`, chạy Alembic tới `head`, `app.mqtt.hardware_registry` và tạo `hardware-admin` qua CLI. [Hardware Profile](M5_3_HARDWARE_PROFILE_REPORT.md#16-chạy-lại-hardware-profile)
2. Thử TLS loopback trước. Dùng `init-hardware-tls.py` mặc định và `compose.hardware-tls.yaml`. Cổng 18888 loopback chỉ dành cho fixture chứng chỉ hết hạn. Đối với Lab vật lý, sau khi duyệt IP và phạm vi, chạy `init-hardware-tls.py --lab-ip <LAB_HOST_IP> --approved-lan`, đặt `TCP_LOCK_LAB_IP` và `TCP_LOCK_LAB_PKI` theo thư mục PKI local do script tạo, dùng `compose.hardware-tls.yaml` + `compose.hardware-lan.yaml`. Phạm vi M5.9 thực tế chỉ bind 18887 TLS ở loopback và IPv4 Lab. Khi dựng lại giống M5.9, thêm overlay local với `ports: !override` chỉ gồm `127.0.0.1:18887:8883` và `<LAB_HOST_IP>:18887:8883`. Dùng bản `docker compose config` được lọc port để kiểm phạm vi, tránh in env. [Chuẩn bị TLS](M5_5A_TELEMETRY_PREPARATION_REPORT.md) · [LAN overlay](tcp-lock-Infra/compose.hardware-lan.yaml)
3. Hạn chế Firewall inbound TCP 18887 và UDP 18901 theo đúng interface/IP Lab và IPv4 DHCP của ESP32. Kiểm DHCP hoặc reservation, kết nối 2,4 GHz và peer qua hai băng tần. Backend, frontend và DB giữ loopback. Đặt `TCP_LOCK_MQTT_HOST=localhost`, `TCP_LOCK_MQTT_PORT=18887` và `TCP_LOCK_MQTT_CA_FILE` trỏ CA Lab trong shell backend **sau** `hardware-env.ps1`, rồi chạy Uvicorn `--host 127.0.0.1 --port 18082`. Frontend dùng `TCP_LOCK_API_TARGET=http://127.0.0.1:18082`, `VITE_TCP_LOCK_DOOR_ID=DOOR-HW-001`, `npm.cmd run dev:api -- --port 5175 --strictPort`. [Phạm vi LAN/TLS đã thử](M5_9_HARDWARE_INTEGRATION_REPORT.md#lab-dùng-hai-băng-tần)
4. Nạp `hardware-env.ps1` trong shell riêng cho UTC. Chạy `lab-utc.py --bind <LAB_HOST_IP> --allow <ESP32_IP> --approved-lan`. Helper lấy khóa HMAC của Hardware Lab từ môi trường và ký câu trả lời theo device ID, nonce và UTC. ESP32 xác minh UDP để TLS có giờ đúng, rồi chạy MQTT clock challenge theo phiên cho nghiệp vụ. Đồng hồ máy chạy UTC phải đáng tin. [UTC Bootstrap](M5_FINAL_INTEGRATION_REPORT.md#7-utc-bootstrap)
5. Provisioning dùng JSON riêng ngoài Git/OneDrive, không in nội dung. Các trường cần điền gồm `device_id`, `ssid`, `wifi_password`, `host`, `port`, `mqtt_password`, `signing_key`, `ca_pem` và `utc` cho thử RAM hoặc `time_host` cùng `persist:true` cho standalone. Dùng `send-provision.ps1 -FrameFile <FILE_PRIVATE>` dry-run. Khi được duyệt ghi cấu hình, thêm `-Send`, dùng USB-only và chọn `-AllowPlaintextStorage` chỉ cho Lab persist. Board trả trạng thái, không in payload. Wi-Fi thay bằng provisioning không đòi build/flash mới. Chuyển qua nguồn adapter sau khi rút USB và đấu toàn mạch theo TV3. [Provisioning và nguồn](docs/PREFLASH_M5_9.md#provisioning-thử-và-lab)

### Flash, kiểm thử lại và rollback

- Với board đang chạy, giữ nguyên nếu chỉ chỉnh policy, Wi-Fi hoặc web. Khi nhóm duyệt nạp ứng viên, đối chiếu chip/flash, COM đúng board, artifact hash, manifest, layout và dải ghi. Cách ly ngoại vi, adapter/VIN rồi dùng USB-only. Với cùng layout, chỉ ghi app `0x10000` từ binary đã duyệt. Không dùng lệnh ghi đủ bootloader/partition từ manifest để cập nhật app. `verify-preflash.ps1` mặc định phục vụ preflight cho bộ artifact M5 Final và hai backup của TV2; dùng manifest riêng của ứng viên nếu đánh giá artifact TV3-first. [Runbook](docs/PREFLASH_M5_9.md) · [Bản build TV3](TV3_FIRMWARE_COMPATIBILITY_REPORT.md#kiểm-thử-và-build)
- Board gốc layout khác cần bảo toàn backup trước, kiểm cờ bảo mật và phê duyệt tách riêng cho mọi erase/đổi partition. Hành vi app-only và full flash là hai phạm vi khác nhau. Sau khi nạp, đọc boot log đã lọc, kiểm hash, DHCP/UTC/TLS/heartbeat/policy, rồi tắt USB trước khi đấu lại theo TV3. Thử mở qua Exit, reed, buzzer, keypad, enrollment và SC-01. Không đoán vị trí chốt từ PWM.
- Rollback app-only dùng chính app M5.9 có hash ở mục 4 nếu layout còn khớp và có phê duyệt. Khôi phục firmware TV3 gốc là full raw 4 MiB dành đúng board và có phê duyệt riêng. Nó ghi lại cả dữ liệu trong flash và có thể làm mất thay đổi provisioning/IoT sau backup. Template AS608 nằm ở module rời, cần kiểm kê và đối soát backend riêng. Không nhầm hai đường rollback. [Sao lưu/khôi phục](M5_FIRMWARE_BACKUP_REPORT.md) · [Trình tự nghiệm thu](docs/PREFLASH_M5_9.md#trình-tự-nghiệm-thu-sau-một-lần-nạp)

## 7. Bước tiếp theo theo vai trò

| Chủ trì | Việc và phụ thuộc |
| --- | --- |
| TV1 | Review migration, lifecycle `ACCEPTED/EXECUTED/FAILED/TIMEOUT`, slot reservation/quarantine và ACL MQTT. Chốt ngưỡng held-open, cooldown, risk và nguồn cấu hình với TV3. Chạy ca revoke, quyền tạm, remote, lockdown, hai người khác nhau và UI audit, đợi board ACK đúng cấu hình cho từng ca. |
| TV2 | Bàn giao hai hash artifact, hướng dẫn tái lập network/provision và đường rollback qua kênh riêng. Hỗ trợ đo policy reject/reconnect, case `GRANTED` không ghép servo, NVS commit theo heartbeat, offline journal/fail-secure và trích trace theo correlation ID đã lọc. Điều chỉnh contract sau khi TV1/TV3 thống nhất. |
| TV3 | Review ứng viên LCD/còi/AS608 và cơ khí. Xác minh nguồn, boot GPIO5, reed và hành trình chốt, egress độc lập, AS608 slot 64/65 và chất lượng lấy mẫu có đồng ý. Chỉ thử app mới sau phê duyệt và chạy lại bảng nghiệm thu trên đúng artifact. |

**Thứ tự nghiệm thu đề xuất** là tái lập M5.9 và SC-01 trước, sau đó quyết định có nạp ứng viên hay không, rồi chốt thông số và chạy các ca còn thiếu trong ma trận. Giữ dữ liệu DB, volume, backup gốc, cấu hình provisioning và template AS608 giữa các đợt thử. [Ma trận M5.9](M5_9_HARDWARE_INTEGRATION_REPORT.md#ma-trận-nghiệm-thu-trên-thiết-bị)
