# ESP32 trên Wokwi · M5

Firmware ESP-IDF cho ESP32 Dev Module. Sơ đồ mô phỏng dùng nút nhấn làm đầu vào slot vân tay, công tắc làm reed switch, cùng servo và buzzer. Các chân dưới đây dành cho sơ đồ Wokwi.

- GPIO 32 và 33 quét slot 12, 13. GPIO 25 gửi vân tay lạ.
- GPIO 27 đọc công tắc cửa. GPIO 18 điều khiển servo và GPIO 26 điều khiển buzzer.
- Servo khởi động ở trạng thái khóa và tự khóa lại sau 5 giây. Công tắc cửa đổi trạng thái độc lập.
- ESP32 lấy thời gian từ challenge có chữ ký trên MQTT. Cache policy và access queue lưu trong NVS. Quyền ngoại tuyến chỉ áp dụng khi NORMAL, dual tắt và đủ điều kiện trong toàn bộ khoảng sai số thời gian. Nếu thiếu thời gian UTC đáng tin, thiết bị từ chối và ghi lý do ở serial. Mỗi hàng đợi giữ tối đa 50 access events có timestamp hợp lệ.

## Build trên Windows

Chạy từ root workspace.

```powershell
.\tcp-lock-Firmware\build.ps1
```

Script dùng venv PlatformIO riêng và staging không dấu cách tại `%LOCALAPPDATA%\TcpLockM5`. Kết quả được chép vào `tcp-lock-Firmware/.pio/build/wokwi-esp32/`. Wokwi nạp bootloader, partition table và firmware theo `wokwi/flasher_args.json`. Build mặc định khởi động khóa và chờ provisioning qua UART. Các giá trị MQTT đọc từ NVS sau khi provisioning.

## Chạy gateway local và backend dành riêng cho Wokwi

```powershell
python tcp-lock-Infra/scripts/init-m4-env.py
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile wokwi up -d --wait postgres-wokwi mosquitto-wokwi
. .\tcp-lock-Infra\scripts\mqtt-env.ps1 -Wokwi
Set-Location tcp-lock-Backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.mqtt.wokwi_registry
$env:TCP_LOCK_ADMIN_PASSWORD = $TcpLockValues.TCP_LOCK_WOKWI_ADMIN_PASSWORD
.\.venv\Scripts\python.exe -m app.cli create-admin admin
Remove-Item Env:TCP_LOCK_ADMIN_PASSWORD
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18082
```

Mở terminal thứ hai từ root.

```powershell
Set-Location tcp-lock-Frontend
$env:TCP_LOCK_API_TARGET = 'http://127.0.0.1:18082'
$env:VITE_TCP_LOCK_DOOR_ID = 'DOOR-WOKWI'
npm.cmd run dev:api -- --port 5175 --strictPort
```

Trong VS Code, mở thư mục `tcp-lock-Firmware` và khởi động **Wokwi: Start Simulator** với Private IoT Gateway đã được cấp phép. ESP32 kết nối `host.wokwi.internal:18886`. Khi serial báo `PROVISION_REQUIRED`, gửi `provision <TCP_LOCK_WOKWI_MQTT_DEVICE_PASSWORD> <TCP_LOCK_WOKWI_MQTT_POLICY_KEY>` với giá trị từ `.env` qua cửa sổ Private Gateway local. Giữ hai giá trị trong môi trường riêng cho Wokwi.

Sau `CLOCK VERIFIED` và `POLICY APPLIED`, đăng nhập [dashboard Wokwi local](http://127.0.0.1:5175/), tạo người dùng, đăng ký slot và cấp quyền với lịch đang hiệu lực. Thử nút slot, công tắc cửa và nút mở khóa từ xa. Serial hỗ trợ `status`, `scan <slot|unknown>`, `wifi off`, `wifi on`, `enroll fail`, `enroll ok`. Khi kết nối lại, queue chỉ giảm sau ACK.

## Kiểm thử

- `test/edge_test.cpp` chạy logic C++ trên host với C++17.
- `python -m app.mqtt.wokwi_probe` chạy trong backend với profile Wokwi kiểm tra Mosquitto local, nonce thời gian, heartbeat và chữ ký policy bằng Python.
- `wokwi-cli . --scenario wokwi/boot-gpio.yaml` chạy từ thư mục firmware khi đã cấu hình tài khoản Wokwi CI. Scenario boot kiểm tra servo khóa và từ chối quét trước provisioning. Luồng MQTT + servo cần phiên chạy Wokwi qua Private Gateway.
- Kết quả và phạm vi nghiệm thu trong [PROGRESS.md](../docs/PROGRESS.md).

Tham khảo [Wokwi PlatformIO](https://docs.wokwi.com/vscode/platformio), [Private IoT Gateway](https://docs.wokwi.com/guides/esp32-wifi) và [Wokwi CLI](https://docs.wokwi.com/wokwi-ci/cli-usage).
