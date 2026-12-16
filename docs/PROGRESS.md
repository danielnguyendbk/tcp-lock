# Tiến độ

- [x] Starter workspace và DOCX nghiệp vụ gốc
- [x] Kế hoạch, hợp đồng MQTT và giao diện tham chiếu
- [x] M1 frontend PWA với adapter mô phỏng
- [x] M2 backend, PostgreSQL, xác thực và quản lý cấu hình
- [x] M3 policy engine, quyền tạm thời, dual, phong tỏa và cảnh báo
- [x] M4 Python Simulator, MQTT, WebSocket và đồng bộ ngoại tuyến
- [ ] M5 Wokwi · Firmware chạy trên Wokwi Web và đã kiểm tra I/O. Chờ nghiệm thu Wokwi ↔ MQTT ↔ Web App qua gateway hoạt động.
- [ ] M6 cloud staging
- [ ] M7 thiết bị thật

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
- **Chưa chạy** cài PWA qua hộp thoại trên điện thoại thật, tích hợp FastAPI/PostgreSQL/MQTT, Python simulator, Wokwi, cloud, phần cứng và các phép đo NFR. Toàn bộ SC-01 đến SC-13 vẫn mang trạng thái NOT RUN cho nghiệm thu tích hợp trong [TEST_PLAN.md](TEST_PLAN.md).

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
- Mẫu loopback cuối ghi 0,071 s quét → quyết định, 0,454 s cảm biến → WS/API và 0,339 s nhấn gửi → ACK trên Chrome. [TEST_PLAN.md](TEST_PLAN.md) liệt kê kết quả từng SC ở mức Python. Wokwi, staging, phần cứng và phân bố độ trễ thuộc các mốc sau.

## M5 · 30/11/2026

- Thêm firmware ESP32 ESP-IDF và sơ đồ Wokwi có nút nhấn mô phỏng slot vân tay, reed switch, servo và buzzer. Firmware kiểm tra chữ ký và phiên MQTT, xác minh UTC trước khi xét hạn, lưu policy và hàng đợi có giới hạn trong NVS. Trạng thái servo và cảm biến cửa được ghi nhận riêng.
- Profile Docker `wokwi` dùng PostgreSQL riêng trên `127.0.0.1:55436` và Mosquitto MQTT 5 trên `127.0.0.1:18886`, dùng credential, ACL và khóa HMAC riêng cho `SIM-WOKWI`. Dashboard chọn `DOOR-WOKWI` trên `127.0.0.1:5175`, proxy tới FastAPI `127.0.0.1:18082`. Firmware giao tiếp với broker local qua Wokwi Private IoT Gateway.

### Kiểm chứng

- **PASS** `tcp-lock-Firmware/build.ps1` với PlatformIO 6.1.18, ESP-IDF 5.5.3. Bản chạy chiếm 974.245 byte flash (46,5% phân vùng app) và 37.256 byte RAM tĩnh (11,4%). Đã kiểm tra ELF Xtensa và ba offset flash từ artifact. Thư viện đóng gói esptool được khóa phiên bản trong `requirements.lock` để build được với đường dẫn workspace có dấu cách.
- **PASS** C++17 `test/edge_test.cpp` trên host kiểm tra UTC, biên lịch, deny ưu tiên, khoảng sai số đồng hồ, tự khóa và debounce. `wokwi-cli lint diagram.json` thoát 0, với một thông báo về mã board ESP32 DevKitC.
- **PASS** `python -m app.mqtt.wokwi_probe` qua broker Wokwi local. Probe Python kiểm tra nonce và chữ ký thời gian, gửi heartbeat rồi xác minh policy có chữ ký từ backend. Ruff, 19 test backend, 2 test tích hợp Mosquitto/PostgreSQL và 6 test Python Simulator đều đạt khi chạy lại M4.
- **PASS** Chạy lại `tcp-lock-Infra/scripts/test-m4.ps1` sau khi thêm hồi quy M5. Ruff đạt, 19 test backend, 3 test tích hợp MQTT/PostgreSQL và 6 test Python Simulator đều đạt. Ca mới xác minh challenge trước heartbeat, phản hồi ký khớp nonce/phiên có hạn tối đa 2 giây, không cập nhật trạng thái cửa. Broker test từ chối ghi challenge của thiết bị khác và ghi vào topic phản hồi. Starlette TestClient vẫn báo một cảnh báo deprecation của `httpx`.
- **PASS** ESLint, TypeScript và build API. Chrome viewport 390×844 đăng nhập từ dashboard riêng, nhận `SIM-WOKWI` ngoại tuyến, thấy dữ liệu cũ và nút mở khóa bị vô hiệu hóa, rồi đăng xuất. Ảnh ở `output/playwright/m5-dashboard.png`.
- **Chưa chạy** `wokwi-cli . --scenario wokwi/boot-gpio.yaml`. Bộ duyệt tự động chặn việc thực thi vì Wokwi CI có thể gửi firmware, ELF và cấu hình dự án ra dịch vụ bên thứ ba. Máy chưa cấu hình token Wokwi CI hoặc Private IoT Gateway. Nghiệm thu M5 vẫn cần quan sát ESP32 nhận policy, gửi ACK và điều khiển servo trong Wokwi qua gateway được phép. Xem [hướng dẫn firmware](../tcp-lock-Firmware/README.md).

## Kiểm chứng bổ sung trên Chrome · 30/11/2026

- **PASS** Chrome mở cửa sổ thật trên dashboard chính, viewport 1280×800. Đăng nhập, xác nhận mở khóa `SIM-001`, nhận MQTT ACK và thấy chốt mở. Kiểm tra chốt tự khóa lại và cảm biến cửa vẫn `CLOSED`. Ảnh `output/playwright/chrome-m4-unlock-ack.png`.
- **PASS** Chrome với viewport mobile 390×844 trên dashboard Wokwi. Cửa `SIM-WOKWI` hiển thị ngoại tuyến, gắn nhãn dữ liệu cũ và vô hiệu hóa mở khóa từ xa. Ảnh `output/playwright/chrome-m5-offline-mobile.png`.

## M5 Wokwi Web · 01/12/2026

- Wokwi Web nạp ảnh flash hợp nhất từ ESP-IDF. `board.hpp` giữ GPIO và cấu hình demo. `hardware.cpp` điều khiển I/O, `transport.cpp` thiết lập Wi-Fi/MQTT, và `main.cpp` xử lý policy, lệnh và queue sự kiện. Dùng lại DevKitC V4 từ checkout, sơ đồ bổ sung nút Exit và LED đỏ/xanh.
- Web API hỗ trợ lệnh khóa, migration `0005` giữ lịch sử lệnh cũ và thêm loại lệnh `REMOTE_LOCK`. Backend nhận Last Will theo phiên, suy ra cảnh báo mở cửa khi chốt khóa từ tín hiệu và lưu Exit vào audit theo event ID. Frontend hiển thị hành động khóa trong giao diện hiện có và xác nhận sau ACK.
- **PASS** Build PlatformIO/ESP-IDF, ảnh merge bootloader + partitions + app, C++17 logic với `edge_test.cpp`, `wokwi-cli lint tcp-lock-Firmware` có một thông báo về tên board DevKitC V4.
- **PASS Wokwi Web** Ảnh cuối khởi động khóa, vân tay mô phỏng bị từ chối khi đồng hồ chưa tin cậy. Nút Exit điều khiển servo và LED. Công tắc báo OPEN/CLOSED. Auto-lock chờ cửa đóng. Serial ghi hai lần kích hoạt buzzer khi cửa mở lâu và mở khi chốt khóa. Sau restart, `STATUS` xác nhận mục Exit còn trong NVS. Ảnh trong `output/playwright/wokwi-locked.png` và `wokwi-unlocked.png`.
- **PASS một phần Wi-Fi trên Wokwi** Serial thấy association với `Wokwi-GUEST` và tái association sau `wifi off`/ `wifi on`. WebSocket tới Public Gateway trả HTTP 503 nên chưa xác nhận DHCP, SNTP/TLS hay MQTT từ ESP32.
- **PASS local** `alembic upgrade head`, `alembic check`, `app.mqtt.wokwi_registry`, `app.mqtt.wokwi_probe`. Probe Python đi qua Mosquitto/DB profile Wokwi để kiểm tra challenge giờ, heartbeat và policy có chữ ký.
- **PASS hồi quy backend** Ruff và 19 ca API/policy với PostgreSQL. Ba ca MQTT hiện có đạt với Mosquitto/PostgreSQL/Python Simulator, gồm WebSocket, timeout và ACL. Ca MQTT mới chạy lại riêng và đạt sau khi sửa điều kiện chờ policy của phiên online. Ca mới kiểm tra khóa từ xa, cảnh báo, audit Exit chống trùng, heartbeat fallback, Last Will và lọc phiên cũ. Sáu ca Python Simulator ngoại tuyến đạt.
- **PASS frontend** `npm.cmd run lint`, `typecheck`, `build`, `build:api`, 10 Vitest adapter, 4 Chrome với adapter mô phỏng và 2 Chrome qua FastAPI/PostgreSQL. Các lượt Chrome qua API có kết nối WebSocket. Luồng servo Wokwi qua MQTT vẫn chờ gateway.
- **Chờ nghiệm thu Wokwi end-to-end** Chưa có quyền Private Gateway trong phiên và chưa có broker TLS demo đã được cấp quyền. CLI/MCP báo thiếu `WOKWI_CLI_TOKEN`. Chưa lưu bản sao online. [Hướng dẫn chạy và nạp lại](../tcp-lock-Firmware/README.md) dùng ảnh flash local và sơ đồ repo. Thiết bị thật thuộc M7.

### Danh sách file thay đổi

- Root và tài liệu `.env.example`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/MQTT_CONTRACT.md`, `docs/PROGRESS.md`, `docs/TEST_PLAN.md`.
- Firmware `README.md`, `build.ps1`, `diagram.json`, `wokwi.toml`, `sdkconfig.defaults`, `include/board.hpp`, `include/edge.hpp`, `src/CMakeLists.txt`, `src/device.hpp`, `src/hardware.cpp`, `src/main.cpp`, `src/transport.cpp`, `test/edge_test.cpp`, `wokwi/boot-gpio.yaml`.
- Backend `alembic/versions/0005_remote_lock.py`, `app/api/device.py`, `app/models/mqtt.py`, `app/mqtt/bridge.py`, `app/mqtt/commands.py`, `app/services/policy_view.py`, `tests/test_mqtt.py`.
- Frontend `src/components/ui.tsx`, `src/pages/Dashboard.tsx`, `src/services/api-access.ts`, `src/types/access.ts`.
- Hạ tầng và Python Simulator `tcp-lock-Infra/mosquitto/acl`, `tcp-lock-Simulator/src/tcp_lock_sim/device.py`.

## Chẩn đoán mạng và chuẩn bị nghiệm thu M5 · 01/12/2026

- **PASS mạng trên Chrome thường.** Chrome cài trên Windows chạy cửa sổ riêng, thu sự kiện Network qua DevTools. Public Gateway `netwi.wokwi.com` trả WebSocket `101`. Sketch ESP32 độc lập nhận DHCP `10.10.0.2`, phân giải `example.com`, kết nối TCP và nhận HTTP `200`. Bằng chứng trong `output/playwright/m5-network/chrome-network.json`, `chrome-network.png` và `serial-network.txt`.
- WinHTTP và Internet Settings không cấu hình proxy/PAC. Tiến trình sandbox có biến proxy loopback và curl báo không kết nối được proxy đó. Tiến trình trực tiếp không có biến này và Wokwi trả `101`. Không phát hiện Windows VPN profile đang kết nối trong lượt kiểm tra. Dữ liệu hiện tại cho thấy đường trực tiếp hoạt động. Nguyên nhân chính xác của lượt 503 cũ chưa được xác định.
- **PASS firmware hiện tại tới SNTP.** Cùng ảnh ESP-IDF đã build nhận `WIFI GOT IP` và `TLS CLOCK READY` trong Chrome. Bài thử kết thúc khi DNS từ chối hostname `.invalid` dành cho chẩn đoán. Bằng chứng `output/playwright/m5-network/serial-firmware.txt`. Không cần sửa firmware MQTT để phục hồi kết nối mạng.
- **PASS stack local.** `start-wokwi-demo.ps1 -NoBrowser` khởi động PostgreSQL 55436, Mosquitto 18886, FastAPI 18082 và Vite 5175 trên loopback. `/api/health` qua Vite trả `ok`. Dòng `MQTT subscribed device=SIM-WOKWI` trong `output/playwright/m5-demo/20261201-121811/api.stderr.log` chỉ xác nhận FastAPI subscribe broker local. Ruff trên phần trace MQTT và `git diff --check` đạt.
- Đã bố trí lại linh kiện, thêm nhãn và chuẩn hóa dây trong `tcp-lock-Firmware/diagram.json`. So sánh tất cả endpoint dây xác nhận GPIO và kết nối giữ nguyên. Wokwi CLI lint đạt với thông báo DevKitC V4.
- **Chờ lưu Wokwi.** Hộp thoại Save đã có bản nháp `TCP-Lock ESP32`. Chọn Unlisted làm Save bị vô hiệu hóa và Wokwi yêu cầu gói trả phí. Chờ người dùng chọn Public hoặc dùng tài khoản có quyền Unlisted. Ảnh hộp thoại trong `output/playwright/m5-network/save-unlisted.png`.
- **Chờ broker TLS demo.** EMQX Serverless có quota miễn phí khi đặt Spend Limit bằng 0. Hướng dẫn cấu hình TLS/ACL trong [README firmware](../tcp-lock-Firmware/README.md#public-gateway-và-broker-demo-qua-tls). Chưa có hostname và CA của deployment đã cấp quyền nên chưa chạy được lệnh điều khiển từ Web tới ESP32, đồng bộ ngược hoặc ghi lịch sử thực của Wokwi vào PostgreSQL. M5 vẫn mở.

## Đồng bộ phần cứng DevKit V1, LCD 1602 I²C và AS608 UART · 01/12/2026

- Thay `wokwi-esp32-devkit-v1` (30 chân) cho DevKitC V4 trên cả `tcp-lock-Firmware/diagram.json`, `wokwi/as608/diagram.json` và `wokwi/network-check/diagram.json`. Bổ sung `wokwi-lcd1602` (`0x27`, SDA `GPIO21`, SCL `GPIO22`) và driver non-blocking FreeRTOS (`src/lcd.cpp`), chuyển LED xanh sang `GPIO25` và nút mock `Unknown` sang `GPIO14`.
- Bổ sung driver AS608 UART2 (`include/as608_packet.hpp`, `src/as608.hpp`, `src/as608.cpp`) hỗ trợ `ReadSysPara` (`0x0f`), `ReadConList` (`0x1f`), `GenImg` (`0x01`), `Img2Tz` (`0x02`), `Search` (`0x04`), `RegModel` (`0x05`), `Store` (`0x06`), `DeletChar` (`0x0c`), xử lý timeout/checksum/mất kết nối cảm biến mà không gửi template hay ảnh vân tay lên MQTT.
- Tạo Wokwi Custom Chip `tcp-lock-Firmware/wokwi/as608/` (`as608.chip.json`, `as608.chip.c`, `diagram.json`, `wokwi.toml`) giả lập UART AS608 (Slot 12, Slot 13, vân tay mới/lạ, đăng ký, xóa, không ngón tay, lỗi timeout và lỗi checksum) và biên dịch sang `.pio/build/wokwi-as608/as608.chip.wasm` (66,1 KB) trong `build.ps1`. Giữ 3 nút mock (`wokwi-esp32`) cho Wokwi Web chuẩn.
- Backend & Frontend: migration `0006` (`retired_fingerprints`, `DELETE_FINGERPRINT`), `test_as608.py`, `Modules.tsx` (xóa slot + hướng dẫn đăng ký AS608), `ui.tsx` (nhãn lỗi cảm biến), `wokwi_registry.py --hardware` (`ESP32-AS608`/`DOOR-HW`), `start-wokwi-demo.ps1 -Hardware`, và tài liệu BOM/đấu dây an toàn tại [HARDWARE.md](HARDWARE.md).
- **PASS build 3 target:** `build.ps1 -Target wokwi-esp32` (37.600 B RAM / 1.071.753 B flash), `build.ps1 -Target wokwi-as608` (37.600 B RAM / 1.091.325 B flash + `as608.chip.wasm`), `build.ps1 -Target hardware-esp32` (37.600 B RAM / 1.092.261 B flash).
- **PASS lint & host test:** `wokwi-cli lint` đạt cho cả `tcp-lock-Firmware` và `tcp-lock-Firmware/wokwi/as608`; `edge_test.cpp` (C++17 qua `wasm32-wasi-clang++` + Node WASI) đạt toàn bộ kiểm tra gói tin AS608 và logic biên/policy/actuator/debounce.
- **PASS Wokwi Web (`wokwi-esp32`):** đã nạp `firmware.merged.bin` cùng `diagram.json` mới lên Wokwi Web bằng Chrome Playwright; sau khi sửa timeout I²C từ 15 ms (1 tick) lên 100 ms và gom 2 nibble trong `lcd.cpp`, LCD 1602 hiển thị đầy đủ `Door locked` / `Offline`, `Access denied` / `Door locked` (khi `scan 12`), `TCP-Lock` / `WiFi connecting` (khi `provision`), và mở WebSocket `wss://netwi.wokwi.com/` tới Wokwi Public Gateway (`Wokwi-GUEST` associated, `TLS CLOCK WAIT`, `PROVISIONED`). Ảnh kiểm chứng tại `output/playwright/wokwi-devkit-v1-lcd-boot.png`, `wokwi-devkit-v1-lcd-scan.png`, `wokwi-devkit-v1-lcd-wifi.png`.
- **PASS hồi quy:** `alembic upgrade head` & `alembic check` (`0006 (head)`), `test-m4.ps1` (ruff + 20 test backend + 4 test MQTT thật với Mosquitto/PostgreSQL + 6 test Python Simulator), `test-m2.ps1` (20 test backend + `build:api` + 2 test Chrome API/WebSocket), frontend `lint`, `typecheck`, `test` (10/10), `build`, `test:ui` (4/4 Chrome M1).
- **Chưa chạy / Blocker M5 còn mở:** `wokwi-cli` simulation chưa chạy được local vì thiếu `WOKWI_CLI_TOKEN` (vì vậy `wokwi-as608` custom chip mới kiểm tra compile WASM + `wokwi-cli lint`, chưa chạy simulation CLI trực tiếp); nghiệm thu end-to-end ESP32 ↔ MQTT ↔ Backend qua Wokwi Public Gateway vẫn chờ broker MQTT 5 TLS demo được cấp quyền sử dụng (hostname + CA + tài khoản `backend`/`SIM-WOKWI`).

## Nghiệm thu M5 với EMQX Cloud Serverless & Wokwi AS608 · 01–02/12/2026

- **PASS Phần A (EMQX Cloud Serverless):** tạo deployment miễn phí `tcp-lock` (`s84d2d9d.ala.asia-southeast1.emqxsl.com:8883`, vùng `asia-southeast1`, `Spend Limit = $0.00`), tải CA `certs/emqxsl-ca.pem` (`DigiCert Global Root G2`), tạo 2 tài khoản `backend` và `SIM-WOKWI` với 26 rule Allow theo `MQTT_CONTRACT.md` + Deny `#`. Kiểm tra bằng Python MQTT 5 client (`emqx_probe.py`): từ chối anonymous, bắt tay TLS 1.3 + SNI, xác nhận roundtrip `SIM-WOKWI` ↔ `backend` và 4 ca từ chối ghi/đọc ngoài ACL (`Not authorized`).
- **PASS Phần B (Kết nối Wokwi ↔ EMQX Cloud):** điều tra được tình trạng `TLS CLOCK WAIT` khi chạy headless do `netwi.wokwi.com` đóng kết nối ẩn danh/DHCP timeout. Trên Chrome có giao diện (`headless: false`), `wokwi-esp32` gắn `Wokwi-GUEST` → DHCP → SNTP `TLS CLOCK READY` → `esp-x509-crt-bundle: Certificate validated` → `MQTT CONNECTED` → `CLOCK VERIFIED` → `POLICY APPLIED` và Web App báo `Trực tuyến`. Bằng chứng: `output/playwright/m5-e2e/b-wokwi-connected.png`, `b-webapp-online.png`, `b-serial.txt`.
- **PASS Phần C (`wokwi-esp32` ↔ EMQX Cloud ↔ FastAPI ↔ PostgreSQL `tcp_lock_wokwi` ↔ Web App · 02/12/2026):**
  - Sửa lỗi timing khi CPU trình duyệt Wokwi giảm tốc (13%–20%): thêm `client_id`, `keepalive = 30`, `timeout_ms = 5000` trong `transport.cpp`; bù `rtt / 2`, làm mới đồng hồ 5 s và dung sai drift +5000 ms khi kiểm tra trần TTL ở `main.cpp`; bổ sung `TCP_LOCK_PACKET_SKEW` (mặc định `5` s, đặt `15` s cho demo Wokwi trong `start-wokwi-demo.ps1`, giữ `5` s cho `-Hardware`) trong `app/mqtt/wire.py` và `app/mqtt/bridge.py`. Build lại đủ 3 target (`wokwi-esp32`, `wokwi-as608`, `hardware-esp32`).
  - Hoàn tất trọn vẹn 14 bước kiểm thử E2E liên tục trên `wokwi-esp32` (vân tay giả lập bằng 3 nút nhấn `Slot 12`, `Slot 13`, `Unknown`): **Remote Unlock** và **Remote Lock** từ Web App (servo quay, LED đỏ/xanh đổi màu, LCD `Door unlocked`/`Door locked`, ACK `EXECUTED`), **Slot 13** (`OUTSIDE_SCHEDULE`), **Slot 12** (`ACCESS_GRANTED` + tự khóa 5 s), **Unknown x3 + lần 4** (`UNKNOWN_FINGERPRINT`, `DEVICE_LOCKOUT`, `ELEVATED`, cảnh báo `MULTIPLE_FAILED_ATTEMPTS`/`RISK_MEDIUM`/`RISK_HIGH`), nút **Exit** (`LOCAL_EGRESS` trong `audit_logs` + tự khóa), cảm biến cửa mở khi chốt khóa (`DOOR_OPEN_WHILE_LOCKED` + buzzer), **Auto-lock chờ cửa đóng** + **cảnh báo `DOOR_LEFT_OPEN` >20 s** và tự resolve khi đóng cửa, **Pause Wokwi** → lệnh quá hạn **`ACK_TIMEOUT`**, **`wifi off`** → Web App offline & lưu NVS queue (`queue=2` gồm offline Slot 12 + Exit), **`wifi on`** → đồng bộ `events/sync` (`queue=0`, `access_logs.source='OFFLINE'`, `audit_logs` có `LOCAL_EGRESS`/`DEVICE_OFFLINE`/`DEVICE_RECOVERED`), và **`restart`** phục hồi phiên MQTT mới (`ALL_M5_C_ACCEPTANCE_PASSED`). Bằng chứng: `output/playwright/m5-e2e/c-wokwi-unlocked.png`, `c-wokwi-locked.png`, `c-web-unlocked.png`, `c-wokwi-slot12-granted.png`, `c-web-alerts.png`, `c-web-door-open.png`, `c-wokwi-offline-queue.png`, `c-web-final.png`, `c-serial.txt`, `c-mqtt-backend.log`, `c-db-evidence.txt`, `c-snapshot.json`, `c-logs.json`, `c-audit.json`.
- **PASS Phần D (Wokwi Web `wokwi-as608` Custom Chip UART2 + EMQX Cloud · 02/12/2026):** upload trực tiếp `as608.chip.json`, `as608.chip.c`, `wokwi/as608/diagram.json` và `.pio/build/wokwi-as608/firmware.merged.bin` lên Wokwi Web, provision tới EMQX Cloud (`firmware = wokwi-esp32/as608-1.2`): `AS608 READY capacity=300`, nhận diện `finger = 1` (Slot 12 → `ACCESS_GRANTED`), **2-pass UART `ENROLL` Slot 14** (`finger = 3` → `0` → `3` → `COMMAND EXECUTED`, lưu trong PostgreSQL `fingerprints`), quét lại `finger = 3` khớp Slot 14 (`ACCESS_GRANTED`), **`DELETE_FINGERPRINT` Slot 14** (`COMMAND EXECUTED`, lưu `retired_fingerprints`, `finger = 3` → `UNKNOWN_FINGERPRINT`), tiêm lỗi **`fault = 1` (`AS608 SENSOR_TIMEOUT`)**, **`fault = 2` (`AS608 SENSOR_PACKET_ERROR`)** và phục hồi `fault = 0` → `AS608 READY capacity=300` (`ALL_M5_D_AS608_MQTT_PASSED`). Bằng chứng: `d-as608-web.png`, `d-as608-controls.png`, `d-as608-enrolled-granted.png`, `d-as608-e2e-serial.txt`, `d-as608-db-evidence.txt`.
- **Phần E (Demo script & tài liệu):** bổ sung [start-demo.ps1](../start-demo.ps1) ở root gọi `start-wokwi-demo.ps1` kèm đọc cấu hình broker từ `.env`; cập nhật `.env.example`, `README.md`, `tcp-lock-Firmware/README.md`, `docs/PROGRESS.md` và `docs/TEST_PLAN.md` kèm các bước người dùng cần làm thủ công.
- **Mục tùy chọn / ngoài phạm vi tự động không token:** chạy scenario tự động bằng `wokwi-cli` (`wokwi/boot-gpio.yaml`) vẫn cần bạn cấp `WOKWI_CLI_TOKEN` từ `https://wokwi.com/dashboard/ci`; lưu bản sao Wokwi Web cố định dưới tài khoản cá nhân là tùy chọn (không lưu NVS/secrets vào project Public).

**Tổng kết M5:** **PASS** (ESP32 Wokwi — cả `wokwi-esp32` và `wokwi-as608` custom chip — đã giao tiếp hai chiều thực tế với EMQX Cloud Serverless TLS 1.3, FastAPI, PostgreSQL và Web App).

## Đồng bộ phần cứng tối giản & Cơ chế mở khóa bằng mã PIN · 03/12/2026

- **Đồng bộ linh kiện thực tế ([HARDWARE.md](HARDWARE.md)):** cập nhật BOM và sơ đồ đấu nối theo đúng 6 đơn linh kiện thực tế (`ESP32 DevKit V1 30 chân`, `AS608`, `LCD 1602 I²C 5 V`, `MG90S`, `cảm biến từ MC-38` → `GPIO27`, `bàn phím 4×4` → hàng `GPIO4/5/15/2` + cột `GPIO32/33/14/13` dùng `INPUT_PULLUP` nội, `chuyển mức 4 kênh`, `adapter 5 V–2 A`, `breadboard 830 lỗ`, 3 bộ Dupont); bỏ qua LED rời/buzzer/Exit rời (`D19/D25/D26/D23`) vì không có trong bộ linh kiện hiện tại.
- **Backend & PostgreSQL:** migration `0007_pin_credentials.py` thêm bảng `pin_credentials` (duy nhất `(door_id, pin_digest)`), cột `access_logs.auth_method` (`FINGERPRINT` | `PIN`), cho phép `dual_sessions.first_slot` null khi người đầu tiên dùng PIN; [wire.py](../tcp-lock-Backend/app/mqtt/wire.py) tính `pin_digest = HMAC-SHA256("pin:" + pin, TCP_LOCK_MQTT_POLICY_KEY)` (không lưu/truyền/log PIN bản rõ); API `PUT/DELETE /api/doors/{door_id}/pins/{user_id}`; hỗ trợ `policy.pins` ngoại tuyến, `UNKNOWN_PIN` vào `RISK_WEIGHTS`, dual 2 người bằng PIN hoặc kết hợp vân tay, và `events/sync` (`auth_method='PIN'`).
- **Firmware ESP-IDF & Wokwi ([wokwi/as608/diagram.json](../tcp-lock-Firmware/wokwi/as608/diagram.json)):** thêm trình quét ma trận 4×4 không chặn (`hardware.cpp` dùng Hi-Z các hàng rảnh và kéo `GPIO2` mức HIGH ngắn `CAP_0` khi quét hàng R1–R3 để tránh LED onboard kéo tụt áp cột), hiển thị `Enter PIN:` / `****` trên LCD (`*` xóa 1 ký tự, `#` gửi, `A–D` xóa hết, timeout 10 s), tính `HMAC-SHA256("pin:" + pin, key_)` ở `main.cpp` trước khi gửi `access/request` (`pin_digest`) hoặc tra cứu `policy.pins` ngoại tuyến, cùng lệnh serial `pin <digits>` khi `!IsHardware`.
- **Frontend Web App:** thêm trang [Mã PIN](../tcp-lock-Frontend/src/pages/Modules.tsx) (`/pins`), API `savePin`/`removePin`, biểu tượng `#` và nhãn `Mã PIN`/`UNKNOWN_PIN` ở Dashboard & Nhật ký, cho phép cấp quyền tạm cho người dùng đang hoạt động có vân tay hoặc PIN, cập nhật `MockAccess` (`submitPin`/`savePin`/`removePin`) kèm unit test và Chrome API test.

### Kiểm chứng

- **PASS migration & backend:** `alembic upgrade head` & `alembic check` (`0007 (head)`), `test-m4.ps1` (Ruff sạch, 22 backend tests gồm `tests/test_pin.py`, 4 MQTT tests thật với Mosquitto/PostgreSQL, 6 Python Simulator tests) và `test-m2.ps1` (22 passed / 4 test-broker skipped, Chrome API 2/2 gồm luồng cấp & gỡ PIN qua `/pins` + kiểm toán không lộ PIN).
- **PASS firmware, lint & host test:** `wokwi-cli lint` sạch cho `tcp-lock-Firmware` và `tcp-lock-Firmware/wokwi/as608`; `build.ps1` thành công cả 3 target `wokwi-esp32` (37.648 B RAM / 1.075.821 B flash), `wokwi-as608` (37.648 B RAM / 1.097.325 B flash + `as608.chip.wasm` 66,1 KB) và `hardware-esp32` (37.648 B RAM / 1.098.113 B flash); `test/edge_test.cpp` qua `wasm32-wasi-clang++` + Node WASI đạt (`pin_format`, `UNKNOWN_PIN`, biên policy/clock/actuator/debounce).
- **PASS frontend:** `npm.cmd run lint`, `typecheck`, `vitest run` (11/11), `build`, `build:api`, `test:ui` (4/4 Chrome demo), `test:ui:api` (2/2 Chrome API/PostgreSQL).
- **PASS Wokwi Web PIN E2E (`wokwi-as608` + `wokwi-membrane-keypad` + EMQX Cloud + FastAPI + PostgreSQL `tcp_lock_wokwi` + Web App):** cấp PIN ngẫu nhiên qua `/pins` (`HTTP 204`), bấm phím thật trên `wokwi-membrane-keypad` kiểm tra PIN ngắn `12#` (`PIN DENIED INVALID_FORMAT`), xóa lùi `99*999#` (`PIN DENIED UNKNOWN_PIN`), nhập PIN hợp lệ kết thúc `#` (`PIN GRANTED ACCESS_GRANTED`, servo mở chốt, LCD `Enter PIN:` → `****` → `Access granted` / `Door unlocked`), Web App `/logs` nhận bản ghi `#` `Mã PIN` `ACCESS_GRANTED` và `UNKNOWN_PIN` theo giờ Việt Nam. Bằng chứng tại `output/playwright/pin-e2e/web-pins-page.png`, `wokwi-keypad-entering.png`, `wokwi-pin-granted.png`, `web-pin-logs.png`.

## Nâng cấp AIoT Edge Intelligence (Simulation Mode) · 03/12/2026

- **Module `tcp-lock-AI/` (độc lập, cờ mặc định `AI_ENABLED=false`):** Camera Abstraction Layer (`VideoFileCamera`, `ImageSequenceCamera`, `SyntheticEventSource`, `WebcamCamera`, `Esp32CamCamera` với `RLock` thread-safe và `LatestFrameBuffer` `max_size=1`), `FacePipeline` (`face_detection_yunet_2023mar.onnx` + `face_recognition_sface_2021dec.onnx`), `YOLOXPersonDetector` (`object_detection_yolox_2022nov.onnx` trên `onnxruntime` CPU tắt `allow_spinning` và fallback `opencv_dnn`), `ByteStyleTracker`, `LoiteringDetector`, `TailgatingMonitor`, `MotionGate` và `EdgeAIWorker` event-driven. Không sửa `tcp-lock-Firmware/`.
- **Backend & PostgreSQL (`alembic 0008`):** migration `0008_aiot_edge_intelligence.py` (8 bảng mới), `AIManager` chạy lazy chỉ khi `AI_ENABLED=true`, API `/api/ai/*` bảo vệ bởi session admin (`status`, `preview.jpg`, `config`, `simulation/control`, `face/enroll`, `face/{user_id}`, `face/verify-test`, `metrics`, `evidence/{filename}`), tích hợp `PolicyService.access()` fail-closed cho `FINGERPRINT_AND_FACE` / `ADAPTIVE_FACE_REQUIRED`, nối `AccessSession` từ `device.py` / `bridge.py` sang `TailgatingMonitor`, và đưa cảnh báo AI vào `RISK_WEIGHTS`.
- **Frontend Web App (`/ai`):** thêm [AIStudio.tsx](../tcp-lock-Frontend/src/pages/AIStudio.tsx), [api-ai.ts](../tcp-lock-Frontend/src/services/api-ai.ts), [types/ai.ts](../tcp-lock-Frontend/src/types/ai.ts), liên kết trên Sidebar + Dashboard shortcut, chia 5 phân khu (`Giám sát Camera`, `Khuôn mặt (1:1)`, `Sự kiện AI`, `Điều khiển mô phỏng`, `Hiệu năng Edge`), tách biệt nhãn `VIDEO_SIMULATION`, `SYNTHETIC_SIMULATION` và `LIVE_CAMERA`.
- **Tài liệu & Kịch bản vận hành:** [start-aiot-demo.ps1](../start-aiot-demo.ps1), [.env.example](../.env.example), [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md), [AI_SIMULATION_GUIDE.md](AI_SIMULATION_GUIDE.md), [AI_BENCHMARK.md](AI_BENCHMARK.md), [AI_DEPLOYMENT.md](AI_DEPLOYMENT.md), [ESP32_CAM_INTEGRATION_GUIDE.md](ESP32_CAM_INTEGRATION_GUIDE.md), [USE_CASE_MAPPING.md](USE_CASE_MAPPING.md).
- **Phase 7 Hardware (`ESP32_CAM` vật lý):** ghi nhận **DEFERRED** theo yêu cầu ưu tiên khóa cửa vật lý trước.

### Kiểm chứng

- **PASS `tcp-lock-AI` & Benchmark:** `ruff check tcp-lock-AI` sạch, `pytest tcp-lock-AI/tests -q` (**9 passed**). Benchmark `python -m tcp_lock_ai.benchmark` lưu [benchmark_results.json](../tcp-lock-AI/benchmark_results.json): `YOLOX-FP32 (onnxruntime, 4t)` bỏ qua 62.5% lượt suy luận (30/80 frame so với Baseline 80/80), giảm CPU time `73.516s → 63.219s`, peak RAM `188.8 MB`, YuNet+SFace đạt 4/4 cùng người (`FRR=0.0`) và 0/4 khác người (`FAR=0.0`, `25.46 ms`).
- **PASS Backend & MQTT (`test-m4.ps1`):** Ruff sạch, **25 passed** (`tests/test_ai.py` + regression), **4 passed** tích hợp Mosquitto/PostgreSQL, **6 passed** Python Simulator.
- **PASS Frontend & Chrome E2E (`test:ui` & `test-m2.ps1`):** `eslint`, `tsc --noEmit`, `vitest run` (**11/11**), `build`, `build:api`, Playwright M1 Sandbox (**5/5**, mobile 390px `scrollWidth=390`), Playwright API PostgreSQL (**3/3**, xác nhận đăng ký/đối chiếu 1:1 và video preview từ ONNX Runtime).
