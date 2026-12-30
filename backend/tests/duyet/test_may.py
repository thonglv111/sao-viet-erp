"""Máy chạy luồng duyệt: gửi, duyệt, từ chối, trả về, ủy quyền, thêm người, quá hạn.

Loại chứng từ là `LoaiThu` giữ bản ghi trong bộ nhớ: bộ máy không biết gì về báo giá hay đơn mua.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import event, select

from app.models.department import Department
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetUyQuyen, DuyetViec
from app.models.role import Role
from app.models.user import User
from app.repositories.duyet_repo import DuyetRepository
from app.services.duyet import luot_chay, dang_ky, may
from app.services.duyet.dang_ky import BanGhiDuyet, LoaiDuyet, LoiDuyet, TruongDuyet
from app.services.duyet.nguon import ToChuc
from app.services.duyet.so_do import chuan_hoa
from tests.conftest import phien_da_seed

LOAI = "thu"


class LoaiThu(LoaiDuyet):
    khoa = LOAI
    ten = "Chứng từ thử"
    phan_he = "thu"
    truong = (
        TruongDuyet("tong", "Tổng tiền", "decimal"),
        TruongDuyet("phong", "Phòng", "string", ref="unit"),
        TruongDuyet("phu_trach", "Người phụ trách", "string", ref="user"),
    )
    truong_tien = "tong"
    tra_ve_nguoi_lap = True

    def __init__(self):
        self.kho: dict[int, SimpleNamespace] = {}
        self.goi: list[tuple] = []
        self.loi_kiem: str | None = None

    def them(self, id_, *, lap, tong=10, phong=None, dung_ten=None, phu_trach=None):
        self.kho[id_] = SimpleNamespace(id=id_, lap=lap, tong=tong, phong=phong, dung_ten=dung_ten, phu_trach=phu_trach)
        return self.kho[id_]

    def khoa_dong(self, db, ban_ghi_id):
        return self.kho.get(ban_ghi_id)

    def doc_dong(self, db, ban_ghi_id):
        return self.kho.get(ban_ghi_id)

    def khoa_nhieu(self, db, ids):
        return {i: self.kho[i] for i in ids if i in self.kho}

    def doc(self, db, o):
        return BanGhiDuyet(
            gia_tri={"tong": o.tong, "phong": str(o.phong) if o.phong else None,
                     "phu_trach": str(o.phu_trach) if o.phu_trach else None},
            so=f"CT{o.id}", nguoi_lap_id=o.lap, dung_ten_id=o.dung_ten, phong_id=o.phong,
            doi_tac=None, so_tien=None if o.tong is None else Decimal(o.tong))

    def doc_nhieu(self, db, ids):
        return {i: self.doc(db, self.kho[i]) for i in ids}

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if self.loi_kiem and luc_duyet:
            raise LoiDuyet("KY_DA_KHOA", self.loi_kiem)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        self.goi.append(("duyet", obj.id, nguoi.id if nguoi else None, y_kien, nhap))

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        self.goi.append(("tu_choi", obj.id, nguoi.id if nguoi else None, y_kien))

    def khi_tra_ve(self, db, obj, *, nguoi, y_kien, nhap):
        self.goi.append(("tra_ve", obj.id, nguoi.id if nguoi else None, y_kien))

    def khi_rut(self, db, obj, *, nguoi):
        self.goi.append(("rut", obj.id, nguoi.id))


# --- Sơ đồ -------------------------------------------------------------------------------------------------

def nguoi(*us):
    return {"kind": "user", "userIds": [str(u.id) for u in us]}


def buoc(ma, ke, *nguon, **kw):
    return {"id": ma, "kind": "step", "next": ke, "title": kw.pop("title", ma.upper()), "who": list(nguon), **kw}


def thang(*cac_buoc):
    """Bắt đầu → các bước nối tiếp → kết thúc. `next` của từng bước do hàm này nối."""
    nodes = [{"id": "start", "kind": "start", "next": cac_buoc[0]["id"] if cac_buoc else "end"}]
    for i, b in enumerate(cac_buoc):
        nodes.append({**b, "next": cac_buoc[i + 1]["id"] if i + 1 < len(cac_buoc) else "end"})
    nodes.append({"id": "end", "kind": "end"})
    return {"schema": 2, "nodes": nodes}


def song_song(truoc, nhanh, sau):
    """start → truoc → (mỗi nhánh một chuỗi bước) → sau → end."""
    dau = [*truoc]
    nodes = [{"id": "start", "kind": "start", "next": dau[0]["id"] if dau else "p"}]
    for i, b in enumerate(dau):
        nodes.append({**b, "next": dau[i + 1]["id"] if i + 1 < len(dau) else "p"})
    cac = []
    for n, chuoi in enumerate(nhanh):
        cac.append({"key": f"n{n}", "next": chuoi[0]["id"]})
        for i, b in enumerate(chuoi):
            nodes.append({**b, "next": chuoi[i + 1]["id"] if i + 1 < len(chuoi) else "j"})
    nodes.append({"id": "p", "kind": "parallel", "join": "j", "branches": cac})
    nodes.append({"id": "j", "kind": "join", "of": "p", "next": sau[0]["id"] if sau else "end"})
    for i, b in enumerate(sau):
        nodes.append({**b, "next": sau[i + 1]["id"] if i + 1 < len(sau) else "end"})
    nodes.append({"id": "end", "kind": "end"})
    return {"schema": 2, "nodes": nodes}


# --- Bối cảnh ----------------------------------------------------------------------------------------------

@pytest.fixture
def db():
    yield from phien_da_seed()


@pytest.fixture
def loai():
    x = LoaiThu()
    dang_ky.dang_ky(x)
    yield x
    dang_ky.bo_dang_ky(LOAI)


@pytest.fixture
def ct(db):
    """Cây: KD (trưởng tp) gồm To1 (trưởng t1) và To2 (trưởng t2). lap, a, b, c ở To1; gd ở ngoài cây."""
    kd = Department(name="Thử KD", code="TKD")
    db.add(kd)
    db.flush()
    to1 = Department(name="Thử Tổ 1", code="TT1", parent_id=kd.id)
    to2 = Department(name="Thử Tổ 2", code="TT2", parent_id=kd.id)
    ngoai = Department(name="Thử Ngoài", code="TNG")
    db.add_all([to1, to2, ngoai])
    db.flush()
    vai = Role(name="Tổ trưởng thử", department_id=to1.id)
    vai_kt = Role(name="Kiểm thử", department_id=ngoai.id)
    db.add_all([vai, vai_kt])
    db.flush()

    def tao(ten, phong, role=None):
        u = User(username=f"thu_{ten}", name=f"Người {ten}", password_hash="x", department_id=phong.id,
                 role_id=role.id if role else None)
        db.add(u)
        db.flush()
        return u

    w = SimpleNamespace(kd=kd, to1=to1, to2=to2, ngoai=ngoai, vai=vai, vai_kt=vai_kt)
    w.tp = tao("tp", kd, vai)
    w.t1 = tao("t1", to1, vai)
    w.t2 = tao("t2", to2, vai)
    w.lap = tao("lap", to1)
    w.a = tao("a", to1)
    w.b = tao("b", to1)
    w.c = tao("c", to1, vai_kt)
    w.gd = tao("gd", ngoai, vai_kt)
    kd.head_user_id, to1.head_user_id, to2.head_user_id = w.tp.id, w.t1.id, w.t2.id
    db.commit()
    return w


def dat_luong(db, so_do, *, bat=True):
    luong = db.scalars(select(DuyetLuong).where(DuyetLuong.loai == LOAI)).first()
    if not luong:
        luong = DuyetLuong(loai=LOAI, ban_hien_tai=0)
        db.add(luong)
        db.flush()
    luong.ban_hien_tai += 1
    luong.bat = bat
    # Máy chạy chỉ đọc sơ đồ đã lưu, tức đã qua `chuan_hoa`.
    db.add(DuyetLuongBan(luong_id=luong.id, so_ban=luong.ban_hien_tai,
                         so_do=chuan_hoa(so_do, LoaiThu().cac_truong())))
    db.commit()


def gui(db, loai_, ct_, id_=1, **kw):
    if id_ not in loai_.kho:
        loai_.them(id_, lap=ct_.lap.id, phong=ct_.to1.id)
    actor = kw.pop("actor", ct_.lap)
    luot = may.gui_duyet(db, LOAI, id_, actor=actor, **kw)
    db.commit()
    return luot


def cho(db, id_=1) -> dict[int, DuyetViec]:
    """Việc đang chờ của chứng từ, theo người."""
    return {v.nguoi_id: v for v in db.scalars(select(DuyetViec).where(
        DuyetViec.loai == LOAI, DuyetViec.ban_ghi_id == id_, DuyetViec.trang_thai == "pending"))}


def luot_cuoi(db, id_=1) -> DuyetLuot:
    db.expire_all()
    return db.scalars(select(DuyetLuot).where(DuyetLuot.loai == LOAI, DuyetLuot.ban_ghi_id == id_)
                      .order_by(DuyetLuot.vong.desc())).first()


def quyet(db, ct_, nguoi_, *, duyet=True, id_=1, **kw):
    viec = cho(db, id_)[nguoi_.id]
    kw.setdefault("y_kien", None if duyet else "Sai rồi")
    luot = may.quyet(db, viec.id, actor=nguoi_, duyet=duyet, **kw)
    db.commit()
    return luot


def loi(db, ham, *a, **kw) -> LoiDuyet:
    with pytest.raises(LoiDuyet) as e:
        ham(db, *a, **kw)
    db.rollback()
    return e.value


# --- Gửi ---------------------------------------------------------------------------------------------------

def test_khong_co_luong_thi_duyet_ngay(db, loai, ct):
    assert gui(db, loai, ct) is None
    assert loai.goi == [("duyet", 1, None, None, {})]
    assert db.scalars(select(DuyetViec)).all() == []


def test_luong_tat_thi_duyet_ngay(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))), bat=False)
    assert gui(db, loai, ct) is None
    assert loai.goi[0][0] == "duyet"


def test_dang_cho_thi_khong_gui_lan_nua(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    assert gui(db, loai, ct).trang_thai == "running"
    assert loi(db, may.gui_duyet, LOAI, 1, actor=ct.lap).code == "DANG_CHO_DUYET"


def test_mot_nguoi_la_du(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b))))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id, ct.b.id}
    assert quyet(db, ct, ct.a, y_kien="Ổn").trang_thai == "approved"
    assert cho(db) == {}
    assert loai.goi == [("duyet", 1, ct.a.id, "Ổn", {})]


def test_mot_nguoi_tu_choi_la_du(db, loai, ct):
    """Như nút Từ chối trước khi có bộ máy: một người trong bước "một người" từ chối là chứng từ bị từ chối."""
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b))))
    gui(db, loai, ct)
    assert quyet(db, ct, ct.a, duyet=False, y_kien="Sai").trang_thai == "returned"
    assert cho(db) == {}


def test_tat_ca(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b), decide="all")))
    gui(db, loai, ct)
    assert quyet(db, ct, ct.a).trang_thai == "running"
    assert quyet(db, ct, ct.b).trang_thai == "approved"


def test_lan_luot(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b), decide="sequential")))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id}
    quyet(db, ct, ct.a)
    assert set(cho(db)) == {ct.b.id}
    assert quyet(db, ct, ct.b).trang_thai == "approved"


def test_du_so(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b, ct.c), decide="quorum", quorum=2)))
    gui(db, loai, ct)
    assert quyet(db, ct, ct.a).trang_thai == "running"
    assert quyet(db, ct, ct.b).trang_thai == "approved"
    assert cho(db) == {}


# --- Điều kiện ---------------------------------------------------------------------------------------------

def _dieu_kien(rule, nhanh, a, b):
    return {"schema": 2, "nodes": [
        {"id": "start", "kind": "start", "next": "c"},
        {"id": "c", "kind": "condition", "join": "j", "rule": rule, "branches": nhanh},
        {**buoc("s1", "j", nguoi(a))}, {**buoc("s2", "j", nguoi(b))},
        {"id": "j", "kind": "join", "of": "c", "next": "end"},
        {"id": "end", "kind": "end"}]}


@pytest.mark.parametrize("tong, ai", [(5, "a"), (100, "b")])
def test_dieu_kien_theo_moc(db, loai, ct, tong, ai):
    dat_luong(db, _dieu_kien({"kind": "ranges", "field": "tong", "bounds": [50], "empty": "thap"},
                             [{"key": "thap", "next": "s1"}, {"key": "cao", "next": "s2"}], ct.a, ct.b))
    loai.them(1, lap=ct.lap.id, tong=tong, phong=ct.to1.id)
    gui(db, loai, ct)
    assert set(cho(db)) == {getattr(ct, ai).id}


@pytest.mark.parametrize("phong, ai", [("to1", "a"), ("ngoai", "b")])
def test_dieu_kien_tu_dat_theo_cay_phong(db, loai, ct, phong, ai):
    nhanh = [{"key": "kd", "next": "s1", "when": [{"field": "phong", "op": "within", "value": str(ct.kd.id)}]},
             {"key": "khac", "next": "s2"}]
    dat_luong(db, _dieu_kien({"kind": "rules"}, nhanh, ct.a, ct.b))
    loai.them(1, lap=ct.lap.id, phong=getattr(ct, phong).id)
    gui(db, loai, ct)
    assert set(cho(db)) == {getattr(ct, ai).id}


def test_nhanh_khong_cho_gui(db, loai, ct):
    so_do = _dieu_kien({"kind": "ranges", "field": "tong", "bounds": [50], "empty": "thap"},
                       [{"key": "thap", "next": "s1"},
                        {"key": "cao", "next": "s2", "end": "refuse", "refuseMessage": "Tổng quá lớn."}],
                       ct.a, ct.b)
    dat_luong(db, so_do)
    loai.them(1, lap=ct.lap.id, tong=100)
    e = loi(db, may.gui_duyet, LOAI, 1, actor=ct.lap)
    assert (e.code, e.message) == ("APPROVAL_REFUSED", "Tổng quá lớn.")


# --- Song song ---------------------------------------------------------------------------------------------

def test_song_song_hai_nhanh_xong_moi_mo_buoc_sau_mot_lan(db, loai, ct):
    dat_luong(db, song_song([], [[buoc("s1", "", nguoi(ct.a))], [buoc("s2", "", nguoi(ct.b))]],
                            [buoc("s3", "", nguoi(ct.gd))]))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id, ct.b.id}
    assert luot_cuoi(db).buoc_dang_cho == [0, 1]
    quyet(db, ct, ct.a)
    assert set(cho(db)) == {ct.b.id}
    quyet(db, ct, ct.b)
    assert set(cho(db)) == {ct.gd.id}
    assert len(db.scalars(select(DuyetViec).where(DuyetViec.nguoi_id == ct.gd.id)).all()) == 1
    assert quyet(db, ct, ct.gd).trang_thai == "approved"


def test_nguoi_da_duyet_o_buoc_truoc_thi_tu_qua_nhung_khong_qua_nhanh_ben(db, loai, ct):
    dat_luong(db, song_song([buoc("s0", "", nguoi(ct.a))],
                            [[buoc("s1", "", nguoi(ct.a))], [buoc("s2", "", nguoi(ct.b))]], []))
    gui(db, loai, ct)
    quyet(db, ct, ct.a)
    assert set(cho(db)) == {ct.b.id}
    tu = db.scalars(select(DuyetViec).where(DuyetViec.tu_dong == "previousLevel")).one()
    assert (tu.nguoi_id, tu.buoc, tu.trang_thai) == (ct.a.id, 1, "approved")


def test_nhanh_ben_khong_tinh_la_buoc_truoc(db, loai, ct):
    dat_luong(db, song_song([], [[buoc("s1", "", nguoi(ct.a))], [buoc("s2", "", nguoi(ct.a))]], []))
    gui(db, loai, ct)
    viec = db.scalars(select(DuyetViec).where(DuyetViec.trang_thai == "pending")).all()
    assert [v.buoc for v in viec] == [0, 1]


# --- Từ chối -----------------------------------------------------------------------------------------------

def _ba_buoc(ct, **cuoi):
    return thang(buoc("s1", "", nguoi(ct.a)), buoc("s2", "", nguoi(ct.b)), buoc("s3", "", nguoi(ct.gd), **cuoi))


def _toi_buoc_ba(db, loai, ct, so_do):
    dat_luong(db, so_do)
    gui(db, loai, ct)
    quyet(db, ct, ct.a)
    quyet(db, ct, ct.b)


def test_tu_choi_ket_thuc(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct, returnTo="end"))
    assert quyet(db, ct, ct.gd, duyet=False).trang_thai == "rejected"
    assert loai.goi == [("tu_choi", 1, ct.gd.id, "Sai rồi")]


def test_tu_choi_phai_ghi_ly_do(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct)
    e = loi(db, may.quyet, cho(db)[ct.a.id].id, actor=ct.a, duyet=False, y_kien="  ")
    assert e.code == "REASON_REQUIRED"
    assert set(cho(db)) == {ct.a.id}


def test_tu_choi_tra_ve_nguoi_lap(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct))
    luot = quyet(db, ct, ct.gd, duyet=False)
    assert (luot.trang_thai, luot.buoc_tra_ve) == ("returned", 2)
    assert loai.goi == [("tra_ve", 1, ct.gd.id, "Sai rồi")]


def test_tu_choi_ve_buoc_truoc(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct, returnTo="previous"))
    assert quyet(db, ct, ct.gd, duyet=False).trang_thai == "running"
    assert set(cho(db)) == {ct.b.id}
    quyet(db, ct, ct.b)
    assert set(cho(db)) == {ct.gd.id}
    assert cho(db)[ct.gd.id].lan == 2


def test_tu_choi_ve_buoc_chi_dinh(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct, returnTo="step", returnStep="s1"))
    quyet(db, ct, ct.gd, duyet=False)
    assert set(cho(db)) == {ct.a.id}
    quyet(db, ct, ct.a)
    assert set(cho(db)) == {ct.b.id}


def test_tu_choi_nguoi_duyet_chon_noi_tra_ve(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct, returnTo="choose"))
    viec = cho(db)[ct.gd.id]
    assert loi(db, may.quyet, viec.id, actor=ct.gd, duyet=False, y_kien="x", tra_ve=2).code == "RETURN_TARGET_INVALID"
    quyet(db, ct, ct.gd, duyet=False, tra_ve=1)
    assert set(cho(db)) == {ct.b.id}


def test_gui_lai_duyet_tu_dau(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct))
    quyet(db, ct, ct.gd, duyet=False)
    luot = gui(db, loai, ct)
    assert luot.vong == 2
    assert set(cho(db)) == {ct.a.id}


def test_gui_lai_duyet_tiep_tu_buoc_da_tra(db, loai, ct):
    _toi_buoc_ba(db, loai, ct, _ba_buoc(ct, resubmit="resume"))
    quyet(db, ct, ct.gd, duyet=False)
    dat_luong(db, thang(buoc("moi", "", nguoi(ct.c))))  # sửa luồng không đổi lượt duyệt tiếp
    luot = gui(db, loai, ct)
    assert set(cho(db)) == {ct.gd.id}
    assert [b["status"] for b in luot.anh_chup["levels"]] == ["carried", "carried", "active"]


# --- Ai được duyệt -----------------------------------------------------------------------------------------

def test_nguoi_lap_bi_loai(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.lap, ct.a))))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id}


def test_allow_self_thi_nhan_nguoi_lap(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", {**nguoi(ct.lap), "allowSelf": True})))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.lap.id}


def test_don_nhan_su_tu_tinh_theo_nguoi_dung_ten(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b))))
    loai.them(1, lap=ct.a.id, dung_ten=ct.b.id)
    gui(db, loai, ct, actor=ct.a)
    assert set(cho(db)) == {ct.a.id}


def test_vai_tro_moi_nguoi_va_chi_nguoi_trum_phong(db, loai, ct):
    vai = {"kind": "role", "role": str(ct.vai.id)}
    dat_luong(db, thang(buoc("s1", "", vai)))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.tp.id, ct.t1.id, ct.t2.id}
    dat_luong(db, thang(buoc("s1", "", {**vai, "scope": "unit"})))
    gui(db, loai, ct, 2)
    assert set(cho(db, 2)) == {ct.tp.id, ct.t1.id}


@pytest.mark.parametrize("truong, phep, gia_tri", [
    ("nguoi_lap", "eq", lambda ct: str(ct.lap.id)),
    ("nguoi_dung_ten", "eq", lambda ct: str(ct.lap.id)),
    ("phong_id", "within", lambda ct: str(ct.kd.id)),
    ("so_chung_tu", "eq", lambda ct: "CT1"),
])
def test_loai_nao_cung_co_truong_chung(db, loai, ct, truong, phep, gia_tri):
    """Loại không phải tự khai người lập, người đứng tên, phòng và số chứng từ mới rẽ nhánh được theo chúng."""
    nhanh = [{"key": "trung", "next": "s1", "when": [{"field": truong, "op": phep, "value": gia_tri(ct)}]},
             {"key": "khac", "next": "s2"}]
    dat_luong(db, _dieu_kien({"kind": "rules"}, nhanh, ct.a, ct.b))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id}
    assert truong in luot_cuoi(db).duong_di["values"]


def test_nhan_nut_gui_theo_luong_dang_bat(db, loai, ct):
    """Không luồng nào có bước thì gửi là xong ngay, nút ghi Xác nhận."""
    assert may.nhan_gui(db, LOAI) == "confirm"
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))), bat=False)
    assert may.nhan_gui(db, LOAI) == "confirm"
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    assert may.nhan_gui(db, LOAI) == "submit"
    dat_luong(db, thang())
    assert may.nhan_gui(db, LOAI) == "confirm"
    assert may.nhan_gui(db, "khong_co") == "confirm"


def test_truong_tren_chung_tu_va_loc_dong_thoi_giu_vai(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", {"kind": "field", "field": "phu_trach"}),
                        buoc("s2", "", {**nguoi(ct.a, ct.c), "alsoRole": str(ct.vai_kt.id)})))
    loai.them(1, lap=ct.lap.id, phu_trach=ct.b.id)
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.b.id}
    quyet(db, ct, ct.b)
    assert set(cho(db)) == {ct.c.id}


def test_nguoi_bi_khoa_khong_duoc_chon(db, loai, ct):
    ct.a.is_active = False
    db.commit()
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b))))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.b.id}


def test_khong_tim_duoc_ai_thi_khong_cho_gui(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.lap), title="Trưởng phòng")))
    loai.them(1, lap=ct.lap.id)
    e = loi(db, may.gui_duyet, LOAI, 1, actor=ct.lap)
    assert e.code == "APPROVERS_NOT_FOUND"
    assert "Trưởng phòng" in e.message
    assert "Quy trình duyệt, loại “" in e.message  # nói rõ sửa ở đâu


def test_khong_tim_duoc_ai_thi_bo_qua_buoc(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.lap), whenEmpty="skip"), buoc("s2", "", nguoi(ct.a))))
    luot = gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id}
    assert luot.anh_chup["levels"][0]["skipReason"] == "empty"


def test_bo_qua_het_thi_duyet_ngay(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.lap), whenEmpty="skip")))
    assert gui(db, loai, ct) is None
    assert loai.goi == [("duyet", 1, None, None, {})]
    assert luot_cuoi(db).trang_thai == "approved"


def test_lap_ho_qua_dung_buoc_dau(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.t1, ct.a), decide="all"), buoc("s2", "", nguoi(ct.tp))))
    loai.them(1, lap=ct.t1.id, dung_ten=ct.b.id, phong=ct.to1.id)
    gui(db, loai, ct, actor=ct.t1, tu_qua_buoc_dau=True)
    assert set(cho(db)) == {ct.tp.id}


def test_lap_ho_khong_co_ten_o_buoc_dau_thi_van_cho(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    loai.them(1, lap=ct.t1.id, dung_ten=ct.b.id)
    gui(db, loai, ct, actor=ct.t1, tu_qua_buoc_dau=True)
    assert set(cho(db)) == {ct.a.id}


# --- Ủy quyền ----------------------------------------------------------------------------------------------

def _uy_quyen(db, tu, den, **kw):
    nay = datetime.now(timezone.utc)
    kw.setdefault("bat_dau", nay - timedelta(days=1))
    kw.setdefault("ket_thuc", nay + timedelta(days=1))
    u = DuyetUyQuyen(tu_nguoi_id=tu.id, den_nguoi_id=den.id, nguoi_tao_id=tu.id, **kw)
    db.add(u)
    db.commit()
    return u


def test_uy_quyen_giao_viec_moi_cho_nguoi_nhan(db, loai, ct):
    _uy_quyen(db, ct.a, ct.c)
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.c.id}
    assert cho(db)[ct.c.id].uy_quyen_tu_id == ct.a.id
    assert quyet(db, ct, ct.c).trang_thai == "approved"


@pytest.mark.parametrize("kw", [{"cac_loai": ["khac"]},
                                {"huy_luc": datetime.now(timezone.utc)},
                                {"ket_thuc": datetime.now(timezone.utc) - timedelta(hours=1)}])
def test_uy_quyen_khong_ap_dung(db, loai, ct, kw):
    _uy_quyen(db, ct.a, ct.c, **kw)
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id}


def test_uy_quyen_cho_chinh_nguoi_lap_thi_giu_lai(db, loai, ct):
    _uy_quyen(db, ct.a, ct.lap)
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct)
    assert set(cho(db)) == {ct.a.id}


def test_quet_chuyen_viec_cu_khi_uy_quyen_bat_dau(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct)
    u = _uy_quyen(db, ct.a, ct.c, chuyen_viec_cu=True)
    may.quet(db, datetime.now(timezone.utc))
    db.commit()
    assert set(cho(db)) == {ct.c.id}
    db.refresh(u)
    assert u.da_bat_dau_luc is not None


# --- Thêm người, chuyển ------------------------------------------------------------------------------------

def _mot_buoc(db, loai, ct, **kw):
    kw.setdefault("allowAdd", True)
    kw.setdefault("allowTransfer", True)
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a), **kw)))
    gui(db, loai, ct)
    return cho(db)[ct.a.id]


def test_hoi_y_kien(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    may.hoi_y_kien(db, viec.id, actor=ct.a, user_ids=[ct.b.id, ct.c.id], y_kien="Xem giúp")
    db.commit()
    assert set(cho(db)) == {ct.b.id, ct.c.id}
    may.tra_loi(db, cho(db)[ct.b.id].id, actor=ct.b, dong_y=True, y_kien=None)
    db.commit()
    assert set(cho(db)) == {ct.c.id}
    may.tra_loi(db, cho(db)[ct.c.id].id, actor=ct.c, dong_y=False, y_kien="Thiếu")
    db.commit()
    assert set(cho(db)) == {ct.a.id}
    assert quyet(db, ct, ct.a).trang_thai == "approved"


def test_viec_hoi_y_kien_khong_duyet_duoc(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    may.hoi_y_kien(db, viec.id, actor=ct.a, user_ids=[ct.b.id], y_kien=None)
    db.commit()
    assert loi(db, may.quyet, cho(db)[ct.b.id].id, actor=ct.b, duyet=True, y_kien=None).code == "NOT_ALLOWED"


def test_them_nguoi_sau_toi(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    may.them_sau(db, viec.id, actor=ct.a, user_id=ct.b.id)
    db.commit()
    assert set(cho(db)) == {ct.a.id}
    assert quyet(db, ct, ct.a).trang_thai == "running"
    assert set(cho(db)) == {ct.b.id}
    assert quyet(db, ct, ct.b).trang_thai == "approved"


def test_them_nguoi_cung_toi(db, loai, ct):
    viec = _mot_buoc(db, loai, ct, decide="all")
    may.them_cung(db, viec.id, actor=ct.a, user_ids=[ct.b.id])
    db.commit()
    assert set(cho(db)) == {ct.a.id, ct.b.id}
    assert quyet(db, ct, ct.a).trang_thai == "running"
    assert quyet(db, ct, ct.b).trang_thai == "approved"


def test_chuyen(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    may.chuyen(db, viec.id, actor=ct.a, user_id=ct.b.id, ly_do="Đi vắng")
    db.commit()
    db.refresh(viec)
    assert (viec.trang_thai, viec.y_kien) == ("transferred", "Đi vắng")
    assert set(cho(db)) == {ct.b.id}
    assert quyet(db, ct, ct.b).trang_thai == "approved"


@pytest.mark.parametrize("ai, ma", [("lap", "SELF_APPROVAL"), ("a", "NOT_ALLOWED")])
def test_khong_chuyen_cho_nguoi_lap_hay_chinh_minh(db, loai, ct, ai, ma):
    viec = _mot_buoc(db, loai, ct)
    assert loi(db, may.chuyen, viec.id, actor=ct.a, user_id=getattr(ct, ai).id, ly_do="x").code == ma


def test_buoc_khong_cho_them_va_chuyen(db, loai, ct):
    viec = _mot_buoc(db, loai, ct, allowAdd=False, allowTransfer=False)
    assert loi(db, may.them_sau, viec.id, actor=ct.a, user_id=ct.b.id).code == "NOT_ALLOWED"
    assert loi(db, may.chuyen, viec.id, actor=ct.a, user_id=ct.b.id, ly_do="x").code == "NOT_ALLOWED"


# --- Quyết -------------------------------------------------------------------------------------------------

def test_viec_cua_nguoi_khac_la_khong_tim_thay(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    e = loi(db, may.quyet, viec.id, actor=ct.b, duyet=True, y_kien=None)
    assert (e.code, e.http) == ("TASK_NOT_FOUND", 404)


def test_nguoi_thu_hai_bam_thi_biet_ai_da_quyet(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b))))
    gui(db, loai, ct)
    viec_b = cho(db)[ct.b.id]
    quyet(db, ct, ct.a)
    e = loi(db, may.quyet, viec_b.id, actor=ct.b, duyet=True, y_kien=None)
    assert (e.code, e.message) == ("TASK_NOT_PENDING", "Người a đã quyết việc này.")


def test_bam_hai_lan_chi_mot_lan_co_hieu_luc(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    quyet(db, ct, ct.a)
    assert loi(db, may.quyet, viec.id, actor=ct.a, duyet=True, y_kien=None).code == "TASK_NOT_PENDING"
    assert len(loai.goi) == 1


def test_kiem_chan_thi_viec_van_cho(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    loai.loi_kiem = "Kỳ đã khóa."
    assert loi(db, may.quyet, viec.id, actor=ct.a, duyet=True, y_kien=None).message == "Kỳ đã khóa."
    assert set(cho(db)) == {ct.a.id}
    assert loai.goi == []
    assert quyet(db, ct, ct.a, duyet=False).trang_thai == "returned"


def test_buoc_bat_ghi_y_kien(db, loai, ct):
    viec = _mot_buoc(db, loai, ct, requireComment=True)
    assert loi(db, may.quyet, viec.id, actor=ct.a, duyet=True, y_kien="").code == "REASON_REQUIRED"
    assert quyet(db, ct, ct.a, y_kien="Được").trang_thai == "approved"


def test_nguoi_duyet_nhap_them_thi_buoc_sau_va_khi_duyet_nhan_duoc(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a)), buoc("s2", "", nguoi(ct.b))))
    gui(db, loai, ct)
    quyet(db, ct, ct.a, nhap={"gio": "17:00", "co": True})
    quyet(db, ct, ct.b, nhap={"gio": "18:00"})
    assert loai.goi[-1][4] == {"gio": "18:00", "co": True}


def test_viec_cua(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    assert may.viec_cua(db, LOAI, [1, 2], ct.a.id) == {1: viec.id}
    assert may.viec_cua(db, LOAI, [1], ct.b.id) == {}


def test_quyet_nhieu_bao_rieng_tung_viec_hong(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct, 1)
    gui(db, loai, ct, 2)
    mot, hai = cho(db, 1)[ct.a.id].id, cho(db, 2)[ct.a.id].id
    xong, hong = may.quyet_nhieu(db, [mot, 999999, hai], actor=ct.a, duyet=True, y_kien=None)
    db.commit()
    assert xong == [mot, hai]
    assert [h[0] for h in hong] == [999999]
    assert luot_cuoi(db, 2).trang_thai == "approved"


def test_loai_tat_ca_hoac_khong(db, loai, ct):
    loai.tat_ca_hoac_khong = True
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct, 1)
    mot = cho(db, 1)[ct.a.id].id
    xong, hong = may.quyet_nhieu(db, [mot, 999999], actor=ct.a, duyet=True, y_kien=None)
    db.commit()
    assert xong == [mot] and [h[0] for h in hong] == [999999]  # việc không có thật không thuộc loại nào
    gui(db, loai, ct, 2)
    gui(db, loai, ct, 3)
    hai, ba = cho(db, 2)[ct.a.id].id, cho(db, 3)[ct.a.id].id
    loai.kho.pop(3)
    xong, hong = may.quyet_nhieu(db, [hai, ba], actor=ct.a, duyet=True, y_kien=None)
    db.commit()
    assert xong == []
    assert sorted(h[0] for h in hong) == [hai, ba]
    assert luot_cuoi(db, 2).trang_thai == "running"


# --- Rút, đóng ---------------------------------------------------------------------------------------------

def test_rut_khi_chua_ai_quyet(db, loai, ct):
    _mot_buoc(db, loai, ct)
    assert loi(db, may.rut_lai, LOAI, 1, actor=ct.a).code == "NOT_SUBMITTER"
    may.rut_lai(db, LOAI, 1, actor=ct.lap)
    db.commit()
    assert luot_cuoi(db).trang_thai == "withdrawn"
    assert cho(db) == {}
    assert loai.goi == [("rut", 1, ct.lap.id)]


def test_khong_rut_duoc_khi_da_co_nguoi_quyet(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a)), buoc("s2", "", nguoi(ct.b))))
    gui(db, loai, ct)
    quyet(db, ct, ct.a)
    assert loi(db, may.rut_lai, LOAI, 1, actor=ct.lap).code == "APPROVAL_DECIDED"


def test_dong_luot_khi_chung_tu_bi_huy(db, loai, ct):
    _mot_buoc(db, loai, ct)
    may.dong_luot(db, LOAI, 1, ly_do="Hủy đơn")
    db.commit()
    assert luot_cuoi(db).trang_thai == "cancelled"
    assert db.scalars(select(DuyetViec.trang_thai)).all() == ["cancelled"]
    assert loai.goi == []


# --- Lượt quét ---------------------------------------------------------------------------------------------

def test_khoa_tai_khoan_thi_chuyen_viec_cho_truong_phong(db, loai, ct):
    _mot_buoc(db, loai, ct)
    ct.a.is_active = False
    db.commit()
    may.quet(db, datetime.now(timezone.utc))
    db.commit()
    assert set(cho(db)) == {ct.t1.id}
    assert quyet(db, ct, ct.t1).trang_thai == "approved"


def test_khoa_tai_khoan_thi_uu_tien_nguoi_duoc_uy_quyen(db, loai, ct):
    _mot_buoc(db, loai, ct)
    _uy_quyen(db, ct.a, ct.c)
    ct.a.is_active = False
    db.commit()
    may.quet(db, datetime.now(timezone.utc))
    db.commit()
    assert set(cho(db)) == {ct.c.id}


def test_nhac_han_mot_lan(db, loai, ct):
    viec = _mot_buoc(db, loai, ct, remindAfterHours=1)
    luc = datetime.now(timezone.utc) + timedelta(hours=2)
    assert [v.id for v in may.quet(db, luc).nhac] == [viec.id]
    db.commit()
    assert may.quet(db, luc).nhac == []


@pytest.mark.parametrize("cach, trang_thai, ai", [
    ("approve", "approved", None), ("reject", "returned", None),
    ("escalate", "running", "t1"), ("none", "running", "a")])
def test_qua_han(db, loai, ct, cach, trang_thai, ai):
    _mot_buoc(db, loai, ct, dueAfterHours=1, onOverdue=cach)
    luc = datetime.now(timezone.utc) + timedelta(hours=2)
    may.quet(db, luc)
    db.commit()
    may.quet(db, luc + timedelta(minutes=30))  # việc mới sau khi leo cấp có hạn riêng
    db.commit()
    assert luot_cuoi(db).trang_thai == trang_thai
    assert set(cho(db)) == ({getattr(ct, ai).id} if ai else set())


def test_qua_han_tu_duyet_ma_kiem_chan_thi_van_cho(db, loai, ct):
    _mot_buoc(db, loai, ct, dueAfterHours=1, onOverdue="approve")
    loai.loi_kiem = "Kỳ đã khóa."
    may.quet(db, datetime.now(timezone.utc) + timedelta(hours=2))
    db.commit()
    assert luot_cuoi(db).trang_thai == "running"
    assert set(cho(db)) == {ct.a.id}


# --- Gửi nhiều ---------------------------------------------------------------------------------------------

def _dem_sql(db, ham) -> int:
    dem = [0]

    def _ghi(*_a):
        dem[0] += 1

    may_ = db.get_bind()
    event.listen(may_, "before_cursor_execute", _ghi)
    try:
        ham()
    finally:
        event.remove(may_, "before_cursor_execute", _ghi)
    return dem[0]


def test_gui_nhieu_so_cau_sql_khong_tang_theo_so_ban_ghi(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b)), buoc("s2", "", {"kind": "role", "role": str(ct.vai.id)})))
    for i in range(1, 304):
        loai.them(i, lap=ct.lap.id, phong=ct.to1.id)
    lap = db.get(User, ct.lap.id)

    def chay(ids):
        may.gui_nhieu(db, LOAI, ids, actor=lap)
        db.commit()

    db.refresh(lap)
    it = _dem_sql(db, lambda: chay([1, 2, 3]))
    db.refresh(lap)
    nhieu = _dem_sql(db, lambda: chay(list(range(4, 304))))
    assert nhieu == it
    assert len(db.scalars(select(DuyetLuot)).all()) == 303
    assert len(db.scalars(select(DuyetViec)).all()) == 606


# --- Ba nguồn trưởng (theo ví dụ của qt-mold organization-tree.test.ts) -------------------------------------

@pytest.fixture
def cay(db):
    """P1 (an) └ P2 (binh) ├ P3 (cuong) └ P4 (chi) └ P5 (dung; nhân viên dat)."""
    w = SimpleNamespace()
    cha = None
    for so, ten_truong, cha_so in ((1, "an", None), (2, "binh", 1), (3, "cuong", 2), (4, "chi", 2), (5, "dung", 4)):
        cha = getattr(w, f"p{cha_so}").id if cha_so else None
        p = Department(name=f"Cây P{so}", code=f"CP{so}", parent_id=cha)
        db.add(p)
        db.flush()
        u = User(username=f"cay_{ten_truong}", name=ten_truong, password_hash="x", department_id=p.id)
        db.add(u)
        db.flush()
        p.head_user_id = u.id
        setattr(w, f"p{so}", p)
        setattr(w, ten_truong, u)
    w.dat = User(username="cay_dat", name="dat", password_hash="x", department_id=w.p5.id)
    db.add(w.dat)
    db.commit()
    return w


def ai(db, cay_, nguon, *, chu="dat", phong="p5") -> list[str]:
    to_chuc = ToChuc(DuyetRepository(db), datetime.now(timezone.utc))
    nguoi_dung_ten = getattr(cay_, chu)
    ban_ghi = BanGhiDuyet(gia_tri={}, so=None, nguoi_lap_id=nguoi_dung_ten.id, dung_ten_id=None,
                          phong_id=getattr(cay_, phong).id, doi_tac=None, so_tien=None)
    return [to_chuc.ten(i) for i in to_chuc.nguoi_cua_buoc({"who": [nguon]}, ban_ghi, nguoi_dung_ten.id)]


def bac(n, **kw):
    return {"kind": "head", "level": n, **kw}


def test_truong_bac_n_dem_tu_phong_cua_don(db, cay):
    assert [ai(db, cay, bac(n)) for n in range(1, 6)] == [["dung"], ["chi"], ["binh"], ["an"], []]


def test_truong_phong_goc_dung_ten_thi_tinh_tu_phong_tren(db, cay):
    assert ai(db, cay, bac(1), chu="dung") == ["chi"]
    assert ai(db, cay, bac(1, allowSelf=True), chu="dung") == ["dung"]
    assert ai(db, cay, bac(1), chu="an", phong="p1") == []


def test_phong_khong_co_truong_thi_chuyen_len_phong_tren(db, cay):
    cay.chi.is_active = False  # trưởng bị khóa coi như phòng không có trưởng
    db.commit()
    assert ai(db, cay, bac(2)) == ["binh"]
    cay.p4.head_user_id = None
    db.commit()
    assert ai(db, cay, bac(2)) == ["binh"]


def test_chuoi_truong_di_len(db, cay):
    chuoi = {"kind": "headChain"}
    assert ai(db, cay, {**chuoi, "stopAt": str(cay.p2.id)}) == ["dung", "chi", "binh"]
    assert ai(db, cay, {**chuoi, "levels": 2}) == ["dung", "chi"]
    assert ai(db, cay, chuoi, chu="dung") == ["chi", "binh", "an"]
    assert ai(db, cay, {**chuoi, "allowSelf": True}, chu="dung") == ["dung", "chi", "binh", "an"]
    cay.p4.head_user_id = cay.dung.id  # đứng đầu hai phòng liền nhau chỉ tính một lần
    db.commit()
    assert ai(db, cay, chuoi) == ["dung", "binh", "an"]


def test_truong_cua_phong_chi_dinh_khong_leo_len(db, cay):
    nguon = {"kind": "unitHead", "unitId": str(cay.p2.id)}
    assert ai(db, cay, nguon) == ["binh"]
    assert ai(db, cay, nguon, chu="binh") == []
    cay.p2.head_user_id = None
    db.commit()
    assert ai(db, cay, nguon) == []


# --- Chứng từ thật rẽ đúng nhánh ----------------------------------------------------------------------------

def _nut_dk(ma, join, nhanh, **rule):
    return {"id": ma, "kind": "condition", "join": join, "rule": rule or {"kind": "rules"}, "branches": nhanh}


def _so_do(nodes, dau):
    return {"schema": 2, "nodes": [{"id": "start", "kind": "start", "next": dau}, *nodes, {"id": "end", "kind": "end"}]}


def _gop(ma, cua, ke="end"):
    return {"id": ma, "kind": "join", "of": cua, "next": ke}


def _ai_nhan(db, loai, ct, so_do, id_=1, **ban_ghi):
    """Gửi một chứng từ mới, trả tên những người đang có việc."""
    dat_luong(db, so_do)
    ban_ghi.setdefault("phong", ct.to1.id)
    loai.them(id_, lap=ct.lap.id, **ban_ghi)
    gui(db, loai, ct, id_)
    ten = {ct.a.id: "a", ct.b.id: "b", ct.c.id: "c", ct.gd.id: "gd"}
    return sorted(ten[u] for u in cho(db, id_))


def _ba_moc(ct, **nhanh_giua):
    return _so_do([
        _nut_dk("c", "j", [{"key": "nho", "next": "s1"}, {"key": "vua", "next": "s2", **nhanh_giua},
                           {"key": "lon", "next": "s3"}],
                kind="ranges", field="tong", bounds=[50, 100], empty="lon"),
        buoc("s1", "j", nguoi(ct.a)), buoc("s2", "j", nguoi(ct.b)), buoc("s3", "j", nguoi(ct.c)), _gop("j", "c")], "c")


@pytest.mark.parametrize("tong, ai_", [(49, "a"), (50, "b"), (99, "b"), (100, "c"), (None, "c")])
def test_re_theo_moc_dung_ngay_tai_moc_va_gia_tri_trong(db, loai, ct, tong, ai_):
    assert _ai_nhan(db, loai, ct, _ba_moc(ct), tong=tong) == [ai_]


def test_nhanh_tat_thi_sang_nhanh_bat_ben_phai(db, loai, ct):
    assert _ai_nhan(db, loai, ct, _ba_moc(ct, active=False), tong=70) == ["c"]


@pytest.mark.parametrize("tong, phong, ai_", [(10, "to1", "a"), (90, "to1", "b"), (10, "ngoai", "b")])
def test_tu_dat_nhieu_dieu_kien_phai_du_ca(db, loai, ct, tong, phong, ai_):
    khi = [{"field": "tong", "op": "lt", "value": 50},
           {"field": "phong", "op": "within", "value": str(ct.kd.id)}]
    so_do = _so_do([_nut_dk("c", "j", [{"key": "du", "next": "s1", "when": khi}, {"key": "khac", "next": "s2"}]),
                    buoc("s1", "j", nguoi(ct.a)), buoc("s2", "j", nguoi(ct.b)), _gop("j", "c")], "c")
    assert _ai_nhan(db, loai, ct, so_do, tong=tong, phong=getattr(ct, phong).id) == [ai_]


@pytest.mark.parametrize("tong, ai_", [(5, "a"), (7, "a"), (6, "b")])
def test_la_mot_trong(db, loai, ct, tong, ai_):
    khi = [{"field": "tong", "op": "in", "value": [5, 7]}]
    so_do = _so_do([_nut_dk("c", "j", [{"key": "co", "next": "s1", "when": khi}, {"key": "khac", "next": "s2"}]),
                    buoc("s1", "j", nguoi(ct.a)), buoc("s2", "j", nguoi(ct.b)), _gop("j", "c")], "c")
    assert _ai_nhan(db, loai, ct, so_do, tong=tong) == [ai_]


@pytest.mark.parametrize("tong, phong, ai_", [(10, "to1", "a"), (90, "to1", "b"), (90, "ngoai", "c")])
def test_nhanh_long_nhanh(db, loai, ct, tong, phong, ai_):
    trong_kd = [{"field": "phong", "op": "within", "value": str(ct.kd.id)}]
    so_do = _so_do([
        _nut_dk("c", "j", [{"key": "kd", "next": "d", "when": trong_kd}, {"key": "khac", "next": "s3"}]),
        _nut_dk("d", "k", [{"key": "thap", "next": "s1"}, {"key": "cao", "next": "s2"}],
                kind="ranges", field="tong", bounds=[50], empty="thap"),
        buoc("s1", "k", nguoi(ct.a)), buoc("s2", "k", nguoi(ct.b)), _gop("k", "d", "j"),
        buoc("s3", "j", nguoi(ct.c)), _gop("j", "c")], "c")
    assert _ai_nhan(db, loai, ct, so_do, tong=tong, phong=getattr(ct, phong).id) == [ai_]


def _co_nhanh_cuoi(ct, **cuoi):
    """Một điều kiện rồi một bước chung phía sau; nhánh "lon" mang tính chất `cuoi`."""
    return _so_do([
        _nut_dk("c", "j", [{"key": "nho", "next": "s1"}, {"key": "lon", "next": "j", **cuoi}],
                kind="ranges", field="tong", bounds=[50], empty="nho"),
        buoc("s1", "j", nguoi(ct.a)), _gop("j", "c", "s9"), buoc("s9", "end", nguoi(ct.gd))], "c")


def test_nhanh_duyet_xong_luon(db, loai, ct):
    assert _ai_nhan(db, loai, ct, _co_nhanh_cuoi(ct, end="approve"), tong=60) == []
    assert loai.goi == [("duyet", 1, None, None, {})]
    assert _ai_nhan(db, loai, ct, _co_nhanh_cuoi(ct, end="approve"), id_=2, tong=10) == ["a"]


def test_nhanh_khong_cho_gui_kem_loi_bao(db, loai, ct):
    dat_luong(db, _co_nhanh_cuoi(ct, end="refuse", refuseMessage="Tách đơn nhỏ hơn."))
    loai.them(1, lap=ct.lap.id, tong=60)
    assert loi(db, may.gui_duyet, LOAI, 1, actor=ct.lap).message == "Tách đơn nhỏ hơn."
    assert db.scalars(select(DuyetLuot)).all() == []


# --- Những gì tab Quy trình cần lưu -------------------------------------------------------------------------

def test_luot_giu_gia_tri_luc_gui_loi_nhan_va_lan_tra_lai(db, loai, ct):
    loai.dong = lambda _db, o: [{"id": "d1", "ten": "Dòng 1"}]
    dat_luong(db, _ba_moc(ct))
    loai.them(1, lap=ct.lap.id, tong=70, phong=ct.to1.id)
    luot = gui(db, loai, ct, loi_nhan=" Gấp ")
    assert luot.duong_di["values"] == {"tong": 70}
    assert luot.anh_chup["message"] == "Gấp"
    luot = quyet(db, ct, ct.b, duyet=False, line_ids=["d1", "d1"])
    tra = luot.anh_chup["returned"]
    assert (tra["byId"], tra["reason"], tra["lineIds"]) == (ct.b.id, "Sai rồi", ["d1"])
    assert tra["at"] and tra["snapshot"]["lines"] == [{"id": "d1", "ten": "Dòng 1"}]
    assert tra["snapshot"]["header"]["tong"] == 70


# --- Lượt quét không để việc kẹt, không hỏng cả lượt -------------------------------------------------------

def _viec(db, nguoi_, id_=1) -> DuyetViec:
    db.expire_all()
    return db.scalars(select(DuyetViec).where(DuyetViec.ban_ghi_id == id_, DuyetViec.nguoi_id == nguoi_.id)
                      .order_by(DuyetViec.id.desc())).first()


def _hoi(db, loai, ct, *nguoi_, **kw):
    viec = _mot_buoc(db, loai, ct, **kw)
    may.hoi_y_kien(db, viec.id, actor=ct.a, user_ids=[u.id for u in nguoi_], y_kien=None)
    db.commit()


@pytest.mark.parametrize("cach", ["approve", "reject"])
def test_hoi_y_kien_qua_han_thi_dong_viec_hoi_va_tra_viec_cho_nguoi_hoi(db, loai, ct, cach):
    _hoi(db, loai, ct, ct.b, dueAfterHours=1, onOverdue=cach)
    luc = datetime.now(timezone.utc) + timedelta(hours=2)
    may.quet(db, luc)
    hoi = _viec(db, ct.b)
    assert (hoi.trang_thai, hoi.tu_dong) == ("notNeeded", "overdue")
    assert set(cho(db)) == {ct.a.id}
    assert cho(db)[ct.a.id].han_luc.replace(tzinfo=timezone.utc) > luc  # hạn mới, không quá hạn ngay
    assert luot_cuoi(db).trang_thai == "running"
    assert quyet(db, ct, ct.a).trang_thai == "approved"


def test_nguoi_duoc_hoi_bi_khoa_thi_dong_viec_hoi(db, loai, ct):
    _hoi(db, loai, ct, ct.b, ct.c)
    ct.b.is_active = False
    db.commit()
    may.quet(db, datetime.now(timezone.utc))
    assert _viec(db, ct.b).trang_thai == "notNeeded"
    assert set(cho(db)) == {ct.c.id}  # còn người đang được hỏi thì người hỏi vẫn chờ
    ct.c.is_active = False
    db.commit()
    may.quet(db, datetime.now(timezone.utc))
    assert set(cho(db)) == {ct.a.id}


def _them_sau_roi_khoa(db, loai, ct):
    viec = _mot_buoc(db, loai, ct)
    may.them_sau(db, viec.id, actor=ct.a, user_id=ct.b.id)
    db.commit()
    quyet(db, ct, ct.a)
    ct.b.is_active = False
    db.commit()


def test_nguoi_them_sau_bi_khoa_thi_chuyen_cho_truong_phong_cua_ho(db, loai, ct):
    _them_sau_roi_khoa(db, loai, ct)
    may.quet(db, datetime.now(timezone.utc))
    moi = cho(db)[ct.t1.id]
    assert (moi.kieu, moi.cha_id) == ("after", _viec(db, ct.a).id)
    assert _viec(db, ct.b).trang_thai == "transferred"
    assert quyet(db, ct, ct.t1).trang_thai == "approved"


def test_nguoi_them_sau_bi_khoa_thi_uu_tien_nguoi_duoc_uy_quyen(db, loai, ct):
    _them_sau_roi_khoa(db, loai, ct)
    _uy_quyen(db, ct.b, ct.c)
    may.quet(db, datetime.now(timezone.utc))
    assert set(cho(db)) == {ct.c.id}
    assert cho(db)[ct.c.id].uy_quyen_tu_id == ct.b.id


def test_nguoi_them_sau_bi_khoa_khong_co_ai_thay_thi_dong(db, loai, ct):
    _them_sau_roi_khoa(db, loai, ct)
    ct.b.department_id = None
    db.commit()
    may.quet(db, datetime.now(timezone.utc))
    assert _viec(db, ct.b).trang_thai == "notNeeded"
    assert luot_cuoi(db).trang_thai == "approved"


def test_mot_loai_nem_loi_la_khong_hong_ca_luot_quet(db, loai, ct, caplog):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a), dueAfterHours=1, onOverdue="approve", remindAfterHours=1)))
    gui(db, loai, ct, 1)
    gui(db, loai, ct, 2)

    def kiem(_db, obj, *, luc_duyet, nhap):
        if luc_duyet and obj.id == 1:
            raise ValueError("dịch vụ sẵn có ném lỗi")

    loai.kiem = kiem
    hong = cho(db, 1)[ct.a.id].id
    ra = may.quet(db, datetime.now(timezone.utc) + timedelta(hours=2))
    db.rollback()  # quét tự commit từng việc
    assert len(ra.nhac) == 2
    assert luot_cuoi(db, 1).trang_thai == "running"
    assert luot_cuoi(db, 2).trang_thai == "approved"
    assert str(hong) in caplog.text


def test_loi_nghiep_vu_trong_luot_quet_chi_ghi_mot_dong(db, loai, ct, caplog):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a), dueAfterHours=1, onOverdue="approve")))
    gui(db, loai, ct)
    loai.loi_kiem = "Kỳ đã khóa."
    viec = cho(db)[ct.a.id].id
    caplog.set_level("INFO")
    may.quet(db, datetime.now(timezone.utc) + timedelta(hours=2))
    [dong] = [r for r in caplog.records if r.name == "app.services.duyet.may"]
    assert dong.levelname == "INFO" and dong.exc_info is None
    assert str(viec) in dong.getMessage() and "Kỳ đã khóa." in dong.getMessage()


def test_viec_noi_ro_tu_choi_co_lam_don_dung_khong(db, loai, ct):
    """Hộp Từ chối đọc cờ này: bước cần 2 trong 3 người thì một người từ chối chưa dừng đơn."""
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a, ct.b, ct.c), decide="quorum", quorum=2)))
    gui(db, loai, ct)

    def cap(u):
        return luot_chay.mot_viec(db, u, str(cho(db)[u.id].id))["level"]

    assert (cap(ct.a)["rejectEnds"], cap(ct.a)["quorum"]) == (False, 2)
    assert quyet(db, ct, ct.a, duyet=False).trang_thai == "running"
    assert cap(ct.b)["rejectEnds"] is True
