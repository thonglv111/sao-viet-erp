"""Tự xoá ảnh chấm công theo hạn (spec 2026-12-08, mục "Lưu và xoá ảnh").

Xoá tệp là không lấy lại được, nên mỗi mốc hạn thử CẢ HAI phía; và `anh_url` chỉ được để rỗng khi
tệp đã thật sự không còn.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app import don_dinh_ky
from app.config import settings
from app.db import SessionLocal
from app.models.attendance import AttendanceLog, EmployeeKhuonMat
from app.models.employee import STATUS_ACTIVE, STATUS_RESIGNED, Employee
from app.services import don_anh_cham_cong as dacc
from app.services.anh_nho import CO_CHO_PHEP, khoa_anh_nho
from app.storage import LocalStorage, key_from_url, url_from_key

BAY_GIO = datetime(2026, 12, 8, 19, 0, tzinfo=timezone.utc)  # 02:00 ngày 09/12 giờ Việt Nam
HOM_NAY = date(2026, 12, 9)


@pytest.fixture
def kho(tmp_path):
    return LocalStorage(root=tmp_path)


class KhoHong(LocalStorage):
    """Bắt chước kho thật: `delete` NUỐT lỗi, tệp có khoá chứa một trong `ket` vẫn nằm đó."""

    def __init__(self, root, *ket: str) -> None:
        super().__init__(root=root)
        self.ket = ket

    def delete(self, key: str) -> None:
        if not any(k in key for k in self.ket):
            super().delete(key)


class KhoSap(LocalStorage):
    """MinIO sập: `delete` im lặng, `ton_tai` ném lỗi."""

    def __init__(self, root) -> None:
        super().__init__(root=root)
        self.so_lan_xoa = 0

    def delete(self, key: str) -> None:
        self.so_lan_xoa += 1

    def ton_tai(self, key: str) -> bool:
        raise ConnectionError("kho không trả lời")


def _nv(db, ma: str, **them) -> int:
    emp = Employee(code=ma, full_name=f"NV {ma}", **them)
    db.add(emp)
    db.commit()
    return emp.id


def _anh(kho, key: str) -> list[str]:
    """Ảnh gốc + mọi cỡ thu nhỏ."""
    khoa = [key, *(khoa_anh_nho(key, w) for w in CO_CHO_PHEP)]
    for k in khoa:
        LocalStorage.save(kho, k, b"x")
    return khoa


def _luot(db, kho, emp: int, ten: str, *, ngay: int, ket_qua: str | None = "dung",
          co_tep: bool = True, **them) -> int:
    key = f"cham-cong-anh/{emp}/{ten}.jpg"
    if co_tep:
        _anh(kho, key)
    log = AttendanceLog(employee_id=emp, check_type="in", checked_at=BAY_GIO - timedelta(days=ngay),
                        anh_url=url_from_key(key), mat_ket_qua=ket_qua, **them)
    db.add(log)
    db.commit()
    return log.id


def _mau(db, kho, emp: int) -> list[str]:
    key = f"cham-cong-mau/{emp}/mau.jpg"
    khoa = _anh(kho, key)
    db.add(EmployeeKhuonMat(employee_id=emp, anh_url=url_from_key(key), vector=b"v" * 512,
                            nguon="tu_dong"))
    db.commit()
    return khoa


def _chay(kho, bay_gio: datetime = BAY_GIO) -> dict:
    with SessionLocal() as db:
        return dacc.don_anh_cham_cong(db, kho, bay_gio)


def _url(log_id: int) -> str | None:
    with SessionLocal() as db:
        return db.get(AttendanceLog, log_id).anh_url


def _con(kho) -> set[str]:
    return {k for k, _ in kho.liet_ke()}


@pytest.mark.parametrize("ket_qua", ["dung", "khong_chac", "cho", "loi"])
def test_han_45_ngay(client, kho, ket_qua):
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        con = _luot(db, kho, emp, "con", ngay=44, ket_qua=ket_qua)
        mat = _luot(db, kho, emp, "mat", ngay=46, ket_qua=ket_qua)

    kq = _chay(kho)

    assert kq == {"anh_luot": 1, "anh_mau": 0, "loi": 0}
    assert _url(con) is not None and _url(mat) is None
    tep = _con(kho)
    assert len(tep) == 1 + len(CO_CHO_PHEP) and all("con.jpg" in k for k in tep)


@pytest.mark.parametrize("them", [
    {"ket_qua": "khong_dung"},
    {"ket_qua": "khong_ro"},
    {"ket_qua": "dung", "bo_luc": BAY_GIO},
    {"ket_qua": "cho", "bo_luc": BAY_GIO},
])
def test_han_12_thang(client, kho, them):
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        sau_han_ngan = _luot(db, kho, emp, "moi", ngay=46, **them)
        con = _luot(db, kho, emp, "con", ngay=364, **them)
        mat = _luot(db, kho, emp, "mat", ngay=366, **them)

    assert _chay(kho)["anh_luot"] == 1
    assert _url(sau_han_ngan) is not None and _url(con) is not None and _url(mat) is None
    assert not any("mat.jpg" in k for k in _con(kho))


def test_khong_doi_ket_qua_so_mat_va_luot(client, kho):
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        log_id = _luot(db, kho, emp, "a", ngay=400, ket_qua="khong_dung", mat_diem=0.12,
                       mat_giong_employee_id=emp, bo_luc=BAY_GIO, bo_ly_do="chấm hộ")

    def chup() -> dict:
        with SessionLocal() as db:
            log = db.get(AttendanceLog, log_id)
            return {c.name: getattr(log, c.name) for c in AttendanceLog.__table__.columns}

    truoc = chup()
    _chay(kho)
    sau = chup()

    assert sau.pop("anh_url") is None and truoc.pop("anh_url") is not None
    assert sau == truoc


def test_tep_von_da_mat_thi_coi_nhu_xoa_xong(client, kho):
    with SessionLocal() as db:
        log_id = _luot(db, kho, _nv(db, "A1"), "a", ngay=60, co_tep=False)

    assert _chay(kho)["anh_luot"] == 1
    assert _url(log_id) is None


@pytest.mark.parametrize("ket", ["ket.jpg", "w320"], ids=["anh_goc", "anh_thu_nho"])
def test_xoa_tep_loi_thi_giu_anh_url_de_hom_sau_xoa_tiep(client, tmp_path, ket):
    kho = KhoHong(tmp_path, ket)
    with SessionLocal() as db:
        log_id = _luot(db, kho, _nv(db, "A1"), "ket", ngay=60)

    assert _chay(kho) == {"anh_luot": 0, "anh_mau": 0, "loi": 1}
    assert _url(log_id) is not None

    kho.ket = ()
    assert _chay(kho, BAY_GIO + timedelta(days=1))["anh_luot"] == 1
    assert _url(log_id) is None and _con(kho) == set()


def test_kho_sap_thi_giu_het_va_thoi_som(client, tmp_path, monkeypatch):
    monkeypatch.setattr(dacc, "LO", 2)
    kho = KhoSap(tmp_path)
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        cac_id = [_luot(db, kho, emp, f"a{i}", ngay=60) for i in range(8)]

    kq = _chay(kho)

    assert kq == {"anh_luot": 0, "anh_mau": 0, "loi": 2}  # một lô rồi thôi
    assert all(_url(i) is not None for i in cac_id)


def test_tran_moi_luot(client, kho, monkeypatch):
    monkeypatch.setattr(dacc, "TRAN_MOI_LUOT", 3)
    monkeypatch.setattr(dacc, "LO", 2)
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        for i in range(5):
            _luot(db, kho, emp, f"a{i}", ngay=60)

    assert _chay(kho)["anh_luot"] == 3
    assert _chay(kho)["anh_luot"] == 2
    assert _con(kho) == set()


def test_anh_loi_khong_chiem_mai_suat_dau(client, tmp_path, monkeypatch):
    monkeypatch.setattr(dacc, "TRAN_MOI_LUOT", 3)
    monkeypatch.setattr(dacc, "LO", 2)
    kho = KhoHong(tmp_path, "ket")
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        ket = [_luot(db, kho, emp, f"ket{i}", ngay=90) for i in range(4)]  # đứng đầu, nhiều hơn trần
        duoc = [_luot(db, kho, emp, f"duoc{i}", ngay=60) for i in range(3)]

    assert _chay(kho) == {"anh_luot": 3, "anh_mau": 0, "loi": 4}
    assert all(_url(i) is not None for i in ket)
    assert all(_url(i) is None for i in duoc)


def test_mot_lo_ghi_db_loi_khong_chan_lo_sau(client, kho, monkeypatch):
    monkeypatch.setattr(dacc, "LO", 2)
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        cac_id = [_luot(db, kho, emp, f"a{i}", ngay=60) for i in range(4)]
    that = dacc._bo_duong_dan_luot
    da_goi = []

    def hong_lan_dau(db, cac_cap):
        da_goi.append(len(cac_cap))
        if len(da_goi) == 1:
            raise RuntimeError("mất kết nối giữa chừng")
        that(db, cac_cap)

    monkeypatch.setattr(dacc, "_bo_duong_dan_luot", hong_lan_dau)

    assert _chay(kho) == {"anh_luot": 2, "anh_mau": 0, "loi": 2}
    assert [_url(i) is None for i in cac_id] == [False, False, True, True]


@pytest.mark.parametrize("ho_so", [
    {"status": STATUS_RESIGNED, "resign_date": HOM_NAY - timedelta(days=1)},
    {"status": STATUS_RESIGNED, "resign_date": None},
    {"status": STATUS_ACTIVE, "resign_date": HOM_NAY},  # tới ngày nghỉ, cột trạng thái chưa đổi
], ids=["da_nghi", "khong_ghi_ngay", "toi_ngay_nghi"])
def test_nguoi_nghi_viec_mat_anh_mau_va_vector(client, kho, ho_so):
    with SessionLocal() as db:
        emp = _nv(db, "A1", **ho_so)
        _mau(db, kho, emp)
        con_han = _luot(db, kho, emp, "moi", ngay=3)

    assert _chay(kho) == {"anh_luot": 0, "anh_mau": 1, "loi": 0}

    with SessionLocal() as db:
        assert db.query(EmployeeKhuonMat).count() == 0
    assert not any("cham-cong-mau" in k for k in _con(kho))
    assert _url(con_han) is not None  # ảnh lượt vẫn theo hạn của nó


@pytest.mark.parametrize("ho_so", [
    {"status": STATUS_ACTIVE, "resign_date": None},  # đang làm, kể cả người đã tuyển lại
    {"status": STATUS_ACTIVE, "resign_date": HOM_NAY + timedelta(days=1)},
    {"status": "on_leave", "resign_date": None},
], ids=["dang_lam_hoac_tai_tuyen", "chua_toi_ngay_nghi", "nghi_dai_han"])
def test_nguoi_con_lam_giu_anh_mau(client, kho, ho_so):
    with SessionLocal() as db:
        khoa = _mau(db, kho, _nv(db, "A1", **ho_so))

    assert _chay(kho)["anh_mau"] == 0
    with SessionLocal() as db:
        assert db.query(EmployeeKhuonMat).count() == 1
    assert set(khoa) <= _con(kho)


def test_xoa_anh_mau_loi_thi_giu_ca_dong(client, tmp_path):
    kho = KhoHong(tmp_path, "cham-cong-mau")
    with SessionLocal() as db:
        _mau(db, kho, _nv(db, "A1", status=STATUS_RESIGNED))

    assert _chay(kho) == {"anh_luot": 0, "anh_mau": 0, "loi": 1}
    with SessionLocal() as db:
        dong = db.query(EmployeeKhuonMat).one()
        assert key_from_url(dong.anh_url) in _con(kho) and dong.vector is not None


def test_co_khuon_mat_tat_van_don(client, kho, monkeypatch):
    monkeypatch.setattr(settings, "khuon_mat", False)
    with SessionLocal() as db:
        log_id = _luot(db, kho, _nv(db, "A1"), "a", ngay=60)

    assert _chay(kho)["anh_luot"] == 1
    assert _url(log_id) is None


def test_mot_luot_vong_nen_don_bang_kho_dang_dung(client, kho, monkeypatch):
    monkeypatch.setattr("app.storage.get_storage", lambda: kho)
    with SessionLocal() as db:
        emp = _nv(db, "A1")
        log_id = _luot(db, kho, emp, "a", ngay=60)
        db.get(AttendanceLog, log_id).checked_at = datetime.now(timezone.utc) - timedelta(days=60)
        db.commit()

    don_dinh_ky._mot_luot_don_anh()

    assert _url(log_id) is None


class _DungVong(BaseException):
    pass


def _chay_vong(monkeypatch, *, giu_vai: bool, so_vong: int) -> tuple[list[float], list[str]]:
    ngu: list[float] = []
    vai: list[str] = []

    async def ngu_gia(giay):
        ngu.append(giay)
        if len(ngu) > so_vong:
            raise _DungVong

    def giu(ten, *, ttl_ms):
        vai.append(ten)
        return giu_vai

    monkeypatch.setattr(don_dinh_ky.asyncio, "sleep", ngu_gia)
    monkeypatch.setattr(don_dinh_ky, "giu_vai_chinh", giu)
    with pytest.raises(_DungVong):
        asyncio.run(don_dinh_ky.run_don_anh_loop())
    return ngu, vai


def test_vong_nen_moi_ngay_mot_lan_va_song_sot_loi(monkeypatch):
    da_chay = []

    def hong():
        da_chay.append(1)
        raise RuntimeError("DB chết")

    monkeypatch.setattr(don_dinh_ky, "_mot_luot_don_anh", hong)

    ngu, vai = _chay_vong(monkeypatch, giu_vai=True, so_vong=2)

    assert len(da_chay) == 2
    assert ngu == [3600, 86400, 86400]
    assert set(vai) == {"don_anh_cham_cong"}


def test_vong_nen_khong_giu_vai_thi_khong_don(monkeypatch):
    da_chay = []
    monkeypatch.setattr(don_dinh_ky, "_mot_luot_don_anh", lambda: da_chay.append(1))

    _chay_vong(monkeypatch, giu_vai=False, so_vong=2)

    assert da_chay == []


def test_khoi_dong_co_bat_vong_don_anh(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    da_bat = []

    async def gia():
        da_bat.append(1)

    monkeypatch.setattr(don_dinh_ky, "run_don_anh_loop", gia)
    for ten in ("run_don_dep_loop", "run_don_tep_loop"):
        async def im(*a, **kw):
            return None

        monkeypatch.setattr(don_dinh_ky, ten, im)
    monkeypatch.setattr(settings, "care_reminder_seconds", 3600)

    with TestClient(app) as c:
        c.get("/api/health")

    assert da_bat == [1]
