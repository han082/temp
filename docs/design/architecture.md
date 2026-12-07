# Kiến trúc Smart Door

```text
Điện thoại ── Wi-Fi AP + HTTP ──── YoloUNO ── USB Serial ── Gateway laptop ── MQTT ── CoreIOT
                                    │                       │       │
                                   SG90                   Webcam  SQLite
                                  HC-SR04
```

## YoloUNO

- Task siêu âm đo mỗi 100 ms. Cửa được xác nhận khép khi khoảng cách dưới 7 cm liên tục trong 1 giây.
- Bộ điều khiển giữ chốt mở khi cửa còn mở. Sau 60 giây mở cửa, firmware bật cờ cảnh báo và vẫn đợi cảm biến xác nhận khép mới khóa.
- Web trên Wi-Fi AP cho phép điều khiển tại chỗ. Nhật ký NVS giữ 32 sự kiện mở và khóa gần nhất, đồng thời báo dải bị ghi đè trước khi xác nhận đồng bộ. [Các task firmware](firmware-rtos.md)

## Gateway laptop

- Dashboard FastAPI dùng mã PIN. Gateway nhận trạng thái, gửi lệnh qua USB Serial và gửi ACK sự kiện sau khi lưu vào SQLite.
- Webcam dùng YuNet để phát hiện khuôn mặt, SFace để so khớp với hồ sơ đã đăng ký. Khi nhận diện đủ điều kiện, Gateway gửi lệnh mở chốt.
- Outbox lưu sự kiện chờ đồng bộ, gửi lại khi MQTT kết nối. Lệnh điều khiển có hạn dùng; lệnh mở cũ hết hạn bị bỏ. [Giao thức Serial](../guides/yolouno-gateway-serial.md)

## CoreIOT

- Dashboard đọc trạng thái, nhật ký và gửi RPC mở/khóa về laptop. YoloUNO kiểm tra cảm biến và xử lý chốt.
- Rule Chain tạo cảnh báo khi nhận cờ mở lâu, xóa trạng thái cảnh báo khi cửa khép. Notification Center gửi thông báo khi alarm được tạo.
- Luồng đã demo dùng MQTT Device API. Gateway MQTT API đã có trong code; xem [xác minh T15](../requirements/t15-verification.md) để kiểm tra chế độ này trên tenant. [Cấu hình CoreIOT](../planning/coreiot/README.md)
