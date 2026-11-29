# Nút điều khiển trên CoreIOT

Mở **Smart Door → Edit → Add widget**, tìm **Toggle button** và chọn **Target device** là thiết bị đang cấp dữ liệu cho thẻ **Chốt cửa**.

| Ô trong Behavior | Giá trị |
| --- | --- |
| **Initial state** | **Get time series**, key `door_action`, Checked khi bằng chuỗi `LOCK` |
| **Disabled state** | **Get time series**, key `door_action`, **Condition → Function** với `return data !== 'LOCK' && data !== 'UNLOCK';` |
| **Check (ON)** | **Execute RPC**, Method `unlock`, **Parameters → Function** |
| **Uncheck (OFF)** | **Execute RPC**, Method `lock`, **Parameters → Function** |

Dán đoạn này vào ô **Parameters → Function** của cả hai RPC.

```js
var id = 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (character) {
  var digit = Math.floor(Math.random() * 16);
  return (character === 'y' ? 8 + digit % 4 : digit).toString(16);
});
return {
  command_id: id,
  expires_at: new Date(Date.now() + 45000).toISOString()
};
```

Trong **Button Appearance**, đặt nhãn **Unchecked** là **Mở cửa**, **Checked** là **Khóa cửa**. Bấm **Add**, lưu dashboard và thử trong chế độ xem.

Gateway phải đang chạy và gửi `door_action` trong **Devices → Latest telemetry**. Với `UNLOCK`, nút thể hiện **Mở cửa**. Với `LOCK`, nút thể hiện **Khóa cửa**. Với `DISABLED`, nút mờ.

[Các tùy chọn của Toggle Button](https://thingsboard.io/docs/reference/widgets/buttons/toggle-button/)
