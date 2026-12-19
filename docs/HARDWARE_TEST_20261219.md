# Nạp firmware sửa audit và kiểm thử board ngày 19/12/2026

## Phạm vi và trạng thái

Người dùng yêu cầu nạp firmware mới, giữ dữ liệu vân tay/PIN/cấu hình và cùng kiểm thử web với board thật. Đã nạp app-only và xác minh bảo toàn vùng dữ liệu. Board đã boot app mới. Kiểm thử web điều khiển trực tuyến chưa thực hiện được do đường LAN Mac–ESP32 chưa thông; người dùng chọn xử lý mạng sau và chuyển sang thử mở cửa bình thường trước, yêu cầu tắt Dual tại keypad.

Không dùng kết quả Python Simulator của các báo cáo trước làm bằng chứng board đạt.

## Chuẩn bị và bảo toàn dữ liệu

- Người dùng xác nhận chỉ cấp nguồn USB, ngắt adapter/VIN và cửa mô hình an toàn để servo có thể quay khi reboot.
- USB `/dev/cu.usbserial-1120`, ESP32-D0WD-V3 revision 3.1, MAC `8c:aa:b5:31:14:f8`, flash 4 MiB; khớp board đã ghi nhận. Cờ flash encryption/secure boot đọc bằng API ESP32ROM đều false, không thay đổi eFuse. Lệnh get_security_info qua stub không được chip hỗ trợ; không dùng lỗi đó làm kết luận về cờ bảo mật.
- Sao lưu private mới: `backups/esp32-before-fix3-20261219-214922/`. Thư mục bị Git ignore, chứa credentials nên không đưa bản raw/JSON NVS vào báo cáo công khai.
- Lượt đọc 230400 baud gặp lỗi truyền USB, chưa ghi flash. Đã đọc lại đủ 32 khối × 128 KiB ở 115200 baud; ghép 4 MiB và verify_flash toàn ảnh thành công trước khi ghi.
- SHA-256 full backup: `2c51d3be13679bc8fca6062a1109e4d09c423d47c450b9d12a7c77e44ee8002a`.
- DB hardware được pg_dump custom trước khi backend mới nhận dữ liệu. Dump SHA-256: `4aec5a7fb78a74734549791d5efd047da6d56eda97d769edab29202e4bf4c569`. Khởi động đúng volume `tcp-lock-hardware_pgdata`, schema hiện có 0011; không reset DB, tạo lại user hay thay mật khẩu.
- Đọc metadata NVS offline bằng parser chính thức ESP-IDF: revision 13, NORMAL, Dual ON, paired=true, 2 user, slots 1/2. Khớp bản sao backend. Ngưỡng đang lưu: held-open 300 giây; biometric 5 lần/15 giây; tự khóa chưa mở 5 giây; dual window 30 giây.

## Nạp và verify

Artifact `firmware/esp32-arduino/integrated/build/fix3-20261219/`, app 1.102.608 byte (`0x10d310`), SHA-256 `478c7f63c288fa2b84281aba05463517aa7d58a1453e4043616252ee7b99139a`.

Đã kiểm manifest, MAC, bảng phân vùng live và giới hạn factory trước ghi. Chỉ ghi `tcp_lock_integrated.bin` tại `0x10000`, giữ bootloader/partition table và toàn bộ phân vùng dữ liệu. Không gửi thao tác enroll/delete tới AS608, không khởi tạo lại PIN hoặc provisioning.

Kết quả esptool 4.5.1:

| Kiểm tra | Kết quả |
| --- | --- |
| verify app mới tại 0x10000, 0x10d310 byte | PASS, digest matched |
| verify prefix 0x0–0x10000 với backup trước nạp | PASS, digest matched |
| verify toàn vùng 0x150000–0x400000 với backup trước nạp | PASS, digest matched |

Các vùng NVS, iotdata và provision nằm trong vùng tail đã đối chiếu từng byte trước khi boot app mới. Template AS608 ở cảm biến riêng, không thuộc vùng flash ESP32 được nạp. Chưa đánh dấu xác thực vân tay/PIN sau boot đạt cho đến khi quan sát thử thực tế.

## Boot và kết nối

UART giữ mở để hạn chế reset do mở/đóng cổng. Boot có `PIN_KDF_SELFTEST ok=1`, `PROVISION nvs=1 saved=1`, `USB_OVERRIDE_WINDOW`. Wi-Fi associated channel 5/auth 3, DHCP báo `192.168.0.188`. Không gửi KEYPAD_SETUP/BEGIN_PROVISION hoặc frame cấu hình mới.

Ban đầu Mac là .59 trong khi provisioning đang lưu MQTT/UTC .252. Sau khi người dùng chuyển Wi-Fi 2,4 GHz, đọc lại IP Mac xác nhận .252; vì vậy không cần đổi host/time_host hoặc CA trên board. So sánh nội bộ cho thấy MQTT credential, policy key và CA đã lưu khớp cấu hình hardware hiện có; không in bí mật.

Backend mới chạy loopback 18082, chọn DOOR-HW-001; HTTPS web API mới trên https://localhost:5175, Chrome thật đăng nhập tài khoản hardware hiện có. Broker hardware gốc dùng đúng PKI .252, bind loopback/LAN riêng .252:18887. Không mở public DB/broker.

Chưa nhận heartbeat mới. Mac ping router .1 thành công, ping board .188 timeout, ARP .188 không phân giải và route có trạng thái REJECT. Helper UTC giới hạn .252/.188 chưa thấy request hợp lệ. Người dùng xác nhận đúng SSID và đã bật Local Network; phép ping trong Terminal của người dùng cũng báo timeout. Khởi động lại board một lần vẫn associated và có IP .188 nhưng chưa khôi phục LAN. Không kết luận chắc chắn nguyên nhân là AP isolation hoặc lỗi firmware chỉ từ các dữ kiện này. Không thay firewall/router; firewall đọc được đang disabled sẵn. Không tắt kiểm tra TLS/HMAC.

Người dùng chọn xử lý mạng sau; đã dừng helper chẩn đoán UTC do lượt này tạo. Web/UART được giữ để tiếp tục phối hợp thử tại cửa. Dashboard vẫn hiển thị snapshot cũ ngày 17/12 với Stale/Offline; không coi sensor/actuator cũ là quan sát vật lý hiện tại.

## Kiểm thử thực tế đã thực hiện và còn chờ

Chrome/API trên môi trường hardware thật xác nhận khi chưa nhận heartbeat: `virtual=false`, Offline/Stale, nút remote disabled; POST REMOTE_UNLOCK bị HTTP 409 “Thiết bị ngoại tuyến. Yêu cầu chưa được gửi.”, command ID và revision không đổi. Không có lệnh được xếp hàng để phát lại. Bằng chứng: [kết quả](hardware-fix3-20261219/offline-check.json), [ảnh](hardware-fix3-20261219/actual-board-offline-guard.png).

Đã yêu cầu thử ID 1, lặp ID 1, rồi ID 2 trong cửa sổ Dual. Người dùng chọn “Không nhận vân tay cũ hoặc kết quả khác”, chưa cung cấp thông báo LCD cụ thể; vì vậy chưa xác định lỗi nhận dạng, timeout hay kỳ vọng thao tác. Không đánh dấu Dual hoặc nhận diện đạt, cũng không kết luận template đã mất. Chưa enroll lại/xóa mẫu.

Sau đó người dùng yêu cầu tắt Dual và thử mở cửa bình thường trước. Vì đường MQTT chưa hoạt động, cần thao tác Admin trực tiếp tại keypad: về màn hình chính → # → PIN quản trị hiện có → # → chờ menu → 6 → 0 → #. Chờ xác nhận “Da luu” trước khi thử một vân tay đã lưu. Đây là thay đổi Dual được người dùng yêu cầu riêng, không phải thay đổi âm thầm trong quá trình flash. Hiện chưa có xác nhận thao tác này đã hoàn tất.

Các ca web online với board thật, audit SECURITY trước/sau trên board, PIN, tự khóa/reed và các SC còn lại vẫn chờ thực hiện, không thay bằng kết quả mock/simulator. Không yêu cầu người dùng gửi PIN qua chat.

## Điều tra vân tay sau tắt Dual và sửa màn chờ

Người dùng báo tắt Dual vẫn không mở, đồng thời yêu cầu bỏ “Mat log 40” khỏi LCD, chỉ hiển thị cửa/chốt và cảm biến ở màn chờ. Đã giữ nguyên trạng thái user, không enroll/xóa hoặc đổi PIN.

Đọc mới vùng dữ liệu 0x150000–0x18e000 trong bootloader, dựng lại ảnh đầy đủ từ bản sao và app đang chạy, rồi verify_flash toàn 4 MiB thành công với chip. Bản sao private mới tại `backups/esp32-before-door-status-20261219-221853/`; không tin ảnh dựng lại trước khi verify toàn ảnh đạt. NVS state/journal được parser SDK xuất và ghép các blob Written; mỗi blob có đúng một cách ghép JSON hợp lệ.

Dữ kiện đọc từ board:

- Revision 14, NORMAL, Dual OFF, cooldown còn lưu bằng 0. Audit SECURITY sequence 76 có old `{mode:NORMAL, dual:true}` và new `{mode:NORMAL, dual:false}`: thao tác tắt Dual đã lưu thật.
- ID 1 liên kết U2 Active; ID 2 liên kết U3 Disabled. Disabled của U3 đã có trong bản sao revision 13 trước lần nạp đầu, không phải lỗi mất dữ liệu sau nạp.
- Sau tắt Dual: sequence 78 UNKNOWN_FINGERPRINT; 79 và 80 nhận diện slot 2 nhưng DENIED/USER_DISABLED. Không có lượt nhận diện thành công ID 1 trong các bản ghi sau tắt Dual còn lưu. Các log trước đó cũng có ID 1 chờ người thứ hai và ID 2 USER_DISABLED.
- Hash so sánh credential giữ nguyên; people/mapping/operating giữ nguyên so với trước nạp, chỉ Dual thay đổi đúng thao tác người dùng. Loss vẫn 40.

Vì vậy lý do từ chối được ghi nhận là user ID 2 đang Disabled và một lượt không khớp mẫu, không phải Dual vẫn bật hoặc template đã bị xóa. Người dùng chọn tiếp tục thử ID 1 Active, không bật lại ID 2.

Rà mã còn phát hiện lỗi riêng: boot với reed OPEN chưa gắn PWM theo thiết kế an toàn, nhưng access lại chặn unlock từ `pwm_ok=false` trước khi worker có cơ hội attach servo. Đã bỏ precheck này, giữ đầy đủ kiểm tra user/mode/Dual/cooldown và cho worker thử command_servo; chỉ completion thực thi mới sinh GRANTED/EXECUTED, lỗi attach vẫn ERROR. Lỗi này không xuất hiện dưới reason DEVICE_ERROR trong journal được đọc, nên không dùng để thay thế kết luận USER_DISABLED ở trên.

Màn chờ mới: dòng cửa/lệnh chốt và dòng `VT:OK/LOI SERVO:OK/LOI/?`. Trạng thái chưa có lệnh/khởi tạo hiển thị ?, không giả định vị trí cơ khí. Bỏ chu kỳ Mat log trên LCD, giữ loss trong journal/heartbeat/web; không tắt menu, phản hồi thao tác hay cảnh báo cửa mở lâu. Có ACCESS_DIAG trên UART chỉ gồm metadata/reason, không PIN hoặc template.

Host test chạy edge.cpp thật đạt 7 kịch bản, có mở lần đầu chờ completion, lỗi thực thi không GRANTED, Disabled/Dual/Lockdown vẫn từ chối, loss=40 vẫn ra report nhưng không chiếm LCD. Keypad regression đạt. DoorFsm/FingerRelease đạt và kiểm đủ 24 tổ hợp màn chờ, mỗi dòng không quá 16 ký tự. Build ESP-IDF không mạng đạt, app `0x10d380`, còn 16% partition; artifact `door-status-20261219`, app SHA-256 `279b550d3caff897f95dbb5426372ee1b88a83c35d5abcdcb3e17e6f8d997e9e`. Trạng thái nạp/đo với ID 1 cập nhật tiếp sau khi hoàn tất.

Nạp `door-status-20261219` app-only đã hoàn tất: verify app, prefix và toàn vùng 0x150000–0x400000 đều PASS với bản sao mới sau tắt Dual. Giữ user/mapping/PIN và revision 14/NORMAL/Dual OFF. Boot có PIN_KDF_SELFTEST ok=1 và PROVISION nvs=1 saved=1. UART monitor mới đọc ACCESS_DIAG, không gửi PIN/setup/provision. Đang chờ người dùng đọc hai dòng LCD và quét đúng ID 1 khi reed CLOSED; chưa đánh dấu mở/tự khóa thực tế đạt.

### Xác nhận thực tế sau nạp màn chờ mới

Người dùng xác nhận LCD đã hiển thị trạng thái cửa/chốt và ID 1 mở rồi tự khóa lại sau khoảng 5 giây khi reed CLOSED. UART đối chiếu được **hai lượt** `ACCESS_DIAG method=FINGERPRINT slot=1 result=GRANTED reason=ACCESS_GRANTED`. Đây là GRANTED sau completion của worker servo trên ESP32 thật, không phải simulator. Việc servo quay và tự khóa là quan sát người dùng; chưa có phép đo độc lập độ chính xác thời gian hoặc vị trí chốt cơ khí.

Trong cùng log có slot 0 không nhận diện, slot 5 không có mapping và slot 2 USER_DISABLED bị từ chối trong NORMAL/Dual OFF. Không thay trạng thái user hoặc tạo lại vân tay để đạt ca thử. Bằng chứng UART không bí mật: [door-status-access-uart.txt](hardware-fix3-20261219/door-status-access-uart.txt).

Đạt xác nhận chức năng cho luồng một vân tay Active cục bộ và tự khóa mặc định trong điều kiện reed CLOSED, cùng màn chờ mới. Không mở rộng kết luận sang toàn bộ SC-01/SC-14 hay các mức timeout khác, PIN, Dual, LAN/web online hoặc 24 giờ offline. Dual giữ OFF theo yêu cầu; user ID 2 giữ Disabled. Mạng tiếp tục để xử lý sau như người dùng đã chọn.


### Tiếp tục chẩn đoán LAN, giữ provisioning

Người dùng yêu cầu xử lý mạng và xác nhận không có tài khoản/quyền quản lý router. Chỉ xem trang giới thiệu router, không đăng nhập hoặc đổi cài đặt. Dịch vụ MQTT TLS .252:18887, backend loopback 18082, web 5175 và helper UTC .252:18901 đang chạy; helper chỉ trả lời đúng peer .188 và dùng bộ xác thực hiện có. Chưa có log UTC_REPLY hợp lệ.

Kiểm tra lại từ Mac: ARP .188 `incomplete`, ping 2 gói mất 100%, có `No route to host`. Đây là lỗi liên lạc trước MQTT, chưa đủ bằng chứng kết luận AP isolation hoặc firmware. `sudo -n id -u` báo cần mật khẩu; chưa thay ARP. Đã đề nghị người dùng thực hiện phép thử ARP tạm với MAC board đã xác minh 8c:aa:b5:31:14:f8, ping rồi xóa ngay mục ARP. Đang chờ kết quả; không thay Wi-Fi, MQTT host/CA, PIN, user, vân tay hoặc policy trên ESP32. Web online và các luồng board qua web chưa được xác nhận.


Phép thử ARP tạm đã được người dùng thực hiện: thêm đúng MAC ESP32, ping 3 gói đều timeout, sau đó xóa mục ARP thành công. Như vậy riêng việc cố định ánh xạ ARP phía Mac chưa khôi phục liên lạc; chưa kết luận nguyên nhân là AP isolation. Kiểm tra lại Mac .252 ping gateway .1 đạt 2/2, UART gần nhất vẫn ghi ESP32 DHCP .188. Không đổi firmware/provisioning/policy trong lượt này. Đang hỏi khả năng thử Ethernet vào cùng router để phân biệt đường giữa các máy khách Wi-Fi, trước khi chọn biện pháp tiếp theo; chưa đổi IP/giao diện Mac.

### Kiểm tra mã/cấu hình và đo trực tiếp từ ESP32

Theo yêu cầu kiểm tra phía board (người dùng không có Ethernet), đã đối chiếu manifest full-menu-verified từng ONLINE ngày 17/12: local_app.cpp, provision.cpp, iot_client.cpp/.h và iot_clock.cpp đều chưa thay đổi trước khi thêm chẩn đoán. Không thấy hồi quy source trong các file này; chưa chứng minh mọi lỗi mạng đã được loại trừ. Provisioning hiện có giữ MQTT .252:18887, time_host .252:18901, device ESP32-001; Mac thực tế vẫn .252.

Bổ sung network_diagnostics.cpp chỉ đọc trạng thái task/Wi-Fi, heap/stack và ping 2 gói lần lượt gateway/configured host, tối đa một cặp mỗi phút khi offline. provision.cpp thêm bộ đếm UDP gửi/nhận/từ chối/thất bại, chỉ in metadata UART, không in nonce/chữ ký/bí mật, không đổi timeout/xác thực. Không đưa chẩn đoán lên LCD hoặc sửa policy/quyết định truy cập.

Regression test-menu.sh đạt 7 kịch bản + Keypad; build SDK đã ghim, không mạng, đạt. Artifact net-diag-20261219: app 1107904 byte, SHA-256 bb6f7a2f5eb610bfd7d9d589149e4f0a090196ec19f85cd6798ecdcefcf5c3e9. Lượt đọc dữ liệu đầu lỗi truyền USB `expected 0x1000 ... received 0xffc`; không flash dựa trên bản lỗi. Đọc lại 4 khối nhỏ rồi dựng/verify toàn flash 4 MiB thành công. Backup mới: backups/esp32-before-net-diag-20261219-224356. Provisioning binary khớp từng byte bản trước. Nạp riêng app 0x10000, verify app/prefix/toàn tail dữ liệu đều PASS trước boot, không ghi NVS/provision hoặc cảm biến AS608.

Kết quả runtime thực tế:

- PIN_KDF_SELFTEST ok=1, PROVISION nvs=1 saved=1; DHCP .188/24, gateway .1, channel 5.
- **ESP32 → gateway .1: ping 2/2 nhận được; ESP32 → Mac .252: ping 0/2.**
- Task vẫn chạy, state waiting_for_utc, fault bootstrap (3), Wi-Fi connected (3). RSSI quan sát -59 đến -68 dBm; heap khoảng 177–179 KiB, stack high-water 8616 byte. Chưa thấy task treo/cạn stack; không mở rộng thành kết luận toàn bộ phần cứng không có lỗi.
- Bộ đếm quan sát UDP gửi thành công 19, nhận 0, từ chối 0, send_failed 1; chưa chứng minh request tới helper Mac hoặc phản hồi bị từ chối. Helper chưa có UTC_REPLY. Chưa tới bước MQTT/TLS, không tắt kiểm tra TLS.
- Mac → router vẫn đạt, Mac → ESP32 mất 2/2 và ARP incomplete. macOS báo en0 connected channel 5/2GHz, SSID/BSSID redacted; không suy luận hai máy cùng BSSID chỉ từ kênh.

Chưa xác định chính xác nguyên nhân liên lạc ngang ESP32–Mac; chưa có căn cứ quy lỗi chắc chắn cho AP isolation, quyền macOS hoặc cấu hình board. DB vẫn có last_seen 2026-12-17T12:34:47.843276Z/revision13/Dual true là snapshot cũ. Chưa nghiệm thu ONLINE/web với board. Bằng chứng tại hardware-fix3-20261219: network-diagnostics-uart.txt, network-diagnostics-verification.json, network-source-comparison.json và net-diag-host-tests.txt.

### Đối chiếu cụ thể với lần ONLINE ngày 17/12

Biên bản lần trước ghi sau khi bật Local Network cho ChatGPT, ping .188 và request UTC bắt đầu tới Mac; tiếp đó ONLINE/TLS, ACK EXECUTED và sync journal đạt. Phiên hiện tại giữ cùng SSID camera, device/IP .188, Mac/host .252 và các cổng. So sánh private cho kết quả tất cả true: SSID, device, endpoint, MQTT password với .env, signing key với .env, CA với PKI listener; provisioning hiện tại khớp binary trước lần nạp fix3. Chỉ xuất boolean, không lưu bí mật vào báo cáo public. Chứng thư server .252 có SAN localhost/.252, hiệu lực 15–23/12/2026. Nguồn/mount PKI Docker đúng thư mục .252; backend/listener/UTC đều đang hoạt động.

Một lệnh kiểm tra private đã in nhầm Base64 vào traceback công cụ; đã sửa cách đọc, không lặp lại payload, không tự xoay hoặc đổi credential trái yêu cầu giữ nguyên. Báo cáo public chỉ chứa kết quả boolean tại network-config-comparison.json.

Probe dùng Python create_default_context báo thiếu Authority Key Identifier (strict verification code 85). Probe này khác API TLS backend đang dùng; không xem đó là nguyên nhân board chưa nhận UTC. Kiểm tra lại bằng đúng paho tls_set(ca_certs=...) như bridge.py, CA/hostname verification vẫn bật: TLS/MQTT CONNACK Success với username device, client ID chẩn đoán riêng; không publish/subscribe/heartbeat/lệnh và không sửa snapshot. Không đổi cert, CA hoặc tắt xác minh để đạt ca thử. Kết quả tại mac-tls-verification.json và mac-mqtt-connect-check.json.

Người dùng cung cấp tcpdump en0: Mac phát ARP who-has .188, nhận ARP router .1, không có frame ESP32 trong đoạn gửi về. Không có drop counters/full capture nên không dùng làm chứng minh tuyệt đối một cài đặt router cụ thể. Bản chép metadata tại mac-packet-capture-user.txt. Helper UTC được bổ sung log RX peer/length/allow/format, vẫn nguyên bind .252:18901, allow .188, key và answer(); chưa thấy RX từ board. Không log nội dung gói.

Người dùng đọc trực tiếp Wi-Fi menu Mac: SSID 24 duongso 4 L1 camera, BSSID 18:69:45:5a:0e:82, channel5/2.4GHz, IP .252, router .1, MAC da:28:c8:91:50:87, WPA2 Personal. BSSID khớp ESP32; loại được khả năng chọn nhầm SSID/AP trong phép đối chiếu này. Không cần chuyển hotspot.

Đã build phần đọc ARP lwIP trong đúng TCP/IP thread, chỉ quan sát neighbor và không sửa bảng ARP. Trước nạp, verify ảnh dựng lại lần đầu không khớp factory; prefix và toàn tail dữ liệu PASS, app đang có cũng verify PASS. Đọc trực tiếp sector cuối app xác định 2112 byte padding khác ảnh dựng lại, bổ sung sector thực vào backup rồi verify full 4 MiB PASS. Không ghi flash dựa trên ảnh chưa verify. Bản sao mới backups/esp32-before-net-arp-20261219-230321. Tiếp tục nạp app chẩn đoán net-arp-20261219; kết quả runtime cập nhật sau khi verify/boot.

net-arp-20261219 đã nạp app-only và verify app/prefix/toàn tail PASS. App 1108592 byte, SHA-256 562c9236f37dce66dfc54c91fdc76f306fdc4d7d5e4b4ddf103ea80373b7bc15. Provisioning vẫn khớp binary bản trước. Boot self-test/saved config PASS, .188/24, cùng BSSID .82. Board ping gateway 2/2, ping Mac 0/2; bảng ARP đọc trong TCP/IP thread có gateway=18:69:45:5a:0e:84 nhưng broker=unresolved. Hai đầu chưa phân giải được MAC của nhau trong khi router vẫn liên lạc được; chưa xác định thành cài đặt AP isolation cụ thể hoặc lỗi firmware cụ thể.

Probe Swift bằng Network.framework, TCP .188:80 không gửi application data, báo path satisfied/wifi=true; không báo localNetworkDenied cho probe này. Đây không chứng minh mọi tiến trình khác đều được phép hoặc peer thật sự tới được. Giữ nguyên quyền bảo mật. Đã đề nghị người dùng tắt/bật Wi-Fi Mac và nối lại chính SSID hiện có để làm mới liên kết, không Forget network/đổi private MAC/IP/DNS. Chờ đọc lại IP, ARP/UTC/heartbeat; chưa đánh dấu sửa mạng thành công. Bằng chứng: network-arp-uart.txt, network-arp-verification.json và mac-network-path.txt.

Người dùng đã tắt/bật Wi-Fi Mac, nối lại cùng SSID và IP vẫn .252. Kiểm tra sau đó: ping board mất 3/3, ARP vẫn incomplete, helper chưa nhận RX, DB last_seen vẫn ngày 17/12/revision13. Đây chưa phải biện pháp khôi phục thành công.

### Thử power-save radio, giữ nguyên cấu hình lưu

Một số lượt đo ping gateway của board sau boot cũng mất gói dù Wi-Fi vẫn connected, nên chưa quy lỗi chắc chắn cho chuyển tiếp peer trên AP. Đã bổ sung lệnh USB chẩn đoán giới hạn: STATUS, PS_OFF, PS_RESTORE và RECONNECT cùng thông số hiện có. PS_OFF dùng esp_wifi_set_ps trong RAM, tự khôi phục sau 120 giây hoặc khi dừng ghép web, lưu đúng chế độ trước khi override. Không có lệnh thay credential/PIN/user/policy/NVS. Parser chỉ nhận tên lệnh chính xác, giới hạn buffer và bỏ dữ liệu lạ không echo.

Build cuối net-control-v2-20261219 đạt với SDK/dependency ghim, không mạng. Bản build nháp net-control-20261219 không được nạp; source được hoàn tất rồi build lại trước khi tạo manifest. App cuối 1109440 byte, SHA-256 c3bd6e7892f5e74041e69ccd4bbbd4e06d3ace1caa8508be5079782c63bc786d. Sao lưu mới backups/esp32-before-net-control-20261219-231442 đọc cả sector padding cuối app thực, verify full 4 MiB PASS trước ghi. Nạp app-only; verify app/prefix/toàn tail PASS. Provisioning binary giữ nguyên; không ghi cảm biến AS608.

Thử trực tiếp trên board, qua UART đang giữ mở (không mở lại port/reset cho mỗi lệnh):

1. Baseline: power_save=1, DHCP .188, ping gateway 2/2, ping broker 0/2, chưa có UTC.
2. PS_OFF trả ESP_OK; getter xác nhận power_save=0. Qua nhiều lượt báo cáo và gửi UDP, arp_broker vẫn unresolved, RX bằng 0, helper Mac không thấy request.
3. Giữ PS=0, RECONNECT cùng cấu hình: reason8 do lệnh chủ động, associated lại cùng BSSID .82/kênh5/IP .188. Sau đó gateway vẫn có lượt 2/2 nhưng broker không trả lời, arp_broker unresolved, UDP chưa có RX. Mac ping board tiếp tục thất bại.
4. PS_RESTORE trả ESP_OK, getter xác nhận power_save=1 như ban đầu. Không giữ PS_OFF như một bản sửa vì thử không phục hồi LAN.

Đã loại được một số giả thuyết về source/config và power-save; chưa xác định được chính xác nơi chặn/mất frame hoặc sửa được kết nối. Không phát heartbeat giả, không chuyển hotspot, không tắt TLS/HMAC, không đổi Wi-Fi/PIN/user/policy. Bằng chứng: network-power-experiment-uart.txt và network-power-experiment-verification.json.

Bước đề xuất tiếp theo là power-cycle router để làm mới trạng thái chuyển tiếp mà giữ cấu hình lưu, không factory RESET. Đã hỏi người dùng có quyền và có thể tạm ngắt mạng hay không; chưa thực hiện khi chưa có xác nhận. Không có tài khoản router để kiểm tra trực tiếp isolation/ACL; chưa kết luận các mục đó đang bật. Web online/board flows vẫn chưa nghiệm thu.

Người dùng yêu cầu trợ lý thực hiện khởi động lại. Đã mở trang router .1 qua trình duyệt, xác nhận giao diện TP-Link AX1500 yêu cầu Local Password / LOG IN, không có phiên quản trị đang đăng nhập trong trình duyệt kết nối. Không đoán mật khẩu, reset cấu hình hoặc gọi đường quản trị không xác thực. Đã đóng tab; chưa khởi động lại router được. Cần người dùng thao tác nguồn vật lý tại router (trợ lý không có điều khiển nguồn) hoặc đăng nhập quản trị hợp lệ. Board vẫn chạy app chẩn đoán, power-save đã restore=1; PIN/vân tay/Wi-Fi/cấu hình lưu giữ nguyên.
