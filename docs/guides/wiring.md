# Phần cứng và đấu nối

## Đã xác nhận từ người dùng

- YoloUNO ESP32-S3; dùng PlatformIO. Arduino framework. Chu trình servo/siêu âm đã được người dùng thử trước đó; bản tích hợp mới vẫn cần test tổng hợp.
- Mapping chân theo ảnh pinout người dùng cung cấp:

| Thành phần | Chân board | GPIO ESP32-S3 |
|---|---|---|
| SG90 signal | D2 | GPIO5 |
| Siêu âm Trigger | D3 | GPIO6 |
| Siêu âm Echo | D4 | GPIO7 |
| Còi thụ động, chân tín hiệu | D5 | GPIO8 |

Cảm biến siêu âm thay reed switch trong thiết kế hiện tại. Các nhãn D2/D3/D4 không phải GPIO2/GPIO3/GPIO4. Mapping nằm trong `firmware/yolouno-door/src/global.h`; ngưỡng/thời gian chung ở `src/global.cpp`, góc servo ở `src/servo.cpp`. Chu trình chỉ gửi lệnh khóa sau khi xác nhận cửa khép đủ 1 giây. Lưu ý thư viện servo có thể phát xung mặc định lúc attach trước khi chu trình bắt đầu.

## Cần xác minh trước khi cấp nguồn/thử phần cứng

- Đã xác nhận HC-SR04. Echo loại 5 V: không nối trực tiếp Echo vào GPIO7; dùng chuyển mức hoặc cầu chia áp phù hợp về mức logic ESP32. Không mặc định mọi module siêu âm đều có cùng mức tín hiệu.
- SG90 dùng nguồn 5 V phù hợp tải, nối chung GND với board; không cấp từ GPIO. Chưa xác nhận đường 5 V trên board đủ dòng cho servo.
- Góc khóa/mở servo phải đo trên mô hình, chưa mặc định 0/90 độ.
- Vị trí đặt siêu âm, khoảng cách khi cửa đóng/mở và độ lặp lại. Phải đo hiệu chỉnh trước khi đặt ngưỡng; dùng lọc và hysteresis để tránh trạng thái nhấp nháy. Timeout/giá trị không hợp lệ hoặc dữ liệu cũ phải là UNKNOWN, không coi không có Echo là cửa mở/đóng.
- Siêu âm chỉ suy luận trạng thái cửa từ khoảng cách; người/vật trong chùm đo có thể làm sai kết quả. Không xác nhận trạng thái chốt khóa từ phép đo này.
- Chọn board profile PlatformIO theo tài liệu YoloUNO, kiểm tra USB/flash/PSRAM thực tế trước khi flash.

## Tài liệu tham khảo

- Cấu hình PlatformIO YoloUNO: https://wiki.ohstem.vn/orc_bot/arduino_platformio/cau_hinh_project
- Mức Echo HC-SR04 và chia áp: https://learn.adafruit.com/distance-measurement-ultrasound-hcsr04?view=all
