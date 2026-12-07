#include "control_door.h"
#include "servo.h"
#include "sieu_am.h"
#include "lich_su.h"
#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

// Cac moc thoi gian chi bo dieu khien nay can dung.
static unsigned long luc_mo_chot = 0;
static unsigned long luc_cua_mo = 0;
static bool da_khoi_tao = false;

static constexpr uint32_t TAN_SO_COI_HZ = 2000;
static constexpr uint8_t DO_PHAN_GIAI_COI = 8;
static constexpr uint32_t MUC_COI_BAT = 1U << (DO_PHAN_GIAI_COI - 1);
static constexpr unsigned long COI_KEU_MS = 500;
static constexpr unsigned long COI_NGHI_MS = 1000;
static bool coi_san_sang = false;
static bool coi_dang_keu = false;

static void cap_nhat_coi(bool canh_bao, unsigned long thoi_gian_mo) {
  const bool can_keu = canh_bao &&
                       (thoi_gian_mo - CUA_MO_TOI_DA_MS) % (COI_KEU_MS + COI_NGHI_MS) < COI_KEU_MS;
  if (coi_san_sang && can_keu != coi_dang_keu &&
      ledcWrite(BUZZER_PIN, can_keu ? MUC_COI_BAT : 0)) {
    coi_dang_keu = can_keu;
  }
}

struct ket_qua_khoa {
  bool thanh_cong;
  bool da_luu;
};

static ket_qua_khoa khoa_cua(const thong_tin_mo_cua *thong_tin = nullptr) {
  const uint64_t su_kien = thong_tin ? LichSu::chuan_bi(*thong_tin, hanh_dong_khoa) : 0;
  // Van cho phep khoa khi kho lich su loi. Kiem tra lai sau khi ghi flash.
  const bool da_khep = door_close();
  if (da_khep) {
    canh_bao_cua_mo_lau = false;
    cap_nhat_coi(false, 0);
  }
  const bool da_khoa = da_khep && close_door();
  const bool da_luu = su_kien && LichSu::hoan_tat(su_kien, da_khoa);
  if (da_khoa) {
    trang_thai_cua = cua_da_khoa;
    if (thong_tin && !da_luu)
      Serial.println("Da khoa, chua xac nhan luu lich su.");
  } else if (da_khep) {
    trang_thai_cua = cua_loi_servo;
  }
  return {da_khoa, da_luu};
}

bool init_control_door() {
  da_khoi_tao = false;
  trang_thai_cua = cua_khoi_tao;
  canh_bao_cua_mo_lau = false;
  loi_cam_bien = false;
  luc_mo_chot = 0;
  luc_cua_mo = 0;
  coi_san_sang = ledcAttach(BUZZER_PIN, TAN_SO_COI_HZ, DO_PHAN_GIAI_COI);
  coi_dang_keu = false;
  if (coi_san_sang) {
    ledcWrite(BUZZER_PIN, 0);
  } else {
    Serial.println("Khong khoi tao duoc coi.");
  }
  da_khoi_tao = true;
  return true;
}

static bool yeu_cau_mo_cua(const thong_tin_mo_cua &thong_tin) {
  if (!da_khoi_tao || trang_thai_cua == cua_loi_servo) {
    return false;
  }

  // Dang trong mot luot truy cap: khong mo lai, khong reset timer.
  if (trang_thai_cua == cua_cho_mo || trang_thai_cua == cua_dang_mo ||
      trang_thai_cua == cua_mo_qua_lau) {
    return true;
  }

  if (trang_thai_cua != cua_da_khoa || !door_close()) {
    return false;
  }
  uint64_t su_kien = LichSu::chuan_bi(thong_tin);
  if (!su_kien)
    return false;
  // Ghi flash co the mat thoi gian: kiem tra lai cua truoc khi quay servo.
  if (!door_close()) {
    LichSu::hoan_tat(su_kien, false);
    return false;
  }
  bool mo_duoc = open_door();
  LichSu::hoan_tat(su_kien, mo_duoc);
  if (!mo_duoc) {
    trang_thai_cua = cua_loi_servo;
    return false;
  }
  luc_mo_chot = millis();
  trang_thai_cua = cua_cho_mo;
  return true;
}

static ket_qua_khoa yeu_cau_khoa_cua(const thong_tin_mo_cua &thong_tin) {
  if (!da_khoi_tao || trang_thai_cua == cua_loi_servo || !door_close()) {
    return {false, false};
  }
  if (trang_thai_cua == cua_da_khoa) {
    return {true, false};
  }
  return khoa_cua(&thong_tin);
}

static void cap_nhat_cua() {
  if (!da_khoi_tao) {
    return;
  }

  // Doc cung mot snapshot, khong doi cam bien va khong tu lay mau.
  du_lieu_sieu_am du_lieu = lay_du_lieu_sieu_am();
  bool da_khep = du_lieu.da_dong;
  float khoang_cach = du_lieu.khoang_cach;
  unsigned long bay_gio = millis();
  const unsigned long thoi_gian_mo = bay_gio - luc_cua_mo;
  loi_cam_bien = khoang_cach < 0;

  // Timer van chay khi mat Echo. Khong co phep do thi tuyet doi khong khoa.
  if (!da_khep && trang_thai_cua == cua_dang_mo && thoi_gian_mo >= CUA_MO_TOI_DA_MS) {
    trang_thai_cua = cua_mo_qua_lau;
    canh_bao_cua_mo_lau = true;
  }
  cap_nhat_coi(canh_bao_cua_mo_lau && !da_khep, thoi_gian_mo);
  if (loi_cam_bien) {
    return;
  }

  switch (trang_thai_cua) {
  case cua_khoi_tao:
    // Khong gui goc khoa ngay khi boot: cho cua khep du 1 giay.
    if (da_khep) {
      khoa_cua(); // Chi dat ve vi tri khoi tao, chua co luot mo trong phien nay.
    }
    break;

  case cua_da_khoa:
    // Khong tu mo chot, doi yeu cau mo hop le.
    break;

  case cua_cho_mo:
    if (khoang_cach >= NGUONG_DONG_CM) {
      luc_cua_mo = bay_gio;
      trang_thai_cua = cua_dang_mo;
    } else if (bay_gio - luc_mo_chot >= CHO_MO_CUA_MS && da_khep) {
      // Het 1 phut nhung nguoi dung khong keo cua ra.
      yeu_cau_khoa_cua({"AUTO_TIMEOUT", "unknow"});
    }
    break;

  case cua_dang_mo:
  case cua_mo_qua_lau:
    // Du co canh bao hay khong, chi khoa khi da khep on dinh.
    if (da_khep) {
      yeu_cau_khoa_cua({"AUTO_CLOSED", "unknow"});
    }
    break;

  case cua_loi_task:
  case cua_loi_servo:
    // Khong bao thanh cong gia. Can kiem tra va khoi tao lai.
    break;
  }
}

// Tra ket qua sau khi kiem tra cam bien va goi driver, khong ACK ngay khi nhan JSON.
static void xu_ly_gateway(const lenh_gateway &lenh, bool co_lenh_khac) {
  const char *ma = nullptr;
  bool ok = false;
  if (millis() - lenh.nhan_luc >= 2000)
    ma = "EXPIRED";
  else if (co_lenh_khac)
    ma = "CONFLICT";
  else if (trang_thai_cua == cua_loi_servo || trang_thai_cua == cua_loi_task)
    ma = "DEVICE_ERROR";
  else if (trang_thai_cua == cua_khoi_tao)
    ma = "STARTING";
  else if (loi_cam_bien)
    ma = "SENSOR_ERROR";
  else if (!lenh.mo && !door_close())
    ma = "DOOR_NOT_CLOSED";
  else if (lenh.mo && trang_thai_cua == cua_da_khoa && !door_close())
    ma = "DOOR_NOT_CLOSED";
  else if (lenh.mo && trang_thai_cua == cua_da_khoa &&
           (!LichSu::trang_thai().san_sang || LichSu::trang_thai().loi))
    ma = "STORAGE_ERROR";
  else {
    bool da_dung = lenh.mo ? trang_thai_cua != cua_da_khoa : trang_thai_cua == cua_da_khoa;
    bool da_luu = true;
    if (lenh.mo) {
      ok = yeu_cau_mo_cua(lenh.thong_tin);
    } else {
      auto ket_qua = yeu_cau_khoa_cua(lenh.thong_tin);
      ok = ket_qua.thanh_cong;
      da_luu = ket_qua.da_luu;
    }
    ma = ok ? (da_dung ? "ALREADY_IN_STATE" : "EXECUTED")
            : (LichSu::trang_thai().loi ? "STORAGE_ERROR"
               : !door_close()          ? "DOOR_NOT_CLOSED"
                                        : "DEVICE_ERROR");
    if (ok && !da_dung && (!da_luu || LichSu::trang_thai().loi))
      ma = "EXECUTED_LOG_UNCERTAIN";
  }
  ket_qua_gateway kq{};
  strlcpy(kq.id, lenh.id, sizeof(kq.id));
  kq.thanh_cong = ok;
  strlcpy(kq.ma, ma, sizeof(kq.ma));
  kq.trang_thai = trang_thai_cua;
  tra_ket_qua_gateway(kq);
}

// Task nay dieu khien servo; cam bien da duoc task_sieu_am do rieng.
void control_door(void *tham_so) {
  (void)tham_so;
  ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
  bool lenh_web_truoc = false;
  TickType_t lan_chay = xTaskGetTickCount();

  for (;;) {
    if (!bat_dau_vong_cua()) {
      cap_nhat_coi(false, 0); // Tam tat coi khi vong dieu khien cua dung cho OTA.
      vTaskDelayUntil(&lan_chay, pdMS_TO_TICKS(20));
      continue;
    }
    // Cap nhat cam bien va chu trinh truoc khi xet lenh moi.
    cap_nhat_cua();

    bool mo = false;
    const bool lenh_web = nhan_duoc_lenh_web(mo);

    lenh_gateway tu_gateway{};
    if (lay_lenh_gateway(tu_gateway)) {
      // Neu hai nguon cung gui lenh, tu choi Gateway thay vi doan y nguoi dung.
      xu_ly_gateway(tu_gateway, lenh_web);
    }

    if (lenh_web && !lenh_web_truoc) {
      const thong_tin_mo_cua thong_tin{"PIN", "unknow"};
      const bool thanh_cong = mo ? yeu_cau_mo_cua(thong_tin)
                                 : yeu_cau_khoa_cua(thong_tin).thanh_cong;
      if (!thanh_cong)
        Serial.println("Lenh web bi tu choi: kiem tra cua, cam bien va servo.");
    }

    lenh_web_truoc = lenh_web;

    cap_nhat_trang_thai_cua(GET_servo_state());
    ket_thuc_vong_cua();

    // Nhuong CPU; khong delay 60 giay de cho cua.
    vTaskDelayUntil(&lan_chay, pdMS_TO_TICKS(20));
  }
}
