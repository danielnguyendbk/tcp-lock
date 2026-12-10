# M5.5A · Runtime Transport & Telemetry Preparation

**Kết quả đến 08/12/2026.** Runtime và module telemetry đã build cho Xtensa. Host chạy đạt 31 kiểm tra C++ M5.4 và 25 kiểm tra mới. Probe Paho qua TLS trên laptop đạt. Nghiệm thu trên ESP32 thật thuộc M5.5B và vẫn là **NOT RUN**.

## 1. Review transport M5.4

Windows PowerShell, branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`, Docker Engine 29.2.1. Hàm băm của `dependencies.lock` lúc bắt đầu là `6a5fce3db1a8a0d5d6762aa1f6a7dc23d7155988163c960afb97dc5fc6c44fe0`. Lượt build offline so sánh lockfile trong container với bản trong repo. Giữ thay đổi M5.1–M5.4 và thiết lập VS Code đã có. Đối chiếu BR-07 về cửa/chốt, BR-08/BR-18 và NFR-09 về heartbeat/stale, BR-11/BR-17 về policy offline và NFR-11 về fail-secure. [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx) · [Hợp đồng MQTT](docs/MQTT_CONTRACT.md) · [Báo cáo M5.4](M5_4_IOT_TRANSPORT_REPORT.md)

Client M5.4 dùng MQTT 5 sạch, có SUBACK QoS 1 theo ID, clock HMAC theo nonce và phiên, lọc retained, expiry và hủy client khi reconnect. `failed_` vốn là atomic, nhưng API công khai chỉ quy định bằng comment rằng một task sở hữu state. `connection_id()` trả view vào chuỗi nội bộ và có thể mất hiệu lực sau reconnect. Fragment được ghép theo offset và kích thước. Queue giới hạn số phần tử, còn footprint payload tăng theo số message.

## 2. Lỗi và thay đổi đã kiểm chứng

- **Quyền sở hữu task.** Client ghi task FreeRTOS sở hữu qua atomic và chặn lời gọi từ task khác. `SessionView` trả bản sao device ID, phiên và mốc UTC. Callback kiểm handle đang hoạt động, khóa mutex cho queue/fragment và phát lỗi qua atomic. Dừng SDK nằm ngoài mutex. Task giao tiếp sở hữu state, clock, phiên và queue ứng dụng. Driver của TV3 cần chuyển snapshot sang task này qua mailbox.
- **Reconnect và SUBACK.** Mất Wi-Fi/MQTT, lỗi TLS hoặc SUBACK làm hủy client, outbox, queue, fragment, danh sách SUBACK và clock. Lần kết nối lại chờ đủ năm packet ID được cấp QoS 1, rồi tạo challenge trong phiên UUID mới. Backoff 1–30 giây. Các lời gọi teardown SDK có thể chờ, vì vậy ghép production dùng task giao tiếp riêng với vòng lặp thiết bị.
- **Clock.** M5.4 chỉ yêu cầu clock mới khi lease 120 giây hết hạn. Nay bắt đầu refresh ở giây 100, giữ anchor còn hạn khi đợi phản hồi. Timeout 2 giây, duplicate, nonce/phiên sai và HMAC sai bị từ chối. Bỏ phiên nếu refresh timeout hoặc task bỏ lỡ cửa sổ trước hết lease. Sau xử lý callback dùng lại thời gian monotonic mới để tránh so sánh anchor vừa nhận với thời điểm trước khi nhận.
- **Fragment và bộ nhớ.** Bổ sung kiểm packet ID, byte budget 16 KiB cho mỗi queue callback/ứng dụng, cùng trần số phần tử 8/4. Parser từ chối JSON dày hơn 384 node theo ước lượng cấu trúc hoặc sâu hơn 16 mức trước khi cấp phát cây cJSON.
- **Trạng thái cửa.** Telemetry chỉ dùng snapshot có timestamp monotonic dưới 2 giây. `door/state` không có cờ health, nên chặn khi một trong hai phần cứng báo lỗi. Heartbeat vẫn gửi cờ `false` nếu có đủ dữ liệu kiểu hợp lệ và gửi ngay khi health đổi để backend nhận trạng thái mới. [Client](firmware/esp32-arduino/transport-probe/main/iot_client.cpp) · [Clock](firmware/esp32-arduino/transport-probe/main/iot_clock.cpp) · [Telemetry](firmware/esp32-arduino/transport-probe/main/iot_telemetry.cpp)

## 3. Flash, partition và heap

Runtime dùng cấu hình **ứng viên** tối ưu kích thước `-Os` và partition mặc định của SDK. `nvs` 24 KiB ở `0x9000`, `phy_init` 4 KiB ở `0xf000`, factory app 1 MiB ở `0x10000`. Image build ghi flash 2 MiB. Đây là tham số build, chưa xác minh flash thật. M5.4B dùng 1.029.488 B, còn 19.088 B với cùng factory app. Xem mục 12 để đối chiếu runtime.

Với board xác nhận **4 MiB** và demo factory-only, đề xuất thử app partition 1,5–2 MiB để ghép driver, sau khi TV3 chốt NVS và yêu cầu OTA. Nếu cần OTA phải chia hai app slot vừa binary có margin, cộng metadata/NVS; tránh chọn layout trước khi biết binary tích hợp và flash thật. Nếu chỉ có 2 MiB, dùng kết quả `-Os` và đo trên binary có driver trước khi chọn partition.

Runtime đề xuất payload 4.096 B, firmware giữ trần wire 8.192 B. MQTT 5 quảng bá maximum packet bằng payload cấu hình cộng 256 B cho overhead. Backend/broker hiện có trần 65.536 B, nên policy lớn cần TV1 thống nhất ngân sách theo thiết bị, số slot/lịch và node JSON. Trước M5.5B cần test policy sát cả trần byte lẫn node và cách UI/backend báo policy vượt ngân sách. Contract và thiết lập backend hiện hành giữ nguyên.

Heap động cần đo trên board. Các trần độc lập của queue gồm 16 KiB payload inbound, 16 KiB payload ứng dụng, và outbox ESP-MQTT 16 KiB. Fragment dành 8 KiB trong đối tượng client và xuất hiện ở DRAM tĩnh; không cộng nó lần nữa khi ước lượng heap. cJSON cấp phát node và chuỗi, bước canonical còn cấp scratch và buffer đầu ra. TLS có buffer/chuỗi chứng chỉ riêng và phụ thuộc phiên/cipher. Số liệu archive ở mục 12 là đóng góp linker, không đo heap TLS. Runtime in free/min heap theo chuyển trạng thái để TV3 lấy số liệu.

## 4. Kiến trúc runtime test

`probe.cpp` vẫn là build probe mặc định. `-D TCP_LOCK_RUNTIME=ON` chọn `runtime.cpp` và tạo `tcp_lock_transport_runtime.elf/.bin`, dùng cùng client, wire, clock và telemetry. Arduino loop của harness chạy một owner, không có driver cửa. Serial chỉ in trạng thái, mã lỗi và heap. Luồng là nhận provisioning → Wi-Fi → TLS kiểm CA/hostname → MQTT 5 credential của thiết bị → SUBACK → clock HMAC → READY. Runtime test không có nguồn observation hợp lệ và publisher telemetry bị vô hiệu hóa trong harness. Chỉ clock challenge có thể đi qua broker khi runtime được cấp cấu hình và kết nối.

## 5. TLS loopback

Compose project riêng `tcp-lock-hardware-tls` dùng Mosquitto 2.0.22 và cùng dynamic ACL + mật khẩu hardware. `127.0.0.1:18887` là TLS hợp lệ, `127.0.0.1:18888` dành cho leaf cố ý hết hạn. Broker hardware cũ vẫn ở 18886. CA Lab tự ký, server SAN `DNS:localhost`, key riêng local. Chỉ leaf key/cert và verifier ACL được mount vào container. CA private key ở máy phát hành trong thư mục Git bỏ qua. Broker yêu cầu TLS từ 1.2, tắt anonymous và retain.

| Ca laptop | Kết quả |
|---|---|
| CA và hostname hợp lệ, đúng mật khẩu | PASS · MQTT 5 CONNACK 0 |
| CA sai, hostname IP không khớp SAN, leaf hết hạn | PASS · TLS từ chối cả ba trước CONNECT |
| Mật khẩu sai, TLS hợp lệ | PASS · MQTT CONNACK 135 |
| Publish và subscribe đúng quyền và ngoài ACL | PASS · SUBACK 1/135 theo topic, PUBACK 0/135 theo phạm vi |
| Clock challenge qua backend | PASS · QoS 1, non-retained, expiry ≤ 2 giây, nonce, session, HMAC đúng |
| Registry sau probe | PASS · Các cột thiết bị và số mapping trước/sau giữ nguyên |

Probe chạy Paho/SSL trên Windows, backend bridge thật và PostgreSQL hardware. Traffic kiểm thử chỉ dùng clock. Không có telemetry từ board. SAN `localhost` chỉ có giá trị cho laptop; khi được duyệt LAN cần phát hành leaf riêng với SAN của tên DNS/IP Lab. [Compose TLS](tcp-lock-Infra/compose.hardware-tls.yaml) · [Probe TLS](tcp-lock-Backend/app/mqtt/hardware_tls_probe.py)

## 6. Provisioning USB

Lab harness mở cửa sổ 120 giây sau reboot. Kênh USB serial dùng 115200 và gửi đúng một dòng JSON UTF-8 không echo, tối đa 12.288 B, sau đó đóng cửa sổ. Dùng máy cấu hình tin cậy và USB trực tiếp. Bên cấp cấu hình kiểm đúng board/COM, chọn endpoint theo SAN và lấy riêng mật khẩu MQTT device, HMAC key và **CA public certificate**. Gửi bằng công cụ tích hợp serial có chế độ không echo; cấu hình không đi qua terminal history, log hoặc repository.

```json
{"device_id":"ESP32-001","ssid":"<WIFI_SSID>","wifi_password":"<WIFI_PASSWORD>","host":"<BROKER_DNS_FROM_SAN>","port":8883,"mqtt_password":"<DEVICE_MQTT_PASSWORD>","signing_key":"<DEVICE_HMAC_KEY>","ca_pem":"<CA_PEM_WITH_ESCAPED_NEWLINES>","utc":"<TRUSTED_ISO_8601_UTC>"}
```

Dữ liệu giữ trong RAM trong phiên thử. Không đưa admin/backend/DB password vào frame. Thử lại cần reboot và cấp frame mới. NVS mã hóa/secure boot/flash encryption là quyết định sản phẩm riêng nếu cần giữ credential qua reboot. Metadata Serial đã triển khai; quy trình USB trên board chưa chạy.

## 7. UTC bootstrap

Frame cấp UTC có hậu tố `Z` hoặc `+00:00`, từ laptop đã đồng bộ và do người vận hành tin cậy. Runtime ghi mốc UTC và `esp_timer_get_time()` tại lúc nhận. Callback cộng elapsed monotonic và cho bootstrap TLS trong tối đa 30 phút của phiên provisioning này. Thiếu/hết giờ tin cậy khiến client dừng ở `WAITING_FOR_UTC` khi cần mở lại TLS. Sau reboot/mất nguồn mất mốc RAM, phải cấp giờ mới. Clock HMAC sau MQTT xác lập anchor dùng cho timestamp envelope trước khi publish và tự refresh. Clock đó không được dùng để bỏ qua bước xác minh certificate lần đầu.

## 8. Heartbeat, door/state và policy

`Telemetry::service` nhận snapshot phiên sao chép từ `Client::session`, observation phần cứng có trạng thái khởi tạo, hai enum vị trí và trạng thái lệnh, hai health flag dạng optional, và monotonic lúc lấy mẫu. Gửi heartbeat đầu phiên và mỗi 10 giây theo monotonic. Khi reed hoặc commanded actuator đổi, phát `door/state` với UUID riêng và timestamp UTC. Khi outbox từ chối, thử từ **snapshot mới nhất** sau tối thiểu 250 ms. Mất phiên loại bỏ baseline telemetry; phiên mới dùng snapshot mới, không phát lại gói cũ.

`policy_rejection` kiểm envelope, chữ ký, phiên, version và thời hạn rồi có thể tạo `policy/ack: REJECTED` nếu chưa có thành phần áp dụng. Policy không hợp lệ không ACK. Runtime harness không phát ACK. `APPLIED` chỉ được phép sau khi thành phần thực sự xác minh và áp dụng semantics, thuộc mốc sau. Không hiện thực cấp quyền offline ở đây.

## 9. Interface dành cho TV3

TV3 cung cấp `Observation` sau khi GPIO/servo/reed init, và gắn `sampled_at_us` khi lấy mẫu thực. Dùng `DoorPosition` từ reed đã debounce, `ActuatorCommand` riêng từ FSM, health theo chẩn đoán thực. Nếu không biết tình trạng actuator, giữ optional rỗng hoặc cung cấp trạng thái lỗi khi có bằng chứng. Góc servo yêu cầu không phải vị trí chốt đo được. Firmware version đưa vào `Config`/heartbeat.

Điểm ghép đề xuất là sau `runStartupCheck` trong `setup` và sau cập nhật reed/servo trong `loop`, với mailbox snapshot có đồng bộ gửi sang task mạng riêng. Sketch chính và GPIO giữ nguyên. Nhánh mở cục bộ khi AS608 match/PIN vẫn là blocker trước khi tích hợp điều khiển cửa theo BR-01–03 và BR-13–17. TV3 giữ đường thoát cơ khí độc lập. [Sketch của TV3](firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino)

## 10. File thêm và sửa

| Vị trí | Thay đổi |
|---|---|
| `transport-probe/main/iot_{client,clock,wire,buffer}.*` | Ownership, refresh, xử lý phiên/giới hạn, kiểm chữ ký policy. |
| `transport-probe/main/iot_telemetry.{h,cpp}`, `main/runtime.cpp` | Telemetry độc lập driver và USB runtime test. |
| `transport-probe/CMakeLists.txt`, `main/CMakeLists.txt`, `sdkconfig.runtime`, `tests/telemetry_test.cpp` | Runtime build riêng và kiểm tra host. |
| `tcp-lock-Infra/compose.hardware-tls.yaml`, `mosquitto/{hardware-tls.conf,start-tls.sh}`, `scripts/init-hardware-tls.py` | Compose và PKI Lab loopback. |
| `app/mqtt/hardware_probe.py`, `app/mqtt/hardware_tls_probe.py` | Dùng TLS context đã kiểm chứng CA/hostname và kịch bản kiểm thử riêng. |
| README, PROGRESS, báo cáo M5.5A | Hướng dẫn và bằng chứng. |

## 11. Host-side tests

**31/31 kiểm tra M5.4** và **25/25 kiểm tra mới** bằng Windows MinGW g++ 13.2.0, cJSON 1.7.19 và OpenSSL 3.2.0, exit 0. Ca mới bao phủ JSON chính xác, false/missing health, UTC/UUID, thiếu clock/phiên, sample stale, cadence và thay đổi cửa, queue đầy, byte budget, clock refresh/timeout/duplicate, fragment packet ID, reset và không replay phiên cũ, policy chỉ REJECTED, giới hạn node. C++ host kiểm logic chia sẻ, chưa chạy callback FreeRTOS trên board.

## 12. Build và memory usage

ESP-IDF 5.5.2, Arduino ESP32 3.3.5, Xtensa GCC 14.2.0 qua Docker image đã dùng M5.4. Build trong filesystem Linux của container, copy artifact về `firmware/esp32-arduino/transport-probe/build/m55a/` (Git ignore). Lượt đầu gặp tên `Client` trùng với Arduino, đã sửa namespace và build lại. `idf.py build`, `size`, `size-components` dùng target `esp32` và config `-Os`.

Runtime **PASS build/link**, exit 0. ELF có kiến trúc Tensilica Xtensa và chứa symbol của client, clock và telemetry. Binary **979.536 B**, còn **69.040 B** trong app 1 MiB. IRAM tĩnh **94.067 B**, DRAM tĩnh **46.576 B**. Số heap live, stack watermark và mức dùng heap TLS vẫn chưa đo trên thiết bị.

| Archive từ `idf.py size-components` | Tổng byte được link |
|---|---:|
| `libmain.a` | 27.882 |
| `libjson.a` | 4.412 |
| `libmqtt.a` và `libtcp_transport.a` | 22.599 và 7.345 |
| `libesp-tls.a` | 5.572 |
| `libmbedtls.a`, `libmbedcrypto.a`, `libmbedx509.a` | 24.412, 81.168 và 7.038 |
| `libnet80211.a` | 161.432 |

Archive `libmain.a` có 9.666 B DRAM. Xem `size.txt` và `components.txt` trong thư mục artifact để xem các thành phần còn lại.

## 13. Regression

**44/44 ca baseline PASS.** M2 đạt 19 backend và 2 Chrome API. M4 lặp lại 19 backend đã tính ở M2, đạt đủ 3 MQTT với 0 skip và 6 offline simulator. Frontend đạt 10 Vitest, 4 Chrome mock, lint, typecheck và build mock/API. M2 tắt MQTT theo thiết kế. M4 dùng Mosquitto 18885 và PostgreSQL 55434 riêng. Ruff đạt và `git diff --check` đạt. Cảnh báo deprecation Starlette/httpx và cấu hình màu Playwright xuất hiện. [Lệnh regression M5.2](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression)

## 14. Blocker còn lại

- Thiếu board thật, revision module, flash/PSRAM, FQBN, cổng COM, cách đo chốt và bốn version thư viện ngoại vi của TV3. Chưa build sketch tích hợp.
- Cần TV1 xác nhận ngân sách policy, semantics ACK và cách hiển thị commanded actuator/health. Cần đo heap khi TLS handshake, policy lớn và reconnect kéo dài.
- M5.5B cần phê duyệt mạng LAN, endpoint TLS có SAN phù hợp và buổi kiểm chứng liên nhóm. Cổng của thử nghiệm M5.5A bind 127.0.0.1.

## 15. Hướng dẫn build và thử lại

Từ root PowerShell. Dùng image/lockfile đã xác minh, cùng dependency cache M5.4 nếu cần chạy offline. Sau khi build, xem `size` và `size-components` để đối chiếu ảnh firmware.

```powershell
$probe = (Resolve-Path 'firmware/esp32-arduino/transport-probe').Path
$idf = 'espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99'
docker run --rm --pull never --network none --mount "type=bind,source=$probe,target=/project" -w /project $idf bash -ec 'SDKCONFIG_DEFAULTS=sdkconfig.defaults\;sdkconfig.runtime idf.py -B /project/build/idf-m55a -D SDKCONFIG=/project/build/sdkconfig.m55a -D IDF_TARGET=esp32 -D TCP_LOCK_RUNTIME=ON build size size-components'
```

Host tests tái sử dụng cJSON từ image như M5.4 và link OpenSSL. Thêm `main/iot_telemetry.cpp` vào lệnh g++ M5.4 và chạy cả `tests/clock_test.cpp` lẫn `tests/telemetry_test.cpp` thành hai executable riêng. [Hướng dẫn cJSON/g++](M5_4_IOT_TRANSPORT_REPORT.md#21-lệnh-build-và-test-lại)

TLS lab từ root. Terminal API và terminal probe cần cùng bộ biến bên dưới. Broker TLS chỉ dùng credential hardware đang có. Bật PostgreSQL hardware bằng lệnh start/Compose M5.3. Khởi tạo hết hạn không tự ghi đè material cũ, nên cần xác minh ngày hiệu lực nếu tái hiện sau thời hạn fixture.

```powershell
python -B tcp-lock-Infra/scripts/init-hardware-tls.py
docker compose -f tcp-lock-Infra/compose.hardware-tls.yaml up -d --wait
. .\tcp-lock-Infra\scripts\hardware-env.ps1
$env:TCP_LOCK_MQTT_HOST = 'localhost'
$env:TCP_LOCK_MQTT_PORT = '18887'
$env:TCP_LOCK_MQTT_CA_FILE = (Resolve-Path '.env.m55a-tls/ca.pem').Path
Set-Location tcp-lock-Backend
# Terminal API
.\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 18082
# Terminal probe với cùng biến môi trường
.\.venv\Scripts\python.exe -B -m app.mqtt.hardware_tls_probe
```

## 16. Checklist M5.5B trên ESP32 thật

- [ ] Người dùng duyệt mạng Lab và phối hợp TV3. Xác minh board/flash/partition, sẵn sàng kênh USB và phương án thoát cơ khí.
- [ ] Cấp CA, SAN, credential và UTC tin cậy. Thử cold boot thiếu UTC, sai CA/SAN, Wi-Fi mất/reconnect, credential sai và reconnect ra session UUID mới.
- [ ] Chạy clock challenge trên board, thử refresh/timeout, đo free/min heap, TLS, stack watermark và kích thước policy cực đại.
- [ ] Ghép snapshot TV3. Đối chiếu heartbeat 10 giây, stale qua 30 giây, chuyển OPEN/CLOSED, health false và commanded actuator trên dashboard, đồng thời ghi rõ cảm biến nào đo được trạng thái vật lý.
- [ ] Ghi log chứng cứ riêng cho board. Chỉ sau khi có heartbeat và telemetry thật mới nghiệm thu M5.5.
