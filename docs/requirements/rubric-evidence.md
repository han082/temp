# Ánh xạ rubric và bằng chứng

Tổ hợp Smart Door gồm T07–T14 và N06 theo các mục được đánh dấu trong [đề gốc](../references/ThongBao_BaiTapLon_IoT.pdf), mục 3. Điểm dưới đây là mức tối đa của từng mục. Nhóm điền kết quả thử nghiệm và nguồn minh chứng thực tế khi lập bảng tự đánh giá trong báo cáo.

| Mã | Điểm | Phần hiện thực | Minh chứng trong báo cáo hoặc video |
|---|---:|---|---|
| T07 | 1.0 | [Webserver trên YoloUNO](../guides/yolouno-board-test.md) | Mở web của mạch qua Wi-Fi, xem trạng thái và điều khiển chốt tại chỗ. |
| T08 | 1.0 | [Gateway USB Serial và MQTT](../guides/yolouno-gateway-serial.md) | Trạng thái từ mạch lên CoreIOT và lệnh RPC xuống mạch có kết quả `EXECUTED`. |
| T09 | 1.0 | [FaceID chạy trên Gateway](../../gateway/README.md#webcam-và-faceid) | Một lượt nhận diện thực tế và sự kiện `FACE_ACCESS_GRANTED` được gửi lên CoreIOT. |
| T10 | 1.0 | [Dashboard Gateway local](../../gateway/README.md) | Xem trạng thái và điều khiển trực tiếp từ web Gateway. |
| T11 | 1.0 | [Dashboard CoreIOT](../planning/coreiot/README.md#dashboard-và-rpc) | Ghi tên template đã dùng và quay thao tác giám sát, điều khiển từ xa. |
| T12 | 1.0 | [Rule Chain cửa mở lâu](../planning/coreiot/rulechains/README.md) | Quy tắc phát cảnh báo `DOOR_HELD_OPEN` sau 60 giây và chuyển sang `Cleared` khi xác nhận cửa khép. |
| T13 | 0.5 | [Notification theo ngưỡng](../planning/coreiot/rulechains/README.md#t13--thông-báo-trên-coreiot) | Thông báo cửa mở lâu xuất hiện trong Inbox hoặc chuông của tài khoản nhận. |
| T14 | 2.0 | [Cập nhật firmware](../guides/firmware-ota.md) | Hai phiên bản trước và sau khi cập nhật qua web YoloUNO bằng Wi-Fi. Phần CoreIOT có thể minh họa thêm luồng tải gói về Gateway và chuyển qua USB Serial. |
| N06 | +1.0 | [Dashboard tự thiết kế và SQLite](../../gateway/README.md) | Quay một sự kiện vừa được phát hiện và bản ghi tương ứng trong lịch sử Gateway. |

T07–T14 có tổng mức điểm 8.5, phần công nghệ tính tối đa 8 theo đề. N06 thuộc phần nâng cao, tối đa 1 điểm. T15 nằm ngoài tổ hợp hiện tại. Mức đạt thực tế phụ thuộc vào minh chứng và đánh giá của giảng viên.

Xem [hồ sơ nộp và danh sách việc cần hoàn thiện](../report/README.md) để chuẩn bị PDF báo cáo, mã nguồn và video demo.

Trong phần phân tích, mô tả rõ vai trò của YoloUNO, laptop Gateway và các ngoại vi để đối chiếu yêu cầu tích hợp nhiều thiết bị. T10 minh chứng thao tác giám sát và điều khiển. N06 minh chứng phát hiện và ghi nhận sự kiện.
