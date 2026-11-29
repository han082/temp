#ifndef SECURITY_LOCAL_H
#define SECURITY_LOCAL_H
#include "global.h"

namespace Security {
bool begin();
bool configured();
uint32_t pinVersion();
// PIN dung lam mat khau AP. Chi dat/doi qua USB vat ly (Gateway se noi sau).
bool provisionUsb(const String &pin);
// Lay khoa WPA2 da suy ra tu PIN, khong tra lai PIN chu ro.
bool apKey(char key[65], uint32_t &version);
} // namespace Security
#endif
