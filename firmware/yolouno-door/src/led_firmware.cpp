#include "led_firmware.h"
#include <Arduino.h>
#include <esp32-hal-rgb-led.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

namespace {
constexpr uint8_t PIN_NEOPIXEL = 45;
constexpr uint8_t DO_SANG = 64;
constexpr uint32_t MAU = SMART_DOOR_NEOPIXEL_COLOR;
constexpr unsigned long CHU_KY_NUA_NHIP_MS = 500;

constexpr uint8_t kenh_mau(unsigned vi_tri) {
  return ((MAU >> vi_tri) & 0xFF) * DO_SANG / 255;
}
}

void task_led_firmware(void *) {
  TickType_t nhip = xTaskGetTickCount();
  for (;;) {
    rgbLedWrite(PIN_NEOPIXEL, kenh_mau(16), kenh_mau(8), kenh_mau(0));
    vTaskDelayUntil(&nhip, pdMS_TO_TICKS(CHU_KY_NUA_NHIP_MS));
    rgbLedWrite(PIN_NEOPIXEL, 0, 0, 0);
    vTaskDelayUntil(&nhip, pdMS_TO_TICKS(CHU_KY_NUA_NHIP_MS));
  }
}
