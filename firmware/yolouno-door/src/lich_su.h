#ifndef LICH_SU_H
#define LICH_SU_H
#include "global.h"
namespace LichSu {
// Goi trong setup truoc khi cac task chay. Khong tu xoa/format khi du lieu loi.
bool begin();
tinh_trang_luu_tru trang_thai();
// Luu y dinh truoc khi quay servo. Neu tra ve 0, chi duoc phep khoa.
uint64_t chuan_bi(const thong_tin_mo_cua &thong_tin, hanh_dong_cua hanh_dong = hanh_dong_mo);
bool hoan_tat(uint64_t so_thu_tu, bool thanh_cong);
// Chi lay su kien cu nhat chua ACK sau khi da bao cac ban ghi bi ghi de.
bool su_kien_cho_gui(su_kien_cua &su_kien);
bool xac_nhan(uint64_t so_thu_tu);
bool khoang_bi_ghi_de(uint64_t &dau, uint64_t &cuoi);
bool xac_nhan_khoang_bi_ghi_de(uint64_t dau, uint64_t cuoi);
} // namespace LichSu
#endif
