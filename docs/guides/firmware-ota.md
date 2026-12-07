# Cập nhật firmware Smart Door

Cả ba cách ghi file ứng dụng vào phân vùng OTA còn lại trên YoloUNO. Từ bản **0.8.2-ota**, có thể bắt đầu cập nhật với mọi trạng thái cửa và chốt. Trong lúc ghi, board tạm dừng nhận lệnh mở/khóa, kiểm tra file rồi khởi động lại khi ghi thành công. PIN Wi-Fi và lịch sử cửa nằm trong NVS riêng.

## Tạo bản firmware mới để OTA

### 1. Đặt phiên bản

Trong [platformio.ini](../../firmware/yolouno-door/platformio.ini), dùng môi trường cố định `[env:yolouno]`. Khi phát hành bản mới, chỉ đổi số phiên bản trong dòng `SMART_DOOR_FIRMWARE_VERSION` như ví dụ dưới đây.

```ini
    -D SMART_DOOR_FIRMWARE_VERSION=\"0.8.6-ota\"
```

YoloUNO báo phiên bản này sau khi khởi động. Nếu muốn dùng màu đèn để phân biệt hai bản trong video, chỉnh thêm `SMART_DOOR_NEOPIXEL_COLOR`.

### 2. Build và lấy file `.bin`

Mở PowerShell ở thư mục gốc `BTL_IoT` và chạy lệnh build bên dưới. Lệnh này chỉ tạo file trên máy tính.

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -e yolouno
```

Sau khi PlatformIO báo `SUCCESS`, lấy file `firmware/yolouno-door/ota-bin/yolouno-0.8.6-ota.bin` với phiên bản ví dụ ở trên. Tên file lấy từ tên môi trường và phiên bản đã build. Build lại cùng phiên bản cập nhật file cùng tên. Đổi phiên bản sẽ tạo file mới.

### Nạp trực tiếp qua USB

Dừng Gateway và đóng Serial Monitor để nhả cổng COM. Lệnh dưới đây build và nạp vào YoloUNO trong một lượt khi chạy từ thư mục gốc.

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -e yolouno -t upload
```

Khi chuẩn bị demo cập nhật từ xa, giữ mạch ở bản cũ và dùng lệnh **Build** ở trên để tạo file của bản mới hơn. Ví dụ, giữ mạch ở `0.8.5-ota` và build file `0.8.6-ota`.

## 1. Từ web YoloUNO qua Wi-Fi

Đây là luồng dùng để minh chứng T14. Trình duyệt gửi file trực tiếp tới YoloUNO qua Wi-Fi. Quay phiên bản trước khi chọn file và phiên bản sau khi mạch kết nối lại.

1. Cấp nguồn cho board, kết nối Wi-Fi SmartDoor của YoloUNO bằng PIN và mở **192.168.4.1** trong trình duyệt.
2. Vào **Tình trạng thiết bị → Cập nhật firmware**. Chọn file `.bin` của bản muốn cài trong `ota-bin/` rồi bấm **Cập nhật**.
3. Đợi board khởi động, kết nối lại AP nếu cần và kiểm tra **Phiên bản firmware** hiện đúng bản vừa chọn.

## 2. Từ dashboard Gateway qua USB Serial

1. Cắm USB YoloUNO vào laptop. Chạy `.\scripts\start.cmd` từ gốc project rồi đăng nhập dashboard Gateway.
2. Vào **Cài đặt → Cập nhật firmware**. Chọn file `.bin` của bản muốn cài trong `ota-bin/` rồi bấm **Cập nhật**.
3. Gateway chờ đúng board xuất hiện lại trên Serial và xác nhận vùng firmware đang chạy đã đổi. Đọc **Phiên bản firmware** trong ô **Tình trạng thiết bị** trên trang **Tổng quan** và kiểm tra NeoPixel đổi màu.

## 3. Từ CoreIOT qua MQTT và USB Serial

Luồng dùng cấu hình **MQTT Device** của Smart Door, với `SMART_DOOR_COREIOT_CHILD` để trống. Giữ Gateway chạy và YoloUNO cắm USB.

1. Trên CoreIOT, mở **OTA updates → Add package**. Chọn loại **Firmware**, cùng **Device Profile** với **Smart_Door_Device**.
2. Điền chính xác **Title** là `Smart Door`. Điền **Version** và **Version tag** đúng phiên bản được build trong file `.bin`. Chọn **Upload binary file**, tải file tương ứng trong `ota-bin/` và chọn checksum **SHA-256**.
3. Mở **Smart_Door_Device**, chọn gói vừa tạo ở mục **Firmware** và lưu. Gateway đợi board online, tải gói qua MQTT, kiểm tra checksum rồi chuyển file xuống USB Serial.
4. Mở **Latest telemetry**. Khi YoloUNO khởi động và báo đúng phiên bản đã gán, `fw_state` hiện `UPDATED` và `current_fw_version` hiện bản mới. Nếu thấy `FAILED`, xem `fw_error`. Với `OTA_VERSION_MISMATCH`, đối chiếu phiên bản trong file `.bin` với **Version** và **Version tag** của gói.

Sau khi cập nhật qua web local hoặc USB, kiểm tra **Thuộc tính chia sẻ → `fw_version`** trên CoreIOT. Nếu gói đang gán cũ hơn bản trên mạch, bỏ gán ở mục **Firmware** của thiết bị. `target_fw_version` trong **Latest telemetry** giữ giá trị đã ghi của lần trước.

Gateway bỏ qua gói cũ hơn khi hai phiên bản có dạng `x.y.z-ota`. Nếu tải gặp lỗi tạm thời, Gateway chờ 5 giây sau lần đầu và 10 giây sau lần thứ hai. Cùng một gói có tối đa ba lần thử trong phiên chạy Gateway, kể cả khi MQTT kết nối lại. Xem nguyên nhân từng lần trong `gateway/data/coreiot.log`.

[Tài liệu OTA Packages](https://thingsboard.io/docs/user-guide/ota-updates/) · [Giao thức firmware MQTT](https://github.com/thingsboard/thingsboard.github.io/blob/master/_includes/docs/reference/mqtt-api.md#firmware-api)

## Kiểm tra trên mạch

| Thao tác | Kết quả cần thấy |
| --- | --- |
| Thử cập nhật khi cửa mở hoặc chốt mở | Board ghi và khởi động vào phiên bản mới. Nếu cánh cửa vẫn mở sau khi khởi động, board đợi cảm biến xác nhận cửa đã khép trước khi gửi lệnh khóa. |
| Ngắt Wi-Fi giữa lúc web đang tải | Board tiếp tục chạy phiên bản cũ. Kết nối lại để kiểm tra. |
| Tải file hỏng | Board báo lỗi và giữ bản đang chạy. |
| Cập nhật đúng file | Sau khi board khởi động, kiểm tra phiên bản, Wi-Fi PIN, lịch sử và nút mở/khóa. |
