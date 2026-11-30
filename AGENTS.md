# Instructions for Codex and coding agents
## Source of truth
Read the original Vietnamese DOCX in docs first; do not edit it. Use `docs/USE_CASE_MAPPING.md`, `IMPLEMENTATION_PLAN.md`, `ARCHITECTURE.md`, `MQTT_CONTRACT.md`, `TEST_PLAN.md`, `UI_SPEC.md` as proposed implementation guidance; flag any conflict with original BR/UC/NFR/SC before deciding. Do not invent implemented results.

## Execution
- Inspect the workspace first; preserve user changes. Build one vertical slice at a time. Start with web UI, then actual backend, then Python simulator, then Wokwi; do not wait for hardware. Use local Docker Compose before cloud. Keep dependencies compatible and lock versions once installed.
- Keep domain types and service interfaces independent from UI mocks; label simulated data. Use real MQTT and backend in integration tests. Distinguish tests on Python, Wokwi and hardware.
- Design mobile-first TTLock-inspired UI, Vietnamese labels, own branding, accessible controls. No TTLock API, logo or proprietary assets in production. No PIN/NFC/Bluetooth unless separately approved. Desktop responsive layout, not a separate native app.
- Authentication for admin and individual devices; enforce authorization server side, scope MQTT ACL by device, TLS in cloud. No anonymous cloud MQTT, public DB, hardcoded credentials, raw fingerprint images/templates on server. Fingerprint IDs scoped to sensor/device. Soft-disable users with history. Audit admin changes and remote unlock.
- Separate door OPEN/CLOSED, actuator state LOCKED/UNLOCKED, device ONLINE/OFFLINE and security NORMAL/ELEVATED/LOCKDOWN. A lock command is not proof of physical position. Do not optimistically mark success. Command expiry, unique IDs, device ACK, idempotent retry. Never queue remote unlock for later replay. Offline UI must show stale data. Use bounded valid policy cache and persistent event queue; reject on untrusted clock/cache; actual emergency egress independent of software.
- Keep access schedule timezone Asia/Ho_Chi_Minh for demo, store timestamps UTC. Document boundary semantics. Deny overrides allow. Remote unlock must respect configured security/dual policy; do not silently bypass it. No ML for rule-based risk.
- Never deploy, buy services, push to public repo, or expose ports outside local development without user authorization. Do not overwrite files or secrets. Use env.example.
- Run lint/typecheck/build/tests appropriate to changed modules. Report commands, outcomes and blockers, not invented passes. Update docs/PROGRESS.md and README per milestone. Do not silently skip Must use cases.
