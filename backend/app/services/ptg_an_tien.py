"""Lọc tiền khỏi kết quả tính giá cho người KHAI phiếu mà không có ô "Xem chi tiết giá vốn".

Người đó vẫn cần số tờ, số con, số kẽm và định mức vật tư để biết mình khai đúng hay chưa. Danh sách dưới đây
là các ô ĐƯỢC GIỮ, không phải các ô bị bỏ: engine thêm ô tiền mới thì mặc định bị giấu.
"""
from __future__ import annotations

_META = ("so_luong", "so_san_pham", "so_thanh_phan", "tong_so_luong")

_SAN_PHAM = (
    "idx", "name", "co_giay", "so_luong", "con", "con_auto", "muc_a", "muc_b", "so_mau_a", "so_mau_b", "so_mau_pha",
    "so_kem", "so_kem_tay", "so_kem_goi_y", "kem_moi_tay", "so_trang", "trang_moi_tay", "so_to_per_sp", "so_luot",
    "so_tp_ra", "so_manh_xa", "to_net", "to_gross", "to_sau_in", "to_dau_vao", "to_nguyen", "to_ra_cuoi",
    "hao_tay", "bu_hao_tay", "bu_hao_auto", "bu_hao_chi_tiet", "loi_chuoi",
)

#: Dòng vật tư: chỉ lượng định mức. `luong`, `cong_thuc`, `cong_thuc_goc` suy từ công thức TIỀN nên không giữ.
_DINH_MUC = (
    "loai", "hang_loai", "vat_tu_id", "buoc_idx", "ten", "ten_dong", "san_pham",
    "dinh_muc", "dinh_muc_don_vi", "dinh_muc_ly_do", "dinh_muc_cong_thuc", "dinh_muc_cong_thuc_goc",
)

#: Đơn giá lưu trên thành phần. Người không xem chi tiết giá vốn không nhận, và lưu phiếu thì giữ số cũ.
COT_DON_GIA = ("don_gia_giay", "che_ban_don_gia", "don_gia_cong_in")


def _giu(d: dict, o: tuple[str, ...]) -> dict:
    return {k: d[k] for k in o if k in d}


def cau_hinh_khong_gia(tp) -> dict:
    """Cấu hình một sản phẩm tái bản (`ThanhPhanIn` hoặc dict), bỏ đơn giá của sản phẩm và của từng công đoạn."""
    d = dict(tp) if isinstance(tp, dict) else tp.model_dump(exclude_unset=True)
    ra = {k: v for k, v in d.items() if k not in COT_DON_GIA}
    ra["thanh_phams"] = [{k: v for k, v in r.items() if k != "don_gia"} for r in d.get("thanh_phams") or []]
    return ra


def ket_qua_khong_tien(result: dict | None) -> dict | None:
    """Ảnh chụp `result_json` hoặc kết quả `/preview`, bỏ mọi số tiền và mọi công thức có giá."""
    if not isinstance(result, dict):
        return None
    meta = result.get("meta") or {}
    nhom = []
    for g in result.get("groups") or []:
        if not isinstance(g, dict) or g.get("idx") != "nvl":
            continue
        dong = [_giu(r, _DINH_MUC) for r in g.get("rows") or [] if r.get("loai") == "vat_tu"]
        nhom.append({"idx": "nvl", "name": g.get("name"), "columns": [], "rows": dong})
    return {
        "meta": {**_giu(meta, _META),
                 "components": [_giu(c, _SAN_PHAM) for c in meta.get("components") or []]},
        "groups": nhom,
        "warnings": result.get("warnings") or [],
        "loi": result.get("loi") or [],
    }
