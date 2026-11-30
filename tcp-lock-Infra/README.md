# Hạ tầng TCP Lock

`compose.yaml` cung cấp PostgreSQL và Mosquitto. Môi trường chính dùng volume PostgreSQL `pgdata` và Mosquitto cổng 18884. Profile `test` có PostgreSQL tmpfs và Mosquitto cổng 18885, tài khoản thiết bị riêng SIM-TEST. Profile `wokwi` dành riêng cho SIM-WOKWI, dùng PostgreSQL cổng 55436 và Mosquitto cổng 18886. Các port host bind loopback.

```powershell
python tcp-lock-Infra/scripts/init-m4-env.py
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile mqtt up -d --wait postgres mosquitto
docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile test up -d --wait postgres-test mosquitto-test
```

Script khởi tạo giữ giá trị đã có trong `.env` và sinh riêng các giá trị còn thiếu. Mosquitto băm password file trong tmpfs lúc khởi động. ACL giới hạn từng thiết bị theo topic. Xem [cách chạy backend](../tcp-lock-Backend/README.md), [simulator](../tcp-lock-Simulator/README.md), [firmware Wokwi](../tcp-lock-Firmware/README.md) và [hợp đồng MQTT](../docs/MQTT_CONTRACT.md).
