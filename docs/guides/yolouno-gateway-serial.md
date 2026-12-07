# Gateway ↔ YoloUNO qua USB Serial

Giao thức phiên bản 1. Đã có nhận lệnh, phản hồi, trạng thái, cập nhật PIN, nhật ký flash và gửi bù bằng ACK. Ứng dụng Gateway chính đã có adapter Serial, xem [README Gateway](../../gateway/README.md).

## File nào làm gì?

| File trong src | Trách nhiệm |
|---|---|
| `main.cpp` | Khởi tạo driver, bảo mật, nhật ký rồi tạo toàn bộ task |
| `gateway_serial.cpp/.h` | Task duy nhất đọc USB Serial; giao thức, heartbeat, trạng thái, gửi sự kiện và nhận ACK |
| `lich_su.cpp/.h` | Lưu 32 bản ghi mới nhất trong NVS, khôi phục khi boot và theo dõi dải bị ghi đè trước ACK |
| `global.cpp/.h` | Kiểu dữ liệu chung, hộp thư lệnh/kết quả, bản sao trạng thái và 5 dòng lịch sử cho web |
| `control_door.cpp` | Kiểm tra cửa, ghi ý định mở, gọi servo, ghi kết quả và xử lý ba chu trình cửa |
| `security.cpp/.h` | Lưu khóa Wi-Fi suy ra từ PIN, phiên bản PIN; không lưu PIN thuần |

Không có task mới cho lưu trữ. NVS dùng mutex FreeRTOS; không ghi flash trong critical section. Ghi flash có thể làm task điều khiển chậm một lượt; cảm biến được kiểm tra lại sau bước ghi ý định, trước khi mở servo. Cần đo độ trễ và stack thực tế khi có board.

## Kết nối và nhận phiên

115200 baud; mỗi bản tin một dòng JSON kết thúc LF hoặc CRLF, tối đa 511 byte đầu vào. Khoảng nghỉ giữa ký tự không quá 2 giây. Dòng quá dài/hết hạn bị bỏ đến newline, không diễn giải nội dung thành m/k/p.

1. Gateway gửi `{"type":"heartbeat"}` khoảng 3 giây một lần. Có thể thêm `unix_time` theo giây UTC để đặt giờ board.
2. Board trả heartbeat_ack kèm `device_id` và `session`; Gateway giữ session đó.
3. `{"type":"hello"}` lấy phiên bản giao thức, session và `last_command_seq`. `{"type":"get_status"}` lấy trạng thái ngay.
4. Khi online, board gửi status mỗi giây và sau heartbeat/kết quả lệnh/ACK.

Chưa nhận heartbeat → WAITING; heartbeat trong 10 giây → ONLINE; quá 10 giây → OFFLINE. USB có nguồn không đồng nghĩa Gateway đang chạy. Lệnh Gateway chỉ được nhận khi ONLINE. Điều khiển qua web local vẫn hoạt động khi Gateway OFFLINE và nhật ký đầy.

Session đổi khi boot hoặc khi heartbeat quay lại sau khi đã OFFLINE. Số thứ tự lệnh vẫn tăng trong cả lần chạy của board, kể cả khi session đổi. Sau reconnect, lấy session mới và last_command_seq rồi gửi yêu cầu mới. Không tự gửi lại lệnh mở tồn từ trước. Chỉ retry nguyên yêu cầu khi cần lấy kết quả và phiên vẫn hợp lệ.

## Mở/khóa và đổi PIN

Thay SESSION_HIEN_TAI bằng chuỗi thật từ board. `seq` là số nguyên 1..4294967295, tăng cho mỗi yêu cầu mới; dùng chung cho điều khiển cửa và đổi PIN. `id` là 1–32 ký tự ASCII chữ/số/`-`/`_`, duy nhất cho mỗi thao tác.

```json
{"type":"command","session":"SESSION_HIEN_TAI","seq":1,"id":"open-001","action":"OPEN","method":"GATEWAY"}
{"type":"command","session":"SESSION_HIEN_TAI","seq":2,"id":"close-001","action":"CLOSE"}
{"type":"command","session":"SESSION_HIEN_TAI","seq":3,"id":"face-001","action":"OPEN","method":"FACEID","actor":"Nguyen Van An"}
```

method mặc định GATEWAY; chấp nhận GATEWAY/COREIOT/FACEID. FACEID cần tên khác rỗng, tối đa 63 byte UTF-8. Các phương thức còn lại ghi đối tượng `unknow`. CoreIOT/FaceID được thực hiện ở Gateway; board chỉ nhận kết quả/lệnh.

```json
{"type":"command_result","device_id":"...","session":"...","id":"open-001","ok":true,"code":"EXECUTED","door_state":"CHO_MO"}
```

EXECUTED nghĩa là driver đã nhận lệnh servo, chưa có cảm biến xác nhận chốt cơ khí. ALREADY_IN_STATE không quay lại servo, không ghi lịch sử mới, không đặt lại timer 60 giây. API web trả REQUESTED/202 chỉ là tiếp nhận yêu cầu; quan sát trạng thái chốt để xác nhận.

Mã từ chối chính: DOOR_NOT_CLOSED, SENSOR_ERROR, STARTING, DEVICE_ERROR, CONFLICT, EXPIRED, STORAGE_ERROR. EXPIRED là lệnh nằm trong hộp thư từ 2 giây mà chưa được controller xử lý.

Mã giao thức: SESSION_REQUIRED, GATEWAY_OFFLINE, INVALID_SEQ, STALE_SEQ, INVALID_JSON, INVALID_COMMAND, INVALID_METHOD, INVALID_ACTOR, INVALID_FRAME, FRAME_TOO_LONG_OR_TIMEOUT, ID_CONFLICT. BUSY là đang xử lý lệnh khác; PENDING là cùng yêu cầu vẫn đang xử lý, tiếp tục đợi kết quả cuối.

Board giữ 8 kết quả điều khiển cửa gần nhất trong RAM. Retry cùng ID, seq và nội dung trả lại kết quả cũ. Khi kết quả bị đẩy khỏi bộ nhớ, seq cũ bị từ chối STALE_SEQ, không thực thi lại. Sau reboot, session cũ bị từ chối. Kết quả retry mô tả trạng thái lúc xử lý cũ, không phải trạng thái hiện tại. Một lệnh đã có kết quả từ chối cần ID và seq mới nếu muốn thử lại sau khi sửa điều kiện.

Đổi PIN từ Gateway:

```json
{"type":"set_pin","session":"SESSION_HIEN_TAI","seq":4,"id":"pin-001","pin":"PIN_MOI_8_DEN_32_CHU_SO"}
```

Board trả pin_result với PIN_SAVED/PIN_REJECTED và pin_version, không trả PIN. Ví dụ trên là placeholder, không phải PIN hợp lệ. Dùng ID mới cho mỗi lần đổi; retry cùng ID/seq trả kết quả lần đó, không đổi PIN lần nữa. Lưu thất bại giữ cấu hình PIN cũ. PIN thành công làm AP đổi mật khẩu và ngắt client để kết nối lại. Không in PIN vào log, argv hoặc file. USB là đường tin cậy vật lý trong thiết kế này; chưa có cơ chế xác thực riêng cho máy đang cắm USB.

## Nhật ký và ACK

Firmware ghi mỗi lượt mở chốt mới và mỗi lần khóa do lệnh thủ công hoặc do chu trình tự khóa.

1. Lưu ý định vào một blob NVS nguyên tử. Nếu không lưu được, board chặn mở mới và vẫn cho phép khóa khi cửa đã khép.
2. Kiểm tra cửa lại; gọi servo nếu còn hợp lệ.
3. Cập nhật kết quả EXECUTED hoặc FAILED vào cùng bản ghi. Chỉ lượt driver mở thành công mới vào 5 dòng lịch sử web.

Nếu mất điện giữa hai lần ghi, kết quả sau reboot là UNKNOWN. Nếu driver thực thi lệnh Serial nhưng việc ghi nhật ký chưa được xác nhận, board trả EXECUTED_LOG_UNCERTAIN với ok=true. Bản ghi ý định đã lưu sẽ được giữ ở trạng thái UNKNOWN nếu chưa lưu được kết quả. Nhật ký ghi thao tác điều khiển chốt.

Mỗi sự kiện có ID gồm MAC thiết bị, mã nhật ký lưu NVS và số thứ tự. ID giữ nguyên qua reboot; xóa toàn bộ NVS có chủ ý tạo nhật ký mới để tránh trùng ID cũ. Dữ liệu hỏng không tự bị xóa/format bởi module. Cập nhật firmware giữ NVS thì giữ lịch sử, trừ khi người dùng chủ động erase flash hoặc đổi định dạng lưu trữ.

Khi ONLINE, board gửi sự kiện cũ nhất chưa ACK:

```json
{"type":"access_event","device_id":"...","session":"...","event_id":"...","action":"CLOSE","timestamp_ms":null,"uptime_ms":12000,"method":"PIN","actor":"unknow","outcome":"EXECUTED"}
```

`action` là `OPEN` cho lượt mở và `CLOSE` cho lượt khóa. `method` phân biệt khóa từ web YoloUNO (`PIN`), Gateway (`GATEWAY`), tự khóa khi cửa khép (`AUTO_CLOSED`) và tự khóa khi hết 60 giây chờ người dùng kéo cửa (`AUTO_TIMEOUT`). Gateway đọc bản tin cũ thiếu `action` như `OPEN` và chấp nhận phương thức cũ `AUTO_OPEN` cho các bản ghi mở còn chờ đồng bộ. Nhật ký lượt cửa bắt đầu sau khi firmware đặt chốt về vị trí khởi tạo. Bấm lại khi chốt đã ở trạng thái yêu cầu không tạo thêm sự kiện.

Gateway ghi vào database với event_id duy nhất và **commit trước**, rồi mới trả:

```json
{"type":"event_ack","event_id":"ID_VUA_LUU"}
```

Board chỉ nhận ACK đúng bản ghi đang gửi và theo thứ tự. ACK được lưu NVS thành công mới chuyển sang bản ghi kế tiếp, trả event_ack_result/ACKED. ACK sai hoặc trễ sau khi đã hoàn tất trả NOT_IN_FLIGHT; không được dùng nó để xóa bản ghi khác. Ghi ACK thất bại trả STORAGE_ERROR, vẫn giữ bản ghi để thử lại. Mất ACK → board gửi lại cùng ID sau khoảng 2 giây. Gateway phải chống trùng bằng ID, kể cả sau khi Gateway/board reboot.

Board giữ 32 sự kiện gần nhất, gồm cả UNKNOWN/FAILED. Khi vòng lưu trữ đầy, sự kiện mới ghi đè vị trí cũ nhất; cửa vẫn hoạt động khi Gateway vắng hoặc chưa ACK. Nếu flash lỗi, lần mở mới vẫn bị từ chối và board vẫn cho khóa khi cửa đã khép. Web YoloUNO dùng tối đa 5 lượt mở thành công gần nhất còn lưu.

Nếu đã ghi đè bản chưa ACK, board gửi `event_gap` với `first_event_id` và `last_event_id` (tính cả hai đầu) trước khi gửi các sự kiện còn giữ. Gateway đối chiếu dải ID với SQLite, lưu dải đã ghi đè rồi mới trả `event_gap_ack` với hai ID đó. Board lưu con trỏ khi nhận ACK khớp. Gateway tính số thực sự thiếu từ các ID vắng mặt trong SQLite, vì ACK có thể mất sau khi Gateway đã lưu sự kiện. Gói báo thiếu lặp lại được lưu một lần cho mỗi dải, kể cả khi dải mở rộng sau khi board khởi động lại.

Khi nâng cấp, chạy Gateway mới trước khi nạp firmware mới để Gateway nhận được bản tin `event_gap`. Firmware cũ có thể không đọc được vòng đã ghi đè các bản chưa ACK.

Chưa có giờ đúng thì timestamp_ms=null. Uptime là thời gian trong lần boot xảy ra sự kiện, không phải giờ thực và không được cộng vào giờ của phiên gửi bù. Đồng bộ giờ sau đó không tự sửa giờ các sự kiện cũ.

Status và API web có `storage.ready/error/full/pending/capacity/dropped_pending`. `pending` là số sự kiện còn giữ đang chờ ACK. `dropped_pending` là số sự kiện đã ghi đè trong dải chưa được Gateway xác nhận. `device.history_missing` trên API Gateway là số sự kiện thực sự thiếu mà Gateway đã xác định. Status còn có trạng thái cửa/chốt, cảm biến, cảnh báo cửa mở lâu, RAM, uptime, AP, pin_version và last_command_seq. Không gửi khóa Wi-Fi/PIN. Các dòng Serial không phải JSON là log chẩn đoán; Gateway cần bỏ qua.

## Test một lượt khi có mạch

Nạp bằng PlatformIO, đóng Serial Monitor rồi chạy Gateway bằng `.\scripts\start.cmd`. Dùng dashboard Gateway và web YoloUNO để thực hiện các kịch bản dưới đây.

| Bài thử | Kết quả cần thấy |
|---|---|
| PIN lần đầu, reboot | AP giữ PIN; dashboard vào trực tiếp |
| Chỉ cấp nguồn, không chạy Gateway | Web mở/khóa bằng PIN hoạt động cả khi nhật ký đầy |
| Ba chu trình cửa như trước | Khóa theo cảm biến, không khóa khi cửa còn mở |
| Mở cửa từ Gateway hoặc dùng FaceID | Servo mở, metadata đúng; mở khi đang mở không thêm lịch sử/timer |
| Thử khóa khi mục tiêu ở 10–30 cm | Nút khóa bị vô hiệu và servo giữ nguyên |
| Web YoloUNO bấm Mở cửa rồi Khóa cửa khi cửa vẫn khép | Thêm đúng một sự kiện `CLOSE` và `method:"PIN"`. Lịch sử Gateway hiển thị **Khóa** |
| Tự khóa khi khép cửa hoặc khi hết hạn chờ kéo cửa | Một sự kiện `CLOSE` theo phương thức `AUTO_CLOSED` hoặc `AUTO_TIMEOUT`. Sự kiện gửi bù nếu Gateway đang ngắt |
| Ngắt Gateway, mở bằng web rồi reboot | Lịch sử còn; chưa có ACK nên sự kiện còn |
| Chạy lại Gateway | Sự kiện gửi bù; database không thêm trùng event_id |
| Tắt Gateway hơn 10 giây rồi bật lại | OFFLINE → ONLINE, session đổi, lệnh phiên cũ bị từ chối |
| Đổi PIN trong Cài đặt Gateway | AP đổi mật khẩu, điện thoại cần kết nối lại; không log PIN |
| Mất Echo, mục tiêu khép chưa đủ 1 giây | Không khóa/mở theo dữ liệu lỗi; hiển thị lỗi |
| Mất điện sát lúc mở | Bản ghi còn; nếu chưa chốt kết quả thì UNKNOWN |
| Tắt Gateway, thực hiện 20 lượt mở–khóa rồi reboot | Cửa vẫn mở/khóa được. Khi bật lại Gateway, gửi bù 32 sự kiện mới nhất và báo phần thực sự thiếu. Mất ACK hoặc gửi lại dải không làm tăng số thiếu sai hay tạo bản ghi trùng |

Thử lỗi flash, cắt điện và đầy nhật ký trên mô hình thử, không dùng như khóa cửa đang phục vụ thực tế. Cần quan sát độ trễ NVS, servo/radio/nguồn, captive portal trên điện thoại và stack FreeRTOS. Phần cứng không có cảm biến chốt riêng hoặc còi đã được khai báo: cảnh báo hiện là trạng thái trên web/Gateway.
