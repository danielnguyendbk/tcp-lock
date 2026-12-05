# Tiến độ

- [x] Starter workspace và DOCX nghiệp vụ gốc
- [x] Kế hoạch, hợp đồng MQTT và giao diện tham chiếu
- [x] M1 frontend PWA với adapter mô phỏng
- [x] M2 backend, PostgreSQL, xác thực và quản lý cấu hình
- [x] M3 policy engine, quyền tạm thời, dual, phong tỏa và cảnh báo
- [x] M4 Python Simulator, MQTT, WebSocket và đồng bộ ngoại tuyến
- [ ] M5 tích hợp firmware ESP32 Arduino · Sketch phần cứng đã được tổ chức lại; còn thiếu tích hợp với backend/MQTT và nghiệm thu trên thiết bị.
- [ ] M6 cloud staging
- [ ] M7 nghiệm thu phần cứng thật

## M1 · 30/11/2026

- `tcp-lock-Frontend/` có ứng dụng React/TypeScript/Vite, lockfile, 16 route theo UI_SPEC, giao diện desktop/mobile tiếng Việt, Web App Manifest, icon và service worker.
- `src/types/` và `src/mocks/` cung cấp giao diện dịch vụ và dữ liệu trong bộ nhớ. UI có hồ sơ/vô hiệu hóa người dùng, liên kết ID vân tay sau ACK, quyền, lịch, quyền tạm thời, nhật ký có bộ lọc và reason code, cảnh báo và kiểm toán.
- Tổng quan hiển thị riêng cảm biến cửa, chốt, kết nối và bảo mật. Mở khóa có xác nhận, pending, ACK, lỗi, timeout và từ chối theo policy. Khi mất kết nối, giữ dữ liệu cũ và hủy lệnh đang chờ. Có tương tác mẫu cho dual approval, phong tỏa, cảnh báo mở cửa quá lâu và đăng ký thất bại.
- Đối chiếu với DOCX gốc và xem wireframe cục bộ cùng bốn ảnh trong gallery `references/ttlock/` để định hình bố cục. Theo chỉ dẫn workspace, giai đoạn backend chỉ dùng ID vân tay theo thiết bị, dù NFR-05 của DOCX có nhắc tới template tùy phần cứng. Xem [DECISIONS.md](DECISIONS.md) về ranh giới thời gian và lựa chọn frontend.
- Lượt kiểm tra UI đầu phát hiện lỗi quay về deep link sau khi vào phiên mẫu, trả focus khi đóng dialog và service worker chưa nhận quyền kiểm soát trang đầu tiên. Đã sửa và chạy lại.

## Kiểm chứng local

- **PASS** `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`.
- **PASS** `npm.cmd test` · 10 test adapter, gồm ACK, không phát lại sau ngắt mạng, timeout, policy, vân tay, biên thời gian, dual và cảnh báo cảm biến.
- **PASS** `npm.cmd run test:ui` · 4 test Chrome, gồm bàn phím/ACK desktop, timeout/lỗi/stale, hồ sơ/vân tay/log mobile, manifest và app shell tải lại ngoại tuyến.
- **PASS** `npm.cmd audit --audit-level moderate` · npm báo 0 lỗ hổng.
- **PASS** mở trực tiếp 15 route sau khi vào phiên mẫu. Chrome CDP trả về 0 lỗi installability trong profile tạm.
- **Đã xem** ảnh trang tổng quan Chrome ở 1440×960 và 390×844 trong `output/playwright/`. Preview local tại `http://127.0.0.1:5173/`.
- **Chưa chạy** cài PWA qua hộp thoại trên điện thoại thật, tích hợp FastAPI/PostgreSQL/MQTT, Python simulator, cloud, phần cứng và các phép đo NFR. Toàn bộ SC-01 đến SC-13 vẫn mang trạng thái NOT RUN cho nghiệm thu tích hợp trong [TEST_PLAN.md](TEST_PLAN.md).

## M2 · 30/11/2026

- `tcp-lock-Backend/` có FastAPI, mô hình SQLAlchemy, migration Alembic `0001`–`0002`, dependency lock, CLI tạo quản trị viên và API tests. Phiên lưu digest trong PostgreSQL, mật khẩu băm Argon2, cookie HttpOnly. API kiểm tra phiên cho các route quản trị.
- UC-01 lưu hồ sơ và vô hiệu hóa mềm. UC-04 lưu Allow/Deny và gỡ quyền. UC-05 hỗ trợ nhiều khung giờ, kiểm tra ngày và giờ kết thúc. UC-12 cung cấp nhật ký truy cập chỉ đọc, bộ lọc và phân trang. Thao tác quản trị ghi audit cùng transaction.
- `tcp-lock-Frontend/` dùng adapter REST khi chạy Vite mode API, cùng origin qua `/api`. UI đăng nhập, sửa cấu hình thật và xem log từ PostgreSQL. Dashboard báo chờ telemetry cho SIM-001 và vô hiệu hóa thao tác mở khóa. M1 vẫn dùng adapter mô phỏng.
- `tcp-lock-Infra/compose.yaml` chạy PostgreSQL chính (loopback 55432) và test (loopback 55434, tmpfs). Khởi động FastAPI ở 18080 vì cổng 8000 đã có tiến trình khác. Web M2 chạy ở `http://127.0.0.1:5174/`. `/api/health` trả HTTP 200 qua proxy frontend.
- Lần chạy Chrome đầu phát hiện bộ chọn test khớp cả hàng dữ liệu và option. Lần sau phát hiện kỳ vọng chữ thường lệch với mã đã chuẩn hóa chữ hoa. Đã sửa locator, chờ route trước khi thao tác và xác minh lại.

### Kiểm chứng

- **PASS** `docker compose … up -d --wait postgres postgres-test` · cả hai dịch vụ healthy, PostgreSQL 17.11.
- **PASS** `alembic upgrade head` và `alembic check` · schema đúng với model. Migration được áp dụng ở DB local và DB test.
- **PASS** `ruff check app alembic tests`, `pytest -q` · 7 API tests với PostgreSQL riêng. Starlette phát một cảnh báo deprecation cho `httpx` trong TestClient.
- **PASS** `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`, `npm.cmd run build:api`.
- **PASS** `npm.cmd test` (10/10 adapter M1), `npm.cmd run test:ui` (4/4 Chrome hồi quy), `npm.cmd run test:ui:api` (1/1 Chrome qua API và PostgreSQL thật). Luồng M2 kiểm tra login deep link, tạo hồ sơ, tải lại, cấp quyền, lịch, audit, log và logout.
- **PASS** kiểm tra trên app local M2 với tài khoản local và ảnh Chrome 1440×960, 390×844 trong `output/playwright/`. Bảng telemetry ban đầu hiện chưa có dữ liệu.
- **Chưa chạy** nghiệm thu quyết định truy cập M3 và luồng thiết bị M4–M7. Log truy cập dùng fixture trong DB test cho bài lọc, còn DB chính sẽ nhận sự kiện từ bước tích hợp thiết bị. SC-01 đến SC-13 giữ trạng thái NOT RUN ở mức tích hợp.

## M3 · 30/11/2026

- `tcp-lock-Backend/app/engines/policy.py` kiểm tra cửa sổ lịch, quyền tạm, deny ưu tiên và điều kiện chặn lệnh từ xa. Quyền thường cần lịch hiệu lực theo BR-03. Khung tuần dùng [bắt đầu, kết thúc) tại Asia/Ho_Chi_Minh. Quyền tạm dùng [bắt đầu, hết hạn] theo BR-04.
- `app/services/policy.py` và migration `0003` lưu phiên dual, cảnh báo, điểm rủi ro và sự kiện cảm biến trong PostgreSQL. Một ID yêu cầu có một bản ghi quyết định; phản hồi retry cấp quyền chỉ áp dụng trong hạn và phải qua kiểm tra policy hiện tại. Worker xử lý timeout dual và cửa mở lâu từ dữ liệu đã lưu.
- UI chế độ API hỗ trợ cấp/thu hồi quyền tạm, cấu hình NORMAL/ELEVATED/LOCKDOWN và dual, xem/xử lý cảnh báo cùng lý do, điểm và ID sự kiện nguồn. M4 sẽ kết nối sự kiện và lệnh qua MQTT. Dashboard local hiển thị SIM-001 đang chờ telemetry.
- Kiểm tra lint phát hiện thư mục build `dist-api` còn bị quét. Đã loại trừ thư mục sinh từ build trong cấu hình ESLint và chạy lại. Tham số và ranh giới nghiệp vụ lưu trong [DECISIONS.md](DECISIONS.md#m3).

### Kiểm chứng

- **PASS** `alembic upgrade head`, `alembic current` · DB local tại `0003 (head)`. `alembic check` không phát hiện thao tác nâng cấp mới.
- **PASS** Ruff và `pytest -q` · 19 test trên PostgreSQL test riêng, gồm 12 ca M3. Bao phủ biên lịch/quyền tạm, deny ưu tiên, retry đồng thời, thu hồi quyền giữa các lần retry, dual hai người, timeout và đổi policy, lockdown, risk có bằng chứng, cooldown và cửa mở quá lâu. Starlette TestClient phát một cảnh báo deprecation của `httpx`.
- **PASS** ESLint, typecheck qua build, `npm.cmd run build` và `npm.cmd run build:api`. `npm.cmd test` đạt 10/10, Chrome mô phỏng M1 đạt 4/4, Chrome API qua PostgreSQL test đạt 2/2, gồm xác nhận và lưu phong tỏa qua tải lại ở viewport mobile.
- **PASS** smoke test trên app local `http://127.0.0.1:5174/`, FastAPI 0.3.0. Đã kiểm tra trang Bảo mật, quyền tạm khi chưa có mapping và tải lại cảnh báo. Ảnh Chrome 1440×960, 390×844 ở `output/playwright/m3-security-*.png`.
- **Chưa chạy** nghiệm thu SC-01 đến SC-13 qua thiết bị. Fixture quét và tín hiệu cửa đi thẳng vào dịch vụ M3 trong test. Heartbeat, xử lý ACK, enrollment, offline queue, actuator, buzzer và đồng bộ policy qua MQTT thuộc M4 trở đi.

## M4 · 30/11/2026

- `tcp-lock-Backend/` có migration `0004`, cầu nối MQTT 5, lệnh có hạn/ID/ACK, enrollment theo thiết bị, heartbeat, xử lý online/offline, retry log và WebSocket. Snapshot giữ độc lập trạng thái cảm biến, chốt, kết nối và bảo mật.
- `tcp-lock-Simulator/` chạy thiết bị Python thật qua broker local. SQLite giữ policy có chữ ký, hàng đợi và ID lệnh đã xử lý. M4 dùng TTL cache 120 giây và yêu cầu đồng hồ đã được xác minh trong tiến trình. Các lệnh mở khóa từ xa dùng kết nối MQTT một lần, còn hạn và đúng phiên.
- `tcp-lock-Infra/` chạy Mosquitto 2.0.22 theo profile local/test. Hai broker dùng ACL theo ID thiết bị và credential riêng, bind loopback. Các giá trị phát sinh nằm trong `.env` local.
- Đã sửa startup script bị CRLF trên container Linux và bổ sung trạng thái cửa/chốt vào heartbeat để phục hồi khi bỏ lỡ báo cáo đầu phiên. Cấu hình ACL/password file được nạp từ tmpfs. Xem [MQTT_CONTRACT.md](MQTT_CONTRACT.md) và [DECISIONS.md](DECISIONS.md#m4).

### Kiểm chứng

- **PASS** `alembic upgrade head`, `alembic current` · PostgreSQL local ở `0004 (head)`. `alembic check` báo model/schema đồng nhất. `pip check` thành công.
- **PASS** Ruff và `test-m4.ps1` · 19 test hồi quy backend, 2 test tích hợp thật với Mosquitto/PostgreSQL/Python Simulator riêng, 6 test fail-secure của simulator. Kịch bản MQTT kiểm tra 13 SC, bao gồm ngắt kết nối, giữ queue qua khởi động lại, mất ACK và đồng bộ không trùng. Broker từ chối anonymous và publish sai ACL.
- **PASS** ESLint, typecheck, build demo/API, 10 test adapter, Chrome 4/4 demo và 2/2 API. Vite ghi một cảnh báo proxy WebSocket ECONNABORTED khi Chrome đóng kết nối trong test hồi quy. Các lượt kết nối và kịch bản Chrome vẫn đạt. Starlette TestClient còn cảnh báo deprecation của `httpx`.
- **PASS** app local `http://127.0.0.1:5174/`, FastAPI 0.4.0, SIM-001 qua Mosquitto. Chrome nhận invalidation và ACK, chốt tự khóa lại, cảm biến vẫn CLOSED và nút mở bị khóa khi browser ngoại tuyến. Đã xem desktop 1440×960 và mobile 390×844 trong `output/playwright/m4-*.png`.
- Mẫu loopback cuối ghi 0,071 s quét → quyết định, 0,454 s cảm biến → WS/API và 0,339 s nhấn gửi → ACK trên Chrome. [TEST_PLAN.md](TEST_PLAN.md) liệt kê kết quả từng SC ở mức Python. Arduino phần cứng, staging và phân bố độ trễ thuộc các mốc sau.

## Lịch sử M5 · ESP-IDF/Wokwi · 30/11/2026

> Lịch sử nhánh ESP-IDF/Wokwi, đã xóa khỏi repo ngày 06/12/2026 theo yêu cầu. Các kết quả bên dưới là ghi nhận lịch sử của nhánh mô phỏng, không xác nhận sketch Arduino hoặc phần cứng thật. Mã nguồn Wokwi và profile riêng không còn trong checkout hiện tại.

- Thêm firmware ESP32 ESP-IDF và sơ đồ Wokwi có nút nhấn mô phỏng slot vân tay, reed switch, servo và buzzer. Firmware kiểm tra chữ ký và phiên MQTT, xác minh UTC trước khi xét hạn, lưu policy và hàng đợi có giới hạn trong NVS. Trạng thái servo và cảm biến cửa được ghi nhận riêng.
- Profile Docker `wokwi` dùng PostgreSQL riêng trên `127.0.0.1:55436` và Mosquitto MQTT 5 trên `127.0.0.1:18886`, dùng credential, ACL và khóa HMAC riêng cho `SIM-WOKWI`. Dashboard chọn `DOOR-WOKWI` trên `127.0.0.1:5175`, proxy tới FastAPI `127.0.0.1:18082`. Firmware giao tiếp với broker local qua Wokwi Private IoT Gateway.

### Kiểm chứng

- **PASS** `tcp-lock-Firmware/build.ps1` với PlatformIO 6.1.18, ESP-IDF 5.5.3. Bản chạy chiếm 974.245 byte flash (46,5% phân vùng app) và 37.256 byte RAM tĩnh (11,4%). Đã kiểm tra ELF Xtensa và ba offset flash từ artifact. Thư viện đóng gói esptool được khóa phiên bản trong `requirements.lock` để build được với đường dẫn workspace có dấu cách.
- **PASS** C++17 `test/edge_test.cpp` trên host kiểm tra UTC, biên lịch, deny ưu tiên, khoảng sai số đồng hồ, tự khóa và debounce. `wokwi-cli lint diagram.json` thoát 0, với một thông báo về mã board ESP32 DevKitC.
- **PASS** `python -m app.mqtt.wokwi_probe` qua broker Wokwi local. Probe Python kiểm tra nonce và chữ ký thời gian, gửi heartbeat rồi xác minh policy có chữ ký từ backend. Ruff, 19 test backend, 2 test tích hợp Mosquitto/PostgreSQL và 6 test Python Simulator đều đạt khi chạy lại M4.
- **PASS** Chạy lại `tcp-lock-Infra/scripts/test-m4.ps1` sau khi thêm hồi quy M5. Ruff đạt, 19 test backend, 3 test tích hợp MQTT/PostgreSQL và 6 test Python Simulator đều đạt. Ca mới xác minh challenge trước heartbeat, phản hồi ký khớp nonce/phiên có hạn tối đa 2 giây, không cập nhật trạng thái cửa. Broker test từ chối ghi challenge của thiết bị khác và ghi vào topic phản hồi. Starlette TestClient vẫn báo một cảnh báo deprecation của `httpx`.
- **PASS** ESLint, TypeScript và build API. Chrome viewport 390×844 đăng nhập từ dashboard riêng, nhận `SIM-WOKWI` ngoại tuyến, thấy dữ liệu cũ và nút mở khóa bị vô hiệu hóa, rồi đăng xuất. Ảnh ở `output/playwright/m5-dashboard.png`.
- **Chưa chạy** `wokwi-cli . --scenario wokwi/boot-gpio.yaml`. Bộ duyệt tự động chặn việc thực thi vì Wokwi CI có thể gửi firmware, ELF và cấu hình dự án ra dịch vụ bên thứ ba. Máy chưa cấu hình token Wokwi CI hoặc Private IoT Gateway. Nghiệm thu Wokwi chưa hoàn tất trước khi nhánh bị loại khỏi phạm vi.

## M5 · Tích hợp ESP32 Arduino · đang chờ

- Sketch chính nằm tại [`firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino`](../firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino). Sketch có cảm biến AS608, keypad, LCD, reed switch, servo và buzzer; hiện xử lý cục bộ, chưa có MQTT/API, policy từ backend hay log tập trung.
- Chưa chạy build Arduino trong môi trường này. Chưa nghiệm thu enrollment và xác thực với cảm biến thật, hành vi servo/chốt, cảm biến cửa, mất điện/mạng, egress hoặc bất kỳ SC nào trên thiết bị thật.
- Các kết quả SC-01–SC-13 trong [TEST_PLAN.md](TEST_PLAN.md) chỉ áp dụng cho Python Simulator/backend local. Tích hợp và nghiệm thu Arduino là công việc còn lại, không được tính là PASS.

## Kiểm chứng bổ sung trên Chrome · 30/11/2026

> Các ảnh và kết quả dashboard `SIM-WOKWI` bên dưới là ghi nhận lịch sử của nhánh đã xóa, không phải kiểm thử firmware Arduino.

- **PASS** Chrome mở cửa sổ thật trên dashboard chính, viewport 1280×800. Đăng nhập, xác nhận mở khóa `SIM-001`, nhận MQTT ACK và thấy chốt mở. Kiểm tra chốt tự khóa lại và cảm biến cửa vẫn `CLOSED`. Ảnh `output/playwright/chrome-m4-unlock-ack.png`.
- **PASS** Chrome với viewport mobile 390×844 trên dashboard Wokwi. Cửa `SIM-WOKWI` hiển thị ngoại tuyến, gắn nhãn dữ liệu cũ và vô hiệu hóa mở khóa từ xa. Ảnh `output/playwright/chrome-m5-offline-mobile.png`.
