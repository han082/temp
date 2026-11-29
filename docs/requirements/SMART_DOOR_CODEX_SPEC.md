# SMART DOOR — ĐẶC TẢ TRIỂN KHAI CHO CODEX

> Phiên bản: 2.0 — 2026-11-16  
> Trạng thái: Đặc tả dự kiến, chưa phải xác nhận phần cứng hay rubric chính thức.  
> Mục đích: Dùng làm tài liệu nguồn cho Codex triển khai dự án theo từng giai đoạn, có kiểm thử và hướng dẫn người học.

## Cập nhật điều khiển cửa — 2026-11-17

Yêu cầu mới thay thế timer tự khóa cố định: sau lệnh mở chốt, chờ người dùng mở cửa; nếu không mở trong thời gian chờ (đề xuất 60 giây), chỉ khóa khi cảm biến xác nhận cửa đã khép ổn định. Nếu đã mở, giữ chốt mở cho đến khi khép; quá thời gian cho phép thì cảnh báo thay vì đóng chốt. UNKNOWN không được dùng làm điều kiện khóa; boot phải chờ trạng thái cảm biến, không tự gửi góc khóa khi chưa biết cửa đã khép. Lệnh khóa thủ công cũng phải kiểm tra điều kiện này.

Trạng thái, timer và luồng xử lý hiện tại được mô tả trong [giải thích firmware YoloUNO](../../firmware/yolouno-door/GIAI_THICH_FIRMWARE.md). Khi nội dung cũ về timer hoặc khởi động xung đột, mục cập nhật này được ưu tiên.

## 0. Chỉ dẫn bắt buộc dành cho Codex

Bạn là kỹ sư hỗ trợ phát triển và người hướng dẫn. **Không tự động viết toàn bộ dự án trong một lần.**

1. Trước tiên, đọc tài liệu này, khảo sát repository hiện có và trình bày kiến trúc, các giả định, rủi ro, kế hoạch milestone.
2. Chỉ thực hiện **milestone được người dùng yêu cầu**. Mỗi milestone phải có: mục tiêu, file tạo/sửa, giải thích cách hoạt động, lệnh build/run, checklist test, tiêu chí hoàn thành.
3. Không tự ý thay đổi quyết định đã chốt: **webcam laptop**, **một YoloUNO ESP32-S3**, **AI trên laptop Gateway**, **CoreIOT**, **ESP32 xác thực PIN độc lập**.
4. Nếu thiếu thông tin quan trọng (pinout YoloUNO, board framework, cảm biến, servo, thông số CoreIOT, rubric gốc), hãy hỏi hoặc tạo interface/mock; **không bịa thông số hay tuyên bố đã kiểm chứng**.
5. Ưu tiên code dễ hiểu, phân module, comment vừa đủ, có logging, xử lý lỗi và test. Giải thích kiến thức nền khi cần.
6. Tuyệt đối không hardcode token CoreIOT, PIN, mật khẩu Wi-Fi, secret vào mã nguồn hoặc commit Git. Dùng `.env.example`, `secrets.example.h` và ignore file thật.
7. Không tạo cơ chế mở khóa bỏ qua xác thực để dùng trong hệ thống thật. Demo giả lập phải được đánh dấu rõ và mặc định không điều khiển khóa vật lý.
8. Khi hoàn thành milestone, dừng và chờ xác nhận trước khi tiếp tục.

## 1. Mục tiêu và phạm vi

Xây dựng mô hình **Smart Door — hệ thống kiểm soát ra vào dùng AI + IoT**:

- Nhận diện khuôn mặt từ webcam laptop, AI chạy tại Local IoT Gateway.
- Gateway yêu cầu ESP32 mở cửa sau khi xác thực thành công.
- Chủ nhà giám sát, nhận cảnh báo và yêu cầu mở cửa từ xa qua CoreIOT.
- Khách không có Face ID có thể được chủ nhà phê duyệt (Guest Access).
- PIN được **thiết lập/thay đổi trên Gateway**, đồng bộ xuống ESP32. Khi truy cập Webserver ESP32 phải **đăng nhập bằng PIN đúng**, sau đó mới được vào dashboard và điều khiển mở cửa.
- Khi Gateway hỏng, ESP32 vẫn tự xác thực PIN đã đồng bộ và điều khiển khóa mà không gọi Gateway.
- Ghi nhận sự kiện và đồng bộ khi kết nối phục hồi.

### Ngoài phạm vi phiên bản đầu

- OV2640 / camera ngoài: **không dùng**; dùng webcam laptop.
- AI chạy trực tiếp trên ESP32: không yêu cầu.
- OTA firmware: không chọn T14.
- BLE sensor / ESP-NOW / Tasmota: không tự thêm để lấy điểm.
- Khóa điện thực tế, triển khai an ninh cho nhà ở: chưa phải mục tiêu; sử dụng servo mô phỏng.
- AP dự phòng và quyền Face ID tạm thời: chức năng mở rộng, chưa bắt buộc.

## 2. Phần cứng và công nghệ

| Thành phần | Vai trò | Tình trạng |
|---|---|---|
| 1 × YoloUNO ESP32-S3 | Webserver, xác thực PIN, điều khiển cửa | Đã chọn; cần xác minh pinout |
| Laptop | Gateway, AI, DB, dashboard | Đã chọn |
| Webcam laptop | Thu hình khuôn mặt | Đã chọn |
| Servo | Mô phỏng chốt khóa | Dự kiến; chưa chốt model/pin |
| Cảm biến siêu âm HC-SR04 | Cảm biến cửa đóng/mở | Dự kiến |
| Buzzer và LED | Báo trạng thái/cảnh báo | Dự kiến |
| Router Wi-Fi | Kết nối LAN và Internet | Dự kiến |

**Stack gợi ý, có thể điều chỉnh sau khi khảo sát repo:**

- Gateway: Python 3.11+, FastAPI, OpenCV, mô hình face embedding pretrained (ví dụ InsightFace/ONNX Runtime, **kiểm tra license**), NumPy, SQLite, paho-mqtt, HTML/CSS/JS hoặc frontend đơn giản.
- ESP32: Arduino framework hoặc ESP-IDF, tùy môi trường thực tế; HTTP webserver, NVS/Preferences, GPIO/servo driver.
- CoreIOT: MQTT telemetry/RPC, dashboard template, RuleChain, notification. Kiểm tra API/tài liệu thực tế trước khi code.

## 3. Kiến trúc logic

```text
             Internet
       +-------------------+
       |      CoreIOT      |
       | dashboard / RPC   |
       | rules / alerts    |
       +---------+---------+
                 ^  MQTT (2 chiều)
                 |
       +---------+----------------------+
       |       LAPTOP GATEWAY           |
       | Webcam -> Face AI              |
       | User/PIN admin -> SQLite       |
       | Local dashboard + event log    |
       | CoreIOT bridge + sync          |
       +---------+----------------------+
                 ^  HTTP REST qua Wi-Fi LAN
                 |  (xác thực + bảo vệ kênh)
       +---------+----------------------+
       |      YOLOUNO ESP32-S3          |
       | Local Webserver + PIN login    |
       | PIN verifier trong NVS         |
       | Session + lock controller      |
       | Door sensor + event buffer     |
       +---------+----------------------+
                 |
            Servo / LED / Buzzer
```

**Nguyên tắc:**

- ESP32 là bộ điều khiển cuối cùng của khóa; không thực thi lệnh không được xác thực.
- Gateway là trung tâm AI, quản trị người dùng, quản trị PIN, lưu sự kiện và bridge cloud.
- CoreIOT không trực tiếp điều khiển chân GPIO; RPC phải qua Gateway, được kiểm tra rồi mới chuyển đến ESP32.
- Laptop có thể đồng thời giao tiếp ESP32 trong LAN qua HTTP và CoreIOT trên Internet qua MQTT; không cần hai card Wi-Fi.
- Khi Internet mất nhưng LAN còn, Face ID và PIN vẫn có thể hoạt động cục bộ.
- Khi Gateway offline, PIN cục bộ vẫn hoạt động, nhưng các thao tác AI/cloud phụ thuộc Gateway sẽ không hoạt động.

## 4. Các luồng nghiệp vụ

### 4.1 Face ID — thành viên đã đăng ký

1. Webcam laptop cung cấp frame cho Gateway.
2. Gateway phát hiện khuôn mặt, kiểm tra chất lượng ảnh, tạo embedding.
3. So sánh với embeddings của người đã đăng ký và kiểm tra quyền truy cập.
4. Chỉ xét cấp quyền khi có đúng một khuôn mặt đạt chất lượng, quyền còn hiệu lực, đạt ngưỡng đã hiệu chỉnh và đủ số lần xác nhận; tạo `FACE_ACCESS_GRANTED`. Nhiều khuôn mặt hoặc kết quả không chắc chắn thì từ chối.
5. Gateway gửi lệnh mở cửa có xác thực đến ESP32; ESP32 phản hồi kết quả thực thi.
6. Lưu log và gửi telemetry/sự kiện lên CoreIOT khi kết nối cho phép.
7. Nếu không đạt, ghi `FACE_ACCESS_DENIED`; **không tự mở cửa**. Xác định lượt nhận diện và cooldown; không tính mỗi frame thành một lượt thất bại hoặc gửi lệnh mở liên tục khi một người đứng trước webcam.

**Chú ý:** Nhận diện khuôn mặt đơn thuần dễ bị giả mạo bằng ảnh/video. Với mô hình demo cần ghi rõ hạn chế; không quảng bá là hệ thống khóa an toàn thực tế khi chưa có liveness/2FA.

### 4.2 Enrollment — đăng ký khuôn mặt

- Người quản trị đăng nhập Gateway Dashboard, chọn thêm người dùng.
- Thu nhiều ảnh với góc nhìn/ánh sáng khác nhau, tạo và lưu embeddings.
- Cho phép xem, sửa tên, thu hồi quyền, xóa dữ liệu sinh trắc học.
- Không tự động lưu ảnh người lạ hoặc gửi ảnh lên cloud; phải có chính sách đồng ý, lưu trữ và xóa dữ liệu.

### 4.3 Guest Access — khách chưa đăng ký

1. Gateway nhận diện `UNKNOWN_VISITOR_DETECTED`.
2. Tạo yêu cầu truy cập `GUEST_ACCESS_REQUESTED` khi có thao tác xin vào hoặc logic phù hợp; không spam mỗi frame.
3. Chủ nhà xác minh người đến bằng phương thức phù hợp, sau đó phê duyệt/từ chối trên CoreIOT hoặc Gateway.
4. Gateway xác minh nguồn lệnh, quyền chủ nhà, ID yêu cầu, thời hạn và trạng thái chưa xử lý.
5. Nếu phê duyệt hợp lệ, Gateway gửi **lệnh mở một lần** đến ESP32 và lưu `GUEST_ACCESS_APPROVED` / `DOOR_UNLOCKED_BY_OWNER`.
6. Từ chối hoặc hết hạn thì giữ khóa.

**Chưa chốt:** Cách xem ảnh/video khách trên CoreIOT; không giả định CoreIOT hỗ trợ video/ảnh trực tiếp. Với webcam laptop, camera phải được bố trí hướng về cửa mô hình.

### 4.4 PIN — đăng nhập Webserver ESP32

**Thiết lập/đổi PIN:**

1. Chủ nhà xác thực quyền admin trên Gateway Dashboard.
2. Đặt PIN mới, xác nhận; Gateway gửi cập nhật đến ESP32 bằng kênh đã xác thực và bảo vệ.
3. ESP32 kiểm tra yêu cầu hợp lệ, lưu **bộ kiểm tra PIN** (salt + KDF/verifier phù hợp), phiên bản cấu hình và trạng thái vào NVS.
4. ESP32 trả ACK kèm phiên bản cấu hình. Gateway chỉ báo "đồng bộ thành công" khi đã nhận ACK hợp lệ.
5. Nếu ESP32 trả lỗi xác nhận chưa áp dụng, hiển thị **PIN mới chưa có hiệu lực trên ESP32**. Nếu timeout/mất ACK, hiển thị **chưa xác định trạng thái đồng bộ** vì ESP32 có thể đã lưu PIN mới; Gateway truy vấn lại phiên bản và đối chiếu yêu cầu cập nhật trước khi kết luận. Không tự rollback hoặc báo thành công. Mỗi yêu cầu có `update_id` và `config_version`; retry cùng ID/nội dung phải idempotent, từ chối phiên bản cũ hoặc cùng ID khác nội dung.
6. Đổi PIN làm mất hiệu lực session cũ. Chỉ công nhận cấu hình đã áp dụng sau khi lưu bền vững thành công; nếu mất điện trong lúc cập nhật, khởi động lại phải dùng được một cấu hình hợp lệ và báo đúng phiên bản, không rơi về PIN mặc định.

**Đăng nhập và mở cửa:**

1. Người dùng truy cập ESP32 Webserver qua LAN bằng HTTPS với chứng chỉ được trình duyệt tin cậy hoặc cơ chế bảo vệ kênh tương đương đã thiết kế và kiểm chứng. Phải bảo vệ cả trang login, việc gửi PIN, session và API điều khiển; Wi-Fi LAN hoặc chữ ký lệnh Gateway không tự bảo vệ lưu lượng trình duyệt. Nếu chưa triển khai được, đánh dấu luồng browser là chưa đạt yêu cầu bảo vệ kênh và chỉ thử với dữ liệu giả trong môi trường demo cô lập.
2. Khi chưa đăng nhập, chỉ hiển thị trang login và các endpoint công khai tối thiểu.
3. ESP32 tự xác thực PIN với verifier cục bộ; **không gọi Gateway**.
4. Đúng PIN -> tạo phiên đăng nhập ngắn hạn, cookie/token bảo mật phù hợp; truy cập dashboard.
5. Dashboard cho phép xem trạng thái cửa, nhấn mở khóa; mọi API nhạy cảm (đặc biệt `unlock`) phải kiểm tra session, quyền và chống CSRF nếu dùng cookie.
6. Sai PIN -> từ chối, rate limit/backoff, ghi sự kiện `PIN_LOGIN_FAILED`; không tiết lộ PIN.
7. ESP32 lưu log mở cửa cục bộ và đồng bộ về Gateway khi kết nối trở lại.

**Không được:** chỉ ẩn trang HTML nhưng để `/api/door/unlock` không xác thực; hardcode PIN trong frontend; truyền PIN qua HTTP plaintext trên mạng không tin cậy.

### 4.5 Các tình huống lỗi

| Tình huống | Yêu cầu |
|---|---|
| Gateway hỏng | ESP32 vẫn xác thực PIN đã lưu và mở khóa cục bộ |
| Internet hỏng, LAN còn | Gateway AI và ESP32 Webserver vẫn hoạt động cục bộ |
| Router hỏng | Chỉ truy cập được nếu triển khai AP dự phòng hoặc kết nối thay thế; **chưa bắt buộc** |
| ESP32 reboot | PIN verifier và cấu hình còn trong NVS; session cũ hết hiệu lực; không tự mở khóa; không cho reboot liên tục để bỏ qua giới hạn thử PIN |
| Gateway quay lại | ESP32 đồng bộ sự kiện tồn đọng, tránh ghi trùng |
| ESP32 hỏng/mất điện | Cần cơ chế mở khẩn cấp độc lập; demo không giải quyết bằng phần mềm |
| Sai PIN liên tục | Backoff/rate limit, log và cảnh báo khi kết nối cho phép |
| Gateway gửi lệnh trùng | ESP32 từ chối replay hoặc xử lý idempotent theo command ID |

## 5. Ba dashboard

### 5.1 CoreIOT Dashboard (T11)

- Trạng thái khóa (`LOCKED`/`UNLOCKED`), cửa (`OPEN`/`CLOSED`), Gateway/ESP32 online/offline.
- Thống kê số lượt truy cập thành công, thất bại; sự kiện gần đây.
- Remote unlock dành cho admin, đi qua RPC -> Gateway -> ESP32.
- Yêu cầu Guest Access (nếu nền tảng hỗ trợ cách hiển thị/phê duyệt phù hợp).
- RuleChain (T12): nhiều lần truy cập thất bại, cửa mở quá lâu, thiết bị mất kết nối.
- Notification (T13): gửi cảnh báo theo ngưỡng, cấu hình tùy khả năng CoreIOT thực tế.

### 5.2 ESP32 Local Webserver (T07)

**Chưa đăng nhập:** form PIN, thông báo lỗi chung, không lộ dữ liệu nhạy cảm.

**Đã đăng nhập:**

- Trạng thái khóa, cảm biến cửa, Gateway online/offline.
- Nút mở cửa có xác thực session; đóng/khóa lại theo chính sách điều khiển an toàn.
- Chẩn đoán: Wi-Fi RSSI, uptime, free heap, firmware version, lỗi thiết bị.
- Chế độ bảo trì để test servo, buzzer, LED (nên giới hạn quyền và tránh mở khóa ngoài ý muốn).
- Đăng xuất, tự hết hạn phiên.

**Không đặt trên ESP32:** AI face recognition, database người dùng, quản lý embeddings, lịch sử dài hạn.

### 5.3 Gateway Dashboard (T10; N06 nếu đạt rubric)

Các trang:

1. **Overview:** camera preview, kết quả AI, trạng thái cửa/ESP32/CoreIOT, thống kê.
2. **User Management:** đăng ký/xóa khuôn mặt, quản lý quyền.
3. **Access History:** lịch sử Face ID, PIN, guest, remote unlock; lọc thời gian/kết quả.
4. **AI Management:** model, ngưỡng, thời gian suy luận, kiểm thử mẫu.
5. **System Settings:** kết nối ESP32, CoreIOT, **thiết lập/thay PIN**, trạng thái đồng bộ và lỗi.
6. **Event Management (N06):** phát hiện và ghi nhận sự kiện, mức độ nghiêm trọng, trạng thái xử lý; ví dụ `REPEATED_ACCESS_DENIED` khi vượt ngưỡng trong cửa sổ thời gian.

**Không coi một bảng log thông thường là tự động đáp ứng N06:** cần xác minh yêu cầu rubric.

## 6. Hợp đồng API và dữ liệu (đề xuất, chưa cố định)

### 6.1 Gateway -> ESP32

| Method | Endpoint đề xuất | Ý nghĩa |
|---|---|---|
| `GET` | `/api/v1/device/status` | Trạng thái khóa, cửa, thiết bị |
| `POST` | `/api/v1/door/unlock` | Yêu cầu mở khóa đã xác thực, có `command_id` |
| `PUT` | `/api/v1/security/pin` | Đồng bộ verifier/cấu hình PIN từ Gateway có quyền |
| `GET` | `/api/v1/events?after_id=...` | Lấy sự kiện cục bộ chưa đồng bộ |
| `POST` | `/api/v1/events/ack` | Xác nhận sự kiện đã nhận, có cơ chế tránh mất dữ liệu |

### 6.2 Trình duyệt -> ESP32

| Method | Endpoint đề xuất | Ý nghĩa |
|---|---|---|
| `GET` | `/login` | Trang đăng nhập |
| `POST` | `/api/v1/auth/login` | Xác thực PIN, tạo session |
| `POST` | `/api/v1/auth/logout` | Hủy session |
| `GET` | `/dashboard` | Dashboard cần session |
| `POST` | `/api/v1/door/unlock` | Mở cửa; bắt buộc session hợp lệ hoặc credential thiết bị được cấp quyền |

Cần thiết kế rõ **hai cơ chế xác thực riêng** cho browser session và Gateway service-to-device; không để Gateway dùng PIN của chủ nhà. Nếu cùng endpoint `/unlock`, middleware phải phân biệt và kiểm tra đúng loại credential.

### 6.3 Gateway API nội bộ (gợi ý)

- `GET /api/system/status`
- `GET /api/events`
- `POST /api/users/enroll`
- `DELETE /api/users/{id}`
- `PUT /api/settings/access-pin`
- `POST /api/guest-requests/{id}/approve`
- `POST /api/guest-requests/{id}/deny`

Tất cả endpoint quản trị phải xác thực admin; không đưa chức năng cập nhật PIN ra API công khai.

### 6.4 Event schema tối thiểu

```json
{
  "event_id": "uuid-or-device-sequence",
  "timestamp": "2026-11-16T10:00:00Z",
  "source": "gateway-or-esp32",
  "type": "DOOR_UNLOCKED_BY_PIN",
  "result": "success",
  "device_id": "smart-door-01",
  "actor_id": null,
  "metadata": {}
}
```

Dùng `event_id` để chống trùng khi đồng bộ, kể cả sau reboot: chọn UUID sinh bằng nguồn ngẫu nhiên phù hợp hoặc `device_id + boot_id + sequence` với boot ID không lặp. Không dùng sequence RAM đơn lẻ. Không lưu PIN, session token, access token hoặc embeddings vào log sự kiện.

Buffer ESP32 có dung lượng hữu hạn và chính sách lưu bền vững đã chọn trước khi triển khai. Chỉ xóa sự kiện đã được ACK sau khi Gateway commit DB. Khi đầy, không ghi đè âm thầm: chốt chính sách loại bỏ/ưu tiên, đếm sự kiện bị mất và báo khoảng trống khi đồng bộ lại; giới hạn tần suất ghi flash.

### 6.5 Event types dự kiến

- `FACE_ACCESS_GRANTED`, `FACE_ACCESS_DENIED`
- `UNKNOWN_VISITOR_DETECTED`, `GUEST_ACCESS_REQUESTED`
- `GUEST_ACCESS_APPROVED`, `GUEST_ACCESS_DENIED`
- `PIN_LOGIN_FAILED`, `PIN_LOGIN_SUCCEEDED`
- `DOOR_UNLOCKED_BY_PIN`, `DOOR_UNLOCKED_BY_OWNER`
- `DOOR_HELD_OPEN`, `GATEWAY_DISCONNECTED`
- `REPEATED_ACCESS_DENIED`, `PIN_SYNC_SUCCEEDED`, `PIN_SYNC_FAILED`

## 7. Bảo mật, quyền riêng tư, độ tin cậy

**Bắt buộc trong thiết kế:**

- PIN ngẫu nhiên đủ dài (khuyến nghị từ 8 chữ số cho demo), không mã mặc định dùng chung; rate limit và lockout/backoff.
- PIN verifier có salt và KDF phù hợp; không lưu PIN plaintext trong NVS, SQLite hoặc Git.
- ESP32 phải có cách khởi tạo PIN/ghép cặp thiết bị lần đầu **an toàn**; không mặc định mở khóa khi chưa cấu hình.
- Bảo vệ kênh cập nhật PIN và điều khiển khóa bằng TLS hoặc cơ chế tương đương phù hợp; nếu chưa làm được, ghi rõ giới hạn demo, không dùng trên cửa thật.
- Tách quyền admin Gateway, người đăng nhập PIN Webserver và tài khoản dịch vụ Gateway->ESP32.
- Browser session có timeout, logout, cookie an toàn khi HTTPS; chống CSRF nếu dùng cookie.
- Chống brute force, replay, lệnh mở khóa trùng; có timeout và ACK. Session không sống qua reboot. Thiết kế backoff qua reboot mà không ghi NVS mỗi lần thử sai: lưu trạng thái giới hạn theo chính sách có kiểm soát và áp dụng thời gian chờ bảo thủ khi khởi động nếu chưa có thời gian tin cậy.
- Phân biệt quyết định truy cập (`GRANTED`/`DENIED`) với kết quả lệnh (`ACCEPTED`/`EXECUTED`/`FAILED`/`UNKNOWN`). Timeout sau khi gửi có thể là `UNKNOWN`; tra cứu command ID/trạng thái trước khi retry cùng ID, không tạo lệnh mới tùy tiện. `EXECUTED` chỉ xác nhận thao tác điều khiển, không chứng minh chốt cơ khí đã di chuyển.
- Chốt thời hạn lệnh, phạm vi và thời gian lưu chống trùng qua reboot. Sau reboot không phát lại lệnh mở cũ; khi chưa xác định độ mới của lệnh thì từ chối mở. Không đưa lệnh unlock vào hàng đợi đồng bộ sự kiện offline.
- Không tự mở cửa khi mất kết nối, lỗi AI hoặc nhận diện không chắc chắn.
- Thu thập embeddings có sự đồng ý; chỉ lưu dữ liệu cần thiết; cho phép xóa.
- Không ghi ảnh khách lạ vô hạn; có retention policy.
- Với sản phẩm thật: liveness, phương án mở cơ/thoát hiểm và yêu cầu an toàn điện là bắt buộc phải đánh giá riêng.

## 8. Cơ sở dữ liệu Gateway (gợi ý)

- `users`: `id`, `display_name`, `role`, `active`, `created_at`.
- `face_embeddings`: `id`, `user_id`, `model_version`, `embedding_blob`, `created_at`.
- `access_events`: `event_id`, `source`, `type`, `result`, `timestamp`, `device_id`, `actor_id`, `metadata_json`.
- `guest_requests`: `id`, `created_at`, `expires_at`, `status`, `approved_by`, `resolved_at`.
- `devices`: `id`, `last_seen`, `status`, `firmware_version`.
- `pin_sync`: `device_id`, `config_version`, `sync_status`, `last_attempt`, `last_ack`.

Không lưu PIN plaintext. Quyết định cách lưu verifier/cập nhật PIN phải tính đến rủi ro khi chuyển verifier qua mạng và quyền của thiết bị.

## 9. Mục tiêu rubric đã trao đổi (CẦN ĐỐI CHIẾU BẢN GỐC)

| Mã | Mục tiêu | Điểm dự kiến |
|---|---|---:|
| T07 | Tự xây dựng Webserver trên ESP32 | 1 |
| T08 | Local IoT Gateway | 1 |
| T09 | AI trên Local Gateway | 1 |
| T10 | Gateway dashboard | 1 |
| T11 | CoreIOT template dashboard | 1 |
| T12 | CoreIOT RuleChain | 1 |
| T13 | Notification theo ngưỡng | 0.5 |
| T15 | Đồng bộ CoreIOT Gateway với Local Gateway | 2 |
| **Tổng lựa chọn** | **8.5; phần công nghệ giới hạn 8** | |

Nâng cao dự kiến: **N06 — Custom dashboard phát hiện và ghi nhận sự kiện (+1)**. Phần báo cáo tối đa 2; tổng toàn bài tối đa 10 theo trao đổi trước.

**Chưa được xác nhận:** Điều kiện cụ thể của T15; có được chấm đồng thời T08/T15 không; T10/N06 có được tính riêng không; yêu cầu tích hợp nhiều thiết bị trong khi nhóm chỉ có 1 YoloUNO + laptop. Không tuyên bố chắc chắn đạt điểm khi chưa đối chiếu rubric và hỏi giảng viên.

## 10. Kế hoạch triển khai theo milestone

### M0 — Khảo sát & khởi tạo repository

- Xác minh board YoloUNO, pinout, toolchain, framework, thiết bị ngoại vi thực tế.
- Chốt thư mục `firmware/`, `gateway/`, `docs/`, `tests/`.
- README setup, `.gitignore`, cấu hình mẫu, sơ đồ kiến trúc.
- Mock servo/cảm biến nếu chưa có thiết bị.
- **Done khi:** chạy được skeleton Gateway, build được skeleton firmware và có test plan.

### M1 — ESP32 phần cứng + Webserver cơ bản

- Servo mô phỏng, HC-SR04, LED/buzzer theo phần cứng thực tế.
- API trạng thái, logic khóa an toàn, timeout, log serial.
- Webserver local với trang trạng thái; chưa cho mở khóa không xác thực.
- **Done khi:** build/flash, đọc trạng thái đúng và điều khiển khóa qua luồng test có kiểm soát.

### M2 — Kênh thiết bị + PIN Authentication + Fallback

- Triển khai trước phần giao tiếp tối thiểu: ghép cặp, xác thực dịch vụ Gateway–ESP32 và bảo vệ kênh; chốt cách bảo vệ browser–ESP32, kiểm chứng trên board và trình duyệt thực tế.
- Gateway có API quản trị được bảo vệ và công cụ/giao diện tối thiểu để đặt PIN, gửi cập nhật, tra cứu phiên bản và hiển thị trạng thái sync; chưa cần dashboard đầy đủ của M5.
- NVS verifier, cập nhật bền vững, login, session, logout, rate limit/backoff qua reboot.
- Dashboard ESP32 sau login và API unlock được bảo vệ.
- Kiểm tra Gateway tắt, ESP32 reboot, PIN sai nhiều lần và reboot giữa các lần thử, đổi PIN, mất điện lúc cập nhật, lỗi xác nhận chưa áp dụng và mất ACK sau khi đã áp dụng.
- **Done khi:** PIN đúng mới vào dashboard và mở cửa; Gateway offline vẫn hoạt động; session cũ hết hiệu lực sau đổi PIN/reboot; bảo vệ kênh đã kiểm chứng; trạng thái sync phản ánh đúng cả trường hợp mất ACK.

### M3 — Hoàn thiện giao tiếp Gateway ↔ ESP32

- Mở rộng client và kênh đã có từ M2: trạng thái thiết bị, command ID, thời hạn, ACK, tra cứu kết quả và retry có giới hạn.
- Hoàn thiện chống replay/lệnh trùng qua reboot; log và event sync tối thiểu, event ID không trùng qua reboot, buffer hữu hạn và ACK sau commit DB.
- **Done khi:** Gateway điều khiển khóa và đọc trạng thái; xử lý timeout/lệnh trùng.

### M4 — AI Face ID

- Webcam laptop -> detect -> embedding -> compare.
- Enrollment, quyền truy cập, threshold calibration, kiểm thử nhiều điều kiện ánh sáng.
- Gửi lệnh mở khóa sau khi xác thực; không mở khi không chắc chắn.
- **Done khi:** nhận diện người đã đăng ký, từ chối người lạ, ghi log, đo latency/false accepts.

### M5 — Gateway Dashboard & SQLite

- Overview, users, access history, AI settings, system settings.
- Hoàn thiện giao diện quản lý PIN trên API admin đã có từ M2; hiển thị rõ đang chờ, đã xác nhận, thất bại chưa áp dụng và chưa xác định cần đối soát.
- **Done khi:** các trang thao tác thật, không dùng dữ liệu giả ngoài demo mode.

### M6 — CoreIOT

- MQTT telemetry, nhận RPC, xác minh quyền/nguồn, RuleChain, notification, dashboard.
- Guest request / remote unlock nếu CoreIOT hỗ trợ và có cách xác minh khách.
- **Done khi:** trình diễn được trạng thái, remote unlock, cảnh báo và log.

### M7 — N06 + T15 + phục hồi lỗi

- Phát hiện và ghi sự kiện tùy chỉnh (ví dụ repeated denied trong 60 giây).
- Đồng bộ event ESP32->Gateway, chống trùng, khôi phục sau offline.
- **Chỉ triển khai T15 sau khi xác minh chính xác yêu cầu CoreIOT Gateway Sync**.
- **Done khi:** có kịch bản kiểm thử, minh chứng và tài liệu đối chiếu rubric.

### M8 — Kiểm thử tích hợp & báo cáo

- Test: thành viên, người lạ, nhiều khuôn mặt, cooldown, khách, PIN đúng/sai, Gateway hỏng, mất Internet, reboot ESP32, mất điện lúc cập nhật PIN, sync lỗi/mất ACK, session hết hiệu lực, backoff qua reboot, lệnh trùng/hết hạn, event sync qua reboot và buffer đầy.
- Ghi kết quả thực nghiệm, ảnh chụp dashboard, sơ đồ phần cứng, giới hạn an ninh.
- **Done khi:** demo end-to-end có thể lặp lại và báo cáo trung thực.

## 11. Tiêu chuẩn hoàn thành cho mọi milestone

Codex phải cung cấp:

1. **Tóm tắt thay đổi** và lý do thiết kế.
2. **Danh sách file** tạo/sửa.
3. **Lệnh setup/build/run/flash** chính xác theo môi trường thực tế.
4. **Cách kiểm thử** từng tính năng, bao gồm lỗi và kết quả kỳ vọng.
5. **Giải thích code quan trọng** để sinh viên hiểu, không chỉ copy-paste.
6. **Giới hạn/chưa làm** và việc cần người dùng xác nhận.
7. **Không tự chuyển milestone tiếp theo.**

## 12. Prompt khởi động gợi ý cho Codex

```text
Hãy đọc toàn bộ SMART_DOOR_CODEX_SPEC.md. Đây là đặc tả nguồn của dự án Smart Door IoT.
Trước mắt CHỈ làm M0: khảo sát repository, xác định các thông tin còn thiếu,
đề xuất cấu trúc thư mục, kế hoạch triển khai và tạo skeleton tối thiểu nếu đủ dữ liệu.
Không tự làm M1-M8. Không tự thêm OV2640 hoặc đổi webcam laptop.
Đặc biệt phải giữ yêu cầu PIN được đặt trên Gateway nhưng ESP32 xác thực độc lập
khi Gateway offline. Giải thích từng quyết định, cung cấp checklist kiểm thử
và dừng chờ tôi xác nhận trước khi sang milestone tiếp theo.
```

## 13. Ghi chú phiên bản 2.0

- Bổ sung PIN độc lập trên ESP32, Guest Access và phân quyền ba dashboard so với spec cũ trong repository.
- Đưa kênh thiết bị và API quản trị PIN tối thiểu vào M2 để loại bỏ phụ thuộc vào M3/M5.
- Làm rõ mất ACK khi đổi PIN, bảo vệ kênh trình duyệt, session/backoff và đồng bộ sự kiện qua reboot.
- Giữ phân biệt quyết định truy cập với kết quả thực thi, từ chối nhiều khuôn mặt và cooldown nhận diện.
- Đây là đặc tả mục tiêu, không phải xác nhận các tính năng đã có trong mã nguồn hoặc phần cứng đã được kiểm chứng.

### Cập nhật phần cứng từ người dùng

PlatformIO + Arduino; SG90 signal D2/GPIO5; HC-SR04 Trigger D3/GPIO6, Echo D4/GPIO7. HC-SR04 thay cảm biến reed dự kiến. Trạng thái cửa suy luận từ khoảng cách với ngưỡng hiệu chỉnh và hysteresis; phép đo lỗi hoặc dữ liệu quá cũ phải là UNKNOWN. Firmware đã build, chưa flash/kiểm chứng board.
