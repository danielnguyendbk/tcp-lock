# Enrollment theo thiết bị sở hữu dữ liệu

POST /api/doors/{door}/commands/local với Admin cookie và X-TCP-Lock-Request=web. Body gồm requestId UUID, expected_revision và change có action ENROLL, user UUID và slot. slot=0 hoặc bỏ slot yêu cầu thiết bị chọn vị trí trống.

API kiểm online, revision xác nhận và thiết bị đang rảnh, tạo command EDGE và publish một lần. expires_at là hạn tiếp nhận 5 giây. complete_by là hạn hoàn tất 60 giây. Thiết bị kiểm lại revision và quyền, ghi receipt ACCEPTED trước lấy mẫu.

ESP32 kiểm trùng với AS608, lấy hai mẫu cùng ngón tay, kiểm slot còn trống, lưu template rồi mapping bền vững. Nếu mapping không lưu được, xóa/vô hiệu slot vừa tạo. Web dùng snapshot có mapping và receipt EXECUTED để báo thành công.

DELETE_PRINT yêu cầu user/slot hiện tại và xác nhận UI. Thiết bị vô hiệu mapping bền vững trước lệnh xóa template. Thất bại sensor báo FAILED, vân tay vẫn bị từ chối mở cửa. Đối soát kết quả sau reconnect bằng command ID/receipt và snapshot, không tự gửi lại command timeout.

Simulator mô phỏng slot/template và độ trễ sensor. Kết quả simulator không xác nhận hành vi AS608 vật lý. Ca kiểm hai lần lấy mẫu, nhấc ngón và mất nguồn giữa Store/commit còn cần chạy trên board.
