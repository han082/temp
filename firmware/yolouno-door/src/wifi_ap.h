#ifndef WIFI_AP_LOCAL_H
#define WIFI_AP_LOCAL_H
#include "global.h"
#include <cJSON.h>

namespace MangWifi {
// AP-only, khong ket noi Wi-Fi nha. Khong tao task trong module nay.
bool begin();
void update(); // Khoi dong/doi khoa AP, xu ly DNS captive portal.
bool active();
cJSON *status();
void showAccessPointUsb(); // Chi in SSID/IP; mat khau la PIN, khong in PIN.
} // namespace MangWifi
#endif
