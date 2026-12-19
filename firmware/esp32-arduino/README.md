# Firmware ESP32 theo nghiệp vụ ngày 17/12/2026

Ứng dụng tích hợp build từ `integrated/main/local_app.cpp`, `edge.cpp`, `embedded.cpp` cùng transport TLS. Dùng ESP-IDF 5.5, Arduino component và thư viện đã khóa tại transport-probe/dependencies.lock và integrated/build/vendor. Sketch và entry point cũ đã được gỡ khỏi thư mục mã. Lịch sử có trong Git và bản sao trước dọn dẹp.

Pinout theo DOCX gồm AS608 RX16/TX17 57600, servo13, reed4, Exit5, buzzer23 active-low, I2C21/22, keypad rows27/14/19/18 và columns32/33/25/26.

## Khởi tạo và menu

Sau boot, giữ nút BOOT GPIO0 ít nhất 3 giây hoặc gửi KEYPAD_SETUP qua USB để mở cửa sổ khởi tạo 120 giây. Nhấn C, xác nhận # và nhập/xác nhận PIN Admin rồi PIN mở cửa khác nhau, mỗi PIN 6–8 số. Việc thiết lập không cần Wi-Fi. Ngoài cửa sổ này không thể tự khởi tạo.

Ở màn hình chính, nhập số rồi # để dùng PIN mở cửa. Phím tắt quản trị đều yêu cầu PIN quản trị rồi #.

| Phím ở màn hình chính | Thao tác sau xác thực |
| --- | --- |
| A | Nhập ID vân tay muốn lưu rồi #, quét hai lần. Tạo user cùng mapping sau khi lưu đúng ID thành công; không ghi đè ID đã có mẫu |
| B | Nhập ID vân tay rồi #, xác nhận # để xóa |
| C | Chọn 1 rồi # để đổi PIN mở cửa, hoặc 2 rồi # để đổi PIN quản trị. Nhập PIN mới và xác nhận |
| D | Duyệt danh sách user và mapping, # để tiếp |
| # | Vào menu đầy đủ |

Trong menu đầy đủ, 1 tạo user, 2 chọn user rồi nhập ID vân tay muốn thêm, 3 xóa vân tay theo ID, 4 Active/Disabled, 5 mode, 6 dual, 7 cấu hình vận hành, 8 PIN, 9 ghép web, A cảnh báo và D danh sách. Menu và form hết sau 30 giây không thao tác. * hủy/thoát.

Mọi form số xác nhận bằng #. Enroll * hủy trước ghi sensor. Xóa slot vô hiệu mapping trước xóa template. Slot chưa liên kết không có quyền mở. PIN chung không dùng trong dual.

Admin bật ghép web mới mở cửa sổ nhận provisioning 120 giây. Cấu hình TLS theo schema provisioning hiện có. Chức năng tại cửa tiếp tục khi provisioning chờ hoặc không có mạng.

## Lưu trữ và nghiệm thu

NVS partition iotdata namespace edge14 giữ user/PIN/config/mode/revision/receipt. Default NVS namespace edge14log giữ journal vòng 16 event, báo mất log. Giới hạn demo 16 user, 24 mapping. Dữ liệu format cũ không tự nhập quyền vào khóa mới. Cần thiết lập/xác nhận tại cửa và đối soát template có sẵn. Slot mồ côi có thể chọn xóa trong menu.

Build bằng `integrated/build-idf.sh <artifact-name>` trong image ESP-IDF đã ghim, gắn bản sao firmware vào container. Kết quả build mới được ghi trong PROGRESS. Chưa nạp firmware này lên board trong lượt thực hiện. Nghiệm thu cảm biến, LCD, keypad, mất nguồn và 24 giờ offline còn chờ kiểm tra thực tế.

Kiểm thử KDF PIN: trong môi trường ESP-IDF đã ghim, chạy `sh integrated/tests/test-pin-kdf.sh` (hoặc đặt `MBEDTLS_ROOT` tới thư mục mbedTLS 3.x của SDK). Test dùng SHA mbedTLS thật và vector độc lập, gồm 100.000 vòng đang triển khai, yield và hủy. Firmware tính trước pad HMAC qua SHA clone, nhường CPU mỗi 1.024 vòng, giữ nguyên định dạng verifier; không hạ số vòng để tăng tốc. Trong lúc xác minh LCD hiện `Kiem tra PIN...`, * hủy. Riêng lúc vào menu, phím chọn chức năng được giữ trong hàng chờ và chỉ thực thi sau khi PIN quản trị đúng; PIN sai/hủy xóa hàng chờ. Khi xác minh PIN mở cửa/đổi PIN, các phím khác không được xếp hàng phát lại. UART chỉ ghi thời gian/kết quả thuật toán, không ghi PIN/salt/verifier. Trước khi khởi tạo khóa có known-answer self-test.

Rà soát menu bằng `sh integrated/tests/test-menu.sh` trong môi trường build đã ghim. Suite dùng mã edge.cpp thật với RTOS/NVS/time/hardware giả lập, CJSON/mbedTLS thật và thư viện Keypad đã ghim. Bao phủ menu, ABCD, nhập sai/hủy/timeout, PIN xung đột, thất bại lưu và auth queue; regression Keypad kiểm tra # khi phím số chưa nhả, không lặp HOLD/RELEASE, đủ 16 nhãn. Kết quả host được tách khỏi biên bản phần cứng.

Form chọn một giá trị (mode, Dual, Active, mục cấu hình, loại PIN, ghép web): bấm số rồi # xác nhận, số mới thay lựa chọn cũ. LCD hiển thị lựa chọn chờ lưu. Trường ID/PIN/giá trị số nhập từng chữ số; * hủy. Giá trị lỗi có phản hồi và phạm vi; cấu hình báo mở cửa dùng phút. Nhập trên 8 số bị từ chối, không dùng prefix để xác thực.

Theo yêu cầu màn chờ mới ngày 19/12: dòng đầu hiển thị cửa và lệnh chốt, dòng sau `VT:OK/LOI` và `SERVO:OK/LOI/?`. Dấu ? dành cho trạng thái chưa khởi tạo/chưa có lệnh. Không hiện Mat log trên LCD; loss vẫn được giữ trong journal/heartbeat để web báo thiếu lịch sử. UART `ACCESS_DIAG` chỉ ghi method/slot/result/reason và policy không bí mật, giúp phân biệt UNKNOWN_FINGERPRINT, USER_DISABLED, yêu cầu Dual và lỗi thực thi; không ghi PIN/template.

Firmware chẩn đoán mạng `net-control-v2-20261219` thêm UART `NET_DIAG_STATUS`, `NET_DIAG_PS_OFF`, `NET_DIAG_PS_RESTORE`, `NET_DIAG_RECONNECT`. Chỉ dùng khi kiểm thử có giám sát: STATUS đọc trạng thái/ARP, PS_OFF tạm đổi radio trong RAM và tự khôi phục chế độ cũ sau 120 giây hoặc khi dừng ghép web, RECONNECT nối lại bằng cấu hình đã nạp. Không có lệnh ghi Wi-Fi/PIN/user/policy/NVS qua kênh chẩn đoán này. Bảng ARP được đọc trong TCP/IP thread, log chỉ metadata, không hiện lên LCD. Thử PS_OFF/reconnect thực tế ngày 19/12 chưa phục hồi LAN; đã xác nhận restore chế độ cũ, không coi đây là bản sửa mạng thành công.
