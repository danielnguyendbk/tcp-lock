# Tiến độ hiện hành

Nguồn nghiệp vụ là DOCX trong docs, nội dung v1.4 ngày 17/12/2026. PIN riêng cho quản trị/mở cửa và dữ liệu xác thực cục bộ không TTL/NTP đã được người dùng phê duyệt. Báo cáo rà soát phần mềm tại PREFLASH_REVIEW.md; bằng chứng board và các lần sửa trong HARDWARE_TEST_20261217.md.

Runtime hiện hành gồm backend local-first, simulator SQLite/MQTT và firmware local_app.cpp. Đã gỡ runtime cấp quyền backend/cache TTL, API quyền/lịch/tạm, entry point firmware/PIN keypad cũ và test theo hợp đồng cũ. Migration/schema giữ để nâng cấp DB, head 0011. Báo cáo M5/TV và tiến độ cũ tại history.

ESP32 4 MiB đã được đọc partition, sao lưu toàn flash, verify với chip, sao lưu DB trước upgrade và nạp app-only. Mỗi lần sửa tiếp theo đều có bản sao dữ liệu mới được verify và kiểm tra vùng ngoài factory giữ nguyên trước boot. Bản sao private tại backups, không đưa vào Git. Template AS608 nằm riêng trong cảm biến, không bị xóa hàng loạt.

Người dùng xác nhận thiết lập hai PIN thành công và D mở danh sách. Đã đo lỗi KDF cũ 45,4 giây có watchdog; bản tính trước HMAC/yield giảm còn khoảng 7,5 giây không có watchdog trong các lượt đã quan sát. Bản hiện hành đo khoảng 4,6 giây; vẫn chưa đạt mục tiêu NFR-01 dưới 2 giây.

Theo yêu cầu mới, A và menu thêm vân tay yêu cầu nhập ID; B nhập/xác nhận ID khi xóa. Từ chối ID đã có mẫu, không ghi đè template cũ. Web có Gán tên ngay theo ID và hiện ID liên kết trong danh sách người dùng. App hiện hành full-menu-verified: 22af0f1cd8fd52a875d2ba59b6b991fb2bd9e78fa38c2259f3f6e00c35388001, 1.102.528 byte. Nạp/verify app, vùng ngoài factory và self-test trên chip PASS. Người dùng đã xác nhận enroll ID 1/2, mở bằng ID 1, tự khóa khoảng 5 giây, Dual yêu cầu hai user khác nhau và PIN không bypass Dual. Lượt enroll đầu có SENSOR_UNAVAILABLE, lượt sau STORED; chưa kết luận nguyên nhân lỗi giao tiếp.

Kiểm tra gần nhất cho thay đổi này: firmware build PASS; 5 vector PBKDF2 độc lập (có 100.000 vòng), yield, hủy và đầu vào lỗi trên mbedTLS thật PASS; frontend lint/typecheck/build PASS, 11 unit PASS, 5 Chrome demo PASS gồm gán tên theo ID. Không dùng demo/host để thay nghiệm thu phần cứng.

Chưa hoàn tất: mở bằng PIN ở NORMAL không Dual, Exit/reed/cảnh báo, PIN cũ/mới, cooldown, reboot/offline dài ngày, ghép lại mạng và kiểm thử web với board. Cấu hình mạng sao lưu còn trỏ host cũ .161 trong khi máy hiện .59; API/broker lab đã chuẩn bị nhưng firmware mới chưa được xác nhận online. Chưa nghiệm thu toàn hệ thống hoặc ca offline 24 giờ.

Sau lỗi menu 9, đã sửa echo lựa chọn, selector bấm lặp, báo lỗi/range và mất # khi phím trước chưa nhả. Suite test-menu.sh chạy edge.cpp thật với CJSON/mbedTLS, giả lập NVS/RTOS/hardware: PASS 6 kịch bản toàn menu/ABCD/invalid-timeout/queue/storage/alerts. Regression Keypad thật PASS chồng số-#, HOLD/RELEASE, 16 nhãn. App mới đã nạp/verify; đang kiểm tra lại trên board. Người dùng xác nhận hiện không có nút Exit, nên ca Exit chưa kiểm thử. Ghép web từng bị auto-review chặn; người dùng đã xác nhận cho phép tiếp tục sau khi kiểm tra menu.

## Rà soát ngày 19/12/2026

Đã đọc lại DOCX nội dung v1.4 và rà luồng hiện tại. Kết quả mới: frontend lint/typecheck/build/build:api, 11 unit, 5 Chrome demo; backend 6 test + 1 MQTT thật; nhóm TLS 4 test; 3 Chrome HTTPS API/MQTT TLS với Python Simulator; simulator 8 test; Ruff đều đạt. Firmware host menu 6 kịch bản + regression Keypad, DoorFsm và build ESP-IDF artifact `audit-20261219` đạt. Không nạp board trong lượt này.

Chrome bổ sung xác nhận remote/tự khóa, 11 trang mobile không tràn ngang, timeout không apply/replay, offline stale, Unknown time/sequence. Tái hiện lỗi mất trạng thái đăng nhập khi sai mật khẩu reauth PIN và form cấu hình giữ bản nháp cạnh nhãn đã áp dụng sau timeout; audit Dual thiếu giá trị trước/sau. Chi tiết, giới hạn Service Worker với chứng thư self-signed và bằng chứng tại [REVIEW_20261219.md](REVIEW_20261219.md). Chưa sửa mã ứng dụng trong lượt review.

Đính chính mốc tiến độ ở các đoạn trước: cuối HARDWARE_TEST_20261217.md đã ghi board ONLINE TLS và vòng lệnh API user/revision/idempotency; chưa có browser nối board và chưa nghiệm thu đủ SC-01–32. Hiệu năng PIN gần nhất trong biên bản khoảng 4,6 giây, Exit vật lý/offline 24 giờ và các ca phần cứng khác vẫn cần xác minh trực tiếp.

## Sửa ba lỗi và chạy lại web — 19/12/2026

R1–R3 đã sửa trong source: reauth PIN sai trả 403 và giữ phiên; cấu hình xác nhận chỉ đọc tách khỏi bản chỉnh sửa; audit SECURITY lưu/hiển thị mode/Dual trước/sau trên simulator/backend/web/firmware. Không migration hoặc sửa dữ liệu cũ. Chạy lại đạt 14 unit frontend, 5 Chrome demo, 5 Chrome tích hợp HTTPS/PostgreSQL/MQTT TLS (có test đủ ba lỗi), 9 simulator, 9 backend không MQTT + 1 MQTT thật, 7 test nhóm TLS và Ruff/lint/typecheck/build. Firmware host menu/Keypad và build `fix3-20261219` đạt, chưa flash board. Chi tiết và ảnh tại [FIXES_20261219.md](FIXES_20261219.md). Dữ liệu và thay đổi có sẵn của nhóm được giữ nguyên; chỉ dùng các stack test mới trong lượt này.

## Nạp lên board và thử thực tế — 19/12/2026

Theo yêu cầu tiếp theo, đã sao lưu/verify full flash 4 MiB và DB hardware, rồi nạp riêng app `fix3-20261219` vào đúng board. App verify PASS; prefix và toàn vùng 0x150000–0x400000 khớp backup từng byte trước boot, giữ NVS/PIN/user/mapping/config/provision. Boot self-test và nạp cấu hình lưu PASS, Wi-Fi báo .188. Mac đã về .252 sau người dùng đổi Wi-Fi, không thay provisioning.

Chưa nhận heartbeat mới vì LAN tới board vẫn timeout cả từ công cụ và Terminal người dùng. Chrome hardware kiểm Offline/Stale/nút mở disabled/API 409 không queue đạt; chưa kiểm lệnh online với board. Người dùng chọn xử lý mạng sau, yêu cầu tắt Dual tại keypad để thử một vân tay trước. Phản hồi lần thử Dual chưa đủ chi tiết để kết luận nhận dạng. Đang chờ thao tác và quan sát tại cửa, không enroll/xóa mẫu hoặc đổi PIN. Biên bản/bằng chứng tại [HARDWARE_TEST_20261219.md](HARDWARE_TEST_20261219.md).

Điều tra tiếp theo bằng NVS/journal live đã xác nhận revision 14/NORMAL/Dual OFF. Slot 2 được nhận diện nhưng USER_DISABLED vì U3 vốn Disabled từ trước nạp; ID 1/U2 vẫn Active. Sau tắt Dual chưa có match ID 1 trong log còn lưu. Người dùng chọn giữ user và thử ID 1. Đã sửa màn chờ bỏ Mat log (loss vẫn gửi web), thêm UART reason không bí mật, sửa precheck PWM ngăn lần unlock hợp lệ đầu khi boot OPEN. Host 7 kịch bản + Keypad, DoorFsm và 24 tổ hợp LCD đạt; build `door-status-20261219` đạt. Bản sao dữ liệu mới và full ảnh đã verify trước lần nạp tiếp; trạng thái nạp/kiểm thử ID 1 ghi tiếp trong biên bản board.

`door-status-20261219` đã nạp/verify app-only, prefix và tail dữ liệu PASS. Boot self-test/cấu hình lưu PASS; giữ PIN, hai mapping và user state, NORMAL/Dual OFF revision 14. Đang chờ thử ID 1 và quan sát LCD/servo tại cửa; chưa đánh dấu ca mở/tự khóa đạt khi chưa có phản hồi. Mạng vẫn để xử lý sau theo lựa chọn của người dùng.

Xác nhận tiếp theo: người dùng đã thấy LCD trạng thái cửa/chốt đúng, ID 1 mở và tự khóa lại khoảng 5 giây. UART board thật ghi hai lượt FINGERPRINT slot=1 GRANTED/ACCESS_GRANTED; các lượt slot=2 vẫn USER_DISABLED. Đã lưu bằng chứng trong biên bản. Đạt luồng một vân tay Active tại cửa với reed CLOSED/mặc định, chưa phải nghiệm thu toàn bộ SC hoặc đo timing chính xác. Giữ Dual OFF và trạng thái user theo yêu cầu; web online/LAN để sau.


Tiếp tục xử lý LAN theo yêu cầu mới: người dùng không có tài khoản router; không đổi cài đặt router/ESP32. Dịch vụ local đang chạy nhưng ARP .188 vẫn incomplete, ping thất bại, chưa nhận UTC/heartbeat mới. Đang chờ phép thử ARP tạm phía Mac cần người dùng nhập mật khẩu quản trị trong Terminal. Chưa xác nhận web online hoặc mở cửa qua web; chi tiết tại biên bản hardware ngày 19/12.


Người dùng đã thử ARP tạm đúng MAC rồi xóa: ping board mất 3/3 gói. Chưa khôi phục LAN; đang xem khả năng thử Ethernet cùng router mà giữ provisioning board. Không có kết quả web online mới.

Người dùng không có Ethernet và yêu cầu kiểm tra kỹ code/cấu hình ESP32. Đã đối chiếu source mạng với bản từng online (khớp trước khi thêm chẩn đoán), provisioning giữ đúng .252. Nạp app-only `net-diag-20261219` sau backup full/verify, mọi vùng dữ liệu ngoài app giữ nguyên. Board tự ping router 2/2 nhưng Mac 0/2; task chờ UTC, bộ đếm UDP nhận bằng 0. Chưa thấy cấu hình sai hoặc chứng minh lỗi MQTT/TLS; chưa xác định nguyên nhân chặn liên lạc ngang. Regression 7 kịch bản + keypad/build đạt. Không đánh dấu web online đạt; chi tiết tại biên bản hardware.

Đối chiếu tiếp: người dùng xác nhận cả hai cùng BSSID .82/channel5/SSID camera. MQTT handshake từ Mac với API TLS hiện có đạt CONNACK Success, không publish dữ liệu giả; config/credential/CA so sánh đều khớp. Bắt gói Mac chưa thấy frame board, board ARP tới Mac unresolved. Network.framework không báo LocalNetworkDenied cho probe. Tái kết nối Mac cùng Wi-Fi không khôi phục LAN.

Đã nạp app chẩn đoán `net-control-v2-20261219` sau backup mới và verify full/app/prefix/tail; dữ liệu lưu giữ nguyên. Board thử power-save=0 và tái kết nối cùng cấu hình vẫn chưa có ARP/UTC; đã restore về power-save=1. Không giữ giả thuyết power-save như bản sửa. Chưa xác định nguyên nhân cuối hoặc sửa được mạng; đang chờ quyền power-cycle router, không factory reset/thay Wi-Fi hoặc router ACL. Chi tiết, SHA và bằng chứng trong HARDWARE_TEST_20261219.md.

Kiểm tra phiên chạy Hardware Lab tiếp theo xác nhận HTTPS trang 5175, API health và đăng nhập quản trị đều trả HTTP 200. PostgreSQL đã ở migration 0011 (head). ESP32-001 có IP Wi-Fi và liên lạc được với gateway, nhưng ARP tới Mac vẫn chưa phân giải và web chưa nhận heartbeat mới. Người dùng sẽ khởi động lại router tại chỗ. Các dịch vụ đang chạy để kiểm tra lại sau khi mạng lên.
