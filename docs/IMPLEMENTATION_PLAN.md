# Milestones (proposed)
The original DOCX defines priority and acceptance. Estimate for one developer with coding agent: 14 days for simulator/cloud staging target, not a promise; real hardware is a separate milestone.

| Milestone | Scope | Exit gate |
|---|---|---|
| M1 (days 1–2) | Frontend PWA, TTLock-style routes, typed mocks | Build, lint, typecheck and UI flows pass; simulated label visible |
| M2 (days 3–4) | FastAPI, Postgres migrations, authentication, CRUD, logs | API tests; mock adapter replaceable by real API |
| M3 (days 5–7) | Policy, schedules, temp access, alerts, dual, risk, lockdown | Unit/integration policy tests including deny precedence |
| M4 (days 8–10) | MQTT, Python simulator, heartbeat, ACK, WebSocket, offline queue | End-to-end real message round trip, retries, disconnect/recovery |
| M5 (days 11–12) | Wokwi firmware with virtual fingerprint input, servo, reed, buzzer | MQTT + actuator simulation demonstrated, compile verified; no biometric claim |
| M6 (days 13–14) | Cloud-ready Compose, authorized staging deployment, regression | HTTPS/TLS/ACL, backups, 13 SC results; staging deployment only with permission |
| M7 (later) | Physical ESP32, AS608/R307, actuator, sensors, safe power | Hardware tests, actual enrollment/match, latency measurements, safety checks |

Do not split into microservices or add Redis unless measured need. Start one door, schema supports multiple. Prioritize Must features even if the schedule slips. For Wokwi network access, verify reachable authenticated staging broker or authorized local gateway; do not expose an anonymous broker as workaround.
