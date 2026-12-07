#include "web_local.h"
#include "wifi_ap.h"
#include "lich_su.h"
#include "ota.h"
#include "web_assets.h"
#include <WebServer.h>
#include <WiFi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

static WebServer server(80);

static const char *loi_nguon_web() {
  const String host = server.hostHeader();
  const String origin = server.header("Origin");
  if (host != AP_WEB_IP && host != String(AP_WEB_IP) + ":80")
    return "INVALID_HOST";
  if (server.header("X-SmartDoor") != "1" ||
      (origin.length() && origin != String("http://") + AP_WEB_IP &&
       origin != String("http://") + AP_WEB_IP + ":80"))
    return "INVALID_ORIGIN";
  return nullptr;
}

static void gui_loi_web(int status, const char *loi) {
  server.sendHeader("Cache-Control", "no-store");
  server.send(status, "application/json", String("{\"error\":\"") + loi + "\"}");
}

static void dashboard() {
  server.sendHeader("Cache-Control", "no-store");
  server.sendHeader("X-Content-Type-Options", "nosniff");
  server.sendHeader(
      "Content-Security-Policy",
      "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'");
  server.sendHeader("Content-Encoding", "gzip");
  server.send_P(200, "text/html; charset=utf-8", (const char *)WEB_INDEX, sizeof(WEB_INDEX));
}
static void redirectDashboard() {
  server.sendHeader("Cache-Control", "no-store");
  server.sendHeader("Location", String("http://") + AP_WEB_IP + "/", true);
  server.send(302, "text/plain", "");
}
static void gui_trang_thai() {
  auto sensor = lay_du_lieu_sieu_am();
  auto door = lay_trang_thai_cua();
  auto d = cJSON_CreateObject();
  cJSON_AddStringToObject(d, "access_state", ten_trang_thai_cua(door.trang_thai));
  cJSON_AddStringToObject(d, "lock_state",
                          door.chot == servo_open    ? "UNLOCKED"
                          : door.chot == servo_close ? "LOCKED"
                                                     : "UNKNOWN");
  cJSON_AddStringToObject(d, "door_state", ten_vi_tri_cua(sensor.vi_tri_gan_nhat));
  if (sensor.khoang_cach < 0)
    cJSON_AddNullToObject(d, "distance_cm");
  else
    cJSON_AddNumberToObject(d, "distance_cm", sensor.khoang_cach);
  cJSON_AddBoolToObject(d, "closed_confirmed", sensor.da_dong);
  cJSON_AddBoolToObject(d, "held_open_alarm", door.canh_bao);
  cJSON_AddBoolToObject(d, "sensor_error", door.loi_cam_bien || sensor.khoang_cach < 0);
  cJSON_AddItemToObject(d, "network", MangWifi::status());
  auto gateway = lay_trang_thai_gateway();
  auto g = cJSON_AddObjectToObject(d, "gateway");
  cJSON_AddStringToObject(g, "state",
                          !gateway.da_nhan ? "WAITING"
                          : gateway.online ? "ONLINE"
                                           : "OFFLINE");
  if (gateway.da_nhan)
    cJSON_AddNumberToObject(g, "heartbeat_age_ms", gateway.tuoi_ms);
  else
    cJSON_AddNullToObject(g, "heartbeat_age_ms");
  cJSON_AddNumberToObject(g, "timeout_ms", GATEWAY_TIMEOUT_MS);
  auto storage = LichSu::trang_thai();
  auto sync = cJSON_AddObjectToObject(d, "storage");
  cJSON_AddBoolToObject(sync, "ready", storage.san_sang);
  cJSON_AddBoolToObject(sync, "error", storage.loi);
  cJSON_AddBoolToObject(sync, "full", storage.day);
  cJSON_AddNumberToObject(sync, "pending", storage.cho_dong_bo);
  cJSON_AddNumberToObject(sync, "capacity", storage.suc_chua);
  cJSON_AddNumberToObject(sync, "dropped_pending", double(storage.so_bi_ghi_de));
  auto device = cJSON_AddObjectToObject(d, "device");
  cJSON_AddStringToObject(device, "firmware_version", FIRMWARE_VERSION);
  cJSON_AddNumberToObject(device, "ota_max_bytes", Ota::gioi_han());
  cJSON_AddBoolToObject(device, "ota_active", dang_ota());
  const char *health = door.trang_thai == cua_loi_servo || door.trang_thai == cua_loi_task ? "ERROR"
                       : door.trang_thai == cua_khoi_tao               ? "STARTING"
                       : (sensor.khoang_cach < 0 || door.loi_cam_bien) ? "SENSOR_ERROR"
                                                                       : "READY";
  cJSON_AddStringToObject(device, "state", health);
  cJSON_AddNumberToObject(device, "uptime_ms", millis());
  cJSON_AddNumberToObject(device, "free_heap", ESP.getFreeHeap());
  cJSON_AddNumberToObject(device, "ap_clients", WiFi.softAPgetStationNum());
  ban_ghi_mo_cua history[5];
  unsigned count = doc_lich_su_mo_cua(history);
  auto list = cJSON_AddArrayToObject(d, "history");
  for (unsigned i = 0; i < count; i++) {
    auto item = cJSON_CreateObject();
    if (history[i].timestamp_ms)
      cJSON_AddNumberToObject(item, "timestamp_ms", double(history[i].timestamp_ms));
    else
      cJSON_AddNullToObject(item, "timestamp_ms");
    cJSON_AddStringToObject(item, "reason", history[i].thong_tin.ly_do);
    cJSON_AddStringToObject(item, "actor", history[i].thong_tin.doi_tuong);
    cJSON_AddItemToArray(list, item);
  }
  char *text = cJSON_PrintUnformatted(d);
  cJSON_Delete(d);
  if (!text) {
    server.send(503, "application/json", "{}");
    return;
  }
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", text);
  cJSON_free(text);
}
static void nhan_lenh_web() {
  // Header rieng chan form/fetch cross-origin thong thuong. Khong bat CORS.
  if (const char *loi = loi_nguon_web()) {
    gui_loi_web(403, loi);
    return;
  }
  if (dang_ota()) {
    gui_loi_web(409, "OTA_BUSY");
    return;
  }
  String body = server.arg("plain");
  if (body.length() > 100) {
    server.send(400, "application/json", "{\"error\":\"INVALID_COMMAND\"}");
    return;
  }
  cJSON *d = cJSON_Parse(body.c_str());
  cJSON *action = cJSON_GetObjectItemCaseSensitive(d, "action");
  bool mo = cJSON_IsString(action) && strcmp(action->valuestring, "OPEN") == 0;
  bool dong = cJSON_IsString(action) && strcmp(action->valuestring, "CLOSE") == 0;
  cJSON_Delete(d);
  if (!mo && !dong) {
    server.send(400, "application/json", "{\"error\":\"INVALID_COMMAND\"}");
    return;
  }
  auto sensor = lay_du_lieu_sieu_am();
  auto door = lay_trang_thai_cua();
  if (door.trang_thai == cua_loi_servo || door.trang_thai == cua_loi_task) {
    server.send(503, "application/json", "{\"error\":\"DEVICE_ERROR\"}");
    return;
  }
  if (dong && !sensor.da_dong) {
    server.send(409, "application/json", "{\"error\":\"DOOR_NOT_CLOSED\"}");
    return;
  }
  if (mo && door.trang_thai != cua_da_khoa && door.trang_thai != cua_cho_mo &&
      door.trang_thai != cua_dang_mo && door.trang_thai != cua_mo_qua_lau) {
    server.send(409, "application/json", "{\"error\":\"NOT_READY\"}");
    return;
  }
  if (mo && door.trang_thai == cua_da_khoa && !sensor.da_dong) {
    server.send(409, "application/json", "{\"error\":\"DOOR_NOT_CLOSED\"}");
    return;
  }
  auto storage = LichSu::trang_thai();
  if (mo && door.trang_thai == cua_da_khoa && (!storage.san_sang || storage.loi)) {
    server.send(503, "application/json", "{\"error\":\"STORAGE_ERROR\"}");
    return;
  }
  if (!gui_lenh_tu_web(mo)) {
    server.send(429, "application/json", "{\"error\":\"COMMAND_BUSY\"}");
    return;
  }
  server.send(202, "application/json", "{\"result\":\"REQUESTED\"}");
}

// WebServer goi callback nay cho tung doan cua body nhi phan.
static const char *loi_upload = nullptr;
static void nhan_ota_web() {
  if (!server.hasRaw())
    return;
  auto &raw = server.raw();
  switch (raw.status) {
  case RAW_START: {
    loi_upload = loi_nguon_web();
    if (loi_upload)
      break;
    const String length = server.header("Content-Length");
    if (server.header("Content-Type") != "application/octet-stream" ||
        !length.length() || length.length() > 10 ||
        strspn(length.c_str(), "0123456789") != length.length()) {
      loi_upload = "OTA_FORMAT";
      break;
    }
    loi_upload = Ota::bat_dau(Ota::Nguon::WEB, strtoul(length.c_str(), nullptr, 10));
    break;
  }
  case RAW_WRITE:
    if (!loi_upload)
      loi_upload = Ota::ghi(Ota::Nguon::WEB, raw.totalSize - raw.currentSize, raw.buf, raw.currentSize);
    break;
  case RAW_ABORTED:
    Ota::huy(Ota::Nguon::WEB);
    break;
  case RAW_END:
    break;
  }
}
static void tra_ket_qua_ota_web() {
  if (const char *loi = loi_nguon_web()) {
    gui_loi_web(403, loi);
    return;
  }
  const char *loi = server.hasRaw() ? loi_upload : "OTA_FORMAT";
  if (!loi)
    loi = Ota::hoan_tat(Ota::Nguon::WEB);
  if (loi) {
    int status = 400;
    if (!strcmp(loi, "OTA_BUSY"))
      status = 409;
    else if (!strcmp(loi, "OTA_SIZE"))
      status = 413;
    else if (!strcmp(loi, "OTA_BEGIN_FAILED") || !strcmp(loi, "OTA_WRITE_FAILED"))
      status = 500;
    gui_loi_web(status, loi);
    return;
  }
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", "{\"result\":\"RESTARTING\"}");
}
void init_webserver() {
  const char *headers[] = {"Origin", "X-SmartDoor", "Content-Length", "Content-Type"};
  server.collectHeaders(headers, 4);
  server.on("/", HTTP_GET, []() {
    String host = server.hostHeader();
    if (host.length() && host != AP_WEB_IP && host != String(AP_WEB_IP) + ":80")
      redirectDashboard();
    else
      dashboard();
  });
  server.on("/style.css", HTTP_GET, []() {
    server.sendHeader("Content-Encoding", "gzip");
    server.send_P(200, "text/css", (const char *)WEB_CSS, sizeof(WEB_CSS));
  });
  server.on("/app.js", HTTP_GET, []() {
    server.sendHeader("Content-Encoding", "gzip");
    server.send_P(200, "application/javascript", (const char *)WEB_JS, sizeof(WEB_JS));
  });
  server.on("/api/status", HTTP_GET, gui_trang_thai);
  server.on("/api/command", HTTP_POST, nhan_lenh_web);
  server.on("/api/ota", HTTP_POST, tra_ket_qua_ota_web, nhan_ota_web);
  // Android, iOS/macOS, Windows thu cac URL nay de phat hien captive portal.
  const char *probes[] = {"/generate_204", "/gen_204", "/hotspot-detect.html", "/connecttest.txt",
                          "/ncsi.txt",     "/fwlink",  "/success.txt"};
  for (const char *url : probes)
    server.on(url, HTTP_GET, redirectDashboard);
  server.onNotFound([]() {
    if (server.method() == HTTP_GET && !server.uri().startsWith("/api/"))
      redirectDashboard();
    else
      server.send(404, "application/json", "{\"error\":\"NOT_FOUND\"}");
  });
}
void task_webserver(void *) {
  ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
  if (!MangWifi::begin()) {
    Serial.println("Network init loi.");
    vTaskDelete(nullptr);
    return;
  }
  bool listening = false;
  for (;;) {
    MangWifi::update();
    if (MangWifi::active()) {
      if (!listening) {
        server.begin();
        listening = true;
      }
      server.handleClient();
    } else if (listening) {
      server.stop();
      listening = false;
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}
