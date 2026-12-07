#include "sieu_am.h"
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

void init_sieu_am() {
    pinMode(trigger_pin, OUTPUT);
    pinMode(echo_pin, INPUT);
    digitalWrite(trigger_pin, LOW);
    portENTER_CRITICAL(&khoa_sieu_am);
    ket_qua_sieu_am = {-1, false, 0, vi_tri_cua::chua_biet};
    portEXIT_CRITICAL(&khoa_sieu_am);
}

void task_sieu_am(void *tham_so) {
    (void)tham_so;
    // Main chi cho task chay sau khi tao thanh cong ca hai task.
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    TickType_t lan_chay = xTaskGetTickCount();
    bool dang_xac_nhan = false;
    bool da_do = false;
    unsigned long bat_dau_dong = 0;
    unsigned long lan_do_cuoi = 0;
    vi_tri_cua vi_tri_gan_nhat = vi_tri_cua::chua_biet;

    for (;;) {
        digitalWrite(trigger_pin, LOW);
        delayMicroseconds(2);
        digitalWrite(trigger_pin, HIGH);
        delayMicroseconds(10);
        digitalWrite(trigger_pin, LOW);

        // Chi task cam bien cho Echo, toi da 25 ms; task cua khong doi o day.
        unsigned long echo = pulseIn(echo_pin, HIGH, ECHO_TIMEOUT_US);
        unsigned long bay_gio = millis();
        float cm = echo * 0.0343f / 2.0f;
        bool hop_le = echo != 0 && cm >= 2.0f && cm <= 400.0f;

        if (da_do && bay_gio - lan_do_cuoi > DU_LIEU_CU_MS) {
            dang_xac_nhan = false;
        }
        da_do = true;
        lan_do_cuoi = bay_gio;

        if (hop_le && cm < NGUONG_DONG_CM) {
            if (!dang_xac_nhan) {
                dang_xac_nhan = true;
                bat_dau_dong = bay_gio;
            }
        } else {
            dang_xac_nhan = false;
        }

        const bool da_dong = dang_xac_nhan && bay_gio - bat_dau_dong >= XAC_NHAN_DONG_MS;
        // Chi doi vi tri hien thi khi co phep do xac dinh duoc cua mo hoac dong.
        if (da_dong) {
            vi_tri_gan_nhat = vi_tri_cua::dong;
        } else if (hop_le && cm >= NGUONG_DONG_CM) {
            vi_tri_gan_nhat = vi_tri_cua::mo;
        }
        const du_lieu_sieu_am mau = {hop_le ? cm : -1, da_dong, bay_gio, vi_tri_gan_nhat};

        // Chi khoa trong luc copy, khong giu khoa khi cho Echo.
        portENTER_CRITICAL(&khoa_sieu_am);
        ket_qua_sieu_am = mau;
        portEXIT_CRITICAL(&khoa_sieu_am);

        vTaskDelayUntil(&lan_chay, pdMS_TO_TICKS(CHU_KY_SIEU_AM_MS));
    }
}

bool door_close() {
    return lay_du_lieu_sieu_am().da_dong;
}
