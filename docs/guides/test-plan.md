# Kế hoạch kiểm thử

Danh sách kịch bản để chạy lại khi sửa firmware, Gateway hoặc CoreIOT. Xem [giải thích firmware](../../firmware/yolouno-door/GIAI_THICH_FIRMWARE.md) để đối chiếu chu trình cửa và [test mạch thật](yolouno-board-test.md) để biết cách thao tác.

| Mốc | Kịch bản | Tiêu chí / minh chứng |
|---|---|---|
| M1 | Status, xác thực, input sai | HTTP/JSON nhất quán; từ chối lệnh sai hoặc không có quyền |
| M1 | Unlock có hạn, reset, mất Gateway | Timer local hoạt động; kiểm tra servo khi boot thực tế |
| M1/M3 | Gửi trùng command ID | Không tái mở hoặc gia hạn; log kết quả nhất quán |
| M3 | Board nhận lệnh nhưng mất phản hồi | Kết quả UNKNOWN, không ghi thành công giả; đối soát trạng thái |
| M2 | Người hợp lệ/lạ, nhiều mặt, camera lỗi | Policy đúng; không cấp quyền khi nhiều mặt hoặc lỗi |
| M2 | Đánh giá threshold | Tách mẫu enrollment/đánh giá; ghi số lần thử, false accept/reject, latency và ánh sáng |
| M3 | Nhận diện đến servo và SQLite | Quyết định quyền và kết quả lệnh riêng, truy vết bằng ID |
| M3/M4 | Mất Internet rồi kết nối lại | Local tiếp tục chạy; event được đồng bộ có giới hạn retry; không phát lại unlock cũ |
| M4 | Remote unlock, sai quyền, hết hạn | CoreIOT → Gateway → board → ACK; từ chối sai quyền/hết hạn |
| M4/M5 | Cửa mở ngoài cửa sổ phép, mở quá lâu | Event có timestamp; trigger và notification có bằng chứng |
| M5 | Người lạ xuất hiện liên tục | Không đếm mỗi frame thành một lượt thử |
| M5 | Dashboard, xóa người dùng | Truy vấn log thật, trạng thái stale rõ ràng; xóa embedding tương ứng |
| T14 | Cập nhật phiên bản mới qua web YoloUNO hoặc thử thêm luồng CoreIOT | Quay phiên bản trước và sau khi mạch khởi động lại. Với CoreIOT, ghi cả `target_fw_version` và `fw_state=UPDATED` của lượt thử mới. |

Ưu tiên mock HTTP/cloud cho lỗi timeout, duplicate và expiry; các test GPIO, nguồn, cảm biến và camera phải được chạy với thiết bị thật. Mỗi bằng chứng lưu cấu hình, phiên bản, bước tái hiện, kết quả mong đợi/thực tế; không chứa token hoặc dữ liệu sinh trắc học không cần thiết.

## Nghiệm thu chu trình khóa mới

| Kịch bản | Kết quả kỳ vọng |
|---|---|
| Mở chốt → kéo cửa → khép đúng hạn | Chỉ khóa sau CLOSED ổn định |
| Mở chốt nhưng không kéo cửa | Hết thời gian chờ, CLOSED ổn định thì khóa |
| Đã mở, quá hạn chưa khép | Cảnh báo; chốt vẫn mở |
| Khép sau cảnh báo | Khóa sau xác nhận; kết thúc cảnh báo |
| Mất Echo sau khi đã xác nhận cửa mở hoặc đóng | Web giữ vị trí gần nhất. Chưa gửi lệnh tự khóa khi thiếu xác nhận khép |
| Một mẫu khoảng 5 cm hoặc vật cản 2 cm | Không đủ bằng chứng để khóa |
| Lệnh khóa khi OPEN/UNKNOWN | Từ chối, không phát PWM khóa |
| Lệnh mở lặp trong chu trình | Không reset timer hoặc mở lại |
| Reboot khi cửa mở hoặc thiếu số đo | Không tự gửi PWM khóa/mở. Web hiện dấu gạch ngang đến khi xác định được vị trí |
| Mất Gateway/Wi-Fi | Chu trình local vẫn hoạt động |
