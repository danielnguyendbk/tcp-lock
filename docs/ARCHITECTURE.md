# Architecture
```mermaid
flowchart TD
  A[React PWA] <-->|HTTPS REST + WebSocket| B[FastAPI]
  B <--> C[(PostgreSQL)]
  B <-->|MQTT| D[Broker]
  D <--> E[Python virtual device]
  D <--> F[Wokwi ESP32]
  D <--> G[Physical ESP32 later]
```
Backend owns admin identity, policy authoring, online authorization, audit and projections. Edge owns sensor readings, physical actuation, auto-lock, offline decision using versioned valid cache, persistent event queue. Use separate IDs/credentials for each simulator and physical device. Web never publishes MQTT directly. Backend stores event once before ACK, and publishes realtime only after committed update. ACK distinguishes accepted/executed/failed; unlock decision is separate from physical door state.

Local Compose runs PostgreSQL and Mosquitto, with dedicated test and Wokwi profiles. React and FastAPI run as host processes on Windows. Wokwi is the hardware demo target. Python Simulator drives automated integration tests. Wokwi Web loads the same ESP-IDF image used by CLI and VS Code. Private Gateway reaches the local broker. Public Gateway reaches an authenticated demo broker over TLS and can work while the Web App, API and PostgreSQL run locally. M6 covers hosting the full stack behind HTTPS with a private database, device ACLs and volume backups. The browser caches the static app shell for offline use and sends unlock commands only through the live API.

Data entities from source: User, Fingerprint, Door, Device, AccessPermission, AccessSchedule, TemporaryAccess, AccessLog, Alert, AdminAuditLog, DeviceCommand, SecurityPolicy, DualApprovalSession, RiskEvent, DeviceHeartbeat. Add admin auth identity. Use UTC and per-door local timezone for schedules. Unique event IDs, unique (device_id, fingerprint_id), explicit foreign keys and audit history. Keep immutable logs and separate current projections.
