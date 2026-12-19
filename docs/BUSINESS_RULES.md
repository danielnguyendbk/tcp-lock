# Nghiệp vụ hiện hành

Nguồn là toàn bộ DOCX `docs/IoT_Nghiep_Vu_v1.2.docx`. Trang đầu ghi phiên bản **1.4**, cập nhật 17/12/2026. SHA-256 của bản trong repo và bản người dùng gửi đều là `3790dfff5294ce77640e94e34e6482441cfa901f2765402c39a41f8814222222`. DOCX được giữ nguyên.

Người dùng đã xác nhận áp dụng PIN mở cửa/PIN quản trị và dữ liệu cục bộ không TTL/NTP thay cho hai giới hạn cũ trong AGENTS.md. Các báo cáo M1–M5 trước ngày này là bằng chứng lịch sử theo nghiệp vụ trước.

## Quyết định tại khóa

ESP32 sở hữu user, liên kết slot–user, PIN verifier, mode, dual và cấu hình. AS608 giữ template. Khóa dùng dữ liệu bền vững cả khi chưa ghép web, mất mạng lâu ngày hoặc thiếu giờ tin cậy. Backend nhận bản sao metadata và nhật ký. Quyền riêng theo user/cửa, lịch và quyền tạm thời nằm ngoài phạm vi bản này.

NORMAL không dual chấp nhận một vân tay Active có mapping hợp lệ hoặc PIN mở cửa. ELEVATED hoặc dual yêu cầu hai người Active khác nhau bằng vân tay. Kiểm lại người thứ nhất ở lượt cuối. LOCKDOWN chặn xác thực mở thông thường và remote. Exit xử lý cục bộ trong mọi mode.

PIN gồm 6–8 chữ số, hai loại khác nhau. PBKDF2-HMAC-SHA256 với salt ngẫu nhiên và 100.000 vòng tạo verifier cục bộ. PIN quản trị xác thực menu, PIN mở cửa dùng chung không gắn danh tính. Phiên menu hết sau 30 giây, reboot hủy phiên. Đổi PIN quản trị phải xác minh PIN hiện tại. Web yêu cầu xác thực lại mật khẩu Admin, HTTPS và MQTT TLS.

## Thời gian và bộ đếm

Reed OPEN/CLOSED độc lập lệnh servo LOCKED/UNLOCKED, heartbeat ONLINE/OFFLINE và mode. ACK servo ghi kết quả lệnh. Sau unlock khi chưa OPEN, tự khóa theo 5–15 giây, mặc định 5. Khi đã OPEN, chờ CLOSED ổn định 1,5 giây. Không khóa khi reed OPEN.

Cảnh báo cửa mở dùng 5–60 phút, mặc định 5, chụp ngưỡng đầu mỗi chu kỳ OPEN. CLOSED giải quyết cảnh báo. Biometric cảnh báo ở lần không nhận diện thứ 5, cooldown chọn 5/10/15/20 hoặc tắt và 15–300 giây bước 15. Slot AS608 nhận diện reset chuỗi kể cả Disabled hoặc thiếu mapping. PIN mở cửa và PIN quản trị mỗi loại có bộ đếm riêng 5 sai/15 giây. Cooldown mở cửa chặn fingerprint/PIN/remote, Exit vẫn hoạt động. Cooldown lưu để reboot tiếp tục hạn chế khi không biết thời gian đã qua.

Dual dùng đồng hồ đơn điệu 30–60 giây, bước 5, mặc định 30. Phiên đang chạy giữ thời hạn lúc bắt đầu. Đổi mode hoặc reboot hủy dual.

## Risk và nhật ký

Rule triển khai dùng cửa sổ đơn điệu 60 giây, UNKNOWN_FINGERPRINT và INVALID_PIN +1, USER_DISABLED +2, DOOR_LEFT_OPEN +3, REMOTE_UNLOCK_BY_ADMIN +1. MEDIUM từ 3, HIGH từ 8. HIGH nâng NORMAL lên ELEVATED, giữ mode qua reboot. Đây là lựa chọn triển khai vì DOCX không ấn định trọng số hoặc điểm cắt. Log cũ đồng bộ không chạy lại risk.

Nhật ký vòng ưu tiên ghi đè truy cập thông thường trước nhóm từ chối/bảo mật/quản trị. Báo số event mất. Dữ liệu xác thực có vùng lưu riêng, đầy log không chặn mở hợp lệ. Thời gian chưa tin cậy lưu null và sequence, backend giữ nguyên. Event ID chống trùng, ACK sau commit. Bản firmware demo giới hạn 16 user, 24 mapping và 16 event cục bộ để giới hạn NVS và gói MQTT 8 KiB. Simulator giữ tối đa 500 event. Các giới hạn này cần được đánh giá lại khi tăng quy mô.

## Thay đổi và đối soát

Mọi thay đổi web có command ID, expected_revision, hạn tiếp nhận 5 giây và đúng phiên kết nối. Enroll/delete có thời hạn hoàn thành 60 giây. ESP32 ghi ID trước tác động, kiểm revision, lưu dữ liệu trước kết quả. Web chỉ dùng snapshot/receipt đã xác nhận. Mất ACK hiển thị chưa xác nhận và đối soát, không tự phát lại. Reconnect ưu tiên revision khóa, snapshot đầy đủ loại bỏ liên kết đã xóa.

Xóa vân tay vô hiệu mapping bền vững trước lệnh xóa sensor. Lỗi sensor giữ quyền bị thu hồi và báo lỗi. Slot còn template chưa mapping không được mở cửa. Thêm vân tay kiểm trùng bằng AS608 và chỉ commit mapping sau Store thành công.
