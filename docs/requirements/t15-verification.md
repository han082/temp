# Xác minh T15

Trạng thái: **BLOCKED: T15 verification** — đã có mô tả rubric, chưa có tài liệu cơ chế triển khai.

## Nguồn đã kiểm tra

`docs/references/ThongBao_BaiTapLon_IoT.docx`, mục 3.1, T15 (2.0 điểm):

> IoT Gateway trên CoreIOT đồng bộ với IoT Gateway local

T08 yêu cầu Gateway PC/Raspberry Pi tổng hợp dữ liệu, gửi CoreIOT, nhận lệnh rồi phân phối xuống thiết bị local. Vì vậy, chưa có cơ sở xem triển khai T08 là hoàn thành T15.

## Thông tin cần bổ sung

1. Tài liệu lab hoặc ví dụ chính thức cho “IoT Gateway trên CoreIOT”; phiên bản server đang dùng.
2. Loại entity/connector và công cụ phải sử dụng; giao thức, schema và cách xác thực.
3. “Đồng bộ” gồm telemetry, thiết bị con, attributes, trạng thái hay RPC; yêu cầu một/hai chiều và offline.
4. Bằng chứng giảng viên chấp nhận và điều kiện nhiều thiết bị: một board + laptop + ngoại vi có đủ không?

## Sơ đồ và mapping dự kiến, chưa xác nhận

`YoloUNO door-01 ↔ Local Gateway ↔ CoreIOT Gateway ↔ entity cửa`

`door-01` là ID local đề xuất, chưa phải entity CoreIOT. Phải xác minh quan hệ Gateway/thiết bị con, tên entity và cách định tuyến RPC trước khi cấu hình adapter.

## Điều kiện mở triển khai

Ghi nguồn tài liệu/link, yêu cầu đã được xác nhận, mapping, payload và quy trình demo. Sau đó mới triển khai adapter, kiểm thử telemetry và điều khiển hai chiều theo cơ chế xác nhận, kể cả mất mạng và trùng sự kiện. Hiện chưa cấu hình cloud và chưa đánh dấu T15 hoàn thành.
