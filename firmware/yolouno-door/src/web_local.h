#ifndef WEB_LOCAL_H
#define WEB_LOCAL_H

#include "global.h"

// Khai bao route; khong tao task, khong cho Wi-Fi ket noi trong setup.
void init_webserver();
// Main tao task nay: captive portal, trang thai va API mo/khoa local.
void task_webserver(void *tham_so);

#endif
