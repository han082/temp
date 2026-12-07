#ifndef GLOBAL_H
#define GLOBAL_H

#include <Arduino.h>

#define servo_pin 5
#define trigger_pin 6
#define echo_pin 7
#define BUZZER_PIN 8

typedef enum { servo_close = 0, servo_open = 1, servo_unknown = 2 } servo_state;

// Cau hinh duoc dung chung boi cam bien va bo dieu khien cua.
// SSID dung chung cho security (tao khoa Wi-Fi) va network (phat AP).
extern const char *const FIRMWARE_VERSION;
String ten_wifi_ap();
extern const char *const AP_WEB_IP;
extern const float NGUONG_DONG_CM;
extern const unsigned long CHU_KY_SIEU_AM_MS;
extern const unsigned long XAC_NHAN_DONG_MS;
extern const unsigned long DU_LIEU_CU_MS;
extern const unsigned long ECHO_TIMEOUT_US;

enum class vi_tri_cua { chua_biet, mo, dong };

struct du_lieu_sieu_am {
  float khoang_cach;
  bool da_dong;
  unsigned long thoi_diem;
  vi_tri_cua vi_tri_gan_nhat;
};
extern du_lieu_sieu_am ket_qua_sieu_am;
extern portMUX_TYPE khoa_sieu_am;
// Mau cu/loi tra khoang cach -1 va da_dong=false, giu vi tri gan nhat.
du_lieu_sieu_am lay_du_lieu_sieu_am();
const char *ten_vi_tri_cua(vi_tri_cua vi_tri);
extern const unsigned long CHO_MO_CUA_MS;
extern const unsigned long CUA_MO_TOI_DA_MS;

typedef enum {
  cua_khoi_tao,
  cua_da_khoa,
  cua_cho_mo,
  cua_dang_mo,
  cua_mo_qua_lau,
  cua_loi_servo,
  cua_loi_task
} door_state;

// Chi control_door.cpp cap nhat; UI/task khac co the doc.
extern door_state trang_thai_cua;
extern bool canh_bao_cua_mo_lau;
extern bool loi_cam_bien;

// Lenh web duoc giu ngan de task cua nhan.
bool gui_lenh_tu_web(bool mo);
bool nhan_duoc_lenh_web(bool &mo);
bool bat_dau_vong_cua();
void ket_thuc_vong_cua();
bool vao_che_do_ota();
void roi_che_do_ota();
bool dang_ota();

struct tinh_trang_gateway {
  bool da_nhan;
  bool online;
  unsigned long tuoi_ms;
};
extern const unsigned long GATEWAY_TIMEOUT_MS;
void nhan_heartbeat_gateway();
tinh_trang_gateway lay_trang_thai_gateway();

struct tinh_trang_cua {
  door_state trang_thai;
  bool canh_bao;
  bool loi_cam_bien;
  servo_state chot;
};
// Task cua xuat ban ket qua; web/Serial lay ban sao de doc.
void cap_nhat_trang_thai_cua(servo_state chot = servo_unknown);
const char *ten_trang_thai_cua(door_state trang_thai);
tinh_trang_cua lay_trang_thai_cua();

// Metadata lenh mo va 5 lan mo chot thanh cong gan nhat de hien thi web.
struct thong_tin_mo_cua {
  char ly_do[24];
  char doi_tuong[64];
};
struct ban_ghi_mo_cua {
  uint64_t timestamp_ms;
  unsigned long uptime_ms;
  thong_tin_mo_cua thong_tin;
};
ban_ghi_mo_cua tao_ban_ghi_mo_cua(const thong_tin_mo_cua &thong_tin);
void ghi_lich_su_mo_cua(const ban_ghi_mo_cua &ban_ghi);

// Luu flash va dong bo Gateway. Ban ghi chua ro ket qua khong duoc tinh la mo thanh cong.
enum ket_qua_su_kien { su_kien_chua_ro = 0, su_kien_thanh_cong = 1, su_kien_that_bai = 2 };
enum hanh_dong_cua : uint8_t { hanh_dong_mo = 0, hanh_dong_khoa = 1 };
struct su_kien_cua {
  uint64_t so_thu_tu;
  ban_ghi_mo_cua du_lieu;
  ket_qua_su_kien ket_qua;
  hanh_dong_cua hanh_dong;
};
struct tinh_trang_luu_tru {
  bool san_sang;
  bool loi;
  bool day;
  unsigned cho_dong_bo;
  unsigned suc_chua;
  uint64_t so_bi_ghi_de;
};
String ma_thiet_bi();
// Nap tu NVS trong setup, khong thay doi khi cac task da chay.
extern uint64_t ma_nhat_ky;
void tao_ma_su_kien(uint64_t so_thu_tu, char ma[64]);
unsigned doc_lich_su_mo_cua(ban_ghi_mo_cua ket_qua[5]);
// Mot lenh Gateway dang cho xu ly. Chi task cua duoc dieu khien servo.
struct lenh_gateway {
  char id[33];
  uint32_t so_thu_tu;
  bool mo;
  thong_tin_mo_cua thong_tin;
  unsigned long nhan_luc;
};
struct ket_qua_gateway {
  char id[33];
  bool thanh_cong;
  char ma[32];
  door_state trang_thai;
};
bool gui_lenh_gateway(const lenh_gateway &lenh);
bool lay_lenh_gateway(lenh_gateway &lenh);
void tra_ket_qua_gateway(const ket_qua_gateway &ket_qua);
bool lay_ket_qua_gateway(ket_qua_gateway &ket_qua);

#endif
