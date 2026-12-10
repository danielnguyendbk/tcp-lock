# TCP Lock

TCP Lock là đồ án kiểm soát cửa bằng vân tay. Web và FastAPI quản lý chính sách, lịch và audit. ESP32 tích hợp kết nối backend qua MQTT 5/TLS, còn Python Simulator phục vụ hồi quy trên laptop. [Bàn giao TV2 và hướng dẫn dựng lại](TV2_FINAL_HANDOVER.md) · [Tiến độ](docs/PROGRESS.md)

## Chạy chế độ API trên Windows

Làm theo hướng dẫn khởi tạo PostgreSQL, migration và tài khoản trong [Backend README](tcp-lock-Backend/README.md). Sau khi FastAPI chạy ở cổng 18080, mở terminal thứ hai.

```powershell
cd tcp-lock-Frontend
npm.cmd ci
npm.cmd run dev:api -- --port 5174
```

Mở [http://127.0.0.1:5174](http://127.0.0.1:5174/) và đăng nhập bằng tài khoản quản trị đã tạo. Chế độ này lưu người dùng, quyền, lịch, chính sách và kiểm toán vào PostgreSQL. Mở **Bảo mật** để đổi chế độ hoặc bật xác nhận hai người. **Quyền tạm thời** yêu cầu người dùng có ID vân tay liên kết với thiết bị. Khi chạy [Python Simulator](tcp-lock-Simulator/README.md), dashboard hiển thị heartbeat, cảm biến, chốt và ACK qua MQTT. Mở **Vân tay** để gán ID vị trí mẫu, sau đó thử quét từ console simulator.

Xem các lệnh cho từng terminal và kết quả smoke test local trong [báo cáo M5.1](M5_1_SETUP_REPORT.md#6-hướng-dẫn-khởi-động-lại).

Để chạy hồi quy trên PostgreSQL và Mosquitto test riêng, xem [báo cáo M5.2](M5_2_BASELINE_TEST_REPORT.md#7-lệnh-chạy-lại-toàn-bộ-regression). Baseline đạt 44 ca, gồm 3 ca MQTT trên SIM-TEST.

## Hardware Profile trên Windows

Ở mốc M5.3, profile `hardware` dùng PostgreSQL riêng ở 55436, Mosquitto ở 18886, FastAPI ở 18082 và Vite API mode ở 5175 trên `127.0.0.1`. Mốc này kiểm registry, ACL, clock HMAC và 44 ca hồi quy trên laptop. Trạng thái kết nối ESP32 thật được cập nhật ở M5.9 bên dưới. [Hướng dẫn chạy và kết quả M5.3](M5_3_HARDWARE_PROFILE_REPORT.md#16-chạy-lại-hardware-profile)

## Firmware ESP32 Arduino

Sketch gốc TV3 ở `firmware/esp32-arduino/IoT_ESP32/`. App IoT ở `firmware/esp32-arduino/integrated/`, dùng chung transport với `transport-probe/`. Xem sơ đồ chân và thư viện ở [firmware README](firmware/esp32-arduino/README.md) và đối chiếu hành vi ở [báo cáo TV3-first](TV3_FIRMWARE_COMPATIBILITY_REPORT.md).

M5.4 bổ sung project thử nghiệm IoT Transport cho ESP32 tại `firmware/esp32-arduino/transport-probe`. Hướng dẫn dùng toolchain Docker, kết quả build và kiểm thử host nằm trong [báo cáo M5.4](M5_4_IOT_TRANSPORT_REPORT.md). Nghiệm thu trên board vẫn chờ kiểm thử.

M5.5A bổ sung runtime USB provisioning, module heartbeat/door-state và broker TLS riêng trên loopback. Build Xtensa, probe Paho TLS, 31 kiểm tra C++ cũ, 25 kiểm tra mới và 44 ca hồi quy đều đạt. Kiểm thử Wi-Fi, clock và telemetry trên board thuộc M5.5B. [Báo cáo M5.5A và lệnh chạy](M5_5A_TELEMETRY_PREPARATION_REPORT.md)

M5.5B.1 xác minh ESP32-D0WD-V3 revision v3.1 và flash 4 MiB qua COM3. PSRAM chưa xác minh. [Báo cáo xác minh USB](M5_5B_1_HARDWARE_VERIFICATION_REPORT.md)

M5.5B–M5.8 có ứng viên firmware trong [`firmware/esp32-arduino/integrated`](firmware/esp32-arduino/integrated) dùng ESP-IDF 5.5.2 và Arduino ESP32 3.3.5. Lệnh build và ma trận M5.9 nằm trong [báo cáo firmware tích hợp](M5_5B_TO_M5_8_INTEGRATED_FIRMWARE_REPORT.md).

M5 Backup & Enrollment đã đọc hai bản flash gốc 4 MiB trùng SHA-256. Enrollment có 5 giây để tiếp nhận và mặc định 60 giây tính từ lúc tạo để hoàn tất. Có thể đặt `TCP_LOCK_ENROLLMENT_SECONDS` từ 10 đến 120 trong môi trường tiến trình backend. [Báo cáo backup](M5_FIRMWARE_BACKUP_REPORT.md) · [Báo cáo Enrollment](M5_ENROLLMENT_INTEGRATION_REPORT.md) · [API Enrollment](docs/API_ENROLLMENT.md)

M5 Final chuyển ba vùng NVS mới vào phần đầu `app1` gốc, giữ NVS, OTA metadata, SPIFFS và coredump gốc ngoài dải ghi dự kiến. Có verifier dry-run, provisioning RAM hoặc bền vững và thiết kế UTC/TLS Lab cần phê duyệt trước khi bật. [Báo cáo Final](M5_FINAL_INTEGRATION_REPORT.md) · [Quy trình nạp và nghiệm thu](docs/PREFLASH_M5_9.md)

**M5.9 PARTIAL.** Board thật qua Wi-Fi 2,4 GHz, UTC/TLS/MQTT, heartbeat và policy. Đã kiểm Exit/reed/servo/buzzer, enrollment AS608 và SC-01 bằng slot 65 ở `NORMAL`. ESP32 giữ app M5.9. Ứng viên TV3-first đã build và qua 129 kiểm tra C++ host, chưa nạp lên board. [Nghiệm thu M5.9](M5_9_HARDWARE_INTEGRATION_REPORT.md) · [Đối chiếu TV3 và artifact](TV3_FIRMWARE_COMPATIBILITY_REPORT.md)

## Chạy M1 trên Windows

Đã kiểm tra trên Node.js 22.20.0 và npm. Kiểm thử giao diện tự động dùng Google Chrome.

```powershell
cd tcp-lock-Frontend
npm.cmd ci
npm.cmd run build
npm.cmd run preview -- --port 5173
```

Mở [http://127.0.0.1:5173](http://127.0.0.1:5173/) và chọn **Vào với vai trò quản trị viên mẫu**. Mở **Bộ mô phỏng** để đổi phản hồi ACK, ngắt thiết bị, đổi trạng thái cửa hoặc quét vân tay mẫu. Trong bản build, trình duyệt hỗ trợ PWA có thể hiện nút cài đặt sau khi tải trang. Dữ liệu mẫu được khởi tạo lại khi tải lại ứng dụng.

Dùng `npm.cmd run dev` khi phát triển. Lệnh kiểm tra và kết quả theo milestone nằm trong [docs/PROGRESS.md](docs/PROGRESS.md).

## Cấu trúc

- `tcp-lock-Frontend/` chứa React, TypeScript, Vite, adapter mô phỏng và adapter API.
- `tcp-lock-Backend/` chứa FastAPI, SQLAlchemy, migration Alembic và API tests với PostgreSQL.
- `tcp-lock-Simulator/` chứa thiết bị ảo Python qua MQTT, cache và hàng đợi SQLite.
- `firmware/esp32-arduino/` chứa sketch Arduino dùng cho phần cứng chính và hướng dẫn đấu nối.
- `tcp-lock-Infra/` chứa Docker Compose cho PostgreSQL và Mosquitto, với môi trường test riêng.
- `docs/` chứa đặc tả nghiệp vụ gốc, kế hoạch, hợp đồng MQTT và tiêu chí nghiệm thu.
- `.claude/`, `AGENTS.md` và `CLAUDE.md` chứa hướng dẫn phát triển. `certs/` dành cho chứng chỉ local.

Mốc nghiệp vụ đối chiếu theo [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx). Thiết kế TCP Lock dùng thương hiệu riêng và tham khảo bố cục tại [docs/references/ttlock/](docs/references/ttlock/README.md).
