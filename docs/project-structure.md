# Bản đồ mã nguồn

## Firmware: firmware/yolouno-door

Mở thư mục này bằng PlatformIO. Firmware được build từ `src/`.

| Đường dẫn | Vai trò |
|---|---|
| platformio.ini | Board, Arduino, thư viện ESP32Servo và script nhúng web |
| src/main.cpp | Khởi tạo và tạo toàn bộ task |
| src/*.h, src/*.cpp | Các cặp file chức năng đặt cạnh nhau; xem src/README.md |
| web/ | HTML, CSS và JavaScript của dashboard YoloUNO |
| tools/embed_web.py | Tạo UI gzip trong .pio/generated/web_assets.h |
| .pio/ | Cache/build và header tự sinh; không chỉnh tay |

Không còn cấu hình Wi-Fi nhà hoặc secrets.h trong firmware chính. GPIO/thời gian/ngưỡng ở src/global.cpp; góc servo ở src/servo.cpp; PIN được cấu hình qua USB/Serial và lưu NVS. Giao diện sửa ở web/ rồi build, không cần uploadfs.

## Gateway: gateway

| Đường dẫn | Vai trò |
|---|---|
| app/main.py | Khởi tạo FastAPI và mount UI |
| app/config.py | Cấu hình môi trường |
| app/api/ | Routes, Bearer auth và request schema |
| app/door/serial_client.py | Adapter YoloUNO qua USB Serial |
| app/door/protocol.py | Ghép dòng và kiểm tra dữ liệu giao thức |
| app/db/store.py | SQLite event/outbox và kết quả lệnh Serial |
| app/web/ | UI Gateway |
| app/face/service.py | Webcam, nhận diện YuNet/SFace và tự gửi lệnh mở |
| app/coreiot/service.py | MQTT, telemetry, RPC và đồng bộ sự kiện |

`.env`, `.venv`, `data/`, `models/` và `__pycache__` là cấu hình, phụ thuộc, dữ liệu và cache local.

## Những phần còn lại

- `scripts/`: lệnh cài đặt, chạy Gateway và tải model FaceID.
- `docs/design/`: kiến trúc và FreeRTOS.
- `docs/guides/`: đấu nối, kiểm thử.
- `docs/requirements/`: bảng đối chiếu rubric và ghi chú khảo sát T15.
- `docs/references/`: PDF/DOCX đề gốc.
- `docs/planning/`: việc chưa triển khai, bao gồm CoreIOT.
- `docs/evidence/`, `docs/report/`: minh chứng và báo cáo.
