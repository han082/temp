# Firmware YoloUNO — FreeRTOS

main.cpp khởi tạo driver, trạng thái cửa, nhật ký NVS, bảo mật và routes; sau đó tạo task. Các task cửa, cảm biến, Serial và web chờ notification đến khi khởi tạo hoàn tất. Main tạo task NeoPixel sau khi cho các task chính chạy. loop() chỉ ngủ. Dùng xTaskCreate, không ghim core riêng; lịch chạy do FreeRTOS quyết định.

| Task | Hàm/file | Priority | Stack cấp phát (byte) | Chu kỳ |
|---|---|---:|---:|---|
| SieuAm | task_sieu_am — sieu_am.cpp | 1 | 3072 | Đo 100 ms; Echo timeout 25 ms |
| ControlDoor | control_door — control_door.cpp | 2 | 4096 | Kiểm tra cửa/lệnh mỗi 20 ms |
| GatewaySerial | task_gateway_serial — gateway_serial.cpp | 1 | 6144 | Đọc Serial, kết quả và đồng bộ mỗi 10 ms |
| WebServer | task_webserver — webserver.cpp | 1 | 6144 | AP/DNS/HTTP mỗi 10 ms |
| NeoPixel | task_led_firmware — led_firmware.cpp | 1 | 3072 | Sáng 500 ms, tắt 500 ms, màu theo phiên bản build |

Wi-Fi và ESP-IDF còn có các task hệ thống. Các chu kỳ trên là mục tiêu phần mềm, chưa phải deadline đã đo trên mạch. Servo là hàm thường được ControlDoor gọi, không có task servo riêng. GatewaySerial là nơi duy nhất gọi Serial.read() và xử lý lệnh cài đặt AP qua USB.

## Luồng hoạt động

```mermaid
flowchart LR
    Sensor[Task SieuAm] --> Shared[global: bản sao cảm biến]
    Shared --> Door[Task ControlDoor]
    Serial[Task GatewaySerial] --> Mailbox[global: hộp thư lệnh]
    Mailbox --> Door
    Web[Task WebServer] --> Local[global: yêu cầu web]
    Local --> Door
    Door --> Servo[servo.cpp: PWM GPIO5]
    Door --> Journal[lich_su.cpp: nhật ký NVS]
    Door --> Snapshot[global: trạng thái và kết quả]
    Snapshot --> Serial
    Snapshot --> Web
    Journal --> Serial
    Serial -->|ACK sau khi Gateway lưu| Journal
```

## Dữ liệu chung và lưu trữ

- global.h/.cpp giữ kiểu dữ liệu, cấu hình, hộp thư và các bản sao trạng thái. Critical section chỉ bảo vệ thao tác nhỏ, không bọc JSON, Serial hoặc ghi NVS.
- Task cảm biến ghi một mẫu; ControlDoor và web/Serial lấy bản sao. Mẫu cũ hơn 250 ms hoặc lỗi không được dùng để xác nhận cửa khép.
- Web gửi yêu cầu ngắn 200 ms, giới hạn nhận mỗi 500 ms; task cửa nhận cạnh yêu cầu. Phản hồi web REQUESTED không phải xác nhận servo.
- Gateway có hộp thư một lệnh và một kết quả. Lệnh chờ từ 2 giây bị từ chối; GatewaySerial chỉ gửi kết quả sau khi ControlDoor xử lý.
- ControlDoor ghi ý định vào NVS trước khi mở, kiểm tra cảm biến lại, gọi driver rồi ghi kết quả. Mutex bảo vệ nhật ký giữa ControlDoor và GatewaySerial. Không giữ portMUX khi ghi flash.
- Bản ghi chưa ACK được giữ qua reboot, gửi theo thứ tự khi heartbeat online. Không ACK thì gửi lại; Gateway phải lưu/commit và chống trùng ID trước khi ACK.
- Vòng nhật ký giữ 32 sự kiện mới nhất. Khi đầy, board tiếp tục mở cửa và báo dải bị ghi đè trước ACK. Lỗi flash vẫn chặn mở mới; việc khóa theo cửa khép tiếp tục hoạt động.
- Security có mutex riêng cho PIN/khóa Wi-Fi trong NVS. Đổi PIN qua Gateway hoặc USB không thay đổi chu trình cảm biến/servo.

## Cách tìm code và kiểm chứng

Các cặp file nằm cạnh nhau trong `firmware/yolouno-door/src/`. Giao diện ở `web/` và script nhúng ở `tools/`.

Kiểm tra trên mạch theo [hướng dẫn Gateway Serial](../guides/yolouno-gateway-serial.md).
