# Ánh xạ use case theo DOCX phiên bản nội dung 1.4

| UC | Chức năng | Đường triển khai |
| --- | --- | --- |
| 01 Must | User cục bộ, Active/Disabled | edge.cpp menu, LocalLock.change, SAVE_USER, web Users |
| 02 Must | Thêm/xóa vân tay | embedded.cpp AS608, edge.cpp mapping, ENROLL/DELETE_PRINT |
| 03 Must | Vân tay/PIN tại cửa | edge.cpp access, LocalLock.access |
| 04 Must | Tự khóa theo reed | DoorFsm, embedded_loop, Simulator.run |
| 05 Must | Realtime/stale | heartbeat, Bridge, snapshot, WebSocket, Dashboard |
| 06 Must | Cửa mở lâu | embedded_loop, edge_held_open, Simulator.sensor/run |
| 07 Must | Từ chối trái phép | access + reason + journal |
| 08 Must | Bộ đếm riêng/cooldown | edge.cpp attempt, LocalLock.attempt |
| 09 Must | Access/audit | journal NVS/SQLite, edge_events, Logs/Audit |
| 10 Must | Dashboard | React API mặc định, mode demo riêng |
| 11 Should | Remote unlock | EDGE REMOTE_UNLOCK, receipt sau servo completion |
| 12 Should | Dual cục bộ | access, monotonic deadline, approvers |
| 13 Should | Security mode | menu + SECURITY, NVS, snapshot |
| 14 Should | Risk cục bộ | score/risk_event, evidence, Alerts/Security |
| 15 Must | Độc lập và sync | local_app, LocalLock, snapshot revision, event ACK |
| 16 Must | Health/heartbeat | 10 giây, stale 30 giây, health riêng |
| 17 Must | Cấu hình tại cửa/web | OPERATING, OperatingForm, revision |
| 18 Must | Hai PIN, thay đổi tại cửa/web | setup/menu/PIN, reauth, HTTPS/MQTT TLS |

Đây là ánh xạ mã nguồn. Trạng thái nghiệm thu phần mềm và phần cứng được ghi riêng trong TEST_PLAN.md và PROGRESS.md.
