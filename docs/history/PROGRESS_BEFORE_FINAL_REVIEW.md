# Chuyển đổi nghiệp vụ ngày 17/12/2026

Nguồn DOCX tên v1.2 có nội dung phiên bản 1.4. Người dùng xác nhận áp dụng PIN và dữ liệu gốc trên thiết bị không TTL/NTP. Hash DOCX đã đối chiếu với bản gửi ngoài repo và giữ nguyên. Các thay đổi có sẵn của người dùng được giữ trong workspace.

Đã nối UI → API có expected_revision → MQTT → simulator/firmware cục bộ → snapshot/receipt → UI. Frontend mặc định API, demo tách mode. Production backend bỏ route ghi quyền/lịch cũ, không cấp GRANTED cho yêu cầu quét tại cửa. PostgreSQL thêm migration 0010, snapshot thiết bị và edge_events. NVS/SQLite giữ user, mapping, PIN verifier, mode/config, revision, cooldown và journal vòng. Đã có setup hai PIN, menu Admin, user Active/Disabled, enroll/delete, dual, risk, Exit, cấu hình và ghép nối tùy chọn.

## Kiểm tra đã chạy

| Lệnh/nhóm | Kết quả quan sát |
| --- | --- |
| ruff check app/alembic/tests/simulator và script test-local.py | PASS |
| git diff --check | PASS |
| npm run lint, typecheck, test | PASS, 11 unit |
| npm run build và build:api | PASS, PWA asset build |
| npm run test:ui | PASS 5 ca Chrome demo/mobile/PWA |
| npm run test:ui:api trên HTTPS, PostgreSQL, Mosquitto TLS và simulator | PASS 3 ca gồm đổi PIN |
| pytest backend + MQTT thực | PASS 32 ca trong 69,40 giây, gồm 23 hồi quy backend và 9 MQTT |
| pytest backend worker MQTT tắt | PASS 23 ca, 9 deselected |
| pytest test_local_first.py qua MQTT TLS | PASS 1 ca tích hợp, có đổi PIN cũ/mới/Admin và kiểm bí mật |
| pytest simulator | PASS 14 ca, bao gồm 6 ca nghiệp vụ mới và 8 ca hồi quy |
| idf.py build trên ESP-IDF 5.5/Arduino component | PASS, app 0x105a00 byte trong partition 0x140000, còn 18% |

Một ca risk hồi quy có truy vấn HIGH thiếu ORDER BY đã trả bản ghi điểm 8 thay vì bản ghi đầu tiên điểm 6. Đã sửa test chọn theo thời gian/id và chạy lại. Script test-local.py mặc định chạy backend với worker MQTT tắt rồi các ca MQTT với worker bật. ESLint đã loại build output dist-demo khỏi đầu vào lint.

Có cảnh báo deprecation Starlette/httpx trong environment khóa phiên bản hiện tại. Không thay dependency trong lượt này.

## Artifact và giới hạn bằng chứng

Firmware build bằng image có ID sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99, container không có mạng, dùng bản sao nguồn trong /tmp/tcp-lock-release14.qeipbr. Artifact cuối ở firmware/esp32-arduino/integrated/build/local-first-verified, kèm build.log, ARTIFACT_SHA256SUMS và SOURCE_SHA256SUMS. SHA-256 binary là 7a4e0ed1e1573649b37d487a0cca5b1be010455898aeb81389b01ed5513b065b. Đây là thư mục build bị gitignore.

Chưa nạp firmware mới lên ESP32. Kết quả board M5.9 trước đây không dùng để tuyên bố phiên bản này đạt SC mới. AS608 thật, LCD/keypad, lỗi NVS, ngắt nguồn giữa Store/commit, đo latency, offline liên tục ít nhất 24 giờ và cơ cấu egress vẫn cần nghiệm thu. Unit test tiến đồng hồ 31 ngày kiểm logic không TTL, chưa thay cho phép đo 24 giờ thật.

Chọn giới hạn demo firmware 16 user, 24 mapping và 16 event; simulator 500 event. Rule risk chọn cửa sổ 60 giây, điểm MEDIUM 3/HIGH 8 và trọng số công bố tại BUSINESS_RULES.md vì DOCX không quy định con số. Menu hết sau 30 giây. Format dữ liệu khóa trước đây giữ nguyên, không tự chuyển thành quyền trong namespace edge14 mới. Khóa cần khởi tạo tại chỗ, các template có sẵn cần đối soát/enroll lại hoặc xóa slot mồ côi bằng menu.

Bảng SC-01–32 và những ca còn cần board ở TEST_PLAN.md. Các tài liệu nghiệp vụ/kiến trúc/MQTT/UI/API enrollment đã được cập nhật theo nguồn mới.

## Nhật ký milestone trước lần chuyển đổi

# Tiến độ

- [x] Starter workspace và DOCX nghiệp vụ gốc
- [x] Kế hoạch, hợp đồng MQTT và giao diện tham chiếu
- [x] M1 frontend PWA với adapter mô phỏng
- [x] M2 backend, PostgreSQL, xác thực và quản lý cấu hình
- [x] M3 policy engine, quyền tạm thời, dual, phong tỏa và cảnh báo
- [x] M4 Python Simulator, MQTT, WebSocket và đồng bộ ngoại tuyến
- [ ] M5 tích hợp firmware ESP32 · Ứng dụng integrated đã kết nối và có kiểm tra M5.9 một phần; nghiệp vụ D31 vừa đổi các ngưỡng lockout/cảnh báo nên cần regression và nghiệm thu lại.
- [ ] M6 cloud staging
- [ ] M7 nghiệm thu phần cứng thật

## Bàn phím · 17/12/2026

- Firmware tích hợp hỗ trợ A/B khởi tạo thao tác từ bàn phím sau khi xác thực mã quản trị, C đổi mã và D duyệt danh sách ID đã lưu. Web quản lý mẫu theo ID, đổi mã bàn phím và gán người dùng sau khi mẫu được xác nhận. Migration 0009 lưu ID chưa gán tên và thời điểm đồng bộ danh sách.
- Sketch Arduino độc lập dùng phím A/B để quản lý mẫu trực tiếp và phím C để quản lý mã của menu. Phím D duyệt dải mẫu 1–20. [Hai chế độ bàn phím](../firmware/esp32-arduino/README.md#bàn-phím-44)
- Build ESP-IDF bằng Docker thành công. Bộ C++ host qua 82 phép kiểm tra. Backend qua 31 ca PostgreSQL/Mosquitto, gồm nhập ID tại cửa, đăng ký từ web, gán tên sau, hủy và xóa mẫu. Frontend qua lint, build và 11 ca Vitest.
- Hardware Lab đã cập nhật tới migration 0009. ESP32-001 đã nạp `tcp-lock-tv3-inventory` qua USB và esptool xác minh digest. Website cổng 5175 nhận ACK cấu hình và sáu ID có trong AS608, trong đó ID 1 đã có mẫu và chờ gán tên. Các lần bấm phím và lấy mẫu mới trên phần cứng cần người thử tại thiết bị.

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

## M5 · Tích hợp ESP32 · lịch sử trước kết nối Wi-Fi

Các dòng trạng thái cũ bên dưới là ảnh chụp trước nhánh tích hợp Wi-Fi/MQTT. Trạng thái mới và chuẩn nghiệp vụ hiện hành nằm ở [Nghiệp vụ hiện hành](#nghiệp-vụ-hiện-hành--13122026).

- Sketch chính nằm tại [`firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino`](../firmware/esp32-arduino/IoT_ESP32/IoT_ESP32.ino). Sketch có cảm biến AS608, keypad, LCD, reed switch, servo và buzzer; hiện xử lý cục bộ, chưa có MQTT/API, policy từ backend hay log tập trung.
- Chưa chạy build Arduino trong môi trường này. Chưa nghiệm thu enrollment và xác thực với cảm biến thật, hành vi servo/chốt, cảm biến cửa, mất điện/mạng, egress hoặc bất kỳ SC nào trên thiết bị thật.
- Các kết quả SC-01–SC-13 trong [TEST_PLAN.md](TEST_PLAN.md) chỉ áp dụng cho Python Simulator/backend local. Tích hợp và nghiệm thu Arduino là công việc còn lại, không được tính là PASS.

### M5.1 · Dựng local và smoke test Python Simulator · 06/12/2026

- **PASS** PostgreSQL 17.12 với Alembic `0004`, Mosquitto 2.0.22, FastAPI và frontend API mode chạy trên loopback. Chrome đăng nhập, tải snapshot và nhận WebSocket.
- **PASS** SIM-001 gửi heartbeat và ACK policy. Luồng enroll giả lập, Allow/lịch, GRANTED, log PostgreSQL, auto-lock, cửa OPEN/CLOSED và reconnect đã được kiểm tra.
- Regression M2/M4 đầy đủ thuộc M5.2. Xem [báo cáo M5.1](../M5_1_SETUP_REPORT.md) để khởi động lại và đối chiếu bằng chứng.

### M5.2 · Hồi quy baseline · 06/12/2026

- **PASS** 44 ca duy nhất tại `ceb32a7`, gồm 19 backend API/policy, 3 MQTT tích hợp, 6 offline simulator, 10 Vitest và 6 Chrome. Ba ca MQTT chạy đủ trên SIM-TEST với Mosquitto test ở 18885 và PostgreSQL test ở 55434.
- **PASS** Ruff, ESLint, TypeScript, build mock/API và kiểm tra Alembic `0004 (head)`. 13 SC đạt trong phạm vi Python Simulator và ứng dụng local.
- [Báo cáo M5.2](../M5_2_BASELINE_TEST_REPORT.md) ghi lệnh tái hiện và các khoảng trống cần test thêm, gồm session cũ, ACK trùng/muộn và lệnh chờ qua reconnect. Hardware Profile là phạm vi M5.3.

### M5.3 · Hardware Integration Profile · 06/12/2026

- **PASS trên laptop** · Project Compose riêng `tcp-lock-hardware` dùng PostgreSQL 55436 và Mosquitto 18886 trên loopback. Registry `DOOR-HW-001` / `ESP32-001` có mode `NORMAL`, chưa có mapping hay telemetry. Chrome qua Vite 5175 và FastAPI 18082 hiển thị **Chưa nhận telemetry** và vô hiệu hóa nút mở khóa từ xa.
- **PASS** · Probe laptop xác minh MQTT 5, xác thực hai credential, từ chối anonymous/sai mật khẩu và publish/subscribe ngoài phạm vi, tắt retain, xác minh nonce/phiên và HMAC của clock response. Trạng thái ESP32 giữ nguyên sau probe.
- **PASS** · 44 ca hồi quy duy nhất, gồm cả 3 ca MQTT M4. Build Arduino và nghiệm thu trên ESP32 thật là **NOT RUN**. [Báo cáo, lệnh chạy và đề xuất M5.4](../M5_3_HARDWARE_PROFILE_REPORT.md)

### M5.4 · IoT Transport · 07/12/2026

- **PASS build/link** · Probe M5.4A và các module M5.4B build được trên ESP-IDF 5.5.2 và Arduino ESP32 3.3.5 đã khóa version. Binary M5.4B còn 19.088 B trong phân vùng app mặc định 1 MiB. Sketch của TV3 giữ nguyên.
- **PASS** · 31 kiểm tra C++ trên Windows, gồm clock, UUID, UTC, ghép fragment, queue, hạn phản hồi và đối chiếu canonical JSON/HMAC với backend. Probe Paho qua Hardware Profile và 44/44 ca baseline đạt.
- **NOT RUN** · Nghiệm thu Wi-Fi, MQTT/TLS và clock với ESP32 thật. [Chi tiết build và trạng thái từng phần](../M5_4_IOT_TRANSPORT_REPORT.md)

### M5.5A · Runtime Transport & Telemetry Preparation · 08/12/2026

- **PASS build/link** · Runtime USB và module telemetry dùng ESP-IDF 5.5.2, Arduino ESP32 3.3.5. Binary 979.536 B, còn 69.040 B trong app 1 MiB, IRAM 94.067 B và DRAM tĩnh 46.576 B.
- **PASS** · 31 ca C++ cũ, 25 ca mới và 44/44 hồi quy. TLS loopback đạt cả kết nối hợp lệ và bốn điều kiện từ chối. Probe xác minh ACL, QoS 1, Message Expiry và clock HMAC từ backend. Registry hardware giữ nguyên.
- **NOT RUN** · Wi-Fi/TLS và heartbeat/telemetry trên ESP32 thật, ghép driver TV3 và đo heap runtime. Chờ phê duyệt LAN trước M5.5B. [Báo cáo M5.5A](../M5_5A_TELEMETRY_PREPARATION_REPORT.md)

### M5.5B.1 · Physical Hardware Verification · 10/12/2026

- **PASS USB** · Windows nhận CH340 ở COM3. Esptool 4.5.1 nhận ESP32-D0WD-V3 revision v3.1, JEDEC `68:4016` và SPI flash 4 MiB. Đối chiếu sơ đồ GPIO TV3 khớp sketch.
- **PASS đọc cấu hình** · Hai thanh ghi eFuse cho thấy Flash Encryption và Secure Boot tắt, UART download khả dụng. PSRAM, nguồn và ngoại vi chưa xác minh trực tiếp trong phép thử USB.
- **NOT RUN** · Người dùng đính chính khi thử COM3 chỉ rút VIN và vẫn nối ngoại vi. Phê duyệt sao lưu có điều kiện cách ly board. [Báo cáo M5.5B.1](../M5_5B_1_HARDWARE_VERIFICATION_REPORT.md)

### M5.5B–M5.8 · Ứng viên firmware tích hợp · 10/12/2026

- **IMPLEMENTED** · Tích hợp driver/FSM GPIO của TV3 với MQTT, clock HMAC, telemetry, quyết định truy cập online, remote unlock, policy cache ký số và đồng bộ nhật ký. Giữ sketch TV3 làm baseline.
- **BUILD PASS / HOST TEST PASS** · Docker Xtensa với ESP-IDF 5.5.2 và Arduino ESP32 3.3.5, binary ứng dụng 1.051.536 byte, partition còn 47% theo log build. 44 ca hồi quy, 56 kiểm tra C++ cũ và 38 kiểm tra C++ mới đạt.
- **BLOCKED** · Sao lưu chờ cách ly ngoại vi, layout gốc chưa đọc. Enrollment trả lỗi an toàn vì backend áp hạn khoảng 5 giây cho toàn bộ hai lần lấy mẫu. Provisioning và UTC khi chuyển sang VIN cần xác minh cùng TV3.
- **NOT RUN** · M5.9 trên board, Wi-Fi/TLS qua LAN và đo heap/stack, điện áp, cơ cấu chốt vật lý. [Báo cáo tích hợp, quy trình build và tiêu chí nghiệm thu](../M5_5B_TO_M5_8_INTEGRATED_FIRMWARE_REPORT.md)

### M5 · Backup và Enrollment · 10/12/2026

- **BACKUP PASS** · Hai lượt đọc flash gốc 4 MiB cho cùng SHA-256, lưu trong AppData Local có ACL giới hạn. Phân vùng NVS ứng viên nằm trong vùng SPIFFS gốc, cần chốt phương án bảo toàn dữ liệu trước khi flash. [Báo cáo backup](../M5_FIRMWARE_BACKUP_REPORT.md)
- **IMPLEMENTED / HOST TEST PASS** · Tách hạn ENROLL, giữ Remote Unlock 5 giây. Có migration 0005, ledger NVS, kết quả đồng bộ qua phiên mới, slot dự trữ/cách ly và UI theo trạng thái backend. C++ đạt 94 kiểm tra baseline và 14 kiểm tra mới. [Báo cáo Enrollment](../M5_ENROLLMENT_INTEGRATION_REPORT.md)
- **BUILD PASS / REGRESSION PASS** · BIN Enrollment 1.058.528 byte, còn 46% phân vùng app. Đạt 44 ca hồi quy, 2 ca MQTT/Simulator mới và 1 ca hiển thị trạng thái UI mới. Artifact và hash trong báo cáo Enrollment.
- **NOT RUN** · Enrollment với AS608 thật, nghiệm thu UART/ReadIndexTable, LAN/TLS và cấp nguồn VIN độc lập.

### M5 · Chốt tích hợp trước flash · 10/12/2026

- **VERIFIED** · Hai backup 4 MiB trùng SHA-256. Factory và ba partition NVS dùng dải app0 và đầu app1 gốc. Kiểm thử regression, bộ C++ và artifact cuối ghi trong báo cáo.
- **NOT RUN** · Chưa erase/nạp. Bootstrap Lab, credential bền vững thật và mạng chờ phê duyệt. Nghiệm thu trên board thuộc M5.9. [Báo cáo Final](../M5_FINAL_INTEGRATION_REPORT.md) · [Runbook M5.9](PREFLASH_M5_9.md)

### M5.9 · Triển khai trên ESP32 · 10/12/2026

- **PASS pre-flash offline** · Verifier xác minh hai backup, SHA-256, flash settings và layout. Kiểm thêm partition binary và phạm vi sector của từng file.
- **PASS** · Đã erase dải duyệt và nạp firmware. Sau phiên Copilot, `verify_flash` xác nhận ESP32 đang chạy artifact chẩn đoán khác bản final ban đầu. Provisioning lưu và phục hồi qua USB đạt.
- **BLOCKED Wi-Fi** · Board báo `NO_AP_FOUND` trước DHCP; laptop đang nối 5 GHz, chưa thấy cùng mạng Lab trên 2,4 GHz. Dashboard chưa có heartbeat thật. Ngoại vi, nghiệp vụ và latency trên ESP32 **NOT RUN**. [Báo cáo M5.9](../M5_9_HARDWARE_INTEGRATION_REPORT.md)
- **PASS transport USB-only** · Cấu hình Wi-Fi Lab 2,4 GHz và khôi phục qua reset. Sau bản sửa buffer MQTT nạp app-only, DHCP và kết nối giữa hai băng tần đạt, ESP32 vượt UTC/TLS/MQTT/clock. Heartbeat và Policy Sync chờ kiểm reed thật ở vị trí đóng.
- **PASS cold boot qua adapter và Dashboard ONLINE** · Sau khi đấu theo TV3 và rút USB, board thật gửi heartbeat, áp dụng policy version 9, báo health cảm biến/PWM tốt và reed CLOSED. Người dùng quan sát LCD TCP Lock, servo quay khi bấm Exit. Kiểm chức năng đầy đủ đang tiếp tục.
- **PASS UC-07, UC-08, UC-09 và SC-05** · Trên mô hình thật, servo giữ mở trong lúc reed OPEN, buzzer cảnh báo khi giữ cửa mở. Sau khi nam châm trở lại, servo quay về và buzzer tắt; backend ghi và giải quyết DOOR_LEFT_OPEN.
- **PASS đăng ký vân tay trên AS608** · Backend Lab giảm độ trễ kết nối MQTT/TLS tới broker cục bộ qua IPv4. ESP32 ACK lệnh thử slot 2 và trả `SLOT_OCCUPIED`; slot 64 hoàn tất đăng ký và tạo mapping cho tài khoản thử. Slot 1 từ lần hết hạn ACK vẫn dự trữ. Hai ca hồi quy enrollment trên broker và DB kiểm thử đạt. [Báo cáo M5.9](../M5_9_HARDWARE_INTEGRATION_REPORT.md)
- **PASS nhận diện slot 65 và các nhánh từ chối trên board thật** · Cùng tài khoản thử ghi `NO_PERMISSION` trước khi cấp quyền, `OUTSIDE_SCHEDULE` khi thiếu lịch và `SECOND_APPROVER_REQUIRED` khi đã có lịch trong mode `ELEVATED`. Cùng một người quét lặp vẫn cần người thứ hai và phiên chờ hết hạn đúng cửa sổ. [Ma trận nghiệm thu](../M5_9_HARDWARE_INTEGRATION_REPORT.md#ma-trận-nghiệm-thu-trên-thiết-bị)
- **PASS SC-01 trên app M5.9 · Review TV3-first** · Slot 65 qua `NORMAL` với lịch hiệu lực, MQTT trả GRANTED, servo mở/tự khóa và Chrome hiện bản ghi cho phép. Lab khôi phục `ELEVATED`. Ứng viên `tcp-lock-tv3-compat` đưa lại LCD hai dòng, nhịp còi TV3 và chờ nhấc ngón ổn định. Build đã kiểm hash và phân vùng, 129/129 kiểm thử C++ host đạt. ESP32 tiếp tục chạy app M5.9. Mở từ xa và offline/re-sync vẫn chưa nghiệm thu. [Đối chiếu TV3](../TV3_FIRMWARE_COMPATIBILITY_REPORT.md)
- **Bàn giao TV2 · M5.9 PARTIAL** · Chốt code map, hai hash app, setup Hardware Lab, quy trình build/flash/rollback, ranh giới kiểm thử và các phần việc TV1/TV3. Source trên nhánh feature chứa ứng viên TV3 chưa flash. [Bàn giao](../TV2_FINAL_HANDOVER.md)

## Kiểm chứng bổ sung trên Chrome · 30/11/2026

> Các ảnh và kết quả dashboard `SIM-WOKWI` bên dưới là ghi nhận lịch sử của nhánh đã xóa, không phải kiểm thử firmware Arduino.

- **PASS** Chrome mở cửa sổ thật trên dashboard chính, viewport 1280×800. Đăng nhập, xác nhận mở khóa `SIM-001`, nhận MQTT ACK và thấy chốt mở. Kiểm tra chốt tự khóa lại và cảm biến cửa vẫn `CLOSED`. Ảnh `output/playwright/chrome-m4-unlock-ack.png`.
- **PASS** Chrome với viewport mobile 390×844 trên dashboard Wokwi. Cửa `SIM-WOKWI` hiển thị ngoại tuyến, gắn nhãn dữ liệu cũ và vô hiệu hóa mở khóa từ xa. Ảnh `output/playwright/chrome-m5-offline-mobile.png`.
## Nghiệp vụ hiện hành · 13/12/2026

- Chuẩn vận hành cửa theo sketch Arduino tại commit `ceb32a7`: tự khóa 5 giây nếu cửa chưa mở; sau khi mở, khóa 1,5 giây sau reed CLOSED; 5 lần không nhận diện liên tiếp khóa tạm 15 giây; cửa mở 5 phút phát cảnh báo. Backend authorization/web security vẫn là lớp bắt buộc trước khi servo mở.
- Firmware kết nối là `firmware/esp32-arduino/integrated/` (ESP-IDF + Arduino component). Sketch `.ino` là tham chiếu hành vi, không chứa Wi-Fi/MQTT và không được nhầm làm artifact tích hợp để nạp.
- Mã backend, firmware, Python Simulator, telemetry và dashboard đã được cập nhật theo các ngưỡng này; cần chạy lại kiểm thử thích hợp và nghiệm thu các ca trên board. Xem [BUSINESS_RULES.md](BUSINESS_RULES.md), [TEST_PLAN.md](TEST_PLAN.md) và quyết định D31/D32.

## DOCX v1.2 · Cấu hình vận hành Admin · 14/12/2026

- Đã nối năm tham số vận hành từ Cài đặt/Bảo mật qua API, DB, signed policy đến Python Simulator và firmware tích hợp. Giá trị mặc định theo ceb32a7; dải giá trị ở BUSINESS_RULES mục 8. UC-20/BR-23–25/NFR-14–15 có đường triển khai.
- Migration `0006` thêm tham số theo cửa, revision và deadline cảnh báo theo chu kỳ OPEN; `0007` thêm audit JSON trước/sau. Lưu cấu hình không tự đánh dấu thành công tại thiết bị; snapshot chỉ báo applied sau ACK gói mang cấu hình mới. Remote unlock bị chặn khi cấu hình đang chờ.
- Firmware kiểm tra đủ dải giá trị trong gói có chữ ký trước khi lưu NVS/áp dụng/ACK. Chu kỳ OPEN và lần mở khóa giữ thời gian lúc bắt đầu. Backend giữ deadline dual/cooldown đang diễn ra. Tắt cooldown vẫn ghi log/cảnh báo/risk.

### Kiểm tra frontend

- PASS Node 24.24.0: `npm run typecheck`, `npm run lint`, `npm run build`, `npm run build:api`, `npm test` (11/11), `npm run test:ui` (5/5 Chrome). Ca mới điền cấu hình Admin và kiểm tra revision sau lưu. Các assertion trạng thái chốt được cập nhật thành lệnh servo theo nghiệp vụ.

### Kiểm tra backend, PostgreSQL và MQTT

- PASS `ruff check tcp-lock-Backend tcp-lock-Simulator`.
- PASS `pytest -m 'not mqtt' -q`: 23 ca trên PostgreSQL 17 test qua Docker Compose riêng, chỉ loopback. Bao gồm giới hạn tham số, tắt cooldown lưu NULL, audit, pending ACK, ngưỡng 10 lần/30 giây và giữ deadline OPEN cũ khi thay cấu hình.
- PASS `pytest -m mqtt -q`: 6 ca với Mosquitto thật và Python Simulator, gồm đổi cấu hình qua API → signed policy → thiết bị mô phỏng → ACK. Test luồng cửa mở đã sửa để không kỳ vọng khóa khi còn OPEN và chờ 1,5 giây sau CLOSED. Có cảnh báo deprecation từ Starlette/httpx; không gây test fail.
- Thông tin xác thực test được sinh tạm, không lưu vào repo và không dùng DB thật. Migration 0001–0007 đã chạy trên DB test.

### Kiểm tra simulator và C++ host

- PASS `PYTHONPATH=tcp-lock-Simulator/src pytest tcp-lock-Simulator/tests -q`: 8/8; có policy sai giới hạn bị từ chối và cấu hình cooldown/tắt cooldown.
- PASS C++17 `-Wall -Wextra -Werror -pedantic`, cJSON 1.7.19 và OpenSSL: integration 60, final 16, clock 31, telemetry 25 = 132 kiểm tra. Có signed Admin settings, ngưỡng sai bị từ chối toàn bộ, tự khóa 10 giây và báo reed khi actuator lỗi.
- Chưa build binary ESP32 trong lượt này: máy không có toolchain ESP-IDF 5.5.2, thư viện managed_components và vendor cache đã ghim. Host tests không biên dịch các driver Arduino/FreeRTOS của app.cpp/embedded.cpp. Chưa nạp board hoặc nghiệm thu phần cứng thật SC-18–21; không dùng kết quả simulator thay thế.

## Nạp firmware v1.2 trên ESP32 · 16/12/2026

- Build thành công firmware tích hợp từ workspace bằng Docker ESP-IDF 5.5.2 và Arduino ESP32 3.3.5. File `tcp_lock_integrated.bin` có 1.074.128 byte, SHA-256 `ebbbbb955e9d79635cc30b8a757df71e68a061f2b45e12bc3c2572e18ace0ef0`. Thư mục build: `firmware/esp32-arduino/integrated/build/v12-usb-20261216T161044Z/`.
- Board USB ESP32-D0WD-V3 rev 3.1 có flash 4 MB và bảng phân vùng trùng từng byte với bản build. Đã sao lưu vùng ứng dụng và đối chiếu với flash trước khi ghi. `esptool 4.5.1` ghi riêng ứng dụng tại `0x10000` và xác minh hash trên board sau khi nạp.
- Log USB xác nhận ứng dụng khởi động và đọc được cấu hình provisioning đã lưu. Lúc kiểm tra thiết bị đang chờ nguồn giờ UTC (`state=3`, `fault=3`, `clock=0`) và chưa vào trạng thái MQTT sẵn sàng. Chưa nghiệm thu đổi cấu hình từ web hoặc thử servo, reed và AS608 trên board.

## Kết nối web với ESP32 thật · 16/12/2026

- Chạy Hardware Lab local với PostgreSQL riêng đã migration đến `0007`, MQTT TLS và frontend `127.0.0.1:5175`. Đăng ký `ESP32-001` tại `DOOR-HW-001`; phiên mô phỏng tiếp tục dùng cổng `5174`.
- Board lên MQTT nhưng từ chối áp dụng policy do bản cache cũ không xác thực được với cấu hình Lab. Đã sửa firmware để cache cũ không hợp lệ không chặn việc lưu bản chính sách mới đã kiểm chữ ký và phiên kết nối. Bản cache không hợp lệ cũng không được dùng để cấp quyền offline. Build Docker thành công và xác minh hash vùng ứng dụng sau khi nạp.
- API Hardware Lab trả HTTP 200, đăng nhập thành công, heartbeat từ firmware ESP32 báo trực tuyến và backend xác nhận board đã ACK phiên bản policy hiện tại. Provisioning lần này chỉ nằm trong RAM và cần gửi lại sau khi reset hoặc mất nguồn. Chưa thử servo hoặc AS608, do board đang chạy USB riêng.
