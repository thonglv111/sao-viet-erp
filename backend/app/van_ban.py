"""Chuỗi tiếng Việt không phụ thuộc DB: bỏ dấu + hạ chữ thường phía Python.

Tách khỏi `repositories/tim_khong_dau.py` (08/10/2026) để service dùng được mà không phải import
ngược từ tầng repository. `tim_khong_dau` vẫn re-export `bo_dau` và `BANG` cho chỗ cũ.
"""
from __future__ import annotations

import unicodedata

#: `{chữ có dấu: chữ trần}` — đủ 67 nguyên âm tiếng Việt + `đ`. Dựng bằng NFD cho khỏi gõ tay sai.
_NGUON = (
    "àảãáạăằẳẵắặâầẩẫấậ"
    "èẻẽéẹêềểễếệ"
    "ìỉĩíị"
    "òỏõóọôồổỗốộơờởỡớợ"
    "ùủũúụưừửữứự"
    "ỳỷỹýỵ"
)


def _tran(ch: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", ch) if unicodedata.category(c) != "Mn")


#: Xếp theo chữ ĐÍCH để REPLACE lồng gom được: mọi `a` có dấu thay về `a` trong cùng một mạch.
BANG: dict[str, str] = {ch: _tran(ch) for ch in _NGUON}
BANG["đ"] = "d"


def bo_dau(s: str | None) -> str:
    """Bỏ dấu + hạ chữ THƯỜNG phía Python — dùng cho ô tìm, và cho những danh sách nhỏ lọc ngay
    trong bộ nhớ (danh sách việc khoán của một tổ ở bàn tổ) thay vì đi thêm một vòng SQL."""
    return "".join(BANG.get(c, c) for c in (s or "").strip().lower())


# Dấu làm nên CHỮ CÁI riêng (ă â ê ô ơ ư), xếp theo đúng thứ tự bảng chữ; còn lại là dấu thanh.
_DAU_CHU = {"\u0306": 1, "\u0302": 2, "\u031b": 3}
_DAU_THANH = {"\u0300": 1, "\u0309": 2, "\u0303": 3, "\u0301": 4, "\u0323": 5}


def _khoa_viet(s: str) -> tuple[tuple, tuple]:
    """(chữ cái, dấu thanh): so hết chữ cái trước, cùng chữ cái mới xét thanh."""
    chu: list[tuple[str, int]] = []
    thanh: list[int] = []
    for c in unicodedata.normalize("NFD", s.lower()):
        if c in _DAU_CHU:
            if chu:
                chu[-1] = (chu[-1][0], _DAU_CHU[c])
        elif c in _DAU_THANH:
            if thanh:
                thanh[-1] = _DAU_THANH[c]
        else:
            chu.append(("d", 1) if c == "đ" else (c, 0))
            thanh.append(0)
    return tuple(chu), tuple(thanh)


def khoa_ten(ho_ten: str | None) -> tuple:
    """Khoá xếp người theo tên gọi (chữ cuối) rồi cả họ tên, theo bảng chữ cái tiếng Việt."""
    cac = (ho_ten or "").split()
    return (_khoa_viet(cac[-1] if cac else ""), _khoa_viet(" ".join(cac)))
