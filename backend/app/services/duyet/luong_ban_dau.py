"""Dựng luồng duyệt ban đầu đúng bằng cách đang duyệt (thiết kế, mục "Ngày đưa lên không đổi gì").

Chỉ chạy một lần cho mỗi loại: đã có dòng `duyet_luong` thì để nguyên, chủ dự án sửa gì giữ nấy. Cờ phân hệ
của bản cài CHỈ được đọc ở đây; sau đó luồng là nguồn duy nhất nói chứng từ nào phải qua ai. Chạy trong
migration nên không đọc chứng từ, không gọi lớp loại.

Loại mới thêm vào bộ máy gọi `nguon_theo_o_quyen` rồi `ghi_luong`.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from ...models.duyet import DuyetLuong, DuyetLuongBan
from ...phan_he import CHAM_CONG, DUYET_DON_MUA, LUONG, THUONG_MAI, tat
from ...repositories import duyet_luong_ban_dau_repo as repo
from ...repositories.duyet_repo import DuyetRepository

#: Mốc "giá trị cao" của báo giá (trước VAT, gồm kê) lúc dựng luồng; sau đó sửa ở màn Quy trình duyệt.
NGUONG_GIA_TRI_CAO = 1_000_000_000

#: Màn cho đọc đơn mua: người chỉ thấy phiếu phòng mình thì cũng chỉ duyệt phiếu phòng mình.
MAN_DOC_DON_MUA = ("thu_mua", "ke_toan")

#: DB trắng chưa vai nào được tích ô duyệt: trưởng đơn vị của người lập, để không loại nào thiếu luồng.
NGUON_TRUONG_DON_VI = {"kind": "head", "level": 1, "allowSelf": True}


def nguon_theo_o_quyen(db: Session, module: str, cot: str, *, module_pham_vi: tuple[str, ...] | None = None,
                       tu_duyet: Iterable[str] = ("all", "department", "own"),
                       pham_vi_phong: str = "unit") -> list[dict]:
    """Mỗi vai đang được tích ô duyệt thành một nguồn người duyệt, giữ đúng phạm vi đang có.

    `module_pham_vi`: phạm vi lấy rộng nhất trên các màn đó thay vì trên dòng quyền của ô duyệt.
    `tu_duyet`: phạm vi nào được duyệt chứng từ của chính mình.
    `pham_vi_phong`: vai phạm vi phòng duyệt cả phòng cấp dưới (`unit`) hay đúng phòng mình (`ownUnit`)."""
    nguon = []
    for vai, pham_vi in repo.vai_co_o(db, module, cot):
        if module_pham_vi:
            pham_vi = repo.pham_vi_rong_nhat(db, vai, module_pham_vi)
        tu = {"allowSelf": True} if pham_vi in set(tu_duyet) else {}
        if pham_vi == "all":
            nguon.append({"kind": "role", "role": str(vai), **tu})
        elif pham_vi == "department":
            nguon.append({"kind": "role", "role": str(vai), "scope": pham_vi_phong, **tu})
        elif tu:  # "của tôi": người đứng tên, nếu giữ vai này
            nguon.append({"kind": "field", "field": "nguoi_dung_ten", "alsoRole": str(vai), **tu})
    return nguon


def _buoc(nguon: list[dict], tiep: str, bat_y_kien: bool) -> dict:
    return {**({"requireComment": True} if bat_y_kien else {}),
            "id": "s1", "kind": "step", "next": tiep, "title": "Duyệt", "who": nguon or [NGUON_TRUONG_DON_VI],
            "decide": "one", "whenEmpty": "error", "remindAfterHours": None, "dueAfterHours": None,
            "onOverdue": "none", "returnTo": "end", "resubmit": "restart", "allowAdd": False,
            "allowTransfer": False}


def so_do_mot_buoc(nguon: list[dict], bo_qua: list[tuple[str, list[dict]]] = (), *, bat_y_kien: bool = False) -> dict:
    """Một bước duyệt. `bo_qua`: mỗi phần tử là `(tên nhánh, bộ điều kiện)` mà thỏa thì không cần duyệt;
    tên nói điều kiện để nhìn sơ đồ biết nhánh nào là gì."""
    dau, cuoi = {"id": "start", "kind": "start", "next": "s1"}, {"id": "end", "kind": "end"}
    if not bo_qua:
        return {"schema": 2, "nodes": [dau, _buoc(nguon, "end", bat_y_kien), cuoi]}
    nhanh = [{"key": f"bo_qua_{i}", "label": ten, "active": True, "when": dk, "next": "j"}
             for i, (ten, dk) in enumerate(bo_qua, 1)]
    nhanh.append({"key": "con_lai", "label": "Còn lại", "active": True, "next": "s1"})
    return {"schema": 2, "nodes": [
        {**dau, "next": "c"},
        {"id": "c", "kind": "condition", "join": "j", "rule": {"kind": "rules"}, "branches": nhanh},
        _buoc(nguon, "j", bat_y_kien),
        {"id": "j", "kind": "join", "of": "c", "next": "end"},
        cuoi]}


KHONG_DUYET = {"schema": 2, "nodes": [{"id": "start", "kind": "start", "next": "end"},
                                      {"id": "end", "kind": "end"}]}


def _bao_gia(db: Session) -> dict:
    bo_qua = []
    if not tat(THUONG_MAI):  # Hà Phương: đơn thương mại không duyệt, còn lại chỉ báo giá đặc thù mới duyệt
        # Bản tắt phân hệ thương mại không đường nào tạo được báo giá thương mại, nên không dựng nhánh đó.
        bo_qua.append(("Đơn thương mại", [{"field": "loai_don", "op": "eq", "value": "thuong_mai"}]))
        nguong = f"{NGUONG_GIA_TRI_CAO:,}".replace(",", ".")
        bo_qua.append((f"Dưới {nguong}, không dưới vốn, trong mức khách, đủ giấy",
                       [{"field": "truoc_vat", "op": "lt", "value": NGUONG_GIA_TRI_CAO},
                        {"field": "duoi_von", "op": "eq", "value": "false"},
                        {"field": "ngoai_muc", "op": "eq", "value": "false"},
                        {"field": "thieu_giay", "op": "eq", "value": "false"}]))
    # Người duyệt báo giá phải ghi ý kiến dù đồng ý hay không (chủ chốt); đơn mua thì không.
    return so_do_mot_buoc(nguon_theo_o_quyen(db, "bao_gia", "can_approve_exception"), bo_qua, bat_y_kien=True)


def _don_mua(db: Session) -> dict:
    if tat(DUYET_DON_MUA):
        return KHONG_DUYET
    return so_do_mot_buoc(nguon_theo_o_quyen(db, "ke_toan", "can_approve", module_pham_vi=MAN_DOC_DON_MUA,
                                             pham_vi_phong="ownUnit"))


#: loại → (cột ô duyệt cần có trong `role_permissions`, hàm dựng sơ đồ)
_DUNG = {"bao_gia": ("can_approve_exception", _bao_gia), "don_mua_hang": ("can_approve", _don_mua)}


def ghi_luong(db: Session, loai: str, so_do: dict, *, ghi_de: bool = False) -> bool:
    """Ghi bản đầu của luồng. Đã có luồng thì thôi, trừ khi `ghi_de` (thêm bản mới). Không commit."""
    ma = repo.da_co_luong(db, loai)
    if ma is not None and not ghi_de:
        return False
    kho = DuyetRepository(db)
    luong = db.get(DuyetLuong, ma) if ma is not None else kho.them(DuyetLuong(loai=loai, bat=True, ban_hien_tai=0))
    luong.bat = True
    luong.ban_hien_tai += 1
    kho.them(DuyetLuongBan(luong_id=luong.id, so_ban=luong.ban_hien_tai, so_do=so_do))
    return True


#: loại đơn nhân sự → (màn, ô duyệt). Xin hủy dùng chung người với đơn gốc.
_DON_NHAN_SU = {
    "nghi_phep": ("nghi_phep", "can_approve"), "huy_nghi_phep": ("nghi_phep", "can_approve"),
    "tang_ca": ("tang_ca", "can_approve"), "huy_tang_ca": ("tang_ca", "can_approve"),
    "di_muon": ("cham_cong", "can_approve_late_early"),
}
#: Trưởng đơn vị của người đứng tên, không tự duyệt: người đó là trưởng thì lên đơn vị cấp trên.
NGUON_TRUONG_CUA_DON = {"kind": "head", "level": 1}


def dung_luong_don_nhan_su(db: Session) -> list[str]:
    """Luồng ban đầu cho năm loại đơn nhân sự: một bước gồm Trưởng đơn vị của người đứng tên, rồi vai duyệt
    phạm vi Tất cả (được tự duyệt), rồi vai phạm vi phòng (chỉ đơn trong phòng và phòng con). Đã có luồng
    thì để nguyên. Trả các loại vừa ghi. Không commit."""
    # Đọc hết trước lệnh ghi đầu tiên.
    so_do = {}
    for loai, (man, cot) in _DON_NHAN_SU.items():
        if repo.co_bang_duyet(db, cot):
            vai = nguon_theo_o_quyen(db, man, cot, tu_duyet=("all",))
            so_do[loai] = so_do_mot_buoc([NGUON_TRUONG_CUA_DON, *sorted(vai, key=lambda n: "scope" in n)])
    return [loai for loai, s in so_do.items() if ghi_luong(db, loai, s)]


#: loại chấm công → (ô duyệt, phạm vi nào đang được duyệt của chính mình). Chỉnh công: chỉ phạm vi Tất cả
#: (`_chan_tu_duyet`). Máy chấm công: trước nay không chặn tự duyệt.
_CHAM_CONG = {"chinh_cong": ("can_approve", ("all",)),
              "may_cham_cong": ("can_approve_devices", ("all", "department", "own"))}


def dung_luong_cham_cong(db: Session) -> list[str]:
    """Luồng ban đầu cho Chỉnh công và Máy chấm công: đúng những vai đang được tích ô duyệt. Không thêm Trưởng
    đơn vị như đơn nhân sự: hai ô này quyết công và máy chấm, trưởng chưa được tích thì không tự có. Chưa vai
    nào được tích thì để Trưởng đơn vị của người đứng tên. Bản tắt Chấm công không dựng gì. Không commit."""
    if tat(CHAM_CONG):
        return []
    so_do = {}
    for loai, (cot, tu_duyet) in _CHAM_CONG.items():
        if repo.co_bang_duyet(db, cot):
            vai = nguon_theo_o_quyen(db, "cham_cong", cot, tu_duyet=tu_duyet)
            so_do[loai] = so_do_mot_buoc(sorted(vai, key=lambda n: "scope" in n) or [NGUON_TRUONG_CUA_DON])
    return [loai for loai, s in so_do.items() if ghi_luong(db, loai, s)]


def dung_luong_tam_ung_ho_so(db: Session) -> list[str]:
    """Luồng ban đầu cho Cập nhật hồ sơ và Tạm ứng: đúng những vai đang được tích ô duyệt (phạm vi Tất cả
    được tự duyệt, đứng trước vai phạm vi phòng). Không thêm Trưởng đơn vị: đây là tiền và giấy tờ tùy thân,
    do bên Nhân sự duyệt, trưởng chưa được tích ô thì không tự có. Chưa vai nào được tích thì mới để Trưởng
    đơn vị của người đứng tên, để không loại nào thiếu luồng. Bản tắt Lương không dựng Tạm ứng. Không commit."""
    man = {"cap_nhat_ho_so": "nhan_su"}
    if not tat(LUONG):
        man["tam_ung"] = "luong"
    so_do = {}
    for loai, m in man.items():
        if repo.co_bang_duyet(db, "can_approve"):
            vai = nguon_theo_o_quyen(db, m, "can_approve", tu_duyet=("all",))
            so_do[loai] = so_do_mot_buoc(sorted(vai, key=lambda n: "scope" in n) or [NGUON_TRUONG_CUA_DON])
    return [loai for loai, s in so_do.items() if ghi_luong(db, loai, s)]


def dung_luong(db: Session, *, ghi_de: bool = False) -> list[str]:
    """Luồng ban đầu cho Báo giá và Đơn mua hàng. Trả các loại vừa ghi. Không commit."""
    xong = []
    for loai, (cot, dung) in _DUNG.items():
        if repo.co_bang_duyet(db, cot) and ghi_luong(db, loai, dung(db), ghi_de=ghi_de):
            xong.append(loai)
    return xong
