#pragma once

#include <stddef.h>
#include <stdint.h>

namespace Ota {
enum class Nguon { WEB, USB };

size_t gioi_han();
const char *phan_vung_dang_chay();
// Tra nullptr khi thanh cong. Hai task dung chung mot phien ghi.
const char *bat_dau(Nguon nguon, size_t kich_thuoc);
const char *ghi(Nguon nguon, size_t vi_tri, uint8_t *du_lieu, size_t so_byte);
const char *hoan_tat(Nguon nguon);
void huy(Nguon nguon);
bool den_luc_khoi_dong_lai();
}
