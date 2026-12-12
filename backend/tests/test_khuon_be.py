"""Danh mục Khuôn (khai báo lưu trữ) — CRUD nhẹ + xử lý TRÙNG MÃ do xóa mềm.

Mirror test_kho_hang: mã KB-#### sinh ngầm, xóa mềm giữ `ma` (unique) → create() tái
dùng đúng hàng khi mã trùng thay vì 409. Self-contained in-memory DB.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
import app.models  # noqa: F401 — đăng ký metadata mọi bảng
from app.repositories.khuon_be_repo import KhuonBeRepository
from app.services.khuon_be_service import (
    KhuonBeDuplicate,
    KhuonBeService,
    KhuonBeValidationError,
)


@pytest.fixture
def loai_cu(monkeypatch):
    """Cho phép TẠO dòng mang loại đã gỡ (ép kim / khung lụa, gỡ 01/10/2026) — để dựng dữ liệu CŨ
    mà các test lọc/đếm theo loại cần. Production chỉ còn nhận `khuon_be` khi gán mới."""
    monkeypatch.setattr("app.services.khuon_be_service.LOAI_KHUON", ("khuon_be", "khuon_ep", "khung_lua"))


def _svc():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    return db, KhuonBeService(KhuonBeRepository(db))


def test_create_and_validate():
    db, svc = _svc()
    k = svc.create(dict(ma="KB-0001", ten="Khuôn hộp bánh A"))
    assert k.id and k.ma == "KB-0001" and k.active is True
    with pytest.raises(KhuonBeValidationError):            # thiếu tên
        svc.create(dict(ma="KB-0002", ten=""))


def test_khong_con_so_ke_va_tinh_trang(client):
    """Chủ dự án bỏ hẳn hai ô này (11/12/2026): API không nhận, không trả, không lọc theo chúng."""
    from tests.test_danh_muc_http_contract import _admin

    h = _admin(client)
    r = client.post("/api/khuon-be", headers=h, json={
        "ten": "ZZ Dao gọn", "so_ke": "Kệ B3", "tinh_trang": "hong"})
    assert r.status_code == 201, r.text
    ds = client.get("/api/khuon-be?q=zz%20dao&so_ke=khong-co&tinh_trang=dang_dung", headers=h).json()
    assert ds["total"] == 1
    for dong in (r.json(), ds["items"][0]):
        assert "so_ke" not in dong and "tinh_trang" not in dong
    assert set(ds["dem"]) <= {"khach_hang_id", "ngay_tao", "trang_thai"}
    # Ô tìm không còn quét số kệ.
    assert client.get("/api/khuon-be?q=b3", headers=h).json()["total"] == 0


def test_ma_auto_generated_when_blank():
    db, svc = _svc()
    a = svc.create(dict(ten="Khuôn 1"))                    # không truyền mã → tự sinh
    b = svc.create(dict(ma="", ten="Khuôn 2"))            # mã rỗng cũng tự sinh
    assert a.ma == "KB-0001" and b.ma == "KB-0002"


def test_ma_auto_skips_soft_deleted_gap():
    db, svc = _svc()
    a = svc.create(dict(ten="Khuôn 1"))                    # KB-0001
    b = svc.create(dict(ten="Khuôn 2"))                    # KB-0002
    svc.update(b.id, dict(ten="Khuôn 2", active=False))   # xóa mềm KB-0002
    c = svc.create(dict(ten="Khuôn 3"))                   # phải là KB-0003, KHÔNG tái dùng 0002
    assert a.ma == "KB-0001" and c.ma == "KB-0003"


def test_duplicate_active_blocks():
    db, svc = _svc()
    svc.create(dict(ma="KB-0001", ten="Khuôn A"))
    with pytest.raises(KhuonBeDuplicate):                  # trùng khuôn đang hoạt động → chặn
        svc.create(dict(ma="kb-0001", ten="Khuôn khác"))  # (không phân biệt hoa/thường)


def test_soft_deleted_ma_reused_not_duplicate():
    db, svc = _svc()
    a = svc.create(dict(ma="KB-0001", ten="Khuôn cũ", ghi_chu="cũ"))
    svc.update(a.id, dict(ma="KB-0001", ten="Khuôn cũ", active=False))  # xóa mềm (như UI)

    # Tạo lại đúng mã đã xóa mềm → KHÔNG 409, tái dùng chính hàng đó (cùng id).
    b = svc.create(dict(ma="KB-0001", ten="Khuôn mới", ghi_chu="mới"))
    assert b.id == a.id                                    # cùng 1 hàng, không đẻ hàng rác
    assert b.active is True
    assert b.ten == "Khuôn mới" and b.ghi_chu == "mới"

    rows, total = svc.list(active=True)                   # chỉ 1 khuôn active, không nhân đôi
    assert total == 1 and rows[0].id == a.id


def _khach(db, code: str, name: str) -> int:
    from app.models.customer import Customer

    k = Customer(code=code, name=name)
    db.add(k)
    db.flush()
    return k.id


def test_search_theo_ten_va_ma():
    """Ô tìm quét MÃ · TÊN ấn phẩm."""
    db, svc = _svc()
    svc.create(dict(ten="Khuôn hộp Minh Long"))
    svc.create(dict(ten="Khuôn tem"))
    rows, total = svc.list(q="minh long")
    assert total == 1 and rows[0].ten == "Khuôn hộp Minh Long"
    rows2, total2 = svc.list(q="kb-0002")
    assert total2 == 1 and rows2[0].ten == "Khuôn tem"


def test_search_theo_ten_khach(loai_cu):
    """Ô tìm quét cả TÊN KHÁCH (chủ yêu cầu 18/09/2026) — qua FK `khach_hang_id`, không phải cột
    chuỗi `khach_hang` cũ (đã gỡ ở mg `0202`). Gõ tên khách ra MỌI khuôn của khách đó, và số trên
    chip đếm theo đúng ô tìm ấy."""
    db, svc = _svc()
    ml = _khach(db, "KH-ML", "Cty Thuc pham Minh Long")
    hh = _khach(db, "KH-HH", "Cty Hai Ha")
    svc.create(dict(ten="Dao hộp bánh", khach_hang_id=ml, loai="khuon_be"))
    svc.create(dict(ten="Khung nhãn", khach_hang_id=ml, loai="khung_lua"))
    svc.create(dict(ten="Dao hộp kẹo", khach_hang_id=hh, loai="khuon_be"))
    svc.create(dict(ten="Khuôn chưa gán khách"))

    rows, total = svc.list(q="minh long")
    assert total == 2 and {r.ten for r in rows} == {"Dao hộp bánh", "Khung nhãn"}
    # Khớp tên khách HOẶC tên khuôn — "cty" chỉ nằm ở tên khách, ra khuôn của cả hai khách.
    assert svc.list(q="cty")[1] == 3
    assert svc.dem_theo_loai(q="minh long") == {"khuon_be": 1, "khung_lua": 1}


def test_chip_loai_dem_theo_loc_nang_cao(loai_cu):
    """Chip lọc theo LOẠI; lọc theo khách ghép VÀ với chip.

    Số trên chip đếm DƯỚI lọc khách — lọc khách X rồi mà chip vẫn khoe số của cả kho thì bấm
    vào ra ít hơn số hứa. Nhưng chip KHÔNG tự lọc theo chính nó: router bỏ `loai` ra trước khi đếm.
    """
    db, svc = _svc()
    ml = _khach(db, "KH-ML", "Minh Long")
    hh = _khach(db, "KH-HH", "Hai Ha")
    svc.create(dict(ten="A", khach_hang_id=ml, loai="khuon_be"))
    svc.create(dict(ten="B", khach_hang_id=ml, loai="khuon_ep"))
    svc.create(dict(ten="C", khach_hang_id=ml, loai="khuon_be"))
    svc.create(dict(ten="D", khach_hang_id=hh, loai="khuon_be"))

    assert svc.dem_theo_loai() == {"khuon_be": 3, "khuon_ep": 1}
    assert svc.dem_theo_loai(khach_hang_id=ml) == {"khuon_be": 2, "khuon_ep": 1}

    rows, total = svc.list(loai="khuon_be", khach_hang_id=hh)
    assert total == 1 and rows[0].ten == "D"


def test_api_loc_nhieu_tieu_chi(client, loai_cu):
    """Các bộ lọc đi được qua QUERY STRING của `GET /api/khuon-be`, không chỉ ở tầng service.

    Nền router danh mục ban đầu chỉ mở ĐÚNG MỘT bộ lọc riêng (`loc`); tham số lạ thì FastAPI bỏ
    qua im lặng — bảng không lọc mà cũng không báo lỗi. Test này canh `loc_them` còn được khai.
    """
    from tests.test_danh_muc_http_contract import _admin

    h = _admin(client)
    tao_kh = client.post("/api/customers", json={"name": "ZZ Minh Long"}, headers=h)
    assert tao_kh.status_code == 201, tao_kh.text
    ml = tao_kh.json()["customer"]["id"]
    for ten, loai in (("ZZ Dao A", "khuon_be"), ("ZZ Dao B", "khuon_be"), ("ZZ Ép C", "khuon_ep")):
        r = client.post("/api/khuon-be", headers=h, json={
            "ten": ten, "loai": loai, "khach_hang_id": ml})
        assert r.status_code == 201, r.text
    client.post("/api/khuon-be", headers=h, json={"ten": "ZZ Dao lạc", "loai": "khuon_be"})

    r = client.get(f"/api/khuon-be?loai=khuon_be&khach_hang_id={ml}", headers=h)
    assert r.status_code == 200, r.text
    assert {x["ten"] for x in r.json()["items"]} == {"ZZ Dao A", "ZZ Dao B"}
    # Chip loại đếm dưới lọc khách, không dưới chính chip `loai`.
    assert r.json()["facets"] == {"khuon_be": 2, "khuon_ep": 1}
    # Ô tìm theo tên khách.
    tim = client.get("/api/khuon-be?q=minh%20long", headers=h).json()
    assert {x["ten"] for x in tim["items"]} == {"ZZ Dao A", "ZZ Dao B", "ZZ Ép C"}


# --- Nối vào bước lệnh sản xuất (mg 0205, 16/08/2026) ---------------------------


def test_khach_va_loai_duoc_luu_va_loc_duoc(loai_cu):
    """Hai chiều lọc của ô chọn dao ở bước lệnh. Không lưu được thì ô chọn bày cả kho."""
    db, svc = _svc()
    a = svc.create(dict(ten="Dao bế hộp A", khach_hang_id=7, loai="khuon_be"))
    svc.create(dict(ten="Dao ép nhũ hộp A", khach_hang_id=7, loai="khuon_ep"))
    svc.create(dict(ten="Dao bế hộp B", khach_hang_id=9, loai="khuon_be"))

    db.expire_all()
    assert svc.get(a.id).khach_hang_id == 7 and svc.get(a.id).loai == "khuon_be"

    # Lọc từng chiều và cả hai chiều.
    assert svc.list(khach_hang_id=7)[1] == 2
    assert svc.list(loai="khuon_be")[1] == 2
    rows, total = svc.list(khach_hang_id=7, loai="khuon_ep")
    assert total == 1 and rows[0].ten == "Dao ép nhũ hộp A"


def test_loai_khong_hop_le_bi_chan():
    db, svc = _svc()
    with pytest.raises(KhuonBeValidationError):
        svc.create(dict(ten="Khuôn lạ", loai="khuon_dap_noi"))


def test_loai_da_go_khong_gan_moi_duoc_nhung_dong_cu_van_sua_duoc(monkeypatch):
    """Ép kim / khung lụa đã gỡ (01/10/2026): GÁN MỚI bị chặn, nhưng dòng cũ mang loại đó vẫn sửa
    được (đổi tên…) mà không ăn lỗi 'Loại khuôn không hợp lệ'."""
    db, svc = _svc()
    with pytest.raises(KhuonBeValidationError):
        svc.create(dict(ten="Khung lụa mới", loai="khung_lua"))
    monkeypatch.setattr("app.services.khuon_be_service.LOAI_KHUON", ("khuon_be", "khung_lua"))
    k = svc.create(dict(ten="Khung lụa hộp bánh A", loai="khung_lua"))
    monkeypatch.undo()
    svc.update(k.id, dict(ten="Khung lụa hộp bánh A (đổi tên)", loai="khung_lua"))
    assert svc.get(k.id).loai == "khung_lua"


# --- Bốn loại, kích thước, người phụ trách (12/12/2026, mg 0512) -----------------------


def test_bon_loai_deu_tao_duoc_va_co_nhan():
    from app.models.khuon_be import LOAI_KHUON, NHAN_LOAI_KHUON

    assert LOAI_KHUON == ("khuon_be", "khuon_be_noi", "khuon_ep", "fim")
    assert [NHAN_LOAI_KHUON[m] for m in LOAI_KHUON] == [
        "Khuôn bế đứt", "Khuôn bế nổi", "Khuôn ép kim", "FIM"]
    assert NHAN_LOAI_KHUON["khung_lua"] == "Khung lụa"      # dòng cũ vẫn đọc ra chữ
    db, svc = _svc()
    for loai in LOAI_KHUON:
        assert svc.create(dict(ten=f"Khuôn {loai}", loai=loai)).loai == loai


def test_kich_thuoc_de_trong_duoc_nhung_phai_lon_hon_0():
    db, svc = _svc()
    k = svc.create(dict(ten="Không đo"))
    assert k.dai_cm is None and k.rong_cm is None
    k = svc.create(dict(ten="Ép logo", loai="khuon_ep", dai_cm=5.1, rong_cm=9.3))
    assert float(k.dai_cm) == 5.1 and float(k.rong_cm) == 9.3
    for sai in (dict(dai_cm=0), dict(dai_cm=-1), dict(rong_cm=0), dict(rong_cm=-2.5)):
        with pytest.raises(KhuonBeValidationError):
            svc.create(dict(ten="Sai cỡ", **sai))


def test_chu_kich_thuoc():
    from decimal import Decimal

    from app.models.khuon_be import chu_kich_thuoc

    assert chu_kich_thuoc(Decimal("5.10"), Decimal("9.30")) == "5,1 × 9,3 cm"
    assert chu_kich_thuoc(20, 12.25) == "20 × 12,25 cm"
    assert chu_kich_thuoc(5.1, None) == "" and chu_kich_thuoc(None, None) == ""


def _tai_khoan(username: str, name: str, *, hoat_dong: bool = True) -> int:
    from app.db import SessionLocal
    from app.models.user import User

    db = SessionLocal()
    try:
        u = User(username=username, name=name, password_hash="x", is_active=hoat_dong)
        db.add(u)
        db.commit()
        return u.id
    finally:
        db.close()


def test_api_kich_thuoc_va_nguoi_phu_trach(client):
    from tests.test_danh_muc_http_contract import _admin

    h = _admin(client)
    binh = _tai_khoan("zz.binh", "ZZ Bình kỹ thuật")
    an = _tai_khoan("zz.an", "ZZ An kỹ thuật")
    _tai_khoan("zz.nghi", "ZZ Đã nghỉ", hoat_dong=False)

    ds = client.get("/api/khuon-be/nguoi-phu-trach", headers=h)
    assert ds.status_code == 200, ds.text
    ten = [x["ten"] for x in ds.json()]
    assert "ZZ Bình kỹ thuật" in ten and "ZZ Đã nghỉ" not in ten
    assert {"id": binh, "ten": "ZZ Bình kỹ thuật"} in ds.json()

    r = client.post("/api/khuon-be", headers=h, json={
        "ten": "ZZ Ép tết", "loai": "khuon_ep", "dai_cm": 5.1, "rong_cm": 9.3,
        "nguoi_phu_trach_id": binh, "lam_moi_lsx_id": 99})
    assert r.status_code == 201, r.text
    k = r.json()
    assert (k["dai_cm"], k["rong_cm"]) == (5.1, 9.3)
    assert k["nguoi_phu_trach_ten"] == "ZZ Bình kỹ thuật"
    client.post("/api/khuon-be", headers=h, json={"ten": "ZZ Dao trống"})

    assert client.post("/api/khuon-be", headers=h,
                       json={"ten": "ZZ Sai", "dai_cm": 0}).status_code == 422

    loc = client.get(f"/api/khuon-be?nguoi_phu_trach_id={binh}&kem_dem=true", headers=h).json()
    assert loc["total"] == 1 and loc["items"][0]["id"] == k["id"]
    assert {"value": str(binh), "nhan": "ZZ Bình kỹ thuật", "so": 1} in loc["dem"]["nguoi_phu_trach_id"]

    # `lam_moi_lsx_id` do máy chủ ghi lúc lệnh làm khuôn mới, API danh mục không nhận.
    from app.db import SessionLocal
    from app.models.khuon_be import KhuonBe

    db = SessionLocal()
    try:
        assert db.get(KhuonBe, k["id"]).lam_moi_lsx_id is None
    finally:
        db.close()

    # Đổi phụ trách: nhật ký ghi TÊN người.
    sua = client.put(f"/api/khuon-be/{k['id']}", headers=h, json={
        "ten": "ZZ Ép tết", "nguoi_phu_trach_id": an})
    assert sua.status_code == 200, sua.text
    assert sua.json()["nguoi_phu_trach_ten"] == "ZZ An kỹ thuật"
    nk = client.get(f"/api/nhat-ky-danh-muc/khuon_be/{k['id']}", headers=h)
    assert nk.status_code == 200, nk.text
    assert "Phụ trách" in nk.text and "ZZ Bình kỹ thuật" in nk.text and "ZZ An kỹ thuật" in nk.text
    assert "nguoi_phu_trach_id" not in nk.text and "lam_moi_lsx_id" not in nk.text
