# M5.4 · IoT Transport

## 1. Kết luận M5.4A và M5.4B

| Phạm vi | Kết quả |
|---|---|
| Toolchain và lựa chọn MQTT | Đã kiểm kê SDK hiện có, ghim ứng viên build `ESP-IDF 5.5.2` và `Arduino ESP32 3.3.5` trong project riêng. |
| M5.4A · Build/link probe ESP32 | **PASS** · Build/link trong Docker, đã tạo ELF và binary cho target ESP32. |
| M5.4B · Implementation | Client Wi-Fi/MQTT, wire, clock, fragment và queue đã triển khai trong project riêng. Đã build/link cho ESP32. Nghiệm thu qua Wi-Fi/TLS trên board vẫn chờ. |
| Host-side | **PASS** · 31 kiểm tra C++ trên Windows. |
| ESP32 runtime | **NOT RUN** · Chưa flash hoặc nối ESP32 tới broker. |

## 2. Môi trường và Git

Ngày 07/12/2026, Windows PowerShell, branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`. Workspace còn các thay đổi M5.1–M5.3 và tài liệu bàn giao trước đó. Hardware Profile dùng broker 18886, DB 55436 và API 18082 trên loopback. Kiểm tra nguồn theo [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx), [hợp đồng MQTT](docs/MQTT_CONTRACT.md) và [báo cáo M5.3](M5_3_HARDWARE_PROFILE_REPORT.md).

## 3. Kiểm kê toolchain

| Thành phần | Phát hiện |
|---|---|
| Arduino IDE/CLI, PlatformIO | Có cấu hình Arduino IDE và package Arduino15. Không tìm thấy binary Arduino CLI, PlatformIO, CMake, Ninja hoặc `idf.py` trên PATH. Phiên bản IDE và cấu hình build của TV3 chưa xác minh. |
| Core cài trên Windows | ESP32 2.0.17, SDK ESP-IDF 4.4.7, compiler Xtensa GCC 8.4.0 `esp-2021r2-patch5`. Có `mqtt_client.h` và `libmqtt.a`. Không thấy `mqtt5_client.h`, `MQTT_PROTOCOL_V_5` hoặc cờ MQTT 5 trong SDK ESP32 cổ điển đã kiểm tra. |
| Board | FQBN ứng viên `esp32:esp32:esp32doit-devkit-v1` hoặc `esp32:esp32:esp32` theo `boards.txt`. Project IDF dùng target `esp32`. TV3 cần xác minh module, flash và USB–UART thực tế. |
| Thư viện sketch | `Wire` và `Preferences` đến từ core. Không tìm thấy đủ bốn header ngoài trong Arduino15 và sketchbook đã kiểm tra. Phiên bản và license thực tế của `LiquidCrystal_I2C`, `Adafruit_Fingerprint`, `ESP32Servo` và `Keypad` vẫn cần TV3 xác nhận theo đúng bản cài. |
| Kiểm thử host | MinGW g++ 13.2.0, OpenSSL 3.2.0 có sẵn. Test clock chỉ dùng thư viện chuẩn C++. |

## 4. So sánh MQTT client

| Phương án | Kết quả đối chiếu |
|---|---|
| ESP-MQTT với Arduino SDK biên dịch sẵn | Ít thay cấu trúc sketch nhất nếu SDK xuất MQTT 5. Package 2.0.17 đang cài không đủ; cần kiểm tra SDK ứng viên hoặc tự build lại static library. [Arduino Library Builder](https://docs.espressif.com/projects/arduino-esp32/en/latest/lib_builder.html) |
| ESP-MQTT với Arduino làm ESP-IDF component | Có MQTT 5, publish/subscribe QoS 1, Message Expiry, clean start, xác minh CA/hostname, reconnect và cấu hình buffer/outbox. Ứng dụng cần tự giới hạn ghép fragment và hủy outbox theo phiên. ESP-MQTT dùng Apache-2.0. [API v5.5.2](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/api-reference/protocols/mqtt.html) · [ESP-MQTT](https://github.com/espressif/esp-mqtt) |
| wolfMQTT | MQTT 5 và QoS 1, tích hợp TLS qua wolfSSL. Cần ghép tầng I/O, xác minh hostname, reconnect và kiểm chứng trên toolchain Arduino. Upstream GPL-3.0. [wolfMQTT](https://github.com/wolfSSL/wolfMQTT) |
| PubSubClient | MQTT 3.1/3.1.1, publish QoS 0, thiếu Message Expiry của MQTT 5. MIT. [PubSubClient](https://github.com/knolleary/pubsubclient#limitations) |

## 5. Phương án được chọn

Thử Arduino làm ESP-IDF component để giữ API Arduino cho TV3 và kiểm soát cấu hình SDK. Dự án IDF tách riêng. Quyết định dùng trong sketch phụ thuộc kết quả build và kiểm thử thư viện ngoại vi. [Arduino dưới dạng component](https://docs.espressif.com/projects/arduino-esp32/en/latest/esp-idf_component.html)

## 6. Phiên bản và dependency

Manifest ghim ESP-IDF `5.5.2` và Arduino ESP32 `3.3.5` (LGPL-2.1 theo manifest bản phát hành). ESP-MQTT, mbedTLS, cJSON và ESP Timer đi theo SDK đó. Component Manager đã tạo `dependencies.lock` cho target `esp32`, có checksum các gói registry. Docker image đã kéo có digest `sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99`. Python trong container là 3.12.3, Xtensa GCC 14.2.0 `esp-14.2.0_20251107`. Người dùng đã duyệt tải trong Docker với phạm vi thư mục build riêng. [Manifest upstream](https://raw.githubusercontent.com/espressif/arduino-esp32/3.3.5/idf_component.yml) · [Image IDF](https://docs.espressif.com/projects/esp-idf/en/v5.5.2/esp32/api-guides/tools/idf-docker-image.html)

## 7. Transport probe

`probe.cpp` nối Arduino Wi-Fi API, client MQTT 5, API publish/subscribe QoS 1, Message Expiry, cấu hình CA và kiểm tra hostname, mbedTLS HMAC-SHA256 và `esp_timer_get_time()`. Bản build đầu dùng riêng probe và clock. Bản sau link client đầy đủ bằng nhánh kiểm tra mặc định tắt. Trong các build này client không start, Wi-Fi không associate và probe không đụng GPIO, trạng thái cửa hay log truy cập.

## 8. Cây thư mục

```text
firmware/esp32-arduino/
  IoT_ESP32/IoT_ESP32.ino
  transport-probe/
    CMakeLists.txt
    dependencies.lock
    sdkconfig.defaults
    main/
      CMakeLists.txt
      idf_component.yml
      iot_clock.h
      iot_clock.cpp
      iot_wire.h
      iot_wire.cpp
      iot_buffer.h
      iot_config.h
      iot_client.h
      iot_client.cpp
      probe.cpp
    tests/clock_test.cpp
```

## 9. Interface

| Module | Interface |
|---|---|
| `iot_config` | `Config` nhận device ID, Wi-Fi, endpoint MQTT, credential thiết bị, khóa ký, CA, bản firmware, giới hạn payload/timeout và callback cung cấp UTC bootstrap. Các trường danh tính và secret mặc định rỗng. |
| `iot_client` | `begin`, `service`, `state`, `clock`, `connection_id`, `publish`, `receive`, `stop`. Gọi từ một task giao tiếp riêng để xử lý vòng đời SDK. Callback MQTT chỉ kiểm tra topic, ráp fragment và đưa sự kiện vào queue. |
| `iot_wire` | Kiểm tra envelope, canonical JSON, HMAC, clock request/response và một số ràng buộc của downlink. |
| `iot_clock` | `begin`, `accept_verified`, `estimate`, `invalidate`, kiểm tra UUID và parse timestamp UTC. |
| `iot_buffer` | Buffer ghép fragment và queue cố định. Caller đồng bộ truy cập qua task. |

## 10. Luồng Wi-Fi và MQTT

Task giao tiếp poll trạng thái Arduino Wi-Fi, áp deadline và backoff 1–30 giây. Khi Wi-Fi kết nối và UTC bootstrap tin cậy, client mở MQTT qua TLS, clean start, session expiry 0. CONNACK phải là phiên mới, client sinh UUID và chờ đủ 5 SUBACK QoS 1 theo packet ID trước clock request. Publish qua outbox QoS 1, retain false, expiry theo gói và trả boolean cho việc đưa vào outbox. PUBACK thuộc broker, application ACK là message nghiệp vụ riêng.

Callback ráp fragment theo offset và tổng độ dài, lọc đúng topic/chiều, QoS và retained flag. Queue callback chứa tối đa 8 sự kiện, queue ứng dụng tối đa 4 message, outbox SDK tối đa 16 KiB. Khi queue callback quá tải, kết nối được tạo lại. Queue ứng dụng đầy sẽ bỏ gói mới. Disconnect hủy client để xóa outbox của phiên cũ, đồng thời xóa các queue và invalidate clock. SDK thực thi Message Expiry qua broker và không xuất trường expiry của PUBLISH trong event property phiên bản này. Transport kiểm thêm deadline clock, timestamp envelope và `expires_at` của lệnh hoặc GRANTED.

## 11. Wire Protocol

Hợp đồng dùng UTF-8, version 1, device ID, UUID phiên, timestamp UTC và schema riêng mỗi topic. Clock request là ngoại lệ trước khi có UTC. Lõi C++ dùng cJSON và sắp xếp key đệ quy, bỏ `signature` ở root trước khi ký. Lõi giới hạn 8.192 byte, 16 mức lồng nhau và hỗ trợ số nguyên biểu diễn chính xác như trong clock/policy hiện tại. Payload hoặc schema của các topic ngoài clock chưa được kiểm chứng đầy đủ. Mẫu dưới đây lấy trực tiếp từ `canonical()` và `signed()` của backend, key kiểm thử công khai `tcp-lock-public-test-vector`. Test C++ đã so sánh byte và HMAC với cả hai kết quả. [Wire backend](tcp-lock-Backend/app/mqtt/wire.py)

```text
{"connection_id":"01234567-89ab-4def-8123-456789abcdef","device_id":"ESP32-001","nested":{"active":true,"items":[null,false,3],"nhãn":"Cửa phòng thử"},"schema_version":1,"timestamp":"2026-12-07T05:00:00.123456+00:00"}
2a68a8abd29fb1840d08704c1477c29e95eda5ca1a83432f42af35500cb18678
```

## 12. Clock Synchronization

Backend gửi nonce, connection ID, UTC và HMAC, expiry 2 giây. Lõi C++ tiêu thụ một phản hồi đã xác minh trước biên 2 giây, cùng phiên và nonce. Nó đặt mốc UTC tại thời điểm nhận bằng UTC server cộng nửa RTT và giữ độ bất định tối thiểu bằng nửa RTT, cộng dung sai drift giả định 100 ppm. Lease host hiện 120 giây. Cần xác minh giả định drift, độ tin cậy của UTC server và sai số queue trên board trước khi dùng quyết định hạn. Reboot/disconnect xóa độ tin cậy. [Clock handler backend](tcp-lock-Backend/app/mqtt/bridge.py#L215)

## 13. TLS bootstrap và provisioning

Provisioning cục bộ tin cậy dự kiến cấp CA Lab, hostname broker khớp SAN, Wi-Fi, credential của ESP32, khóa HMAC và UTC đáng tin trước handshake. Đồng hồ MQTT chỉ xác minh sau TLS và SUBACK. Thiếu mốc UTC trước TLS thì dừng kết nối cho tới khi thiết lập lại. Dùng `esp_timer_get_time()` giữ khoảng thời gian, không dùng monotonic làm timestamp UTC trực tiếp. Broker M5.3 vẫn bind loopback và phép thử laptop dùng listener local hiện có. Kiểm chứng CA, hostname, hết hạn chứng chỉ và thời gian sau mất nguồn cần thực hiện trên board.

## 14. File thêm và sửa

Thêm project thử nghiệm và test trong [transport-probe](firmware/esp32-arduino/transport-probe), báo cáo này và mục M5.4 trong [README](README.md), [PROGRESS](docs/PROGRESS.md). Sketch, hợp đồng, policy engine, thông tin cấu hình Hardware Profile và các báo cáo trước giữ nguyên.

## 15. Host-side tests

31 kiểm tra pass bằng g++ 13.2.0, cJSON 1.7.19 trích từ image ESP-IDF và OpenSSL host, exit 0. Bao gồm UUID, ISO-8601 UTC và năm nhuận, cold boot, sai phiên/nonce/device ID, UTC ngoài phạm vi, monotonic lùi, phản hồi muộn hoặc trùng, hết lease, disconnect, replay sai phiên, payload quá lớn, ghép fragment, queue đầy và biên hết hạn của grant. Vector Python xác minh canonical JSON, Unicode tiếng Việt, nested fields, boolean, null và HMAC. Đường mbedTLS đã build/link trên Xtensa. MQTT callback, mbedTLS HMAC và TLS trên board cần kiểm thử runtime.

## 16. Build và memory usage

Compiler Xtensa đang cài kiểm tra cú pháp phần clock với `-std=c++17 -Wall -Wextra -Werror -fsyntax-only`, exit 0. Build ESP-IDF 5.5.2 dùng CMake 3.30.2, Ninja 1.11.1, Xtensa GCC 14.2.0 và cờ thực tế `-std=gnu++2b -Og -Wall -Wextra -Werror=all -fno-exceptions -fno-rtti`.

Lượt đầu thất bại vì vòng include giữa hai header MQTT. Sửa bằng cách nạp `mqtt_client.h` trước. Lượt sau compile được nhưng linker báo thiếu `__wrap_esp_log_write` và `__wrap_esp_log_writev`. Bật `CONFIG_DIAG_USE_EXTERNAL_LOG_WRAP=y` trong project và build lại thành công. [Thảo luận upstream](https://github.com/espressif/arduino-esp32/issues/11634)

| Build target ESP32 | Exit | Binary | IRAM tĩnh | DRAM tĩnh |
|---|---:|---:|---:|---:|
| M5.4A · Probe | 0 | 871.472 B | 99.147 B | 35.668 B |
| M5.4B · Probe link đủ module | 0 | 1.029.488 B | 99.147 B | 46.604 B |

Build M5.4B còn **19.088 B** trong phân vùng app mặc định 1 MiB. ELF và binary nằm trong `transport-probe/build/linux/`, được Git bỏ qua. Chưa đo heap, stack lúc TLS hoặc sau khi nhận payload lớn. Chưa build sketch đầy đủ vì thiếu phiên bản chính xác của các thư viện ngoại vi và cấu hình flash/PSRAM của TV3.

## 17. MQTT probe trên laptop

**PASS** · `python -B -m app.mqtt.hardware_probe` qua broker 18886 và FastAPI 18082. MQTT 5, hai credential hợp lệ, từ chối anonymous/sai mật khẩu, SUBACK/PUBACK deny theo topic, QoS 1, non-retained, expiry ≤ 2 giây, nonce/phiên và HMAC đều đạt. Registry và số mapping không đổi sau probe. Chưa chạy MQTT qua ESP32 hoặc TLS thật.

## 18. Regression

**44/44 ca duy nhất PASS.** M2 đạt 19 backend và 2 Chrome API, ba ca MQTT skip theo thiết kế lượt M2. M4 đạt lại 19 backend đã tính ở M2, đủ 3 tích hợp MQTT với 0 skip và 6 offline simulator. Frontend đạt lint, typecheck, Vitest 10 ca, build mock/API và 4 ca Chrome mock. Các script và lệnh npm thoát 0. Có cảnh báo Starlette/httpx và màu Playwright. 31 kiểm tra C++ không tính vào baseline. [Lệnh baseline](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression)

## 19. Phần chưa triển khai

Sketch vẫn tự mở khi AS608 match hoặc khi nhập PIN. Đây là blocker đối với BR-01–03, BR-11, BR-13–17, NFR-11 và nghiệm thu phân quyền/lockdown. Chưa nối path đó với policy server. Transport chuyển tiếp message có envelope và thời hạn hợp lệ. Lớp nghiệp vụ vẫn phải đối chiếu request ID với yêu cầu đang chờ, kiểm đủ payload theo topic và policy trước mọi grant hoặc thực thi command. Heartbeat thật, remote unlock, enrollment, lưu policy và đồng bộ sự kiện nằm ở các mốc tiếp theo. Egress phải độc lập với phần mềm. Lệnh servo và vị trí chốt là hai dữ liệu riêng theo BR-07.

## 20. Blocker cần TV1 và TV3 hỗ trợ

- **TV1** xác nhận trần packet/policy, hợp đồng trường application ACK và thời gian xử lý trên broker khi xác minh lease/expiry. Không lấy clock response làm dấu hiệu thiết bị online.
- **TV3** cung cấp FQBN, model module và flash/PSRAM, bộ phiên bản và nguồn thư viện, log build sketch hiện tại. Xác nhận cách provision UTC/CA an toàn và kiểm thử mất điện, egress, GPIO và trạng thái chốt.

## 21. Lệnh build và test lại

Chạy từ root trong PowerShell. Build image và dependency chỉ thực hiện sau phê duyệt tải. Container chỉ mount project firmware thử nghiệm.

```powershell
$probe = (Resolve-Path 'firmware/esp32-arduino/transport-probe').Path
$idfImage = 'espressif/idf@sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99'
docker pull $idfImage
New-Item -ItemType Directory -Force "$probe/build" | Out-Null
docker run --rm --pull never --mount "type=bind,source=$probe,target=/project" -w /project $idfImage bash -ec 'idf.py -B /project/build/idf -D SDKCONFIG=/project/build/sdkconfig.m54 -D IDF_TARGET=esp32 build size'
docker run --rm --pull never --network none --mount "type=bind,source=$probe,target=/project" $idfImage bash -ec 'cp /opt/esp/idf/components/json/cJSON/cJSON.c /opt/esp/idf/components/json/cJSON/cJSON.h /project/build/'
gcc -std=c99 -c "$probe/build/cJSON.c" -o "$probe/build/host_cjson.o"
g++ -std=c++17 -finput-charset=UTF-8 -Wall -Wextra -Werror -pedantic -I "$probe/main" -I "$probe/build" "$probe/main/iot_clock.cpp" "$probe/main/iot_wire.cpp" "$probe/tests/clock_test.cpp" "$probe/build/host_cjson.o" -lcrypto -o "$probe/build/clock_test.exe"
& "$probe/build/clock_test.exe"
```

Chạy probe Paho và hồi quy theo [M5.3](M5_3_HARDWARE_PROFILE_REPORT.md#16-chạy-lại-hardware-profile) và [M5.2](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression).

## 22. Điều kiện chuyển M5.5

Kiểm chứng build ESP32 với dependency lock, build các module transport, kiểm thử wire/clock/queue, rồi xác nhận Wi-Fi, TLS, MQTT 5 và handshake HMAC trên board với thông tin provisioning thật. Sau đó triển khai **M5.5 · Heartbeat & Telemetry** để đo online/stale, reed và trạng thái chốt từ board. Giữ phép thử telemetry độc lập với điều khiển cửa.
