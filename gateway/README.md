# Gateway Smart Door

FastAPI chạy trên laptop, dashboard tại http://127.0.0.1:8000. Đóng Serial Monitor trước khi chạy Gateway để Gateway dùng được cổng Serial.

## Chức năng hiện có

- Adapter USB Serial cho firmware YoloUNO: heartbeat/đồng bộ giờ, session, seq, trạng thái cửa và nhật ký mở/khóa chốt.
- Gửi lệnh mở/khóa, chờ command_result; không tự gửi lại lệnh mở sau timeout, mất kết nối hoặc khởi động lại.
- Nhật ký lệnh SQLite giữ kết quả/UNKNOWN theo command_id. Retry cùng ID trả kết quả đã lưu; đổi nội dung cùng ID bị từ chối.
- Nhận access_event, kiểm tra dữ liệu, lưu sự kiện và outbox trong cùng transaction rồi mới ACK. Gửi bù/trùng cùng ID không tạo bản ghi thứ hai. Trùng ID khác nội dung hoặc lỗi DB thì không ACK.
- Khi board mất kết nối hoặc dữ liệu hết hạn, dashboard hiển thị trạng thái không xác định và vô hiệu nút điều khiển.

- Đổi PIN trên dashboard, hiện phiên bản board và kết quả lần cập nhật gần nhất.
- Webcam laptop, đăng ký khuôn mặt, quản lý quyền, thử nhận diện và tự mở khi webcam sẵn sàng.
- Lọc lịch sử theo thời gian và kết quả.
- CoreIOT MQTT TLS, telemetry, RPC và outbox gửi bù. Xem [cấu hình CoreIOT](../docs/planning/coreiot/README.md).
- Cập nhật firmware YoloUNO từ dashboard Gateway hoặc gói OTA được gán trên CoreIOT. Xem [các bước cập nhật](../docs/guides/firmware-ota.md).

## Chạy

Từ thư mục gốc project:

```powershell
.\scripts\setup.ps1
.\scripts\start.cmd
```

Mở dashboard. Lần đầu nhập PIN 8–32 chữ số và xác nhận. Có thể dùng đúng mã Wi-Fi hiện tại của ESP32. Những lần sau đăng nhập bằng PIN đã đặt. Gateway lưu mã kiểm tra có salt trong SQLite. Phiên trình duyệt dùng cookie HttpOnly và hết hạn sau 4 giờ hoặc khi Gateway khởi động lại. SMART_DOOR_API_TOKEN chỉ còn dùng nếu có công cụ gọi API trực tiếp.

Để chọn cổng USB, sửa `gateway/.env` rồi khởi động lại Gateway:

```dotenv
SMART_DOOR_SERIAL_PORT=
```

Khi để trống COM, Gateway tìm cổng USB Serial của ESP32-S3 theo mã USB `303A:1001`. Nếu có đúng một cổng phù hợp, Gateway mở cổng và kiểm tra giao thức YoloUNO. Nếu chưa thấy mạch, Gateway tiếp tục dò khoảng mỗi giây. Nếu có nhiều cổng phù hợp hoặc đang dùng bộ chuyển USB–UART, điền cổng cụ thể, ví dụ `SMART_DOOR_SERIAL_PORT=COM11`.

Chỉ cho điều khiển khi có hello giao thức 1, heartbeat_ack còn mới và status cùng phiên còn mới. Gateway không giữ lệnh mở chờ board kết nối lại. Heartbeat gửi mỗi 3 giây. Status quá 5 giây hoặc heartbeat quá 10 giây bị coi offline. Thời gian chờ kết quả lệnh mặc định 5 giây. Lệnh chưa gửi mà hết hạn thì bỏ.

## Khi mất kết nối CoreIOT

Giữ cửa sổ `start.cmd` mở và giữ laptop có Internet trong lúc demo. Gateway dùng USB để đọc YoloUNO và dùng Internet để kết nối CoreIOT. Nếu laptop chỉ có một đường Wi-Fi, dùng điện thoại kết nối AP `SmartDoor-…` để mở web trên board và giữ laptop ở mạng có Internet.

Nếu thẻ **YoloUNO** vẫn báo đã kết nối nhưng thẻ **CoreIOT** báo mất kết nối, xem các dòng MQTT trong cửa sổ Gateway hoặc tệp `gateway/data/coreiot.log`. Tệp lưu thời điểm kết nối, thời lượng của phiên bị ngắt và lỗi socket nếu thư viện MQTT báo lỗi. Gateway tự kết nối lại và gửi bù các sự kiện còn trong SQLite.

## Các file

| File | Vai trò |
|---|---|
| app/main.py | Khởi tạo FastAPI, Serial, FaceID, CoreIOT và dashboard |
| app/config.py | Đọc cổng COM, token và đường dẫn DB |
| app/door/serial_client.py | Một thread đọc/ghi Serial; gửi lệnh, nhận kết quả, trạng thái và ACK |
| app/door/protocol.py | Ghép dòng có giới hạn và kiểm tra dữ liệu giao thức |
| app/db/store.py | SQLite sự kiện/outbox và kết quả lệnh bền vững |
| app/api/routes.py | API hỗ trợ phiên trình duyệt và Bearer cho công cụ |
| app/access.py | Gửi lệnh mở có hạn và ghi kết quả |
| app/face/service.py | Webcam, YuNet/SFace, đăng ký và quyết định FaceID |
| app/coreiot/service.py | MQTT TLS, telemetry, RPC và outbox |
| app/web/ | Dashboard Gateway |

Firmware xử lý servo, xác nhận cửa khép và timer 60 giây. API vẫn nhận trường cũ `duration_ms` để tương thích với chương trình đã gọi API. `EXECUTED` xác nhận driver đã nhận lệnh.

API chính: GET /api/status, GET /api/events, POST /api/door/command và GET /api/door/commands/{command_id}; dùng cookie đăng nhập Gateway hoặc Bearer token cho công cụ. API mở/khóa nhận action UNLOCK/LOCK, UUID command_id và expires_at UTC trong vòng 60 giây. Adapter đổi UUID sang 32 ký tự hex và đổi thao tác thành OPEN/CLOSE đúng firmware. Khi UNKNOWN, dùng endpoint tra cứu và trạng thái/lịch sử để kiểm tra; không tự tạo ID mới rồi gửi mở lại.

Sự kiện chưa đồng bộ giờ có timestamp=null, không dùng giờ nhận làm giờ mở. received_at chỉ là giờ Gateway nhận. Outbox chỉ giữ dữ liệu để đồng bộ, không chứa lệnh unlock sẽ thực thi sau reconnect. Giữ file SQLite khi restart để bảo toàn chống trùng; xóa DB sẽ làm mất lịch sử/kết quả đã biết. Cần backup theo nhu cầu bài demo.

## Đổi PIN

Kết nối chế độ serial, đăng nhập bằng PIN rồi mở Cài đặt. Xác nhận PIN Wi-Fi mới hai lần. Gateway sinh ID và lưu kết quả tạm UNKNOWN trước khi gửi. ACK PIN_SAVED hợp lệ mới xác nhận đã lưu. Khi ESP32 xác nhận đã lưu, Gateway cũng đổi PIN đăng nhập và kết thúc các phiên cũ. SQLite chỉ lưu mã kiểm tra và thông tin kết quả.

Nếu mất ACK, Gateway tiếp tục dùng PIN đăng nhập cũ và dashboard hiển thị kết quả chưa xác định. Phiên bản tăng có thể do thao tác khác. Để đối chiếu, thử kết nối AP với PIN mới. Điện thoại cần kết nối lại sau khi đổi thành công.

Nếu quên PIN, giữ YoloUNO cắm USB và tắt Gateway cùng Serial Monitor để nhả cổng COM. Chạy từ thư mục gốc:

```powershell
.\scripts\reset-pin.cmd
```

Nhập PIN mới hai lần trong terminal. Lệnh chỉ cập nhật PIN đăng nhập Gateway sau khi YoloUNO xác nhận đã đổi PIN Wi-Fi. Lịch sử và hồ sơ FaceID được giữ lại. Sau khi thành công, chạy lại `.\scripts\start.cmd` và kết nối Wi-Fi YoloUNO bằng PIN mới.

## Webcam và FaceID

Từ gốc project:

```powershell
& .\gateway\.venv\Scripts\python.exe -m pip install -r gateway/requirements-face.txt
& .\gateway\.venv\Scripts\python.exe scripts/setup-face.py
```

FaceID tự chạy cùng Gateway, mặc định dùng webcam số 0. Nếu máy gán webcam khác, đặt SMART_DOOR_FACE_CAMERA trong gateway/.env rồi khởi động lại.

1. Trong Tổng quan, Người dùng hoặc FaceID, chọn **Hiện hình** để xem webcam. Khung webcam chỉ được đưa vào RAM và API preview yêu cầu đăng nhập.
2. Trong Người dùng, nhập tên, xác nhận người được đăng ký đồng ý rồi nhấn Bắt đầu lấy mẫu. Theo dõi khung webcam, gợi ý chất lượng và tiến độ; giữ một mặt rõ trong khung rồi đổi góc nhẹ. Gateway lưu ba vector từ ba khung cách nhau ít nhất 0.6 giây.
3. Trong FaceID, chọn **Kiểm tra khuôn mặt** để xem điểm tương đồng. Ngưỡng mặc định là .60. Khi hiệu chỉnh, đặt SMART_DOOR_FACE_THRESHOLD trong gateway/.env trước khi chạy Gateway.
4. Gateway tự quét khi webcam sẵn sàng, kể cả khi dashboard chưa mở hoặc hình webcam đang ẩn. Ba khung liên tiếp phải khớp cùng hồ sơ còn quyền, cách ứng viên kế tiếp ít nhất .05, mới gửi một lệnh mở. Gateway bỏ qua mặt lạ và khung không đủ rõ. Sau một lệnh mở, người dùng cần rời khung và đợi ít nhất 8 giây trước lượt mới.
5. Sửa tên, thu hồi/cấp lại quyền hoặc xóa hồ sơ trong Người dùng. Xóa hồ sơ xóa vector khỏi DB đang hoạt động. Tên từng xuất hiện trong nhật ký và bản sao lưu nằm ngoài thao tác xóa hồ sơ.

YuNet phát hiện mặt và landmark, SFace tạo vector 128 thành phần. Gateway chuẩn hóa, so cosine và lưu vector kèm phiên bản model. Telemetry cloud chỉ lấy các trường sự kiện được chọn, không chứa ảnh, vector hay tên. Bản nhận diện mô hình chưa có liveness và có thể bị đánh lừa bằng ảnh/video. Nguồn và điều khoản theo model ở [YuNet](https://huggingface.co/opencv/face_detection_yunet), [SFace](https://huggingface.co/opencv/face_recognition_sface) và [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models). Script kiểm tra SHA-256 của hai file tải về.

## Kiểm tra trên mạch

Thử mở/khóa từ dashboard, mở local khi Gateway tắt, rồi bật lại Gateway để xem lịch sử gửi bù. [Giao thức và kịch bản kiểm tra](../docs/guides/yolouno-gateway-serial.md)
