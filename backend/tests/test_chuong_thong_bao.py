"""Quả chuông thanh đầu: đếm chưa xem gộp kênh, lọc quyền/phạm vi như chấm đỏ, đọc theo kênh,
đánh dấu hết, câu chữ không lộ mã thô, gộp bảng cũ."""
from app.db import SessionLocal
from app.models.role import SCOPE_ALL, SCOPE_DEPARTMENT
from app.repositories.notification_repo import NotificationRepository
from app.services.thong_bao_man import bao

from .test_quotation_approval import _h, _role_token, _seed_ptg, _token
from .thong_bao_helpers import da_xem, dang_nhap, phong_id, tao_nguoi, tom_tat


def _chuong(client, h) -> dict:
    r = client.get("/api/module-notifications/chuong", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _bao(**kw) -> None:
    db = SessionLocal()
    try:
        bao(db, **kw)
    finally:
        db.close()


def test_dem_gop_moi_kenh_va_loc_theo_quyen(client):
    _token(client)
    a = tao_nguoi("chuong_a", {"bao_gia": dict(can_read=True, scope=SCOPE_ALL), "kho": dict(can_read=True, scope=SCOPE_ALL)})
    tao_nguoi("chuong_b", {"bao_gia": dict(can_read=True, scope=SCOPE_ALL)})
    ha, hb = dang_nhap(client, "chuong_a"), dang_nhap(client, "chuong_b")
    _bao(kenh="bao_gia", loai="bao_gia_quyet_dinh", actor_id=None, ma="BG26-0001")
    _bao(kenh="kho", loai="kho_yeu_cau_moi", actor_id=None, ma="XK-1")
    _bao(kenh="kho", loai="loai_la_chua_co_nhan", actor_id=None)
    assert _chuong(client, ha)["chua_xem"] == 3  # hai kênh gộp thành một số
    assert _chuong(client, hb)["chua_xem"] == 1  # không có quyền Kho thì không thấy hai dòng kho
    assert client.get("/api/module-notifications/chuong/dem", headers=ha).json() == {"chua_xem": 3}
    assert a  # id dùng ở ca dưới


def test_dong_cau_chu_tieng_viet_khong_in_ma_tho(client):
    _token(client)
    tao_nguoi("chuong_c", {"bao_gia": dict(can_read=True, scope=SCOPE_ALL), "kho": dict(can_read=True, scope=SCOPE_ALL)})
    h = dang_nhap(client, "chuong_c")
    ng = tao_nguoi("chuong_lam", {"bao_gia": dict(can_read=True, scope=SCOPE_ALL)})
    _bao(kenh="bao_gia", loai="bao_gia_cho_duyet", actor_id=ng, ma="BG26-0039")
    _bao(kenh="kho", loai="loai_la_chua_co_nhan", actor_id=None)
    dong = {d["cau"]: d for d in _chuong(client, h)["dong"]}
    assert "Trình duyệt báo giá BG26-0039" in dong
    assert dong["Trình duyệt báo giá BG26-0039"]["nguoi_lam"] == "chuong_lam"  # tên từ tài khoản
    assert dong["Trình duyệt báo giá BG26-0039"]["chua_xem"] is True
    assert "Có việc mới ở Kho" in dong  # loại chưa có nhãn: câu chung theo kênh
    for d in dong:
        assert "_" not in d and "loai_la_chua" not in d


def test_pham_vi_phong_va_o_quyen_nhu_cham_do(client):
    _token(client)
    tao_nguoi("duyet_phong_a", {"bao_gia": dict(can_read=True, can_approve_exception=True,
                                                scope=SCOPE_DEPARTMENT)}, phong="Phòng chuông A")
    tao_nguoi("khong_o_duyet", {"bao_gia": dict(can_read=True, scope=SCOPE_DEPARTMENT)},
              phong="Phòng chuông A")
    ha, hk = dang_nhap(client, "duyet_phong_a"), dang_nhap(client, "khong_o_duyet")
    _bao(kenh="bao_gia", loai="bao_gia_cho_duyet", actor_id=None, quyen="approve_exception",
         phong_id=phong_id("Phòng chuông B"), ma="BG-B")
    assert _chuong(client, ha)["chua_xem"] == 0  # phòng khác ngoài phạm vi
    _bao(kenh="bao_gia", loai="bao_gia_cho_duyet", actor_id=None, quyen="approve_exception",
         phong_id=phong_id("Phòng chuông A"), ma="BG-A")
    assert _chuong(client, ha)["chua_xem"] == 1
    assert _chuong(client, hk)["chua_xem"] == 0  # thiếu ô Duyệt
    # Khớp chấm đỏ: cùng luật, không có luật thứ hai.
    assert ("bao_gia" in tom_tat(client, ha)) and ("bao_gia" not in tom_tat(client, hk))


def test_doc_theo_kenh_giam_so_va_danh_dau_het(client):
    _token(client)
    tao_nguoi("chuong_d", {"bao_gia": dict(can_read=True, scope=SCOPE_ALL), "kho": dict(can_read=True, scope=SCOPE_ALL)})
    h = dang_nhap(client, "chuong_d")
    _bao(kenh="bao_gia", loai="bao_gia_quyet_dinh", actor_id=None, ma="BG1")
    _bao(kenh="bao_gia", loai="bao_gia_quyet_dinh", actor_id=None, ma="BG2")
    _bao(kenh="kho", loai="kho_yeu_cau_moi", actor_id=None, ma="K1")
    assert _chuong(client, h)["chua_xem"] == 3
    da_xem(client, h, "bao_gia")  # mở màn Báo giá: chấm kênh tắt, số chuông giảm cùng lúc
    c = _chuong(client, h)
    assert c["chua_xem"] == 1 and "bao_gia" not in tom_tat(client, h)
    assert [d["chua_xem"] for d in c["dong"] if d["dich"]["kenh"] == "bao_gia"] == [False, False]
    _bao(kenh="bao_gia", loai="bao_gia_quyet_dinh", actor_id=None, ma="BG3")
    assert _chuong(client, h)["chua_xem"] == 2
    r = client.post("/api/module-notifications/chuong/danh-dau-het", headers=h)
    assert r.status_code == 204
    assert _chuong(client, h)["chua_xem"] == 0 and tom_tat(client, h) == {}


def test_khong_dem_dong_chinh_minh_gay_ra_va_dich_danh(client):
    _token(client)
    u = tao_nguoi("chuong_e", {"kho": dict(can_read=True, scope=SCOPE_ALL)})
    h = dang_nhap(client, "chuong_e")
    _bao(kenh="kho", loai="kho_yeu_cau_moi", actor_id=u, ma="K9")
    assert _chuong(client, h)["chua_xem"] == 0
    _bao(kenh="kho", loai="kho_phan_hoi", actor_id=None, nguoi_nhan=u, ma="K9")  # đích danh
    assert _chuong(client, h)["chua_xem"] == 1


def test_gop_bang_cu_va_bo_tin_yeu_cau_trung(client):
    _token(client)
    u = tao_nguoi("chuong_f", {"kho": dict(can_read=True, scope=SCOPE_ALL)})
    h = dang_nhap(client, "chuong_f")
    db = SessionLocal()
    try:
        repo = NotificationRepository(db)
        repo.add(user_id=u, loai="khuon_ve_kho", tieu_de="Khuôn của lệnh L1 đã về kho.")
        repo.add(user_id=u, loai="kho_moi", tieu_de="Yêu cầu xuất mới chờ cấp", noi_dung="X1")
        repo.add(user_id=u, loai="kho_moi", tieu_de="Hàng chuyển tới Kho A", noi_dung="X2")
    finally:
        db.close()
    c = _chuong(client, h)
    cau = [d["cau"] for d in c["dong"]]
    assert c["chua_xem"] == 2 and "Yêu cầu xuất mới chờ cấp" not in cau
    assert "Khuôn của lệnh L1 đã về kho." in cau
    client.post("/api/module-notifications/chuong/danh-dau-het", headers=h)
    assert _chuong(client, h)["chua_xem"] == 0


def test_bao_gia_dich_mo_dung_bao_gia_va_cau_khong_co_tien(client):
    _token(client)
    sales = _role_token("sale_chuong", "NV Sales")
    tpkd = _role_token("tpkd_chuong", "Trưởng phòng KD")
    q = client.post("/api/quotations", json={"phieu_tinh_gia_id": _seed_ptg(gia_von_tp=1_000_000, cua=sales)},
                    headers=_h(sales)).json()
    r = client.post(f"/api/quotations/{q['id']}/transition",
                    json={"to_status": "pending_approval"}, headers=_h(sales))
    assert r.status_code == 200, r.text
    c = _chuong(client, _h(tpkd))
    d = next(x for x in c["dong"] if q["code"] in x["cau"])
    assert d["dich"]["kenh"] == "bao_gia" and d["dich"]["params"] == {"openQuoteId": q["id"]}
    assert d["nguoi_lam"]  # tên người trình lấy từ tài khoản
    assert "đ" not in d["cau"] and "VND" not in d["cau"]  # câu không chứa số tiền
    _bao(kenh="bao_gia", loai="bao_gia_quyet_dinh", actor_id=None, ma=q["code"])
