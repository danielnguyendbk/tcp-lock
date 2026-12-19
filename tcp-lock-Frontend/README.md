# Frontend TCP Lock

npm run dev và npm run build dùng API thật. npm run dev:api là alias chế độ API. npm run dev:demo, build:demo và preview:demo dùng dữ liệu mô phỏng riêng có nhãn.

Cấu hình TCP_LOCK_API_TARGET cho proxy, mặc định http://127.0.0.1:18080. HTTPS local nhận TCP_LOCK_WEB_CERT và TCP_LOCK_WEB_KEY. Proxy đặt forwarded scheme theo HTTPS thực tế. PIN chỉ gửi qua HTTPS. WebSocket dùng cùng origin.

Các route truy cập theo lịch/quyền riêng được đưa khỏi điều hướng. Thay đổi chờ snapshot thiết bị, lỗi hoặc timeout hiển thị rõ. Offline giữ last_seen và khóa thao tác web.

npm run lint, typecheck, test, build, build:api và test:ui kiểm tra frontend. test:ui:api yêu cầu backend test, Admin và simulator đã ghép nối theo môi trường test riêng.
