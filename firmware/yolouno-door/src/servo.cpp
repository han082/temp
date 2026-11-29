#include "servo.h"

// Chinh hai goc nay theo cach gan chot tren mo hinh.
const int GOC_MO = 160;
const int GOC_KHOA = 0;

static Servo servo;
static bool da_khoi_tao = false;
static servo_state trang_thai = servo_unknown;

// Chi khoi tao PWM mot lan. Chua gui lenh mo hoac khoa chot.
bool init_servo() {
    if (!da_khoi_tao) {
        servo.setPeriodHertz(50);
        servo.attach(servo_pin, 1000, 2000);
        da_khoi_tao = servo.attached();
    }
    return da_khoi_tao;
}

bool open_door() {
    if (!da_khoi_tao || !servo.attached()) {
        trang_thai = servo_unknown;
        return false;
    }
    servo.write(GOC_MO);
    trang_thai = servo_open;
    return true;
}

bool close_door() {
    if (!da_khoi_tao || !servo.attached()) {
        trang_thai = servo_unknown;
        return false;
    }
    // Ham nay chi quay chot. Noi goi phai kiem tra cua da khep truoc.
    servo.write(GOC_KHOA);
    trang_thai = servo_close;
    return true;
}

servo_state GET_servo_state() {
    // Trang thai lenh da gui, khong phai phan hoi vi tri co khi cua servo.
    return trang_thai;
}

