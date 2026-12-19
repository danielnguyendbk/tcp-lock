# Quyết định hiện hành ngày 17/12/2026

Bản DOCX có nội dung v1.4 thay thế các quyết định cache TTL/backend authorization bên dưới. Người dùng đã xác nhận PIN mở cửa/PIN quản trị và dữ liệu cục bộ không TTL hoặc NTP. Chi tiết tại BUSINESS_RULES.md, ARCHITECTURE.md và MQTT_CONTRACT.md. Trọng số risk, giới hạn bộ nhớ và timeout menu là các lựa chọn triển khai được ghi rõ trong BUSINESS_RULES.md.

## Lịch sử quyết định

# Proposed decisions (reviewable)
- D01: React/Vite PWA, FastAPI, PostgreSQL, MQTT Mosquitto, Python Paho và ESP32 Arduino cho thiết bị chính. No native mobile app.
- D02: UI inspired by TTLock; independent brand and no TTLock integration.
- D03: Simulator before hardware; initial single door, multi-door schema.
- D04: Historical proposed demo settings: auto-lock 5 s, failed 3 in 60 s, cooldown 30 s, dual approval 30 s, heartbeat interval 10 s / stale 30 s, door-left-open 20 s, offline cache TTL 1 h. Current choices are resolved by D20 and D31; do not use this proposal as the active threshold set.
- D05: Cloud deployment only when authorized, no cloud provider chosen. No real biometric test until sensor is available.
- D06: Schedule window end semantics and precedence between temporary/permanent grant, remote unlock under dual/lockdown, emergency access and offline policy revocation latency must be explicitly resolved and tested before real hardware. Conservative defaults: no bypass, no grant with invalid cache/clock, deny overrides allow.
 
## M1
- D07: Use CSS tokens, Lucide, a locally bundled Inter font and native controls. Tailwind and shadcn are starter suggestions.
- D08: The M1 adapter runs in memory for one door. The demo session is tab-scoped via sessionStorage. PWA caching is limited to the app shell and static assets. The backend will own identity, authorization and persistence.
- D09: Weekly schedules use Asia/Ho_Chi_Minh and [start, end). Temporary grants use [start_at, end_at] per BR-04 and compare UTC instants. An active temporary grant provides its own access window in NORMAL. Explicit deny takes precedence over both permanent and temporary grants. ELEVATED blocks temporary grants and requires two distinct approvers. Remote unlock requires NORMAL with dual approval disabled. Verify again in M3/M4.
- D10: M1 marks data stale immediately when the simulated device disconnects. The 850 ms ACK delay and 2.6 s expiry are UI test settings. The heartbeat timeout and offline policy cache in D04 belong to the integration milestones.

## M2
- D11: Keep admin sessions server-side in PostgreSQL with a SHA-256 digest of an opaque random token. Use Argon2 for passwords, an eight-hour session, HttpOnly SameSite=Strict cookies, Secure outside local development/test, and a custom header on same-origin mutations.
- D12: Use Alembic to register one door and one virtual device. Telemetry and mode remain null until the corresponding components are integrated. Store access and audit logs separately from current state. The API supports multiple same-day schedule windows within one permission, and revoking a permission removes its schedules in the same transaction.
- D13: Select the frontend adapter with Vite mode. The default build keeps the M1 simulator. API mode uses same-origin REST and PostgreSQL. Local Compose binds PostgreSQL on 55432 and the test instance on 55434. FastAPI uses 18080 because 8000 is occupied in this workspace.

## M3
- D14: BR-03 requires an effective access window. A permanent allow needs at least one matching weekly window in API mode. The M1 demo historically allowed a permanent grant without a schedule. An unrevoked temporary grant in NORMAL is its own window. A deny always wins. ELEVATED blocks temporary windows and requires dual approval. LOCKDOWN blocks all access until an admin changes mode. No emergency allow-list has been configured.
- D15: A dual session uses a 30 s window that excludes its expiry instant. The same user cannot complete the session or extend its deadline. A distinct user must qualify, and the first user's mapping and policy are checked again. A timeout is a separate denied event. Access decision retries keep one log per request ID. A grant can be returned for up to 2 s and is checked against current policy before being returned again.
- D16: Risk scoring remains independent from biometric lockout. Risk weights are 2 for unknown fingerprint, disabled user or missing/denied permission, 1 for outside schedule or expired temporary grant, and 3 for a door-left-open incident. MEDIUM starts at 3, HIGH at 6. HIGH can only raise NORMAL to ELEVATED. Store the score, event IDs and weights. Acknowledging an alert preserves its evidence and does not change mode or shorten cooldown. The active local biometric lockout is five consecutive unrecognized fingerprint scans and 15 seconds, per D31.
- D17: Historical demo threshold was 20 seconds. The active held-open window is 5 minutes per D31. Repeated OPEN observations keep the original start. A close at or after the threshold records and resolves the incident if necessary. A close before the threshold cancels it. Duplicate IDs and older sensor timestamps cannot roll back the door projection. M3 updates the door projection from accepted signals only. M4 owns authenticated transport, connectivity, actuator feedback and offline synchronization.

## M4
- D18: Local Mosquitto 2.0.22 uses MQTT 5 and excludes retained messages. Use one configured device per backend bridge for the initial door. Keep separate broker credentials, signing keys, DBs and simulator data for local and integration tests. Host port bindings stay on loopback.
- D19: Heartbeat defaults to 10 s and stale after 30 s. Door and actuator telemetry can arrive on state-change and heartbeat packets independently of the command ACK. WebSocket sends authenticated invalidations after commit. The HTTP command idempotency key belongs to the admin and a command expires after 5 s.
- D20: Cache TTL is 120 s for the initial demo, replacing the 1 h proposal in D04. Refresh on heartbeat; the observed revocation limit while online is the delivery of a newer policy. Offline revocation cannot reach the device until it reconnects or its valid lease expires. Offline decisions are limited to NORMAL without dual, with clock trust established by a fresh signed policy in the current process. Recent offline denials with valid IDs and scoped mapping feed the same risk window.
- D21: SQLite keeps a FIFO for up to 500 access events and receipts for in-flight commands. Persist an access event before offline actuation. Full queues reject new access attempts. Sync in batches of 20 and remove records after backend commit ACK. Emulator telemetry after reconnect reports the current reed/actuator observations. RTC validation, flash behavior and physical egress are hardware acceptance items.

## M5 · Lịch sử nhánh ESP-IDF/Wokwi đã loại bỏ
- D22: Use ESP-IDF ESP-MQTT and a signed, session-bound time challenge over the isolated broker. The virtual ESP32 uses round-trip uncertainty when checking grant, command and policy expiries. No credible timestamp means a fail-closed denial reported over serial.
- D23: SIM-WOKWI and DOOR-WOKWI use a separate broker and PostgreSQL profile, both bound to loopback. Provision credentials at runtime in the local Wokwi serial monitor. This firmware is scoped to the Private Gateway through host.wokwi.internal. The Wokwi NVS queue is capped at 50 events and MQTT payloads at 16 KiB.
- D24: The schematic models a reed switch with a slide switch, a PWM servo, a buzzer and three scan buttons. Enrollment uses virtual slot IDs. The ESP32 firmware, bootloader and partition table are loaded together. On Windows, PlatformIO builds in a no-space staging directory and copies artifacts back to the workspace.

- D25 · 2026-12-06 (historical): Theo yêu cầu nhóm lúc đó, xóa firmware ESP-IDF/Wokwi và các profile/probe Wokwi chuyên biệt; giữ sketch Arduino làm firmware phần cứng chính. D31 thay đổi trạng thái hiện hành: `integrated/` là ứng dụng có Wi-Fi/MQTT, dùng Arduino component; sketch `.ino` là chuẩn hành vi cửa cũ, không phải binary tích hợp.

## M5 · Enrollment tích hợp

- D26 · 2026-12-10: Theo thống nhất của TV1, tách cửa sổ nhận lệnh 5 giây và thời hạn hoàn tất ENROLL 60 giây mặc định, tính từ lúc tạo lệnh. Backend cấu hình 10–120 giây qua `TCP_LOCK_ENROLLMENT_SECONDS`, firmware và simulator đọc `complete_by` từ MQTT. D19 tiếp tục áp dụng đầy đủ cho Remote Unlock. API chỉ báo thành công sau giao dịch tạo mapping.
- D27 · 2026-12-10: Dùng khóa slot bền vững trong `device_commands`, journal NVS trên ESP32, và một enrollment tại một thời điểm. Kết quả gửi lại sau reconnect bằng envelope phiên mới, kèm phiên gốc, user, slot và thời điểm lưu đã xác nhận. Reboot giữa chừng khi đang ghi AS608 dẫn tới cách ly slot. Backend giữ reservation chưa đối soát và ACK sau commit. User bị vô hiệu hóa trong quá trình đăng ký không được liên kết qua kết quả đến sau, kể cả user được bật lại.
- D28 · 2026-12-10: Ứng viên xác minh vùng trống bằng ReadIndexTable trước khi lấy mẫu và ngay trước lệnh Store. Giữ nguyên slot nếu sensor trả lỗi, checksum sai hoặc không hỗ trợ lệnh đọc index. RAW flash ESP32 không chứa thư viện template của AS608. Việc đối soát/xóa template nằm trong quy trình bảo trì được xác nhận riêng.

- D29 · 2026-12-10: Factory trong app0 gốc. NVS, dữ liệu IoT và provisioning trong dải 0x150000–0x18E000 thuộc app1 gốc. Giữ NVS, OTA metadata, SPIFFS và coredump gốc ngoài phạm vi ghi. Erase dải app1 dự kiến chỉ sau khi duyệt.
- D30 · 2026-12-10: Dev cấp config/UTC qua UART và RAM; standalone có thể commit credential với phê duyệt plaintext và lấy UTC qua HMAC nonce Lab. TLS MQTT vẫn xác minh CA/hostname và thời hạn chứng chỉ; clock nghiệp vụ dùng challenge riêng. Listener Lab và cài đặt mạng cần phê duyệt.

## M6 · Chốt lại nghiệp vụ cửa theo sketch Arduino

- D31 · 2026-12-13: Dùng sketch Arduino tại commit `ceb32a7` làm chuẩn hành vi cửa và các ngưỡng cục bộ: servo 0° khóa/90° mở; tự khóa sau 5 giây nếu reed chưa báo OPEN; sau khi cửa đã mở thì chờ reed CLOSED ổn định 1,5 giây; năm lần quét không nhận diện liên tiếp kích hoạt cooldown 15 giây; cảnh báo cửa mở sau 5 phút. Một fingerprint slot đã nhận diện sẽ xóa chuỗi quét sai, dù backend từ chối quyền/lịch. Cấu hình này thay D04/D16/D17 về lockout và cảnh báo cửa mở.
- D31 tiếp tục yêu cầu backend cho phép trước khi quét hợp lệ mở servo. Giữ dual, security mode, lịch, deny precedence, offline policy TTL 120 giây, audit và log theo DOCX/DECISIONS. Không đưa PIN mặc định/mở cửa bằng PIN hoặc mở trực tiếp khi AS608 nhận diện vào firmware tích hợp. `.ino` là bản tham chiếu; `integrated/` là ứng dụng có kết nối cần đồng bộ quy tắc cửa.
- D32 · 2026-12-13: Các số đo M5.9 với 3/60/30 giây và cảnh báo 20 giây là kết quả lịch sử, không phải nghiệm thu của D31. Firmware/backend cần cùng ngưỡng mới và kiểm tra lại trên board trước khi tuyên bố các SC tương ứng đạt.


- D33 · 2026-12-14: Theo DOCX v1.2 và yêu cầu người dùng, các ngưỡng D31 trở thành giá trị mặc định cho cấu hình vận hành do Admin chỉnh theo cửa. Dải giá trị, bước và điều kiện áp dụng ở BUSINESS_RULES mục 8. Tắt cooldown không tắt alert/log/risk; chữ ký/TTL, remote expiry, reed OPEN interlock và egress không trở thành tùy chọn.
