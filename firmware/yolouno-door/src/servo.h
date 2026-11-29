#ifndef SERVO_H
#define SERVO_H

#include "global.h"
#include <ESP32Servo.h>

// Goi mot lan trong setup(), truoc khi dieu khien servo.
bool init_servo();

bool open_door();

bool close_door();

servo_state GET_servo_state();  




#endif
