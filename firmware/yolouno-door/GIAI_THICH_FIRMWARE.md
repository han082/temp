# Giải thích chi tiết firmware Smart Door — YoloUNO

Tài liệu mô tả **code hiện tại 0.7.1-sync**, sau khi đưa new_src thành src chính. Viết cho người đang học ESP32/FreeRTOS về vai trò từng phần, nơi gọi hàm, đường đi của dữ liệu và các giới hạn.

Build/test phần mềm không thay thế thử AP, USB, flash và cơ khí trên mạch. Giả định “coi như test thành công” trong trao đổi không phải bằng chứng kiểm thử thật. Các ví dụ thời gian bên dưới là minh họa.

## Mục lục

1. [Phạm vi và những khái niệm dễ nhầm](#p1)
2. [Cấu trúc file và quan hệ](#p2)
3. [Khởi động và FreeRTOS](#p3)
4. [global: phần dùng chung](#p4)
5. [Servo](#p5)
6. [Siêu âm](#p6)
7. [Bộ điều khiển cửa](#p7)
8. [PIN và bảo mật](#p8)
9. [Wi-Fi AP](#p9)
10. [Webserver và giao diện](#p10)
11. [Gateway Serial](#p11)
12. [Nhật ký NVS và ACK](#p12)
13. [Cài AP qua USB](#p13)
14. [Lần theo một lượt hoạt động](#p14)
15. [Giới hạn và những chỗ cần cân nhắc](#p15)
16. [Cấu hình, build và kiểm thử](#p16)
17. [Cú pháp và thứ tự học code](#p17)
18. [Chỉ mục hàm theo mã nguồn](#p18)

Nếu thấy nhiều, đọc 1–7 trước để hiểu sensor → controller → servo. Sau đó đọc nhật ký ở mục 12, cuối cùng mới đi từ HTTP/Serial vào controller.

<a id="p1"></a>
## 1. Phạm vi và những khái niệm dễ nhầm

Firmware chạy trên YoloUNO, trực tiếp đọc cảm biến và phát PWM servo. Gateway chạy trên laptop, trao đổi với board qua USB Serial. Wi-Fi của board phục vụ điện thoại, không phải đường giao tiếp chính với Gateway và không cần Wi-Fi nhà.

| Việc | Bên chịu trách nhiệm |
|---|---|
| Đọc siêu âm, xác nhận cửa khép | Firmware |
| Quyết định mở/khóa và cảnh báo | Firmware |
| Phát AP, phục vụ dashboard local | Firmware |
| Giữ nhật ký khi Gateway vắng mặt | Firmware |
| Commit SQLite rồi mới ACK | Gateway |
| Webcam, FaceID, CoreIOT | Phía Gateway; firmware không xử lý ảnh/cloud trực tiếp |

Board điều khiển local không cần Gateway **khi nhật ký còn chỗ và không lỗi lưu trữ**. Điều kiện này quan trọng: khả năng độc lập không vô hạn theo chính sách hiện tại.

### 1.1 Ba trạng thái khác nhau

- **Cánh cửa khép/mở:** suy từ siêu âm.
- **Chốt khóa/mở:** lệnh góc cuối gửi cho servo.
- **Chu trình:** khởi tạo, đã khóa, chờ kéo cửa, đang mở hoặc cảnh báo.

Vừa bấm mở nhưng chưa kéo cửa: cánh cửa vẫn khép, chốt nhận góc mở, chu trình CHO_MO. Không có mâu thuẫn.

open_door thực tế là **mở chốt**, không tự đẩy cánh cửa. close_door quay chốt về góc khóa, không kéo cánh cửa khép lại. Chưa có cảm biến riêng xác nhận vị trí chốt.

### 1.2 Thành công ở mỗi tầng có nghĩa khác nhau

| Thông báo | Ý nghĩa |
|---|---|
| HTTP 202/REQUESTED | Web đã nhận và chuyển yêu cầu |
| Gửi hộp thư thành công | Đã giữ lệnh chờ controller |
| Driver servo trả true | Đã attach và gọi write góc |
| Ghi nhật ký thành công | Preferences chấp nhận lưu blob |
| Gateway ACK | Gateway xác nhận đã lưu; board còn phải lưu con trỏ ACK |
| Cơ khí hoạt động đúng | Cần quan sát/đo thực tế; các kết quả trên không chứng minh đầy đủ |

<a id="p2"></a>
## 2. Cấu trúc file và quan hệ

Các đường dẫn trong mục này tính từ firmware/yolouno-door.

| File | Trách nhiệm | Liên hệ chính |
|---|---|---|
| src/main.cpp | Khởi tạo và tạo toàn bộ task | Gọi init các phần |
| src/global.h/.cpp | Kiểu, cấu hình, snapshot và hộp thư | Nhiều phần dùng chung |
| src/servo.h/.cpp | Driver SG90 | Controller gọi |
| src/sieu_am.h/.cpp | Đo/lọc siêu âm | Ghi mẫu vào global |
| src/control_door.h/.cpp | Quy tắc mở/khóa | Đọc sensor, gọi servo và LichSu |
| src/security.h/.cpp | PIN/khóa AP trong NVS | Serial/Wi-Fi gọi |
| src/wifi_ap.h/.cpp | AP và DNS | WebServer task gọi |
| src/web_local.h, webserver.cpp | HTTP/API | Dùng global và UI nhúng |
| src/gateway_serial.h/.cpp | Giao thức USB | Đọc lệnh, chuyển hộp thư, gửi sự kiện |
| src/lich_su.h/.cpp | Nhật ký bền vững, ACK | Controller ghi, Serial đọc/ACK |
| web/index.html | Khung trang | Trình duyệt hiển thị |
| web/style.css | Trình bày | Dashboard YoloUNO |
| web/app.js | GET trạng thái, POST yêu cầu | Gọi API local |
| tools/embed_web.py | Nén/nhúng UI khi build | Sinh web_assets.h |
| platformio.ini | Board/framework/thư viện | PlatformIO đọc |

File `.h` khai báo giao diện, còn `.cpp` định nghĩa biến và thân hàm. PlatformIO build từ thư mục `src/`.

wifi_ap.h trước là network.h, đổi vì trùng Network.h của Arduino ESP32 trên Windows. web_local.h cũng tránh trùng WebServer.h.

```mermaid
flowchart LR
    Phone[Điện thoại] --> Web[WebServer task]
    Laptop[Gateway] --> Serial[GatewaySerial task]
    Web --> Shared[global: yêu cầu và snapshot]
    Serial --> Shared
    Sensor[SieuAm task] --> Shared
    Shared --> Door[ControlDoor task]
    Door --> Servo[servo.cpp]
    Door --> Log[lich_su.cpp / NVS]
    Door --> Shared
    Shared --> Web
    Log --> Serial
    Serial -->|ACK| Log
```

Mũi tên là quan hệ trao đổi, không có nghĩa tất cả đều dùng FreeRTOS queue. Hiện có snapshot có khóa, cờ yêu cầu và hộp thư tự viết.

<a id="p3"></a>
## 3. main.cpp: khởi động và FreeRTOS

### 3.1 setup theo thứ tự

1. Serial.begin(115200).
2. init_sieu_am đặt GPIO, xóa mẫu cũ.
3. init_servo gắn PWM; thất bại thì setup dừng trước khi tạo task.
4. init_control_door đưa chu trình về khởi tạo.
5. LichSu::begin đọc flash, khôi phục log. Lỗi không dừng cả hệ thống nhưng chặn lượt mở mới.
6. Security::begin đọc cấu hình PIN. Lỗi thì không tạo task web.
7. init_webserver đăng ký routes, chưa có nghĩa AP/HTTP đã hoạt động.
8. Tạo task, kiểm tra kết quả rồi gửi notification cho chúng bắt đầu.

Mỗi task có ulTaskNotifyTake ở đầu, đợi xTaskNotifyGive từ main. Có thể hiểu là đã nhận việc nhưng còn đợi hiệu lệnh; tránh chạy lúc các phần khác chưa khởi tạo xong.

### 3.2 Bảng task

| Task | Hàm | Priority | Stack yêu cầu | Nhịp mục tiêu |
|---|---|---:|---:|---|
| SieuAm | task_sieu_am | 1 | 3072 byte | 100 ms |
| ControlDoor | control_door | 2 | 4096 byte | 20 ms |
| GatewaySerial | task_gateway_serial | 1 | 6144 byte | Nghỉ 10 ms cuối lượt |
| WebServer | task_webserver | 1 | 6144 byte | Nghỉ 10 ms cuối lượt |

Ở ESP-IDF/ESP32, tham số stack tại API này tính bằng byte. Priority cao hơn được ưu tiên khi cùng sẵn sàng. xTaskCreate không ghim core; không tự gán các task vào core 0/1 trong mô tả.

Sensor/controller dùng vTaskDelayUntil bám mốc nhịp trước. Serial/web dùng vTaskDelay ngủ sau phần xử lý, nên thời gian xử lý cộng thêm. Đây là nhịp thiết kế, không phải deadline cứng khi có flash, radio và HTTP.

Sensor tạo lỗi thì setup dừng. Controller lỗi thì xóa sensor còn chờ. Serial lỗi thì xóa hai task bắt buộc trước. Web lỗi thì phần cửa/USB vẫn chạy. loop chỉ ngủ 1000 ms, không chứa thuật toán cửa.

### 3.3 Vì sao không delay 60 giây?

Controller lưu mốc millis và so mỗi vòng. Trong lúc chờ người dùng, nó vẫn đọc sensor/lệnh. Ngủ nguyên 60 giây trong cùng luồng sẽ bỏ mất các việc đó.

Servo không cần task riêng: thư viện/phần cứng PWM tiếp tục phát tín hiệu sau write. Sensor phải chủ động Trigger/Echo định kỳ nên có task riêng. pulseIn vẫn là phép chờ có timeout, không phải đo hoàn toàn bằng ngắt/RMT.

<a id="p4"></a>
## 4. global.h và global.cpp

### 4.1 Khai báo và định nghĩa

extern trong header thông báo có biến được định nghĩa ở file khác; global.cpp tạo giá trị thật một lần. Không tạo mỗi module một bản cấu hình khác nhau.

Dùng chung không có nghĩa mọi biến đều công khai. Trạng thái riêng driver/NVS vẫn static/private trong module. Global tập trung các kiểu và cách trao đổi cần thống nhất.

### 4.2 Cấu hình

| Tên | Giá trị | Ý nghĩa |
|---|---:|---|
| servo_pin | GPIO5 | D2 |
| trigger_pin | GPIO6 | D3 |
| echo_pin | GPIO7 | D4 |
| NGUONG_DONG_CM | 7 | Phải nhỏ hơn để xác nhận khép |
| CHU_KY_SIEU_AM_MS | 100 | Nhịp đo |
| XAC_NHAN_DONG_MS | 1000 | Giữ dưới ngưỡng |
| DU_LIEU_CU_MS | 250 | Tuổi mẫu tối đa |
| ECHO_TIMEOUT_US | 25000 | Timeout Echo, đơn vị µs |
| CHO_MO_CUA_MS | 60000 | Chờ kéo cửa sau mở chốt |
| CUA_MO_TOI_DA_MS | 60000 | Giới hạn từ lúc thấy cửa mở |
| GATEWAY_TIMEOUT_MS | 10000 | Tuổi heartbeat |
| AP_WEB_IP | 192.168.4.1 | IP local |

ten_wifi_ap ghép SmartDoor- với một phần mã chip. ma_thiet_bi dùng MAC 12 hex cho giao thức; hai chuỗi phục vụ mục đích khác nhau.

### 4.3 Các struct

| Kiểu | Nội dung | Người ghi → đọc |
|---|---|---|
| du_lieu_sieu_am | cm, da_dong, lúc đo | Sensor → controller/web/Serial |
| tinh_trang_cua | Chu trình, cảnh báo, lỗi, chốt | Controller → web/Serial |
| thong_tin_mo_cua | ly_do[24], doi_tuong[64] | Nguồn yêu cầu → log |
| ban_ghi_mo_cua | Timestamp, uptime, metadata | Log → cache/UI |
| su_kien_cua | Seq, bản ghi, kết quả | LichSu → Serial |
| tinh_trang_luu_tru | Ready/error/full/pending/capacity | LichSu → controller/API |
| lenh_gateway | ID, seq, mở/khóa, metadata, lúc nhận | Serial → controller |
| ket_qua_gateway | ID, bool, code, trạng thái | Controller → Serial |

ly_do là tên field nội bộ, trên UI gọi Phương thức. FACEID giữ tên; nguồn khác dùng đúng chuỗi unknow.

### 4.4 Snapshot và khóa

Task đọc đúng lúc task khác đang ghi struct có thể lấy nửa cũ nửa mới. Critical section chỉ bảo vệ đoạn copy ngắn; sau đó làm việc trên bản sao ngoài khóa.

lay_du_lieu_sieu_am copy mẫu rồi kiểm tra tuổi. Lỗi hoặc cũ hơn 250 ms trả bản cm=-1, da_dong=false. Không đo lại hay sửa mẫu gốc.

cap_nhat_trang_thai_cua xuất bản kết quả cuối lượt controller; lay_trang_thai_cua đọc bản đó. Có thể trễ một lượt, không phải đọc cơ khí tức thời. Có khóa riêng cho sensor, lệnh, trạng thái, heartbeat và lịch sử RAM; không giữ portMUX khi chờ Echo/ghi flash/tạo JSON.

### 4.5 Lệnh web và Gateway

**Web:** gui_lenh_tu_web giữ yêu cầu tuổi dưới 200 ms, không chấp nhận mới nhanh hơn 500 ms. Task cửa đọc thao tác bằng `nhan_duoc_lenh_web` và xử lý một lần khi thấy lệnh mới.

**Gateway:** hộp thư một lệnh và một kết quả:

```text
gui_lenh_gateway → copy lệnh, đánh dấu bận/có lệnh
lay_lenh_gateway → controller lấy, vẫn giữ bận
tra_ket_qua_gateway → copy kết quả
lay_ket_qua_gateway → Serial lấy, mới cho nhận lệnh tiếp
```

Đây không phải QueueHandle_t. Cờ web là tín hiệu ngắn, controller chậm quá lâu có thể bỏ lỡ; không được mô tả nó như hàng đợi có bảo đảm giao nhận.

### 4.6 Heartbeat và lịch sử hiển thị

nhan_heartbeat_gateway lưu millis; lay_trang_thai_gateway trả đã nhận chưa, online và tuổi. USB có nguồn không tự làm ONLINE.

ghi_lich_su_mo_cua dịch mảng 5 phần tử để bản mới ở đầu. doc_lich_su_mo_cua copy cho UI. Mảng này là cache RAM; qua reboot phải nhờ LichSu khôi phục.

tao_ban_ghi_mo_cua chỉ ghi timestamp thực khi đồng hồ từ năm 2020; chưa có giờ dùng 0, xuất JSON thành null. ma_nhat_ky được nạp trong setup, giữ nguyên khi task chạy. tao_ma_su_kien ghép MAC, mã nhật ký và seq.

<a id="p5"></a>
## 5. servo.h và servo.cpp

Biến riêng gồm đối tượng Servo, cờ đã init, trạng thái lệnh cuối. GOC_MO=90, GOC_KHOA=0 phải phù hợp cơ cấu.

| Hàm | Công việc |
|---|---|
| init_servo | PWM 50 Hz, attach GPIO5 với khoảng xung 1000–2000 µs; chỉ attach một lần |
| open_door | Kiểm tra attach, write góc mở, lưu servo_open |
| close_door | Kiểm tra attach, write góc khóa, lưu servo_close |
| GET_servo_state | Trả enum cuối, không đọc phản hồi |

True nghĩa là gửi ở mức phần mềm. attached không biết mất nguồn/kẹt cơ khí. write không chờ đến khi đo được vị trí cuối.

Driver không đọc sensor; controller phải kiểm tra trước close_door. Gọi driver trực tiếp từ module mới sẽ bỏ qua chính sách cửa.

init_servo không chủ động write góc khóa, nhưng attach của thư viện có thể phát xung mặc định. Controller đợi khép không bảo đảm servo tuyệt đối đứng yên khi cấp nguồn.

<a id="p6"></a>
## 6. sieu_am.h và sieu_am.cpp

### 6.1 Một lượt đo

Trigger thấp 2 µs → cao 10 µs → thấp. pulseIn đo xung HIGH Echo với timeout 25000 µs. Khoảng cách cm=echo*0.0343/2; chia 2 vì sóng đi rồi về. Echo=0 hoặc ngoài 2–400 cm là lỗi, lưu -1. Cập nhật lọc khép, ghi struct dưới khóa, nhường CPU theo nhịp 100 ms.

pulseIn có thể giữ luồng sensor khoảng 25 ms. Chạy task riêng giúp controller không trực tiếp chờ Echo, nhưng không biến nó thành đo bất đồng bộ hay deadline cứng.

### 6.2 Dưới 7 cm trong 1 giây

Mẫu hợp lệ đầu tiên dưới 7 bắt đầu timer. Các mẫu tiếp theo giữ dưới ngưỡng thì giữ timer. Mẫu >=7, lỗi hoặc khoảng nghỉ giữa hai lần đo quá 250 ms reset xác nhận.

Ví dụ từ t=0 đến t=1000 ms mẫu đều khoảng 5 cm: da_dong=true. Nếu t=700 ms có 8 cm thì phải đếm lại từ mẫu dưới 7 tiếp theo. Với nhịp danh nghĩa 100 ms thường khoảng 11 mẫu từ mẫu đầu đến mốc 1 giây.

“Liên tục” là các mẫu quan sát liên tục, không chứng minh trạng thái giữa hai lần đo. Đúng 7 không phải dưới 7. Getter còn vô hiệu hóa mẫu cũ dù mẫu cuối đã xác nhận khép.

### 6.3 Đọc kết quả từ task cảm biến

Task sản xuất dữ liệu; getter đọc dữ liệu đã có:

```text
task_sieu_am → đo HC-SR04 → ket_qua_sieu_am
lay_du_lieu_sieu_am → đọc khoảng cách và cờ khép từ cùng một bản sao
door_close → lấy cờ khép đã xác nhận từ snapshot
```

Task cảm biến điều khiển Trigger, chờ Echo và xác nhận khép. Web, Serial và bộ điều khiển cửa đọc kết quả đã lưu. Cách này giúp mỗi vòng xử lý dùng cùng cặp khoảng cách và cờ khép, đồng thời tránh đo lại trên cùng chân GPIO.

Phía khép có lọc thời gian; nhận cửa mở trong controller hiện chỉ cần một mẫu hợp lệ >=7. Chưa có hai ngưỡng hysteresis hoặc xác nhận mở nhiều mẫu.

<a id="p7"></a>
## 7. control_door.h và control_door.cpp

### 7.1 Trạng thái

| Enum | Chuỗi xuất ra | Ý nghĩa |
|---|---|---|
| cua_khoi_tao | KHOI_TAO | Chờ khép để khóa lần đầu |
| cua_da_khoa | DA_KHOA | Đã gửi góc khóa |
| cua_cho_mo | CHO_MO | Mở chốt, chưa thấy kéo cửa |
| cua_dang_mo | CUA_DANG_MO | Đã thấy mẫu >=7 |
| cua_mo_qua_lau | CUA_MO_QUA_LAU | Quá hạn mở, cảnh báo |
| cua_loi_servo | LOI_SERVO | Driver không sẵn sàng |
| cua_loi_task | LOI_TASK | Tạo task lỗi |

### 7.2 Các hàm

init_control_door reset chu trình/cảnh báo/timer; không init servo, không tạo task. Main phải gọi init_servo riêng.

khoa_cua gọi driver, chuyển DA_KHOA và xóa cảnh báo nếu thành công. Những đường gọi trong controller kiểm tra sensor trước.

yeu_cau_mo_cua(info): đang chờ/mở/cảnh báo thì true nhưng không quay lại/reset timer. Lượt mới cần DA_KHOA và door_close; chuẩn bị log flash; lỗi thì không mở. Sau ghi flash kiểm tra cửa lần nữa; không còn khép thì hoàn tất log thất bại. Còn hợp lệ thì gọi driver, ghi kết quả. Mở được mới đặt luc_mo_chot và CHO_MO.

yeu_cau_khoa_cua: cần init, không lỗi servo, door_close=true. Đã khóa thì true không quay thêm; còn lại gọi khoa_cua.

cap_nhat_cua đọc một snapshot và chuyển trạng thái tự động. xu_ly_gateway kiểm tra tuổi lệnh 2 giây, cờ local, trạng thái, sensor/storage; gọi yêu cầu và trả hộp thư kết quả.

### 7.3 Mỗi vòng 20 ms

```text
Cập nhật chu trình tự động theo sensor/timer
Đọc cờ mở/khóa local, tìm cạnh mới
Nếu có lệnh Gateway: xử lý với điều kiện xung đột
Xử lý cạnh local nếu không mâu thuẫn
Nhớ mức cờ cho vòng sau
Xuất bản snapshot kèm servo state
Nhường CPU
```

Cạnh mới là trước false, giờ true. Xung 200 ms không làm mở lặp 10 lần. Hai cờ local cùng true bị bỏ qua. Gateway đến lúc còn cờ local bị CONFLICT; không có cơ chế cưỡng bức ưu tiên Gateway.

### 7.4 Ba trường hợp yêu cầu

**TH1:** t=0 mở chốt; t=4 s đọc 20 cm → CUA_DANG_MO, đặt luc_cua_mo. t=15 s về 5 cm; giữ đủ 1 giây rồi khóa. Không khóa ngay mẫu gần đầu tiên.

**TH2:** mở chốt nhưng chưa thấy mẫu >=7. Sau 60 giây từ luc_mo_chot, nếu vẫn xác nhận khép thì khóa. Sensor lỗi thì không dựa riêng vào hết giờ để khóa.

**TH3:** đã quan sát mở; quá 60 giây từ luc_cua_mo thì cảnh báo, giữ chốt mở. Khép đủ 1 giây mới khóa/xóa cảnh báo. Mốc 60 giây này khác TH2.

Cảnh báo hiện là cờ/UI/API; chưa có driver còi/buzzer được gán chân.

### 7.5 Mất Echo

Mẫu lỗi bật loi_cam_bien, ngừng quyết định tự khóa theo dữ liệu đó. Đã CUA_DANG_MO thì timer quá lâu được xét trước nhánh bỏ qua sensor lỗi, vẫn có thể bật cảnh báo.

Đang CHO_MO mà mất mẫu thì không biết cửa có từng mở trong khoảng đó; code không dựng lại chuyển động. Khi dữ liệu trở lại, tiếp tục từ trạng thái đang giữ.

<a id="p8"></a>
## 8. security.h và security.cpp

PIN là mật khẩu tham gia AP. Không có login PIN lần hai/session web/API login/logout. Ai vào AP được dùng dashboard theo chính sách này.

| Hàm Security | Vai trò |
|---|---|
| begin | Tạo mutex, mở NVS sd-ap-pin, đọc config |
| configured | Có record magic/version phù hợp chưa |
| pinVersion | Đọc phiên bản |
| provisionUsb | Kiểm tra 8–32 chữ số, suy ra khóa và lưu blob |
| apKey | Copy khóa WPA2/version cho AP |

Tên provisionUsb là lịch sử; Gateway set_pin cũng gọi. Hàm không tự xác thực nguồn, Serial kiểm tra phiên/seq trước đó.

Không lưu PIN thuần trong NVS: PBKDF2-HMAC-SHA1(PIN, SSID, 4096 vòng, 32 byte) tạo khóa, biểu diễn thành 64 hex, lưu với magic/version. Điện thoại nhập PIN suy ra cùng khóa WPA2. Thay công thức SSID có thể cần cấp lại khóa.

Lưu thành công mới thay record RAM, tăng version. Lưu thất bại giữ cấu hình RAM cũ. AP phát hiện version mới để đổi mật khẩu/ngắt client. Chưa có PIN thì không phát mạng mở.

Một số buffer khóa được zeroize; không có nghĩa mọi bản sao PIN tạm trong String/JSON/heap đều đã xóa an toàn. Khóa trong flash vẫn là bí mật cấp quyền. Chưa bật flash encryption/secure boot; không lưu PIN thuần không đồng nghĩa chống đọc chip.

<a id="p9"></a>
## 9. wifi_ap.h và wifi_ap.cpp

Namespace MangWifi, không tạo task. WebServer task gọi begin/update.

- begin: tắt persistence Wi-Fi driver và WIFI_OFF.
- update hỏi apKey; chưa config thì trả về, không phát AP mở.
- Chưa có AP hoặc version đổi: dừng DNS/ngắt AP cũ; tạo WPA2, kênh 1, hiện SSID, tối đa 4 client.
- Đặt 192.168.4.1/24 và DNS wildcard cổng 53.
- Thành công cập nhật appliedVersion/apOn; thất bại tắt AP, thử lại có giới hạn khoảng 3 giây.
- AP active thì xử lý yêu cầu DNS.

active dùng atomic<bool>; status tạo JSON công khai; showAccessPointUsb in SSID/IP nhưng không in PIN.

Captive portal gồm DNS trả IP board và HTTP redirect URL thăm dò về dashboard. Không bảo đảm mọi điện thoại tự bật popup, không tự chuyển mọi trang HTTPS. Đã vào AP thì truy cập http://192.168.4.1.

<a id="p10"></a>
## 10. web_local.h, webserver.cpp và web/

### 10.1 Webserver khác HTML

Có WebServer lắng nghe HTTP 80, phân route và trả response. HTML là nội dung; API nối với trạng thái và điều khiển board.

| Route | Công dụng |
|---|---|
| GET / | Dashboard gzip, Host khác IP thì chuyển địa chỉ chuẩn |
| GET /style.css, /app.js | Asset gzip nhúng |
| GET /api/status | Snapshot và history |
| POST /api/command | action OPEN/CLOSE |
| URL captive probe | Redirect 302 |
| GET lạ ngoài API | Redirect dashboard |
| API không tồn tại | 404 |

dashboard đặt cache/CSP/type/encoding và send_P HTML. redirectDashboard trả 302. gui_trang_thai ghép JSON, không đo/quay servo. nhan_lenh_web kiểm tra request và gửi cờ. init_webserver đăng ký route. task_webserver cập nhật AP/DNS, start/stop HTTP theo AP và gọi handleClient.

API gồm access_state là chu trình, lock_state là lệnh chốt, distance_cm/null, closed_confirmed, alarm, sensor_error; các nhóm network/gateway/storage/device/history. Một số trường chẩn đoán còn trong API dù UI đã bỏ.

### 10.2 Nhận POST

Host đúng IP AP hoặc IP:80; X-SmartDoor=1; Origin nếu có đúng HTTP AP. Action hợp lệ, body không quá 100 ký tự theo kiểm tra ứng dụng. Kiểm tra trạng thái, khép và storage rồi gui_lenh_tu_web, trả 202/REQUESTED.

Header này chống yêu cầu trình duyệt khác nguồn thông thường, không phải chữ ký/secret API. Không bật CORS. Giới hạn body kiểm tra sau khi thư viện đưa vào String, không phải cơ chế streaming chặn mọi byte ngay từ mạng.

Controller kiểm tra lại lúc thực thi. Web chưa có command ID/tra cứu kết quả riêng như Gateway; xác nhận bằng snapshot sau đó.

### 10.3 JavaScript

| Hàm | Công dụng |
|---|---|
| display | Cập nhật trạng thái/thông tin/Gateway |
| renderHistory | Tối đa 5 dòng, textContent, giờ Việt Nam; null hiện chưa đồng bộ |
| updateButtons | Disable theo cửa/chốt/sensor/storage và lúc chờ |
| disconnected | Không giữ trạng thái cũ như còn đúng; khóa nút |
| refresh | GET timeout 4 giây; hẹn lượt tiếp 1 giây sau khi xong |
| command | POST, chặn bấm lặp, không tự retry |

Metadata PIN nghĩa là mở qua local sau khi vào AP bằng PIN, không nhập lại PIN từng lượt. FACEID chỉ là metadata Gateway chuyển xuống, board không tự nhận diện.

### 10.4 Build UI

embed_web.py đọc ba asset trong web/ và gzip thành mảng byte trong .pio/generated/web_assets.h. Chỉ ghi lại khi nội dung đổi. Server include và send_P dữ liệu.

Không dùng filesystem phục vụ HTML, không cần uploadfs. Sửa web/ rồi build, không sửa header sinh tự động.

<a id="p11"></a>
## 11. gateway_serial.h và gateway_serial.cpp

### 11.1 Ghép dòng

Task duy nhất gọi Serial.read, tối đa 768 byte/lượt. Dòng tối đa 511 byte, bỏ CR, LF chốt bản tin. NUL/quá dài hoặc nghỉ quá 2 giây làm bỏ phần còn lại đến newline. JSON phải bắt đầu trực tiếp bằng { theo bộ phân loại hiện tại; không thêm khoảng trắng đầu dòng.

Các lệnh cài AP `a` và `p` cũng cần kết thúc bằng Enter. Gateway bỏ qua log Serial dạng văn bản.

### 11.2 Các helper

| Hàm | Việc làm |
|---|---|
| tao_phien | Phiên 32 hex từ số ngẫu nhiên |
| ban_tin | JSON type/device_id/session |
| gui_json | In gọn + newline, giải phóng cJSON |
| gui_hello | Protocol=1, version, last_command_seq |
| gui_trang_thai | Status cửa/sensor/storage/AP/PIN version |
| dong_bo_gateway | Status khoảng mỗi giây online, gửi sự kiện chờ |
| gui_pin_result | PIN_SAVED/PIN_REJECTED, không chứa PIN |
| phan_hoi/bao_loi | command_result |
| chuoi/id_hop_le/cung_lenh | Lấy field, kiểm tra ID, so lệnh cửa |
| xu_ly_json | Parse toàn dòng |
| xu_ly_ban_tin | Dispatcher và kiểm tra điều kiện |
| doc_ket_qua | Lấy kết quả controller, cache rồi gửi |
| task_gateway_serial | Đọc Serial, trả kết quả lệnh và đồng bộ |

### 11.3 ID, seq, session khác nhau

- id: thao tác 1–32 ký tự ASCII chữ/số/-/_. Retry giữ nguyên.
- seq: số nguyên 1..UINT32_MAX tăng trong một lần boot, dùng chung command/set_pin.
- session: đổi khi boot hoặc heartbeat trở lại sau OFFLINE; seq không reset chỉ vì reconnect cùng boot.
- event_id: ID nhật ký flash, giữ qua nhiều phiên, khác ID yêu cầu.

Session tránh lẫn phiên, không phải chữ ký xác thực Gateway. Thiết kế tin cậy USB vật lý.

```json
{"type":"hello"}
{"type":"heartbeat"}
{"type":"get_status"}
{"type":"command","session":"PHIEN_THAT","seq":1,"id":"mo-001","action":"OPEN","method":"GATEWAY"}
```

PHIEN_THAT là placeholder. Heartbeat có thể thêm unix_time giây UTC để settimeofday, chỉ nhận khoảng 2020 đến trước 2100. Chưa heartbeat: WAITING; tuổi dưới 10 giây ONLINE; từ 10 giây OFFLINE. Command/set_pin cần online/phiên/seq, hello/get_status là truy vấn.

method mặc định GATEWAY, còn có FACEID/COREIOT. FACEID cần tên khác rỗng dưới 64 byte; nguồn khác ghi unknow. Board không xử lý ảnh.

### 11.4 Nhận và trả command

Kiểm tra nội dung/cache/bận/seq → hộp thư → controller kiểm tra và thực thi → hộp thư kết quả → Serial cache 8 ô RAM → command_result. Parse được JSON chưa được trả EXECUTED.

| Code | Ý nghĩa |
|---|---|
| EXECUTED | Driver nhận thao tác |
| ALREADY_IN_STATE | Đã trong chu trình đó, không reset timer |
| EXECUTED_LOG_UNCERTAIN | Đã mở nhưng ghi kết quả log lỗi |
| DOOR_NOT_CLOSED | Chưa khép ổn định |
| SENSOR_ERROR/DEVICE_ERROR/STARTING | Sensor lỗi/thiết bị lỗi/chưa sẵn sàng |
| STORAGE_ERROR | Chặn mở khi phần lưu trữ thực sự lỗi hoặc chưa sẵn sàng |
| CONFLICT/EXPIRED | Có cờ local/chờ controller từ 2 giây |
| PENDING/BUSY | Cùng lệnh đang xử lý/bận lệnh khác |
| SESSION_REQUIRED/STALE_SEQ | Sai phiên/seq cũ |
| ID_CONFLICT | ID trùng nội dung khác trong phạm vi đang nhớ |

Trong cache: cùng id/seq/nội dung trả kết quả cũ. Ra khỏi cache: seq cũ bị từ chối, không bảo đảm còn tra được kết quả. Cache/seq mất sau reboot nhưng phiên cũ không hợp lệ. Gateway không được đổi phiên/ID của lệnh mở cũ rồi coi đó là retry vô hại: yêu cầu mới hợp lệ là thao tác mới.

### 11.5 Đổi PIN

Type set_pin gồm session/seq/id/pin, gọi Security::provisionUsb sau kiểm tra. Chỉ cache kết quả PIN gần nhất; retry cùng id/seq không lưu lại.

Cache PIN không so lại nội dung PIN khi retry cùng ID/seq. Đổi PIN khác phải dùng ID/seq mới; không kết luận PIN khác đã áp dụng nếu dùng lại yêu cầu cũ. Firmware đã có nhánh này; dashboard Gateway chính hiện chưa nối form PIN. Công cụ Serial thử riêng có thể gửi.

<a id="p12"></a>
## 12. lich_su.h và lich_su.cpp — phần phức tạp nhất

### 12.1 Vì sao cần flash?

Mảng RAM mất khi reboot. Mở local khi Gateway tắt rồi gửi bù cần flash và con trỏ biết bản nào đã được lưu thật ở Gateway. Gửi qua USB chưa chứng minh SQLite commit.

Preferences/NVS namespace sd-history tách sd-ap-pin. Không dùng LittleFS, không ghi mẫu siêu âm mỗi 100 ms vào flash.

### 12.2 Cấu trúc lưu

32 slot e00..e31 chứa blob magic/version/su_kien_cua; key acked giữ con trỏ đã xác nhận sự kiện hoặc dải ghi đè; journal giữ mã nhật ký. RAM giữ cache slot và mutex.

| Biến | Ý nghĩa |
|---|---|
| moi_nhat | Seq cuối đã ghi |
| da_ack | Seq cuối đã được Gateway xác nhận qua sự kiện hoặc dải ghi đè |
| dang_xu_ly | Seq đang xử lý servo |
| san_sang | Đã khởi tạo |
| loi | Chặn mở do lỗi lưu trữ |
| du_lieu_hop_le | Startup đã kiểm tra dữ liệu/metadata cho đồng bộ |

Slot=(seq-1)%32. `pending` chỉ đếm phần chưa ACK còn trong vòng lưu trữ. Ví dụ đã ghi đến 40, ACK đến 3 thì còn 32 bản có thể gửi và 5 bản đã ghi đè trước ACK. Board suy ra dải ghi đè từ con trỏ ACK và số thứ tự cũ nhất còn giữ.

### 12.3 begin khi boot

Đọc acked, quét slot, kiểm tra size/magic/version/vị trí/seq/chuỗi kết thúc. Tìm moi_nhat; đọc hoặc tạo journal cho NVS mới; thiếu metadata khi còn dữ liệu là lỗi. Kiểm tra phần chưa ACK còn trong vòng không có lỗ hổng.

Quét từ cũ đến mới để nạp thành công vào cache 5 dòng. Nhiều FAILED/UNKNOWN có thể đẩy thành công cũ khỏi vòng 32 slot; khôi phục tối đa 5 thành công **còn lưu**, không phải lịch sử vô hạn.

Startup hỏng thì không gửi/ACK theo ID dựng sai. Module không tự format để làm lỗi biến mất.

### 12.4 Hai lần ghi cho một lượt mở hoặc khóa

```text
chuan_bi(info, hanh_dong)
  kiểm tra ready/error/đang xử lý
  tạo seq mới và blob UNKNOWN
  putBytes thành công → dang_xu_ly=seq → trả seq
  thất bại → trả 0 → controller chặn mở, vẫn cho khóa khi cửa đã khép

controller kiểm tra sensor lại, gọi servo

hoan_tat(seq, success)
  ghi EXECUTED hoặc FAILED vào cùng slot
  bỏ dang_xu_ly
  nếu driver mở thành công → thêm cache lịch sử RAM
```

Ghi trước để mất điện sát lúc mở vẫn còn dấu vết. Đánh đổi là UNKNOWN nếu chưa chốt kết quả; không dựng kết quả chắc chắn không có thật.

Các lượt khóa từ web YoloUNO, Gateway, USB thử nghiệm và hai nhánh tự khóa cùng đi qua `khoa_cua`. `access_event` mang `action:"OPEN"` hoặc `action:"CLOSE"`. Mỗi lượt ghi vào slot kế tiếp, ghi đè sự kiện cũ nhất khi cần. Bản ghi NVS phiên bản 1 được đọc như lượt mở khi nâng cấp.

Timestamp lấy lúc chuẩn bị, trước ghi flash/servo; xấp xỉ lúc bắt đầu xử lý yêu cầu, không phải thời điểm người qua cửa.

### 12.5 Mất điện ở từng điểm

| Điểm mất điện | Sau reboot |
|---|---|
| Trước ghi ý định thành công | Luồng này chưa được phép gọi mở |
| Sau ghi ý định, trước driver | UNKNOWN; không được tính thành mở thành công |
| Sau driver, trước lưu kết quả | UNKNOWN; cũng không khẳng định chắc chưa mở |
| Sau lưu kết quả | Khôi phục kết quả đó |
| Gateway commit nhưng ACK chưa đến | Gửi lại, Gateway chống trùng |
| ACK đã lưu ở board | Không gửi lại theo luồng bình thường |

Ghi kết quả lỗi sau driver thành công: RAM có thể hiện lượt vừa mở, flash còn UNKNOWN, lỗi storage bật và chặn mở tiếp. Reboot có thể không khôi phục dòng thành công mà RAM vừa biết. Đó là EXECUTED_LOG_UNCERTAIN.

### 12.6 Getter và ACK

`trang_thai` đọc ready/error/full/pending/capacity/dropped_pending dưới mutex. Nếu seq kế tiếp đã bị ghi đè, board gửi `event_gap` trước. Gateway ghi nhận dải và trả `event_gap_ack` cùng hai đầu dải. Sau khi lưu ACK khớp, board tiếp tục gửi sự kiện cũ nhất còn giữ. Sự kiện đang xử lý servo chưa được gửi.

Mutex bảo vệ Preferences giữa controller và Serial; không làm ghi flash bất đồng bộ. Task gọi vẫn chờ thao tác ghi.

ONLINE → lấy bản cũ nhất → gửi access_event → Gateway commit → event_ack đúng ID → Serial đối chiếu → LichSu lưu acked → bản kế. Không ACK thì gửi lại khoảng 2 giây, không nhảy qua đầu hàng.

ACK sai hoặc đến muộn cho một sự kiện không còn chờ xác nhận trả `NOT_IN_FLIGHT`. Nếu ghi ACK thất bại, con trỏ giữ nguyên. Cờ lỗi ghi tồn tại đến khi khởi động lại.

Đây là giao hàng có thể lặp, phía nhận chống trùng; không phải mỗi gói chỉ truyền đúng một lần. Không đưa lệnh mở vào luồng gửi bù lịch sử.

### 12.7 ID và giờ

ID=MAC+journal+seq. Journal lưu NVS giữ ID qua reboot; NVS mới tạo mã khác để giảm nguy cơ trùng sau factory erase. Số ngẫu nhiên không phải chứng minh tuyệt đối không collision.

Chưa có giờ: 0/null. Uptime là millis của boot tạo sự kiện, có thể lặp ở boot khác. Đồng bộ sau không backfill giờ cũ; giờ Gateway nhận không được giả thành giờ mở.

### 12.8 Điều gì xảy ra khi vòng lưu trữ đầy?

Firmware tiếp tục xử lý lệnh hợp lệ và giữ 32 sự kiện gần nhất. Gateway đối chiếu dải bị ghi đè với SQLite khi kết nối lại và hiển thị số bản ghi thực sự thiếu. Lỗi ghi flash vẫn là lỗi lưu trữ riêng.

<a id="p13"></a>
## 13. Cài AP qua USB

Task GatewaySerial xử lý hai lệnh cài AP qua USB. Tắt local echo và ghi log trong terminal khi nhập PIN.

| Lệnh + Enter | Công dụng |
|---|---|
| a | In SSID và IP của AP |
| p liền với PIN 8–32 chữ số | Cấp hoặc đổi PIN |

Điều khiển cửa qua web YoloUNO, dashboard Gateway hoặc CoreIOT.

<a id="p14"></a>
## 14. Lần theo một lượt hoạt động

**Điện thoại:** vào AP bằng PIN → GET HTML → JS GET status → bấm mở → POST → kiểm tra/trả REQUESTED → cờ global → controller nhận cạnh → ghi ý định → kiểm tra sensor lại → servo.write → ghi kết quả → snapshot → UI polling thấy chốt mở. Lượt mở hoạt động khi Gateway vắng mặt nếu board vẫn ghi được flash.

**Gateway:** biết session/seq → command JSON → Serial kiểm tra → hộp thư → controller kiểm tra/gọi driver → hộp thư kết quả → Serial cache/trả command_result. Nhận JSON không tự tạo thành một lượt mở thành công.

**Khép:** mẫu dưới 7 → timer xác nhận → đủ 1 giây → controller đang mở/cảnh báo khóa → DA_KHOA, tắt cảnh báo. Không cần Gateway gửi khóa cho đường tự động này.

**Gateway quay lại:** heartbeat → status → sự kiện đầu hàng → commit/ACK → lưu ACK → bản kế. SQLite chống trùng bằng event_id; reboot không tạo thêm bản ghi của cùng sự kiện.

<a id="p15"></a>
## 15. Các giới hạn cần biết

1. Chốt là trạng thái lệnh, không phản hồi cơ khí; không chứng minh có người qua cửa.
2. Chưa có còi vật lý, cảnh báo là cờ/UI/API.
3. Nhận mở từ một mẫu >=7 dễ ảnh hưởng bởi nhiễu; chưa có lọc mở tương đương lọc khép.
4. Không dựng lại chuyển động trong khoảng mất mẫu; timer dùng mốc quan sát.
5. Web dùng xung 200 ms, có thể bỏ lỡ nếu controller chậm; 202 chưa có giao dịch kết quả riêng.
6. Các nguồn lệnh chưa cùng mô hình: cờ local và hộp thư Gateway. Thống nhất chúng cần sửa và test, không chỉ đổi tên.
7. NVS ghi đồng bộ ảnh hưởng nhịp task/toàn chip; cần đo timing/stack trên mạch.
8. Hàng đợi đầy chỉ tạo cảnh báo lịch sử. Lỗi ghi flash vẫn chặn lượt mở mới.
9. Vòng 32 slot không phải lịch sử vô hạn; chưa có migration tự động cho mọi thay đổi struct tương lai.
10. Magic/size/seq không phải chữ ký chống sửa log. Chưa có flash encryption/secure boot.
11. Session không xác thực máy USB; đường cấp PIN vẫn có theo thiết kế.
12. Nhiều nơi ghi debug, chưa có output queue chung bảo đảm log không xen nhau.
13. Lỗi task startup in log/lưu biến; nếu controller không chạy, snapshot có thể còn ở khởi tạo. Chưa có dịch vụ chẩn đoán sống được trong mọi lỗi startup.
14. Chưa kiểm thử toàn bộ String/cJSON khi heap cạn; RAM thấp ở báo cáo build không chứng minh không lỗi runtime.
15. Captive popup phụ thuộc điện thoại; HTTP không có lớp mã hóa riêng ngoài WPA2.
16. Driver tin hợp đồng người gọi; gọi trực tiếp servo hoặc sửa globals bỏ khóa có thể phá chính sách.
17. Zeroize vài buffer không đồng nghĩa mọi bản sao PIN tạm đều xóa an toàn.

“Đủ chức năng theo thiết kế hiện tại” khác “đủ tin cậy thay khóa cửa thực tế”. Đây là mô hình/học tập, không phải chứng nhận an toàn vận hành.

<a id="p16"></a>
## 16. Cấu hình, build và kiểm thử

| Muốn sửa | File |
|---|---|
| Chân | src/global.h |
| Ngưỡng/chu kỳ/tuổi mẫu/hai mốc 60 giây | src/global.cpp |
| Góc và khung xung servo | src/servo.cpp |
| Đo/lọc sensor | src/sieu_am.cpp |
| Chu trình | src/control_door.cpp |
| Dung lượng/chính sách log | src/lich_su.cpp; xét dữ liệu cũ |
| SSID | ten_wifi_ap trong global.cpp; cân nhắc cấp lại khóa |
| PIN | security.cpp |
| AP/DNS/client limit | wifi_ap.cpp |
| API | webserver.cpp |
| UI | web/ |
| Giao thức | gateway_serial.cpp; sửa Gateway tương ứng |
| Task/stack/priority | main.cpp |

PlatformIO dùng espressif32@8.0.0, esp32-s3-devkitc-1, Arduino, profile flash 8 MB/default_8MB.csv, USB CDC khi boot. Profile không tự xác minh flash/PSRAM mọi biến thể YoloUNO.

ESP32Servo nằm trong lib_deps. WiFi/DNSServer/WebServer/Preferences/cJSON/mbedTLS/FreeRTOS thuộc framework/SDK đang cài, không cần tự cài một thư viện riêng cho mỗi header đó.

Từ gốc BTL_IoT:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -j 8
```

Sau khi build, thử [ba chu trình cửa](../../docs/guides/yolouno-board-test.md) và [giao tiếp Serial](../../docs/guides/yolouno-gateway-serial.md) trên mạch thật.

<a id="p17"></a>
## 17. Cú pháp và cách học code

| Cú pháp | Hiểu trong project |
|---|---|
| enum | Đặt tên cho lựa chọn trạng thái |
| struct | Gom dữ liệu một mẫu/lệnh/bản ghi |
| static ở phạm vi file | Nội bộ file, không tự an toàn giữa task |
| extern | Biến có định nghĩa ở file khác |
| const | Không sửa qua tên/tham chiếu đó |
| namespace | Nhóm hàm theo phần, tránh trùng |
| const T & | Tham chiếu chỉ đọc, tránh copy cả struct |
| T & output | Hàm điền kết quả cho người gọi |
| nullptr | Chưa có đối tượng/con trỏ hợp lệ |
| bool | Phải xem hợp đồng từng hàm, không phải luôn là cơ khí thành công |
| millis()-moc >= han | Đếm thời gian trôi thay vì ngủ; unsigned hỗ trợ đi qua vòng tràn cho các khoảng này |
| portENTER_CRITICAL | Khóa ngắn lúc copy |
| xSemaphoreTake/Give | Mutex thao tác dài hơn, task có thể chờ |
| atomic<bool> | Atomic cho một cờ, không thay mutex cả nhóm dữ liệu |

Đọc theo câu hỏi: ai tạo dữ liệu, ai giữ, ai đọc, ai có quyền điều khiển phần cứng, và điều kiện nào khiến nó bị từ chối? Không cần hiểu hết PBKDF2/cJSON trước mới hiểu ba chu trình cửa.

<a id="p18"></a>
## 18. Chỉ mục hàm theo mã nguồn

Phụ lục bên dưới đối chiếu trực tiếp các file .cpp tại thời điểm viết. Dòng bắt đầu giúp tìm nhanh, sẽ thay đổi nếu code được chỉnh. Gồm cả helper static; header cùng tên khai báo giao diện, riêng webserver dùng web_local.h.

### [control_door.cpp](src/control_door.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `khoa_cua` | 14 |
| `init_control_door` | 24 |
| `yeu_cau_mo_cua` | 35 |
| `yeu_cau_khoa_cua` | 68 |
| `cap_nhat_cua` | 78 |
| `xu_ly_gateway` | 137 |
| `control_door` | 178 |

### [gateway_serial.cpp](src/gateway_serial.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `tao_phien` | 34 |
| `gui_json` | 38 |
| `gui_hello` | 58 |
| `gui_trang_thai` | 67 |
| `dong_bo_gateway` | 101 |
| `gui_pin_result` | 134 |
| `phan_hoi` | 145 |
| `bao_loi` | 155 |
| `id_hop_le` | 162 |
| `cung_lenh` | 171 |
| `xu_ly_ban_tin` | 176 |
| `xu_ly_json` | 357 |
| `doc_ket_qua` | 360 |
| `task_gateway_serial` | 371 |

### [global.cpp](src/global.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `ten_wifi_ap` | 6 |
| `lay_du_lieu_sieu_am` | 19 |
| `nhan_duoc_lenh_web` | 46 |
| `cap_nhat_trang_thai_cua` | 74 |
| `lay_trang_thai_cua` | 81 |
| `gui_lenh_tu_web` | 108 |
| `nhan_heartbeat_gateway` | 125 |
| `lay_trang_thai_gateway` | 131 |
| `gui_lenh_gateway` | 151 |
| `lay_lenh_gateway` | 162 |
| `tra_ket_qua_gateway` | 172 |
| `lay_ket_qua_gateway` | 178 |
| `ma_thiet_bi` | 192 |
| `tao_ma_su_kien` | 198 |
| `tao_ban_ghi_mo_cua` | 202 |
| `ghi_lich_su_mo_cua` | 211 |
| `doc_lich_su_mo_cua` | 220 |

### [lich_su.cpp](src/lich_su.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `ten_khoa` | 30 |
| `luu` | 33 |
| `hop_le` | 38 |
| `begin` | 47 |
| `trang_thai` | 121 |
| `chuan_bi` | 131 |
| `hoan_tat` | 154 |
| `su_kien_cho_gui` | 175 |
| `xac_nhan` | 190 |

### [main.cpp](src/main.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `setup` | 13 |
| `loop` | 71 |

### [security.cpp](src/security.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `validPin` | 18 |
| `begin` | 28 |
| `configured` | 41 |
| `pinVersion` | 49 |
| `provisionUsb` | 57 |
| `apKey` | 88 |

### [servo.cpp](src/servo.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `init_servo` | 12 |
| `open_door` | 21 |
| `close_door` | 31 |
| `GET_servo_state` | 42 |

### [sieu_am.cpp](src/sieu_am.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `init_sieu_am` | 5 |
| `task_sieu_am` | 14 |
| `door_close` | 66 |

### [webserver.cpp](src/webserver.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `server` | 10 |
| `dashboard` | 12 |
| `redirectDashboard` | 21 |
| `gui_trang_thai` | 26 |
| `nhan_lenh_web` | 94 |
| `init_webserver` | 155 |
| `task_webserver` | 187 |

### [wifi_ap.cpp](src/wifi_ap.cpp)

| Hàm | Dòng bắt đầu |
|---|---:|
| `begin` | 16 |
| `update` | 25 |
| `active` | 65 |
| `showAccessPointUsb` | 76 |
