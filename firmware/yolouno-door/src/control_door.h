#ifndef CONTROL_DOOR_H
#define CONTROL_DOOR_H

#include "global.h"

// Khoi tao coi va reset trang thai chu trinh; main tao task rieng.
// Khong goi neu bo dieu khien servo cu van dang chay tren cung GPIO5.
bool init_control_door();

// Ham task. Main tao task nay sau khi khoi tao servo/cam bien.
void control_door(void *tham_so);

#endif
