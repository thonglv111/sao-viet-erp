"""Phiếu công nghệ in sẵn tên người dưới từng công đoạn (17/12/2026, chỉ In Hà Phương: bật cả
`san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`). Đọc chữ trên giấy bằng `_bat_chu` sẵn có."""
from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app.config import settings
from app.models.department import Department
from app.models.employee import Employee, EmployeeEvent, STATUS_ACTIVE, STATUS_RESIGNED
from app.models.leave import STATUS_APPROVED, LeaveRequest
from app.models.lsx import Lsx, LsxCongDoan
from app.models.san_xuat import CV_PHAT_HANH, SanXuatCongViec
from app.services.lenh_sx import ho_so, phieu_tung_nguoi
from app.services.san_xuat import nguoi_xuong

from tests.lenh_sx_fixtures import (  # noqa: F401
    NHA_GIA_CONG,
    admin,
    customer,
    lenh_dai,
    lenh_that,
    lenh_thue_ngoai,
    lsx_svc,
    orders,
    sale_own,
    sess,
)
from tests.test_lenh_sx_pdf import _bat_chu, _so_trang, _tok

CO = "san_xuat_tai_xuong,san_luong_tung_nguoi"


def _co(monkeypatch, gia_tri=CO):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", gia_tri)


@pytest.fixture
def hai_co(monkeypatch):
    _co(monkeypatch)


def _cvs(sess, lsx_id):
    return sess.query(SanXuatCongViec).filter_by(lsx_id=lsx_id).order_by(SanXuatCongViec.id).all()


def _to(sess, ten):
    d = Department(name=ten, code=ten[:20], la_san_xuat=True)
    sess.add(d)
    sess.flush()
    return d


def _nguoi(sess, to, ten, ma):
    e = Employee(code=ma, full_name=ten, department_id=to.id, status=STATUS_ACTIVE)
    sess.add(e)
    sess.flush()
    return e


def _gan_to(sess, lsx_id, to_theo_ten: dict):
    """Gán tổ cho công việc của từng bước (theo tên bước)."""
    buoc = {b.id: b.ten for b in sess.query(LsxCongDoan).filter_by(lsx_id=lsx_id)}
    for cv in _cvs(sess, lsx_id):
        to = to_theo_ten.get(buoc.get(cv.lsx_cong_doan_id))
        cv.department_id = to.id if to is not None else None
    for b in sess.query(LsxCongDoan).filter_by(lsx_id=lsx_id):
        to = to_theo_ten.get(b.ten)
        b.department_id = to.id if to is not None else None
    sess.commit()


def _in(client, seed_credentials, lsx_id, monkeypatch):
    giay = _bat_chu(monkeypatch)
    h = {"Authorization": f"Bearer {_tok(client, seed_credentials)}"}
    r = client.get(f"/api/lenh-san-xuat/{lsx_id}/phieu-cong-nghe.pdf", headers=h)
    assert r.status_code == 200, r.text
    return giay, r.content


def _ten_tren_giay(giay, ten_nguoi):
    """Thứ tự các tên người (bỏ mã xám đi kèm) theo lúc dựng ô."""
    bo_the = [o.split(" <font")[0] for o in giay.o]
    return [o for o in bo_the if o in ten_nguoi]


def test_so_dong_va_xep_hai_cot():
    assert [phieu_tung_nguoi.so_dong(n) for n in (0, 1, 4, 5, 13, 14, 16, 60)] == [3, 3, 3, 4, 8, 8, 9, 31]
    ds = [{"i": i} for i in range(13)]
    cap = phieu_tung_nguoi.xep_hai_cot(ds)
    assert len(cap) == 8
    assert [t["i"] for t, _ in cap] == list(range(8))
    assert [p["i"] if p else None for _, p in cap] == [8, 9, 10, 11, 12, None, None, None]


def test_ten_dung_thu_tu_nguoi_bay_san(client, seed_credentials, lenh_that, sess, monkeypatch, hai_co):
    to = _to(sess, "Tổ CTP giấy")
    ten = ["Nguyễn Văn An", "Trần Thị Bình", "Lê Văn Cường", "Phạm Thị Dung", "Nguyễn Văn An", "Hồ Văn Nghỉ"]
    emps = [_nguoi(sess, to, t, f"PG-{i}") for i, t in enumerate(ten)]
    hom_nay = date.today()
    sess.add(LeaveRequest(employee_id=emps[1].id, start_date=hom_nay, end_date=hom_nay, status=STATUS_APPROVED))
    emps[2].status, emps[2].resign_date = STATUS_RESIGNED, hom_nay - timedelta(days=3)
    sess.add(EmployeeEvent(employee_id=emps[2].id, event_type="resigned", field="status",
                           effective_date=hom_nay - timedelta(days=3), from_value=STATUS_ACTIVE,
                           to_value=STATUS_RESIGNED))
    _gan_to(sess, lenh_that, {"CTP": to})

    cv = next(c for c in _cvs(sess, lenh_that) if c.department_id == to.id)
    cho = [n["ho_ten"] for n in nguoi_xuong.nguoi_bay_san(
        sess, department_id=to.id, cong_viec_id=cv.id, ngay=hom_nay)]
    giay, _ = _in(client, seed_credentials, lenh_that, monkeypatch)
    assert _ten_tren_giay(giay, set(ten)) == cho
    assert "Trần Thị Bình" in cho and "Lê Văn Cường" not in cho          # nghỉ phép in, nghỉ việc không
    trung = [o for o in giay.o if o.startswith("Nguyễn Văn An <font")]
    assert len(trung) == 2 and "PG-0" in trung[0] and "PG-4" in trung[1]


def test_bai_chua_bat_dau_khong_to_va_thue_ngoai(
    client, seed_credentials, lenh_thue_ngoai, sess, monkeypatch, hai_co,
):
    to = _to(sess, "Tổ in thử")
    _nguoi(sess, to, "Đỗ Văn Giang", "PG-9")
    _gan_to(sess, lenh_thue_ngoai, {"In": to})
    assert all(c.trang_thai == CV_PHAT_HANH for c in _cvs(sess, lenh_thue_ngoai))

    giay, _ = _in(client, seed_credentials, lenh_thue_ngoai, monkeypatch)
    assert giay.o.count("Ngày làm") == 2                                   # CTP, In; cán màng thuê ngoài
    assert giay.o.count("Giao đi") == 1 and giay.o.count("Nhận về") == 1
    assert giay.o.count("Người làm") == 4                                  # 2 bảng × 2 nửa
    assert "Đỗ Văn Giang" in giay.o
    assert any(NHA_GIA_CONG.split()[-1] in o for o in giay.o)
    chu = " ".join(giay.o)
    for bo in ("Bắt đầu", "Xong", "Số đạt", "Số hỏng", "Người làm ký", "Bước sau nhận ký"):
        assert bo not in chu, bo
    assert any(o.startswith("Sản lượng (") and "_" not in o for o in giay.o)


@pytest.mark.parametrize("so_nguoi,chia", [(60, False), (80, True), (150, True)])
def test_to_dong_khong_loi_va_khong_sot_ai(
    client, seed_credentials, lenh_that, sess, monkeypatch, hai_co, so_nguoi, chia,
):
    """60 người (31 dòng) còn vừa một trang; từ 80 người khối dài hơn trang thì tự chia theo dòng."""
    to = _to(sess, "Tổ đông")
    ten = [f"Công Nhân {i:03d}" for i in range(so_nguoi)]
    for i, t in enumerate(ten):
        _nguoi(sess, to, t, f"D-{i:03d}")
    _gan_to(sess, lenh_that, {"In": to})
    giay, pdf = _in(client, seed_credentials, lenh_that, monkeypatch)
    assert _so_trang(pdf) > 1
    assert sorted(_ten_tren_giay(giay, set(ten))) == ten
    assert any("tiếp theo" in o for o in giay.o) is chia


def test_lenh_40_cong_doan_moi_trang_du_dau_trang(client, seed_credentials, lenh_dai, monkeypatch, hai_co):
    giay, pdf = _in(client, seed_credentials, lenh_dai, monkeypatch)
    n = _so_trang(pdf)
    assert n > 1
    assert giay.qr_trang == list(range(1, n + 1))
    assert len([s for s in giay.canvas if s.startswith("Phiên bản ")]) == n
    assert giay.o.count("Ngày làm") == 40


@pytest.mark.parametrize("so_nguoi", range(2, 40, 3))
def test_dai_khau_di_cung_buoc_dau(
    client, seed_credentials, lenh_that, sess, monkeypatch, hai_co, so_nguoi,
):
    """Nhiều cỡ tổ ở bước đầu dịch chỗ còn lại của trang: dải khâu của bước sau luôn cùng trang với nó."""
    from reportlab.platypus import Paragraph

    buoc = {b.ten: b for b in sess.query(LsxCongDoan).filter_by(lsx_id=lenh_that)}
    buoc["CTP"].nhom, buoc["In"].nhom, buoc["Đóng gói"].nhom = "prepress", "print", "finishing"
    to = _to(sess, "Tổ co giãn")
    for i in range(so_nguoi):
        _nguoi(sess, to, f"Người {i:02d}", f"CG-{i:02d}")
    _gan_to(sess, lenh_that, {"CTP": to, "In": to, "Đóng gói": to})

    trang: dict[str, list[int]] = {}
    ve = Paragraph.drawOn

    def bat(self, canvas, x, y, *a, **k):
        trang.setdefault(self.text, []).append(canvas.getPageNumber())
        return ve(self, canvas, x, y, *a, **k)

    monkeypatch.setattr(Paragraph, "drawOn", bat)
    _in(client, seed_credentials, lenh_that, monkeypatch)
    assert trang["Trước In"][0] == trang["CTP"][0]
    assert trang["Gia công sau in"][0] == trang["Đóng gói"][0]
    assert trang["In"][0] == trang["In"][1]                                # dải "In" và bước "In"


def test_du_chu_voi_ten_dai_nhieu_vat_tu(client, seed_credentials, lenh_that, sess, monkeypatch, hai_co):
    to = _to(sess, "Tổ tên dài")
    dai = "Nguyễn Hoàng Phương Thảo Nguyên Anh Thư"
    _nguoi(sess, to, dai, "TD-1")
    lsx = sess.get(Lsx, lenh_that)
    lsx.ten = "Hộp cứng bồi sóng in bốn màu cán mờ ép kim phủ UV định hình " * 2
    lsx.is_rush = True
    _gan_to(sess, lenh_that, {"CTP": to})
    giay, pdf = _in(client, seed_credentials, lenh_that, monkeypatch)
    assert dai in giay.o
    assert "GẤP" in giay.canvas
    assert not any(re.search(r"\d\s*(đ|₫|VNĐ)(?!\w)", o) for o in giay.o + giay.canvas)     # không số tiền nào
    h = {"Authorization": f"Bearer {_tok(client, seed_credentials)}"}
    truoc = client.get(f"/api/lenh-san-xuat/{lenh_that}", headers=h).json()["phien_ban"]
    assert truoc == 1
    assert "to_id" not in client.get(f"/api/lenh-san-xuat/{lenh_that}", headers=h).text
    assert all("to_id" in n for n in ho_so.ho_so(
        sess, lenh_that, sale_ids=None, chi_khoi={"routing"})["routing"]["nodes"])


@pytest.mark.parametrize("co", ["san_xuat_tai_xuong", "san_luong_tung_nguoi", ""])
def test_tat_mot_co_thi_phieu_cu(client, seed_credentials, lenh_that, monkeypatch, co):
    _co(monkeypatch, co)
    giay, _ = _in(client, seed_credentials, lenh_that, monkeypatch)
    for cot in ("Bắt đầu", "Xong", "Số đạt", "Số hỏng", "Người làm ký", "Bước sau nhận ký"):
        assert cot in giay.o
    assert "Ngày làm" not in giay.o


@pytest.mark.parametrize("stt", [10, 40, 99])
def test_so_cong_doan_nhieu_chu_so_khong_gay_dong(stt):
    """Cột số chỉ 7 mm: "10" từng gãy thành "1" trên "0"."""
    from app.services.pdf_font import dang_ky_font

    dang_ky_font()
    cao = lambda n: phieu_tung_nguoi._dau_tiep(n, "Bế").wrap(179 * 72 / 25.4, 1000)[1]  # noqa: E731
    assert cao(stt) == cao(1)


_DON_VI = ["tờ in", "cuốn", "chiếc", "thùng", "quyển", "tờ nguyên", "thành phẩm", "bản kẽm"]


@pytest.mark.parametrize("don_vi", _DON_VI)
def test_dau_cot_khong_de_vach(don_vi):
    """Đơn vị ngắn nằm một dòng như mẫu; đơn vị dài thì hàng đầu cột tự cao theo chữ."""
    from app.services.pdf_font import dang_ky_font

    dang_ky_font()
    dong, cao = phieu_tung_nguoi._dong_nguoi([])
    bang = phieu_tung_nguoi._bang_nguoi(don_vi, dong, cao)
    bang.wrap(179 * 72 / 25.4, 10000)
    hang = bang._rowHeights[0]
    for i, o in enumerate(bang._cellvalues[0]):
        le = phieu_tung_nguoi._LE_SL if i % 3 == 1 else phieu_tung_nguoi._DEM
        chu = o.wrap(phieu_tung_nguoi._COT[i] - 2 * le, 1000)[1]
        assert chu <= hang + 0.01
        if don_vi in ("tờ in", "cuốn", "chiếc", "thùng", "quyển"):
            assert len(o.blPara.lines) == 1


def test_150_nguoi_don_vi_dai_du_ten(client, seed_credentials, lenh_that, sess, monkeypatch, hai_co):
    to = _to(sess, "Tổ đông")
    ten = [f"Công Nhân {i:03d}" for i in range(150)]
    for i, t in enumerate(ten):
        _nguoi(sess, to, t, f"D-{i:03d}")
    _gan_to(sess, lenh_that, {"In": to})
    for cd in sess.query(LsxCongDoan).filter(LsxCongDoan.lsx_id == lenh_that):
        cd.don_vi_vao = cd.don_vi_ra = "thành phẩm"
    sess.commit()
    giay, pdf = _in(client, seed_credentials, lenh_that, monkeypatch)
    assert sorted(_ten_tren_giay(giay, set(ten))) == ten
    assert any("thành phẩm" in o for o in giay.o)
