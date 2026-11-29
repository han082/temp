#ifndef SIEU_AM_H
#define SIEU_AM_H

#include "global.h"

// Chi cau hinh chan, khong tao task.
void init_sieu_am();
// Ham task; main tao task nay, lay mau moi 100 ms.
void task_sieu_am(void *tham_so);
// Doc co xac nhan khep tu mau moi nhat, khong do Echo lai.
bool door_close();

#endif
