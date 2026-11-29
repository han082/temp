# Cập nhật firmware Smart Door

Cả ba cách ghi file ứng dụng vào phân vùng OTA còn lại trên YoloUNO. Từ bản **0.8.2-ota**, có thể bắt đầu cập nhật với mọi trạng thái cửa và chốt. Trong lúc ghi, board tạm dừng nhận lệnh mở/khóa, kiểm tra file rồi khởi động lại khi ghi thành công. PIN Wi-Fi và lịch sử cửa nằm trong NVS riêng.

## Tạo bản firmware mới để OTA

### 1. Đặt phiên bản và màu đèn

Sửa tính năng trong `firmware/yolouno-door/src/` hoặc giao diện trong `firmware/yolouno-door/web/`. Khi muốn build phiên bản mới, mở [platformio.ini](../../firmware/yolouno-door/platformio.ini) và thêm một môi trường build ở cuối file. Ví dụ dưới đây đặt phiên bản `0.8.4-ota` và đèn NeoPixel xanh dương.

```ini
[env:yolouno-ota-084]
build_flags =
    ${env.build_flags}
    -D SMART_DOOR_FIRMWARE_VERSION=\"0.8.4-ota\"
    -D SMART_DOOR_NEOPIXEL_COLOR=0x3B82F6
```

- `yolouno-ota-084` là tên môi trường để truyền vào `-e`. Các môi trường dùng chung mã nguồn và cấu hình board trong `[env]`.
- `0.8.4-ota` là phiên bản được ghi vào firmware. YoloUNO báo giá trị này sau khi khởi động. Chọn một số phiên bản mới mỗi khi phát hành bản khác.
- `0x3B82F6` là màu RGB của đèn NeoPixel. Đèn sáng 500 ms rồi tắt 500 ms.

### 2. Build và lấy file `.bin`

Mở PowerShell ở thư mục gốc `BTL_IoT` và chạy lệnh build bên dưới. Lệnh này chỉ tạo file trên máy tính.

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -e yolouno-ota-084 -j 8
```

Sau khi PlatformIO báo `SUCCESS`, lấy file ứng dụng ở `firmware/yolouno-door/.pio/build/yolouno-ota-084/firmware.bin`. Mỗi môi trường tạo một file cùng tên `firmware.bin`, nên kiểm tra tên thư mục trước khi chọn file để cập nhật.

### 3. Cập nhật và xác nhận

Chọn file vừa build ở mục **Cập nhật firmware** trên web YoloUNO hoặc Gateway. Nếu cập nhật từ CoreIOT, đặt **Version** và **Version tag** cùng giá trị `0.8.4-ota`, rồi gán gói cho `Smart_Door_Device` theo hướng dẫn bên dưới. Sau khi board khởi động lại, kiểm tra **Phiên bản firmware** hiển thị `0.8.4-ota` và đèn nháy xanh dương.

## Chuẩn bị hai bản để demo

Chạy trong PowerShell ở thư mục gốc project:

~~~powershell
$pioTool = Join-Path $env:USERPROFILE '.platformio/penv/Scripts/platformio.exe'
& $pioTool run -d firmware/yolouno-door -e yolouno -e yolouno-ota-demo
& $pioTool run -d firmware/yolouno-door -e yolouno -t upload
~~~

| Phiên bản | NeoPixel | File |
| --- | --- | --- |
| **0.8.2-ota** | Hồng | .pio/build/yolouno/firmware.bin |
| **0.8.3-ota** | Xanh lá | .pio/build/yolouno-ota-demo/firmware.bin |

Hai đường dẫn tính từ thư mục firmware/yolouno-door. Nạp **0.8.2-ota** qua USB để thử ngay với cửa mở. Nếu chuyển từ bản **0.8.0-ota** hoặc **0.8.1-ota** bằng OTA, điều kiện của bản đang chạy vẫn áp dụng cho lần chuyển đó.

## 1. Từ web YoloUNO qua Wi-Fi

1. Cấp nguồn cho board, kết nối Wi-Fi SmartDoor của YoloUNO bằng PIN và mở **192.168.4.1** trong trình duyệt.
2. Vào **Tình trạng thiết bị → Cập nhật firmware**. Chọn `firmware.bin` của bản muốn cài rồi bấm **Cập nhật**.
3. Đợi board khởi động, kết nối lại AP nếu cần và kiểm tra **Phiên bản firmware** hiện đúng bản vừa chọn.

## 2. Từ dashboard Gateway qua USB Serial

1. Cắm USB YoloUNO vào laptop. Chạy `.\scripts\start.cmd` từ gốc project rồi đăng nhập dashboard Gateway.
2. Vào **Cài đặt → Cập nhật firmware**. Chọn `firmware.bin` của bản muốn cài và bấm **Cập nhật**.
3. Gateway chờ đúng board xuất hiện lại trên Serial và xác nhận vùng firmware đang chạy đã đổi. Đọc **Phiên bản firmware** trong ô **Tình trạng thiết bị** trên trang **Tổng quan** và kiểm tra NeoPixel đổi màu.

## 3. Từ CoreIOT qua MQTT và USB Serial

Luồng dùng cấu hình **MQTT Device** của Smart Door, với `SMART_DOOR_COREIOT_CHILD` để trống. Giữ Gateway chạy và YoloUNO cắm USB.

1. Trên CoreIOT, mở **OTA updates → Add package**. Chọn loại **Firmware**, cùng **Device Profile** với **Smart_Door_Device**.
2. Điền chính xác **Title** là `Smart Door`. Điền **Version** và **Version tag** đúng phiên bản được build trong file `.bin`. Chọn **Upload binary file**, tải file từ đúng môi trường build và chọn checksum **SHA-256**.
3. Mở **Smart_Door_Device**, chọn gói vừa tạo ở mục **Firmware** và lưu. Gateway đợi board online, tải gói qua MQTT, kiểm tra checksum rồi chuyển file xuống USB Serial.
4. Mở **Latest telemetry**. Khi YoloUNO khởi động và báo đúng phiên bản đã gán, `fw_state` hiện `UPDATED` và `current_fw_version` hiện bản mới. Nếu thấy `FAILED`, xem `fw_error`. Với `OTA_VERSION_MISMATCH`, đối chiếu phiên bản trong file `.bin` với **Version** và **Version tag** của gói.

[Tài liệu OTA Packages](https://thingsboard.io/docs/user-guide/ota-updates/) · [Giao thức firmware MQTT](https://github.com/thingsboard/thingsboard.github.io/blob/master/_includes/docs/reference/mqtt-api.md#firmware-api)

## Kiểm tra trên mạch

| Thao tác | Kết quả cần thấy |
| --- | --- |
| Thử cập nhật khi cửa mở hoặc chốt mở | Board ghi và khởi động vào phiên bản mới. Nếu cánh cửa vẫn mở sau khi khởi động, board đợi cảm biến xác nhận cửa đã khép trước khi gửi lệnh khóa. |
| Ngắt Wi-Fi giữa lúc web đang tải | Board tiếp tục chạy phiên bản cũ. Kết nối lại để kiểm tra. |
| Tải file hỏng | Board báo lỗi và giữ bản đang chạy. |
| Cập nhật đúng file | Sau khi board khởi động, kiểm tra phiên bản, Wi-Fi PIN, lịch sử và nút mở/khóa. |
