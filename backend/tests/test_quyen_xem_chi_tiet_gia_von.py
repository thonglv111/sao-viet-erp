"""Quyền chi tiết `tinh_gia_thanh:view_cost` — gác RUỘT GIÁ của màn Tính giá.

Phiếu tính giá bày trọn cách ra giá vốn: giấy gì, bao nhiêu tờ, đơn giá kg, mỗi công đoạn ăn
bao nhiêu. Nhìn vào là biết nhà máy mua giấy giá nào và còn lãi mấy phần. Ba mức (29/12/2026):

  · `can_view_cost` (xem chi tiết) → thấy đủ.
  · `can_view_cost_total` (xem tổng) → chỉ thấy giá vốn tổng + đơn giá, không có diễn giải.
  · Không ô nào → không một con số giá vốn nào. Có Thao tác thì vẫn mở thẻ, khai và lưu được phiếu.

Hàng rào phải ở MÁY CHỦ: ẩn nút ở giao diện thì gọi thẳng API vẫn lấy được số.
"""
from __future__ import annotations

from app.db import SessionLocal
from app.models.cong_doan import CongDoan
from app.models.phieu_tinh_gia import PhieuTinhGia
from app.models.role import SCOPE_ALL
from app.models.vat_lieu_kho import GiayNguyen
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import create_access_token, hash_password
from tests.test_phieu_tinh_gia import _component, _seed_catalog

MODULE = "tinh_gia_thanh"


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _user_with_role(username: str, module_key: str, **perm) -> str:
    """Tạo (nếu chưa có) user trong Kinh doanh, gán vai trò riêng chỉ có quyền `perm`
    trên `module_key`, trả về access token."""
    db = SessionLocal()
    try:
        users = UserRepository(db)
        depts = DepartmentRepository(db)
        roles = RoleRepository(db)
        kd = depts.get_by_name("Kinh doanh")
        role_name = f"role-{username}"
        role = roles.get_by_name_and_department(role_name, kd.id)
        if role is None:
            role = roles.create(name=role_name, department_id=kd.id)
        roles.set_permission(role_id=role.id, module_key=module_key, scope=SCOPE_ALL, **perm)
        u = users.get_by_username(username)
        if u is None:
            u = users.create(
                username=username, name=username, password_hash=hash_password("x")
            )
        users.set_assignment(u, department_id=kd.id, role_id=role.id, is_active=True)
        return create_access_token(str(u.id))
    finally:
        db.close()


_BINH_BAI = {
    "kho_in_dai": 650, "kho_in_rong": 450,
    "dai_thanh_pham": 100, "rong_thanh_pham": 80,
}


def test_thieu_view_cost_khong_binh_bai_duoc(client):
    token = _user_with_role("kd_khong_ruot", MODULE, can_read=True)
    r = client.post("/api/tinh-gia/binh-bai", headers=_h(token), json=_BINH_BAI)
    assert r.status_code == 403


def test_chi_xem_khong_tao_duoc_phieu(client):
    token = _user_with_role("kd_khong_ruot_2", MODULE, can_read=True, can_view_cost=True)
    r = client.post("/api/phieu-tinh-gia", headers=_h(token), json={"ten_san_pham": "Thử"})
    assert r.status_code == 403


def test_co_view_cost_thi_binh_bai_duoc(client):
    token = _user_with_role("kd_co_ruot", MODULE, can_read=True, can_view_cost=True)
    r = client.post("/api/tinh-gia/binh-bai", headers=_h(token), json=_BINH_BAI)
    assert r.status_code == 200


def _tao_phieu(client) -> int:
    """Người ĐỦ quyền lập sẵn một phiếu để test người THIẾU quyền mở nó."""
    token = _user_with_role(
        "kd_lap_phieu", MODULE,
        can_read=True, can_create=True, can_update=True, can_view_cost=True,
    )
    r = client.post(
        "/api/phieu-tinh-gia",
        headers=_h(token),
        json={"ten_san_pham": "Hộp giấy thử", "so_luong": 1000},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_thieu_view_cost_mo_phieu_khong_thay_dien_giai(client):
    p_id = _tao_phieu(client)
    token = _user_with_role("kd_chi_xem", MODULE, can_read=True)
    r = client.get(f"/api/phieu-tinh-gia/{p_id}", headers=_h(token))
    assert r.status_code == 200
    body = r.json()
    # Vẫn thấy phần đi chào khách được
    assert body["ma"]
    assert "tong_gia_von" in body and "gia_von_don" in body
    # Không còn ruột giá
    assert "result" not in body
    assert "warnings" not in body
    assert "danh_muc_doi" not in body
    for tp in body["thanh_phans"]:
        assert "giay_id" not in tp
        assert "don_gia_giay" not in tp
        assert "may_id" not in tp
        assert "gia_von_tp" in tp


def test_thieu_view_cost_van_thay_tong_ba_ro(client):
    """Ba rổ (Nguyên vật liệu · Công đoạn · Giao hàng) chỉ còn TÊN + TỔNG, không dòng nào.

    Thiếu ô quyền vẫn phải biết tiền nằm ở rổ nào — thẻ đen bên phải màn phiếu sống bằng ba số
    này. Cái bị giấu là các DÒNG cộng vào đó.
    """
    p_id = _tao_phieu(client)
    token = _user_with_role("kd_xem_ba_ro", MODULE, can_read=True, can_view_cost_total=True)
    body = client.get(f"/api/phieu-tinh-gia/{p_id}", headers=_h(token)).json()
    assert body["nhom_tong"], "phải có ít nhất một rổ"
    for nhom in body["nhom_tong"]:
        assert set(nhom) == {"ten", "tong"}, "rổ chỉ được có tên + tổng"
        assert nhom["ten"]


def test_co_view_cost_mo_phieu_thay_du(client):
    p_id = _tao_phieu(client)
    token = _user_with_role("kd_xem_du", MODULE, can_read=True, can_view_cost=True)
    r = client.get(f"/api/phieu-tinh-gia/{p_id}", headers=_h(token))
    assert r.status_code == 200
    assert "result" in r.json()


def test_nguoi_xem_duoc_lenh_san_xuat_thi_binh_bai_duoc(client):
    """Tổ trưởng, kế hoạch, kho mở lệnh cần sơ đồ bình khổ; đường này chỉ trả hình học."""
    token = _user_with_role("tt_xem_lenh", "san_xuat", can_read=True)
    r = client.post("/api/tinh-gia/binh-bai", headers=_h(token), json=_BINH_BAI)
    assert r.status_code == 200, r.text
    assert r.json()["con"] > 0
    assert not [k for k in r.json() if "tien" in k or "don_gia" in k or "gia_von" in k]
    # Đường bày giá vốn vẫn đòi ô Xem giá.
    r = client.post("/api/tinh-gia/preview", headers=_h(token), json={"ten_san_pham": "Thử"})
    assert r.status_code == 403


# ---------------------------------------------------------------- khai phiếu mà không thấy tiền

#: Ô mang số tiền hoặc công thức có giá. Trả về mà khác None là lộ.
_O_TIEN = {
    "tong_gia_von", "gia_von_don", "gia_von_tp", "don_gia", "don_gia_giay", "che_ban_don_gia",
    "don_gia_cong_in", "thanh_tien", "gia_don_sp", "subtotal", "grand_total", "cong_thuc", "cong_thuc_goc",
    "tong", "luong",
}


def _o_tien_lo(d, duong="") -> list[str]:
    if isinstance(d, dict):
        return [x for k, v in d.items() for x in (
            [f"{duong}.{k}={v}"] if k in _O_TIEN and v is not None and not isinstance(v, (dict, list))
            else _o_tien_lo(v, f"{duong}.{k}"))]
    if isinstance(d, list):
        return [x for i, v in enumerate(d) for x in _o_tien_lo(v, f"{duong}[{i}]")]
    return []


def _phieu_co_tien(client) -> tuple[int, dict, str]:
    giay_id, cd_id = _seed_catalog()
    body = {"ten_san_pham": "Hộp có tiền", "so_luong": 1000, "thanh_phans": [_component(giay_id, cd_id)]}
    chu = _user_with_role("kd_du_quyen", MODULE, can_read=True, can_create=True, can_update=True,
                          can_view_cost=True)
    r = client.post("/api/phieu-tinh-gia", headers=_h(chu), json=body)
    assert r.status_code == 201, r.text
    assert r.json()["tong_gia_von"] > 0
    return r.json()["id"], body, chu


def _nguoi_khai(ten: str, **them) -> str:
    return _user_with_role(ten, MODULE, can_read=True, can_create=True, can_update=True, **them)


def test_khai_phieu_khong_o_gia_von_nao_thi_khong_lo_so_tien(client):
    p_id, body, chu = _phieu_co_tien(client)
    khai = _nguoi_khai("kd_khai_mu")
    url = f"/api/phieu-tinh-gia/{p_id}"
    mo = client.get(url, headers=_h(khai))
    tao = client.post("/api/phieu-tinh-gia", headers=_h(khai), json=body)
    nhan = client.post(f"{url}/nhan-ban", headers=_h(khai), json={})
    xem = client.post("/api/tinh-gia/preview", headers=_h(khai), json=body)
    binh = client.post("/api/tinh-gia/binh-bai", headers=_h(khai), json=_BINH_BAI)
    ds = client.get("/api/phieu-tinh-gia", headers=_h(khai))
    for ten, r in (("mở", mo), ("tạo", tao), ("nhân bản", nhan), ("xem trước", xem), ("bình bài", binh),
                   ("danh sách", ds)):
        assert r.status_code in (200, 201), (ten, r.text)
        assert _o_tien_lo(r.json()) == [], ten
    # Vẫn đủ cấu hình để khai và đủ số tờ để biết khai đúng.
    tp = mo.json()["thanh_phans"][0]
    assert tp["giay_id"] == body["thanh_phans"][0]["giay_id"] and tp["thanh_phams"]
    comp = xem.json()["meta"]["components"][0]
    assert comp["con"] > 0 and comp["to_dau_vao"] > 0
    # Danh sách biết phiếu đã tính xong mà không nói bao nhiêu.
    assert all(it["da_tinh"] for it in ds.json()["items"])
    # Máy chủ vẫn tính đủ tiền ở dưới: người có quyền mở phiếu ấy ra thấy số.
    assert client.get(f"/api/phieu-tinh-gia/{tao.json()['id']}", headers=_h(chu)).json()["tong_gia_von"] > 0


def test_nguoi_khong_thay_tien_luu_phieu_khong_lam_mat_gia(client):
    p_id, body, chu = _phieu_co_tien(client)
    url = f"/api/phieu-tinh-gia/{p_id}"
    db = SessionLocal()
    try:
        tp = db.get(PhieuTinhGia, p_id).thanh_phans[0]
        tp.che_ban_don_gia, tp.don_gia_cong_in, tp.thanh_phams[0].don_gia = 111, 222, 333
        db.commit()
        tp_id = tp.id
    finally:
        db.close()
    truoc = client.get(url, headers=_h(chu)).json()
    gui = {**body["thanh_phans"][0], "id": tp_id, "che_ban_don_gia": 0, "don_gia_cong_in": 0, "don_gia_giay": 0}
    gui["thanh_phams"] = [{**b, "don_gia": 0} for b in gui["thanh_phams"]]
    r = client.put(url, headers=_h(_nguoi_khai("kd_khai_giu_gia")), json={**body, "thanh_phans": [gui]})
    assert r.status_code == 200, r.text
    assert _o_tien_lo(r.json()) == []
    sau = client.get(url, headers=_h(chu)).json()
    a, b = truoc["thanh_phans"][0], sau["thanh_phans"][0]
    assert (b["che_ban_don_gia"], b["don_gia_cong_in"], b["thanh_phams"][0]["don_gia"]) == (111, 222, 333)
    assert b["don_gia_giay"] == a["don_gia_giay"] and sau["tong_gia_von"] == truoc["tong_gia_von"]


def test_chi_o_tong_thi_thay_tong_khong_thay_chi_tiet(client):
    p_id, _, chu = _phieu_co_tien(client)
    du = client.get(f"/api/phieu-tinh-gia/{p_id}", headers=_h(chu)).json()
    khai = _nguoi_khai("kd_khai_xem_tong", can_view_cost_total=True)
    p = client.get(f"/api/phieu-tinh-gia/{p_id}", headers=_h(khai)).json()
    assert p["tong_gia_von"] == du["tong_gia_von"] and p["gia_von_don"] == du["gia_von_don"]
    assert p["thanh_phans"][0]["gia_von_tp"] == du["thanh_phans"][0]["gia_von_tp"]
    assert sum(n["tong"] for n in p["nhom_tong"]) == du["tong_gia_von"]
    assert _o_tien_lo(p["result"]) == []
    assert "don_gia_giay" not in p["thanh_phans"][0]
    ds = client.get("/api/phieu-tinh-gia", headers=_h(khai)).json()
    assert ds["tong_gia_von"] > 0 and ds["items"][0]["tong_gia_von"] > 0


def test_chi_xem_khong_o_tong_thi_khong_thay_con_so_nao(client):
    p_id, _, _ = _phieu_co_tien(client)
    token = _user_with_role("kd_xem_mu", MODULE, can_read=True)
    p = client.get(f"/api/phieu-tinh-gia/{p_id}", headers=_h(token)).json()
    assert _o_tien_lo(p) == [] and p["nhom_tong"] == []
    assert "giay_id" not in p["thanh_phans"][0]


def test_khong_xem_tong_thi_khong_do_duoc_bang_loc_va_sap_xep(client):
    p_id, _, chu = _phieu_co_tien(client)
    token = _user_with_role("kd_do_so", MODULE, can_read=True)
    loc = "/api/phieu-tinh-gia?gv_tu=999999999999"
    assert client.get(loc, headers=_h(chu)).json()["total"] == 0
    mu = client.get(loc, headers=_h(token)).json()
    assert mu["total"] >= 1 and mu["tong_gia_von"] is None

    def thu_tu(sort: str) -> list[int]:
        r = client.get(f"/api/phieu-tinh-gia?sort={sort}", headers=_h(token))
        assert r.status_code == 200
        return [it["id"] for it in r.json()["items"]]
    _tao_phieu(client)   # phiếu 0đ, để xếp theo tiền khác xếp theo ngày
    assert thu_tu("tong_gia_von") == thu_tu("ngay") and thu_tu("-gia_von_don") == thu_tu("-ngay")


def test_nguoi_khong_thay_tien_khong_doc_duoc_gia_o_danh_muc(client):
    _phieu_co_tien(client)
    db = SessionLocal()
    try:   # đơn giá gõ thẳng trong công thức, như danh mục thật
        for M in (GiayNguyen, CongDoan):
            for r in db.query(M).all():
                r.cong_thuc_gia = "to_nguyen * 62200"
        db.commit()
    finally:
        db.close()
    khai, chu = _nguoi_khai("kd_khai_danh_muc"), _nguoi_khai("kd_du_danh_muc", can_view_cost=True)
    for duong in ("/api/vat-lieu-kho/giay", "/api/cong-doan"):
        du = client.get(duong, headers=_h(chu)).json()["items"]
        mu = client.get(duong, headers=_h(khai)).json()["items"]
        assert any(r["cong_thuc_gia"] for r in du), duong
        assert len(mu) == len(du) and not any(r["cong_thuc_gia"] for r in mu), duong
        assert not any(r.get("don_gia") for r in mu), duong


def test_migration_giu_nguyen_nhung_gi_vai_dang_thay():
    """Trước mg 0554 ai có Xem đều thấy tổng: cột mới phải bật sẵn cho họ, chạy lại không bật đè ô đã tắt."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from app.db_migrations import _migrate_o_xem_tong_gia_von

    eng = create_engine("sqlite://")
    with Session(eng) as db:
        db.execute(text("CREATE TABLE role_permissions (role_id INT, module_key TEXT, can_read BOOLEAN)"))
        db.execute(text("INSERT INTO role_permissions VALUES (1,'tinh_gia_thanh',1),(2,'tinh_gia_thanh',0),(3,'bao_gia',1)"))
        db.commit()
        doc = lambda: dict(db.execute(text("SELECT role_id, can_view_cost_total FROM role_permissions")).all())  # noqa: E731
        _migrate_o_xem_tong_gia_von(db)
        assert doc() == {1: 1, 2: 0, 3: 0}
        db.execute(text("UPDATE role_permissions SET can_view_cost_total = 0 WHERE role_id = 1"))
        db.commit()
        _migrate_o_xem_tong_gia_von(db)
        assert doc() == {1: 0, 2: 0, 3: 0}
