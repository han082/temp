# CoreIOT cho Smart Door

Gateway dùng MQTT cho telemetry và RPC hai chiều. SQLite outbox lưu các sự kiện chờ gửi. Cần cấu hình tài khoản, dashboard, RuleChain và người nhận trong tenant của nhóm để nghiệm thu.

## Kết nối

Thêm vào gateway/.env rồi khởi động lại. Dùng hostname, cổng và device access token do tenant cấp.

```dotenv
SMART_DOOR_COREIOT_MQTT_TLS=1
SMART_DOOR_COREIOT_HOST=
SMART_DOOR_COREIOT_PORT=
SMART_DOOR_COREIOT_TOKEN=
SMART_DOOR_COREIOT_CA=
SMART_DOOR_COREIOT_RPC=0
SMART_DOOR_COREIOT_CHILD=
```

- MQTT mặc định dùng TLS cổng 8883 và kiểm tra chứng chỉ, hostname. Điền CA nếu tenant dùng CA riêng.
- Ví dụ chính thức của app.coreiot.io dùng MQTT cổng 1883. Chọn cổng 1883 và đặt SMART_DOOR_COREIOT_MQTT_TLS=0 nếu muốn dùng broker MQTT không mã hóa. Kết nối đó truyền device token và dữ liệu không mã hóa.
- MQTT với CHILD rỗng dùng Device API v1/devices/me. Điền tên thiết bị con thì dùng Gateway API v1/gateway và token entity Gateway. Tên phải khớp entity nhận RPC. Chỉ bật RPC=1 khi quyền tài khoản chủ nhà trên tenant đã được thiết lập.
- RPC điều khiển thật chỉ ở chế độ serial. Mất cloud vẫn xử lý local. Outbox chỉ đánh dấu gửi khi MQTT QoS 1 nhận PUBACK. Kiểm tra riêng Rule Chain và dữ liệu được lưu trong tenant.

Tham khảo [kết nối CoreIOT](https://coreiot.io/docs/ket-noi-va-gui-du-lieu/), [RPC CoreIOT](https://coreiot.io/docs/dieu-khien-thiet-bi-voi-rpc/) và [Gateway MQTT RPC](https://thingsboard.io/docs/reference/gateway-api/rpc/).

## Dashboard và RPC

1. Tạo dashboard, chọn dữ liệu từ entity thiết bị hoặc thiết bị con. Thêm Latest values cho gateway_online, device_online, lock_state, door_state và sensor_error.
2. Thêm opened, failed, unconfirmed và time series cho event_id, event_type, event_result, event_action, event_method. opened đếm lượt mở chốt được driver thực thi. event_time_known=false nghĩa là giờ thực của sự kiện chưa được đồng bộ.
3. Thêm bảng alarm. Làm theo [CoreIOT Dashboard](https://coreiot.io/docs/tong-quan-ve-dashboard/).
4. Thêm [Toggle button có sẵn của CoreIOT](dashboards/README.md) và chọn cùng thiết bị với thẻ Chốt cửa.
5. Thêm **Value Card** cho **Phiên bản firmware**. Chọn thiết bị `Smart_Door_Device` và khóa telemetry `current_fw_version`.

Gateway gửi `door_action` khoảng 5 giây một lần. Cánh cửa đã khép và chốt đã khóa cho phép nút **Mở cửa** (`UNLOCK`). Cánh cửa đã khép và chốt đã mở cho phép nút **Khóa cửa** (`LOCK`). Nút bị vô hiệu khi nhận `DISABLED` hoặc chưa có giá trị hợp lệ. Gateway kiểm tra lại trạng thái Serial trước khi chuyển lệnh xuống YoloUNO.

Toggle Button gửi RPC một chiều với method `unlock` hoặc `lock`, UUID mới và hạn 45 giây. Thẻ **Chốt cửa** hiển thị kết quả dựa trên trạng thái YoloUNO báo về.

```json
{"method":"unlock","params":{"command_id":"UUID-MOI","expires_at":"ISO-8601"}}
```

Gateway loại lệnh quá hạn, retained, sai thiết bị con và xung đột ID. Người gửi RPC được kiểm soát bằng ACL tenant.

## RuleChain và thông báo

Làm [T12 và T13 cho cửa mở quá lâu](rulechains/README.md) trước. Các cảnh báo khác có thể dùng dữ liệu sau.

| Điều kiện | Tên alarm |
|---|---|
| gateway_online=true và device_online=false | DEVICE_DISCONNECTED |
| sensor_error=true | DOOR_SENSOR_ERROR |

### Khi Gateway ngừng gửi dữ liệu

Các widget Latest values giữ bản tin cuối. Gateway gửi bản tin offline khi tắt bình thường. CoreIOT có thể tự cập nhật dashboard bằng **Inactivity Event** khi mất mạng hoặc mất nguồn.

1. Mở **Devices → Smart_Door_Device → Attributes → Server attributes**, thêm thuộc tính kiểu số nguyên `inactivityTimeout`, giá trị `60000` (60 giây). CoreIOT phát sự kiện theo chu kỳ kiểm tra của máy chủ. [Cơ chế inactivity](https://thingsboard.io/docs/user-guide/connectivity-status/#inactivity-detection)
2. Trong **Root Rule Chain**, nối **Message Type Switch → Inactivity Event → Script** (nhóm **Filter**), chọn **JavaScript**. Dán đoạn dưới rồi nối đầu ra **True** sang node **Script** (nhóm **Transformation**).

   ```js
   return metadata.deviceName === 'Smart_Door_Device';
   ```

3. Trong node **Script** (Transformation), chọn **JavaScript** và dán đoạn dưới. Nối đầu ra **Success** vào node **Save Timeseries** đang dùng. Giữ nguyên các kết nối **Post telemetry** và RPC. Khi Gateway chạy lại, bản tin trạng thái mới sẽ cập nhật các thẻ và nút điều khiển. [Script Transformation](https://thingsboard.io/docs/reference/rule-engine/nodes/transformation/script/) · [Save Time Series](https://thingsboard.io/docs/reference/rule-engine/nodes/action/save-timeseries/)

   ```js
   return {
     msg: {
       gateway_online: false,
       device_online: false,
       door_action: 'DISABLED',
       closed_confirmed: false
     },
     metadata: metadata,
     msgType: 'POST_TELEMETRY_REQUEST'
   };
   ```

4. Chạy Gateway cho đến khi dashboard nhận trạng thái mới. Tắt Gateway hoặc ngắt mạng rồi kiểm tra hai thẻ kết nối hiển thị **Chưa kết nối** và nút điều khiển bị vô hiệu. Rule Chain cập nhật các khóa kết nối, điều khiển và xác nhận cửa khép.

## Kiểm tra nghiệm thu

- Telemetry xuất hiện đúng entity, board báo online.
- Tắt mạng, mở local, bật lại và kiểm tra event ID gửi bù.
- RPC mới có kết quả. Lệnh quá hạn bị từ chối.
- Mở lâu hoặc ngắt USB và kiểm tra alarm cùng thông báo thực tế.
- Cấu hình demo dùng Device API với `SMART_DOOR_COREIOT_CHILD` để trống. Xem [bảng rubric](../../requirements/rubric-evidence.md) để đối chiếu tổ hợp tính điểm hiện tại.
