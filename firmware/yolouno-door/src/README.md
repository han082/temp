# Mã firmware chính

Các cặp .h/.cpp được đặt cạnh nhau để dễ tìm và đọc. main.cpp là nơi duy nhất tạo task và chứa setup()/loop().

| File | Vai trò |
|---|---|
| main.cpp | Khởi tạo các phần và tạo task |
| global.h/.cpp | Kiểu dữ liệu, cấu hình, hộp thư và trạng thái dùng chung |
| servo.h/.cpp | Driver SG90; mở/khóa và trạng thái chốt dự kiến |
| sieu_am.h/.cpp | Task đo siêu âm 100 ms; xác nhận khép dưới 7 cm đủ 1 giây |
| control_door.h/.cpp | Task xử lý lệnh và ba chu trình cửa |
| wifi_ap.h/.cpp | Phát Wi-Fi AP và DNS captive portal |
| security.h/.cpp | PIN, khóa Wi-Fi và NVS cấu hình |
| web_local.h, webserver.cpp | Task HTTP, API và phục vụ UI được nhúng |
| gateway_serial.h/.cpp | Task USB Serial, giao thức Gateway và gửi bù lịch sử |
| ota.h/.cpp | Ghi và kiểm tra firmware nhận từ web hoặc Serial |
| led_firmware.h/.cpp | Task nháy NeoPixel GPIO45 theo màu của phiên bản firmware |
| lich_su.h/.cpp | Nhật ký NVS, khôi phục và ACK |

Sửa giao diện ở ../web/, không sửa .pio/generated/web_assets.h. Script ../tools/embed_web.py tạo header gzip khi build. Không cần uploadfs.

Đọc [README firmware](../README.md), [FreeRTOS](../../../docs/design/firmware-rtos.md) và [giao thức Gateway](../../../docs/guides/yolouno-gateway-serial.md) để đi theo luồng hoạt động.

Tên wifi_ap.h tránh trùng Network.h của Arduino ESP32 trên Windows. web_local.h cũng tránh trùng WebServer.h của thư viện.
