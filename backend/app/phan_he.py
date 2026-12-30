"""Phân hệ TẮT theo bản cài (docs/prd-tat-phan-he-theo-ban-cai.md).

In Hà Phương dùng chung code với Sao Việt Nhật nhưng không dùng lương, tiền khoán, hoa hồng, giao
hàng. Tắt bằng `PHAN_HE_TAT`, KHÔNG xoá code: bản tách merge `svn/dev` định kỳ, xoá là lần nào cũng
xung đột. Bảng, migration, import chéo giữ nguyên — sản xuất / kế toán còn gọi chốt kỳ lương, mà tắt
lương thì không kỳ nào bị khoá nên các chốt đó tự không bao giờ chặn.

Cổng chính nằm ở `AuthorizationService`: module của phân hệ tắt coi như MỌI vai không có quyền, kể cả
admin ⇒ thanh bên tự ẩn, router trả 403, ma trận không hiện. Phần nằm TRONG màn khác (tab Khoán của
Công đoạn, cột tiền ở Việc của tổ…) giao diện tự ẩn theo `phan_he_tat` của `/api/auth/permissions`.
"""
from __future__ import annotations

import re

from .config import get_settings

LUONG = "luong"
KHOAN = "khoan"
HOA_HONG = "hoa_hong"
GIAO_HANG = "giao_hang"
TAI_SAN = "tai_san"
CHAM_CONG = "cham_cong"
SUA_CHUA = "sua_chua"
# Kê giá ở báo giá (03/11/2026): không có module riêng, tắt thì kê luôn 0, rào kê của khách bỏ qua.
KE_GIA = "ke_gia"
# CHỈ In Hà Phương (08/11/2026): hàng thương mại và giao hàng kiểu Hà Phương. Mặc định TẮT, bật bằng
# `PHAN_HE_BAT` (docs/design-hang-thuong-mai-ha-phuong.md, docs/design-giao-hang-ha-phuong.md).
# Duyệt đơn mua ở Kế toán (13/11/2026). Tắt thì nút Gửi duyệt ở Mua hàng thành Chốt đơn: đơn sang Đã duyệt
# ngay, người chốt ghi là người duyệt, mục Kế toán > Đơn mua hàng ẩn khỏi thanh bên (In Hà Phương tắt).
DUYET_DON_MUA = "duyet_don_mua"
# Thuê gia công (17/11/2026): màn Thuê gia công, bước loại Thuê ngoài ở lệnh / bài ghép, nút thuê trọn gói,
# hàng chờ trả tiền gia công ở Phiếu chi. Tắt thì không đặt được bước thuê ngoài mới (In Hà Phương tắt).
THUE_GIA_CONG = "thue_gia_cong"
THUONG_MAI = "thuong_mai"
GIAO_HANG_HP = "giao_hang_hp"
# CHỈ In Hà Phương (18/11/2026), bật bằng `PHAN_HE_BAT`, không có module riêng:
# - sắp xếp bảng việc Kế hoạch tổ theo tên giấy / định lượng;
# - chuyển kho thành phẩm: thành phẩm ra khỏi Kho thành phẩm sang kho khác (vd Cửa hàng) và ngược lại;
# - ghi sản lượng từng người: mỗi người làm một số, số của lần ghi là tổng các số đó.
SAP_XEP_GIAY = "sap_xep_giay"
CHUYEN_KHO_TP = "chuyen_kho_tp"
SAN_LUONG_TUNG_NGUOI = "san_luong_tung_nguoi"
# CHỈ In Hà Phương (30/11/2026, docs/design-ha-phuong-30-11-2026.md), bật bằng `PHAN_HE_BAT`:
# - chọn hàng của khách khác ở ô tên sản phẩm phiếu tính giá để chép cấu hình (không gắn mã);
# - người liên hệ có mã, lưu trên chứng từ, lọc ngăn khách và công nợ theo người liên hệ;
# - điều chuyển kho hai bước (kho đi xuất, kho nhận nhập) + người quản lý từng kho.
CHEP_HANG_KHACH_KHAC = "chep_hang_khach_khac"
LOC_THEO_LIEN_HE = "loc_theo_lien_he"
DIEU_CHUYEN_HAI_BUOC = "dieu_chuyen_hai_buoc"
# Nhập / xuất qua lại với MISA (01/12/2026): không có module riêng, tắt thì router `/api/misa` trả 404 và
# nút Xuất MISA / Nhập từ MISA ẩn ở mọi màn. Sao Việt Nhật bật, In Hà Phương tắt bằng `PHAN_HE_TAT`.
MISA = "misa"
# App điện thoại (06/12/2026, docs/superpowers/specs/2026-12-05-app-cham-cong-design.md): mã điện thoại,
# GPS giả, luật K, trang Tải app, cài đặt app. Mặc định TẮT; bật bằng `PHAN_HE_BAT` có tên này HOẶC env
# `APP_DIEN_THOAI=true` (staging). Tắt thì máy chủ bỏ qua header app và `X-Van-Tay`, các đường app trả 404:
# hành vi y hệt trước khi có app.
APP_DIEN_THOAI = "app_dien_thoai"
# Chấm công có ảnh khuôn mặt (08/12/2026, docs/superpowers/specs/2026-12-08-cham-cong-khuon-mat-design.md).
# Mặc định TẮT; bật bằng `PHAN_HE_BAT` có tên này HOẶC env `KHUON_MAT=true` (deploy.yml). Tắt thì chấm công
# bỏ qua ảnh gửi lên, API ảnh trả 404, không camera, không cột ảnh.
KHUON_MAT = "khuon_mat"
# Nhãn "Nghi mặt giả" ở Nhật ký chấm công (10/12/2026). Mặc định TẮT; bật bằng `PHAN_HE_BAT` có tên này HOẶC
# env `KHUON_MAT_NHAN_GIA=true` (deploy.yml, Sao Việt Nhật staging lẫn production). Tắt thì máy vẫn chấm và lưu `mat_that_diem`.
NHAN_MAT_GIA = "nhan_mat_gia"
# Xuất kho âm (11/12/2026, docs/superpowers/plans/2026-12-11-xuat-kho-am.md): giấy và vật tư xuất quá tồn được,
# hàng nhập sau tự bù. Mặc định TẮT; bật bằng `PHAN_HE_BAT` có tên này HOẶC env `XUAT_KHO_AM=true` (deploy.yml,
# Sao Việt Nhật staging lẫn production). Tắt thì kho chặn xuất quá tồn như cũ.
XUAT_KHO_AM = "xuat_kho_am"
# Sản xuất tại xưởng (15/12/2026, docs/superpowers/plans/2026-12-15-san-xuat-tai-xuong-hp.md): CHỈ In Hà Phương,
# bật bằng `PHAN_HE_BAT`. Một mục "Sản xuất tại xưởng" thay Kế hoạch và Việc của tổ: quản đốc xem, xin vật tư,
# Bắt đầu/Tạm dừng/Kết thúc; kế toán nhập sản lượng từ tờ giấy. Tắt thì Sao Việt Nhật y nguyên.
SAN_XUAT_TAI_XUONG = "san_xuat_tai_xuong"
# KCS (16/12/2026, docs/superpowers/plans/2026-12-16-bo-kcs-ha-phuong.md): module KCS và Tiêu chí KCS. Tắt bằng
# `PHAN_HE_TAT`; thành phẩm sang kho bằng nút Gửi nhập kho ở bước cuối. In Hà Phương bấm ở màn Sản xuất tại xưởng,
# Sao Việt Nhật (tắt từ 23/12/2026) bấm trong Việc của tổ.
KCS = "kcs"
# Trưởng phòng chia việc (25/12/2026): mặc định ẨN, bật bằng `PHAN_HE_BAT`. Tắt thì việc chờ của mọi vai là hàng
# "Ai rảnh thì nhận": không chia, chia lại, thu lại, tách món; cấu hình "Trưởng phòng chia" đã lưu được đọc như
# "Ai rảnh thì nhận". Không sửa dữ liệu, bật lại là chạy đủ như trước.
CHIA_VIEC = "chia_viec"
# Gọi sản phẩm trên tờ in là "bát" (28/12/2026): CHỈ In Hà Phương, bật bằng `PHAN_HE_BAT`, không có module
# riêng. Chỉ đổi CHỮ người dùng thấy (kèm tên công đoạn hệ thống TGI); mã đơn vị `con`, tên biến, tên cột,
# tên trường API giữ nguyên. Tắt thì Sao Việt Nhật y nguyên từng chữ.
CHU_BAT = "chu_bat"
CHI_BAT_KHI_KHAI = frozenset({CHU_BAT, CHIA_VIEC, SAN_XUAT_TAI_XUONG, XUAT_KHO_AM, NHAN_MAT_GIA, KHUON_MAT, APP_DIEN_THOAI, THUONG_MAI, GIAO_HANG_HP, SAP_XEP_GIAY, CHUYEN_KHO_TP, SAN_LUONG_TUNG_NGUOI,
                              CHEP_HANG_KHACH_KHAC, LOC_THEO_LIEN_HE, DIEU_CHUYEN_HAI_BUOC})
CAC_PHAN_HE = (LUONG, KHOAN, HOA_HONG, GIAO_HANG, TAI_SAN, CHAM_CONG, SUA_CHUA, KE_GIA, THUONG_MAI,
               GIAO_HANG_HP, DUYET_DON_MUA, THUE_GIA_CONG, SAP_XEP_GIAY, CHUYEN_KHO_TP, SAN_LUONG_TUNG_NGUOI,
               CHEP_HANG_KHACH_KHAC, LOC_THEO_LIEN_HE, DIEU_CHUYEN_HAI_BUOC, MISA, APP_DIEN_THOAI, KHUON_MAT,
               NHAN_MAT_GIA, XUAT_KHO_AM, SAN_XUAT_TAI_XUONG, KCS, CHIA_VIEC, CHU_BAT)

# Module quyền mất hẳn khi tắt phân hệ. `khoan` / `hoa_hong` không có module riêng — chúng nằm
# trong màn khác nên tắt bằng cờ ở service và giao diện.
MODULE_CUA_PHAN_HE: dict[str, frozenset[str]] = {
    LUONG: frozenset({"luong"}),
    GIAO_HANG: frozenset({"giao_hang", "dm_xe"}),
    TAI_SAN: frozenset({"tai_san"}),
    # Chấm công kéo theo nghỉ phép, tăng ca, đi muộn về sớm, yêu cầu chỉnh công (03/11/2026).
    CHAM_CONG: frozenset({"cham_cong", "yeu_cau_chinh_cong", "nghi_phep", "tang_ca", "di_muon"}),
    # Sửa chữa & bảo dưỡng: Sửa chữa máy + Phiếu bảo trì (03/11/2026). `may-chon` của router
    # ky_thuat_may gác theo quyền tổ, không theo module ⇒ bàn tổ vẫn Đổi máy được.
    SUA_CHUA: frozenset({"ky_thuat_may", "phieu_bao_tri"}),
    # Báo giá + đơn hàng thương mại tách ô quyền khỏi sản xuất (30/11/2026).
    THUONG_MAI: frozenset({"hang_thuong_mai", "bao_gia_thuong_mai", "don_ban_thuong_mai"}),
    GIAO_HANG_HP: frozenset({"xe_giao_hang"}),
    THUE_GIA_CONG: frozenset({"thue_gia_cong"}),
    SAN_XUAT_TAI_XUONG: frozenset({"san_xuat_xuong"}),
    KCS: frozenset({"kcs", "dm_kcs_tieu_chi"}),
}
# Dòng quyền ĐỘNG theo tổ và theo Kế hoạch bộ phận (17/12/2026): một mục thanh bên = một dòng quyền. Bật Sản xuất
# tại xưởng thì hai loại mục đó không còn trên thanh bên ⇒ dòng quyền của chúng cũng tắt, như module của phân hệ tắt.
_DONG_BO_KHI_BAT_XUONG = ("to_sx_", "ke_hoach_bp_")


def phan_he_tat() -> frozenset[str]:
    """Tập phân hệ đang tắt. Đọc lại mỗi lần (rẻ) để test đổi `settings.phan_he_tat` là ăn ngay.

    = `PHAN_HE_TAT` ∪ (phân hệ chỉ-bật-khi-khai − `PHAN_HE_BAT`). Gộp ở đây nên mọi cổng sẵn có (quyền,
    router, ma trận, `useTat` ở giao diện) tự gác cả phân hệ mới, không phải sửa cổng nào."""
    s = get_settings()
    def _tach(chuoi: str | None) -> frozenset[str]:
        return frozenset(t.strip().lower() for t in (chuoi or "").split(",") if t.strip())
    bat = _tach(getattr(s, "phan_he_bat", ""))
    if getattr(s, "app_dien_thoai", False):
        bat = bat | {APP_DIEN_THOAI}
    if getattr(s, "khuon_mat", False):
        bat = bat | {KHUON_MAT}
    if getattr(s, "khuon_mat_nhan_gia", False):
        bat = bat | {NHAN_MAT_GIA}
    if getattr(s, "xuat_kho_am", False):
        bat = bat | {XUAT_KHO_AM}
    return _tach(s.phan_he_tat) | (CHI_BAT_KHI_KHAI - bat)


def tat(ten: str) -> bool:
    return ten in phan_he_tat()


def chu_con(hoa: bool = False) -> str:
    """Chữ gọi sản phẩm trên tờ in: "con", bản cài bật `chu_bat` thì "bát". `hoa` = viết hoa đầu câu."""
    chu = "con" if tat(CHU_BAT) else "bát"
    return chu.capitalize() if hoa else chu


# Chữ "con" đứng riêng. Không khớp `so_con`, `{con}`, "còn".
_CHU_CON = re.compile(r"(?<![\w.\-_${])(con|Con)(?![\w\-_}])")


def chu_he_thong(chuoi: str) -> str:
    """Đổi chữ "con" trong một câu CỐ ĐỊNH của hệ thống (nhãn biến, nhãn chặng, hằng khai ở đầu module).

    CHỈ đưa vào đây câu do code viết, nơi "con" chắc chắn là sản phẩm trên tờ. Không đưa tên hàng, ghi chú
    người dùng gõ, cũng không đưa câu có "tổ con", "dòng con"."""
    if tat(CHU_BAT) or not chuoi:
        return chuoi
    return _CHU_CON.sub(lambda m: "Bát" if m.group(1) == "Con" else "bát", chuoi)


def module_bi_tat(module_key: str) -> bool:
    tat_ = phan_he_tat()
    if module_key.startswith(_DONG_BO_KHI_BAT_XUONG) and SAN_XUAT_TAI_XUONG not in tat_:
        return True
    # Phiếu giao hàng thay nút Xuất hàng: chỉ có ở bản cài TẮT màn Giao hàng (đối nhau).
    if module_key == "phieu_giao_hang" and GIAO_HANG not in tat_:
        return True
    return any(module_key in ds for ph, ds in MODULE_CUA_PHAN_HE.items() if ph in tat_)


def chia_viec_bat() -> bool:
    return not tat(CHIA_VIEC)


def chan_khi_tat(ten: str):
    """Dependency gắn cả router: phân hệ tắt ⇒ 404 cho MỌI đường, kể cả đường "của tôi" (phiếu lương,
    tạm ứng của tôi) vốn không đi qua cổng quyền module."""
    from fastapi import HTTPException, status

    def dependency() -> None:
        if tat(ten):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="Phân hệ này không dùng ở bản cài hiện tại")

    return dependency
