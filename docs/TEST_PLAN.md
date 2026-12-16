# Nghiệm thu TCP Lock

Kết quả dưới đây là M4 với Python Simulator, Mosquitto 2.0.22 và PostgreSQL 17.11 trên loopback. Wokwi và thiết bị thật vẫn chờ nghiệm thu. Xem [PROGRESS.md](PROGRESS.md#m4--30112026) để biết lệnh và số test.

| SC | Kịch bản | Bằng chứng kiểm tra ở Python M4 | Kết quả |
|---|---|---|---|
| SC-01 | Truy cập hợp lệ | Quét slot hợp lệ qua MQTT có GRANTED, log và chốt UNLOCKED, cửa vẫn CLOSED | PASS |
| SC-02 | Ngoài lịch | Slot đúng và ngày ngoài lịch nhận DENIED/OUTSIDE_SCHEDULE | PASS |
| SC-03 | Vân tay lạ | Slot null nhận DENIED/UNKNOWN_FINGERPRINT | PASS |
| SC-04 | Sai liên tiếp | Ba lần sai liên tiếp tạo cảnh báo, buzzer mô phỏng và DEVICE_LOCKOUT | PASS |
| SC-05 | Cửa mở lâu | OPEN vượt 20 giây tạo DOOR_LEFT_OPEN, telemetry CLOSED giải quyết cảnh báo | PASS |
| SC-06 | Quyền tạm thời | GRANTED trong khoảng hiệu lực, DENIED/TEMP_ACCESS_EXPIRED sau hạn | PASS |
| SC-07 | Mở khóa từ xa | ACK EXECUTED, audit REMOTE_UNLOCK_BY_ADMIN, telemetry mở chốt rồi tự khóa | PASS |
| SC-08 | Thiết bị offline | Ngắt MQTT, vượt ngưỡng heartbeat test, API báo offline, lệnh từ xa bị từ chối và quét với cache hợp lệ thực thi tại thiết bị ảo | PASS |
| SC-09 | Dual | Hai người khác nhau xác nhận, GRANTED ghi đủ hai ID | PASS |
| SC-10 | Tự xác nhận | Lặp cùng người vẫn PENDING, chốt giữ LOCKED đến khi có người thứ hai | PASS |
| SC-11 | Adaptive security | HIGH có điểm và sự kiện nguồn, chế độ chuyển ELEVATED | PASS |
| SC-12 | Lockdown | Bật phong tỏa qua API, chặn quét và mở từ xa. Chrome xác nhận thay đổi tồn tại sau tải lại và có audit | PASS |
| SC-13 | Đồng bộ sau mất mạng | Log SQLite còn sau khi khởi động lại simulator. Giả lập mất ACK khiến gửi lại. PostgreSQL giữ đúng một bản ghi và queue chỉ giảm sau ACK | PASS |

Các ca bổ sung đã chạy bao gồm timeout ACK, lệnh trùng, enrollment lỗi và slot trùng, MQTT từ chối anonymous và ghi ngoài ACL, WebSocket thiếu phiên hoặc sai origin, cache hết hạn/bị sửa, sai đồng hồ và queue đầy. Biên lịch, deny, user disabled và timeout dual được kiểm tra ở lớp policy. Cài đặt thiết bị, cảm biến sinh trắc học, buzzer vật lý, Wi-Fi thật và egress thuộc các mốc tích hợp phần cứng.

Mẫu cuối trên loopback đo **0,071 giây** từ quét đến quyết định Python, **0,454 giây** từ báo cảm biến đến WebSocket/API và **0,339 giây** từ nhấn gửi lệnh đến khi Chrome thấy ACK. Đây là ba mẫu của ba phép đo riêng. Đo phân bố độ trễ trên Wokwi và thiết bị thật ở các mốc sau.

## M5 · Wokwi

Build ESP32, đối chiếu layout flash, lint sơ đồ và kiểm thử policy trên host đã đạt. Probe Python qua broker riêng xác minh challenge thời gian và policy có chữ ký. Trong Chrome, dashboard nhận snapshot của `DOOR-WOKWI` ở trạng thái ngoại tuyến và vô hiệu hóa mở từ xa. Test `test_clock_challenge_before_heartbeat` chạy qua broker test và PostgreSQL, bao phủ payload sai định danh hoặc nonce, chữ ký, hạn phản hồi và snapshot giữ nguyên trước heartbeat. Test ACL xác minh thiết bị không có quyền ghi `clock/request` của thiết bị khác hoặc tự ghi `clock/response`.

- **PASS Wokwi Web:** boot khóa trên `wokwi-esp32-devkit-v1`, LCD 1602 I²C hiển thị `Door locked` / `Offline`, `Access denied` / `Door locked` khi từ chối quét, `TCP-Lock` / `WiFi connecting` khi kết nối Wi-Fi; nút Exit, servo/LED, cảm biến cửa, auto-lock chờ cửa đóng, buzzer cửa mở lâu và mở khi chốt khóa, giữ sự kiện trong NVS qua restart.
- **PASS biên dịch & lint `wokwi-as608`:** `build.ps1 -Target wokwi-as608` biên dịch firmware (`MockFingerprint = false`) và custom chip `as608.chip.c` → `as608.chip.wasm`, `wokwi-cli lint` đạt; `edge_test.cpp` kiểm tra đóng gói/checksum/giải mã gói AS608; backend `test_as608.py` kiểm tra `ENROLL` (TTL 60 s), `DELETE_FINGERPRINT` (TTL 10 s), mapping theo thiết bị và `RetiredFingerprint`.
- **PASS mạng ESP32 trên Chrome thường:** DevTools ghi Public Gateway WebSocket `101` (`wss://netwi.wokwi.com/`). Sketch riêng qua association, DHCP, DNS, TCP và HTTP `200`. Firmware `wokwi-esp32` ghi `WIFI GOT IP` và `TLS CLOCK READY` (lượt `m5-network`), và bản có LCD ghi `connected with Wokwi-GUEST` + `TLS CLOCK WAIT`. TLS với broker MQTT 5 và phiên end-to-end từ ESP32 vẫn chờ broker TLS demo được cấp quyền.
- **PASS EMQX Cloud Serverless & Wokwi Web kết nối TLS (01/12/2026):** xác thực MQTT 5 TLS 1.3 (`s84d2d9d.ala.asia-southeast1.emqxsl.com:8883`, `certs/emqxsl-ca.pem`, `backend`/`SIM-WOKWI` + 26 ACL Allow / Deny `#`) qua `emqx_probe.py`; Wokwi Web `wokwi-esp32` trên Chrome có giao diện hoàn tất `Wokwi-GUEST` → DHCP → SNTP `TLS CLOCK READY` → `Certificate validated` → `MQTT CONNECTED` → `CLOCK VERIFIED` → `POLICY APPLIED`, Web App hiện `Trực tuyến`.
- **PASS M5 thực tế (`wokwi-esp32` ↔ EMQX Cloud ↔ FastAPI ↔ PostgreSQL `tcp_lock_wokwi` ↔ Web App · 02/12/2026):** hoàn tất trọn bộ 14 bước liên tục (`ALL_M5_C_ACCEPTANCE_PASSED`) gồm **Remote Unlock**, **Remote Lock** (servo quay, LED đỏ/xanh, LCD 1602, Web App nhận ACK `EXECUTED`), **Slot 13** (`OUTSIDE_SCHEDULE`), **Slot 12** (`ACCESS_GRANTED` + tự khóa 5 s), **Unknown x3 + lần 4** (`UNKNOWN_FINGERPRINT` → `DEVICE_LOCKOUT` + `ELEVATED` + `MULTIPLE_FAILED_ATTEMPTS`/`RISK_HIGH`), nút **Exit** (`LOCAL_EGRESS` trong `audit_logs`), cảm biến cửa (`DOOR_OPEN_WHILE_LOCKED` + buzzer), **auto-lock chờ cửa đóng** + **`DOOR_LEFT_OPEN` >20 s** + tự resolve khi đóng cửa, **Pause Wokwi → `ACK_TIMEOUT`**, **`wifi off` → offline NVS queue (`queue=2`) → `wifi on` đồng bộ `OFFLINE` + `restart` phục hồi phiên mới**.
- **PASS Wokwi Custom Chip `wokwi-as608` qua EMQX Cloud (`wokwi-esp32/as608-1.2`, UART2 57600 bps · 02/12/2026):** `ALL_M5_D_AS608_MQTT_PASSED` gồm `AS608 READY capacity=300`, `finger=1` (Slot 12 `ACCESS_GRANTED`), **2-pass `ENROLL` Slot 14** (`EXECUTED`), nhận dạng `finger=3` → Slot 14 (`ACCESS_GRANTED`), **`DELETE_FINGERPRINT` Slot 14** (`EXECUTED`, lưu `retired_fingerprints`, `finger=3` → `UNKNOWN_FINGERPRINT`), tiêm lỗi **`fault=1` (`SENSOR_TIMEOUT`)**, **`fault=2` (`SENSOR_PACKET_ERROR`)** và phục hồi `READY`.
- **PASS cơ chế mở khóa bằng mã PIN (03/12/2026):** `tests/test_pin.py` (HMAC-SHA256 `pin_digest`, chặn trùng 409, không lộ bản rõ trên `/api/snapshot`, lockout 3 lần `UNKNOWN_PIN`, dual PIN1+PIN2, `policy.pins` ngoại tuyến, dedup `events/sync` với `auth_method='PIN'`), Vitest PIN (11/11), `edge_test.cpp` WASI (`pin_format`, `UNKNOWN_PIN`), Chrome API (`backend.spec.ts` `/pins` + audit `PIN_SET`/`PIN_REMOVED`), và E2E trực tiếp trên Wokwi Web `wokwi-as608` (`wokwi-membrane-keypad` bấm phím `12#`, `99*999#`, PIN hợp lệ `#` qua EMQX Cloud ↔ FastAPI ↔ PostgreSQL ↔ Web App `/logs`).
- **Ngoài phạm vi cần token cá nhân:** chạy headless scenario qua `wokwi-cli` vẫn cần `WOKWI_CLI_TOKEN` ([dashboard Wokwi CI](https://wokwi.com/dashboard/ci)). Kết quả SC phía trên thuộc Python Simulator.

Trong phiên nghiệm thu MQTT thật, ghi giờ bắt đầu UTC rồi kiểm tra lần lượt:

1. FastAPI nhận heartbeat từ phiên ESP32 đang mở. Serial có `MQTT CONNECTED`, `CLOCK VERIFIED`, `POLICY APPLIED`. Dashboard qua WebSocket hiện `SIM-WOKWI` online.
2. Khi cửa đóng, bấm Unlock rồi Lock trên web. Đối chiếu ảnh servo và LED, ACK `EXECUTED` và hai hàng tương ứng trong `device_commands`.
3. Bấm Exit. Quan sát servo, trạng thái chốt và dòng `LOCAL_EGRESS` trong Kiểm toán. Đối chiếu `audit_logs` theo thiết bị và giờ phiên test.
4. Gạt công tắc cửa và kiểm tra dashboard cập nhật mà không tải lại. Thử mở khi chốt đang khóa hoặc giữ cửa mở qua ngưỡng. Đối chiếu buzzer, thông báo trên web, `door_signals` và `security_alerts`.
5. Dừng simulator, chờ Last Will hoặc hết TTL heartbeat. Kiểm tra web báo offline và lệnh không báo thành công. Khởi động lại và xác nhận đồng bộ trạng thái theo phiên MQTT mới.

## AIoT Edge Intelligence (Simulation Mode)

Phân tách rạch ròi phạm vi đã kiểm chứng ở chế độ mô phỏng với phần cứng camera thực tế (Phase 7 · Deferred):

1. **Đã kiểm chứng với suy luận CPU thật (`VIDEO_SIMULATION` & ảnh mở):**
   - `tcp-lock-AI/tests/` (9 test): `VideoFileCamera`, `ImageSequenceCamera`, `SyntheticEventSource`, `LatestFrameBuffer`, `FacePipeline` (YuNet + SFace: 0/multi-face/small/blur, same/different person cosine matching), `YOLOXPersonDetector` trên `vtest.avi`, `ByteStyleTracker`, `LoiteringDetector` (dwell + cooldown + access session exemption), `TailgatingMonitor` (1->1 normal, 1->2 tailgating, exit/re-entry, camera offline inconclusive), `MotionGate` và `EdgeAIWorker`.
   - Backend + PostgreSQL (`test_ai.py`): CRUD `/api/ai/*`, đăng ký/đối chiếu 1:1 YuNet/SFace vào bảng `face_templates`, chính sách `FINGERPRINT_AND_FACE` / `ADAPTIVE_FACE_REQUIRED` từ chối fail-closed (`AI_UNAVAILABLE`, `FACE_MISMATCHED`), phân tích luồng video `vtest.avi` tạo JPEG preview `/api/ai/preview.jpg`, trạng thái `CAMERA_OFFLINE`, và chặn path traversal ở `/api/ai/evidence/{filename}`.
   - Chrome + FastAPI + PostgreSQL (`tests/backend.spec.ts`): đăng ký khuôn mặt qua UI `/ai`, kiểm tra 1:1 KHỚP, bật `video_file` và xác nhận hiển thị khung hình JPEG từ inference worker.
   - Benchmark lặp lại được: [AI_BENCHMARK.md](AI_BENCHMARK.md) (`benchmark_results.json`).
2. **Đã kiểm chứng bằng mô phỏng tổng hợp (`SYNTHETIC_SIMULATION`):**
   - Bơm kịch bản `PERSON_ENTERED` / `TAILGATING_SUSPECTED` / `LOITERING_SUSPECTED` qua `/api/ai/simulation/control` và tab Sandbox UI (gắn nhãn `SYNTHETIC_SIMULATION`), kiểm tra sinh `AIEvent`, `SecurityAlert` và điểm rủi ro trong Risk Engine.
3. **Ngoài phạm vi hiện tại (Phase 7 Deferred):**
   - Kết nối ESP32-CAM vật lý qua Wi-Fi thật (`Esp32CamCamera`) chưa chạy kiểm thử thiết bị thật vì ưu tiên hoàn thiện khóa cửa vật lý trước.

Lưu ảnh, serial, log MQTT của FastAPI và truy vấn PostgreSQL trong cùng phiên. Chỉ dùng các bản ghi sinh từ ESP32 trên Wokwi.
