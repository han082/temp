# Smart Door

Cửa mô phỏng dùng YoloUNO ESP32-S3, SG90, HC-SR04 và Gateway trên laptop. Firmware dùng giao diện đơn giản; Gateway có dashboard riêng.

## Bắt đầu ở đâu?

| Bạn muốn làm gì? | Mở tại đây |
|---|---|
| Chạy dashboard trên laptop | [Chạy Gateway](#chạy-gateway) |
| Build/nạp board và cấu hình Wi-Fi/PIN | [Firmware README](firmware/yolouno-door/README.md) |
| Cập nhật firmware qua web, Gateway hoặc CoreIOT | [Hướng dẫn OTA](docs/guides/firmware-ota.md) |
| Hiểu module, task và queue | [Kiến trúc FreeRTOS](docs/design/firmware-rtos.md) |
| Xem chân servo/cảm biến | [Đấu nối](docs/guides/wiring.md) |
| Xem các mục đề bài và cách minh chứng | [Bảng đối chiếu rubric](docs/requirements/rubric-evidence.md) |
| Tìm tài liệu khác | [Mục lục tài liệu](docs/README.md) |

## Cấu trúc

```text
BTL_IoT/
├── firmware/yolouno-door/  # Project PlatformIO mở để nạp ESP32
│   ├── src/               # main và các cặp .h/.cpp điều khiển cửa, mạng, lưu trữ
│   ├── web/               # HTML/CSS/JS của dashboard ESP32
│   └── tools/             # Nhúng UI gzip lúc build
├── gateway/               # FastAPI, dashboard, Serial, FaceID và CoreIOT
├── scripts/               # Cài đặt, chạy Gateway và tải model FaceID
└── docs/                  # Thiết kế, hướng dẫn, yêu cầu, đề gốc và kế hoạch
```

Code đang hoạt động nằm trong `firmware/` và `gateway/`. File build của firmware nằm trong `.pio/`.

## Chạy Gateway

Tại thư mục gốc, lần đầu:

```powershell
.\scripts\setup.ps1
```

Sau đó chạy:

```powershell
.\scripts\start.cmd
```

- Gateway: [http://127.0.0.1:8000/](http://127.0.0.1:8000/).
- API: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Mở dashboard và đặt PIN trong lần truy cập đầu tiên. Ông có thể đặt cùng mã với Wi-Fi ESP32. Những lần sau, dùng PIN đó để đăng nhập. Setup giữ cấu hình hiện có trong gateway/.env.

## Trạng thái hiện tại

- **Gateway:** UI đăng nhập PIN, điều khiển qua USB Serial, FaceID trên webcam, SQLite và đồng bộ lịch sử. Xem [README Gateway](gateway/README.md).
- **Firmware YoloUNO:** Wi-Fi AP với mã PIN, dashboard HTTP, SG90 GPIO5, HC-SR04 GPIO6/7 và FreeRTOS. Nhật ký NVS ghi lượt mở và khóa chốt, kể cả tự khóa, rồi gửi bù qua Serial. Phiên bản build được đặt trong [platformio.ini](firmware/yolouno-door/platformio.ini).
- **CoreIOT:** dashboard đã điều khiển cửa từ xa qua MQTT. Rule Chain tạo cảnh báo cửa mở quá 60 giây và Notification Center gửi thông báo. Xem [hướng dẫn CoreIOT](docs/planning/coreiot/README.md).

Build và nạp firmware theo [hướng dẫn PlatformIO](firmware/yolouno-door/README.md). Kiểm tra hoạt động theo [ba bài thử cửa trên mạch](docs/guides/yolouno-board-test.md).
