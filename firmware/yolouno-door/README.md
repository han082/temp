# Firmware YoloUNO — PlatformIO

PlatformIO build từ `src/` với môi trường mặc định `yolouno`. Đổi `SMART_DOOR_FIRMWARE_VERSION` trong [platformio.ini](platformio.ini) khi phát hành bản mới. Xem [cách tạo file firmware và cập nhật OTA](../../docs/guides/firmware-ota.md).

- ESP32-S3/YoloUNO, Arduino framework, FreeRTOS; toàn bộ task được tạo trong main.cpp.
- Servo SG90: D2/GPIO5. Siêu âm: Trigger D3/GPIO6, Echo D4/GPIO7.
- Cảm biến đo mỗi 100 ms; cửa khép khi dưới 7 cm liên tục 1 giây.
- Mở rồi khép thì khóa; không kéo cửa ra thì khóa sau 60 giây nếu vẫn khép; mở quá 60 giây thì cảnh báo và đợi khép mới khóa.
- AP-only: PIN là mật khẩu Wi-Fi, dashboard HTTP trực tiếp/captive portal tại 192.168.4.1. Không cần router hoặc Gateway để điều khiển tại chỗ trong giới hạn nhật ký.
- Gateway qua USB Serial: heartbeat, lệnh mở/khóa, trạng thái, đổi PIN, gửi sự kiện và ACK.
- Nhật ký NVS giữ 32 sự kiện gần nhất, gồm mở, khóa thủ công và tự khóa. Cửa vẫn hoạt động khi vòng đầy. Board báo dải bị ghi đè trước ACK để Gateway xác định phần thiếu. Web ESP32 hiển thị tối đa 5 lượt mở thành công gần nhất.

## Build và nạp

Từ thư mục gốc project:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -j 8
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -t upload
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" device monitor -b 115200
```

Có nhiều board thì thêm `--upload-port COMx`, monitor thêm `--port COMx`. Ở Serial 115200 với kết thúc dòng LF, gửi `p` liền với PIN 8–32 chữ số rồi Enter để đặt PIN, hoặc `a` rồi Enter để xem SSID và IP. Tránh bật local echo/log khi đặt PIN. Góc servo chỉnh trong `src/servo.cpp`, ngưỡng và thời gian chung ở `src/global.cpp`.

PlatformIO tự nén và nhúng UI khi build, rồi xuất file `.bin` dùng cho OTA vào `ota-bin/` với tên môi trường và phiên bản.

## Hướng dẫn

- [Giải thích chi tiết firmware: từng file, từng hàm và luồng dữ liệu](GIAI_THICH_FIRMWARE.md)

- [AP, PIN và dashboard](../../docs/guides/yolouno-network-security.md)
- [Giao thức Gateway, lưu lịch sử và test tổng hợp](../../docs/guides/yolouno-gateway-serial.md)
- [Ba bài thử cửa trên mạch](../../docs/guides/yolouno-board-test.md)

