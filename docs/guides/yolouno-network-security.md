# YoloUNO: AP-only, PIN la mat khau Wi-Fi

Thiet ke moi: Gateway giao tiep board qua USB Serial. Wi-Fi YoloUNO chi phat AP de dien thoai vao dashboard; khong ket noi router nha. Quyen truy cap web duoc cap boi viec ket noi vao AP WPA2 bang PIN, khong yeu cau dang nhap web lan hai.

## Su dung sau khi nap

1. Mo Serial 115200. Dat lai PIN mot lan cho thiet ke moi: go `p` lien voi 8..32 chu so va Enter. Khong co PIN mac dinh. PIN cu trong bo kiem tra web khong the tu chuyen thanh khoa Wi-Fi, nen can nhap lai qua USB.
2. Gui `a` va Enter de xem SSID `SmartDoor-...` va dia chi web. Khong in lai PIN.
3. Tren dien thoai, ket noi SSID do va nhap **chinh PIN** vao o mat khau Wi-Fi.
4. DNS captive portal tro cac ten mien ve board; cac URL tham do Android/iOS/Windows duoc redirect ve dashboard.
5. Dien thoai co the tu hien cua so/thong bao “Dang nhap Wi-Fi”. Neu khong, giu ket noi vao mang khong co Internet va mo **http://192.168.4.1/** trong trinh duyet. Khong dung HTTPS: ban nay khong truyen PIN tren web va khong can cai chung chi.
6. Vao thang dashboard. Khong con trang PIN web, logout hay cai Wi-Fi nha. Nut mo/khoa web da noi vao cung chu trinh cua; khong phu thuoc Gateway.

Chua dat PIN thi khong phat AP mo. Doi PIN qua USB se ngat cac thiet bi AP cu, doi khoa Wi-Fi va cho ket noi lai bang PIN moi. Neu dien thoai da luu PIN cu, quen mang/nhap lai mat khau.

## Cach luu PIN

`security.cpp` suy ra khoa WPA2 bang PBKDF2-HMAC-SHA1(PIN, SSID, 4096, 32 byte), luu khoa 64 ky tu hex va version trong mot NVS blob. Dien thoai nhap PIN cung suy ra cung khoa. Khong luu PIN dang chu ro, khong luu session web nua.

Khoa WPA2 nay van la secret cap quyen vao mang: khong in/tra qua API. Chua co flash encryption/secure boot. Toan bo nguoi biet PIN duoc xem dashboard; day la chu y cua thiet ke AP-only. API mo/khoa chi nhan JSON POST voi header X-SmartDoor: 1, Host/Origin hop le; khong bat CORS. Quyen dieu khien la quyen da vao duoc AP bang PIN.

## File va luong chay

- `main.cpp`: khoi tao Security, tao task cam bien/cua/Serial/web. Khong doi task dieu khien cua da test on.
- `security.h/.cpp`: luu/cap nhat khoa Wi-Fi tu PIN va version; khong con login/session web.
- `global.h/.cpp`: SSID AP chung, IP dashboard va cac du lieu cua dung chung.
- `wifi_ap.h/.cpp`: AP-only WPA2, cap nhat AP khi version PIN doi, DNS wildcard captive portal. Khong STA, reconnect router, hay luu Wi-Fi nha.
- `webserver.cpp`: HTTP port 80, GET dashboard/CSS/JS/status, POST /api/command va redirect cac probe captive portal. API login/logout/network cu khong con; API khong ton tai tra 404.
- `web/index.html`, `web/style.css`, `web/app.js`: dashboard chay tren YoloUNO.
- `tools/embed_web.py`: chi nhung UI gzip; khong tao/nhung chung chi hay private key.

## Kiem thu

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe" run -d firmware/yolouno-door -j 8
```

Da kiem tra: build, UI khong con login/cai Wi-Fi, vao dashboard truc tiep, canh bao/mat ket noi; khoa WPA2 khop reference PBKDF2, PIN sai dinh dang bi tu choi, luu that bai giu khoa cu.

Chua thu radio/DNS/tu dong mo trang tren board/phone trong lan sua nay. Can thu: PIN dung/sai khi vao Wi-Fi; captive popup va truy cap thu cong; reboot giu khoa; doi PIN ngat clients va ket noi lai bang PIN moi; chu trinh cua van dung trong ca ba tinh huong. Cach tu hien portal phu thuoc OS, private DNS/VPN va tuy chon mang cua dien thoai; khong cam ket tu dong mo tren moi may. Khong redirect duoc trang HTTPS bat ky bang DNS HTTP.

## Dashboard thiet bi va Gateway

- Bang tinh trang: firmware, Gateway, RAM con trong, so thiet bi dang ket noi AP.
- Gateway co ba trang thai: WAITING (chua nhan heartbeat), ONLINE (nhan trong 10 giay), OFFLINE (da tung nhan nhung qua 10 giay).
- Chi cam USB/chi co nguon khong du de ket luan Gateway dang chay. Chuong trinh Gateway can gui moi khoang 3 giay mot dong JSON qua Serial:

```json
{"type":"heartbeat"}
```

Moi ban tin ket thuc bang newline. Task GatewaySerial la noi doc Serial duy nhat va cung xu ly hai lenh cai dat AP `p`/`a`. Da co lenh OPEN/CLOSE va command_result; xem [Gateway Serial](yolouno-gateway-serial.md). Da co dong bo lich su flash va ACK; xem huong dan Gateway Serial.

Co the thu thu cong: gui dong JSON tren trong Serial Monitor, xem Gateway ONLINE; ngung gui hon 10 giay -> OFFLINE. Chua gui lan nao -> WAITING. Board tra heartbeat_ack; cac dong log khong phai JSON can duoc Gateway bo qua.

Web mo/khoa gui yeu cau qua global de ControlDoor task xu ly, khong goi servo truc tiep. API tra REQUESTED/202 la da tiep nhan, khong xac nhan chot co khi. Khong tu retry khi timeout. Khoa can CLOSED du 1 giay tai API va duoc task cua kiem tra lai. Gateway OFFLINE khong vo hieu hoa dieu khien local neu nhat ky con cho va khong bi loi. Lenh web duoc giu 200 ms; gioi han nhan lenh web moi 500 ms.

Bai thu chi cap nguon: dat PIN truoc, rut laptop/Gateway, cap nguon phu hop cho board/servo, ket noi dien thoai vao AP bang PIN, mo dashboard va thu ba chu trinh cua bang nut web.

## Bang tinh trang va lich su moi

UI giu RAM, so thiet bi dang ket noi, Gateway va them firmware version; bo dong YoloUNO, cam bien, uptime va heartbeat gan nhat khoi giao dien. Du lieu chan doan co the van ton tai trong API.

Lich su giu 5 lan gui lenh mo chot thanh cong, moi nhat o tren, co ban sao RAM va duoc khoi phuc tu nhat ky NVS sau reboot. Khong ghi lai cho lenh trung/chu trinh dang mo va khong ghi thanh cong khi servo tra loi. Nguon web local sau khi vao AP bang PIN ghi PIN. FACEID/COREIOT/GATEWAY nhan metadata tu lenh Serial; board khong tu nhan dien khuon mat hay nhan RPC CoreIOT. FACEID giu ten; cac nguon khac doi tuong la `unknow`.

Gateway co the gui heartbeat kem `unix_time` (epoch UTC giay) de dong bo dong ho, vi du field duoc tao tu thoi gian that cua laptop. Chua co gio that thi ban ghi timestamp null va UI hien “Chua dong bo gio”; khong lay uptime/gio trinh duyet lam gio mo tren board. Ban ghi truoc khi dong bo khong duoc tu gan gio gia sau do. UI doi timestamp sang mui gio Viet Nam.

Nhat ky giu toi da 32 su kien chua ACK. Day/loi flash thi chan luot mo moi, van khoa khi cua khep. Xem [Gateway Serial](yolouno-gateway-serial.md) ve gioi han, phuc hoi va cach test.
