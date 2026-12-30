"""Trình duyệt báo giá: chuông của bộ máy duyệt tới đúng người duyệt theo phòng Sale; quyết định → Sale soạn."""
from app.models.role import SCOPE_DEPARTMENT

from .che_do_cu import dung_lai_luong
from .test_quotation_approval import _h, _role_token, _seed_ptg, _token
from .thong_bao_helpers import dang_nhap, tao_nguoi, tom_tat


def test_cho_duyet_theo_phong_va_quyet_dinh(client):
    _token(client)
    sales = _role_token("sale_cham", "NV Sales")
    tpkd = _role_token("tpkd_cham", "Trưởng phòng KD")
    tao_nguoi("duyet_khac", {"bao_gia": dict(can_read=True, can_approve_exception=True,
                                             scope=SCOPE_DEPARTMENT)}, phong="Phòng B chấm")
    dung_lai_luong()  # vai tạo sau lúc khởi động phải có trong luồng
    q = client.post("/api/quotations", json={"phieu_tinh_gia_id": _seed_ptg(gia_von_tp=1_000_000_000, cua=sales)},
                    headers=_h(sales)).json()
    r = client.post(f"/api/quotations/{q['id']}/transition",
                    json={"to_status": "pending_approval"}, headers=_h(sales))
    assert r.status_code == 200, r.text
    tt = tom_tat(client, _h(tpkd))
    assert tt["duyet"]["ma"].endswith(q["code"]) and "bao_gia" not in tt
    assert "duyet" not in tom_tat(client, dang_nhap(client, "duyet_khac"))
    assert "duyet" not in tom_tat(client, _h(sales))

    d = client.post(f"/api/quotations/{q['id']}/approval", json={"decision": "approved", "note": "ok"},
                    headers=_h(tpkd))
    assert d.status_code == 200, d.text
    assert tom_tat(client, _h(sales))["duyet"]["ma"].endswith(q["code"])


def test_bao_gia_thuong_cung_bao_nguoi_duyet_o_san_viet_nhat(client):
    """Sao Việt Nhật (phân hệ thương mại tắt): báo giá THƯỜNG trình duyệt cũng báo đúng người có ô Duyệt
    trong phạm vi phòng Sale; người không có ô duyệt (Sale, vai phòng khác) không nhận chấm."""
    _token(client)
    sales = _role_token("sale_cham2", "NV Sales")
    tpkd = _role_token("tpkd_cham2", "Trưởng phòng KD")
    tao_nguoi("duyet_khac2", {"bao_gia": dict(can_read=True, can_approve_exception=True,
                                              scope=SCOPE_DEPARTMENT)}, phong="Phòng B chấm 2")
    dung_lai_luong()  # vai tạo sau lúc khởi động phải có trong luồng
    q = client.post("/api/quotations", json={"phieu_tinh_gia_id": _seed_ptg(gia_von_tp=1_000_000, cua=sales)},
                    headers=_h(sales)).json()
    assert q["exception_required"] is False
    r = client.post(f"/api/quotations/{q['id']}/transition",
                    json={"to_status": "pending_approval"}, headers=_h(sales))
    assert r.status_code == 200, r.text
    tt = tom_tat(client, _h(tpkd))
    assert tt["duyet"]["ma"].endswith(q["code"]) and "bao_gia" not in tt
    assert "duyet" not in tom_tat(client, dang_nhap(client, "duyet_khac2"))
    assert "duyet" not in tom_tat(client, _h(sales))
