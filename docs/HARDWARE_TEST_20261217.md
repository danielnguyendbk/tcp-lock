# Nạp và kiểm thử ESP32 ngày 17/12/2026

## Sao lưu và nạp

Board nhận qua USB serial, ESP32-D0WD-V3 revision 3.1, crystal 40 MHz, flash 4 MiB. Người dùng xác nhận chỉ cấp USB, có đầy đủ ngoại vi và hai người để kiểm thử dual.

Get_security_info của esptool 4.5.1 không được ROM này hỗ trợ. Đã dùng các hàm đọc cờ eFuse của cùng esptool để xác nhận Flash Encryption=false và Secure Boot=false. Không ghi eFuse.

Đọc flash nguyên khối gặp nhiễu ở tốc độ cao và lỗi gói ở lượt đọc dài 115200. Đã đọc thành công 32 khối 128 KiB ở 115200, ghép đủ 4.194.304 byte, rồi verify_flash toàn bộ với chip trước khi ghi. SHA-256 bản sao là a55b1dfa875edf3ac9008e81fafc133035408484f7804bb7629f9dce58d48a05.

Layout đọc thực tế có checksum MD5 hợp lệ và khớp artifact.

| Partition | Offset | Kích thước |
| --- | --- | --- |
| factory | 0x10000 | 0x140000 |
| nvs | 0x150000 | 0x6000 |
| iotdata | 0x156000 | 0x30000 |
| provision | 0x186000 | 0x8000 |

Đã nạp app SHA-256 ab4c58fdfa7a59051630d9c99adddac256573ef28baeb7c2ae510213abdcf8c3 tại 0x10000. Esptool xác nhận hash, verify_flash ứng dụng thành công. Đã đối chiếu cả vùng 0..0x10000 và 0x150000..0x400000 trước khi boot, xác nhận các byte ngoài factory giữ nguyên qua thao tác nạp.

Bản sao chính tại backups/esp32-20261217-1714, quyền thư mục 0700, file 0600 và gitignore. Có full flash, bản theo partition, database dump trước migration, security flags, layout và SHA256SUMS. Template AS608 ở trên cảm biến, không nằm trong SPI flash backup.

Database hardware đã được pg_dump custom trước upgrade lên Alembic 0011. SHA-256 dump là af16b317a3169b510fe956ad834e617753ee2fcea882651c61a9fd5386d9eef7.

## Khởi động và thử nghiệm đang thực hiện

- PASS bằng USB. Có reset boot, PROVISION nvs=1 saved=1, USB_OVERRIDE_WINDOW và KEYPAD_SETUP_CHECK_LCD.
- PASS theo xác nhận người dùng. LCD/keypad cho thiết lập hai PIN riêng, LCD báo đã lưu.
- Đang thực hiện tạo user/vân tay tại cửa khi chưa ghép web.
- Metadata kết nối đã sao lưu đang trỏ host/time_host cũ 192.168.0.161. Máy hiện là 192.168.0.59, cần cập nhật qua provisioning có xác nhận Admin tại khóa.
- API và HTTPS web hardware đang chạy trên loopback; broker TLS local LAN đã được chuẩn bị. Snapshot trước khi ghép vẫn Offline và thuộc firmware cũ, không được tính là bằng chứng firmware mới online.

Các ca vân tay, PIN cũ/mới, dual, cooldown, mode, reed/tự khóa, held-open, reboot/offline, web command và đồng bộ tiếp tục được cập nhật sau quan sát thực tế. Chưa đánh dấu hoàn thành những ca chưa chạy.

## Sửa thao tác phím tắt trong lượt kiểm thử

Người dùng phản hồi muốn A/B/C/D gọi chức năng trực tiếp sau PIN quản trị. Đã sửa và nạp lại ứng dụng, hash 823d1609018d6353c56349eff57a7a12d87a2600f7613dc6db569886893ee743, dung lượng 0x105b50 byte.

A xác thực rồi enroll vào slot trống, commit user và mapping cùng lúc sau sensor Store. B xác thực rồi chọn/xác nhận ID để xóa. C xác thực rồi chọn loại PIN và đổi/xác nhận. D xác thực rồi duyệt danh sách. # mở menu đầy đủ.

Trước lần nạp sửa đã sao lưu các vùng dữ liệu sau khi đặt PIN, ghép ảnh 4 MiB và verify_flash toàn bộ thành công. Bản sao nằm trong backups/esp32-after-setup-20261217. Sau ghi đã verify app và vùng ngoài factory, giữ dữ liệu đã đặt trước khi boot.

Board đã boot bản sửa với PROVISION nvs=1 saved=1. Đang chờ người dùng thử đăng ký hai người qua phím A. Artifact hiện hành tại firmware/esp32-arduino/integrated/build/keypad-shortcuts-verified.

## Điều tra phản hồi sau khi nhập PIN

Người dùng báo sau PIN quản trị + # có tiếng bíp, LCD hiện màn hình mặc định và khó thao tác. Một lần reset trùng lúc công cụ mở UART; log lọc chỉ có rst:0x1 và PROVISION, chưa có bằng chứng brownout/watchdog. Không kết luận thiếu nguồn từ quan sát này. Người dùng cho biết adapter 5 V/3 A nối vào ESP32; đã hướng dẫn không cấp đồng thời adapter vào board với USB máy tính khi chưa xác định mạch cách ly nguồn.

Rà mã xác định LCD rơi về trạng thái mặc định khi mutex trạng thái đang bận trong hàm PBKDF2. Đã thêm màn hình chờ PIN và marker UART PIN_KDF_BEGIN/PIN_KDF_END chỉ chứa thời gian/kết quả thuật toán, không chứa PIN, salt hoặc verifier. Giữ nguyên PBKDF2-HMAC-SHA256 100.000 vòng. Đây là sửa phản hồi và bổ sung đo lường; chưa được coi là đã xác định nguyên nhân độ trễ hoặc hoàn tất kiểm thử PIN.

Trước lần nạp đo lường đã đọc dữ liệu hiện tại, ghép và verify toàn flash 4 MiB với chip thành công; bản sao private tại backups/esp32-before-pin-observe-20261217, SHA-256 087e63336ce88642bdf5891fe5edd65d7131aaa8f36d554185553e65dc564489. Artifact pin-observe-verified build thành công, app 1.072.224 byte, SHA-256 492f4bc435c3d48a5e8cd2e226b1e5a4f770682653dd464bb2b49586bd8f63c7. Trạng thái nạp/đo được ghi tiếp sau khi có kết quả.

Nạp pin-observe-verified PASS: esptool hash, verify app và verify toàn vùng ngoài factory đều thành công trước boot. Cổng UART được giữ mở liên tục trong lượt thử PIN tiếp theo để tránh reset do mở/đóng cổng giữa lúc người dùng thao tác.

### Kết quả đo và sửa watchdog

Lượt D → PIN quản trị → # trên board ghi PIN_KDF_BEGIN tại 40,692 s, PIN_KDF_END tại 86,090 s, thời gian thuật toán 45.396 ms. Trong khoảng đó có nhiều cảnh báo Task watchdog. Giải mã backtrace bằng ELF của pin-observe-verified trỏ esp_sha_read_digest_state → mbedtls_sha256_finish → mbedtls_md_hmac_finish → pkcs5_pbkdf2_hmac → hash_pin → check_admin. Như vậy đã xác định lỗi CPU không nhường trong KDF; chưa có bằng chứng brownout để quy lỗi nguồn.

Đã thay vòng gọi PBKDF2 nguyên khối bằng PBKDF2 cùng HMAC-SHA256 và 100.000 vòng, tính trước pad HMAC qua API clone SHA chính thức của mbedTLS. Trên ESP32 clone từ phần cứng chuyển sang context phần mềm, tránh lock/read SHA peripheral hàng trăm nghìn lần. Nhường CPU mỗi 1.024 vòng, * hủy và không tăng bộ đếm sai khi hủy. LCD hiển thị đang kiểm tra; phím khác trong lúc này bị bỏ qua để không phát lại dữ liệu nhập trễ. Có known-answer self-test hai vòng trước khởi tạo chức năng khóa.

Kiểm thử mbedTLS thật trên host PASS 5 vector độc lập, gồm định dạng salt/100.000 vòng đang triển khai, salt rỗng, dữ liệu có NUL; PASS số lần yield, hủy xóa output và đầu vào không hợp lệ. Script tái lập tại firmware/esp32-arduino/integrated/tests/test-pin-kdf.sh, dùng mbedTLS của ESP-IDF được ghim trong image build. Các kiểm thử này chưa thay cho đo trên board.

Bản sao trước nạp sửa tiếp theo đã verify toàn flash với chip: backups/esp32-before-pin-responsive-20261217, SHA-256 d0086fa60896e7156f829be338459983be93c1070c86398d51e5eaae5311d8ed. Đã nạp app pin-responsive-verified, SHA-256 19e92de42f377783a95394dce6ada2be85accb12a863a53dccc9d537f5453def, 1.073.856 byte; verify app và toàn vùng ngoài factory PASS trước boot. Đang đo lại tại board; NFR-01 mục tiêu dưới 2 giây chưa được đánh dấu đạt cho tới khi có số đo mới.

### Chọn ID và gán tên theo yêu cầu mới

Người dùng xác nhận D hoạt động sau sửa watchdog. Năm lượt KDF trên pin-responsive-verified ghi khoảng 7.519–7.528 ms, không có watchdog trong các lượt đó. Thời gian vẫn vượt mục tiêu NFR-01 dưới 2 giây, chưa coi là đạt. Người dùng chưa xác nhận enroll thành công và yêu cầu đổi A sang nhập ID để nhận biết/gán tên, xóa đúng mẫu.

Đã sửa A và menu thêm vân tay: yêu cầu ID cụ thể, kiểm tra giới hạn cảm biến và mapping, rồi chỉ Store đúng ID sau khi xác minh slot còn trống. Không ghi đè slot đã có template, kể cả template chưa có mapping của firmware cũ. Sau Store thành công mới tạo user/mapping nguyên tử. B vẫn chọn ID và xác nhận trước xóa. Thất bại có lý do LCD/audit/UART để phân biệt mẫu trùng, slot có dữ liệu, lỗi cảm biến và hết giờ.

Web bắt buộc ID khi enroll; nút Gán tên tại dòng ID sửa user đang liên kết, danh sách user hiển thị các ID. Frontend lint/typecheck/build PASS, 11 unit PASS, 5 Chrome demo PASS gồm chọn ID 22 rồi gán tên đúng ID. Không dùng kết quả demo này làm bằng chứng cảm biến thật hoặc backend thực.

Đã tối ưu thêm KDF: bỏ free/init context trung gian mỗi vòng (vẫn xóa an toàn khi kết thúc), biên dịch riêng SHA/KDF ở -O3, tạm dùng CPU 240 MHz trong KDF rồi khôi phục tần số trước đó. Vẫn 100.000 vòng và yield/hủy, host vector test PASS. Hiệu năng trên board của thay đổi này đang chờ đo.

Trước nạp manual-id-verified, đã verify bản sao toàn flash hiện tại với chip; backups/esp32-before-manual-id-20261217, SHA-256 1b2eb661081a7238a160a847abde5ef2d5b8620f671a429f14817561eee58283. Artifact mới app 1.099.664 byte, SHA-256 a1033c1f57a838b25f9e7c16a0712603c88b9b30d71c48dc005f2e6bdc5249dd. Kết quả nạp/kiểm thử cập nhật sau khi hoàn thành.

manual-id-verified đã nạp thành công: esptool hash, verify app và verify prefix/tail ngoài factory PASS. Board boot có PIN_KDF_SELFTEST ok=1, PROVISION nvs=1 saved=1. UART giữ mở liên tục cho lượt thử A → PIN → ID tự chọn → quét. Chưa có xác nhận enroll thành công tại thời điểm ghi dòng này.

### Enroll ID 1 và cảnh báo nhật ký

Trên manual-id-verified, KDF đo được 4.613 ms và 4.620 ms, tiếp tục vượt mục tiêu dưới 2 giây; không đánh dấu NFR-01 đạt. UART ghi ENROLL_END slot=1 ok=0 reason=SENSOR_UNAVAILABLE ở lần đầu, sau đó ENROLL_END slot=1 ok=1 reason=STORED. Người dùng xác nhận đã đăng ký thành công ID 1. Đây là bằng chứng enroll thật/sensor Store và commit mapping, chưa phải bằng chứng mở cửa thành công.

LCD báo Mat log:12. Đây là bộ đếm tích lũy sự kiện bị loại khỏi journal vòng 16 bản ghi khi chưa đồng bộ, không phải số template hoặc số bản ghi còn chờ. Không xóa bộ đếm để làm mất bằng chứng. Đã chuẩn bị sửa màn hình chính: giữ trạng thái cửa/servo làm mặc định, lặp cảnh báo mất log 2 giây mỗi 15 giây bằng clock đơn điệu. Thay đổi hiển thị này chưa nạp ở thời điểm ghi. Đang yêu cầu thử quét ID 1 và tự khóa 5 giây trên firmware hiện tại.

Người dùng xác nhận quét ngón ID 1 ở màn hình chính đã mở thành công. Board chưa ghép web, cấu hình local có hiệu lực không phụ thuộc kết nối. Chưa xác nhận riêng tự khóa 5 giây; đã yêu cầu quan sát và đăng ký ID 2 cho người thứ hai.

Người dùng xác nhận giữ reed CLOSED thì servo tự khóa lại khoảng 5 giây. Người thứ hai đã enroll thành công ID 2; UART lần đầu slot=2 DUPLICATE_FINGERPRINT (từ chối mẫu đã có), lần sau slot=2 STORED. Đạt enroll hai ID và từ chối mẫu trùng; chưa đánh dấu dual đạt.

Người dùng báo menu bật Dual không phản hồi sau phím 6, rồi 1/#. Đã dừng thao tác và sao lưu/verify toàn flash sau enroll: backups/esp32-after-enroll-20261217, SHA-256 dd6f16de3b434b4a8c33e44dc53e89ef970412d7095d3bb14cc8eafab77e65d9. Đọc các JSON state còn nguyên trong ảnh iotdata, candidate revision cao nhất=3 có NORMAL, dual=false, hai user và slots [1,2]. Đây là kiểm tra candidate từ backup, chưa thay cho truy vấn NVS đang chạy. Chưa có revision SECURITY thành công trong dữ liệu đọc được. Đang thêm log chuyển page và MENU_RESULT (không ghi nội dung phím số/PIN), đồng thời hiển thị rõ lựa chọn bật/tắt chờ #.

Đã xác định nhánh edge_key trước đó bỏ phím trong lúc KDF đang bận. Nếu bấm 6/1/# ngay sau PIN thì có thể mất thao tác. Bản sửa giữ phím chọn menu trong hàng chờ 32 ký tự chỉ khi xác thực để vào menu; xác thực sai hoặc hủy reset hàng chờ. Phím của thao tác mở cửa/đổi PIN vẫn không được phát lại. Bổ sung UI_STATE chỉ gồm page trước/sau và loại INPUT/CONFIRM/CANCEL, không ghi ký tự số; MENU_RESULT chỉ gồm mã kết quả. Dual hiển thị Bat Dual? #Luu khi đã nhập 1. Màn hình mất log luân phiên 2/15 giây, không xóa số mất log.

Nạp menu-observe-verified PASS, app SHA-256 2048bbe4ba04bcee0b8daa7342bff8fb91fc1643831a8087553925ddef16a4fe, 1.100.496 byte. Verify app và prefix/tail ngoài factory PASS trước boot. Đang kiểm thử lại thao tác Dual.

Người dùng xác nhận menu Dual đã lưu thành công sau bản sửa. UART UI_STATE 8→17, MENU_RESULT reason=OK và 17→0 xác nhận đúng đường menu/form/commit. Người dùng tiếp tục xác nhận ba lượt đúng: ID 1 chờ, lặp ID 1 không mở, ID 2 mới mở trong cửa sổ. Đạt kiểm thử dual hai user khác nhau trên board chưa ghép web. Đang thử PIN không bypass Dual và Exit hoạt động khi Dual ON.

Người dùng xác nhận PIN mở cửa bị từ chối khi Dual ON. Người dùng đính chính hiện không có nút Exit; không đánh dấu ca Exit trên phần cứng đạt, dù trước đó từng xác nhận nối đủ ngoại vi. Ca Exit thật còn cần bổ sung nút hoặc thao tác GPIO được xác định đúng. Broker TLS LAN và UTC responder được kiểm tra vẫn sẵn sàng tại máy .59, đang bắt đầu provisioning có xác nhận Admin để kiểm thử web/board.

## Rà soát toàn bộ menu sau phản hồi phím 9

Lượt ghép USB chưa thành công: người dùng báo màn hình sau phím 9 không phản hồi. Lượt tái hiện với UART đang mở ghi đúng vào page 24 (Ghép web), có ba INPUT rồi CANCEL, không có CONFIRM trong đoạn nhận được. Board vẫn xử lý phím. Rà mã thấy form không echo lựa chọn và một số đầu vào sai bị bỏ qua im lặng; lựa chọn một chữ số trước đó cộng dồn khi bấm lặp.

Kiểm tra thư viện Keypad đã ghim còn xác định getKey() chỉ trả key[0]; nếu số vẫn đang giữ mà # được bấm ở key[1] thì # bị bỏ qua. Kiểm thử GPIO matrix ảo bằng chính Keypad.cpp/Key.cpp đã tái hiện hành vi này. Firmware chuyển sang getKeys và lấy từng sự kiện PRESSED mới, không lặp HOLD/RELEASE.

Đã sửa toàn bộ selector Mode/Dual/user status/config/PIN kind/pair để hiện lựa chọn, thay thế lựa chọn khi bấm lặp và báo lỗi giá trị thay vì im lặng. Trường số vẫn hỗ trợ nhiều chữ số. Nhập quá 8 số bị từ chối, không dùng prefix 8 số để xác thực. Cấu hình báo cửa mở luôn dùng đơn vị phút và từ chối ngoài 5–60; không còn diễn giải nhầm 300 thành 300 giây. Giá trị cấu hình lỗi giữ form để nhập lại, # khi trống giữ nguyên giá trị.

Script `firmware/esp32-arduino/integrated/tests/test-menu.sh` chạy chính edge.cpp với CJSON/mbedTLS thật; chỉ NVS/RTOS/time/hardware transport được giả lập. PASS 6 kịch bản: toàn menu 1–9/A/D, phím tắt ABCD/đổi hai loại PIN, đầu vào sai/timeout, hàng chờ xác thực đúng/sai/hủy, lỗi ghi NVS, cảnh báo/PIN conflict/enroll thất bại không tạo user. PASS regression thư viện Keypad gồm chồng phím số/#, HOLD/RELEASE và 16 nhãn. Đây là bằng chứng host, không thay xác nhận LCD/keypad/sensor thật. Firmware build PASS, 0x10d2c0 byte, còn 16% factory.

Trước nạp đã verify full flash hiện tại với chip: backups/esp32-before-full-menu-20261217, SHA-256 b47d77d86169fd7bc10816a9475d7bcf3ca83a515b8014b35a7fa2155260eb1e. Artifact full-menu-verified app SHA-256 22af0f1cd8fd52a875d2ba59b6b991fb2bd9e78fa38c2259f3f6e00c35388001. Đang nạp app-only và verify dữ liệu trước thử lại menu trên board.

full-menu-verified đã nạp/verify app và prefix/tail ngoài factory PASS. Lượt khởi chạy công cụ provisioning tiếp theo bị auto-review từ chối trước khi thực thi vì xem quyền ghi cấu hình kết nối chưa được tái xác nhận sau yêu cầu rà toàn menu. Không chạy vòng tránh; đã hỏi riêng người dùng có tiếp tục ghép web sau kiểm tra menu hay không. Tiếp tục UART read-only và nghiệm thu menu độc lập, không gửi profile/bí mật trong lượt đọc log.

Người dùng đã xác nhận riêng cho phép tiếp tục ghép web sau kiểm tra menu. Sau đó xác nhận bản full-menu mới lưu Dual và bật menu 9 thành công; UART có MENU_RESULT=OK cho cả 6 và 9. Điều kiện kiểm tra menu đã đáp ứng. Đang tiếp tục cập nhật host TLS .59 qua USB với kiểm tra MAC đúng board và xác nhận Admin tại khóa; không dùng cách né kiểm duyệt.

Cập nhật host qua USB đã PROVISION_SAVED sau xác nhận Admin. Boot lại bản full-menu có Wi-Fi associated channel=5/auth=3 và got_ip=192.168.0.188. ARP đối chiếu đúng MAC USB, route tới board qua en0 tồn tại. Tuy nhiên ping sendto trả No route to host, UTC responder bind .59:18901 vẫn chưa ghi nhận request hợp lệ; firewall macOS đọc được đang disabled (không thay đổi). API vẫn chỉ có snapshot firmware cũ Offline. Chưa đánh dấu online/TLS đạt; đang kiểm tra quyền Local Network hoặc đường LAN trước khi sửa code thêm.

Phát hiện IP Mac đã đổi DHCP từ .59 sang 192.168.0.252: bind lại UTC .59 báo Can't assign requested address, ipconfig xác nhận .252. Đây là thay đổi địa chỉ sau lần kiểm tra .59, không suy luận từ heartbeat. Người dùng xác nhận quyền Local Network của Codex đã bật; công cụ Computer Use không có quyền nên không điều khiển Settings. Ping router .1 thành công, ping board vẫn sendto No route to host; không kết luận chỉ do quyền app.

Đã giữ nguyên PKI .59 và dùng PKI .252 có sẵn (SAN DNS localhost/IP .252, hiệu lực 15–23/12/2026). Broker lab đã chuyển bind sang .252, không mở public; UTC responder chỉ nhận MAC USB board đã mở lại tại .252. API/frontend đang được chuyển sang CA/chứng thư .252. Không tắt firewall hoặc chỉnh privacy; đọc trước đó firewall đang disabled sẵn. Chưa có heartbeat board mới, cần cập nhật lại host/time_host và CA trên board sau thay đổi DHCP.

## Online TLS và vòng lệnh với ESP32 thật

Xác định tiến trình công cụ thực tế nằm dưới ChatGPT.app; người dùng đã bật Local Network cho ChatGPT (quyền Codex độc lập đã bật từ trước). Sau đó ping board .188 thành công. Gói UTC 46 byte đã tới helper; helper per-packet ARP trả mã lỗi ở tiến trình con nên bỏ gói. Đã đối chiếu IP/MAC độc lập bằng ARP qua công cụ và chuyển sang lab-utc.py chính thức, bind .252 và allow duy nhất .188. Giữ HMAC, không tắt kiểm tra TLS hoặc firewall. Snapshot sau đó ONLINE, firmware tcp-lock/local-first, virtual=false, sensorOk/actuatorOk=true, NORMAL/Dual ON, revision 8, hai user U2/U3 và slots 1/2.

API thật đã từ chối REMOTE_UNLOCK khi Dual ON bằng HTTP 409. SAVE_USER cho đúng user của ID 1 và ID 2, dùng nhãn rõ “Người kiểm thử ID 1/2”, đều nhận EXECUTED từ ESP32 và revision lần lượt 9/10. Cùng requestId/payload/revision được trả lại đúng commandId, không tăng revision thêm. Request mới với revision cũ 8 bị 409. Snapshot public không có pins/salt/hash/verifier.

Script tích hợp đầu tiên đạt các assertion ACK/idempotency/revision nhưng assert unsynced==0 ngay sau ACK mutation còn quá sớm. Không đánh dấu cả script đã PASS. Read-only checkpoint sau khi chờ xác nhận unsynced=0, historyLoss=40, tên đúng ID, event/audit ID không trùng. Đã sửa harness chờ ACK journal trước assertion; chưa chạy lại mutation chỉ để thay kết quả cũ. historyLoss=40 được giữ như bằng chứng 40 event bị loại trong 56 sequence offline trước sync; 16 record còn lại gồm access/audit đã được chuyển. Chưa coi thao tác API này là kiểm thử browser thật nối board.
