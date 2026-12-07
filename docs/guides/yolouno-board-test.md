# Test firmware tren YoloUNO that

Firmware hien co web AP va giao thuc Gateway Serial. Phan nay huong dan thu chu trinh cua qua web YoloUNO. Khong tu dong dao lenh theo chu ky; nguoi thu chu dong gui tung lenh. Moi task deu duoc tao trong `src/main.cpp`.

## 1. Chuan bi

- SG90 signal D2/GPIO5, Trigger D3/GPIO6, Echo D4/GPIO7, coi thu dong signal D5/GPIO8. Nguon va muc Echo theo [dau noi](wiring.md).
- Thu servo khi chua gan cung vao co cau de xac dinh goc mo/khoa; chinh GOC_MO/GOC_KHOA trong servo.cpp neu can. Khi boot, thu vien attach co the phat xung mac dinh truoc khi chu trinh xac nhan cua khep.
- Dat muc tieu truoc HC-SR04 khoang 5 cm de mo phong cua khep. Can giu duoi 7 cm lien tuc du 1 giay.
- De mo phong cua mo, dat muc tieu khoang 10–30 cm va kiem tra web hien **Cửa mở**. Neu mat Echo, web giu vi tri hop le gan nhat.

## 2. Nap va mo Serial

Terminal PowerShell tai thu muc goc BTL_IoT:

```powershell
$pioTool = "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe"
& $pioTool run -d firmware/yolouno-door -t upload
& $pioTool device monitor -b 115200
```

Neu nhieu cong COM, them `--upload-port COMx` vao lenh upload, `--port COMx` vao monitor. Dong monitor bang Ctrl+C truoc khi nap lai. Co the dung nut Upload/Monitor cua PlatformIO thay terminal. Neu chua thay log, nhan RESET sau khi mo monitor.

PlatformIO build firmware tu `firmware/yolouno-door/src/`.

## 3. Mo web tren YoloUNO

Dung Serial Monitor de dat PIN va xem SSID bang lenh `p` va `a` trong [huong dan Wi-Fi](yolouno-network-security.md). Ket noi vao AP, mo `http://192.168.4.1/` roi quan sat canh cua, chot va dong thong bao tren trang.

## 4. Thu ba truong hop

Truoc moi bai: dat muc tieu ~5 cm, doi web hien **Cua dang khoa**, roi bam **Mo cua**. De board tu khoa de do dung thoi gian.

### TH1: mo roi khep dung han

1. Bam **Mo cua**, thay chot da mo va servo rut chot.
2. Dua muc tieu ra 10–30 cm, thay canh cua dang mo.
3. Trong vong 60 giay, dua ve 5 cm va giu yen.
4. Sau khoang 1 giay: servo khoa lai va web het canh bao. Coi im trong suot luot mo.

### TH2: mo chot nhung khong keo cua

1. Giu muc tieu 5 cm, bam **Mo cua**.
2. Giu nguyen 5 cm, khong gui lenh khac.
3. Sau khoang 60 giay tinh tu luc mo chot: servo khoa lai, web hien chot da khoa, coi van im.

### TH3: keo cua ra nhung de qua han

1. Bam **Mo cua**, dua muc tieu ra 10–30 cm; doi web hien canh cua dang mo.
2. Giu hon 60 giay tinh tu luc phat hien cua mo.
3. Web bao **Cua mo qua lau**, servo van giu mo va coi phat 2 kHz theo nhip keu 500 ms, nghi 1 giay.
4. Dua ve 5 cm, giu du 1 giay: coi tat, khoa lai va web het canh bao. Lap lai luot mo de kiem tra moc 60 giay bat dau lai.

## 5. Thu cac dieu kien loi

- Khi `CUA_DANG_MO`, bam **Khoa cua**: tu choi khoa, servo khong dong chot.
- Doi web hien **Cửa mở**, roi lam mat Echo: web van hien **Cửa mở** va chot khong tu khoa. Phuc hoi muc tieu 5 cm: doi **Cửa đóng** sau 1 giay va kiem tra chot khoa theo chu trinh. Lam mat Echo lan nua: web van hien **Cửa đóng**.
- Dua ve 5 cm trong ngan hon 1 giay roi lai ra xa: khong duoc khoa.
- Bam lai **Mo cua** khi dang `CHO_MO`: khong reset timer cho mo 60 giay.
- Reboot khi muc tieu ngoai vung dong: khong tu gui lenh khoa tu chu trinh; vi tri co khi thuc te van can quan sat do thu vien servo co the phat xung mac dinh luc attach.

Ban test chua duoc chay tren board trong lan sua nay. Build thanh cong chi xac nhan code bien dich duoc. Ghi log va hanh vi servo thuc te cho tung bai.

## 6. Web va cau hinh Wi-Fi/PIN

Ban hien tai dung AP-only: PIN la mat khau Wi-Fi, vao dashboard HTTP truc tiep, khong con login web/ket noi Wi-Fi nha. Xem [huong dan network/security](yolouno-network-security.md) de dat PIN, ket noi AP bang PIN va vao dashboard/captive portal. 
