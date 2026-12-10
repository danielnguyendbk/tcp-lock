# M5.2 · Báo cáo kiểm thử hồi quy TCP Lock

Ngày 06/12/2026, giờ Việt Nam. Phạm vi gồm ứng dụng web, FastAPI, PostgreSQL, Mosquitto và Python Simulator trên máy local. Các phép thử trên ESP32, AS608 và cơ cấu cửa thuộc nghiệm thu phần cứng.

**Kết luận M5.2 · PASS.** Cả **44 ca duy nhất** đều chạy và đạt trên baseline, gồm **3 ca MQTT thực sự chạy trên SIM-TEST và Mosquitto test**, cùng Ruff, ESLint, TypeScript và hai bản build. Sau khi gộp theo ca có **0 failed, 0 skipped, 0 not run** trong bộ regression. Một số nhánh của MQTT Contract chưa có ca kiểm riêng. Ma trận bên dưới ghi rõ phạm vi.

## 1. Môi trường, Git và bảo toàn workspace

| Hạng mục | Kết quả xác minh |
|---|---|
| Workspace và nhánh | `<REPO_ROOT>`, Windows PowerShell, `feature/arduino-iot-integration`. |
| Baseline | `ceb32a7a95297c590a4802069f6da5f72fd14796`, `refactor(firmware): make Arduino ESP32 primary and remove Wokwi`. |
| Toolchain | Python 3.13.6, Node.js 24.14.0, npm 11.9.0, Docker client/server 29.2.1, Compose v5.1.0, Chrome 158.0.8127.108. |
| Dependencies | Backend `.venv`, frontend `node_modules` có sẵn từ M5.1. `pip check` đạt. Dùng package theo lockfile hiện có. |
| Git trước khi chạy | `M README.md`, `M docs/PROGRESS.md` với 8 dòng thêm từ M5.1. `?? M5_1_SETUP_REPORT.md`, `?? PROJECT_HANDOVER.md`, `?? PROJECT_HANDOVER_UPDATE.md`. `git diff --check` đạt. |
| Dịch vụ local khi bắt đầu | Docker có hai container local từ M5.1 tại 55432 và 18884. TCP 18080 và 5174 vẫn có listener. Các cổng 55434, 18885, 18081, 4174 và 4173 chưa có listener tại lần kiểm tra đầu. |
| Secrets và tài liệu | `.env` được `git check-ignore` xác nhận. Chỉ đọc để nạp cấu hình và so sánh các credential. Báo cáo giữ bằng chứng lọc, gồm exit code, dòng tóm tắt, tên test và endpoint loopback. Đối chiếu SHA-256 cho DOCX và ba báo cáo có sẵn trước và sau. |

Tham chiếu [DOCX nghiệp vụ v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx), [bàn giao ban đầu](PROJECT_HANDOVER.md), [bàn giao cập nhật](PROJECT_HANDOVER_UPDATE.md), [báo cáo M5.1](M5_1_SETUP_REPORT.md), [TEST_PLAN](docs/TEST_PLAN.md), [MQTT Contract](docs/MQTT_CONTRACT.md) và [DECISIONS](docs/DECISIONS.md). Mục 5 đối chiếu các SC gốc. Các bước smoke của M5.1 là một danh sách kiểm tra riêng.

## 2. Cấu hình test và danh mục test

| Thành phần | Điểm xác minh |
|---|---|
| PostgreSQL test | `tcp-lock-local-postgres-test-1`, healthy, `127.0.0.1:55434 → 5432`. Truy vấn `current_database()` từ container trả `tcp_lock_test`. Phiên bản 17.12. Mount tmpfs cho dữ liệu test. Alembic trả `0004 (head)`, `alembic check` không có thao tác schema mới. |
| Mosquitto test | `tcp-lock-local-mosquitto-test-1`, Up, image `eclipse-mosquitto:2.0.22`, `127.0.0.1:18885 → 1883`. Biến `MQTT_DEVICE_ID` trong container là SIM-TEST. So sánh trong PowerShell xác nhận ba giá trị test riêng với local, gồm mật khẩu backend, mật khẩu device và khóa HMAC. DB test dùng chung nguồn biến mật khẩu PostgreSQL với local theo Compose, nhưng có container, DB và cổng riêng. |
| Phạm vi ghi dữ liệu | Backend fixture chỉ chấp nhận `TEST_DATABASE_URL` trên loopback với DB `tcp_lock_test`, gán `DATABASE_URL` cho session và migrate trước các bài kiểm tra. Playwright API kiểm tra thêm port 55434 trước khi khởi động Uvicorn. M4 xác minh thêm `SIM-TEST`/18885. Không có dữ liệu test nào được ghi vào DB chính hoặc dùng identity SIM-001. |
| Tiến trình browser test | Playwright mock chọn `dashboard.spec.ts`, chạy Chrome với Vite preview 4173. API chọn `backend.spec.ts`, chạy Chrome với API preview 4174 và Uvicorn 18081. Các địa chỉ bind/fetch dùng loopback. |

Nguồn cấu hình [Compose](tcp-lock-Infra/compose.yaml), [conftest](tcp-lock-Backend/tests/conftest.py#L20), [MQTT env](tcp-lock-Infra/scripts/mqtt-env.ps1), [Playwright mock](tcp-lock-Frontend/playwright.config.ts), [Playwright API](tcp-lock-Frontend/playwright.api.config.ts).

| Suite | Số ca duy nhất | Test được phát hiện và fixture |
|---|---:|---|
| Backend API | 7 | `test_api.py`: anonymous/CSRF, cookie có thể revoke, session expiry/lockout, user unique/disable/audit, allow/deny/nhiều khung, log chỉ đọc/lọc ICT, registry không giả telemetry. `conftest.py` dùng admin ngẫu nhiên, session HTTP và PostgreSQL test. |
| Backend policy | 12 | `test_policy.py`: biên lịch/deny, grant/outside/unknown log, replay/collision/concurrency, thu hồi quyền trước replay, dual khác người, timeout/revalidate dual, quyền tạm/thu hồi, lockdown/guard remote, failed attempts/risk, reset/bỏ sự kiện cũ, door alert/old state/resolve, cửa mở ngắn và elevated chặn temporary. Fixture cửa/người/slot/lịch riêng và thời gian kiểm soát. |
| Backend MQTT | 3 | `test_mqtt.py` gồm `test_simulator_end_to_end`, `test_clock_challenge_before_heartbeat`, `test_acl_and_websocket_requires_session`. Marker `mqtt`; skip khi device khác SIM-TEST **hoặc** port khác 18885. Fixture `rig` dùng FastAPI TestClient, Mosquitto/PostgreSQL thật, cửa fixture, SQLite ở `tmp_path`, heartbeat 0,7s và stale TTL 3s. |
| Simulator offline | 6 | `test_offline.py`: cache ký hợp lệ/bị sửa, clock drift/cache expiry, policy version replay, queue đầy, remote command trùng/hết hạn, biên schedule/deny/dual. Fixture SQLite tạm, credential ngẫu nhiên, gọi trực tiếp simulator. |
| Vitest adapter | 10 | `mock-access.test.ts`: ACK/relock, disconnect/no replay, timeout, lockdown đổi trước ACK, enroll lỗi/trùng, lịch ICT, quyền tạm/deny, dual hai người, dual timeout, cảnh báo OPEN/CLOSED. Adapter mock với fake timers. |
| Playwright mock | 4 | `dashboard.spec.ts`: desktop ACK/relock, timeout/lỗi/stale, mobile user/fingerprint/log, PWA manifest và app shell ngoại tuyến. |
| Playwright API | 2 | `backend.spec.ts`: phiên admin và CRUD qua FastAPI/PostgreSQL, lưu mode LOCKDOWN sau reload. Admin test do script tạo. MQTT tắt trong M2. |
| **Tổng** | **44** | Tổng số test case trong code, không tính lint, build, migration hoặc đếm một SC thành một pytest case. |

**Phạm vi lệnh.** [test-m2.ps1](tcp-lock-Infra/scripts/test-m2.ps1) nạp `local-env.ps1` để có URL test, chạy Ruff backend và `pytest -q`; fixture chuyển sang test DB. Build API và hai ca Chrome dùng URL test và admin tạm. Lần chạy này đặt `TCP_LOCK_MQTT_ENABLED=0` và xóa biến MQTT kế thừa trong tiến trình để ba ca MQTT skip đúng thiết kế. Script M2 tự thân không cô lập toàn bộ các biến MQTT, nên cần shell sạch khi chạy lại. [test-m4.ps1](tcp-lock-Infra/scripts/test-m4.ps1) nạp `mqtt-env.ps1 -Test`, chạy Ruff backend/simulator, `pytest -m 'not mqtt' -q` với MQTT tắt, `pytest -m mqtt -q -s` với MQTT bật rồi pytest simulator. M4 không chạy web. [package.json](tcp-lock-Frontend/package.json) khai báo các lệnh frontend.

## 3. Lệnh đã chạy và kết quả

| Lệnh / nhóm lệnh | Exit code và bằng chứng |
|---|---|
| `git status --short --untracked-files=all`, `git branch --show-current`, `git rev-parse HEAD`, `git log -4 --oneline`, `git diff --stat`, `git diff --check`, `git check-ignore .env` | **PASS** · Xác minh baseline và trạng thái workspace ở mục 1 và 8. |
| `Get-Content` + `rg -n` để đọc README, tài liệu, scripts, test/fixtures, package và Playwright configs. Python `zipfile` + `ElementTree` đọc bảng BR/SC của DOCX. `Get-FileHash -Algorithm SHA256` cho bốn file bảo toàn | **PASS** · Dùng cho kiểm kê, đối chiếu nghiệp vụ và bảo toàn nội dung. |
| `python --version`, `node --version`, `npm.cmd --version`, đọc version chrome.exe, backend venv `-m pip check`, Python `socket.connect_ex` và `create_connection` kiểm tra cổng | **PASS** · Toolchain, dependencies và cổng như mục 1–2. |
| `docker compose version`, `docker version --format ...`, `docker ps --format ...` | **FAIL** kết nối Docker daemon trong sandbox, **PASS** khi chạy lại với quyền Docker. |
| `docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile test up -d --wait postgres-test mosquitto-test` rồi `... ps ... postgres-test mosquitto-test` | **PASS · 0** · Chỉ khởi động hai service test. |
| Compose `exec -T postgres-test psql -U tcp_lock -d tcp_lock_test -Atc ...` đọc tên DB/version và `exec -T mosquitto-test printenv MQTT_DEVICE_ID` | **PASS · 0** · `tcp_lock_test\|17.12`, SIM-TEST. |
| Dot-source `mqtt-env.ps1 -Test` và tự kiểm tra DB/port/ID/credential trong tiến trình, chỉ in kết quả đối chiếu | **PASS · 0** · URL khớp 55434, MQTT 18885, SIM-TEST, ba giá trị MQTT riêng. |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tcp-lock-Infra\scripts\test-m2.ps1` | **PASS · 0** · Ruff đạt. Pytest **19 passed, 3 skipped** trong 4,55s. Build API thành công. Playwright API **2 passed** trong 7,2s. |
| Trong Backend, venv `-m alembic current`, `-m alembic check` sau khi nạp profile test | **PASS · 0** · `0004 (head)`, `No new upgrade operations detected`. Migration được chạy tự động trong pytest fixture. |
| `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tcp-lock-Infra\scripts\test-m4.ps1` | **PASS · 0** · Ruff đạt. Backend non-MQTT **19 passed, 3 deselected** trong 5,01s. MQTT **3 passed, 19 deselected, 0 skipped** trong 50,16s. Simulator **6 passed** trong 1,48s. |
| Frontend `npm.cmd run lint`, `npm.cmd run typecheck` | **PASS · 0** từng lệnh. |
| Frontend `npm.cmd run test`, `npm.cmd run build`, `npm.cmd run test:ui` | **PASS · 0** từng lệnh. Vitest **10 passed**. Build mock thành công với PWA. Playwright mock **4 passed** trong 15,2s. |
| Frontend `npm.cmd run build:api`, `npm.cmd run test:ui:api` | **PASS** trong M2. Dùng đúng lệnh của script, không chạy thêm lượt và không đếm lại. |

Các lệnh M2 và M4 chạy trong PowerShell con với biến demo được dọn ở tiến trình gọi. Log pytest thêm `PYTEST_ADDOPTS=-rA --tb=short` để thấy tên ca và tóm tắt. Lọc output theo các giá trị secret đã nạp và URL kết nối. Mọi thời lượng là thời gian do runner in hoặc một quan sát tại loopback.

| Ca duy nhất | Pass | Fail | Skipped cuối cùng | Not run |
|---|---:|---:|---:|---:|
| Backend API + policy | 19 | 0 | 0 | 0 |
| MQTT integration | 3 | 0 | 0 | 0 |
| Simulator offline | 6 | 0 | 0 | 0 |
| Vitest | 10 | 0 | 0 | 0 |
| Playwright mock | 4 | 0 | 0 | 0 |
| Playwright API | 2 | 0 | 0 | 0 |
| **Tổng** | **44** | **0** | **0** | **0** |

19 ca backend chạy hai lần, mỗi ca chỉ tính một lần trong tổng. Ba lượt skip của M2 thuộc chính ba ca MQTT đã chạy đạt ở M4. `deselected` là loại theo marker ở từng lệnh, khác với skip. Các ca ESP32 chưa chạy và nằm ngoài mẫu số 44.

Bằng chứng MQTT trích từ lần chạy `test-m4.ps1`, có thể tái tạo bằng các lệnh mục 7:

```text
MQTT sensor to WS/API: 0.446 s
MQTT scan to decision: 0.071 s
PASSED tests/test_mqtt.py::test_simulator_end_to_end
PASSED tests/test_mqtt.py::test_clock_challenge_before_heartbeat
PASSED tests/test_mqtt.py::test_acl_and_websocket_requires_session
3 passed, 19 deselected, 2 warnings in 50.16s
6 passed in 1.48s
TEST_M4_EXIT=0
```

Hai số đo là mẫu riêng của simulator, chưa đại diện cho độ trễ hoặc phân bố thời gian trên ESP32.

## 4. Ma trận bao phủ MQTT Contract

`COVERED_AND_PASS` xác nhận hành vi cụ thể ghi ở cột bằng chứng. `PARTIALLY_COVERED` nghĩa là ca hiện có đi qua một phần hành vi hoặc kiểm ở tầng khác. `NOT_COVERED` nghĩa là chưa có assertion trực tiếp cho mục đó. `COVERED_BUT_FAIL` và `NOT_RUN` dành cho ca hiện hữu thất bại hoặc chưa chạy, không có hàng nào rơi vào hai nhóm này trong lần chạy. “E2E” trong bảng là [test_simulator_end_to_end](tcp-lock-Backend/tests/test_mqtt.py#L167), chạy FastAPI TestClient + Mosquitto + PostgreSQL + Python Simulator.

| # | Nội dung contract | Phân loại | Assertion đã chạy / khoảng trống |
|---|---|---|---|
| 1 | Authentication và ACL | COVERED_AND_PASS | `test_acl_and_websocket_requires_session` xác nhận anonymous bị từ chối, SIM-TEST đăng nhập được, publish bốn topic ngoài quyền bị broker chặn. Test cũng kiểm API remote và WS khi thiếu phiên/sai origin. Sai mật khẩu riêng và giới hạn subscribe từng topic chưa có ca M4. |
| 2 | Envelope validation | PARTIALLY_COVERED | Ca clock thử nonce không phải UUID và device khác rồi kiểm phản hồi hợp lệ. E2E dùng packet chuẩn. Chưa ma trận JSON sai kiểu, thiếu field, sai version, retained hoặc quá kích thước cho các topic thường. |
| 3 | Device ID | PARTIALLY_COVERED | Clock thử `device_id` OTHER trên topic của SIM-TEST, ACL từ chối topic của OTHER. Chưa kiểm riêng mismatch giữa topic và body trên heartbeat, scan hoặc ACK thuộc phiên hợp lệ. |
| 4 | Connection ID | PARTIALLY_COVERED | Clock so phản hồi khớp UUID của request và E2E có phiên hồi phục. Chưa gửi packet có connection ID của phiên cũ/mismatch và khẳng định bị loại. |
| 5 | Timestamp validation | PARTIALLY_COVERED | Clock test kiểm timestamp response nằm giữa lúc gửi/nhận. Policy test kiểm old door observation không rollback trạng thái, simulator test có expiry/drift. Chưa assertion riêng cho packet MQTT lệch quá ±5s, naive time và biên ±5s. |
| 6 | Heartbeat và stale | COVERED_AND_PASS | E2E chờ online, policy ACK, projection; disconnect vượt TTL test thì offline, reconnect hồi phục. |
| 7 | Clock challenge và HMAC | COVERED_AND_PASS | `test_clock_challenge_before_heartbeat` kiểm payload có nonce, phiên và chữ ký đúng, QoS 1, không retain, expiry ≤2s và snapshot chưa đổi. Thử endpoint backend và broker. Clock client Arduino chưa có trong phạm vi. |
| 8 | Policy signature | COVERED_AND_PASS | E2E có policy sync/ACK thật. Simulator unit test chấp nhận cache ký đúng và từ chối sau khi payload trong SQLite bị sửa. Arduino verify HMAC chưa thử. |
| 9 | Policy version và expiry | COVERED_AND_PASS | Hai ca simulator kiểm replay version không khôi phục clock trust, version mới hợp lệ, cache hết lease và đồng hồ drift. |
| 10 | Access request/response | COVERED_AND_PASS | E2E xác nhận GRANTED, ngoài lịch, unknown và lockout; kiểm telemetry và log. Policy test kiểm ID replay, xung đột và kiểm lại quyền. |
| 11 | Command ACK và timeout | COVERED_AND_PASS | E2E kiểm EXECUTED, FAILED ở enroll, ACK_TIMEOUT khi thiết bị bỏ xử lý và chốt không mở. Simulator unit kiểm lệnh hết hạn. Transition ACCEPTED riêng chưa có assertion. |
| 12 | Duplicate hoặc late ACK | NOT_COVERED | Không có ca gửi ACK thực thi trùng hoặc đến sau TIMEOUT rồi kiểm command, audit/mapping không đổi. Retry HTTP, duplicate command ở simulator và `events/ack` thất lạc là ba tình huống riêng đã có test. |
| 13 | Enrollment mapping và failure | COVERED_AND_PASS | E2E fail thì thiếu mapping, thành công mới map hai slot, slot trùng bị từ chối. Dữ liệu là slot giả của simulator. |
| 14 | Offline policy | COVERED_AND_PASS | E2E quét offline dưới policy trong hạn. Unit kiểm cache/chữ ký/clock, deny/dual và biên lịch. |
| 15 | Persistent queue | COVERED_AND_PASS | E2E giữ SQLite qua restart. Unit kiểm queue đầy và fail-secure. NVS Arduino nằm ngoài baseline. |
| 16 | Re-sync khi mất ACK | COVERED_AND_PASS | E2E đặt `drop_sync_ack=True`, log vẫn đúng một dòng và queue giữ nguyên đến lúc nhận ACK. |
| 17 | Idempotency | COVERED_AND_PASS | Access request cùng ID, collision và revalidation trong policy tests. E2E kiểm retry HTTP lệnh cùng ID và replay event offline. Unit kiểm command receipt chống tác động hai lần. Duplicate/late ACK của command vẫn hở như hàng 12. |
| 18 | Remote command không replay sau reconnect | PARTIALLY_COVERED | E2E kiểm remote offline bị từ chối, command không ACK thì timeout, simulator trở lại ở trạng thái khóa. Unit kiểm command hết hạn, mock kiểm ngắt kết nối rồi không phát lại. Chưa có ca MQTT tạo command đang inflight đúng lúc ngắt phiên rồi quan sát qua reconnect. |

E2E cũng kiểm audit remote, dual hai user, lockdown và risk HIGH nâng mode. Log từ `clock/request` bị reject xuất hiện trong test challenge và phù hợp gói âm tính được fixture gửi. Chưa dùng một log cảnh báo làm bằng chứng cho toàn bộ trường hợp validate envelope.

## 5. Ma trận 13 kịch bản DOCX v1.1

Cột lịch sử lấy từ [TEST_PLAN](docs/TEST_PLAN.md#L5) và [PROGRESS](docs/PROGRESS.md#L64). Mọi PASS của kỳ này giới hạn trong các assertion mô tả bên dưới. Các hàng cùng dẫn E2E là các đoạn khác nhau trong **một** pytest, không cộng thêm test vào tổng.

| SC | Nội dung DOCX | Test hiện tại | Lịch sử | Lần này và phạm vi mô phỏng | Cần làm trên ESP32 thật |
|---|---|---|---|---|---|
| SC-01 | User có quyền, đúng lịch, mở cửa và ghi GRANTED | `test_mqtt.py:214–218` E2E + `test_policy.py:69` `test_valid_scan_outside_schedule_and_unknown_are_auditable` | PASS Python | **PASS** · Slot giả, actuator UNLOCKED, reed vẫn CLOSED, log GRANTED và tự khóa. UI Chrome được kiểm riêng. | AS608 nhận đúng mẫu, servo thật, reed và log/dashboard đối chiếu. |
| SC-02 | Mẫu đúng nhưng ngoài lịch, không mở | `test_mqtt.py:220–224` E2E + `test_policy.py:69` | PASS Python | **PASS** · Đổi ngày của slot mẫu, nhận OUTSIDE_SCHEDULE. | Dùng mẫu đã đăng ký, đối chiếu lịch ICT và chốt giữ khóa. |
| SC-03 | Vân tay lạ bị từ chối và tăng failed attempts | `test_mqtt.py:223,315–324` E2E + `test_policy.py:69,180` | PASS Python | **PASS** · Null slot nhận UNKNOWN_FINGERPRINT. Tác động bộ đếm được thể hiện qua chuỗi dẫn đến cooldown trong SC-04. | Test ngón chưa enroll và phân biệt lỗi UART/cảm biến với không khớp. |
| SC-04 | Sai liên tiếp đạt ngưỡng, buzzer/cooldown và alert | `test_mqtt.py:315–324` E2E + `test_policy.py:180` `test_failed_attempts_elevate_and_link_evidence` | PASS Python | **PASS** · Ba lần unknown, lần sau DEVICE_LOCKOUT, đếm buzzer mô phỏng và cảnh báo. | Đồng bộ ngưỡng demo, xác nhận còi vật lý, cooldown và alert từ lần quét thật. |
| SC-05 | Giữ cửa mở quá lâu, đóng cửa thì resolve | `test_mqtt.py:297–313` E2E + `test_policy.py:229,253` | PASS Python | **PASS** · Sensor OPEN/CLOSED mô phỏng, timer 20s backend và resolve theo snapshot. | Xác nhận MC-38, thời gian thực và resolve từ tín hiệu cửa đóng. |
| SC-06 | Quyền tạm trong khoảng và hết hạn | `test_mqtt.py:238–254` E2E + `test_policy.py:137` `test_temporary_api_requires_mapping_and_honors_revocation` | PASS Python | **PASS** · Khoảng thời gian rút ngắn trong test; grant rồi TEMP_ACCESS_EXPIRED, có kiểm logic biên/cấp thu hồi riêng. | Chạy bằng giờ Việt Nam trên mẫu thật và thử thu hồi. |
| SC-07 | Remote mở, audit admin, auto-lock | `test_mqtt.py:261–278` E2E | PASS Python | **PASS** · API tới MQTT, ACK EXECUTED, audit admin, projection và relock; có ca mất ACK. | Kiểm servo đạt vị trí, ACK, auto-lock và log admin đúng. |
| SC-08 | Mất Wi-Fi sau đồng bộ policy, stale, xử lý offline | `test_mqtt.py:280–295` E2E | PASS Python | **PASS** · Ngắt MQTT với TTL test 3s, snapshot offline, chặn remote và dùng cache hợp lệ. | Cắt Wi-Fi board, kiểm trạng thái stale, hành vi trong và sau khi hết lease. |
| SC-09 | Hai user hợp lệ khác nhau mới mở và ghi hai approver | `test_mqtt.py:226–232` E2E + `test_policy.py:108` `test_dual_needs_distinct_people_with_valid_policy` | PASS Python | **PASS** · Hai user qua slot giả, bước một chờ và bước hai grant, log có hai ID. | Hai người quét thật trong cửa sổ, khóa giữ nguyên cho đến người thứ hai. |
| SC-10 | Một người quét hai lần không tự xác nhận | `test_mqtt.py:228–230` E2E + `test_policy.py:108,123` | PASS Python | **PASS** · Lặp A vẫn chờ và khóa. Policy test kiểm hai slot cùng user và hết hạn. | Thử cùng người/cùng slot và hai ngón cùng user, quan sát timeout. |
| SC-11 | Risk HIGH nâng ELEVATED và áp rule | `test_mqtt.py:315–324` E2E + `test_policy.py:180,205` | PASS Python | **PASS** · HIGH có evidence, mode ELEVATED; policy test kiểm yêu cầu chờ sau cooldown. | Gây chuỗi deny từ AS608, đối chiếu alert/evidence và kiểm board áp mode. |
| SC-12 | Admin bật LOCKDOWN, user thường bị chặn và có audit | `test_mqtt.py:233–235` E2E + `test_policy.py:161` + `backend.spec.ts:56` Chrome API | PASS Python/API | **PASS** · Scan/remote bị LOCKDOWN_ACTIVE, Chrome kiểm persistent mode và audit. | Quét ngón đã lưu và thử remote trong LOCKDOWN, kiểm chốt và audit. |
| SC-13 | Tái đồng bộ đúng một lần theo event ID | `test_mqtt.py:283–295` E2E | PASS Python | **PASS** · Restart giữ SQLite, retry vì mất events/ack, PostgreSQL giữ một record, queue giảm khi ACK. | Thử tắt mạng, restart hoặc mất nguồn với queue NVS, đối chiếu event ID và ACK. |

**Nghiệm thu board cho cả 13 SC · NOT RUN / NEED_VERIFICATION.** M5.2 giữ nguyên mô hình test: lịch có thể dùng fixture, reed và actuator được mô phỏng, browser API có DB thật với MQTT tắt, và E2E MQTT dùng FastAPI TestClient. Cần kết hợp các lớp trên board khi có hardware profile.

## 6. Lỗi, cảnh báo và việc còn lại

| Hạng mục | Xử lý và tác động |
|---|---|
| Docker CLI trong sandbox | Lượt kiểm đầu báo access denied ở `docker_engine` và không đọc được Docker config cá nhân. Chạy lại có cấp quyền cho Docker status và hai service test. Engine/Compose và status sau đó đạt. |
| Test M2 skip MQTT | Đúng phạm vi M2. Sau đó chạy đủ marker `mqtt` bằng M4. Kết quả cuối ba ca MQTT đều PASS. |
| Starlette TestClient cảnh báo `httpx` | Deprecation warning ở các lượt backend. Lockfile giữ nguyên. TV1 có thể đánh giá tương thích khi nâng dependency theo kế hoạch riêng. |
| Pytest cache tại workspace | M4 gặp WinError 5 khi tạo `.pytest_cache/v/cache`. M4 vẫn hoàn tất 19+3+6 ca và exit 0. Warning ảnh hưởng dữ liệu cache runner, kết quả assertion đã hiện trong output. |
| Playwright `NO_COLOR` bị `FORCE_COLOR` ghi đè | Cảnh báo màu terminal. Hai suite Chrome đạt. |
| Fixture test lặp lại | Test ghi hồ sơ, lệnh và log vào tmpfs test. Nếu chạy trên profile test đã dùng cho mục đích khác, kiểm tra baseline fixture và các cổng trước. Tránh chạy M2 và M4 cùng lúc trên DB test. |

Không thấy assertion thất bại trong lần chạy. Ba nhóm ưu tiên bổ sung sau M5.2:

1. **TV2 · MQTT contract.** Mở rộng các ca có kiểm soát cho envelope thiếu/sai trường, timestamp tại biên và phiên cũ theo bảng mục 4. Kiểm kết quả bằng projection, log và trạng thái command. Cân nhắc test riêng cho thông tin xác thực sai và phạm vi subscribe.
2. **TV1 + TV2 · Command lifecycle.** Thêm ca integration nhận ACK trùng/muộn, đối chiếu command, audit và mapping. Thử mất kết nối lúc command đang chờ trước khi thiết bị nhận rồi xác minh không phát lại qua phiên mới.
3. **TV3 + TV2 · Nghiệm thu phần cứng.** Xác minh session/clock thật, AS608, timeout enrollment, GPIO/nguồn, NVS queue, mất nguồn, độ trễ và egress. Liên kết vào các SC tương ứng khi phần cứng sẵn sàng.

## 7. Lệnh chạy lại toàn bộ regression

Chạy từ PowerShell ở repository root, Docker Engine đang chạy, có `.env` từ M5.1 và dependencies đã cài. Docker, build và Chrome có thể cần quyền trên môi trường sandbox. Dùng một tiến trình PowerShell mới, chỉ chạy lần lượt M2 rồi M4 trên cùng profile test.

```powershell
Set-Location -LiteralPath '<REPO_ROOT>'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

# Chỉ thay đổi biến của tiến trình PowerShell hiện tại.
Get-ChildItem Env: |
  Where-Object { $_.Name -match '^(TCP_LOCK_|VITE_TCP_LOCK_|DATABASE_URL$|TEST_DATABASE_URL$|APP_ENV$|PYTEST_ADDOPTS$)' } |
  ForEach-Object { [Environment]::SetEnvironmentVariable($_.Name, $null, 'Process') }
$env:TCP_LOCK_MQTT_ENABLED = '0'
$env:PYTEST_ADDOPTS = '-rA --tb=short'

docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile test up -d --wait postgres-test mosquitto-test
if ($LASTEXITCODE -ne 0) { throw 'Test infrastructure failed' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tcp-lock-Infra\scripts\test-m2.ps1
if ($LASTEXITCODE -ne 0) { throw 'M2 regression failed' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tcp-lock-Infra\scripts\test-m4.ps1
if ($LASTEXITCODE -ne 0) { throw 'M4 regression failed' }

Push-Location tcp-lock-Frontend
try {
    foreach ($task in @('lint','typecheck','test','build','test:ui')) {
        npm.cmd run $task
        if ($LASTEXITCODE -ne 0) { throw "Frontend task failed: $task" }
    }
} finally { Pop-Location }
```

M2 đã chạy `build:api` và `test:ui:api` với test DB, nên vòng frontend cuối chỉ bổ sung các lệnh còn lại. Xác minh lại schema khi cần bằng dot-source `. .\tcp-lock-Infra\scripts\mqtt-env.ps1 -Test` tại root rồi chạy `alembic current` và `alembic check` trong Backend bằng venv. Lưu dòng tổng kết, exit code và tên ca với commit. Lọc credentials và URL có mật khẩu trước khi chia sẻ log.

## 8. Git sau kiểm thử và điều kiện chuyển M5.3

| File / trạng thái sau | Nội dung |
|---|---|
| `?? M5_2_BASELINE_TEST_REPORT.md` | Báo cáo mới với kết quả, chứng cứ, lệnh tái hiện và khoảng trống. |
| `M README.md`, `M docs/PROGRESS.md` | Bổ sung liên kết và kết quả M5.2, giữ các dòng lịch sử M5.1. |
| `?? M5_1_SETUP_REPORT.md`, `?? PROJECT_HANDOVER.md`, `?? PROJECT_HANDOVER_UPDATE.md` | Có từ trước khi chạy và được giữ đúng nội dung. |
| Source, test, firmware, MQTT Contract và dependency lock | Không có diff. HEAD và branch giữ nguyên, staged diff rỗng. |
| Dữ liệu sinh từ test | Hai container test trên loopback, DB tmpfs có fixture, build `dist/` và `dist-api/`, output/cache test nằm trong ignore. Dữ liệu và service local của M5.1 được giữ. |

**Có thể chuyển sang M5.3 · Hardware Profile.** Baseline đã đạt và có lệnh tái hiện với test profile riêng. Bước kỹ thuật kế tiếp là chốt profile phần cứng cô lập với `SIM-001` và `SIM-TEST`, gồm Device ID/registry riêng, credential riêng, đường kết nối được phép, board/FQBN, version thư viện và sơ đồ GPIO đã xác minh với TV3. Dùng 44 ca chuẩn làm đường hồi quy khi chuẩn bị profile. Kiểm tra thêm session cũ, ACK trùng/muộn và lệnh đang chờ lúc reconnect trước khi nghiệm thu remote trên board. Việc tạo profile và chỉnh firmware thuộc M5.3.
