# Lắp mạch TCP-Lock với ESP32 DevKit V1

ESP32 DevKit V1 30 chân điều khiển servo MG90S, đọc AS608 qua UART2 và cập nhật LCD 1602 qua I²C. Bảng dưới ghi tên chân in trên [pinout DevKit V1 của Wokwi](https://github.com/wokwi/wokwi-boards/blob/main/boards/esp32-devkit-v1/board.json). Đối chiếu nhãn in trên board khi nhận hàng, nhất là VIN, 3V3 và GND.

## BOM (Đồng bộ đúng theo 6 đơn linh kiện thực tế đã mua)

### 1. Linh kiện thực tế bạn đã có

| Linh kiện | Số lượng | Trạng thái dùng trong mạch |
| --- | --- | --- |
| ESP32 DevKit V1 30 chân + cáp USB | 1 | Dùng chính (nạp firmware `hardware-esp32`, logic 3,3 V) |
| Cảm biến vân tay AS608 | 1 | Dùng chính qua UART2 (`GPIO16`/`GPIO17`, 57600 bps) |
| LCD 1602 xanh dương 5 V + mạch I²C đã hàn | 1 | Dùng chính qua chuyển mức I²C (`GPIO21`/`GPIO22`, địa chỉ `0x27`) |
| Servo MG90S | 1 | Dùng chính qua PWM 50 Hz (`GPIO18`), cấp nguồn từ rail 5 V ngoài |
| Module chuyển đổi mức logic 5 V ↔ 3,3 V hai chiều (4 kênh) | 1 | Dùng 2 kênh cho LCD I²C (`SDA`/`SCL`), dư 2 kênh dự phòng nếu AS608 cần chuyển mức UART |
| Cảm biến từ MC-38 | 1 | Dùng làm cảm biến cửa (`Reed` trên `GPIO27` + `GND`) |
| Nguồn Adapter 5 V – 2 A (jack DC 5,5 × 2,1 mm) | 1 | Cấp 5 V riêng cho rail breadboard nuôi MG90S + LCD + phía HV chuyển mức |
| Breadboard 830 lỗ | 1 | Lắp chuyển mức, chia rail nguồn 5 V / 3,3 V và `GND` chung |
| Dây Dupont 40P (Cái–Cái 20 cm, Đực–Cái 30 cm, Đực–Đực 20 cm) | 3 bó | Đấu nối breadboard ↔ ESP32 / AS608 / LCD / MG90S / MC-38 |
| Bàn phím cứng 4×4 có nắp | 1 | Dùng chính cho **mở khóa bằng mã PIN** (`4–8` chữ số, `#` xác nhận, `*` xóa 1 ký tự, `A–D` xóa hết) qua quét ma trận 8 GPIO (`D4/D5/D15/D2` hàng, `D32/D33/D14/D13` cột dùng `INPUT_PULLUP` nội — không cần điện trở ngoài) |

### 2. Thành phần không có trong bộ linh kiện hiện tại (giữ tối giản, không bắt buộc mua thêm)

| Thành phần trong thiết kế tham chiếu | Cách xử lý với bộ đồ hiện có |
| --- | --- |
| LED đỏ, LED xanh, điện trở 220 Ω, Buzzer (`GPIO19`, `GPIO25`, `GPIO26`) | Không cần gắn. Firmware `hardware-esp32` vẫn chạy bình thường khi bỏ trống 3 chân này; trạng thái khóa/cảnh báo hiển thị đầy đủ trên **LCD 1602** và **Web App**. |
| Nút nhấn Exit rời (`GPIO23`) | Bỏ trống `GPIO23` (đã bật `INPUT_PULLUP` nội nên không kích giả). Không dùng chân của bàn phím 4×4 để làm nút Exit chung vì 8 chân bàn phím đã dùng để nhập mã PIN. |
| Đầu chuyển jack cái DC 5,5 × 2,1 mm | Bộ hiện có chỉ gồm adapter đầu đực `5,5 × 2,1 mm`. Cần thêm 1 đầu nối jack cái ra terminal **hoặc** trích/nối chắc 2 dây `+5 V` / `GND` từ đầu adapter vào rail nguồn của breadboard (đo đúng cực tính trước khi cấp điện). |

### 3. Lưu ý bổ sung (chỉ dùng nếu đo kiểm thực tế phát sinh)

| Hạng mục | Khi nào cần |
| --- | --- |
| Tận dụng 2 kênh còn lại của mạch chuyển mức 4 kênh | Nếu đo chân `TX` của AS608 thấy > 3,3 V (hoặc module yêu cầu 5 V UART), đưa `TX`/`RX` của AS608 qua 2 kênh trống của module chuyển mức hiện có thay vì mua thêm. |
| Tụ lọc nguồn (470 µF – 1000 µF) | Nếu MG90S gây sụt áp nhẹ trên breadboard khi quay chốt có tải. |

## Rà soát xung đột GPIO (ESP32 DevKit V1 30 chân)

| GPIO | Nhãn trên board | Chức năng trong firmware | Trạng thái xung đột |
| --- | --- | --- | --- |
| GPIO18 | D18 | Servo MG90S (PWM 50 Hz) | Sạch, an toàn khi boot |
| GPIO16 | RX2 | AS608 UART2 RX (nối TX của AS608) | Sạch trên DevKit V1 WROOM-32 (chỉ dùng cho PSRAM trên WROVER) |
| GPIO17 | TX2 | AS608 UART2 TX (nối RX của AS608) | Sạch trên DevKit V1 WROOM-32 |
| GPIO21 | D21 | LCD 1602 I²C SDA | Sạch (đã chuyển LED xanh sang GPIO25 để hết xung đột) |
| GPIO22 | D22 | LCD 1602 I²C SCL | Sạch |
| GPIO26 | D26 | Buzzer (LEDC PWM 2,2 kHz) | Sạch |
| GPIO27 | D27 | Cảm biến cửa (`Reed`, pull-up) | Sạch |
| GPIO23 | D23 | Nút Exit (pull-up) | Sạch |
| GPIO19 | D19 | LED đỏ (Locked) | Sạch |
| GPIO25 | D25 | LED xanh (Unlocked) | Sạch (đã chuyển nút Unknown mô phỏng từ GPIO25 sang GPIO14) |
| GPIO32, 33, 14 | D32, D33, D14 | Mock vân tay (`wokwi-esp32`) / Cột C1–C3 bàn phím 4×4 (`wokwi-as608`, `hardware-esp32`) | Tách theo `#if MockFingerprint`, không bật cùng lúc |
| GPIO13 | D13 | Cột C4 bàn phím 4×4 (`INPUT_PULLUP` nội) | Sạch trên `wokwi-as608` và `hardware-esp32` |
| GPIO4, 5, 15, 2 | D4, D5, D15, D2 | Hàng R1–R4 bàn phím 4×4 | Quét Hi-Z từng hàng; riêng `GPIO2` (LED onboard) được kéo HIGH ngắn (`CAP_0`) khi quét hàng R1–R3 và nhả Hi-Z khi rảnh để tránh sụt áp cột từ LED tích hợp trên DevKit V1; không giữ phím hàng R4 (`* 0 # D`) khi nạp/boot qua UART |

## Đấu dây thực tế (chỉ dùng các linh kiện bạn đã có)

| Thiết bị | Chân thiết bị | Đấu tới ESP32 / Breadboard |
| --- | --- | --- |
| Nguồn 5 V – 2 A | `+5 V` / `GND` | Đưa vào rail `+` / `-` (GND chung) của breadboard 830 lỗ |
| ESP32 DevKit V1 | `GND`, `3V3`, USB | `GND` nối rail `-` chung trên breadboard; `3V3` nối vào chân `LV` của mạch chuyển mức; nạp/giữ log qua cáp USB máy tính |
| MG90S | Dây cam/vàng (Signal) | `D18` (`GPIO18`) |
| MG90S | Dây đỏ (`V+`), nâu (`GND`) | Rail `+5 V` và rail `-` chung trên breadboard (**không** lấy từ `3V3` ESP32) |
| AS608 | `TX` | `RX2` (`GPIO16`) — trực tiếp nếu AS608 dùng logic 3,3 V (hoặc qua kênh 3 mạch chuyển mức nếu là 5 V) |
| AS608 | `RX` | `TX2` (`GPIO17`) — trực tiếp nếu 3,3 V (hoặc qua kênh 4 mạch chuyển mức nếu 5 V) |
| AS608 | `VCC`, `GND` | Theo nhãn chân module AS608 nhận được (thường `3V3` hoặc `5V` tùy module), chung rail `GND` |
| Chuyển mức 4 kênh | `LV`, `HV`, `GND` | `LV` → `3V3` ESP32; `HV` → rail `+5 V`; cả hai chân `GND` → rail `-` chung |
| LCD 1602 I²C | `VCC`, `GND` | Rail `+5 V` và rail `-` chung |
| LCD 1602 I²C | `SDA`, `SCL` | `HV1` / `HV2` của mạch chuyển mức; phía `LV1` / `LV2` nối `D21` (`GPIO21` SDA) và `D22` (`GPIO22` SCL) |
| Cảm biến từ MC-38 | 2 dây không phân cực | 1 dây → `D27` (`GPIO27`), 1 dây → rail `-` (`GND`). Áp sát 2 mảnh nam châm là `CLOSED`, tách ra là `OPEN` |
| Bàn phím 4×4 (hàng R1–R4) | Chân `R1, R2, R3, R4` | `D4` (`GPIO4`), `D5` (`GPIO5`), `D15` (`GPIO15`), `D2` (`GPIO2`) |
| Bàn phím 4×4 (cột C1–C4) | Chân `C1, C2, C3, C4` | `D32` (`GPIO32`), `D33` (`GPIO33`), `D14` (`GPIO14`), `D13` (`GPIO13`) *(bật pull-up nội, không cần trở ngoài)* |
| Nút Exit (`GPIO23`), LED, Buzzer | `D23`, `D19`, `D25`, `D26` | **Để trống** (bộ hiện có không có nút/LED/Buzzer rời; không ảnh hưởng firmware) |

```mermaid
flowchart LR
    USB[USB dữ liệu] --> ESP[ESP32 DevKit V1]
    ESP -->|GPIO18 PWM| SERVO[MG90S]
    S5[Nguồn servo 5 V riêng] --> SERVO
    ESP -->|GPIO17 TX2 tới RX| AS[AS608]
    AS -->|TX tới GPIO16 RX2| ESP
    ASP[Nguồn theo đúng module] --> AS
    ESP <-->|GPIO21 SDA và GPIO22 SCL| LV[LV 3.3 V]
    LV <--> SHIFT[Chuyển mức I2C hai chiều]
    SHIFT <--> HV[HV 5 V]
    HV <--> LCD[LCD 1602 backpack]
    ESP --> GND[GND chung]
    LCD --> GND
    S5 --> GND
    AS ---|Chân GND| GND
```

1. Khi chưa cấp điện, xác nhận đầu nối AS608 theo nhãn PCB và tài liệu của người bán. Tài liệu họ AS608 ghi nguồn 3,3–6 V, UART TTL và tốc độ mặc định 57600, nhưng chưa xác nhận pinout, điện áp nguồn hay biên độ TX của linh kiện đã đặt. Khi biết đúng chân nguồn, đo TX ở mức nghỉ trước khi nối GPIO16. Dùng chuyển mức UART phù hợp nếu cần. [Thông số họ AS608](https://robu-prod-media.s3.ap-south-1.amazonaws.com/uploads/2020/08/AS608-Optical-Fingerprint-Sensor-Fingerprint-Module.pdf)
2. Cấp 5 V cho LCD và đo pull-up của SDA/SCL trên backpack ở phía HV. Phía ESP32 phải lên 3,3 V khi rảnh. Dùng chuyển mức I²C hai chiều và pull-up đúng từng phía. Firmware dùng 0x27 theo cấu hình phổ biến, kiểm tra địa chỉ và sơ đồ PCF8574 của backpack trước khi thay hằng `LcdAddress`. [Khuyến nghị ESP32](https://documentation.espressif.com/esp32_datasheet_en.html) · [PCA9306](https://www.ti.com/product/PCA9306)
3. Thử servo chưa lắp tải, cấp 5 V riêng và nối GND chung. Giữ đường 5 V servo độc lập với cổng USB và chân 3V3. Kiểm tra góc đóng/mở trước khi gắn chốt và dùng cơ cấu thoát cơ khí độc lập. [Thông số MG90S TowerPro](https://towerpro.com.tw/product/mg90s-3/)

Wokwi dùng VIN của board mô phỏng để cấp nguồn cho LCD và servo. Nút mô phỏng slot 12, 13 và vân tay lạ dùng GPIO32, 33 và 14. Profile AS608 thật dành ba chân đó và đọc UART2. Bản mô phỏng UART thay ba nút bằng custom chip.

## Build và cấu hình phần cứng thật

```powershell
.\tcp-lock-Firmware\build.ps1 -Target hardware-esp32
.\tcp-lock-Infra\scripts\start-wokwi-demo.ps1 -Hardware -BrokerHostName '<broker DNS>' -BrokerCaFile '<CA PEM>'
```

Nạp `.pio/build/hardware-esp32/firmware.merged.bin` vào ESP32 tại offset `0x0` bằng esptool. Ảnh gồm bootloader, partition table và app. Kiểm tra đúng cổng COM của board.

```powershell
$pioPython = "$env:LOCALAPPDATA\TcpLockM5\venv\Scripts\python.exe"
& $pioPython -m platformio pkg exec -p tool-esptoolpy -- esptool.py --chip esp32 --port COMx write_flash 0x0 tcp-lock-Firmware/.pio/build/hardware-esp32/firmware.merged.bin
```

Profile thật đăng ký `ESP32-AS608` cho `DOOR-HW` trong DB demo. Broker TLS dùng tài khoản `backend` và `ESP32-AS608`, ACL chỉ cho phép namespace `iot/v1/devices/ESP32-AS608/`. Lấy giá trị dành riêng cho phần cứng từ `TCP_LOCK_HW_MQTT_*` trong `.env`.

Serial 115200 nhận hai lệnh cấu hình lần đầu. Dùng hex chữ thường cho byte UTF-8 để giữ khoảng trắng trong SSID hoặc khóa Wi-Fi. Dùng `-` cho Wi-Fi mở. Hex chỉ là cách biểu diễn dữ liệu.

```text
wifi-config <ssid-hex> <wifi-password-hex-or->
provision <device-password> <policy-key> mqtts://<broker-dns>:8883
```

Đăng nhập web và chọn **Vân tay**. Khi đăng ký, đặt ngón, nhấc, sau đó đặt lại cùng ngón theo LCD. AS608 giữ template. Khi xóa, cảm biến xóa slot trước và backend gỡ liên kết sau ACK. Nếu cảm biến đã thực thi nhưng mất ACK, đối chiếu lịch sử và gửi lại yêu cầu xóa cùng slot qua API quản trị trước khi dùng lại slot.
