# TCP Lock Frontend

```powershell
npm.cmd ci
npm.cmd run dev
```

Để kiểm tra PWA, chạy `npm.cmd run build` rồi `npm.cmd run preview -- --port 5173`. Chọn vai trò quản trị viên mẫu. Service worker cache tài nguyên app shell. Phiên mẫu thuộc tab trình duyệt. Dữ liệu hồ sơ, cửa, lệnh và log nằm trong bộ nhớ và được khởi tạo lại khi tải lại.

## Chế độ API

Sau khi khởi động backend trên `127.0.0.1:18080`, chạy `npm.cmd run dev:api -- --port 5174`. Để chạy bản PWA của chế độ API, dùng `npm.cmd run build:api` rồi `npm.cmd run preview:api -- --port 5174`. Cả hai lệnh đều proxy `/api` cùng origin. Bản build API dành cho staging cần reverse proxy HTTPS chuyển `/api` đến FastAPI. Cookie và dữ liệu quản trị đi qua request `no-store`. Khi endpoint lỗi, UI hiển thị lỗi kết nối. Các trang Bảo mật, Quyền tạm thời và Cảnh báo đọc và ghi chính sách M3 qua API. Nút Làm mới lấy trạng thái chính sách và bằng chứng mới nhất.

## Kiểm thử

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npm.cmd run test:ui
```

Playwright M1 dùng Google Chrome trên máy và chạy server preview tại `127.0.0.1:4173`. Với test Chrome qua API và DB thật, dùng [script test M2](../tcp-lock-Backend/README.md#kiểm-thử-với-postgresql-riêng).

## Cấu trúc

- `src/types/access.ts` định nghĩa mô hình và giao diện `AccessService` cho UI.
- `src/mocks/` triển khai trạng thái mẫu và các phản hồi có thể chọn. `/simulator` dùng các chức năng mô phỏng riêng của adapter.
- `src/services/api-access.ts` triển khai đọc/ghi qua REST với cookie cùng origin và tách riêng chế độ API.
- `src/pages/` chứa tổng quan và các màn hình nghiệp vụ. `src/components/` chứa điều khiển giao diện dùng chung.
- `tests/` kiểm tra adapter bằng Vitest và kiểm tra trình duyệt bằng Playwright.
