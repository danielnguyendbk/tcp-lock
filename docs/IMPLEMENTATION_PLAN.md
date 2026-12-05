# Milestones (proposed)
The original DOCX defines priority and acceptance. Estimate for one developer with coding agent: 14 days for simulator/cloud staging target, not a promise; real hardware is a separate milestone.

| Milestone | Scope | Exit gate |
|---|---|---|
| M1 (days 1–2) | Frontend PWA, TTLock-style routes, typed mocks | Build, lint, typecheck and UI flows pass; simulated label visible |
| M2 (days 3–4) | FastAPI, Postgres migrations, authentication, CRUD, logs | API tests; mock adapter replaceable by real API |
| M3 (days 5–7) | Policy, schedules, temp access, alerts, dual, risk, lockdown | Unit/integration policy tests including deny precedence |
| M4 (days 8–10) | MQTT, Python simulator, heartbeat, ACK, WebSocket, offline queue | End-to-end real message round trip, retries, disconnect/recovery |
| M5 (next) | Integrate the existing ESP32 Arduino sketch with backend/MQTT; enforce access policy and report telemetry/logs | Build with pinned Arduino dependencies; test sensor, enrollment, authorization, actuator, offline behavior and ACKs on the actual board |
| M6 (days 13–14) | Cloud-ready Compose, authorized staging deployment, regression | HTTPS/TLS/ACL, backups, 13 SC results; staging deployment only with permission |
| M7 (later) | Complete hardware acceptance and resilience checks for the Arduino ESP32 device | Hardware tests, actual enrollment/match, latency measurements, safe power and emergency-egress checks |

Do not split into microservices or add Redis unless measured need. Start one door, schema supports multiple. Prioritize Must features even if the schedule slips. Keep simulator results separate from tests on the Arduino board and actual hardware.
