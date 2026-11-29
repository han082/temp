#include "security.h"
#include <Preferences.h>
#include <mbedtls/pkcs5.h>
#include <mbedtls/platform_util.h>

namespace {
constexpr uint32_t RECORD_MAGIC = 0x41505031;
struct PinConfig {
  uint32_t magic;
  uint32_t version;
  char wifi_key[65];
};
PinConfig record{};
Preferences prefs;
SemaphoreHandle_t mutex = nullptr;
bool ready = false;

bool validPin(const String &pin) {
  if (pin.length() < 8 || pin.length() > 32)
    return false;
  for (char c : pin)
    if (c < '0' || c > '9')
      return false;
  return true;
}
} // namespace
namespace Security {
bool begin() {
  if (ready)
    return true;
  mutex = xSemaphoreCreateMutex();
  if (!mutex || !prefs.begin("sd-ap-pin", false))
    return false;
  if (prefs.getBytesLength("config") == sizeof(record))
    prefs.getBytes("config", &record, sizeof(record));
  if (record.magic != RECORD_MAGIC || record.wifi_key[64] != 0)
    record = {};
  ready = true;
  return true;
}
bool configured() {
  if (!ready)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  bool result = record.magic == RECORD_MAGIC && record.version != 0;
  xSemaphoreGive(mutex);
  return result;
}
uint32_t pinVersion() {
  if (!ready)
    return 0;
  xSemaphoreTake(mutex, portMAX_DELAY);
  uint32_t version = record.version;
  xSemaphoreGive(mutex);
  return version;
}
bool provisionUsb(const String &pin) {
  if (!ready || !validPin(pin))
    return false;
  // WPA2: PSK = PBKDF2-HMAC-SHA1(PIN, SSID, 4096, 32 byte).
  // Dien thoai nhap PIN cung suy ra khoa nay. Khong can luu PIN chu ro.
  String ssid = ten_wifi_ap();
  uint8_t bytes[32]{};
  int rc = mbedtls_pkcs5_pbkdf2_hmac_ext(MBEDTLS_MD_SHA1, (const unsigned char *)pin.c_str(),
                                         pin.length(), (const unsigned char *)ssid.c_str(),
                                         ssid.length(), 4096, 32, bytes);
  if (rc != 0)
    return false;

  PinConfig next{};
  next.magic = RECORD_MAGIC;
  for (unsigned i = 0; i < 32; i++)
    snprintf(next.wifi_key + i * 2, 3, "%02x", bytes[i]);
  mbedtls_platform_zeroize(bytes, sizeof(bytes));
  xSemaphoreTake(mutex, portMAX_DELAY);
  if (record.version == UINT32_MAX) {
    xSemaphoreGive(mutex);
    return false;
  }
  next.version = record.version + 1;
  bool saved = prefs.putBytes("config", &next, sizeof(next)) == sizeof(next);
  if (saved)
    record = next;
  xSemaphoreGive(mutex);
  mbedtls_platform_zeroize(&next, sizeof(next));
  return saved;
}
bool apKey(char key[65], uint32_t &version) {
  if (!ready)
    return false;
  xSemaphoreTake(mutex, portMAX_DELAY);
  bool valid = record.magic == RECORD_MAGIC && record.version != 0;
  if (valid) {
    memcpy(key, record.wifi_key, 65);
    version = record.version;
  }
  xSemaphoreGive(mutex);
  return valid;
}
} // namespace Security
