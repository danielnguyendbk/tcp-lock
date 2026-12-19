# TCP Lock

Khóa ESP32 hoạt động cục bộ bằng vân tay/PIN, quản trị tại keypad/LCD và đồng bộ web khi ghép nối. Nguồn nghiệp vụ là docs/IoT_Nghiep_Vu_v1.2.docx, nội dung phiên bản 1.4 ngày 17/12/2026.

## Mã nguồn

| Thư mục | Vai trò |
| --- | --- |
| tcp-lock-Frontend | React responsive tiếng Việt, API mặc định, mode demo riêng |
| tcp-lock-Backend | FastAPI, xác thực Admin, lệnh có revision và bản sao thiết bị |
| tcp-lock-Simulator | Khóa mô phỏng cục bộ với SQLite và MQTT |
| firmware/esp32-arduino/integrated | Firmware ESP32 dùng ESP-IDF/Arduino component |
| firmware/esp32-arduino/transport-probe | Transport TLS dùng chung và công cụ chẩn đoán |
| tcp-lock-Infra | Docker Compose loopback, provisioning và script test |
| docs/history | Báo cáo milestone cũ |

## Chạy local

1. Tạo .env theo .env.example với mật khẩu ngẫu nhiên. Script init-m4-env.py bổ sung credential MQTT còn thiếu.
2. Chạy docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d postgres mosquitto.
3. Cài dependency backend/simulator từ requirements.lock vào virtualenv backend. Đặt DATABASE_URL và các biến TCP_LOCK_MQTT_* bằng môi trường local.
4. Trong tcp-lock-Backend, chạy python -m alembic upgrade head, python -m app.cli create-admin TEN_ADMIN, rồi python -m uvicorn app.main:app --host 127.0.0.1 --port 18080.
5. Trong tcp-lock-Frontend, npm ci và npm run dev.
6. Khởi tạo khóa/simulator tại chỗ, tạo user/vân tay, xác thực Admin và bật ghép nối để web nhận snapshot.

Chi tiết lệnh simulator ở tcp-lock-Simulator/README.md và menu thiết bị ở firmware/esp32-arduino/README.md. Chọn cửa bằng TCP_LOCK_DOOR_ID. Các nút tác động web yêu cầu snapshot đã xác nhận.

PIN web yêu cầu TCP_LOCK_WEB_CERT và TCP_LOCK_WEB_KEY cho HTTPS, đồng thời broker TLS với TCP_LOCK_MQTT_CA_FILE.

## Kiểm tra trước nạp

Mở postgres-test và mosquitto-test bằng profile test trong Compose, rồi chạy python3 tcp-lock-Infra/scripts/test-local.py. Script dùng database tcp_lock_test trên loopback 55434 và SIM-TEST tại 18885.

Frontend có npm run lint, typecheck, test, build, build:api và test:ui. Demo dùng dev:demo/build:demo. Test UI tích hợp dùng test:ui:api với Admin, DB test và simulator đã ghép nối.

Firmware build bằng integrated/build-idf.sh trong image ESP-IDF ghim. Đối chiếu ARTIFACT_SHA256SUMS và SOURCE_SHA256SUMS trước nạp, sau đó nghiệm thu SC-01–32 theo docs/TEST_PLAN.md.

ESP32 đang được kiểm thử tại board; bản sửa PIN/watchdog đã nạp sau backup và verify dữ liệu. Self-test thuật toán trên chip và test vector host đã đạt; thời gian PIN sau sửa và các ca phần cứng còn lại tiếp tục được ghi trong [biên bản hardware](docs/HARDWARE_TEST_20261217.md). Chưa nghiệm thu toàn hệ thống. Kiểm thử KDF tái lập bằng `sh firmware/esp32-arduino/integrated/tests/test-pin-kdf.sh` trong môi trường ESP-IDF.

Nghiệp vụ, kiến trúc, MQTT và kết quả cuối ở docs/BUSINESS_RULES.md, ARCHITECTURE.md, MQTT_CONTRACT.md và PROGRESS.md. Migration/schema lịch sử hỗ trợ nâng cấp DB hiện có. API cấp quyền/lịch cũ đã được gỡ.

Rà soát ngày 19/12/2026: [báo cáo nghiệp vụ và kiểm thử web](docs/REVIEW_20261219.md) ghi kết quả chạy lại với PostgreSQL/MQTT TLS/simulator, các vấn đề UI/audit và phần nghiệm thu phần cứng còn thiếu. Chưa kết luận toàn bộ SC-01–32 đã đạt trên board.

Đã sửa ba lỗi UI/reauth/audit từ báo cáo trên; [kết quả sửa và kiểm thử hồi quy](docs/FIXES_20261219.md) có 5/5 Chrome tích hợp đạt. Runner `tcp-lock-Infra/scripts/test-web-local.py` dùng DB test sạch và simulator tạm, từ chối ghi đè SIM-TEST đã tồn tại. Firmware sửa audit đã build/test host, chưa nạp board.

Mốc tiếp theo: firmware sửa audit đã nạp app-only lên ESP32 sau backup/verify, xác minh vùng dữ liệu giữ nguyên. [Biên bản board ngày 19/12](docs/HARDWARE_TEST_20261219.md) ghi boot và kết quả kiểm Offline thật; kết nối LAN/kiểm thử web online còn chờ, người dùng đang chuyển sang thử mở bằng một vân tay tại cửa.

Nhật ký board xác nhận Dual đã OFF; ID 2 bị từ chối vì user vốn Disabled, ID 1 vẫn Active. Bản sửa màn chờ `door-status-20261219` bỏ Mat log khỏi LCD, giữ thông tin loss trên web và bổ sung lý do quét qua UART. Chi tiết build/test và lần thử ID 1 được cập nhật trong biên bản trên.

Đã xác nhận trên board: LCD mới hiển thị trạng thái đúng; UART có hai lượt ID 1 GRANTED, người dùng quan sát mở và tự khóa lại khoảng 5 giây với reed CLOSED. Đây là kết quả cục bộ với board thật; chưa nghiệm thu web online/LAN và các SC còn lại.


Đang tiếp tục chẩn đoán LAN với cấu hình ESP32 giữ nguyên. ARP từ Mac tới board chưa phân giải; chưa xác nhận ONLINE mới hoặc kiểm thử luồng web với board. Không có quyền quản lý router, đang chờ phép thử ARP tạm phía Mac; xem biên bản hardware ở trên.

Đã kiểm tra source/cấu hình và nạp app `net-diag-20261219` sau backup full/verify, giữ mọi vùng dữ liệu ngoài app. Đo từ ESP32: ping router 2/2, ping Mac 0/2, task đang chờ phản hồi cấp giờ (UDP gửi được, chưa nhận). Chưa phát hiện cấu hình sai; web online vẫn chưa đạt. Regression 7 kịch bản + keypad và build đạt; bằng chứng trong biên bản hardware ngày 19/12.

Trạng thái mới nhất của phiên chẩn đoán: đang chạy `net-control-v2-20261219`, app-only/backup/verify dữ liệu đạt. Đã xác nhận Mac và board cùng SSID/BSSID; TLS/MQTT từ Mac với API backend hiện có đạt, nhưng hai đầu vẫn chưa phân giải ARP cho nhau. Thử tắt power-save/tái kết nối board không khôi phục LAN; đã khôi phục power-save ban đầu. Wi-Fi, vân tay, PIN và cấu hình lưu giữ nguyên. Đang chờ xác nhận quyền khởi động lại router; chưa nghiệm thu ONLINE/web với board.
