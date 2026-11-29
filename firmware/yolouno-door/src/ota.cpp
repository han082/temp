#include "ota.h"
#include "global.h"
#include <Update.h>
#include <esp_ota_ops.h>
#include <mutex>

namespace {
std::mutex khoa_ota;
enum class TrangThai { RANH, DANG_GHI, CHO_KHOI_DONG };
TrangThai trang_thai = TrangThai::RANH;
Ota::Nguon chu_phien = Ota::Nguon::WEB;
size_t kich_thuoc_file = 0, da_ghi = 0;
unsigned long cap_nhat_cuoi = 0;

void dung_ghi() {
  Update.abort();
  trang_thai = TrangThai::RANH;
  roi_che_do_ota();
}
}

namespace Ota {
size_t gioi_han() {
  const auto *phan_vung = esp_ota_get_next_update_partition(nullptr);
  return phan_vung ? phan_vung->size : 0;
}
const char *phan_vung_dang_chay() {
  const auto *phan_vung = esp_ota_get_running_partition();
  return phan_vung ? phan_vung->label : "";
}

const char *bat_dau(Nguon nguon, size_t kich_thuoc) {
  std::lock_guard<std::mutex> lock(khoa_ota);
  const size_t toi_da = gioi_han();
  if (!toi_da)
    return "OTA_UNAVAILABLE";
  if (!kich_thuoc || kich_thuoc > toi_da)
    return "OTA_SIZE";
  if (trang_thai != TrangThai::RANH || !vao_che_do_ota())
    return "OTA_BUSY";
  if (!Update.begin(kich_thuoc, U_FLASH)) {
    roi_che_do_ota();
    return "OTA_BEGIN_FAILED";
  }
  chu_phien = nguon;
  kich_thuoc_file = kich_thuoc;
  da_ghi = 0;
  cap_nhat_cuoi = millis();
  trang_thai = TrangThai::DANG_GHI;
  return nullptr;
}

const char *ghi(Nguon nguon, size_t vi_tri, uint8_t *du_lieu, size_t so_byte) {
  std::lock_guard<std::mutex> lock(khoa_ota);
  if (trang_thai != TrangThai::DANG_GHI || nguon != chu_phien)
    return "OTA_NO_SESSION";
  if (!so_byte || vi_tri != da_ghi || so_byte > kich_thuoc_file - da_ghi) {
    dung_ghi();
    return "OTA_BAD_CHUNK";
  }
  if (Update.write(du_lieu, so_byte) != so_byte) {
    dung_ghi();
    return "OTA_WRITE_FAILED";
  }
  da_ghi += so_byte;
  cap_nhat_cuoi = millis();
  return nullptr;
}

const char *hoan_tat(Nguon nguon) {
  std::lock_guard<std::mutex> lock(khoa_ota);
  if (trang_thai != TrangThai::DANG_GHI || nguon != chu_phien)
    return "OTA_NO_SESSION";
  if (da_ghi != kich_thuoc_file) {
    dung_ghi();
    return "OTA_INCOMPLETE";
  }
  if (!Update.end()) {
    dung_ghi();
    return "OTA_INVALID_IMAGE";
  }
  trang_thai = TrangThai::CHO_KHOI_DONG;
  cap_nhat_cuoi = millis();
  return nullptr;
}

void huy(Nguon nguon) {
  std::lock_guard<std::mutex> lock(khoa_ota);
  if (trang_thai == TrangThai::DANG_GHI && nguon == chu_phien)
    dung_ghi();
}

bool den_luc_khoi_dong_lai() {
  std::lock_guard<std::mutex> lock(khoa_ota);
  const auto thoi_gian = millis() - cap_nhat_cuoi;
  if (trang_thai == TrangThai::DANG_GHI && chu_phien == Nguon::USB && thoi_gian >= 8000)
    dung_ghi();
  return trang_thai == TrangThai::CHO_KHOI_DONG && thoi_gian >= 1500;
}
}
