# Tài liệu Smart Door

| Nhóm | Nội dung |
|---|---|
| [Giải thích firmware YoloUNO](../firmware/yolouno-door/GIAI_THICH_FIRMWARE.md) | Từng file, từng hàm và chu trình khóa theo cảm biến |
| [Cấu trúc project](project-structure.md) | Tìm file nào cho việc gì |
| [Thiết kế](design/architecture.md) | Luồng dữ liệu toàn hệ thống |
| [FreeRTOS](design/firmware-rtos.md) | Task, core, priority, queue và module firmware |
| [Wi-Fi và PIN trên YoloUNO](guides/yolouno-network-security.md) | AP-only, PIN làm mật khẩu Wi-Fi, captive portal và dashboard trực tiếp |
| [Gateway Serial](guides/yolouno-gateway-serial.md) | Lệnh, PIN, trạng thái, nhật ký flash, ACK và test tổng hợp |
| [Firmware OTA](guides/firmware-ota.md) | Tạo phiên bản mới, build `.bin` và cập nhật qua web YoloUNO, Gateway hoặc CoreIOT |
| [Test mạch thật](guides/yolouno-board-test.md) | Nạp firmware, đặt PIN và thử ba chu trình cửa qua web |
| [Đấu nối](guides/wiring.md) | SG90, HC-SR04, GPIO và hiệu chỉnh |
| [Kiểm thử](guides/test-plan.md) | Kịch bản kiểm thử hệ thống |
| [Rubric](requirements/rubric-evidence.md) | Tiêu chí và minh chứng |
| [Ghi chú T15](requirements/t15-verification.md) | Khảo sát ngoài tổ hợp nộp hiện tại |
| [Đề gốc PDF](references/ThongBao_BaiTapLon_IoT.pdf) | Tài liệu giảng viên, giữ nguyên nội dung |
| [Gateway backlog](planning/gateway-backlog.md) | Các kịch bản còn cần kiểm tra |
| [CoreIOT](planning/coreiot/README.md) | MQTT, dashboard, cảnh báo và thông báo |
| [Báo cáo và video](report/README.md) | Quy cách hồ sơ nộp riêng |

`evidence/` dành cho minh chứng thực nghiệm; `report/` dành cho báo cáo. Hướng dẫn vận hành hiện tại nằm ở README gốc và README firmware.
