# M5 · Sao lưu firmware gốc TCP Lock

Ngày 10/12/2026 (UTC+7). Branch `feature/arduino-iot-integration`, HEAD `ceb32a7a95297c590a4802069f6da5f72fd14796`.

**BACKUP PASS.** Hai lượt đọc độc lập từ offset 0 cho cùng kích thước **4.194.304 byte** và cùng SHA-256 `518530df80eb2e3a943a9377f0474b3bcd1884f827ae05e55409e89f7cbe1a47`. Mã hồ sơ cục bộ `original-20261210-173457-ca71cb48`. Hai file và metadata JSON nằm tại `%LOCALAPPDATA%\TCP-Lock\FirmwareBackups`, ngoài repository và OneDrive.

## Điều kiện và lệnh đọc

- Người dùng xác nhận đã tháo toàn bộ ngoại vi, ngắt adapter/VIN và chỉ nối USB-C. Windows nhận `USB-SERIAL CH340 (COM3)`, trạng thái OK, VID/PID `1A86:7523`. Board khớp ESP32-D0WD-V3 v3.1 tại M5.5B.1. Phép đọc xác nhận lại JEDEC `68:4016` và 4 MiB.
- Dùng esptool 4.5.1 có sẵn qua Arduino15. Bằng `read_mem --no-stub` đọc cờ đã xác nhận Flash Encryption và Secure Boot v1/v2 tắt, UART download khả dụng. MAC và dữ liệu eFuse ngoài các cờ này không đưa vào báo cáo. [Bảng eFuse của ESP-IDF 5.5.2](https://raw.githubusercontent.com/espressif/esp-idf/v5.5.2/components/efuse/esp32/esp_efuse_table.csv) · [Giải mã trạng thái từ esptool 4.5.1](https://raw.githubusercontent.com/espressif/esptool/v4.5.1/esptool/targets/esp32.py)
- Cả hai lượt thành công dùng `--chip esp32 --port COM3 --baud 115200 read_flash 0x000000 0x400000 <file-cục-bộ-mới>` với reset vào bootloader. Đã thử dùng `--before no_reset` cho lần đối chứng nhằm giữ phiên, esptool trả lỗi. Lượt đọc đối chứng tiếp theo dùng `default_reset`, kết thúc bằng `hard_reset` và cho cùng digest. Stub esptool phục vụ đọc SPI flash chạy từ RAM; thao tác không ghi Flash, erase, ghi eFuse hay thao tác AS608.
- Kiểm tra từng thành phần đường dẫn đích hiện hữu để phát hiện reparse point; xác nhận đích ngoài checkout và thư mục đồng bộ. ACL thư mục không kế thừa và giới hạn tài khoản Windows hiện tại cùng SYSTEM. Dùng tên mới cho mỗi lượt. Flash raw có thể chứa dữ liệu plaintext; giữ nguyên file và metadata trong thư mục này. Chỉ đọc boot header và bảng phân vùng từ bản sao để lập báo cáo.

## Bảng phân vùng gốc và ứng viên

Giải mã bảng gốc ở **0x8000**, kiểm MD5 trong bảng thành công. Các địa chỉ cuối dưới đây là exclusive. Boot header gốc báo **DIO, 4 MiB, 80 MHz**. Ứng viên build **DIO, 4 MiB, 40 MHz**.

| Phân vùng gốc | Loại | Offset | Dung lượng | Đến |
| --- | --- | ---: | ---: | ---: |
| `nvs` | data / NVS | `0x9000` | `0x5000` | `0xE000` |
| `otadata` | data / OTA | `0xE000` | `0x2000` | `0x10000` |
| `app0` | app / ota_0 | `0x10000` | `0x140000` | `0x150000` |
| `app1` | app / ota_1 | `0x150000` | `0x140000` | `0x290000` |
| `spiffs` | data / SPIFFS | `0x290000` | `0x160000` | `0x3F0000` |
| `coredump` | data / coredump | `0x3F0000` | `0x10000` | `0x400000` |

| Ứng viên tích hợp | Offset / đến | Giao với dữ liệu gốc |
| --- | --- | --- |
| File bootloader và partition table trong `flasher_args.json` | `0x1000`, `0x8000` | Ghi đè bootloader và bảng gốc khi nạp. |
| `phy_init`, 4 KiB | `0xF000`–`0x10000` | Trùng nửa sau vùng `otadata`. `flasher_args.json` không có file riêng để ghi vùng này. |
| `factory`, 1.920 KiB | `0x10000`–`0x1F0000` | Dải phân vùng logic phủ toàn bộ `app0` và một phần `app1`; binary hiện tại bắt đầu ở `0x10000` và nằm gọn trong `app0` gốc. |
| `nvs`, 24 KiB | `0x300000`–`0x306000` | Toàn bộ nằm trong SPIFFS gốc. |
| `iotdata`, 192 KiB | `0x306000`–`0x336000` | Toàn bộ nằm trong SPIFFS gốc. |

**Chưa chốt layout để flash.** Bản ứng viên có thể sửa nội dung thuộc SPIFFS gốc ngay khi khởi tạo phân vùng NVS, ngay cả khi lệnh nạp chỉ liệt kê bootloader, bảng và app. Giữ nguyên sector NVS cũ lúc nạp không tương đương giữ được toàn bộ dữ liệu gốc trong chế độ vận hành của ứng viên. Không đọc nội dung `otadata` để suy ra slot đang boot, cũng không trích NVS/SPIFFS. Cần cùng TV3 xác định dữ liệu SPIFFS nào phải giữ và chọn giữa đổi layout, hoặc chấp nhận thay layout trên board thử với phương án phục hồi đầy đủ. [CSV build](firmware/esp32-arduino/integrated/partitions.csv) · [Báo cáo artifact Enrollment](M5_ENROLLMENT_INTEGRATION_REPORT.md)

## Kiểm lại artifact trước khi tích hợp Enrollment

Đã tính lại SHA-256 của bốn file tại `firmware/esp32-arduino/integrated/build/artifacts`. Tất cả khớp báo cáo M5.5B–M5.8:

| File | SHA-256 |
| --- | --- |
| bootloader.bin | `3104f9a7da1c319dce90ad7003ce3d221f75e8f5e88f615db674ebc7bd95a5ad` |
| partition-table.bin | `8ba8103b1634d6d58b694bbed08e5d768246a74877770e2805ad984f99ec8862` |
| tcp_lock_integrated.bin | `a28386dd950b9f5c6dcb4a9a50bf44412af8abffff4077fa4a3672672bf30ba5` |
| tcp_lock_integrated.elf | `6811c4342a64cb00ebe41002ef8344e4d8c56496e454fd66e6d6f82213a3662c` |

## Điều kiện rollback

Dùng ảnh 4 MiB đã xác minh, đúng board và theo điều kiện cờ bảo mật hiện tại. Sau phê duyệt ghi riêng, cách ly board như lúc backup, xác minh COM/JEDEC/security và SHA-256, ghi raw về offset `0x000000` với tham số giữ mode, tần số và dung lượng trong header gốc. Đọc lại trước khi boot nếu quy trình được duyệt cho phép, rồi thử khởi động và các chức năng TV3, đặc biệt dữ liệu NVS/SPIFFS và cơ cấu cửa. Ghi phục hồi toàn flash đưa các phân vùng ESP32 về thời điểm sao lưu. Không phục hồi eFuse hoặc dữ liệu AS608. Nếu sau này đã đăng ký thêm trên AS608, đối soát riêng trước khi dùng sketch TV3, vì sketch gốc có đường mở dựa vào mẫu cục bộ.

Đợt này dừng ở bản sao và xác minh. Chưa thực hiện rollback hoặc nạp ứng viên.
