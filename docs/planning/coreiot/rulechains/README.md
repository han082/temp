# T12 và T13 trên CoreIOT

YoloUNO báo cửa mở lâu sau **60 giây kể từ khi phát hiện cánh cửa được kéo ra**. Gateway gửi cờ `door_held_open` qua MQTT. CoreIOT dùng cờ này để tạo hoặc kết thúc cảnh báo `DOOR_HELD_OPEN`.

## T12 — Cảnh báo cửa mở lâu

Trước khi chỉnh Rule Chain, chạy Gateway, cắm YoloUNO và vào **Devices → Smart_Door_Device → Latest telemetry**. Khi cảm biến xác nhận cửa đã khép, kiểm tra `device_online=true`, `door_held_open=false`, `closed_confirmed=true` và `sensor_error=false`.

1. Mở **Rule Chains → Root Rule Chain**. Thêm node **Switch** trong nhóm **Filter**, đặt tên **Kiểm tra cửa mở lâu** và chọn **JavaScript**.
2. Dán đoạn dưới vào phần thân hàm. Tên `Smart_Door_Device` là thiết bị CoreIOT đang dùng trên dashboard. Với Rule Chain đã có, cập nhật phần script lọc cửa mở lâu trong node đang dùng.

   ```js
   if (metadata.deviceName !== 'Smart_Door_Device' || msg.device_online !== true) {
     return [];
   }
   if (msg.door_held_open === true) {
     return ['MoLau'];
   }
   if (msg.door_held_open === false && msg.closed_confirmed === true && msg.sensor_error === false) {
     return ['DaKhep'];
   }
   return [];
   ```

3. Kéo từ đầu ra bên phải **Message Type Switch** tới đầu vào bên trái **Kiểm tra cửa mở lâu**. Trong hộp thoại thêm đường nối, chọn **Post telemetry**. Giữ đường lưu **Save Timeseries** và đường RPC đang dùng.
4. Thêm **Create alarm** trong nhóm **Action**, đặt tên **Tạo cảnh báo cửa mở lâu**. Tắt **Use message alarm data** để điền **Alarm type** là `DOOR_HELD_OPEN` và chọn **Alarm severity → Warning**. Giữ phần **Alarm details** mặc định. Sau khi thêm node, nối từ **Kiểm tra cửa mở lâu** sang node này và nhập tên đường `MoLau`.
5. Thêm **Clear alarm** trong nhóm **Action**, đặt tên **Xóa trạng thái cảnh báo cửa mở lâu** và nhập cùng **Alarm type**. Nối đường `DaKhep` từ **Kiểm tra cửa mở lâu** sang **Clear alarm**. Bấm **Apply changes** hoặc **Save** trên trang Rule Chain sau khi nối xong cả ba đường.
6. Test T12 một lượt để tạo loại alarm. Khép cửa và đợi alarm chuyển sang **Cleared** trước khi test thông báo T13.

[Rule Engine CoreIOT](https://coreiot.io/docs/gioi-thieu-rule-engine-2/) · [Node Switch](https://thingsboard.io/docs/reference/rule-engine/nodes/filter/switch/) · [Create alarm](https://thingsboard.io/docs/reference/rule-engine/nodes/action/create-alarm/) · [Clear alarm](https://thingsboard.io/docs/reference/rule-engine/nodes/action/clear-alarm/)

## T13 — Thông báo trên CoreIOT

1. Vào **Notification Center → Templates → Add template**. Chọn **Type → Alarm** và **Delivery method → Web**. Đặt tên mẫu **Smart Door – Cửa mở lâu**.
2. Điền **Subject** là `Cửa mở quá 60 giây` và **Message** là `Cửa đang mở quá lâu. Vui lòng khép cửa.` rồi lưu mẫu.
3. Vào **Notification Center → Rules → Add rule**. Đặt tên **Smart Door – Báo cửa mở lâu**, chọn **Trigger → Alarm**, dùng mẫu vừa tạo và chọn tài khoản demo ở nhóm người nhận đầu tiên. Có thể chọn **Tenant administrators** khi nhóm đó gồm tài khoản demo. Nếu cần tạo nhóm riêng, dùng **Notification Center → Recipients → Add recipients → Platform users** và chọn bộ lọc chứa tài khoản demo.
4. Bấm **Next**, chọn **Alarm type list → DOOR_HELD_OPEN** và **Notify on → Alarm created**, rồi lưu và bật rule. Nếu danh sách chưa hiện loại cảnh báo, tạo một cảnh báo thử bằng T12 rồi mở lại danh sách.
5. Bắt đầu một chu kỳ mở cửa mới để tạo alarm sau khi rule đã bật. Xem thông báo bằng đúng tài khoản thuộc nhóm người nhận ở **Inbox** hoặc biểu tượng chuông.

[Notification Center](https://thingsboard.io/docs/user-guide/notifications/) · [Alarm trigger](https://thingsboard.io/docs/reference/notification-system/rule-triggers/#alarm)

## Dữ liệu cho cảnh báo sai PIN Gateway

Sau lần nhập sai thứ 5 liên tiếp, Gateway chặn đăng nhập 30 giây và ghi một sự kiện vào SQLite. Gateway đang ở chế độ Serial gửi sự kiện qua MQTT bằng outbox hiện có. Những yêu cầu đến trong thời gian chặn vẫn trả HTTP 429 và giữ nguyên bản ghi của đợt đó.

| Telemetry | Giá trị |
| --- | --- |
| `event_type` | `PIN_LOCKOUT` |
| `event_result` | `LOCKED_OUT` |
| `event_id` | ID của đợt chặn, giữ nguyên khi MQTT gửi lại |
| `event_time_ms` | Thời điểm Gateway bắt đầu chặn |

Rule Chain có thể lọc theo `msg.event_type === 'PIN_LOCKOUT'`. Sự kiện phát sinh từ trang đăng nhập Gateway, nên vẫn hợp lệ khi YoloUNO mất Serial. Sau khi khởi động lại Gateway với mã mới, vào **Devices → Smart_Door_Device → Latest telemetry** để kiểm tra `event_type` ngay sau lần sai thứ 5. Trong bảng lịch sử, chọn hàng có `PIN_LOCKOUT` để xác nhận mỗi đợt chỉ có một mã sự kiện.

## Kiểm thử và minh chứng

| Thao tác trên mạch | Kết quả cần thấy |
| --- | --- |
| Mở chốt, kéo cánh cửa ra và giữ mở hơn 60 giây | `door_held_open=true` xuất hiện trong **Latest telemetry**. `DOOR_HELD_OPEN` chuyển sang **Active** trong **Alarms Table**. |
| Giữ cửa mở thêm vài lần gửi trạng thái | Alarm hiện tại được cập nhật. Rule T13 gửi thông báo lúc alarm được tạo. Tài khoản demo thấy thông báo trong **Inbox** hoặc biểu tượng chuông. |
| Khép cửa | Sau khi mạch xác nhận cửa đã khép và gửi trạng thái mới, alarm chuyển sang **Cleared**. |
| Cảm biến lỗi sau khi alarm đã bật | Dashboard có thể giữ vị trí cửa cuối cùng. Alarm vẫn **Active** cho đến khi mạch xác nhận cửa đã khép. |
| Mở chốt rồi để cánh cửa khép | YoloUNO có thể tự khóa sau thời gian chờ kéo cửa. T12 không tạo alarm cửa mở lâu trong trường hợp này. |

Lưu ảnh Rule Chain và cảnh báo **Active → Cleared** cho T12, cùng ảnh thông báo trong **Inbox** cho T13.

Nếu **Latest telemetry** vẫn là `door_held_open=false` sau khi cửa đã mở hơn 60 giây, kiểm tra thẻ **Cánh cửa** và dấu thời gian của telemetry. Nếu cờ đã lên `true` mà **Alarms Table** trống, kiểm tra **Devices → Smart_Door_Device → Alarms** để phân biệt lỗi cấu hình Rule Chain với lỗi lọc trên widget. Nếu alarm đã được tạo mà chưa có thông báo, kiểm tra tài khoản nhận, mẫu **Web**, và tạo một alarm mới sau khi rule T13 đã bật.

## Thông báo cập nhật firmware thành công

Khi OTA được gán từ CoreIOT, Gateway gửi `fw_install_completed=true` cùng `fw_state=UPDATED` và `target_fw_version` sau khi YoloUNO khởi động vào phân vùng mới và báo đúng phiên bản đích. Nếu Gateway kết nối lại và thấy board đã chạy đúng bản được gán, Gateway chỉ đồng bộ trạng thái `UPDATED`.

1. Vào **Notification Center → Templates → Add template**. Chọn **Type → Rule node**, **Delivery method → Web**, rồi đặt tên **Smart Door – OTA thành công**. Điền **Subject** là `Cập nhật firmware thành công` và **Message** là `YoloUNO đã khởi động và đang chạy firmware ${target_fw_version}.`
2. Mở **Root Rule Chain**. Từ **Message Type Switch**, giữ đường **Post telemetry → Save Timeseries** và thêm một đường **Post telemetry** song song sang node **Filter → Script**. Đặt tên **Kiểm tra OTA thành công**, chọn **JavaScript** và dán phần thân hàm bên dưới.
3. Thêm node **Send notification** trong nhóm **External**. Chọn mẫu vừa tạo và nhóm người nhận có tài khoản demo. Nối đường **True** từ **Kiểm tra OTA thành công** đến node gửi thông báo, rồi lưu Rule Chain.

```javascript
return metadata.deviceName === "Smart_Door_Device" &&
       msg.fw_state === "UPDATED" &&
       msg.fw_install_completed === true;
```

Khởi động lại Gateway để nạp code mới. Gán gói OTA mới hơn phiên bản đang chạy, rồi xem `fw_install_completed` trong **Latest telemetry** và mở chuông thông báo sau khi board khởi động lại. Quy tắc gửi thông báo khi nhận bản tin `UPDATED` có `fw_install_completed=true` của lần cài đó.

[Node Send notification](https://thingsboard.io/docs/reference/rule-engine/nodes/external/send-notification/) · [Biến mẫu thông báo](https://thingsboard.io/docs/reference/notification-system/template-parameters/)
