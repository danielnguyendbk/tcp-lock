# Rà soát trước nạp ESP32 ngày 17/12/2026

Nguồn đối chiếu là toàn bộ DOCX có nội dung v1.4, hash 3790dfff5294ce77640e94e34e6482441cfa901f2765402c39a41f8814222222. DOCX được giữ nguyên. Phạm vi lượt này gồm rà nguồn đang chạy, sửa lỗi, dọn mã không còn dùng, build và kiểm thử trước nạp.

## Các điểm đã sửa

- Heartbeat vẫn phát khi boot với reed OPEN và chưa từng có lệnh servo. Actuator truyền null, web giữ trạng thái chưa xác định.
- Chu kỳ OPEN bắt đầu ngay khi boot sử dụng ngưỡng cảnh báo đã lưu, gồm cấu hình khác mặc định.
- Firmware kiểm giới hạn tên theo số ký tự UTF-8. Giới hạn snapshot công khai 5.500 byte dành chỗ cho envelope và journal trong gói MQTT 8 KiB.
- Simulator khôi phục cả trạng thái RAM và slot mô phỏng khi ghi dữ liệu cốt lõi thất bại. Có regression test gây lỗi ghi.
- Backend dùng tuổi cooldown theo timestamp quan sát. Lệnh trùng requestId khác metadata bị từ chối với HTTP 409. Migration 0011 chỉ lưu metadata không bí mật. PIN không được ghi trong metadata và requestId đổi PIN đã dùng bị từ chối để đọc lại kết quả qua snapshot.
- Backend kiểm thiết bị có đúng kênh MQTT được cấu hình. API đọc user lấy snapshot của khóa.
- Remote ACCEPTED hiển thị đang chờ thực thi, giao diện không nhầm thành enrollment.
- Kiểm thử risk/snapshot dùng thứ tự xác định. Host test UTF-8 tương thích C++20.

## Dọn mã nguồn

Đã gỡ backend cấp quyền qua access/request, signed cache TTL, API quyền/lịch/quyền tạm, LegacyBridge/LegacySimulator và các test chuyên cho hợp đồng này. Đã gỡ firmware app.cpp/access.cpp cũ, keypad_admin cũ và sketch entry point cũ. Firmware chính hiện biên dịch local_app.cpp, edge.cpp và embedded.cpp cùng transport/provisioning. Các queue/menu inventory chỉ phục vụ giao thức cũ đã gỡ.

Frontend đã gỡ nhánh quản trị keypad/inventory cũ, thao tác mock quyền/lịch/tạm và kiểu dữ liệu không dùng. Mã sensor, TLS/clock, chẩn đoán phần cứng, migration/schema nâng cấp DB, thư viện vendor và lockfile được giữ.

Báo cáo M5/TV chuyển vào docs/history, README chỉ mô tả cách chạy hiện hành. Đã xóa marker scaffolding rỗng và cache tạo tự động. Dependency đã cài cùng .env/chứng chỉ được giữ để tiếp tục sử dụng môi trường.

Bản sao mã trước dọn tại /tmp/tcp-lock-before-final-cleanup-20261217-165308.tar.gz. Bản sao loại trừ .env/chứng chỉ, dependency và .git. Artifact/backup firmware cũ chuyển ra /tmp/tcp-lock-previous-firmware-artifacts-20261217. Những đường dẫn /tmp cần được người sở hữu lưu ở vị trí lâu dài nếu muốn giữ qua việc dọn thư mục tạm.

## Kết quả kiểm tra mã hiện hành

| Nhóm | Kết quả |
| --- | --- |
| Python lint, git diff --check | PASS |
| Backend auth/session, conflict snapshot, thời gian chưa biết | 6 PASS trên PostgreSQL thật |
| MQTT round trip hiện hành | 1 PASS với Mosquitto và PostgreSQL thật |
| Cùng bộ test local-first qua MQTT TLS | 4 PASS, có đổi PIN và xác minh PIN quản trị |
| Simulator | 8 PASS, gồm log lỗi, core write lỗi, reboot, dual, PIN, risk, chu kỳ cửa |
| Frontend lint/typecheck, build API/production | PASS |
| Unit frontend | 11 PASS |
| Chrome demo desktop/mobile/PWA | 5 PASS |
| Chrome HTTPS → API → MQTT TLS → simulator | 3 PASS |
| C++20 telemetry với -Wall -Wextra -Werror -pedantic | 26 PASS, có boot actuator null |
| C++20 clock/wire | 31 PASS |
| DoorFsm/FingerRelease host test | PASS, timeout mặc định/cấu hình, OPEN guard, CLOSED 1,5 giây và wraparound |
| Build ESP-IDF 5.5/Arduino | PASS, app 0x105790 byte, còn 18% partition |

Số ca hiện hành phản ánh việc bỏ các module ngoài phạm vi. Số 32 backend/MQTT và 14 simulator ở lịch sử bao gồm test của những module đã gỡ.

Có cảnh báo deprecation Starlette/httpx từ phiên bản dependency đã khóa. Chưa thay dependency trong lượt này.

## Artifact cuối

Thư mục firmware/esp32-arduino/integrated/build/local-first-verified có binary/ELF, bootloader, partition table, flasher_args.json, build.log, ARTIFACT_SHA256SUMS và SOURCE_SHA256SUMS.

SHA-256 app là ab4c58fdfa7a59051630d9c99adddac256573ef28baeb7c2ae510213abdcf8c3. Image toolchain đã dùng là sha256:05cbfc42ed2e987b8026722c15bf1d8523d3e4fd1b4ac04d2e4056f5e0918b99. Build chạy từ bản sao trong container không mạng. Các file main đang dùng đã được đối chiếu với bản build.

Trước thao tác nạp cần đọc partition table của board để xác nhận tương thích với layout trong artifact. File flasher_args.json là thông tin build, không phải xác nhận có thể ghi đè toàn bộ flash của một board chưa đối chiếu.

## Phạm vi bằng chứng phần cứng

Lượt này hoàn tất kiểm tra trước nạp. Firmware vừa build chưa chạy trên board trong lượt rà soát. SC-01–32 vẫn cần nghiệm thu với AS608/keypad/LCD/reed/servo/buzzer thật, ngắt nguồn giữa Store và commit, cold boot không mạng, offline liên tục 24 giờ, latency và cơ cấu thoát độc lập.

Firmware dùng namespace edge14 cho format mới. Vân tay/mapping của firmware cũ cần đối soát và khởi tạo có kiểm soát tại cửa. Không tự biến template AS608 chưa liên kết thành quyền mở.

Các lựa chọn triển khai không được DOCX ấn định gồm rule risk 60 giây với ngưỡng MEDIUM 3/HIGH 8, menu timeout 30 giây, giới hạn firmware 16 user/24 mapping/16 event và giới hạn gói ở trên. Chi tiết ở BUSINESS_RULES.md.
