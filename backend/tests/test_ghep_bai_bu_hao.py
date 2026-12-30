"""Bù hao gõ tay của bài đi vào chuỗi bước chung: kho cấp và xưởng làm ra cùng một số
(spec 2026-12-23 mục 6.5)."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.bai_ghep import TT_DA_PHAT_HANH, BaiGhep
from app.models.bai_ghep_cong_doan import BaiGhepCongDoan
from app.models.cong_doan import CongDoan
from app.models.vat_lieu_kho import GiayNguyen
from tests.test_duong_nong import _login
from tests.test_ghep_bai_dong_bo import _lay, _luu
from tests.test_lenh_chuan_bi_giay import _ton
from tests.test_ghep_bai_trong_lenh import API, _ghep, _lsx, _nen, _ok

HAO_IN, HAO_CAN = 100, 50
BUOC = ("GB-XA", "GB-IN", "GB-CAN", "GB-BE", "GB-DAN")


def _bai(client, *, hao_xa=0, buoc=BUOC, tach="GB-CAN", don_vi_be="cai"):
    """Hai lệnh 1.000 cái, 4 con mỗi tờ (250 tờ in), giấy nguyên xả 2, phần chung kéo tới `tach`."""
    ids = _nen()
    db = SessionLocal()
    try:
        xa = CongDoan(ma="GB-XA", ten="Xả giấy", nhom="prepress", don_vi_vao="to_nguyen",
                      don_vi_ra="to", kieu_bu_hao="co_dinh", so_to_bu_hao=hao_xa)
        giay = GiayNguyen(ma="G-BH", ten="Ivory 300", loai="giay", gsm=300, don_gia=3_000,
                          don_vi_gia="to", don_vi_them=["to", "kg"])
        db.add_all([xa, giay])
        for ma, so in (("GB-IN", HAO_IN), ("GB-CAN", HAO_CAN)):
            cd = db.get(CongDoan, ids[ma])
            cd.kieu_bu_hao, cd.so_to_bu_hao = "co_dinh", so
        db.get(CongDoan, ids["GB-BE"]).don_vi_ra = don_vi_be
        db.get(CongDoan, ids["GB-DAN"]).don_vi_vao = don_vi_be
        db.commit()
        _ton(db, "G-BH", 790, 1090, "to", 999_999)     # kho có khổ nguyên ⇒ bài lấy tờ to, xả 2
        ids["GB-XA"], ids["giay"] = xa.id, giay.id
    finally:
        db.close()
    qc = {"giay_id": ids["giay"], "kho_nguyen_dai": 1090, "kho_nguyen_rong": 790, "so_manh_xa": 2}
    lsx_ids = [_lsx(ids, i, buoc=buoc, qc=qc) for i in (1, 2)]
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, lsx_ids))
    data = {"so_con": [{"lsx_id": i, "so_con_tren_to": 4} for i in lsx_ids]}
    if tach:
        data["tach_sau_cong_doan_id"] = ids[tach]
    return ids, h, lsx_ids, _luu(client, h, bai["id"], **data)


def _so_buoc(bai_id) -> dict[str, tuple[int, int, int]]:
    """Số ĐÃ GHI xuống bước chung: `{tên: (vào, ra, hao)}`."""
    db = SessionLocal()
    try:
        return {c.ten: (int(c.so_luong_vao), int(c.so_luong_ra), int(c.hao_hut))
                for c in db.scalars(select(BaiGhepCongDoan).where(
                    BaiGhepCongDoan.bai_ghep_id == bai_id))}
    finally:
        db.close()


def _so_do(client, h, bai_id) -> dict[str, tuple[int, int, int]]:
    sd = _ok(client.get(f"{API}/{bai_id}/so-do", headers=h))
    return {g["ten"]: (int(g["so_luong_vao"]), int(g["so_luong_ra"]), int(g["hao_hut"]))
            for g in sd["gop"]}


def _giay(client, h, bai_id) -> int:
    vt = _ok(client.get(f"{API}/{bai_id}/vat-tu-hieu-luc", headers=h))
    dong = [x for x in vt["items"] if x["hang_loai"] == "giay"]
    assert len(dong) == 1, vt
    return int(dong[0]["tong_can"])


def test_de_trong_thi_y_nhu_truoc(client):
    ids, h, _, bai = _bai(client)
    buoc = {"Xả giấy": (200, 400, 0), "In offset": (400, 300, 100), "Cán màng": (300, 250, 50)}
    assert _so_buoc(bai["id"]) == _so_do(client, h, bai["id"]) == buoc
    st = bai["so_to"]
    assert (st["so_to_tot"], st["tong_to"], st["to_nguyen_can"]) == (250, 400, 200)
    assert _giay(client, h, bai["id"]) == 200


def _go_tay_cu(bai_id: int, hao: int, trang_thai: str | None = None) -> None:
    """Số gõ tay còn nằm trong DB từ trước khi bỏ ô nhập."""
    db = SessionLocal()
    try:
        bg = db.get(BaiGhep, bai_id)
        bg.hao_hut_setup, bg.hao_hut_chay = hao, 0
        if trang_thai:
            bg.trang_thai = trang_thai
        db.commit()
    finally:
        db.close()


def test_bai_chua_phat_hanh_tinh_theo_danh_muc_du_con_so_go_tay_cu(client):
    ids, h, _, bai = _bai(client)
    truoc = _so_buoc(bai["id"])
    _go_tay_cu(bai["id"], 30)

    sau = _luu(client, h, bai["id"], ghi_chu="x", bu_hao=5)       # `bu_hao` gửi lên bị bỏ qua

    assert sau["so_to"]["hao_ap_dung"] == bai["so_to"]["hao_de_xuat"] == 150
    assert sau["so_to"]["tong_to"] == bai["so_to"]["tong_to"]
    assert _so_buoc(bai["id"]) == truoc


def test_bai_da_phat_hanh_giu_so_da_giao_cho_xuong(client):
    ids, h, _, bai = _bai(client)
    truoc = _so_buoc(bai["id"])
    _go_tay_cu(bai["id"], 30, TT_DA_PHAT_HANH)

    st = _ok(client.get(f"{API}/{bai['id']}", headers=h))["so_to"]

    assert (st["hao_ap_dung"], st["tong_to"]) == (30, 280)
    assert _so_do(client, h, bai["id"]) == truoc == _so_buoc(bai["id"])


def test_be_chung_ra_tong_so_con_cua_bai_va_moi_lenh_doc_dung_phan_minh(client):
    """Bế chung đổi tờ in sang con: ra đủ con của mọi lệnh trên tờ, lệnh con đọc phần của nó."""
    _, h, (a, b), bai = _bai(client, tach="GB-BE", don_vi_be="con")
    bai = _luu(client, h, bai["id"], so_con=[{"lsx_id": a, "so_con_tren_to": 4},
                                             {"lsx_id": b, "so_con_tren_to": 6}])
    buoc = _so_buoc(bai["id"])
    to = buoc["Bế"][0]
    assert buoc["Bế"] == (to, to * 10, 0) == _so_do(client, h, bai["id"])["Bế"]
    for lsx_id, con in ((a, 4), (b, 6)):
        de = _ok(client.get(f"/api/lsx/{lsx_id}", headers=h))["bai_ghep"]["buoc_bi_de"]
        theo_ten = {x["ten"]: (int(x["so_luong_vao"]), int(x["so_luong_ra"])) for x in de.values()}
        assert theo_ten["Bế"] == (to, to * con)
        assert theo_ten["Xả giấy"] == (200, 400), "xả là chung cả tờ, không chia theo con"
