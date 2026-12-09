"""Tiến trình so mặt (spec 2026-12-08, Việc 3).

CI không có OpenCV lẫn numpy: `doc_mat` ở đây là bản giả trả thẳng danh sách số.
"""
from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta, timezone

import pytest

from app.khuon_mat import so_khop, xu_ly
from app.khuon_mat.mo_hinh import KetQuaDoc
from app.models.attendance import (
    MAT_CHO, MAT_DUNG, MAT_KHONG_CHAC, MAT_KHONG_DUNG, MAT_KHONG_RO, MAT_LOI, MAU_NHAN_SU,
    MAU_TU_DONG, AttendanceLog, EmployeeKhuonMat,
)
from app.models.employee import Employee
from app.services import hang_doi
from app.storage import LocalStorage, key_from_url
from tests.conftest import phien_da_seed

HANG = hang_doi.HANG_KHUON_MAT


def vec(giong: float, truc: int = 1) -> list[float]:
    """Vector 128 số dài 1 có độ giống `giong` với `vec(1.0)`; phần còn lại nằm trên trục `truc`."""
    v = [0.0] * 128
    v[0] = giong
    v[truc] = math.sqrt(max(0.0, 1.0 - giong * giong))
    return v


GOC = vec(1.0)


def truc(i: int) -> list[float]:
    v = [0.0] * 128
    v[i] = 1.0
    return v


# --- ket_luan --------------------------------------------------------------------------------


def test_dung_mat():
    kl = so_khop.ket_luan(vec(0.8), GOC, {})
    assert (kl.ket_qua, kl.giong, kl.lam_mau) == (MAT_DUNG, None, False)
    assert kl.diem == pytest.approx(0.8)


def test_khac_han():
    kl = so_khop.ket_luan(vec(0.1), GOC, {})
    assert (kl.ket_qua, kl.giong, kl.lam_mau) == (MAT_KHONG_DUNG, None, False)


def test_o_giua_khong_chac():
    assert so_khop.ket_luan(vec(0.30), GOC, {}).ket_qua == MAT_KHONG_CHAC


@pytest.mark.parametrize("diem, mong", [(0.40, MAT_DUNG), (0.399, MAT_KHONG_CHAC),
                                        (0.25, MAT_KHONG_CHAC), (0.249, MAT_KHONG_DUNG)])
def test_dung_nguong(diem, mong):
    assert so_khop.ket_luan(vec(diem), GOC, {}).ket_qua == mong


def test_khac_minh_va_giong_nguoi_khac():
    kl = so_khop.ket_luan(truc(5), GOC, {7: truc(5), 8: truc(6)})
    assert (kl.ket_qua, kl.giong, kl.lam_mau) == (MAT_KHONG_DUNG, 7, False)


def test_hon_chua_du_cach_biet_thi_khong_goi_ten():
    # Giống mình 0,60, giống người khác 0,65: hơn chưa tới 0,10.
    anh = vec(0.60, truc=1)
    khac = [0.0] * 128
    khac[1] = 0.65 / anh[1]
    khac[2] = math.sqrt(1 - khac[1] ** 2) if khac[1] < 1 else 0.0
    kl = so_khop.ket_luan(anh, GOC, {7: khac})
    assert (kl.ket_qua, kl.giong) == (MAT_DUNG, None)


def test_chua_co_mau_thi_nhan_lam_mau():
    kl = so_khop.ket_luan(GOC, None, {7: truc(5)})
    assert (kl.ket_qua, kl.giong, kl.lam_mau, kl.diem) == (MAT_DUNG, None, True, None)


def test_chua_co_mau_nhung_giong_nguoi_khac():
    kl = so_khop.ket_luan(truc(5), None, {7: truc(5)})
    assert (kl.ket_qua, kl.giong, kl.lam_mau) == (MAT_KHONG_DUNG, 7, False)


def test_dong_goi_vector_128_float32():
    du_lieu = so_khop.dong_goi(vec(0.5))
    assert len(du_lieu) == 128 * 4
    assert so_khop.mo_goi(du_lieu) == pytest.approx(vec(0.5))


# --- xu_ly_mot_viec --------------------------------------------------------------------------


@pytest.fixture
def db():
    hang_doi.xoa_het()
    yield from phien_da_seed()
    hang_doi.xoa_het()


@pytest.fixture
def kho(monkeypatch, tmp_path):
    store = LocalStorage(tmp_path)
    monkeypatch.setattr("app.khuon_mat.xu_ly.get_storage", lambda: store)
    return store


def _nv(db, ten: str = "A") -> int:
    nv = Employee(code=f"NV-{ten}", full_name=f"Người {ten}")
    db.add(nv)
    db.commit()
    return nv.id


def _luot(db, kho, emp: int, mat: bytes, *, gui: bool = True, **them) -> int:
    """Lượt chấm có ảnh đang chờ so; byte trong ảnh là thứ `Doc` giả nhận ra."""
    khoa = f"cham-cong-anh/{emp}/{len(list(kho.liet_ke()))}_mat.jpg"
    kho.save(khoa, mat)
    luot = AttendanceLog(employee_id=emp, check_type="in", anh_url=f"/api/files/{khoa}",
                         mat_ket_qua=MAT_CHO, **them)
    db.add(luot)
    db.flush()
    if gui:
        hang_doi.gui(db, HANG, {"log_id": luot.id})
    db.commit()
    return luot.id


def _mau(db, kho, emp: int, mat: bytes, vector: list[float] | None, nguon: str = MAU_TU_DONG) -> None:
    khoa = f"cham-cong-mau/{emp}/mau.jpg"
    kho.save(khoa, mat)
    db.add(EmployeeKhuonMat(employee_id=emp, anh_url=f"/api/files/{khoa}", nguon=nguon,
                            vector=None if vector is None else so_khop.dong_goi(vector)))
    db.commit()


class Doc:
    """`doc_mat` giả: tra theo byte của ảnh."""

    def __init__(self, bang: dict[bytes, list[float] | None]):
        self.bang = bang
        self.da_doc: list[bytes] = []

    def __call__(self, jpeg: bytes) -> KetQuaDoc:
        self.da_doc.append(jpeg)
        v = self.bang[jpeg]
        return KetQuaDoc(vector=v, ly_do=None if v is not None else "khong_thay_mat")


def _xem(db, log_id: int) -> AttendanceLog:
    db.expire_all()
    return db.get(AttendanceLog, log_id)


def _cac_mau(db) -> list[EmployeeKhuonMat]:
    db.expire_all()
    return db.query(EmployeeKhuonMat).all()


def _con_viec(db) -> bool:
    return bool(hang_doi._hang.get(HANG))


def _hien_lai() -> None:
    """Giả như đã hết thời gian ẩn."""
    for v in hang_doi._hang.get(HANG, []):
        v["hien_luc"] = 0.0


def test_hang_trong_thi_khong_lam_gi(db, kho):
    assert xu_ly.xu_ly_mot_viec(db, Doc({})) is False


def test_luot_dau_thanh_anh_mau_chep_rieng(db, kho):
    a = _nv(db)
    luot = _luot(db, kho, a, b"a1")
    assert xu_ly.xu_ly_mot_viec(db, Doc({b"a1": GOC})) is True
    assert _xem(db, luot).mat_ket_qua == MAT_DUNG
    [mau] = _cac_mau(db)
    assert (mau.employee_id, mau.nguon, mau.log_id) == (a, MAU_TU_DONG, luot)
    assert mau.anh_url.startswith(f"/api/files/cham-cong-mau/{a}/")
    assert (kho.root / key_from_url(mau.anh_url)).read_bytes() == b"a1"
    assert so_khop.mo_goi(mau.vector) == pytest.approx(GOC)
    assert not _con_viec(db)


def test_ghi_dung_ket_qua_va_ten_nguoi_giong(db, kho):
    a, b = _nv(db, "A"), _nv(db, "B")
    _mau(db, kho, a, b"ma", GOC)
    _mau(db, kho, b, b"mb", truc(5))
    luot = _luot(db, kho, a, b"x")
    assert xu_ly.xu_ly_mot_viec(db, Doc({b"x": truc(5)})) is True
    dong = _xem(db, luot)
    assert (dong.mat_ket_qua, dong.mat_giong_employee_id) == (MAT_KHONG_DUNG, b)
    assert dong.mat_diem == pytest.approx(0.0)


def test_khong_thay_mat_thi_khong_ro_va_khong_tao_mau(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": None}))
    assert _xem(db, luot).mat_ket_qua == MAT_KHONG_RO
    assert _cac_mau(db) == []


def test_cung_viec_hai_lan_chi_mot_mau(db, kho):
    luot = _luot(db, kho, _nv(db), b"a1")
    hang_doi.gui(db, HANG, {"log_id": luot})
    db.commit()
    doc = Doc({b"a1": GOC})
    assert xu_ly.xu_ly_mot_viec(db, doc) is True
    assert xu_ly.xu_ly_mot_viec(db, doc) is True
    assert _xem(db, luot).mat_ket_qua == MAT_DUNG
    assert len(_cac_mau(db)) == 1
    assert len([k for k, _ in kho.liet_ke() if k.startswith("cham-cong-mau/")]) == 1


def test_hai_luot_lien_nhau_cua_mot_nguoi(db, kho):
    a = _nv(db)
    mot, hai = _luot(db, kho, a, b"a1"), _luot(db, kho, a, b"a2")
    doc = Doc({b"a1": GOC, b"a2": vec(0.9)})
    xu_ly.xu_ly_mot_viec(db, doc)
    xu_ly.xu_ly_mot_viec(db, doc)
    assert (_xem(db, mot).mat_ket_qua, _xem(db, hai).mat_ket_qua) == (MAT_DUNG, MAT_DUNG)
    assert [m.log_id for m in _cac_mau(db)] == [mot]


def test_tien_trinh_khac_tao_mau_truoc_thi_lam_lai(db, kho, monkeypatch):
    """Hai tiến trình cùng thấy "chưa có mẫu": bên chậm đụng khoá duy nhất, việc hiện lại và so thật."""
    a = _nv(db)
    luot = _luot(db, kho, a, b"a2")
    _mau(db, kho, a, b"ma", GOC)
    that = xu_ly._mau_cua
    monkeypatch.setattr(xu_ly, "_mau_cua", lambda db_, emp: None)
    doc = Doc({b"a2": vec(0.9)})
    xu_ly.xu_ly_mot_viec(db, doc)
    assert _xem(db, luot).mat_ket_qua == MAT_CHO and _con_viec(db)
    assert len([k for k, _ in kho.liet_ke() if k.startswith("cham-cong-mau/")]) == 1  # bản chép thừa đã xoá
    monkeypatch.setattr(xu_ly, "_mau_cua", that)
    _hien_lai()
    xu_ly.xu_ly_mot_viec(db, doc)
    assert _xem(db, luot).mat_ket_qua == MAT_DUNG
    assert len(_cac_mau(db)) == 1


def test_luot_bi_bo_khong_thanh_mau(db, kho):
    luot = _luot(db, kho, _nv(db), b"a1", bo_luc=datetime.now(timezone.utc), bo_ly_do="nhầm")
    xu_ly.xu_ly_mot_viec(db, Doc({b"a1": GOC}))
    assert _xem(db, luot).mat_ket_qua == MAT_DUNG
    assert _cac_mau(db) == []


def test_luot_da_xoa_thi_bo_viec(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")
    db.delete(db.get(AttendanceLog, luot))
    db.commit()
    doc = Doc({})
    assert xu_ly.xu_ly_mot_viec(db, doc) is True
    assert doc.da_doc == [] and not _con_viec(db)


def test_luot_mat_anh_thi_bo_viec(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")
    db.get(AttendanceLog, luot).anh_url = None
    db.commit()
    doc = Doc({})
    assert xu_ly.xu_ly_mot_viec(db, doc) is True
    assert doc.da_doc == [] and not _con_viec(db)
    assert _xem(db, luot).mat_ket_qua == MAT_CHO


def test_anh_bi_xoa_trong_luc_so_thi_khong_ghi(db, kho):
    luot = _luot(db, kho, _nv(db), b"a1")

    def doc(jpeg):
        db.query(AttendanceLog).filter(AttendanceLog.id == luot).update({"anh_url": None})
        return KetQuaDoc(vector=GOC, ly_do=None)

    xu_ly.xu_ly_mot_viec(db, doc)
    assert _xem(db, luot).mat_ket_qua == MAT_CHO
    assert _cac_mau(db) == [] and not _con_viec(db)


def test_loi_doc_mat_den_lan_thu_tu_thi_cat_di(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")

    def hong(jpeg):
        raise RuntimeError("mô hình hỏng")

    for _ in range(3):
        assert xu_ly.xu_ly_mot_viec(db, hong) is True
        assert _con_viec(db) and _xem(db, luot).mat_ket_qua == MAT_CHO
        _hien_lai()
    xu_ly.xu_ly_mot_viec(db, hong)
    assert not _con_viec(db)
    assert _xem(db, luot).mat_ket_qua == MAT_LOI


def test_kho_anh_chet_thi_de_viec_hien_lai(db, kho, monkeypatch):
    """Kho chết lâu bao nhiêu cũng không kết luận; kho sống lại thì so bù."""
    luot = _luot(db, kho, _nv(db), b"a1")
    that = kho.open_stream

    def chet(khoa):
        raise ConnectionError("kho tệp không trả lời")

    monkeypatch.setattr(kho, "open_stream", chet)
    for _ in range(6):
        assert xu_ly.xu_ly_mot_viec(db, Doc({})) is False  # False: người gọi nghỉ một nhịp
        _hien_lai()
    assert _con_viec(db) and _xem(db, luot).mat_ket_qua == MAT_CHO
    monkeypatch.setattr(kho, "open_stream", that)
    xu_ly.xu_ly_mot_viec(db, Doc({b"a1": GOC}))
    assert _xem(db, luot).mat_ket_qua == MAT_DUNG and not _con_viec(db)


def test_khong_ghi_duoc_anh_mau_thi_de_viec_hien_lai(db, kho, monkeypatch):
    luot = _luot(db, kho, _nv(db), b"a1")

    def chet(*a, **k):
        raise ConnectionError("kho tệp không ghi được")

    monkeypatch.setattr(kho, "save", chet)
    assert xu_ly.xu_ly_mot_viec(db, Doc({b"a1": GOC})) is False
    assert _con_viec(db) and _xem(db, luot).mat_ket_qua == MAT_CHO
    assert _cac_mau(db) == []


def test_tep_anh_khong_con_thi_loi_khong_nhan(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")
    kho.delete(key_from_url(db.get(AttendanceLog, luot).anh_url))
    xu_ly.xu_ly_mot_viec(db, Doc({}))
    assert _xem(db, luot).mat_ket_qua == MAT_LOI and not _con_viec(db)


def test_mau_nhan_su_chon_duoc_tinh_vector_truoc_khi_so(db, kho):
    a = _nv(db)
    _mau(db, kho, a, b"ma", None, nguon=MAU_NHAN_SU)
    truoc = _cac_mau(db)[0].updated_at
    luot = _luot(db, kho, a, b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"ma": truc(5), b"x": GOC}))
    assert _xem(db, luot).mat_ket_qua == MAT_KHONG_DUNG
    [mau] = _cac_mau(db)
    assert so_khop.mo_goi(mau.vector) == pytest.approx(truc(5))
    assert (mau.nguon, mau.updated_at) == (MAU_NHAN_SU, truoc)


def test_mau_nhan_su_khong_thay_mat_thi_khong_ghi_de(db, kho):
    a = _nv(db)
    _mau(db, kho, a, b"ma", None, nguon=MAU_NHAN_SU)
    url = _cac_mau(db)[0].anh_url
    luot = _luot(db, kho, a, b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"ma": None, b"x": GOC}))
    assert _xem(db, luot).mat_ket_qua == MAT_DUNG
    [mau] = _cac_mau(db)
    assert (mau.anh_url, mau.vector, mau.nguon) == (url, None, MAU_NHAN_SU)


def test_gui_lai_luot_cho_qua_mot_gio(db, kho):
    a = _nv(db)
    bay_gio = datetime.now(timezone.utc)
    cu = _luot(db, kho, a, b"cu", gui=False, checked_at=bay_gio - timedelta(hours=2))
    _luot(db, kho, a, b"moi", gui=False, checked_at=bay_gio - timedelta(minutes=10))
    da_so = _luot(db, kho, a, b"so", gui=False, checked_at=bay_gio - timedelta(hours=2))
    db.get(AttendanceLog, da_so).mat_ket_qua = MAT_DUNG
    db.commit()
    assert xu_ly.gui_lai_luot_ket(db) == 1
    viec = hang_doi.lay(db, HANG)
    assert viec.noi_dung == {"log_id": cu}
    assert hang_doi.lay(db, HANG) is None


def test_co_tat_thi_nam_cho_khong_nap_mo_hinh(monkeypatch):
    from app.config import settings
    from app.khuon_mat import chay

    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(chay.mo_hinh, "nap", lambda: pytest.fail("cờ tắt mà vẫn nạp mô hình"))
    monkeypatch.setattr(chay.xu_ly, "xu_ly_mot_viec", lambda *a: pytest.fail("cờ tắt mà vẫn lấy việc"))
    cho = []

    class Dung:
        def is_set(self):
            return bool(cho)

        def wait(self, giay=None):
            cho.append(giay)

    chay.chay(Dung())
    assert len(cho) == 1


def test_web_va_ci_khong_can_opencv():
    import app.khuon_mat.chay  # noqa: F401

    assert "cv2" not in sys.modules
