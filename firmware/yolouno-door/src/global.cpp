#include "global.h"
#include <time.h>
#include <sys/time.h>
#ifndef SMART_DOOR_FIRMWARE_VERSION
#define SMART_DOOR_FIRMWARE_VERSION "0.8.2-ota"
#endif
const char *const FIRMWARE_VERSION = SMART_DOOR_FIRMWARE_VERSION;
const char *const AP_WEB_IP = "192.168.4.1";
String ten_wifi_ap() {
  return "SmartDoor-" + String(uint32_t(ESP.getEfuseMac() >> 24), HEX);
}

const float NGUONG_DONG_CM = 7.0f;
const unsigned long CHU_KY_SIEU_AM_MS = 100;
const unsigned long XAC_NHAN_DONG_MS = 1000;
const unsigned long DU_LIEU_CU_MS = 250;
const unsigned long ECHO_TIMEOUT_US = 25000;

du_lieu_sieu_am ket_qua_sieu_am = {-1, false, 0, vi_tri_cua::chua_biet};
portMUX_TYPE khoa_sieu_am = portMUX_INITIALIZER_UNLOCKED;

du_lieu_sieu_am lay_du_lieu_sieu_am() {
  portENTER_CRITICAL(&khoa_sieu_am);
  du_lieu_sieu_am du_lieu = ket_qua_sieu_am;
  portEXIT_CRITICAL(&khoa_sieu_am);
  if (du_lieu.khoang_cach < 0 || millis() - du_lieu.thoi_diem > DU_LIEU_CU_MS) {
    du_lieu.khoang_cach = -1;
    du_lieu.da_dong = false;
  }
  return du_lieu;
}

const char *ten_vi_tri_cua(vi_tri_cua vi_tri) {
  switch (vi_tri) {
  case vi_tri_cua::mo:
    return "OPEN";
  case vi_tri_cua::dong:
    return "CLOSED";
  default:
    return "UNKNOWN";
  }
}

const unsigned long CHO_MO_CUA_MS = 60000;
const unsigned long CUA_MO_TOI_DA_MS = 60000;

door_state trang_thai_cua = cua_khoi_tao;
bool canh_bao_cua_mo_lau = false;
bool loi_cam_bien = false;

static bool web_da_gui = false, web_mo = false;
static unsigned long web_gui_luc = 0;
static portMUX_TYPE khoa_lenh = portMUX_INITIALIZER_UNLOCKED;
static bool vong_cua_dang_chay = false, ota_dang_chay = false;
static portMUX_TYPE khoa_trang_thai = portMUX_INITIALIZER_UNLOCKED;
static tinh_trang_cua ban_sao_trang_thai = {cua_khoi_tao, false, false, servo_unknown};

bool nhan_duoc_lenh_web(bool &mo) {
  portENTER_CRITICAL(&khoa_lenh);
  const bool co_lenh = web_da_gui && millis() - web_gui_luc < 200;
  mo = web_mo;
  portEXIT_CRITICAL(&khoa_lenh);
  return co_lenh;
}
void cap_nhat_trang_thai_cua(servo_state chot) {
  // Chi task control_door goi ham nay.
  tinh_trang_cua moi = {trang_thai_cua, canh_bao_cua_mo_lau, loi_cam_bien, chot};
  portENTER_CRITICAL(&khoa_trang_thai);
  ban_sao_trang_thai = moi;
  portEXIT_CRITICAL(&khoa_trang_thai);
}
tinh_trang_cua lay_trang_thai_cua() {
  portENTER_CRITICAL(&khoa_trang_thai);
  tinh_trang_cua ket_qua = ban_sao_trang_thai;
  portEXIT_CRITICAL(&khoa_trang_thai);
  return ket_qua;
}

const char *ten_trang_thai_cua(door_state t) {
  switch (t) {
  case cua_khoi_tao:
    return "KHOI_TAO";
  case cua_da_khoa:
    return "DA_KHOA";
  case cua_cho_mo:
    return "CHO_MO";
  case cua_dang_mo:
    return "CUA_DANG_MO";
  case cua_mo_qua_lau:
    return "CUA_MO_QUA_LAU";
  case cua_loi_servo:
    return "LOI_SERVO";
  case cua_loi_task:
    return "LOI_TASK";
  }
  return "KHONG_XAC_DINH";
}

bool gui_lenh_tu_web(bool mo) {
  portENTER_CRITICAL(&khoa_lenh);
  if (ota_dang_chay || (web_da_gui && millis() - web_gui_luc < 500)) {
    portEXIT_CRITICAL(&khoa_lenh);
    return false;
  }
  web_da_gui = true;
  web_mo = mo;
  web_gui_luc = millis();
  portEXIT_CRITICAL(&khoa_lenh);
  return true;
}

const unsigned long GATEWAY_TIMEOUT_MS = 10000;
static portMUX_TYPE khoa_gateway = portMUX_INITIALIZER_UNLOCKED;
static bool gateway_da_nhan = false;
static unsigned long gateway_luc_nhan = 0;
void nhan_heartbeat_gateway() {
  portENTER_CRITICAL(&khoa_gateway);
  gateway_da_nhan = true;
  gateway_luc_nhan = millis();
  portEXIT_CRITICAL(&khoa_gateway);
}
tinh_trang_gateway lay_trang_thai_gateway() {
  portENTER_CRITICAL(&khoa_gateway);
  bool da_nhan = gateway_da_nhan;
  unsigned long luc_nhan = gateway_luc_nhan;
  portEXIT_CRITICAL(&khoa_gateway);
  unsigned long tuoi = da_nhan ? millis() - luc_nhan : 0;
  return {da_nhan, da_nhan && tuoi < GATEWAY_TIMEOUT_MS, tuoi};
}

// Hop thu chi giu mot lenh; chi mo lai khi Serial da doc ket qua.
static lenh_gateway hop_thu_gateway{};
static ket_qua_gateway ket_qua_lenh_gateway{};
static bool gateway_ban = false, gateway_co_lenh = false, gateway_co_ket_qua = false;
bool bat_dau_vong_cua() {
  portENTER_CRITICAL(&khoa_lenh);
  const bool ok = !ota_dang_chay;
  if (ok)
    vong_cua_dang_chay = true;
  portEXIT_CRITICAL(&khoa_lenh);
  return ok;
}
void ket_thuc_vong_cua() {
  portENTER_CRITICAL(&khoa_lenh);
  vong_cua_dang_chay = false;
  portEXIT_CRITICAL(&khoa_lenh);
}
bool vao_che_do_ota() {
  portENTER_CRITICAL(&khoa_lenh);
  const bool web_dang_cho = web_da_gui && millis() - web_gui_luc < 200;
  const bool ok = !ota_dang_chay && !vong_cua_dang_chay && !gateway_ban && !web_dang_cho;
  if (ok)
    ota_dang_chay = true;
  portEXIT_CRITICAL(&khoa_lenh);
  return ok;
}
void roi_che_do_ota() {
  portENTER_CRITICAL(&khoa_lenh);
  ota_dang_chay = false;
  portEXIT_CRITICAL(&khoa_lenh);
}
bool dang_ota() {
  portENTER_CRITICAL(&khoa_lenh);
  const bool dang_chay = ota_dang_chay;
  portEXIT_CRITICAL(&khoa_lenh);
  return dang_chay;
}
bool gui_lenh_gateway(const lenh_gateway &lenh) {
  portENTER_CRITICAL(&khoa_lenh);
  bool ok = !gateway_ban && !ota_dang_chay;
  if (ok) {
    hop_thu_gateway = lenh;
    gateway_ban = true;
    gateway_co_lenh = true;
  }
  portEXIT_CRITICAL(&khoa_lenh);
  return ok;
}
bool lay_lenh_gateway(lenh_gateway &lenh) {
  portENTER_CRITICAL(&khoa_lenh);
  bool ok = gateway_co_lenh;
  if (ok) {
    lenh = hop_thu_gateway;
    gateway_co_lenh = false;
  }
  portEXIT_CRITICAL(&khoa_lenh);
  return ok;
}
void tra_ket_qua_gateway(const ket_qua_gateway &ket_qua) {
  portENTER_CRITICAL(&khoa_lenh);
  ket_qua_lenh_gateway = ket_qua;
  gateway_co_ket_qua = true;
  portEXIT_CRITICAL(&khoa_lenh);
}
bool lay_ket_qua_gateway(ket_qua_gateway &ket_qua) {
  portENTER_CRITICAL(&khoa_lenh);
  bool ok = gateway_co_ket_qua;
  if (ok) {
    ket_qua = ket_qua_lenh_gateway;
    gateway_co_ket_qua = false;
    gateway_ban = false;
  }
  portEXIT_CRITICAL(&khoa_lenh);
  return ok;
}
static portMUX_TYPE khoa_lich_su = portMUX_INITIALIZER_UNLOCKED;
static ban_ghi_mo_cua lich_su[5]{};
static unsigned so_ban_ghi = 0;
String ma_thiet_bi() {
  char ma[17];
  snprintf(ma, sizeof(ma), "%012llX", (unsigned long long)(ESP.getEfuseMac() & 0xFFFFFFFFFFFFULL));
  return String(ma);
}
uint64_t ma_nhat_ky = 0;
void tao_ma_su_kien(uint64_t so_thu_tu, char ma[64]) {
  snprintf(ma, 64, "%s-%016llX-%llu", ma_thiet_bi().c_str(), (unsigned long long)ma_nhat_ky,
           (unsigned long long)so_thu_tu);
}
ban_ghi_mo_cua tao_ban_ghi_mo_cua(const thong_tin_mo_cua &info) {
  timeval tv{};
  gettimeofday(&tv, nullptr);
  ban_ghi_mo_cua moi{};
  moi.timestamp_ms = tv.tv_sec >= 1577836800 ? uint64_t(tv.tv_sec) * 1000 + tv.tv_usec / 1000 : 0;
  moi.uptime_ms = millis();
  moi.thong_tin = info;
  return moi;
}
void ghi_lich_su_mo_cua(const ban_ghi_mo_cua &moi) {
  portENTER_CRITICAL(&khoa_lich_su);
  for (unsigned i = 4; i > 0; i--)
    lich_su[i] = lich_su[i - 1];
  lich_su[0] = moi;
  if (so_ban_ghi < 5)
    so_ban_ghi++;
  portEXIT_CRITICAL(&khoa_lich_su);
}
unsigned doc_lich_su_mo_cua(ban_ghi_mo_cua ket_qua[5]) {
  portENTER_CRITICAL(&khoa_lich_su);
  unsigned count = so_ban_ghi;
  memcpy(ket_qua, lich_su, sizeof(lich_su));
  portEXIT_CRITICAL(&khoa_lich_su);
  return count;
}
