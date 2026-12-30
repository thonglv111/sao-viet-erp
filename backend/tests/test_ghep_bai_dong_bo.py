"""Máy tự gộp bước, vật tư và khuôn của bước chung (spec 2026-12-23 mục 6.2, 6.3, 6.4)."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.audit import AuditLog
from app.models.bai_ghep import TT_DA_PHAT_HANH, BaiGhep
from app.models.bai_ghep_cong_doan import (
    BaiGhepCongDoan, BaiGhepCongDoanMap, BaiGhepCongDoanVatTu,
)
from app.models.cong_doan import CongDoan
from app.models.khuon_be import KhuonBe
from app.models.lsx import Lsx, LsxCongDoan, LsxCongDoanPhuThuoc, LsxCongDoanVatTu
from app.services.san_xuat.snapshot import _khuon
from tests.test_duong_nong import _login
from tests.test_ghep_bai_trong_lenh import API, BUOC_HOP, _ghep, _lsx, _nen, _ok


def _bai(client, *buoc_moi_lenh, qc=None, ai="lam"):
    """Mỗi phần tử là routing của một lệnh; trả `(ids, h, lsx_ids, bài)`."""
    ids = _nen()
    lsx_ids = [_lsx(ids, n, buoc=buoc, qc=(qc or {}).get(n), ai=ai)
               for n, buoc in enumerate(buoc_moi_lenh, start=1)]
    h = _login(client, "gb_lam")
    return ids, h, lsx_ids, _ok(_ghep(client, h, lsx_ids))


def _chung(bai_id) -> list[tuple[str, list[int]]]:
    """`[(tên bước chung, các lệnh)]` theo thứ tự chạy."""
    db = SessionLocal()
    try:
        return [
            (c.ten, sorted(m.lsx_id for m in c.thanh_phans))
            for c in db.scalars(
                select(BaiGhepCongDoan).where(BaiGhepCongDoan.bai_ghep_id == bai_id)
                .order_by(BaiGhepCongDoan.thu_tu, BaiGhepCongDoan.id))
        ]
    finally:
        db.close()


def _ten_chung(bai_id) -> list[str]:
    return [t for t, _ in _chung(bai_id)]


def _step_keys(bai_id) -> dict[str, str]:
    db = SessionLocal()
    try:
        return {c.ten: c.step_key for c in db.scalars(
            select(BaiGhepCongDoan).where(BaiGhepCongDoan.bai_ghep_id == bai_id))}
    finally:
        db.close()


def _lay(client, h, bai_id):
    return _ok(client.get(f"{API}/{bai_id}", headers=h))


def _luu(client, h, bai_id, **data):
    return _ok(client.put(f"{API}/{bai_id}", headers=h, json=data))


def _buoc(db, lsx_id: int, cong_doan_id: int) -> LsxCongDoan:
    return db.scalar(select(LsxCongDoan).where(
        LsxCongDoan.lsx_id == lsx_id, LsxCongDoan.cong_doan_id == cong_doan_id)
        .order_by(LsxCongDoan.thu_tu))


def _sua_routing(client, h, lsx_id, sua):
    """Lưu lại routing của lệnh qua API thật; `sua(rows)` chỉnh danh sách bước."""
    goc = _ok(client.get(f"/api/lsx/{lsx_id}", headers=h))
    rows = [
        {"step_key": c["step_key"], "cong_doan_id": c["cong_doan_id"], "ten": c["ten"],
         "nhom": c["nhom"], "loai_buoc": c["loai_buoc"], "department_id": c["department_id"]}
        for c in goc["cong_doans"]
    ]
    r = client.put(f"/api/lsx/{lsx_id}/routing", headers=h, json={"cong_doans": sua(rows)})
    assert r.status_code == 200, r.text


# --- 6.2 --------------------------------------------------------------------

def test_luat_1_2_cong_doan_truoc_in_chi_mot_lenh_co_thi_de_rieng(client):
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, ("GB-IN", "GB-CAN", "GB-BE", "GB-DAN"))
    assert _chung(bai["id"]) == [("In offset", [a, b]), ("Cán màng", [a, b]), ("Bế", [a, b])]

    ids2, h2, lsx2, bai2 = _bai_them(client, ids, h, BUOC_HOP, BUOC_HOP)
    assert _ten_chung(bai2["id"]) == ["Ghi kẽm", "In offset", "Cán màng", "Bế"]


def _bai_them(client, ids, h, *buoc_moi_lenh):
    lsx_ids = [_lsx(ids, n, buoc=buoc) for n, buoc in enumerate(buoc_moi_lenh, start=3)]
    return ids, h, lsx_ids, _ok(_ghep(client, h, lsx_ids))


def test_luat_2_buoc_gop_vao_sinh_vong_thi_de_rieng(client):
    """CTP → Cán ở lệnh này, Cán → CTP ở lệnh kia: gộp cả hai là vòng, chỉ một trong hai được gộp."""
    ids, h, _l, bai = _bai(
        client, ("GB-CTP", "GB-CAN", "GB-IN", "GB-BE", "GB-DAN"),
        ("GB-CAN", "GB-CTP", "GB-IN", "GB-BE", "GB-DAN"))
    ten = _ten_chung(bai["id"])
    assert "In offset" in ten and len([t for t in ten if t in ("Ghi kẽm", "Cán màng")]) == 1, ten


def test_luat_3_in_hai_luot_deu_gop_va_o_tach_sau_ghi_luot_cuoi(client):
    buoc = ("GB-CTP", "GB-IN", "GB-IN", "GB-CAN", "GB-BE", "GB-DAN")
    ids, h, _lsx_ids, bai = _bai(client, buoc, buoc)
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset", "In offset", "Cán màng", "Bế"]
    assert [d["ten"] for d in bai["doan_chung"]] == ["In offset", "Cán màng", "Bế"]


def test_luat_4_5_doan_chung_dung_cho_lech_dau_tien_va_bo_buoc_cuoi(client):
    ids, h, _l, bai = _bai(client, BUOC_HOP, BUOC_HOP)
    assert [d["ten"] for d in bai["doan_chung"]] == ["In offset", "Cán màng", "Bế"], \
        "Dán là bước cuối, không bao giờ vào đoạn chung"
    ids2, h2, _l2, bai2 = _bai_them(
        client, ids, h, BUOC_HOP, ("GB-CTP", "GB-IN", "GB-BE", "GB-CAN", "GB-DAN"))
    assert [d["ten"] for d in bai2["doan_chung"]] == ["In offset"]


def test_luat_5_lenh_ket_thuc_o_in_thi_in_van_gop(client):
    ids, h, _l, bai = _bai(client, ("GB-CTP", "GB-IN"), BUOC_HOP)
    assert "In offset" in _ten_chung(bai["id"])
    assert bai["thieu_chu"] == ["LSX-GB-1 chưa có công đoạn sau In để tách hàng"]
    # Máy viết đơn vị ra của bước cuối thành "cái" — đồng bộ lại vẫn phải in chung.
    _luu(client, h, bai["id"], kho_in_dai=650, kho_in_rong=430)
    assert "In offset" in _ten_chung(bai["id"])


def test_luat_6_tach_sau_gop_toi_dung_buoc_da_chon_va_lui_ve_in(client):
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    assert bai["tach_sau_cong_doan_id"] is None
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset", "Cán màng", "Bế"], "tự động"
    sau = _luu(client, h, bai["id"], tach_sau_cong_doan_id=ids["GB-CAN"])
    assert sau["tach_sau_cong_doan_id"] == ids["GB-CAN"]
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset", "Cán màng"]

    r = client.put(f"{API}/{bai['id']}", headers=h, json={"tach_sau_cong_doan_id": ids["GB-DAN"]})
    assert r.status_code == 400, r.text

    # Lệnh b bỏ Cán → bước đã chọn không còn hợp lệ → về tự động (lệch ngay sau In), có nhật ký.
    _sua_routing(client, h, b, lambda rows: [x for x in rows if x["cong_doan_id"] != ids["GB-CAN"]])
    assert _lay(client, h, bai["id"])["tach_sau_cong_doan_id"] is None
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset"]
    db = SessionLocal()
    try:
        assert any("về tự động" in r.detail for r in db.scalars(
            select(AuditLog).where(AuditLog.target == f"bai_ghep:{bai['id']}")))
    finally:
        db.close()


def test_luat_7_in_khac_kieu_thi_bai_van_tao_va_noi_khac_o_dau(client):
    ids, h, _l, bai = _bai(client, BUOC_HOP, BUOC_HOP, qc={2: {"quy_cach_in": "tu_tro"}})
    assert "In offset" not in _ten_chung(bai["id"])
    assert "Bước In của các lệnh khác nhau" in bai["loi_in"] and "kiểu in" in bai["loi_in"]
    assert bai["doan_chung"] == []


def test_luat_7_lenh_khong_co_buoc_in(client):
    ids, h, _l, bai = _bai(client, ("GB-CTP", "GB-CAN", "GB-DAN"), BUOC_HOP)
    assert "LSX-GB-1" in bai["loi_in"] and "chưa có bước In" in bai["loi_in"]
    assert bai["thieu_chu"] == [bai["loi_in"]]


def test_luat_8_giu_dong_cu_va_chay_hai_lan_cung_id(client):
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    truoc = _step_keys(bai["id"])
    _luu(client, h, bai["id"], kho_in_dai=650, kho_in_rong=430)
    _luu(client, h, bai["id"], kho_in_dai=640, kho_in_rong=420)
    assert _step_keys(bai["id"]) == truoc


def test_luat_9_get_khong_ghi(client):
    ids, h, _l, bai = _bai(client, BUOC_HOP, BUOC_HOP)
    db = SessionLocal()
    try:
        for c in db.scalars(select(BaiGhepCongDoan).where(BaiGhepCongDoan.bai_ghep_id == bai["id"])):
            db.delete(c)
        db.commit()
    finally:
        db.close()
    _lay(client, h, bai["id"])
    client.get(f"{API}/{bai['id']}/so-do", headers=h)
    assert _chung(bai["id"]) == []


def test_bo_buoc_khoi_lenh_con_khong_bi_chan_va_bai_tu_gop_lai(client):
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    _sua_routing(client, h, b, lambda rows: [x for x in rows if x["cong_doan_id"] != ids["GB-CTP"]])
    assert _ten_chung(bai["id"]) == ["In offset", "Cán màng", "Bế"]
    db = SessionLocal()
    try:
        con_song = {k for k in db.scalars(select(LsxCongDoan.step_key))}
        assert all(m.lsx_step_key in con_song for m in db.scalars(select(BaiGhepCongDoanMap)))
    finally:
        db.close()


def test_buoc_chung_khong_doi_may_chi_doi_bo_phan(client):
    """Bước chung không cần máy: chỉ thiếu bộ phận."""
    ids, h, _l, bai = _bai(client, BUOC_HOP, BUOC_HOP)
    sd = _ok(client.get(f"{API}/{bai['id']}/so-do", headers=h))
    assert sd["gop"] and all(g["thieu"] == ["Chưa chọn bộ phận"] for g in sd["gop"])


def test_bo_phan_dien_san_khi_cac_lenh_cung_bo_phan(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    db = SessionLocal()
    try:
        for lsx_id in (a, b):
            _buoc(db, lsx_id, ids["GB-IN"]).department_id = ids["phong"]
        _buoc(db, a, ids["GB-CTP"]).department_id = ids["phong"]
        db.commit()
    finally:
        db.close()
    bai = _ok(_ghep(client, _login(client, "gb_lam"), [a, b]))
    db = SessionLocal()
    try:
        bo_phan = {c.ten: c.department_id for c in db.scalars(
            select(BaiGhepCongDoan).where(BaiGhepCongDoan.bai_ghep_id == bai["id"]))}
    finally:
        db.close()
    assert bo_phan == {"Ghi kẽm": None, "In offset": ids["phong"], "Cán màng": None, "Bế": None}


# --- Review Focus 3 + 6.3 + 6.4 ------------------------------------------------

def _vat_tu_vao_buoc(lsx_id, cong_doan_id, vat_tu_id, so_luong, *, tu_dong):
    db = SessionLocal()
    try:
        cd = _buoc(db, lsx_id, cong_doan_id)
        cd.vat_tus.append(LsxCongDoanVatTu(
            vat_tu_id=vat_tu_id, vat_tu_ma_snapshot=f"VT-{vat_tu_id}",
            vat_tu_ten_snapshot=f"Vật tư {vat_tu_id}", don_vi_snapshot="kg",
            so_luong=so_luong, tu_dong=tu_dong, thu_tu=len(cd.vat_tus)))
        db.commit()
    finally:
        db.close()


def _vat_tu_chung(bai_id, ten):
    db = SessionLocal()
    try:
        c = db.scalar(select(BaiGhepCongDoan).where(
            BaiGhepCongDoan.bai_ghep_id == bai_id, BaiGhepCongDoan.ten == ten))
        return {v.vat_tu_id: (float(v.so_luong), v.nguon_so_luong) for v in c.vat_tus}
    finally:
        db.close()


def test_vat_tu_gop_theo_ma_go_tay_thang(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    _vat_tu_vao_buoc(a, ids["GB-IN"], 11, 3, tu_dong=True)
    _vat_tu_vao_buoc(b, ids["GB-IN"], 11, 4, tu_dong=False)
    _vat_tu_vao_buoc(b, ids["GB-IN"], 12, 2, tu_dong=True)
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    vt = _vat_tu_chung(bai["id"], "In offset")
    assert vt[11] == (7.0, "thu_cong") and vt[12][1] == "dinh_muc"


def test_them_lenh_giu_nguyen_bo_phan_vat_tu_khuon_da_khai(client):
    ids = _nen()
    a, b, c = (_lsx(ids, i) for i in (1, 2, 3))
    _vat_tu_vao_buoc(a, ids["GB-IN"], 11, 3, tu_dong=True)
    _vat_tu_vao_buoc(c, ids["GB-IN"], 11, 50, tu_dong=True)
    _vat_tu_vao_buoc(c, ids["GB-IN"], 13, 5, tu_dong=False)
    db = SessionLocal()
    try:
        khuon = KhuonBe(ma="KB-GB-1", ten="Khuôn chung", loai="be")
        db.add(khuon)
        db.commit()
        khuon_id = khuon.id
    finally:
        db.close()
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    _luu(client, h, bai["id"], tach_sau_cong_doan_id=ids["GB-BE"])
    key = _step_keys(bai["id"])
    _ok(client.put(f"{API}/{bai['id']}/buoc/{key['In offset']}", headers=h, json={
        "so_gio_ke_hoach": 4.5, "ghi_chu": "canh màu",
        "vat_tus": []}))
    db = SessionLocal()
    try:
        chung = db.scalar(select(BaiGhepCongDoan).where(
            BaiGhepCongDoan.step_key == key["In offset"]))
        chung.department_id = ids["phong"]
        chung.vat_tus.append(BaiGhepCongDoanVatTu(
            vat_tu_id=11, vat_tu_ma_snapshot="VT-11", vat_tu_ten_snapshot="Vật tư 11",
            don_vi_snapshot="kg", so_luong=9, nguon_so_luong="thu_cong"))
        be = db.scalar(select(BaiGhepCongDoan).where(BaiGhepCongDoan.step_key == key["Bế"]))
        be.dat_khuons([khuon_id])
        db.commit()
    finally:
        db.close()

    _ok(_ghep(client, h, [c], bai_ghep_id=bai["id"]))
    assert _step_keys(bai["id"]) == key
    db = SessionLocal()
    try:
        in_c = db.scalar(select(BaiGhepCongDoan).where(BaiGhepCongDoan.step_key == key["In offset"]))
        assert in_c.department_id == ids["phong"] and in_c.ghi_chu == "canh màu"
        assert float(in_c.so_gio_ke_hoach) == 4.5 and len(in_c.thanh_phans) == 3
        assert {v.vat_tu_id: float(v.so_luong) for v in in_c.vat_tus} == {11: 9.0, 13: 5.0}
        be = db.scalar(select(BaiGhepCongDoan).where(BaiGhepCongDoan.step_key == key["Bế"]))
        assert be.khuon_ids == [khuon_id]
        assert _khuon(db, be) == [{"id": khuon_id, "ma": "KB-GB-1", "ten": "Khuôn chung",
                                   "loai": "be", "dai_cm": None, "rong_cm": None}]
    finally:
        db.close()


def test_sua_buoc_chung_chon_khuon_va_chan_khuon_sai_loai(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    db = SessionLocal()
    try:
        cd = db.get(CongDoan, ids["GB-BE"])
        cd.requires_tooling, cd.tooling_types = True, ["be"]
        dung = KhuonBe(ma="KB-GB-2", ten="Dao bế", loai="be")
        sai = KhuonBe(ma="KB-GB-3", ten="Khuôn ép", loai="ep_kim")
        db.add_all([dung, sai])
        db.commit()
        dung_id, sai_id = dung.id, sai.id
    finally:
        db.close()
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    _luu(client, h, bai["id"], tach_sau_cong_doan_id=ids["GB-BE"])
    url = f"{API}/{bai['id']}/buoc/{_step_keys(bai['id'])['Bế']}"

    ds = _ok(client.get(f"{API}/{bai['id']}/khuon-chon-duoc?loai=be", headers=h))
    assert [k["id"] for k in ds] == [dung_id]
    assert client.put(url, headers=h, json={"khuon_be_ids": [sai_id]}).status_code == 400
    _ok(client.put(url, headers=h, json={"khuon_be_ids": [dung_id]}))
    sd = _ok(client.get(f"{API}/{bai['id']}/so-do", headers=h))
    assert [g["khuon_ids"] for g in sd["gop"] if g["ten"] == "Bế"] == [[dung_id]]

    r = client.delete(f"/api/khuon-be/{dung_id}", headers=_login(client, "admin", "admin123"))
    assert r.status_code != 200 or "bài ghép" in r.text, r.text


# --- rà soát của điều phối ------------------------------------------------------

def test_lech_so_luot_in_thi_doan_chung_chi_co_in(client):
    ids, h, _l, bai = _bai(
        client, ("GB-CTP", "GB-IN", "GB-IN", "GB-CAN", "GB-BE", "GB-DAN"), BUOC_HOP)
    assert [d["ten"] for d in bai["doan_chung"]] == ["In offset"]
    r = client.put(f"{API}/{bai['id']}", headers=h, json={"tach_sau_cong_doan_id": ids["GB-CAN"]})
    assert r.status_code == 400, r.text


def test_buoc_sau_in_sinh_vong_thi_doan_chung_dung_o_do(client):
    """Cán của lệnh b chờ Bế của lệnh a: gộp Cán là vòng, đoạn chung dừng ở In."""
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    db = SessionLocal()
    try:
        db.add(LsxCongDoanPhuThuoc(
            buoc_truoc_id=_buoc(db, a, ids["GB-BE"]).id, buoc_sau_id=_buoc(db, b, ids["GB-CAN"]).id))
        db.commit()
    finally:
        db.close()
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    assert [d["ten"] for d in bai["doan_chung"]] == ["In offset"]
    r = client.put(f"{API}/{bai['id']}", headers=h, json={"tach_sau_cong_doan_id": ids["GB-CAN"]})
    assert r.status_code == 400, r.text


def test_doi_kieu_in_o_lenh_con_thi_bo_in_chung(client):
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    r = client.put(f"/api/lsx/{b}", headers=h, json={"quy_cach": {"quy_cach_in": "tu_tro"}})
    assert r.status_code == 200, r.text
    assert "In offset" not in _ten_chung(bai["id"])
    assert "kiểu in" in _lay(client, h, bai["id"])["loi_in"]


def test_bai_da_phat_hanh_thi_khong_thao_tac_nao_bo_duoc_buoc_chung(client):
    """Việc thuê ngoài của bước chung chỉ có khi bài đã phát hành (thu hồi gói thì xoá theo,
    `xoa_viec_cua_goi`). Lúc đó mọi cửa làm mất bước chung đều đóng."""
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    key = _step_keys(bai["id"])
    truoc = _chung(bai["id"])
    db = SessionLocal()
    try:
        db.get(BaiGhep, bai["id"]).trang_thai = TT_DA_PHAT_HANH
        db.commit()
    finally:
        db.close()
    url = f"{API}/{bai['id']}"
    for r in (
        client.put(url, headers=h, json={"tach_sau_cong_doan_id": ids["GB-CAN"]}),
        client.delete(f"{url}/lenh/{a}", headers=h),
        client.put(f"{url}/buoc/{key['In offset']}", headers=h, json={"ghi_chu": "x"}),
        client.put(f"/api/lsx/{b}", headers=h, json={"quy_cach": {"quy_cach_in": "tu_tro"}}),
    ):
        assert r.status_code == 409, r.text
    assert _chung(bai["id"]) == truoc
