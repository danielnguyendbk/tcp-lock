# Hoàn thiện theo bản nghiệp vụ ngày 17/12/2026

Thứ tự đã triển khai gồm UI tiếng Việt, API lệnh có revision, snapshot/journal PostgreSQL, simulator cục bộ và firmware ESP32. Dữ liệu thiết bị quyết định trạng thái áp dụng.

Cổng kiểm tra gồm lint/typecheck/build frontend, unit simulator, backend với PostgreSQL, MQTT thực, Chrome HTTPS qua API và build ESP-IDF cô lập. Các migration/schema được giữ để nâng cấp dữ liệu. Runtime/test chỉ phục vụ quyền/lịch/cache cũ đã được gỡ.

Cổng nghiệm thu phần cứng cần nạp đúng artifact đã kiểm hash và chạy SC-01–32 trên AS608/keypad/LCD/reed/servo/buzzer thật. Đặc biệt cần mất điện giữa Store và commit, lỗi NVS, cooldown qua reboot, cold boot không mạng, 24 giờ offline và Exit. Các ca này còn chưa chạy cho firmware mới. Chỉ sau bằng chứng thực tế mới đánh dấu hoàn thành demo phần cứng.
