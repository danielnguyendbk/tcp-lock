# UI / UX — TTLock-inspired, independent brand
References: `references/ttlock/reference-gallery.html`, `references/ttlock/wireframe.html`. Actual reference images are external links, not bundled production assets. Use original UI components and icons.

Mobile: compact blue header, lock name, last seen and online state; large circular lock control with confirmation and pending feedback; two independent cards for door/lock, security mode; icon grid for fingerprints, users, permissions, schedules, temporary access, logs, alerts, security, settings; bottom nav (Home, Devices, Logs, Account). No fake battery level if device lacks battery sensor. Desktop: sidebar + wider lock detail and live log/alert panel.

Suggested tokens: primary #2563EB, navy #142742, white #FFFFFF, surface #F4F7FB, muted #64748B, success #15803D, warning #B45309, danger #B91C1C. Use system or licensed fonts, lucide icons, 44px minimum touch target, text labels with color (not color-only). Vietnamese default. Dark mode optional after base flow.

Routes: /login, /, /doors, /doors/:id, /devices, /users, /fingerprints, /permissions, /schedules, /temporary-access, /logs, /alerts, /security, /audit, /settings, /simulator (dev/admin only).

Required states: loading, empty, error, offline/stale, command pending/executed/failed/timeout, denied with reason, dual approval waiting/countdown, enrollment waiting/failed/completed. Disable unlock if offline or policy forbids it; require confirmation; server must enforce regardless of UI. In simulator, label data visibly and never imply hardware proof. PWA installability + static asset caching only; private API no-store.
