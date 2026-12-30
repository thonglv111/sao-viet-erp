"""Phần các bước của phiếu công nghệ khi ghi sản lượng TỪNG NGƯỜI (17/12/2026, chỉ In Hà Phương: bật
cả `san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`). Mẫu đã duyệt:
`docs/mockups/phieu-ghi-san-luong-tung-nguoi.html`.

Mỗi công đoạn là một khối không cắt đôi: đầu bước (tên, máy, tổ, vật tư, số Nhận và Ra, ô Ngày làm) rồi
bảng Người làm / Sản lượng / Lỗi chia hai nửa, tên in sẵn để thợ viết số bên cạnh. Dải khâu đi cùng bước
đầu của nó. Bước dài hơn một trang thì tự chia theo dòng, trang sau lặp tên công đoạn và đầu cột.

Tên lấy từ `san_xuat.nguoi_xuong.nguoi_bay_san`, KHÔNG xếp lại: kế toán chép từ giấy lên màn theo đúng
thứ tự dòng.
"""
from __future__ import annotations

import math
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import CondPageBreak, Flowable, Paragraph, Table, TableStyle
from sqlalchemy.orm import Session

from ..pdf_font import THUONG
from ..san_xuat import nguoi_xuong

_RONG = 179 * mm
#: Người làm 26%, Sản lượng 15%, Lỗi 9% bề rộng, hai nửa bằng nhau.
_COT = [_RONG * t for t in (.26, .15, .09, .26, .15, .09)]
_DONG_MIN = 6.6 * mm
_DAU_COT = 4.6 * mm
#: Lề riêng của ô đầu cột Sản lượng: ô hẹp, lề thường thì "Sản lượng (cuốn)" gãy làm đôi.
_LE_SL = .8 * mm
_KHE = 2.5 * mm
_DEM = 2.2 * mm
_VIEN = colors.HexColor("#444444")
_KE = colors.HexColor("#666666")
#: Cột số thứ tự chỉ 7 mm: bớt lề để "10" trở lên không gãy thành hai dòng.
_LE_STT = [("LEFTPADDING", (0, 0), (0, 0), 4), ("RIGHTPADDING", (0, 0), (0, 0), 0)]


def _kieu(ten: str, co: float, mau: str = "#000000", **k) -> ParagraphStyle:
    return ParagraphStyle(ten, fontName=THUONG, fontSize=co, leading=co * 1.3, textColor=colors.HexColor(mau), **k)


def so_dong(so_nguoi: int) -> int:
    """Số dòng của bảng: luôn chừa ít nhất 2 ô trống; không có ai thì 3 dòng = 6 ô trống."""
    return max(3, math.ceil((so_nguoi + 2) / 2))


def xep_hai_cot(nguoi: list) -> list[tuple]:
    """Xếp xuống hết nửa trái rồi sang nửa phải: [(trái, phải)], ô trống là None."""
    n = so_dong(len(nguoi))
    o = list(nguoi) + [None] * (2 * n - len(nguoi))
    return list(zip(o[:n], o[n:]))


def ten_theo_buoc(db: Session, nodes: list[dict], ngay: date) -> dict[int, list[dict]]:
    """{id bước: người bày sẵn, đúng thứ tự của màn ghi}."""
    return {
        n["id"]: nguoi_xuong.nguoi_bay_san(
            db, department_id=n.get("to_id"), cong_viec_id=n.get("cong_viec_id"), ngay=ngay)
        for n in nodes
    }


class _Khoi(Flowable):
    """Các phần xếp chồng thành MỘT khối không bao giờ bị cắt qua trang."""

    def __init__(self, phan: list, tren: float = 0) -> None:
        super().__init__()
        self.phan = phan
        self.tren = tren

    def getSpaceBefore(self):  # noqa: N802 (tên của ReportLab). Đầu trang thì platypus bỏ khe này.
        return self.tren

    def wrap(self, rong, cao):
        self._cao = [f.wrap(rong, cao)[1] for f in self.phan]
        self.width, self.height = rong, sum(self._cao)
        return self.width, self.height

    def split(self, rong, cao):
        return []

    def draw(self):
        y = self.height
        for f, h in zip(self.phan, self._cao):
            y -= h
            f.drawOn(self.canv, 0, y)


def _bang(dong: list, rong: list, kieu: list, **k) -> Table:
    t = Table(dong, colWidths=rong, hAlign="LEFT", **k)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), _DEM),
        ("RIGHTPADDING", (0, 0), (-1, -1), _DEM),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        *kieu,
    ]))
    return t


def dai_khau(ten: str, thong_so: list) -> Table:
    """Dải khâu: nền xám nhạt, vạch trên đậm, tên khâu rồi các cặp thông số (đã dựng như phiếu cũ)."""
    return _bang(
        [[[Paragraph(escape(ten), _kieu("ptn_khau", 10)), *thong_so]]], [_RONG],
        [("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f0f0f0")),
         ("BOX", (0, 0), (-1, -1), .8, _VIEN),
         ("LINEABOVE", (0, 0), (-1, -1), 1.4, colors.black),
         ("LEFTPADDING", (0, 0), (-1, -1), 4),
         ("TOPPADDING", (0, 0), (-1, -1), 3),
         ("BOTTOMPADDING", (0, 0), (-1, -1), 4)],
    )


def _dong_phu(muc: list[tuple[str, str]], rong: float) -> Paragraph:
    """Máy, tổ, vật tư, khuôn, chờ bước nào: chảy ngang, cách nhau bằng khoảng trắng. Mẩu vừa một dòng
    thì không cho gãy; dài hơn dòng thì gãy giữa chữ nhưng nhãn vẫn dính giá trị."""
    ra = []
    for nhan, chu in muc:
        tron = f"{nhan} {chu}".strip()
        if stringWidth(tron, THUONG, 7.5) < rong:
            chu_x = escape(chu).replace(" ", "&nbsp;")
        else:
            chu_x = escape(chu)
        nhan_x = f'<font color="#777777">{escape(nhan)}</font>&nbsp;' if nhan else ""
        ra.append(nhan_x + chu_x)
    return Paragraph(("&nbsp;" * 4 + " ").join(ra), _kieu("ptn_phu", 7.5, "#444444"))


def _dau_buoc(stt: int, ten: str, muc: list, vao: str, ra: str, ngoai: bool) -> Table:
    rong_so, rong_nr, rong_ngay = 7 * mm, 42 * mm, 42 * mm
    rong_ten = _RONG - rong_so - rong_nr - rong_ngay
    o_stt = Paragraph(str(stt), _kieu("ptn_stt", 9.5))
    o_ten = [Paragraph(escape(ten), _kieu("ptn_ten", 9.5))]
    if muc:
        o_ten.append(_dong_phu(muc, rong_ten - 2 * _DEM))
    so = [(n, v) for n, v in (("Nhận", vao), ("Ra", ra)) if v]
    o_nr = _bang(
        [[Paragraph(n, _kieu("ptn_nhan", 7.5, "#666666")), Paragraph(escape(v), _kieu("ptn_so", 8.5))]
         for n, v in so], [8 * mm, rong_nr - 8 * mm - 2 * _DEM],          # nhãn hẹp để "1.000 thành phẩm" còn một dòng
        [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
         ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)],
    ) if so else ""
    o_ngay = "" if ngoai else _bang(
        [[Paragraph("Ngày làm", _kieu("ptn_ngay", 7.5, "#666666"))]], [38 * mm],
        [("BOX", (0, 0), (-1, -1), .8, _VIEN), ("VALIGN", (0, 0), (-1, -1), "TOP")], rowHeights=[8 * mm],
    )
    return _bang([[o_stt, o_ten, o_nr, o_ngay]], [rong_so, rong_ten, rong_nr, rong_ngay], [
        *_LE_STT,
        ("BOX", (0, 0), (-1, -1), .8, _VIEN), ("VALIGN", (0, 0), (1, 0), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ])


def _dau_tiep(stt: int, ten: str) -> Table:
    return _bang(
        [[Paragraph(str(stt), _kieu("ptn_stt2", 9.5)), Paragraph(escape(f"{ten} (tiếp theo)"), _kieu("ptn_ten2", 9.5))]],
        [7 * mm, _RONG - 7 * mm], [("BOX", (0, 0), (-1, -1), .8, _VIEN), *_LE_STT],
    )


def _o_nguoi(x: dict | None, trung: set[str]):
    if x is None:
        return ""
    ma = ""
    if x["ho_ten"].strip().lower() in trung and x["ma"]:
        ma = f' <font size="7" color="#666666">{escape(x["ma"])}</font>'
    return Paragraph(escape(x["ho_ten"]) + ma, _kieu("ptn_nguoi", 8.5))


def _dong_nguoi(nguoi: list[dict]) -> tuple[list, list[float]]:
    """(các dòng ô, chiều cao từng dòng). Tên dài thì xuống dòng và dòng tự cao thêm."""
    ten = [x["ho_ten"].strip().lower() for x in nguoi]
    trung = {t for t in ten if ten.count(t) > 1}
    o = [_o_nguoi(x, trung) for x in nguoi]          # dựng theo thứ tự người, rồi mới rải vào hai nửa
    dong, cao = [], []
    for trai, phai in xep_hai_cot(o):
        trai, phai = trai or "", phai or ""
        cao.append(max([_DONG_MIN] + [c.wrap(_COT[0] - 2 * _DEM, 1000)[1] + 4 for c in (trai, phai) if c]))
        dong.append([trai, "", "", phai, "", ""])
    return dong, cao


def _dau_cot(don_vi: str) -> tuple[list, float]:
    """(các ô đầu cột, chiều cao hàng). Đơn vị dài ("thành phẩm") thì chữ xuống dòng và hàng tự cao theo."""
    s = _kieu("ptn_cot", 7.5, "#444444")
    san_luong = f"Sản lượng ({don_vi})" if don_vi else "Sản lượng"
    o = [Paragraph(escape(t), s) for t in ("Người làm", san_luong, "Lỗi") * 2]
    cao = max(c.wrap(_COT[i] - 2 * (_LE_SL if i % 3 == 1 else _DEM), 1000)[1] for i, c in enumerate(o))
    return o, max(_DAU_COT, cao + 3)          # 3 pt = lề trên 1 và dưới 2 của `_bang`


def _bang_nguoi(don_vi: str, dong: list, cao: list[float]) -> Table:
    dau, cao_dau = _dau_cot(don_vi)
    return _bang([dau, *dong], _COT, [
        ("GRID", (0, 0), (-1, -1), .6, _KE),
        ("BOX", (0, 0), (-1, -1), .8, _VIEN),
        ("LINEAFTER", (2, 0), (2, -1), 1.8, colors.black),
        *[(le, (i, 0), (i, 0), _LE_SL) for i in (1, 4) for le in ("LEFTPADDING", "RIGHTPADDING")],
    ], rowHeights=[cao_dau, *cao])


def _o_giao_nhan() -> Table:
    s = _kieu("ptn_go", 7.5, "#666666")
    return _bang(
        [[Paragraph("Giao đi", s), Paragraph("Nhận về", s)]], [_RONG / 2] * 2,
        [("GRID", (0, 0), (-1, -1), .6, _KE), ("BOX", (0, 0), (-1, -1), .8, _VIEN),
         ("VALIGN", (0, 0), (-1, -1), "TOP")], rowHeights=[9 * mm],
    )


def _cao(phan: list) -> float:
    return sum(f.wrap(_RONG, 10000)[1] for f in phan)


def _chia(dau: list, b: dict, cao_trang: float) -> list[list]:
    """Một bước thành một hoặc nhiều mảng phần, mỗi mảng vừa một trang."""
    if b["ngoai"]:
        return [[*dau, _o_giao_nhan()]]
    dong, cao = _dong_nguoi(b["nguoi"])
    nguyen = [*dau, _bang_nguoi(b["don_vi"], dong, cao)]
    if _cao(nguyen) <= cao_trang:
        return [nguyen]
    mang, i, truoc = [], 0, dau
    while i < len(dong):
        con = cao_trang - _cao(truoc) - _dau_cot(b["don_vi"])[1] - 1
        j, tong = i, 0.0
        while j < len(dong) and tong + cao[j] <= con:
            tong += cao[j]
            j += 1
        j = max(j, i + 1)
        mang.append([*truoc, _bang_nguoi(b["don_vi"], dong[i:j], cao[i:j])])
        i, truoc = j, [_dau_tiep(b["stt"], b["ten"])]
    return mang


def khoi_buoc(cac_khau: list[tuple[str, list, list[dict]]], cuoi: list, cao_trang: float) -> list:
    """Flowable của cả phần các bước, theo thứ tự in.

    `cac_khau` = [(tên khâu, thông số đã dựng, [bước])]; bước = {stt, ten, muc, vao, ra, ngoai, don_vi,
    nguoi}. `cuoi` = hai ô cuối phiếu, ghép vào khối sau cùng nếu còn vừa để không đứng trơ một trang."""
    khoi: list[tuple[list, float, bool]] = []          # (phần, khe phía trên, phải sang trang mới)
    for ten_khau, thong_so, cac_buoc in cac_khau:
        dai = dai_khau(ten_khau, thong_so)
        if not cac_buoc:
            khoi.append(([dai], _KHE, False))
            continue
        for k, b in enumerate(cac_buoc):
            dau = [] if k else [dai]
            dau.append(_dau_buoc(b["stt"], b["ten"], b["muc"], b["vao"], b["ra"], b["ngoai"]))
            mang = _chia(dau, b, cao_trang)
            for m, phan in enumerate(mang):
                khoi.append((phan, _KHE, m == 0 and len(mang) > 1))
    if khoi and _cao([*khoi[-1][0], *cuoi]) <= cao_trang:
        phan, tren, moi = khoi[-1]
        khoi[-1] = ([*phan, *cuoi], tren, moi)
        cuoi = []
    ra: list = []
    for phan, tren, moi in khoi:
        if moi:
            ra.append(CondPageBreak(cao_trang - 1))
        ra.append(_Khoi(phan, tren))
    if cuoi:
        ra.append(_Khoi(cuoi))
    return ra
