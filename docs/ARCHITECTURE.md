# Architecture
```mermaid
flowchart TD
  A[React PWA] <-->|HTTPS REST + WebSocket| B[FastAPI]
  B <--> C[(PostgreSQL)]
  B <-->|MQTT| D[Broker]
  D <--> E[Python virtual device]
  F[ESP32 Arduino firmware] -. planned MQTT integration .-> D
```
Backend owns admin identity, policy authoring, online authorization, audit and projections. The Python Simulator currently implements the MQTT device contract. The ESP32 Arduino sketch in `firmware/esp32-arduino/` is the primary hardware firmware, but it currently operates locally and is not connected to the broker or backend. Its sensor readings and actuator commands therefore do not appear in the web dashboard. Web never publishes MQTT directly. Backend stores event once before ACK, and publishes realtime only after committed update. ACK distinguishes accepted/executed/failed; unlock decision is separate from physical door state.

M4 local Compose runs PostgreSQL and Mosquitto, with an isolated test profile. React, FastAPI and the Python simulator run as host processes for the Windows demo. The next hardware milestone is to connect the Arduino firmware to this backend contract and verify it on the actual ESP32 and sensors. The cloud Compose topology belongs to M6. Cloud: one VPS initially, HTTPS reverse proxy, broker TLS, no exposed DB, device ACL, volume backups and restore tests. Browser offline only caches static app shell; never queue unlock commands.

Data entities from source: User, Fingerprint, Door, Device, AccessPermission, AccessSchedule, TemporaryAccess, AccessLog, Alert, AdminAuditLog, DeviceCommand, SecurityPolicy, DualApprovalSession, RiskEvent, DeviceHeartbeat. Add admin auth identity. Use UTC and per-door local timezone for schedules. Unique event IDs, unique (device_id, fingerprint_id), explicit foreign keys and audit history. Keep immutable logs and separate current projections.
