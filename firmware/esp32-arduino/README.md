# ESP32 Arduino firmware

Đây là firmware chính cho board ESP32 đang dùng cùng cảm biến vân tay AS608, servo, reed switch, keypad, LCD I2C và buzzer. Sketch hiện xử lý xác thực và điều khiển cục bộ; chưa kết nối Wi-Fi, MQTT, backend hoặc web.

## Cấu trúc

- `IoT_ESP32/IoT_ESP32.ino`: sketch Arduino.
- Sơ đồ chân và các hằng số thời gian được khai báo ở đầu sketch để đối chiếu với cách đấu dây thực tế.

## Chân đang cấu hình trong sketch

| Thiết bị | ESP32 |
|---|---|
| Servo | GPIO 13 |
| Reed switch cửa | GPIO 4, `INPUT_PULLUP`; sketch coi HIGH là OPEN |
| Nút mở từ bên trong | GPIO 5, nhấn mức LOW |
| Buzzer | GPIO 23, cấu hình active-low |
| AS608 UART2 RX/TX | GPIO 16 / GPIO 17, 57600 baud |
| LCD I2C SDA/SCL | GPIO 21 / GPIO 22 |
| Keypad hàng | GPIO 27, 14, 19, 18 |
| Keypad cột | GPIO 32, 33, 25, 26 |

Đối chiếu pinout với đúng board và sơ đồ đấu dây của nhóm trước khi nạp. Không coi góc servo được lệnh là bằng chứng chốt cơ khí đã di chuyển; kiểm tra cơ cấu thực trong nghiệm thu.

## Thư viện

Sketch include `LiquidCrystal_I2C`, `Adafruit_Fingerprint`, `ESP32Servo` và `Keypad`. `Wire` và `Preferences` thuộc Arduino core. Phiên bản thư viện/board package chưa được khóa trong repo và build của sketch chưa được xác minh trong môi trường hiện tại.

Mở `IoT_ESP32/IoT_ESP32.ino` bằng Arduino IDE, chọn đúng board ESP32 và cổng COM/serial, cài các thư viện còn thiếu theo Library Manager, rồi chạy Verify trước khi Upload.

## Hành vi hiện tại và phần còn thiếu

- Enrollment yêu cầu PIN quản trị, chọn ID cảm biến rồi quét cùng ngón tay hai lần. Mẫu được lưu trong bộ nhớ của AS608.
- Khi cảm biến nhận ra ID đã lưu, sketch mở servo trực tiếp. Chưa có liên kết ID với hồ sơ người dùng, quyền cửa hoặc lịch truy cập.
- Có PIN mở cửa mặc định `1234`; đây là điểm cần xử lý trước khi dùng theo yêu cầu bảo mật của project.
- Trạng thái và log hiện chỉ được in/hiển thị cục bộ. Web/backend không nhận heartbeat, telemetry, access log, enrollment result hoặc remote command từ sketch.
- Thời gian khóa phạt và cảnh báo cửa mở hiện lần lượt là 15 giây sau 5 lần sai và 5 phút cửa mở. Đối chiếu các giá trị này với kịch bản nghiệm thu trước khi demo.

## Trạng thái kiểm thử

Chưa có kết quả build sketch, kiểm thử trên AS608, đo hành trình servo, xác minh mức logic reed/buzzer, hoặc chạy các SC trên phần cứng được ghi nhận trong repo. Xem [tiến độ](../../docs/PROGRESS.md) và [kế hoạch nghiệm thu](../../docs/TEST_PLAN.md). Kết quả Python Simulator không thay thế kiểm thử trên board này.
