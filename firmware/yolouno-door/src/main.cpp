#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include "global.h"
#include "servo.h"
#include "sieu_am.h"
#include "control_door.h"
#include "gateway_serial.h"
#include "web_local.h"
#include "security.h"
#include "lich_su.h"
#include "led_firmware.h"

void setup() {
  Serial.setRxBufferSize(1024);
  Serial.begin(115200);

  // Khoi tao driver va trang thai truoc, chua cho task chay.
  init_sieu_am();
  if (!init_servo()) {
    trang_thai_cua = cua_loi_servo;
    Serial.println("Khong khoi tao duoc servo.");
    return;
  }
  init_control_door();
  if (!LichSu::begin())
    Serial.println("Loi luu lich su: tam khong nhan luot mo moi.");
  bool bao_mat_san_sang = Security::begin();
  if (!bao_mat_san_sang)
    Serial.println("Security init loi; khong bat web.");
  init_webserver();

  TaskHandle_t task_cam_bien = nullptr;
  TaskHandle_t task_cua = nullptr;
  TaskHandle_t task_serial = nullptr;
  TaskHandle_t task_web = nullptr;

  // Moi lenh tao task deu nam o main, de nhin thay toan bo he thong.
  if (xTaskCreate(task_sieu_am, "SieuAm", 3072, nullptr, 1, &task_cam_bien) != pdPASS) {
    trang_thai_cua = cua_loi_task;
    Serial.println("Khong tao duoc task sieu am.");
    return;
  }
  if (xTaskCreate(control_door, "ControlDoor", 4096, nullptr, 2, &task_cua) != pdPASS) {
    vTaskDelete(task_cam_bien);
    trang_thai_cua = cua_loi_task;
    Serial.println("Khong tao duoc task dieu khien cua.");
    return;
  }

  if (xTaskCreate(task_gateway_serial, "GatewaySerial", 6144, nullptr, 1, &task_serial) != pdPASS) {
    vTaskDelete(task_cam_bien);
    vTaskDelete(task_cua);
    trang_thai_cua = cua_loi_task;
    Serial.println("Khong tao duoc task Serial.");
    return;
  }

  if (bao_mat_san_sang &&
      xTaskCreate(task_webserver, "WebServer", 6144, nullptr, 1, &task_web) != pdPASS) {
    // Web loi thi phan cua va USB van chay.
    Serial.println("Khong tao duoc task web. Dieu khien qua Gateway van chay.");
  }

  // Mo cho cac task chay khi viec tao task da hoan tat.
  xTaskNotifyGive(task_cam_bien);
  xTaskNotifyGive(task_cua);
  xTaskNotifyGive(task_serial);
  if (task_web != nullptr)
    xTaskNotifyGive(task_web);
  if (xTaskCreate(task_led_firmware, "NeoPixel", 3072, nullptr, 1, nullptr) != pdPASS)
    Serial.println("Khong tao duoc task NeoPixel.");
}

void loop() {
  vTaskDelay(pdMS_TO_TICKS(1000));
}
