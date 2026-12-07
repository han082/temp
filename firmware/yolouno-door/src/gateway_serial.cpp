#include "gateway_serial.h"
#include "global.h"
#include "lich_su.h"
#include "security.h"
#include "wifi_ap.h"
#include "ota.h"
#include <esp_system.h>
#include <math.h>
#include <cJSON.h>
#include <mbedtls/base64.h>
#include <sys/time.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

// Luu 8 ket qua gan nhat trong RAM de gui lai phan hoi khi Gateway retry.
struct lan_xu_ly {
  lenh_gateway lenh;
  ket_qua_gateway ket_qua;
  bool co;
};
static lan_xu_ly gan_day[8]{};
static unsigned vi_tri = 0;
static bool dang_cho = false;
static lenh_gateway lenh_dang_cho{};
static char phien[33]{};
static uint32_t so_lenh_cuoi = 0;
static char su_kien_dang_gui[64]{}, cuoi_khoang_dang_gui[64]{};
static uint64_t so_su_kien_dang_gui = 0, so_cuoi_khoang_dang_gui = 0;
static unsigned long gui_su_kien_luc = 0, gui_trang_thai_luc = 0;
static bool gui_trang_thai_ngay = true;
static bool co_pin_result = false, pin_ok = false;
static char pin_id[33]{};
static uint32_t pin_seq = 0;

static void tao_phien() {
  snprintf(phien, sizeof(phien), "%08lx%08lx%08lx%08lx", (unsigned long)esp_random(),
           (unsigned long)esp_random(), (unsigned long)esp_random(), (unsigned long)esp_random());
}
static void gui_json(cJSON *d) {
  if (!d)
    return;
  char *text = cJSON_PrintUnformatted(d);
  if (text) {
    String dong = String(text) + "\n";
    Serial.print(dong);
    cJSON_free(text);
  }
  cJSON_Delete(d);
}
static cJSON *ban_tin(const char *type) {
  cJSON *d = cJSON_CreateObject();
  if (d) {
    cJSON_AddStringToObject(d, "type", type);
    cJSON_AddStringToObject(d, "device_id", ma_thiet_bi().c_str());
    cJSON_AddStringToObject(d, "session", phien);
  }
  return d;
}
static void gui_hello() {
  auto d = ban_tin("hello");
  if (!d)
    return;
  cJSON_AddNumberToObject(d, "protocol", 1);
  cJSON_AddStringToObject(d, "firmware_version", FIRMWARE_VERSION);
  cJSON_AddNumberToObject(d, "last_command_seq", so_lenh_cuoi);
  gui_json(d);
}
static void gui_trang_thai() {
  auto d = ban_tin("status");
  if (!d)
    return;
  auto cua = lay_trang_thai_cua();
  auto cam_bien = lay_du_lieu_sieu_am();
  auto luu_tru = LichSu::trang_thai();
  cJSON_AddStringToObject(d, "door_state", ten_trang_thai_cua(cua.trang_thai));
  cJSON_AddStringToObject(d, "door_position", ten_vi_tri_cua(cam_bien.vi_tri_gan_nhat));
  cJSON_AddStringToObject(d, "lock_state",
                          cua.chot == servo_close  ? "LOCKED"
                          : cua.chot == servo_open ? "UNLOCKED"
                                                   : "UNKNOWN");
  cJSON_AddStringToObject(d, "firmware_version", FIRMWARE_VERSION);
  cJSON_AddStringToObject(d, "ota_slot", Ota::phan_vung_dang_chay());
  cJSON_AddNumberToObject(d, "ota_max_bytes", Ota::gioi_han());
  cJSON_AddBoolToObject(d, "ota_active", dang_ota());
  cJSON_AddBoolToObject(d, "closed_confirmed", cam_bien.da_dong);
  if (cam_bien.khoang_cach < 0)
    cJSON_AddNullToObject(d, "distance_cm");
  else
    cJSON_AddNumberToObject(d, "distance_cm", cam_bien.khoang_cach);
  cJSON_AddBoolToObject(d, "sensor_error", cam_bien.khoang_cach < 0 || cua.loi_cam_bien);
  cJSON_AddBoolToObject(d, "held_open_alarm", cua.canh_bao);
  cJSON_AddBoolToObject(d, "gateway_online", lay_trang_thai_gateway().online);
  cJSON_AddNumberToObject(d, "uptime_ms", millis());
  cJSON_AddNumberToObject(d, "free_heap", ESP.getFreeHeap());
  cJSON_AddBoolToObject(d, "ap_active", MangWifi::active());
  cJSON_AddBoolToObject(d, "pin_configured", Security::configured());
  cJSON_AddNumberToObject(d, "pin_version", Security::pinVersion());
  cJSON_AddNumberToObject(d, "last_command_seq", so_lenh_cuoi);
  auto st = cJSON_AddObjectToObject(d, "storage");
  cJSON_AddBoolToObject(st, "ready", luu_tru.san_sang);
  cJSON_AddBoolToObject(st, "error", luu_tru.loi);
  cJSON_AddBoolToObject(st, "full", luu_tru.day);
  cJSON_AddNumberToObject(st, "pending", luu_tru.cho_dong_bo);
  cJSON_AddNumberToObject(st, "capacity", luu_tru.suc_chua);
  cJSON_AddNumberToObject(st, "dropped_pending", double(luu_tru.so_bi_ghi_de));
  gui_json(d);
}
static bool gui_khoang_bi_ghi_de() {
  uint64_t dau = so_su_kien_dang_gui, cuoi = so_cuoi_khoang_dang_gui;
  // Gui lai cung khoang toi khi nhan duoc ACK, du vong da ghi de them.
  if (!cuoi && !LichSu::khoang_bi_ghi_de(dau, cuoi))
    return false;
  auto d = ban_tin("event_gap");
  if (!d)
    return true;
  so_su_kien_dang_gui = dau;
  so_cuoi_khoang_dang_gui = cuoi;
  tao_ma_su_kien(dau, su_kien_dang_gui);
  tao_ma_su_kien(cuoi, cuoi_khoang_dang_gui);
  cJSON_AddStringToObject(d, "first_event_id", su_kien_dang_gui);
  cJSON_AddStringToObject(d, "last_event_id", cuoi_khoang_dang_gui);
  gui_json(d);
  gui_su_kien_luc = millis();
  return true;
}
static void dong_bo_gateway() {
  if (!lay_trang_thai_gateway().online)
    return;
  if (gui_trang_thai_ngay || millis() - gui_trang_thai_luc >= 1000) {
    gui_trang_thai();
    gui_trang_thai_luc = millis();
    gui_trang_thai_ngay = false;
  }
  if (su_kien_dang_gui[0] && millis() - gui_su_kien_luc < 2000)
    return;
  if (gui_khoang_bi_ghi_de())
    return;
  su_kien_cua event{};
  if (!LichSu::su_kien_cho_gui(event))
    return;
  auto d = ban_tin("access_event");
  if (!d)
    return;
  tao_ma_su_kien(event.so_thu_tu, su_kien_dang_gui);
  so_su_kien_dang_gui = event.so_thu_tu;
  cJSON_AddStringToObject(d, "event_id", su_kien_dang_gui);
  cJSON_AddStringToObject(d, "action", event.hanh_dong == hanh_dong_khoa ? "CLOSE" : "OPEN");
  if (event.du_lieu.timestamp_ms)
    cJSON_AddNumberToObject(d, "timestamp_ms", double(event.du_lieu.timestamp_ms));
  else
    cJSON_AddNullToObject(d, "timestamp_ms");
  cJSON_AddNumberToObject(d, "uptime_ms", event.du_lieu.uptime_ms);
  cJSON_AddStringToObject(d, "method", event.du_lieu.thong_tin.ly_do);
  cJSON_AddStringToObject(d, "actor", event.du_lieu.thong_tin.doi_tuong);
  cJSON_AddStringToObject(d, "outcome",
                          event.ket_qua == su_kien_thanh_cong ? "EXECUTED"
                          : event.ket_qua == su_kien_that_bai ? "FAILED"
                                                         : "UNKNOWN");
  gui_json(d);
  gui_su_kien_luc = millis();
}
static void gui_pin_result(const char *id, bool ok, const char *code) {
  auto d = ban_tin("pin_result");
  if (!d)
    return;
  cJSON_AddStringToObject(d, "id", id);
  cJSON_AddBoolToObject(d, "ok", ok);
  cJSON_AddStringToObject(d, "code", code);
  cJSON_AddNumberToObject(d, "pin_version", Security::pinVersion());
  gui_json(d);
}

static void phan_hoi(const char *id, bool ok, const char *ma, door_state trang_thai) {
  cJSON *d = ban_tin("command_result");
  if (!d)
    return;
  cJSON_AddStringToObject(d, "id", id);
  cJSON_AddBoolToObject(d, "ok", ok);
  cJSON_AddStringToObject(d, "code", ma);
  cJSON_AddStringToObject(d, "door_state", ten_trang_thai_cua(trang_thai));
  gui_json(d);
}
static void bao_loi(const char *id, const char *ma) {
  phan_hoi(id, false, ma, lay_trang_thai_cua().trang_thai);
}
static const char *chuoi(cJSON *d, const char *key) {
  cJSON *v = cJSON_GetObjectItemCaseSensitive(d, key);
  return cJSON_IsString(v) ? v->valuestring : nullptr;
}
static bool id_hop_le(const char *id) {
  if (!id || !id[0] || strlen(id) > 32)
    return false;
  for (const char *c = id; *c; ++c)
    if (!((*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || (*c >= '0' && *c <= '9') ||
          *c == '-' || *c == '_'))
      return false;
  return true;
}

static bool doc_so_ota(cJSON *d, const char *key, size_t &out) {
  const auto *v = cJSON_GetObjectItemCaseSensitive(d, key);
  if (!cJSON_IsNumber(v) || v->valuedouble < 0 || v->valuedouble > UINT32_MAX ||
      floor(v->valuedouble) != v->valuedouble)
    return false;
  out = size_t(v->valuedouble);
  return true;
}

static void xu_ly_ota_serial(cJSON *d, const char *type) {
  static char id_dang_ghi[33]{};
  const char *id = chuoi(d, "id");
  const char *session = chuoi(d, "session");
  const char *loi = "OTA_FORMAT";
  size_t gia_tri = 0, vi_tri_tiep = 0;
  if (id_hop_le(id) && session && !strcmp(session, phien) && lay_trang_thai_gateway().online) {
    if (!strcmp(type, "ota_begin") && doc_so_ota(d, "size", gia_tri)) {
      loi = Ota::bat_dau(Ota::Nguon::USB, gia_tri);
      if (!loi)
        strlcpy(id_dang_ghi, id, sizeof(id_dang_ghi));
    } else if (strcmp(id, id_dang_ghi)) {
      loi = "OTA_NO_SESSION";
    } else if (!strcmp(type, "ota_write") && doc_so_ota(d, "offset", gia_tri)) {
      const char *data = chuoi(d, "data");
      uint8_t buf[264];
      size_t n = 0;
      if (data && !mbedtls_base64_decode(buf, sizeof(buf), &n,
                                        reinterpret_cast<const uint8_t *>(data), strlen(data))) {
        loi = Ota::ghi(Ota::Nguon::USB, gia_tri, buf, n);
        vi_tri_tiep = gia_tri + n;
      }
    } else if (!strcmp(type, "ota_end")) {
      loi = Ota::hoan_tat(Ota::Nguon::USB);
      id_dang_ghi[0] = '\0';
    } else if (!strcmp(type, "ota_abort")) {
      Ota::huy(Ota::Nguon::USB);
      id_dang_ghi[0] = '\0';
      loi = nullptr;
    }
  } else {
    loi = "SESSION_REQUIRED";
  }
  auto *reply = ban_tin("ota_result");
  if (reply) {
    cJSON_AddStringToObject(reply, "id", id_hop_le(id) ? id : "");
    cJSON_AddStringToObject(reply, "step", type);
    cJSON_AddBoolToObject(reply, "ok", loi == nullptr);
    cJSON_AddStringToObject(reply, "code", loi ? loi : "OK");
    cJSON_AddNumberToObject(reply, "offset", vi_tri_tiep);
    gui_json(reply);
  }
}
static bool cung_lenh(const lenh_gateway &a, const lenh_gateway &b) {
  return a.so_thu_tu == b.so_thu_tu && a.mo == b.mo &&
         !strcmp(a.thong_tin.ly_do, b.thong_tin.ly_do) &&
         !strcmp(a.thong_tin.doi_tuong, b.thong_tin.doi_tuong);
}
static void xu_ly_ban_tin(cJSON *d) {
  if (!cJSON_IsObject(d)) {
    cJSON_Delete(d);
    bao_loi("", "INVALID_JSON");
    return;
  }
  const char *type = chuoi(d, "type");
  if (type && !strcmp(type, "hello")) {
    gui_hello();
    cJSON_Delete(d);
    return;
  }
  if (type && !strcmp(type, "get_status")) {
    gui_trang_thai();
    cJSON_Delete(d);
    return;
  }
  if (type && !strcmp(type, "event_ack")) {
    const char *id = chuoi(d, "event_id");
    bool dung = lay_trang_thai_gateway().online && id && su_kien_dang_gui[0] &&
                !so_cuoi_khoang_dang_gui && !strcmp(id, su_kien_dang_gui);
    bool ok = dung && LichSu::xac_nhan(so_su_kien_dang_gui);
    auto ack = ban_tin("event_ack_result");
    if (ack) {
      cJSON_AddStringToObject(ack, "event_id", id ? id : "");
      cJSON_AddBoolToObject(ack, "ok", ok);
      const bool loi_luu = dung && !ok && LichSu::trang_thai().loi;
      cJSON_AddStringToObject(ack, "code", ok ? "ACKED" : loi_luu ? "STORAGE_ERROR" : "NOT_IN_FLIGHT");
      gui_json(ack);
    }
    if (ok) {
      su_kien_dang_gui[0] = 0;
      so_su_kien_dang_gui = 0;
      gui_trang_thai_ngay = true;
    }
    cJSON_Delete(d);
    return;
  }
  if (type && !strcmp(type, "event_gap_ack")) {
    const char *dau = chuoi(d, "first_event_id");
    const char *cuoi = chuoi(d, "last_event_id");
    if (lay_trang_thai_gateway().online && so_cuoi_khoang_dang_gui && dau && cuoi &&
        !strcmp(dau, su_kien_dang_gui) && !strcmp(cuoi, cuoi_khoang_dang_gui) &&
        LichSu::xac_nhan_khoang_bi_ghi_de(so_su_kien_dang_gui, so_cuoi_khoang_dang_gui)) {
      su_kien_dang_gui[0] = 0;
      cuoi_khoang_dang_gui[0] = 0;
      so_su_kien_dang_gui = 0;
      so_cuoi_khoang_dang_gui = 0;
      gui_trang_thai_ngay = true;
    }
    cJSON_Delete(d);
    return;
  }
  if (type && !strcmp(type, "heartbeat")) {
    auto truoc = lay_trang_thai_gateway();
    if (truoc.da_nhan && !truoc.online) {
      Ota::huy(Ota::Nguon::USB);
      tao_phien();
    }
    nhan_heartbeat_gateway();
    cJSON *utc = cJSON_GetObjectItemCaseSensitive(d, "unix_time");
    if (cJSON_IsNumber(utc) && utc->valuedouble >= 1577836800 && utc->valuedouble < 4102444800) {
      timeval tv{};
      tv.tv_sec = (time_t)utc->valuedouble;
      settimeofday(&tv, nullptr);
    }
    gui_json(ban_tin("heartbeat_ack"));
    gui_trang_thai_ngay = true;
    cJSON_Delete(d);
    return;
  }
  if (type && !strncmp(type, "ota_", 4)) {
    xu_ly_ota_serial(d, type);
    cJSON_Delete(d);
    return;
  }
  const char *id = chuoi(d, "id");
  const char *action = chuoi(d, "action");
  const char *session = chuoi(d, "session");
  cJSON *seq = cJSON_GetObjectItemCaseSensitive(d, "seq");
  bool seq_ok = cJSON_IsNumber(seq) && seq->valuedouble >= 1 && seq->valuedouble <= UINT32_MAX &&
                floor(seq->valuedouble) == seq->valuedouble;
  bool set_pin = type && !strcmp(type, "set_pin");
  if (!lay_trang_thai_gateway().online) {
    bao_loi(id_hop_le(id) ? id : "", "GATEWAY_OFFLINE");
    cJSON_Delete(d);
    return;
  }
  if (!session || strcmp(session, phien)) {
    bao_loi(id_hop_le(id) ? id : "", "SESSION_REQUIRED");
    cJSON_Delete(d);
    return;
  }
  if (!seq_ok) {
    bao_loi(id_hop_le(id) ? id : "", "INVALID_SEQ");
    cJSON_Delete(d);
    return;
  }
  if (set_pin) {
    if (dang_ota()) {
      bao_loi(id_hop_le(id) ? id : "", "BUSY");
      cJSON_Delete(d);
      return;
    }
    if (!id_hop_le(id)) {
      bao_loi("", "INVALID_COMMAND");
      cJSON_Delete(d);
      return;
    }
    for (const auto &cu : gan_day) {
      if (cu.co && !strcmp(cu.lenh.id, id)) {
        bao_loi(id, "ID_CONFLICT");
        cJSON_Delete(d);
        return;
      }
    }
    uint32_t so = uint32_t(seq->valuedouble);
    if (co_pin_result && so == pin_seq && !strcmp(id, pin_id)) {
      gui_pin_result(id, pin_ok, pin_ok ? "PIN_SAVED" : "PIN_REJECTED");
      cJSON_Delete(d);
      return;
    }
    if (co_pin_result && !strcmp(pin_id, id)) {
      bao_loi(id, "ID_CONFLICT");
      cJSON_Delete(d);
      return;
    }
    if (so <= so_lenh_cuoi) {
      bao_loi(id, "STALE_SEQ");
      cJSON_Delete(d);
      return;
    }
    if (dang_cho) {
      bao_loi(id, "BUSY");
      cJSON_Delete(d);
      return;
    }
    const char *pin = chuoi(d, "pin");
    so_lenh_cuoi = so;
    pin_seq = so;
    strlcpy(pin_id, id, sizeof(pin_id));
    pin_ok = pin && Security::provisionUsb(String(pin));
    co_pin_result = true;
    // Khong echo PIN trong bat ky phan hoi/log nao.
    gui_pin_result(id, pin_ok, pin_ok ? "PIN_SAVED" : "PIN_REJECTED");
    gui_trang_thai_ngay = true;
    cJSON_Delete(d);
    return;
  }
  const char *reason = chuoi(d, "method");
  const char *actor = chuoi(d, "actor");
  if (!type || strcmp(type, "command") || !id_hop_le(id) || !action ||
      (strcmp(action, "OPEN") && strcmp(action, "CLOSE"))) {
    bao_loi(id_hop_le(id) ? id : "", "INVALID_COMMAND");
    cJSON_Delete(d);
    return;
  }
  lenh_gateway lenh{};
  strlcpy(lenh.id, id, sizeof(lenh.id));
  lenh.mo = !strcmp(action, "OPEN");
  lenh.so_thu_tu = uint32_t(seq->valuedouble);
  if (!reason)
    reason = "GATEWAY";
  if (strcmp(reason, "FACEID") && strcmp(reason, "COREIOT") && strcmp(reason, "GATEWAY")) {
    bao_loi(id, "INVALID_METHOD");
    cJSON_Delete(d);
    return;
  }
  if (!strcmp(reason, "FACEID") &&
      (!actor || !actor[0] || strlen(actor) >= sizeof(lenh.thong_tin.doi_tuong))) {
    bao_loi(id, "INVALID_ACTOR");
    cJSON_Delete(d);
    return;
  }
  strlcpy(lenh.thong_tin.ly_do, reason, sizeof(lenh.thong_tin.ly_do));
  strlcpy(lenh.thong_tin.doi_tuong, !strcmp(reason, "FACEID") ? actor : "unknow",
          sizeof(lenh.thong_tin.doi_tuong));
  lenh.nhan_luc = millis();
  for (const auto &cu : gan_day) {
    if (cu.co && !strcmp(cu.lenh.id, id)) {
      if (!cung_lenh(cu.lenh, lenh))
        bao_loi(id, "ID_CONFLICT");
      else
        phan_hoi(id, cu.ket_qua.thanh_cong, cu.ket_qua.ma, cu.ket_qua.trang_thai);
      cJSON_Delete(d);
      return;
    }
  }
  if (co_pin_result && !strcmp(pin_id, id)) {
    bao_loi(id, "ID_CONFLICT");
    cJSON_Delete(d);
    return;
  }
  if (dang_cho) {
    if (!strcmp(lenh_dang_cho.id, id))
      bao_loi(id, cung_lenh(lenh_dang_cho, lenh) ? "PENDING" : "ID_CONFLICT");
    else
      bao_loi(id, "BUSY");
  } else if (lenh.so_thu_tu <= so_lenh_cuoi)
    bao_loi(id, "STALE_SEQ");
  else if (!gui_lenh_gateway(lenh))
    bao_loi(id, "BUSY");
  else {
    dang_cho = true;
    lenh_dang_cho = lenh;
    so_lenh_cuoi = lenh.so_thu_tu;
  }
  cJSON_Delete(d);
}
static void xu_ly_json(const char *dong) {
  xu_ly_ban_tin(cJSON_ParseWithOpts(dong, nullptr, true));
}
static void doc_ket_qua() {
  ket_qua_gateway kq{};
  if (!lay_ket_qua_gateway(kq))
    return;
  gan_day[vi_tri] = {lenh_dang_cho, kq, true};
  vi_tri = (vi_tri + 1) % 8;
  dang_cho = false;
  phan_hoi(kq.id, kq.thanh_cong, kq.ma, kq.trang_thai);
  gui_trang_thai_ngay = true;
}

void task_gateway_serial(void *tham_so) {
  (void)tham_so;
  ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
  tao_phien();
  gui_hello();
  // Moi dong la mot ban tin Gateway hoac lenh cai dat AP qua USB.
  String dong;
  dong.reserve(512);
  bool bo_dong = false;
  unsigned long ky_tu_cuoi = millis();
  for (;;) {
    if (Ota::den_luc_khoi_dong_lai())
      ESP.restart();
    doc_ket_qua();
    dong_bo_gateway();
    if (dong.length() && millis() - ky_tu_cuoi > 2000) {
      dong = "";
      bo_dong = true;
    }
    for (unsigned i = 0; i < 768 && Serial.available(); ++i) {
      char c = Serial.read();
      ky_tu_cuoi = millis();
      if (c == '\r')
        continue;
      if (c == '\n') {
        if (bo_dong)
          bao_loi("", "FRAME_TOO_LONG_OR_TIMEOUT");
        else if (dong.length()) {
          if (dong[0] == '{')
            xu_ly_json(dong.c_str());
          else if (dong == "a")
            MangWifi::showAccessPointUsb();
          else if (dong[0] == 'p') {
            const bool ok = Security::provisionUsb(String(dong.c_str() + 1));
            Serial.println(ok ? "PIN da luu. Hay ket noi lai Wi-Fi." : "PIN bi tu choi (8..32 chu so).");
          } else
            bao_loi("", "INVALID_FRAME");
        }
        dong = "";
        bo_dong = false;
      } else if (!bo_dong) {
        if (dong.length() < 511 && c != '\0')
          dong += c;
        else {
          bo_dong = true;
          dong = "";
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}
