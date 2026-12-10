# TCP Lock · Quy trình nạp và nghiệm thu M5.9

## Kiểm tra trước khi chuyển board gốc sang layout M5.9

Các bước ghi bootloader/bảng phân vùng và chuẩn bị ba vùng NVS dưới đây áp dụng cho lần chuyển layout có phê duyệt riêng. Board của lượt M5.9 đã chuyển layout. Nếu nâng ứng viên cùng partition, dùng phạm vi app-only trong [bàn giao TV2](../TV2_FINAL_HANDOVER.md#flash-kiểm-thử-lại-và-rollback).

1. Giữ board cách ly ngoại vi, ngắt adapter/VIN, chỉ nối USB-C. Chỉ dùng mô hình thử có lối thoát cơ khí độc lập.
2. Chạy `tcp-lock-Infra/scripts/verify-preflash.ps1` ở chế độ mặc định. Script xác minh hai bản backup, manifest artifact, flash mode, offsets và bảng phân vùng. Sau khi xác nhận đúng thiết bị, có thể dùng `-ReadChip` để đọc COM3/JEDEC, không đọc lại toàn flash. Xác minh cờ bảo mật theo báo cáo backup nếu board hay cấu hình đã thay đổi.
3. Đối chiếu `flasher_args.json` với manifest. Chốt với người dùng việc mất phần vùng app1 hiện có trong phạm vi `0x150000–0x18E000` (địa chỉ cuối loại trừ). Có thể đây là app OTA đang hoạt động. Bản sao toàn flash là đường khôi phục. NVS, SPIFFS, OTA metadata và coredump gốc ở ngoài các dải ghi đã liệt kê.
4. Sau phê duyệt ghi **và erase** riêng, chuẩn bị esptool 4.5.1, COM3, 115200 baud, `--chip esp32`. Phạm vi erase chuẩn bị là `erase_region 0x150000 0x3E000` (62 sector 4 KiB) để ba phân vùng NVS mới khởi tạo trên bytes đã erase. Thao tác này có tác động không thể đảo ngược lên app1 hiện hữu nếu thiếu backup.
5. Trong cùng lần nạp đã duyệt, dùng `write_flash --flash_mode dio --flash_freq 40m --flash_size 4MB` với các cặp offset/file từ artifact đã kiểm: `0x1000 bootloader.bin`, `0x8000 partition-table.bin`, `0x10000 tcp_lock_integrated.bin`. Xác minh kết quả ghi và boot log sau reset. Dừng khi có sai lệch chip, bảng partition hoặc lỗi NVS. [Kết quả đã chạy M5.9](../M5_9_HARDWARE_INTEGRATION_REPORT.md)

## Provisioning thử và Lab

- **Dev qua USB**: chuẩn bị file JSON 8 KiB tối đa ở thư mục riêng ngoài Git/OneDrive, với `device_id`, `ssid`, `wifi_password`, `host`, `port`, `mqtt_password`, `signing_key`, `ca_pem`, và `utc` ISO 8601 UTC cho bootstrap cục bộ. Chạy sender `send-provision.ps1 -FrameFile …` dry-run trước. Chỉ khi được duyệt gửi theo điều kiện an toàn, thêm `-Send`, reset board đúng thời điểm chờ marker. Firmware in trạng thái chấp nhận mà không in payload. ESP32 chỉ USB có thể thử Wi-Fi/TLS/clock nếu đã có LAN và thiếu health ngoại vi được ghi nhận như thực tế.
- **Standalone**: thay `utc` bằng `time_host` (IPv4 Lab) và thêm `persist: true` sau khi người dùng duyệt credential plaintext. Sender phải có `-AllowPlaintextStorage`. Firmware kiểm schema và cert rồi commit một blob trong partition `provision`, namespace `credentials`. Nếu đã có bản lưu, sender bắt marker `USB_OVERRIDE_WINDOW` trong ba giây, gửi `BEGIN_PROVISION` rồi gửi JSON mới. Bản không hợp lệ hoặc gửi quá hạn giữ bản lưu cũ. Sau đó tắt USB, đấu mạch theo sơ đồ TV3 đã xác nhận, dùng riêng nguồn VIN/adapter 5V–2A. Không cấp hai nguồn đồng thời.
- **Mạng Lab**: Chốt địa chỉ cố định hoặc DHCP reservation của laptop và ESP32. Xác minh mạng 2,4 GHz và kết nối liên băng tần trong phạm vi thử. Dùng IP được xác minh tại buổi thử thay cho các placeholder trong tài liệu.
- **Sau phê duyệt LAN**: tạo PKI riêng bằng `init-hardware-tls.py --lab-ip <IP> --approved-lan`, đặt `TCP_LOCK_LAB_IP` và `TCP_LOCK_LAB_PKI` theo thư mục tạo. Cập nhật ACL hardware bằng generator đã có, chạy compose hardware TLS với overlay `compose.hardware-lan.yaml`. Chỉ mở 18887/TCP trên IPv4 Lab đã duyệt, giới hạn đúng IP ESP32. Giữ endpoint cert hết hạn ở loopback 18888. DB hardware 55436, backend 18082, frontend 5175 đều loopback, chạy Alembic đến 0005 trước khi đăng ký. Profile local/test giữ nguyên.
- **UTC Lab sau phê duyệt mô hình**: chạy `lab-utc.py --bind <Lab-IP> --allow <ESP32-IP> --approved-lan` với khóa hardware đã nạp vào môi trường tiến trình. Chỉ mở UDP 18901 từ đúng IP board. Xác nhận giờ laptop đáng tin. Thiết bị kiểm HMAC/nonce/RTT trước khi xác minh TLS của MQTT. Nguồn UTC cho quyết định truy cập là MQTT HMAC theo phiên. [Kết quả UTC/TLS trên board](../M5_9_HARDWARE_INTEGRATION_REPORT.md#lab-dùng-hai-băng-tần)

## Trình tự nghiệm thu sau một lần nạp

| Thứ tự | Xác nhận |
| --- | --- |
| 1 | Boot USB-only, reset reason, heap, stack và NVS. Provision RAM, TLS positive/negative, clock challenge, heartbeat 10 giây và session reconnect. |
| 2 | Provision bền vững đã duyệt. Tắt USB, chuyển sang nguồn VIN theo TV3; kiểm lại cold boot, UDP HMAC → TLS → MQTT clock. Gián đoạn UTC, TLS SAN hoặc sai key đều fail-closed. |
| 3 | Ghép GPIO TV3 khi đã mất nguồn; cold boot thử GPIO5 và reed, sample LCD/UART/keypad/buzzer, servo 0°/90°, auto-lock và Exit. Không dùng ngõ ra PWM làm chứng cứ vị trí chốt. |
| 4 | Thử SC-01 đến SC-13, gồm dual, revoke policy, lockdown, remote ACK, offline queue đầy và re-sync. Đo latency, heap/min heap/stack và quan sát reed/PWM/chốt độc lập. |
| 5 | Enrollment hai mẫu, sai ngón, slot có mẫu, sensor lỗi, mất kết nối trước/sau Store và cúp điện quanh commit với slot lab đã duyệt. Đối chiếu event/mapping/audit. |
| 6 | Nếu phát hiện lỗi cần rollback, dừng thử, xác nhận phê duyệt ghi riêng, phục hồi raw 4 MiB về 0 trên cùng board với tham số bảo toàn header gốc và xác minh lại. Đối soát riêng template AS608 phát sinh sau backup. |

[Báo cáo backup và cờ bảo mật](../M5_FIRMWARE_BACKUP_REPORT.md)
