# Giao diện theo nghiệp vụ hiện hành

React responsive tiếng Việt, thương hiệu TCP Lock, controls có nhãn và focus, mobile navigation. API là chế độ mặc định. Chế độ demo trong trình duyệt dùng `npm run dev:demo`, có nhãn Mô phỏng.

Các màn hình vận hành gồm Tổng quan, Cửa, Thiết bị, Người dùng, Vân tay, Mã PIN, Nhật ký, Cảnh báo, Bảo mật, Kiểm toán và Tài khoản/cấu hình. Quyền riêng, lịch và quyền tạm thời không có trong điều hướng.

Dashboard tách vị trí reed, lệnh servo, kết nối và security mode. Offline hiển thị dữ liệu cũ/last_seen và khóa nút tác động web. Lịch sử thiếu hiển thị số event mất hoặc chưa sync. Event không có giờ hiển thị Chưa rõ thời gian, giữ sequence.

Thay đổi web chỉ gửi khi thiết bị có snapshot và revision đã xác nhận. Có PENDING/ACCEPTED/EXECUTED/FAILED/TIMEOUT/DENIED. TIMEOUT hiển thị chưa xác nhận kết quả. Tạo user không thêm hàng trước snapshot khóa. Enroll yêu cầu nhập ID muốn lưu. Xóa cần xác nhận và chờ kết quả.

PIN mới và xác nhận dùng input password, 6–8 chữ số. Web yêu cầu nhập lại mật khẩu tài khoản, đổi PIN Admin yêu cầu PIN Admin hiện tại. HTTPS là điều kiện gửi PIN. Sau đổi PIN không có API đọc lại bí mật.

PWA chỉ cache tài nguyên tĩnh. API no-store. Browser không giữ lệnh chờ offline.

Theo yêu cầu thao tác tại board ngày 17/12/2026: A → PIN quản trị → ID vân tay → # → quét hai lần. Không tự tăng ID trong luồng này. Chỉ tạo user/mapping khi lưu mẫu thành công; ID đã có mẫu không bị ghi đè. Menu đầy đủ thêm vân tay cũng yêu cầu chọn ID. B nhập ID cần xóa và xác nhận #. Web yêu cầu nhập ID khi enroll, hiển thị ID liên kết trong danh sách người dùng và có nút Gán tên ở từng dòng vân tay, tác động lên user đang liên kết với ID đó.

Sau sửa ngày 19/12/2026: cấu hình có vùng chỉ đọc “Cấu hình đã xác nhận” theo snapshot và form “Bản chỉnh sửa” riêng. Timeout không đưa bản chỉnh sửa vào vùng đã xác nhận. Sai mật khẩu xác thực lại đổi PIN trả lỗi 403 ngay tại form, giữ phiên hiện hành; phiên hết hạn/không hợp lệ vẫn trả 401 và yêu cầu đăng nhập. Audit mode/Dual mới có thể mở xem giá trị trước/sau bằng nhãn tiếng Việt, dùng được trên mobile. Log cũ thiếu old/new vẫn hiển thị action/source/thời gian sẵn có, không tự suy diễn giá trị lịch sử.

Yêu cầu tại board tiếp theo ngày 19/12: màn chờ LCD cố định trạng thái reed OPEN/CLOSED, lệnh chốt và health vân tay/servo; không luân phiên “Mat log …”. Bộ đếm mất log vẫn giữ và gửi web, không reset để che lịch sử. Đây là lựa chọn hiển thị mới do người dùng yêu cầu; menu quản trị, phản hồi thao tác và cảnh báo cửa mở lâu vẫn theo các UC hiện hành. Servo chưa có lệnh/khởi tạo phải hiện dấu ?, không khẳng định chốt đã khóa hoặc actuator hỏng chỉ vì boot reed OPEN.
