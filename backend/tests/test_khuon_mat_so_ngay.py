"""Khuôn mặt đợt 2, phần máy chủ (docs/superpowers/plans/2026-12-08-khuon-mat-dot-2.md, phần A).

So ngay lúc chụp, xem và gỡ khuôn mặt đã đăng ký. Chạy được ở CI không có OpenCV.
Mặt không bao giờ chặn chấm công: mọi trục trặc của so ngay ra `{"ket_qua": null}` mã 200.
"""
from __future__ import annotations

import http.client
import json
import threading
import time

import httpx
import pytest
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal, get_db
from app.khuon_mat import chay, may_chu, so_khop
from app.khuon_mat.mo_hinh import KetQuaDoc
from app.main import app
from app.models.attendance import MAU_NHAN_SU, MAU_TU_DONG, EmployeeKhuonMat
from app.security import create_access_token
from app.services import attendance_service, hang_doi
from tests.test_attendance_api import _dept_id, _h, _link_employee, _make_worker
from tests.test_cham_cong_anh import (  # noqa: F401
    KINH_DOANH, SAN_XUAT, _b64, _dung, _jpeg, _luot, _nguoi_xem, _tep, kho,
)
from tests.test_khuon_mat_so_khop import (  # noqa: F401
    GOC, Doc, _cac_mau, _con_viec, _mau, _nv, truc, vec,
)
from tests.test_khuon_mat_so_khop import db as db_so  # noqa: F401
from tests.test_khuon_mat_so_khop import kho as kho_so  # noqa: F401


@pytest.fixture(autouse=True)
def _bat_khuon_mat(monkeypatch):
    monkeypatch.setattr(settings, "khuon_mat", True)
    hang_doi.xoa_het()
    yield
    hang_doi.xoa_het()


# --- A1: ánh xạ kết quả ----------------------------------------------------------------------


def _so(db, emp: int, anh: bytes, bang: dict):
    return may_chu.so_ngay(db, emp, anh, Doc(bang))


def _dem(db) -> tuple[int, int]:
    db.expire_all()
    return (db.execute(text("SELECT COUNT(*) FROM attendance_logs")).scalar(),
            db.execute(text("SELECT COUNT(*) FROM employee_khuon_mat")).scalar())


def test_anh_khong_dung_duoc(db_so, kho_so):
    assert _so(db_so, _nv(db_so), b"x", {b"x": None}) == "khong_ro"


def test_chua_co_mau_va_khong_tao_mau(db_so, kho_so):
    a = _nv(db_so)
    assert _so(db_so, a, b"x", {b"x": GOC}) == "chua_co_mau"
    assert _dem(db_so) == (0, 0) and list(kho_so.liet_ke()) == []
    assert not _con_viec(db_so)


def test_dung_nguoi(db_so, kho_so):
    a = _nv(db_so)
    _mau(db_so, kho_so, a, b"ma", GOC)
    truoc = _dem(db_so)
    assert _so(db_so, a, b"x", {b"x": vec(0.8)}) == "dung"
    assert _dem(db_so) == truoc


@pytest.mark.parametrize("anh", [truc(5), truc(9)])   # giống người khác, và không giống ai
def test_chua_khop(db_so, kho_so, anh):
    a, b = _nv(db_so, "A"), _nv(db_so, "B")
    _mau(db_so, kho_so, a, b"ma", GOC)
    _mau(db_so, kho_so, b, b"mb", truc(5))
    assert _so(db_so, a, b"x", {b"x": anh}) == "chua_khop"


def test_khong_chac_thi_im(db_so, kho_so):
    a = _nv(db_so)
    _mau(db_so, kho_so, a, b"ma", GOC)
    assert _so(db_so, a, b"x", {b"x": vec(0.3)}) is None


def test_chua_co_mau_ma_giong_nguoi_khac_thi_im(db_so, kho_so):
    a, b = _nv(db_so, "A"), _nv(db_so, "B")
    _mau(db_so, kho_so, b, b"mb", truc(5))
    assert _so(db_so, a, b"x", {b"x": truc(5)}) is None


def test_mau_nhan_su_khong_doc_duoc_mat_thi_im(db_so, kho_so):
    a = _nv(db_so)
    _mau(db_so, kho_so, a, b"ma", None, nguon=MAU_NHAN_SU)
    assert _so(db_so, a, b"x", {b"x": GOC, b"ma": None}) is None
    assert _cac_mau(db_so)[0].vector is None


def test_mau_vua_doi_duoc_tinh_vector_va_luu(db_so, kho_so):
    a = _nv(db_so)
    _mau(db_so, kho_so, a, b"ma", None, nguon=MAU_NHAN_SU)
    assert _so(db_so, a, b"x", {b"x": GOC, b"ma": GOC}) == "dung"
    db_so.rollback()  # đã commit rồi thì rollback không mất
    assert so_khop.mo_goi(_cac_mau(db_so)[0].vector) == pytest.approx(GOC)


def test_kho_chet_thi_im(db_so, kho_so, monkeypatch):
    a = _nv(db_so)
    _mau(db_so, kho_so, a, b"ma", None, nguon=MAU_NHAN_SU)

    def chet(khoa):
        raise ConnectionError("kho")

    monkeypatch.setattr(kho_so, "open_stream", chet)
    assert _so(db_so, a, b"x", {b"x": GOC}) is None


# --- A1: nhớ kết quả, ưu tiên lời gọi trực tiếp ----------------------------------------------


def test_nho_theo_noi_dung_anh_va_co_gioi_han():
    doc = Doc({b"a": GOC, b"b": truc(2), b"c": None})
    bo = may_chu.BoDoc(doc, so_nho=2)
    assert bo.truc_tiep(b"a").vector == GOC
    assert bo(b"a").vector == GOC             # hàng đợi dùng lại, khỏi tính
    assert doc.da_doc == [b"a"]
    bo(b"b"), bo(b"c")                        # đẩy "a" ra
    bo(b"a")
    assert doc.da_doc == [b"a", b"b", b"c", b"a"]


def test_loi_doc_mat_khong_duoc_nho():
    lan = []

    def hong(jpeg):
        lan.append(1)
        raise RuntimeError("hỏng")

    bo = may_chu.BoDoc(hong)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            bo(b"a")
    assert len(lan) == 2


def _cho(dieu_kien, han=5.0):
    het = time.monotonic() + han
    while not dieu_kien():
        assert time.monotonic() < het, "quá hạn chờ"
        time.sleep(0.005)


def test_mot_anh_mot_luc_va_loi_goi_truc_tiep_di_truoc():
    thu_tu, mo_cua, dang_chay = [], threading.Event(), []

    def cham(jpeg):
        dang_chay.append(jpeg)
        assert len(dang_chay) == 1, "hai lượt cùng chạy mô hình"
        if jpeg == b"dau":
            mo_cua.wait(5)
        thu_tu.append(jpeg)
        dang_chay.remove(jpeg)
        return KetQuaDoc()

    bo = may_chu.BoDoc(cham)
    luong = [threading.Thread(target=bo, args=(b"dau",))]
    luong[0].start()
    _cho(lambda: dang_chay)
    luong.append(threading.Thread(target=bo, args=(b"hang-doi",)))
    luong[-1].start()
    time.sleep(0.05)
    luong.append(threading.Thread(target=bo.truc_tiep, args=(b"truc-tiep",)))
    luong[-1].start()
    _cho(lambda: bo.khoa.dang_cho_gap == 1)
    mo_cua.set()
    for t in luong:
        t.join(5)
    assert thu_tu == [b"dau", b"truc-tiep", b"hang-doi"]


# --- A1: máy chủ HTTP nội bộ -----------------------------------------------------------------


@pytest.fixture
def may():
    da_mo = []

    def mo(so):
        m = may_chu.MayChu(so, ("127.0.0.1", 0))
        m.bat()
        da_mo.append(m)
        return m

    yield mo
    for m in da_mo:
        m.tat()


def _goi(m, duong="/so?employee_id=7", than=b"jpg", dau=None):
    noi = http.client.HTTPConnection("127.0.0.1", m.cong, timeout=5)
    try:
        if dau is None:
            noi.request("POST", duong, body=than)
        else:                       # chỉ gửi phần đầu, không gửi thân
            noi.putrequest("POST", duong)
            for k, v in dau.items():
                noi.putheader(k, v)
            noi.endheaders()
        tra = noi.getresponse()
        noi_dung = tra.read()
        return tra.status, (json.loads(noi_dung) if tra.status == 200 else None)
    finally:
        noi.close()


def test_http_so_anh(may):
    nhan = []
    m = may(lambda emp, anh: nhan.append((emp, anh)) or "dung")
    assert _goi(m) == (200, {"ket_qua": "dung"})
    assert nhan == [(7, b"jpg")]


def test_http_tu_choi_dau_vao_sai(may):
    m = may(lambda emp, anh: pytest.fail("không được so"))
    assert _goi(m, dau={"Content-Length": str(may_chu.THAN_TOI_DA + 1)})[0] == 413
    assert _goi(m, dau={})[0] == 411
    assert _goi(m, duong="/so?employee_id=abc")[0] == 400
    assert _goi(m, duong="/so")[0] == 400
    assert _goi(m, duong="/khac?employee_id=1")[0] == 404


def test_http_so_loi_thi_null(may):
    def hong(emp, anh):
        raise RuntimeError("database chết")

    assert _goi(may(hong)) == (200, {"ket_qua": None})


def test_http_qua_tam_loi_goi_thi_503(may):
    mo_cua, dang = threading.Event(), []

    def cham(emp, anh):
        dang.append(1)
        mo_cua.wait(5)
        return "dung"

    m = may(cham)
    kq = []
    luong = [threading.Thread(target=lambda: kq.append(_goi(m))) for _ in range(may_chu.SO_LOI_GOI_TOI_DA)]
    for t in luong:
        t.start()
    _cho(lambda: len(dang) == may_chu.SO_LOI_GOI_TOI_DA)
    assert _goi(m)[0] == 503
    mo_cua.set()
    for t in luong:
        t.join(5)
    assert kq == [(200, {"ket_qua": "dung"})] * may_chu.SO_LOI_GOI_TOI_DA
    assert _goi(m) == (200, {"ket_qua": "dung"})   # chỗ được trả lại


@pytest.mark.parametrize("loi, in_loi", [(ConnectionAbortedError(), False), (BrokenPipeError(), False),
                                         (ValueError("lạ"), True)])
def test_ben_goi_bo_di_thi_khong_in_loi(caplog, capsys, loi, in_loi):
    m = may_chu.MayChu(lambda e, a: None, ("127.0.0.1", 0))
    try:
        try:
            raise loi
        except Exception:
            m._server.handle_error(None, ("127.0.0.1", 1))
    finally:
        m.tat()
    assert bool([r for r in caplog.records if r.levelname == "ERROR"]) is in_loi
    assert capsys.readouterr().err == "" or in_loi


def test_may_chu_chua_tung_chay_van_tat_duoc():
    may_chu.MayChu(lambda e, a: None, ("127.0.0.1", 0)).tat()


class _DungSauHaiVong:
    def __init__(self):
        self.lan = 0

    def is_set(self):
        return self.lan >= 2

    def wait(self, giay=None):
        self.lan += 1


def test_may_chu_http_khong_mo_duoc_thi_hang_doi_van_chay(monkeypatch):
    vong = []
    monkeypatch.setattr(chay.mo_hinh, "nap", lambda: None)
    monkeypatch.setattr(chay.mo_hinh, "nap_mat_that", lambda: ())

    def khong_mo(*a, **k):
        raise OSError("cổng đã có người dùng")

    monkeypatch.setattr(chay.may_chu, "MayChu", khong_mo)
    monkeypatch.setattr(chay.xu_ly, "gui_lai_luot_ket", lambda db: 0)
    monkeypatch.setattr(chay.xu_ly, "xu_ly_mot_viec", lambda db, doc, cham: vong.append(doc) and False)
    chay.chay(_DungSauHaiVong())
    assert len(vong) == 2


def test_dung_tien_trinh_thi_dong_may_chu_va_hang_doi_dung_chung_bo_nho(monkeypatch):
    su_kien, bo_doc = [], []
    monkeypatch.setattr(chay.mo_hinh, "nap", lambda: None)
    monkeypatch.setattr(chay.mo_hinh, "nap_mat_that", lambda: ())

    class Gia:
        def __init__(self, so, dia_chi):
            su_kien.append(dia_chi)

        def bat(self):
            su_kien.append("bat")

        def tat(self):
            su_kien.append("tat")

    monkeypatch.setattr(chay.may_chu, "MayChu", Gia)
    monkeypatch.setattr(chay.xu_ly, "gui_lai_luot_ket", lambda db: 0)
    monkeypatch.setattr(chay.xu_ly, "xu_ly_mot_viec", lambda db, doc, cham: bo_doc.append(doc) and False)
    chay.chay(_DungSauHaiVong())
    assert su_kien == [("0.0.0.0", 8001), "bat", "tat"]
    assert isinstance(bo_doc[0], may_chu.BoDoc)


# --- A2: POST /api/attendance/me/so-mat ------------------------------------------------------


@pytest.fixture
def xa(monkeypatch):
    """Tiến trình so mặt giả: ghi lại lời gọi, trả theo `tra` hoặc ném `loi`."""

    class Xa:
        goi: list = []
        tra = httpx.Response(200, json={"ket_qua": "dung"})
        loi: Exception | None = None
        truoc_khi_tra = None

        def post(self, url, **kw):
            self.goi.append((url, kw))
            if self.truoc_khi_tra:
                self.truoc_khi_tra()
            if self.loi:
                raise self.loi
            return self.tra

    x = Xa()
    x.goi = []
    monkeypatch.setattr(settings, "khuon_mat_url", "http://khuon-mat:8001")
    monkeypatch.setattr(attendance_service, "_may_goi", lambda: x)
    return x


def _so_mat(client, tok, anh: str | None = None):
    return client.post("/api/attendance/me/so-mat", json={"anh": _b64(_jpeg()) if anh is None else anh},
                       headers=_h(tok))


def _im(r):
    assert r.status_code == 200, r.text
    assert r.json() == {"ket_qua": None}


def test_so_mat_cua_chinh_minh(client, kho, xa):
    _, emp_id, _, tok = _dung(client)
    r = _so_mat(client, tok)
    assert r.status_code == 200 and r.json() == {"ket_qua": "dung"}, r.text
    [(url, kw)] = xa.goi
    assert url == "http://khuon-mat:8001/so"
    assert kw["params"] == {"employee_id": emp_id} and kw["content"] == _jpeg()
    assert kw["timeout"] == 1.2
    assert _tep(kho) == [] and _luot(emp_id) == [] and not hang_doi._hang


@pytest.mark.parametrize("ket_qua", ["dung", "chua_khop", "khong_ro", "chua_co_mau", None])
def test_chi_tra_ket_qua_khong_kem_gi_khac(client, kho, xa, ket_qua):
    _, _, _, tok = _dung(client)
    xa.tra = httpx.Response(200, json={"ket_qua": ket_qua, "giong": 3, "ten": "Bình"})
    assert _so_mat(client, tok).json() == {"ket_qua": ket_qua}


@pytest.mark.parametrize("tra", [
    httpx.Response(503), httpx.Response(500, json={"ket_qua": "dung"}), httpx.Response(200, content=b"<html>"),
    httpx.Response(200, json=["dung"]), httpx.Response(200, json={"ket_qua": "Bình"}),
    httpx.Response(200, json={"ket_qua": ["dung"]}),
])
def test_tra_loi_la_thi_null(client, kho, xa, tra):
    _, _, _, tok = _dung(client)
    xa.tra = tra
    _im(_so_mat(client, tok))


@pytest.mark.parametrize("loi", [httpx.ReadTimeout("quá hạn"), httpx.ConnectError("tắt"), RuntimeError("lạ")])
def test_qua_han_hay_loi_thi_null(client, kho, xa, loi):
    _, _, _, tok = _dung(client)
    xa.loi = loi
    _im(_so_mat(client, tok))


def test_dung_lai_mot_may_khach_http():
    """Dựng máy khách mới tốn vài trăm ms (nạp chứng chỉ), ăn gần hết hạn 1,2 giây."""
    may_khach = attendance_service._may_goi()
    assert may_khach is attendance_service._may_goi()
    assert isinstance(may_khach, httpx.Client) and not may_khach.trust_env


def test_chua_khai_dia_chi_thi_null(client, kho, xa, monkeypatch):
    _, _, _, tok = _dung(client)
    monkeypatch.setattr(settings, "khuon_mat_url", "")
    _im(_so_mat(client, tok))
    assert xa.goi == []


def test_anh_hong_thi_null_khong_goi(client, kho, xa):
    _, _, _, tok = _dung(client)
    for anh in ("", "không phải base64", _b64(b"PNG...")):
        _im(_so_mat(client, tok, anh))
    assert xa.goi == []


def test_than_qua_to_bi_chan_o_schema(client, kho, xa):
    _, _, _, tok = _dung(client)
    assert _so_mat(client, tok, "A" * 500_000).status_code == 422
    assert xa.goi == []


def test_tai_khoan_khong_gan_nhan_vien_thi_null(client, kho, xa):
    _dung(client)
    uid = _make_worker("khong-ho-so", _dept_id(SAN_XUAT))
    client.cookies.clear()
    _im(_so_mat(client, create_access_token(str(uid))))
    assert xa.goi == []


def test_het_cho_thi_null_ngay(client, kho, xa):
    _, _, _, tok = _dung(client)
    cho = attendance_service._cho_so_mat
    giu = [cho.acquire(blocking=False) for _ in range(4)]
    try:
        assert all(giu) and not cho.acquire(blocking=False)
        _im(_so_mat(client, tok))
        assert xa.goi == []
    finally:
        for _ in giu:
            cho.release()
    assert _so_mat(client, tok).json() == {"ket_qua": "dung"}


def test_loi_xong_tra_lai_cho(client, kho, xa):
    _, _, _, tok = _dung(client)
    xa.loi = httpx.ReadTimeout("quá hạn")
    for _ in range(6):
        _im(_so_mat(client, tok))
    assert len(xa.goi) == 6


def test_tra_ket_noi_database_truoc_khi_cho(client, kho, xa):
    _, _, _, tok = _dung(client)
    phien = []

    def lay_phien():
        db = SessionLocal()
        phien.append(db)
        try:
            yield db
        finally:
            db.close()

    dang_giu = []
    xa.truoc_khi_tra = lambda: dang_giu.extend(db.in_transaction() for db in phien)
    app.dependency_overrides[get_db] = lay_phien
    try:
        assert _so_mat(client, tok).json() == {"ket_qua": "dung"}
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert dang_giu and not any(dang_giu)


def test_co_tat_thi_404(client, kho, xa, monkeypatch):
    _, emp_id, _, tok = _dung(client)
    monkeypatch.setattr(settings, "khuon_mat", False)
    assert _so_mat(client, tok).status_code == 404
    assert client.delete(f"/api/attendance/khuon-mat/{emp_id}", headers=_h(tok)).status_code == 404
    assert xa.goi == []


# --- A3: hồ sơ khuôn mặt ---------------------------------------------------------------------


def _dat_mau(kho, emp_id: int, nguon: str = MAU_TU_DONG, user_id: int | None = None) -> str:
    khoa = f"cham-cong-mau/{emp_id}/mau.jpg"
    kho.save(khoa, _jpeg())
    db = SessionLocal()
    try:
        db.add(EmployeeKhuonMat(employee_id=emp_id, anh_url=f"/api/files/{khoa}", nguon=nguon,
                                vector=so_khop.dong_goi(GOC), cap_nhat_boi_user_id=user_id))
        db.commit()
    finally:
        db.close()
    return khoa


def _ho_so(client):
    admin, emp_id, uid, tok = _dung(client)
    xem = _nguoi_xem("Chị Hoa nhân sự", "all", KINH_DOANH, can_view_face=True)
    client.cookies.clear()
    return emp_id, uid, tok, xem, create_access_token(str(xem))


def _xem(client, tok, emp_id):
    return client.get(f"/api/attendance/khuon-mat/{emp_id}", headers=_h(tok))


def _go(client, tok, emp_id):
    return client.delete(f"/api/attendance/khuon-mat/{emp_id}", headers=_h(tok))


def _nhat_ky(action: str) -> list:
    db = SessionLocal()
    try:
        return db.execute(text("SELECT actor_user_id, target, detail FROM audit_logs WHERE action = :a"),
                          {"a": action}).fetchall()
    finally:
        db.close()


def test_xem_nguon_tu_dong(client, kho):
    emp_id, _, _, xem_id, tok = _ho_so(client)
    _dat_mau(kho, emp_id, user_id=xem_id)
    kq = _xem(client, tok, emp_id).json()
    assert (kq["nguon"], kq["nguoi_doi"]) == ("tu_dong", None)
    assert kq["anh_url"] and kq["updated_at"]


def test_xem_nguon_nhan_su_kem_ten_nguoi_doi(client, kho):
    emp_id, _, _, xem_id, tok = _ho_so(client)
    _dat_mau(kho, emp_id, nguon=MAU_NHAN_SU, user_id=xem_id)
    kq = _xem(client, tok, emp_id).json()
    assert (kq["nguon"], kq["nguoi_doi"]) == ("nhan_su", "Chị Hoa nhân sự")


def test_doi_anh_mau_tra_kem_nguon(client, kho):
    emp_id, _, tok_nv, _, tok = _ho_so(client)
    luot = client.post("/api/attendance/check", json={"latitude": 10.0, "longitude": 106.0,
                                                      "anh": _b64(_jpeg())}, headers=_h(tok_nv)).json()["log"]
    kq = client.post(f"/api/attendance/logs/{luot['id']}/lam-mau", headers=_h(tok)).json()
    assert (kq["nguon"], kq["nguoi_doi"]) == ("nhan_su", "Chị Hoa nhân sự")


def test_go_xoa_dong_tep_va_ghi_nhat_ky(client, kho):
    emp_id, _, _, xem_id, tok = _ho_so(client)
    khoa = _dat_mau(kho, emp_id)
    r = _go(client, tok, emp_id)
    assert r.status_code == 204, r.text
    assert not (kho.root / khoa).exists()
    assert _xem(client, tok, emp_id).json() == {"anh_url": None, "updated_at": None,
                                                "nguon": None, "nguoi_doi": None}
    [(ai, dich, chu)] = _nhat_ky("go_anh_mau")
    assert (ai, dich) == (xem_id, f"employee:{emp_id}") and "gỡ" in chu
    assert _go(client, tok, emp_id).status_code == 404
    assert len(_nhat_ky("go_anh_mau")) == 1


def test_go_thieu_quyen_hoac_ngoai_pham_vi(client, kho):
    emp_id, _, tok_nv, _, _ = _ho_so(client)
    khoa = _dat_mau(kho, emp_id)
    assert _go(client, tok_nv, emp_id).status_code == 403          # chính chủ cũng không tự gỡ
    phong_khac = _nguoi_xem("xem-phong-khac", "department", KINH_DOANH, can_view_face=True)
    assert _go(client, create_access_token(str(phong_khac)), emp_id).status_code == 404
    assert (kho.root / khoa).exists() and _nhat_ky("go_anh_mau") == []


def test_go_xong_thi_lan_so_ke_tiep_tu_dang_ky_lai(db_so, kho_so):
    from app.khuon_mat import xu_ly
    from tests.test_khuon_mat_so_khop import _luot as them_luot

    a = _nv(db_so)
    _mau(db_so, kho_so, a, b"ma", GOC)
    db_so.delete(db_so.query(EmployeeKhuonMat).filter_by(employee_id=a).one())
    db_so.commit()
    luot = them_luot(db_so, kho_so, a, b"moi")
    xu_ly.xu_ly_mot_viec(db_so, Doc({b"moi": truc(7)}))
    [mau] = _cac_mau(db_so)
    assert (mau.nguon, mau.log_id) == (MAU_TU_DONG, luot)
