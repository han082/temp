#include "lich_su.h"
#include <Preferences.h>
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

namespace LichSu {
namespace {
// 32 blob khoang 5 KB du lieu, dung NVS san co, khong doi partition cua PIN.
constexpr unsigned SUC_CHUA = 32;
constexpr uint32_t MAGIC = 0x53444831;
struct su_kien_cua_v1 {
  uint64_t so_thu_tu;
  ban_ghi_mo_cua du_lieu;
  ket_qua_su_kien ket_qua;
};
// Phien ban 2 dung byte dem cu de luu hanh dong. Kiem tra kich thuoc tren ca hai nen tang.
static_assert(sizeof(su_kien_cua) == sizeof(su_kien_cua_v1), "NVS event size changed");
struct ban_ghi_flash {
  uint32_t magic;
  uint32_t version;
  su_kien_cua su_kien;
};
Preferences prefs;
SemaphoreHandle_t mutex = nullptr;
ban_ghi_flash bo_dem[SUC_CHUA]{};
// Con tro `acked` bao gom su kien va khoang ghi de da duoc Gateway xac nhan.
uint64_t moi_nhat = 0, da_ack = 0, dang_xu_ly = 0;
bool san_sang = false, loi = false, du_lieu_hop_le = false;

uint64_t cuoi_phan_bi_ghi_de() {
  return moi_nhat > SUC_CHUA ? moi_nhat - SUC_CHUA : 0;
}

bool luu_ack(uint64_t seq) {
  if (prefs.putBytes("acked", &seq, sizeof(seq)) != sizeof(seq)) {
    loi = true;
    return false;
  }
  da_ack = seq;
  return true;
}

void ten_khoa(unsigned vi_tri, char key[8]) {
  snprintf(key, 8, "e%02u", vi_tri);
}
bool luu(const ban_ghi_flash &ban_ghi) {
  char key[8];
  ten_khoa((ban_ghi.su_kien.so_thu_tu - 1) % SUC_CHUA, key);
  return prefs.putBytes(key, &ban_ghi, sizeof(ban_ghi)) == sizeof(ban_ghi);
}
bool hop_le(const ban_ghi_flash &r, unsigned vi_tri) {
  bool version_ok = r.version == 1 || (r.version == 2 &&
      (r.su_kien.hanh_dong == hanh_dong_mo || r.su_kien.hanh_dong == hanh_dong_khoa));
  return r.magic == MAGIC && version_ok && r.su_kien.so_thu_tu &&
         (r.su_kien.so_thu_tu - 1) % SUC_CHUA == vi_tri && r.su_kien.ket_qua >= su_kien_chua_ro &&
         r.su_kien.ket_qua <= su_kien_that_bai && memchr(r.su_kien.du_lieu.thong_tin.ly_do, 0, 24) &&
         memchr(r.su_kien.du_lieu.thong_tin.doi_tuong, 0, 64);
}
} // namespace
bool begin() {
  if (san_sang)
    return !loi;
  if (!mutex)
    mutex = xSemaphoreCreateMutex();
  if (!mutex || !prefs.begin("sd-history", false))
    return false;
  // Setup goi truoc khi co task, nen khong can lay mutex o day.
  du_lieu_hop_le = false;
  moi_nhat = 0;
  dang_xu_ly = 0;
  loi = false;
  memset(bo_dem, 0, sizeof(bo_dem));
  size_t ack_size = prefs.getBytesLength("acked");
  if (ack_size && (ack_size != sizeof(da_ack) ||
                   prefs.getBytes("acked", &da_ack, sizeof(da_ack)) != sizeof(da_ack)))
    loi = true;
  if (!ack_size)
    da_ack = 0;
  for (unsigned i = 0; i < SUC_CHUA; ++i) {
    char key[8];
    ten_khoa(i, key);
    size_t size = prefs.getBytesLength(key);
    if (!size)
      continue;
    if (size != sizeof(ban_ghi_flash) ||
        prefs.getBytes(key, &bo_dem[i], sizeof(ban_ghi_flash)) != sizeof(ban_ghi_flash) ||
        !hop_le(bo_dem[i], i)) {
      loi = true;
      continue;
    }
    if (bo_dem[i].version == 1)
      bo_dem[i].su_kien.hanh_dong = hanh_dong_mo;
    if (bo_dem[i].su_kien.so_thu_tu > moi_nhat)
      moi_nhat = bo_dem[i].su_kien.so_thu_tu;
  }
  size_t journal_size = prefs.getBytesLength("journal");
  if (!journal_size) {
    // Chi tao ma nhat ky tren NVS rong. Mat metadata khi van con du lieu la loi.
    if (moi_nhat || ack_size || loi)
      loi = true;
    else {
      ma_nhat_ky = (uint64_t(esp_random()) << 32) | esp_random();
      if (!ma_nhat_ky)
        ma_nhat_ky = 1;
      if (prefs.putBytes("journal", &ma_nhat_ky, sizeof(ma_nhat_ky)) != sizeof(ma_nhat_ky))
        loi = true;
    }
  } else if (journal_size != sizeof(ma_nhat_ky) ||
             prefs.getBytes("journal", &ma_nhat_ky, sizeof(ma_nhat_ky)) != sizeof(ma_nhat_ky) ||
             !ma_nhat_ky)
    loi = true;
  if (da_ack > moi_nhat)
    loi = true;
  // Khoang cu hon vong 32 slot la du lieu bi ghi de. Kiem tra cac slot chua ACK con giu.
  const uint64_t cuoi_bi_ghi_de = cuoi_phan_bi_ghi_de();
  if (!loi) {
    const uint64_t bat_dau = da_ack > cuoi_bi_ghi_de ? da_ack : cuoi_bi_ghi_de;
    for (uint64_t seq = bat_dau; seq < moi_nhat;) {
      ++seq;
      if (bo_dem[(seq - 1) % SUC_CHUA].su_kien.so_thu_tu != seq)
        loi = true;
    }
  }
  if (!loi) {
    // Nap lai 5 lan mo thanh cong gan nhat, tu cu den moi.
    for (uint64_t seq = cuoi_bi_ghi_de; seq < moi_nhat;) {
      ++seq;
      const auto &r = bo_dem[(seq - 1) % SUC_CHUA].su_kien;
      if (r.so_thu_tu == seq && r.hanh_dong == hanh_dong_mo && r.ket_qua == su_kien_thanh_cong)
        ghi_lich_su_mo_cua(r.du_lieu);
    }
  }
  du_lieu_hop_le = !loi;
  san_sang = true;
  return !loi;
}
tinh_trang_luu_tru trang_thai() {
  if (!san_sang)
    return {false, true, false, 0, SUC_CHUA, 0};
  xSemaphoreTake(mutex, portMAX_DELAY);
  const uint64_t cho = moi_nhat >= da_ack ? moi_nhat - da_ack : 0;
  const unsigned dang_giu = cho > SUC_CHUA ? SUC_CHUA : unsigned(cho);
  const uint64_t bi_ghi_de = du_lieu_hop_le ? cho - dang_giu : 0;
  const tinh_trang_luu_tru kq{true, loi, dang_giu == SUC_CHUA, dang_giu, SUC_CHUA, bi_ghi_de};
  xSemaphoreGive(mutex);
  return kq;
}
uint64_t chuan_bi(const thong_tin_mo_cua &info, hanh_dong_cua hanh_dong) {
  if (!san_sang)
    return 0;
  xSemaphoreTake(mutex, portMAX_DELAY);
  const unsigned so_thu_tu_can = hanh_dong == hanh_dong_mo ? 2 : 1;
  if (loi || dang_xu_ly || UINT64_MAX - moi_nhat < so_thu_tu_can) {
    xSemaphoreGive(mutex);
    return 0;
  }
  ban_ghi_flash moi{};
  moi.magic = MAGIC;
  moi.version = 2;
  moi.su_kien = {moi_nhat + 1, tao_ban_ghi_mo_cua(info), su_kien_chua_ro, hanh_dong};
  if (!luu(moi)) {
    loi = true;
    xSemaphoreGive(mutex);
    return 0;
  }
  // Khong doi con tro ACK khi ghi de. Khoang mat duoc suy ra tu so thu tu.
  moi_nhat++;
  bo_dem[(moi_nhat - 1) % SUC_CHUA] = moi;
  dang_xu_ly = moi_nhat;
  xSemaphoreGive(mutex);
  return moi.su_kien.so_thu_tu;
}
bool hoan_tat(uint64_t seq, bool thanh_cong) {
  if (!san_sang)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  if (!seq || seq != dang_xu_ly) {
    xSemaphoreGive(mutex);
    return false;
  }
  auto moi = bo_dem[(seq - 1) % SUC_CHUA];
  moi.su_kien.ket_qua = thanh_cong ? su_kien_thanh_cong : su_kien_that_bai;
  bool ok = luu(moi);
  if (ok)
    bo_dem[(seq - 1) % SUC_CHUA] = moi;
  else
    loi = true; // Van giu ban ghi UNKNOWN da luu truoc servo, khong bao thanh cong gia.
  dang_xu_ly = 0;
  xSemaphoreGive(mutex);
  if (thanh_cong && moi.su_kien.hanh_dong == hanh_dong_mo)
    ghi_lich_su_mo_cua(moi.su_kien.du_lieu);
  return ok;
}
bool su_kien_cho_gui(su_kien_cua &su_kien) {
  if (!san_sang || !du_lieu_hop_le)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  uint64_t seq = da_ack + 1;
  bool co = da_ack >= cuoi_phan_bi_ghi_de() && da_ack < moi_nhat && seq != dang_xu_ly;
  if (co) {
    const auto &r = bo_dem[(seq - 1) % SUC_CHUA];
    co = hop_le(r, (seq - 1) % SUC_CHUA) && r.su_kien.so_thu_tu == seq;
    if (co)
      su_kien = r.su_kien;
  }
  xSemaphoreGive(mutex);
  return co;
}
bool xac_nhan(uint64_t seq) {
  if (!san_sang || !du_lieu_hop_le)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  const bool ok = da_ack >= cuoi_phan_bi_ghi_de() && da_ack < moi_nhat &&
                  seq == da_ack + 1 && seq != dang_xu_ly &&
                  bo_dem[(seq - 1) % SUC_CHUA].su_kien.so_thu_tu == seq && luu_ack(seq);
  xSemaphoreGive(mutex);
  return ok;
}
bool khoang_bi_ghi_de(uint64_t &dau, uint64_t &cuoi) {
  if (!san_sang || !du_lieu_hop_le)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  const uint64_t gioi_han = cuoi_phan_bi_ghi_de();
  const bool co = da_ack < gioi_han;
  if (co) {
    dau = da_ack + 1;
    cuoi = gioi_han;
  }
  xSemaphoreGive(mutex);
  return co;
}
bool xac_nhan_khoang_bi_ghi_de(uint64_t dau, uint64_t cuoi) {
  if (!san_sang || !du_lieu_hop_le)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  // Co the da ghi de them trong luc cho ACK cho khoang vua gui.
  const bool ok = da_ack < dau && dau == da_ack + 1 && dau <= cuoi &&
                  cuoi <= cuoi_phan_bi_ghi_de() && luu_ack(cuoi);
  xSemaphoreGive(mutex);
  return ok;
}
} // namespace LichSu
