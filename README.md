# TCP Lock

Web App tiếng Việt quản lý truy cập cửa với React/Vite, FastAPI, PostgreSQL, MQTT 5 và WebSocket. Wokwi ESP32 là bộ mô phỏng phần cứng chính cho demo TCP-Lock. Python Simulator tiếp tục phục vụ kiểm thử tự động qua MQTT. Xem phạm vi kiểm chứng trong [PROGRESS.md](docs/PROGRESS.md).

## Chạy chế độ API trên Windows

Làm theo hướng dẫn khởi tạo PostgreSQL, migration và tài khoản trong [Backend README](tcp-lock-Backend/README.md). Sau khi FastAPI chạy ở cổng 18080, mở terminal thứ hai.

```powershell
cd tcp-lock-Frontend
npm.cmd ci
npm.cmd run dev:api -- --port 5174
```

Mở [http://127.0.0.1:5174](http://127.0.0.1:5174/) và đăng nhập bằng tài khoản quản trị đã tạo. Chế độ này lưu người dùng, quyền, lịch, chính sách và kiểm toán vào PostgreSQL. Mở **Bảo mật** để đổi chế độ hoặc bật xác nhận hai người. **Quyền tạm thời** yêu cầu người dùng có ID vân tay liên kết với thiết bị. Khi chạy [Python Simulator](tcp-lock-Simulator/README.md), dashboard hiển thị heartbeat, cảm biến, chốt và ACK qua MQTT. Mở **Vân tay** để gán ID vị trí mẫu, sau đó thử quét từ console simulator.

## Chạy hồ sơ Wokwi trên Windows

```powershell
.\tcp-lock-Firmware\build.ps1
.\start-demo.ps1
```

Lệnh `.\start-demo.ps1` tự nạp cấu hình broker TLS từ `.env` (`TCP_LOCK_MQTT_HOST`, `TCP_LOCK_MQTT_PORT`, `TCP_LOCK_MQTT_CA_FILE`), chạy PostgreSQL Wokwi, migration, FastAPI (`127.0.0.1:18082`, `TCP_LOCK_PACKET_SKEW=15`), Vite (`127.0.0.1:5175`) rồi mở Web App và Wokwi (`https://wokwi.com/projects/305457271083631168`). Dùng `-LocalBroker` nếu muốn chạy Mosquitto loopback với Private Gateway hoặc `-Hardware` cho hồ sơ phần cứng thật `ESP32-AS608`.

[Hướng dẫn Wokwi](tcp-lock-Firmware/README.md) có cách nạp ảnh ESP-IDF lên Wokwi Web, các bước thao tác thủ công, sơ đồ GPIO và kịch bản demo. Mở [dashboard Wokwi local](http://127.0.0.1:5175/) sau khi khởi động frontend và backend theo hướng dẫn. Public Gateway cần broker demo qua TLS và kết nối mạng ra `netwi.wokwi.com:443`. Private Gateway dùng broker Docker trên loopback.

## Chạy chế độ AIoT Edge Simulation trên Windows

```powershell
.\tcp-lock-Backend\.venv\Scripts\python.exe tcp-lock-AI\scripts\fetch_assets.py
.\start-aiot-demo.ps1 -EnableAI -CameraSource video_file
```

Mở [http://127.0.0.1:5174/ai](http://127.0.0.1:5174/ai) sau khi đăng nhập. Xem thêm [Kiến trúc AI](docs/AI_ARCHITECTURE.md), [Hướng dẫn mô phỏng](docs/AI_SIMULATION_GUIDE.md), [Đánh giá hiệu năng](docs/AI_BENCHMARK.md), [Triển khai LAN/Tunnel](docs/AI_DEPLOYMENT.md) và [Hướng dẫn ESP32-CAM Phase 7](docs/ESP32_CAM_INTEGRATION_GUIDE.md).

## Chạy M1 trên Windows

Đã kiểm tra trên Node.js 22.20.0 và npm. Kiểm thử giao diện tự động dùng Google Chrome.

```powershell
cd tcp-lock-Frontend
npm.cmd ci
npm.cmd run build
npm.cmd run preview -- --port 5173
```

Mở [http://127.0.0.1:5173](http://127.0.0.1:5173/) và chọn **Vào với vai trò quản trị viên mẫu**. Mở **Bộ mô phỏng** để đổi phản hồi ACK, ngắt thiết bị, đổi trạng thái cửa hoặc quét vân tay mẫu. Trong bản build, trình duyệt hỗ trợ PWA có thể hiện nút cài đặt sau khi tải trang. Dữ liệu mẫu được khởi tạo lại khi tải lại ứng dụng.

Dùng `npm.cmd run dev` khi phát triển. Lệnh kiểm tra và kết quả theo milestone nằm trong [docs/PROGRESS.md](docs/PROGRESS.md).

## Cấu trúc

- `tcp-lock-Frontend/` chứa React, TypeScript, Vite, adapter mô phỏng và adapter API.
- `tcp-lock-AI/` chứa Camera Abstraction Layer, YuNet/SFace Face Pipeline, YOLOX Person Detector, ByteStyleTracker, Loitering/Tailgating Analytics và benchmark.
- `tcp-lock-Backend/` chứa FastAPI, SQLAlchemy, migration Alembic và API tests với PostgreSQL.
- `tcp-lock-Simulator/` chứa thiết bị ảo Python qua MQTT, cache và hàng đợi SQLite.
- `tcp-lock-Firmware/` chứa firmware ESP32, [cách build và chạy Wokwi](tcp-lock-Firmware/README.md).
- `tcp-lock-Infra/` chứa Docker Compose cho PostgreSQL và Mosquitto, với môi trường test riêng.
- `docs/` chứa đặc tả nghiệp vụ gốc, kế hoạch, hợp đồng MQTT và tiêu chí nghiệm thu.
- `.claude/`, `AGENTS.md` và `CLAUDE.md` chứa hướng dẫn phát triển. `certs/` dành cho chứng chỉ local.

Mốc nghiệp vụ đối chiếu theo [DOCX v1.1](docs/IoT_Smart_Access_Control_Nghiep_Vu_v1.1.docx). Thiết kế TCP Lock dùng thương hiệu riêng và tham khảo bố cục tại [docs/references/ttlock/](docs/references/ttlock/README.md).
