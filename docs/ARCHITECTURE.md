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

M4 local Compose runs PostgreSQL and Mosquitto, with an isolated test profile. React, FastAPI and the Python simulator run as host processes for the Windows demo. The cloud Compose topology belongs to M6. Cloud: one VPS initially, HTTPS reverse proxy, broker TLS, no exposed DB, device ACL, volume backups and restore tests. Browser offline only caches static app shell; never queue unlock commands. Wokwi may require public reachable authenticated broker or local gateway depending on environment. Validate before claiming integration.

Data entities from source: User, Fingerprint, Door, Device, AccessPermission, AccessSchedule, TemporaryAccess, AccessLog, Alert, AdminAuditLog, DeviceCommand, SecurityPolicy, DualApprovalSession, RiskEvent, DeviceHeartbeat. Add admin auth identity. Use UTC and per-door local timezone for schedules. Unique event IDs, unique (device_id, fingerprint_id), explicit foreign keys and audit history. Keep immutable logs and separate current projections.
