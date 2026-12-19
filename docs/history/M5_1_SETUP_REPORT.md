# M5.1 · Báo cáo dựng môi trường TCP Lock local

**Kết luận M5.1: PASS.** PostgreSQL, Mosquitto, FastAPI, frontend API mode và Python Simulator đã chạy cùng nhau trên loopback. Smoke test đã đi qua enroll giả lập, phân quyền và lịch, GRANTED, servo mô phỏng, log PostgreSQL, auto-lock, trạng thái cửa và reconnect. Chrome xác nhận dashboard hiển thị SIM-001 trực tuyến, nhận WebSocket và hiện dữ liệu demo.

## 1. Môi trường, commit và branch

| Hạng mục | Kết quả |
|---|---|
| Ngày kiểm tra | 06/12/2026, giờ Việt Nam. |
| Workspace | `<REPO_ROOT>`, Windows PowerShell. |
| Git | **PASS** · `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`. Trước khi bắt đầu chỉ có hai tài liệu bàn giao untracked và không có diff tracked. Branch đã tồn tại và được dùng trực tiếp. |
| Python / Node / npm | **PASS** · Python 3.13.6, Node.js 24.14.0, npm 11.9.0. |
| Docker Desktop | 4.65.0 theo thông tin người dùng. Phiên desktop GUI **NEED_VERIFICATION** riêng. |
| Docker Engine / Compose | **PASS** · Client/Engine 29.2.1, Compose v5.1.0. Truy cập daemon thành công sau khi chạy ngoài sandbox. `docker ps` ban đầu không có container đang chạy. |
| Cổng trước khi khởi động | **PASS** · Bind thử trên 127.0.0.1 thành công cho 55432, 18884, 18080, 5174, 55434 và 18885. Hai cổng cuối dành test profile, chưa bật trong M5.1. |
| Cấu hình và dependency ban đầu | `.env`, backend `.venv` và frontend `node_modules` chưa tồn tại. Dùng lockfile có sẵn của backend và frontend. Simulator dùng Python venv backend vì các gói chạy simulator đã có trong lockfile backend. |

Đối chiếu [AGENTS](AGENTS.md), [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx), [bàn giao cập nhật](PROJECT_HANDOVER_UPDATE.md), README từng thành phần, tài liệu kiến trúc, quyết định, MQTT, kế hoạch và tiến độ. Lát cắt thử dùng đúng rule hiện có, gồm lịch ICT, log theo request ID, cửa và chốt độc lập, stale khi mất heartbeat. Bằng chứng từ Arduino và nghiệm thu đủ 19 UC nằm ngoài phạm vi lần chạy này.

## 2. Các bước thực hiện và cấu hình tạo mới

1. Từ `.env.example`, tạo `.env` mới bằng chế độ tạo độc quyền và điền mật khẩu DB/Admin ngẫu nhiên, URL-safe, sinh bằng `secrets.token_urlsafe(32)`. Chạy `python -B tcp-lock-Infra/scripts/init-m4-env.py` để tạo thêm sáu giá trị MQTT/HMAC cho local/test. **PASS** · File nằm trong Git ignore và không in giá trị. Script `mqtt-env.ps1` tạo URL DB dùng trong tiến trình, chọn profile local và nạp credential. Dòng DATABASE_URL mẫu trong file không dùng để kết nối trực tiếp.
2. Bật PostgreSQL và Mosquitto bằng Compose profile `mqtt`. **PASS** · Compose pull hai image, tạo network local và volume `tcp-lock-local_pgdata` cho lần dựng này. Dữ liệu backend nằm trong volume đó.
3. Dùng `python -m venv .venv` trong backend và cài `requirements.lock`. **PASS** · Pip check ổn. Nạp env bằng script dự án, chạy migration/schema check, tạo `admin` bằng `app.cli create-admin` với mật khẩu từ `.env` truyền riêng qua biến tiến trình, rồi bỏ biến sau khi chạy CLI. Tài khoản `admin` đăng nhập được từ API và Chrome.
4. Chạy Uvicorn tại 127.0.0.1:18080 và `npm ci` trong frontend. Dùng `dev:api` tại 127.0.0.1:5174 với proxy mặc định. **PASS** · Chrome mở trang có nhãn “Kết nối API”, lấy snapshot và nhận sự kiện WebSocket.
5. Chạy smoke bằng simulator Python thật trên `SIM-001` / `DOOR-001`. Sau khi smoke hoàn tất và đóng instance của test, mở console `python -m tcp_lock_sim` với cùng SQLite mặc định. **PASS** · `status` trên console trả về online, CLOSED, LOCKED và đã nhận policy.

## 3. Container và dịch vụ

| Thành phần | Endpoint / tên | Trạng thái và cách xác minh |
|---|---|---|
| PostgreSQL | `tcp-lock-local-postgres-1`, 127.0.0.1:55432 → 5432, DB `tcp_lock` | **PASS** · Container `healthy`, `pg_isready` báo sẵn sàng, `SHOW server_version` trả **17.12**. Log đã lọc xác nhận DB sẵn sàng. Alembic `0004 (head)`, `alembic check` không thấy thay đổi schema cần migration. SELECT đọc đúng một access log theo ID. |
| Mosquitto | `tcp-lock-local-mosquitto-1`, 127.0.0.1:18884 → 1883, image `eclipse-mosquitto:2.0.22` | **PASS** · Container Up, broker chấp nhận credential đúng của SIM-001 và backend. Phiên anonymous và sai mật khẩu bị từ chối. ACL trả lỗi khi SIM-001 thử ghi bản heartbeat rỗng sang topic thiết bị khác thuộc môi trường lab local. Không in log thô. Broker chỉ cấu hình log warning/error, lần lọc startup chưa thấy dòng banner Mosquitto. Xác nhận broker dựa trên phiên MQTT thực tế. |
| FastAPI | 127.0.0.1:18080 | **PASS** · Uvicorn báo startup complete. `GET /api/health` trả 200, Swagger `/api/docs` và OpenAPI `/api/openapi.json` truy cập được. Snapshot trả 401 khi vô danh, trả dữ liệu sau login. Bridge nhận heartbeat và lưu policy ACK từ simulator. |
| Frontend | 127.0.0.1:5174 | **PASS** · Vite 7.3.8 mode `api`, `/api/health` đi qua proxy. Chrome headless login thành công, nhận snapshot và WebSocket invalidate, hiện SIM-001/Python Simulator, trực tuyến, chốt đã khóa và dòng log demo. |
| Python Simulator | `SIM-001`, `DOOR-001`, broker 18884 | **PASS** · Test chạy class `Simulator` trực tiếp qua Mosquitto, với SQLite `tcp-lock-Simulator/data/simulator.sqlite3`. Sau test, console thực báo `online=true`, `position=CLOSED`, `actuator=LOCKED`, policy version 5 tại thời điểm hỏi và queue 0. Version thay đổi theo heartbeat. |
| Profile test, Arduino, cloud | — | **NOT RUN** · Smoke không cần khởi động DB/broker test riêng. Chưa flash board, chạy firmware hoặc deploy cloud. |

## 4. Kiểm thử tích hợp cơ bản

Các bước sau do smoke script tạm điều khiển qua REST/WS của Vite và API lớp Simulator thật, dùng một hồ sơ demo mới trên database local vừa dựng, không sửa hay xóa hồ sơ có sẵn. Dùng đồng hồ Việt Nam tại lúc chạy để tạo lịch đang hiệu lực. Log/snapshot xác nhận kết quả server. Một lượt Chrome độc lập kiểm tra hiển thị bằng chính dữ liệu đã lưu.

| # | Kiểm tra | Kết quả và bằng chứng |
|---|---|---|
| 1 | Simulator xác thực MQTT | **PASS** · SIM-001 connect/subscribe và bắt đầu nhận policy qua broker thật. Các probe auth/ACL ở mục 3 xác nhận guard. |
| 2 | Backend nhận heartbeat | **PASS** · Snapshot `lastSeen` có dữ liệu với device SIM-001. |
| 3 | Dashboard Online | **PASS** · Snapshot có `online=true`. Chrome hiện “Trực tuyến” và nhãn Python Simulator. |
| 4 | Policy sync và ACK | **PASS** · Lúc đầu policy version 1 ở simulator khớp `policyVersion` đã ACK ở backend. Reconnect nhận version mới. |
| 5 | Enroll fingerprint giả lập | **PASS** · `POST .../commands/enroll` trả 202. Snapshot chuyển `EXECUTED` và có mapping slot **12** cho người demo mã `M51-BE7E4BEB`. |
| 6 | Quyền và lịch | **PASS** · API lưu Allow, tạo lịch và snapshot đọc lại được. Cửa sổ khi chạy **16:20–16:50 ICT**. |
| 7 | Quét ID có lịch | **PASS** · `sim.scan(12)` gửi yêu cầu trên MQTT tới backend. |
| 8 | Quyết định backend | **PASS** · Simulator nhận GRANTED / ACCESS_GRANTED đúng request ID. |
| 9 | Chốt mô phỏng mở | **PASS** · Simulator và snapshot báo UNLOCKED trong khi reed vẫn CLOSED. |
| 10 | Access log PostgreSQL | **PASS** · REST log và SELECT theo `event_id=293d57fe-0f95-434c-976b-583cb6d3c056`, SIM-001; đúng một dòng GRANTED / ACCESS_GRANTED. Chrome hiện người demo trong log gần đây. |
| 11 | Auto-lock | **PASS** · Simulator và snapshot về LOCKED sau khoảng 5 giây. Smoke quan sát 5,25s tính từ lúc phát yêu cầu quét đến lúc hai nơi cùng báo khóa. Đây là quan sát điều phối, không dùng làm số đo NFR. |
| 12 | Reed OPEN/CLOSED | **PASS** · Gọi `sim.sensor()` cho từng trạng thái, nhận WS invalidate qua Vite và REST xác nhận giá trị; chốt giữ LOCKED. |
| 13 | Ngắt rồi nối lại | **PASS** · Ngắt MQTT của simulator, chờ qua heartbeat TTL mặc định để snapshot báo offline. Kết nối lại nhận heartbeat/policy ACK và có audit `DEVICE_RECOVERED`. |

**Phân loại bằng chứng.** Docker ps, pg_isready, kết quả Alembic và simulator `status` là quan sát từ tiến trình đang chạy. MQTT, đăng nhập, WebSocket, API, DB và chuỗi luồng 1–13 được kiểm bằng smoke tự động. Các hành vi ngoài bảng như thử lệnh remote, đồng bộ queue sau mất ACK, dual, lockdown và resilience lấy từ code/kết quả trước đây; trạng thái của **lần chạy này** là **NOT RUN**. “UNLOCKED” chỉ là actuator Python.

## 5. Lệnh đã thực hiện và lỗi gặp phải

| Lệnh hoặc thao tác | Kết quả |
|---|---|
| `git status --short`, `git branch --show-current`, `git log -3 --oneline`, `git check-ignore .env` | **PASS** · Branch, HEAD và file secret được kiểm. |
| `python --version`, `node --version`, `npm.cmd --version`, `docker version --format ...`, `docker compose version`, `docker ps --format ...` | **PASS** sau khi cấp quyền Docker. Lượt đầu **FAIL** vì sandbox chặn truy cập `docker_engine` qua named pipe. |
| Python socket bind thử cổng, tạo .env từ example và `python -B tcp-lock-Infra/scripts/init-m4-env.py` | **PASS**. |
| `docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d --wait postgres mosquitto` | **PASS**. |
| Compose `ps`, `logs --no-color --tail 70 postgres mosquitto` được lọc trong tiến trình, `exec -T postgres pg_isready -U tcp_lock -d tcp_lock`, `psql ... 'show server_version'` | **PASS** · Chỉ in trạng thái tổng hợp và version, không in output secret. |
| `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force`, dot-source `mqtt-env.ps1` | **PASS** sau khi thiết lập policy riêng cho tiến trình. Lượt đầu **FAIL** vì Windows chặn chạy script. Kiểm tra lại bằng giá trị cấu hình không nhạy cảm và kết nối thực tế. |
| `python -m venv .venv`, `.\.venv\Scripts\python.exe -m pip --disable-pip-version-check install --no-cache-dir -r requirements.lock` | **PASS** ngoài sandbox. Lượt đầu **FAIL** với WinError 10013, pip báo không thấy package do socket bị cấm. Không đổi version. |
| Backend venv `-m pip check`, `-m alembic upgrade head`, `-m alembic current`, `-m alembic check`, `-m app.cli create-admin admin` | **PASS**. |
| Backend venv `-m ruff check app alembic tests ../tcp-lock-Simulator/src ../tcp-lock-Simulator/tests` | **PASS**. Một lệnh health Python `-c` kế sau bị **FAIL** do quoting của PowerShell. Smoke script đã thay thế và health trả đúng 200. |
| Backend venv `-B -m uvicorn app.main:app --host 127.0.0.1 --port 18080` | **PASS**. |
| `npm.cmd ci --no-audit --no-fund --fetch-retries=1 --cache <TEMP cache>` | **PASS**, cài 472 package. Lượt đầu có EACCES trong sandbox và đã dừng trước lần chạy lại. npm cảnh báo một số package đã deprecated. Chưa chạy audit và không thay lockfile. |
| `npm.cmd run lint`, `npm.cmd run build:api`, `npm.cmd run dev:api -- --port 5174 --strictPort` | **PASS** · ESLint, TypeScript qua build, Vite API build và dev server. Build/dev ban đầu **FAIL** vì esbuild không đọc được thư mục cha trong sandbox, chạy lại có quyền thì đạt. |
| Backend venv `-B -u <TEMP>\tcp-lock-m51-smoke.py`, `PYTHONPATH` trỏ vào simulator | **PASS** · Script tạm dùng HTTPX, Paho, WebSocket, psycopg và class Simulator đang có. Exit 0. |
| `Get-Content -Raw -Encoding UTF8 <TEMP>\tcp-lock-m51-browser.mjs \| node --input-type=module -` | **PASS** sau khi đặt `$OutputEncoding` UTF-8 trong PowerShell. Lượt đầu **FAIL** do pipeline làm hỏng selector tiếng Việt, backend vẫn ghi login/snapshot thành công và chấp nhận WS. |
| Backend venv `-B -u -m tcp_lock_sim` từ thư mục Simulator, nhập `status` | **PASS**. |
| `test-m2.ps1`, `test-m4.ps1` toàn bộ và nghiệm thu đủ 19 UC/13 SC | **NOT RUN**. Phạm vi M5.2 và các mốc phần cứng sau. |

## 6. Hướng dẫn khởi động lại

Sau reboot, mở Docker Desktop và chờ Engine sẵn sàng. Hai container đang chạy sau lần setup, còn ba tiến trình ứng dụng đã được quan sát trong phiên Codex. Việc các tiến trình ứng dụng còn sống sau khi đóng phiên là **NEED_VERIFICATION**. Mở các terminal dưới đây nếu dịch vụ đã dừng. Duy trì Terminal 2, 3 và 4. Chạy một simulator cho SIM-001. Nếu cổng còn bận, kiểm tra tiến trình đã chạy trước khi khởi động bản nữa.

### Terminal 1 · Repository root · Docker Compose

PowerShell:

```powershell
Set-Location -LiteralPath '<REPO_ROOT>'
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d --wait postgres mosquitto
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt ps
```

CMD:

```cmd
cd /d <REPO_ROOT>
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d --wait postgres mosquitto
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt ps
```

Giữ `.env` hiện tại để đúng password của DB đã khởi tạo. Khi clone mới và chưa có volume, tạo `.env` từ example, đặt DB password riêng trong editor, rồi chạy `python tcp-lock-Infra/scripts/init-m4-env.py` từ root. Các lệnh cài lại dependency chỉ cần khi venv hoặc node_modules chưa có. Xem [Backend README](tcp-lock-Backend/README.md) và [Infra README](tcp-lock-Infra/README.md).

### Terminal 2 · FastAPI · Từ root rồi vào Backend

PowerShell:

```powershell
Set-Location -LiteralPath '<REPO_ROOT>'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
. .\tcp-lock-Infra\scripts\mqtt-env.ps1
Set-Location tcp-lock-Backend
.\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18080
```

Từ CMD, vào root bằng `cd /d ...`, mở `powershell.exe -NoProfile -ExecutionPolicy Bypass` rồi dán các lệnh từ bước dot-source. Nạp biến và chạy Uvicorn trong cùng shell.

Tài khoản local `admin` đã tạo. Đọc riêng giá trị `TCP_LOCK_ADMIN_PASSWORD` trong editor local để đăng nhập. Với database mới hoặc muốn tạo tài khoản local khác, chạy `.\.venv\Scripts\python.exe -m app.cli create-admin <tên-admin>` trong Backend sau khi nạp env. Nhập mật khẩu ở prompt ẩn, dùng tên mới nếu tài khoản cũ đã tồn tại. Kiểm tra [health](http://127.0.0.1:18080/api/health) và [Swagger](http://127.0.0.1:18080/api/docs).

### Terminal 3 · Vite · Trong Frontend

PowerShell:

```powershell
Set-Location -LiteralPath '<REPO_ROOT>\tcp-lock-Frontend'
npm.cmd run dev:api -- --port 5174 --strictPort
```

CMD:

```cmd
cd /d <REPO_ROOT>\tcp-lock-Frontend
npm.cmd run dev:api -- --port 5174 --strictPort
```

Nếu chưa có `node_modules`, chạy `npm.cmd ci` trong thư mục này trước. Mở [dashboard](http://127.0.0.1:5174/), đăng nhập và kiểm tra nhãn “Kết nối API”.

### Terminal 4 · Python Simulator · Từ root rồi vào Simulator

PowerShell:

```powershell
Set-Location -LiteralPath '<REPO_ROOT>'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
. .\tcp-lock-Infra\scripts\mqtt-env.ps1
$env:PYTHONPATH = Join-Path $TcpLockRoot 'tcp-lock-Simulator/src'
Set-Location tcp-lock-Simulator
..\tcp-lock-Backend\.venv\Scripts\python.exe -m tcp_lock_sim
```

Từ CMD, vào root bằng `cd /d ...`, mở `powershell.exe -NoProfile -ExecutionPolicy Bypass`, sau đó dán từ bước dot-source. Trong console chạy `status`, `open`, `close`, `offline`, `online`. Để quét hợp lệ lần nữa, sửa lịch của `M51-BE7E4BEB` cho bao trùm giờ ICT hiện tại rồi chạy `scan 12`. Lịch smoke là cửa sổ ngắn. Có thể tạo hồ sơ mới và chọn slot trống để thực hành enrollment. Kết thúc simulator bằng `quit`, backend/frontend bằng Ctrl+C trong terminal tương ứng.

## 7. File tạo mới, thay đổi và việc tiếp theo

| File hoặc dữ liệu | Phạm vi |
|---|---|
| `M5_1_SETUP_REPORT.md` | Tài liệu mới này. |
| `README.md`, `docs/PROGRESS.md` | Thêm liên kết hướng dẫn và kết quả M5.1 theo quy tắc cập nhật milestone. |
| `.env` | Config local tạo từ example, chứa credential, Git ignore. |
| `tcp-lock-Backend/.venv/`, `tcp-lock-Frontend/node_modules/`, `tcp-lock-Frontend/dist-api/` | Dependency và build output local, Git ignore. |
| `tcp-lock-Simulator/data/simulator.sqlite3` và file WAL/SHM nếu có | Cache và trạng thái giả lập local, Git ignore. |
| Docker volume `tcp-lock-local_pgdata` | PostgreSQL volume có schema, admin, hồ sơ demo, slot, quyền, lịch, access/audit log. |
| Hai script smoke và cache npm trong TEMP | Dùng trong phiên kiểm tra, nằm ngoài source repo. |

Cả hai file bàn giao cũ và DOCX giữ nguyên nội dung. HEAD giữ nguyên và không có thay đổi firmware, code, Compose, MQTT Contract hay lockfile. Cổng chỉ dùng loopback.

**Còn lại cho M5.2:** dựng profile test riêng, chạy regression M2/M4 và tổng hợp kết quả từ cùng commit. Mở rộng các ca theo hợp đồng về ACL, expiry/ACK, mất kết nối, policy và queue nếu nằm trong kế hoạch M5.2. Tách kết quả Python khỏi các ca Arduino. Cảnh báo deprecated của npm cần đánh giá riêng với lockfile hiện tại. Chưa có bằng chứng audit dependency mới trong M5.1.
