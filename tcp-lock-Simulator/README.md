# Python Simulator

Entry point mặc định dùng khóa cục bộ theo DOCX ngày 17/12/2026. Không cấu hình MQTT vẫn khởi tạo và vận hành được. Dùng cùng Python environment đã cài requirements.lock của backend và simulator, đặt PYTHONPATH trỏ đến thư mục src.

```sh
PYTHONPATH=tcp-lock-Simulator/src tcp-lock-Backend/.venv/bin/python -m tcp_lock_sim --db /tmp/tcp-lock-demo.sqlite
```

Lệnh `setup` hỏi hai PIN và xác nhận bằng nhập ẩn. `admin` xác thực PIN quản trị. `user Tên` tạo user và in UUID. `add UUID 1` enroll mô phỏng. `scan 1`, `pin`, `exit`, `open`, `close` dùng tại cửa. `disable UUID`, `enable UUID`, `delete UUID 1`, `change-pin ADMIN` hoặc `change-pin UNLOCK`, `mode LOCKDOWN single` dùng trong phiên Admin. `settings JSON` đặt cấu hình hợp lệ. `logout` đóng menu.

Để ghép web, cấu hình TCP_LOCK_MQTT_DEVICE_ID/HOST/PORT/DEVICE_PASSWORD/POLICY_KEY, CA_FILE khi TLS. Trong phiên Admin gọi `pair`, `online` kết nối lại, `offline` ngắt, `unpair` tháo ghép. Thông tin xác thực cục bộ vẫn nằm trong file SQLite. `status` chỉ in snapshot công khai.

Dữ liệu mô phỏng gồm slot có mẫu, mapping, PIN verifier, policy, revision, cooldown và journal. Không có thao tác quét sinh trắc học vật lý. Nhật ký tối đa 500 event, có số event mất. Dữ liệu SQLite tạo mới có quyền file 0600.

```sh
cd tcp-lock-Simulator
../tcp-lock-Backend/.venv/bin/pytest -q
```
