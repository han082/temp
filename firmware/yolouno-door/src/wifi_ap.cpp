#include "wifi_ap.h"
#include "security.h"
#include <WiFi.h>
#include <DNSServer.h>
#include <mbedtls/platform_util.h>
#include <atomic>

namespace {
DNSServer dns;
std::atomic<bool> apOn{false};
uint32_t appliedVersion = 0;
uint32_t lastAttempt = 0;
bool initialized = false;
} // namespace
namespace MangWifi {
bool begin() {
  if (initialized)
    return true;
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  // Chua co PIN thi khong phat AP mo/khong mat khau.
  initialized = true;
  return true;
}
void update() {
  if (!initialized)
    return;
  char key[65]{};
  uint32_t version = 0;
  if (!Security::apKey(key, version))
    return;
  if (!apOn || version != appliedVersion) {
    if (lastAttempt && uint32_t(millis() - lastAttempt) < 3000) {
      mbedtls_platform_zeroize(key, sizeof(key));
      return;
    }
    lastAttempt = millis();
    dns.stop();
    if (apOn) {
      apOn = false;
      WiFi.softAPdisconnect(true);
    }
    // Raw PSK 64 ky tu hex tu security. Nguoi dung van nhap PIN khi vao Wi-Fi.
    bool ok = WiFi.softAP(ten_wifi_ap().c_str(), key, 1, false, 4, false, WIFI_AUTH_WPA2_PSK);
    if (ok)
      ok = WiFi.softAPConfig(IPAddress(192, 168, 4, 1), IPAddress(192, 168, 4, 1),
                             IPAddress(255, 255, 255, 0));
    if (ok)
      ok = dns.start(53, "*", IPAddress(192, 168, 4, 1));
    if (ok) {
      appliedVersion = version;
      apOn = true;
      Serial.print("AP: ");
      Serial.println(ten_wifi_ap());
      Serial.println("Mat khau Wi-Fi la PIN. Dashboard: http://192.168.4.1");
    } else {
      WiFi.softAPdisconnect(true);
      Serial.println("Loi khoi dong AP/DNS, se thu lai.");
    }
  }
  mbedtls_platform_zeroize(key, sizeof(key));
  if (apOn)
    dns.processNextRequest();
}
bool active() {
  return apOn.load();
}
cJSON *status() {
  auto d = cJSON_CreateObject();
  cJSON_AddStringToObject(d, "mode", "AP");
  cJSON_AddBoolToObject(d, "ap_active", active());
  cJSON_AddStringToObject(d, "ap_ssid", ten_wifi_ap().c_str());
  cJSON_AddStringToObject(d, "ap_ip", AP_WEB_IP);
  return d;
}
void showAccessPointUsb() {
  Serial.print("SSID: ");
  Serial.println(ten_wifi_ap());
  Serial.println("Mat khau = PIN da dat qua USB/Gateway. Khong hien thi lai PIN.");
  Serial.println("Web: http://192.168.4.1 (khong can login lan hai).");
  if (!Security::configured())
    Serial.println("Chua co PIN: go p<PIN 8..32 chu so> va Enter de bat AP.");
}
} // namespace MangWifi
