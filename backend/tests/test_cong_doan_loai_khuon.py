"""Công đoạn dùng NHIỀU loại khuôn (12/12/2026, mg 0513): `cong_doan.tooling_types`."""
from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db_migrations import MIGRATIONS, _migrate_cong_doan_nhieu_loai_khuon
from tests.test_danh_muc_http_contract import _admin
from tests.test_import_excel import _chinh, _dong_theo_ma, _nhap, _wb_tu, PREFIX, SPECS


def _tao(client, h, ma: str, **them):
    return client.post("/api/cong-doan", headers=h, json={
        "ma": ma, "ten": f"ZZ {ma}", "nhom": "finishing", "pricing_basis": "per_other", **them})


def test_luu_va_doc_lai_nhieu_loai(client):
    h = _admin(client)
    r = _tao(client, h, "ZZBE", requires_tooling=True, tooling_types=["khuon_be", "khuon_be_noi"])
    assert r.status_code == 201, r.text
    assert r.json()["tooling_types"] == ["khuon_be", "khuon_be_noi"]
    doc = client.get(f"/api/cong-doan/{r.json()['id']}", headers=h).json()
    assert doc["tooling_types"] == ["khuon_be", "khuon_be_noi"]
    assert "tooling_type" not in doc


def test_loai_la_bi_chan_loai_cu_da_co_thi_giu_duoc(client):
    h = _admin(client)
    assert _tao(client, h, "ZZLA", requires_tooling=True, tooling_types=["dao_la"]).status_code == 422
    assert _tao(client, h, "ZZKL", requires_tooling=True, tooling_types=["khung_lua"]).status_code == 422

    r = _tao(client, h, "ZZCU", requires_tooling=True, tooling_types=["khuon_ep"])
    cd_id = r.json()["id"]
    # Dòng đã mang loại gỡ từ trước thì sửa tên không vướng.
    from app.db import SessionLocal
    from app.models.cong_doan import CongDoan

    db = SessionLocal()
    try:
        db.get(CongDoan, cd_id).tooling_types = ["khung_lua"]
        db.commit()
    finally:
        db.close()
    sua = client.put(f"/api/cong-doan/{cd_id}", headers=h, json={
        "ma": "ZZCU", "ten": "ZZ đổi tên", "nhom": "finishing", "pricing_basis": "per_other",
        "requires_tooling": True, "tooling_types": ["khung_lua", "fim"]})
    assert sua.status_code == 200, sua.text
    assert sua.json()["tooling_types"] == ["khung_lua", "fim"]


def test_can_khuon_ma_khong_chon_loai_thi_chan(client):
    h = _admin(client)
    for them in ({}, {"tooling_types": []}, {"tooling_types": None}):
        r = _tao(client, h, "ZZTHIEU", requires_tooling=True, **them)
        assert r.status_code == 422 and "Chọn loại khuôn." in r.text, r.text


def test_tat_can_khuon_thi_danh_sach_rong(client):
    h = _admin(client)
    r = _tao(client, h, "ZZTAT", requires_tooling=True, tooling_types=["fim"])
    sua = client.put(f"/api/cong-doan/{r.json()['id']}", headers=h, json={
        "ma": "ZZTAT", "ten": "ZZ ZZTAT", "nhom": "finishing", "pricing_basis": "per_other",
        "requires_tooling": False})
    assert sua.status_code == 200, sua.text
    assert sua.json()["tooling_types"] == []


def test_nhat_ky_ghi_chu_loai_khuon(client):
    h = _admin(client)
    r = _tao(client, h, "ZZNK", requires_tooling=True, tooling_types=["khuon_be"])
    client.put(f"/api/cong-doan/{r.json()['id']}", headers=h, json={
        "ma": "ZZNK", "ten": "ZZ ZZNK", "nhom": "finishing", "pricing_basis": "per_other",
        "requires_tooling": True, "tooling_types": ["khuon_be", "khuon_ep"]})
    nk = client.get(f"/api/nhat-ky-danh-muc/cong_doan/{r.json()['id']}", headers=h)
    assert "Khuôn bế đứt, Khuôn ép kim" in nk.text, nk.text


def test_excel_xuat_chu_va_nhap_lai(client):
    h = _admin(client)
    assert _tao(client, h, "ZZXL", requires_tooling=True,
                tooling_types=["khuon_be", "khuon_be_noi"]).status_code == 201
    tieu_de, dong = _chinh(client, h, "cong_doan")
    d = _dong_theo_ma(tieu_de, dong, "ZZXL")
    assert d[tieu_de.index("Loại khuôn")] == "Khuôn bế đứt, Khuôn bế nổi"

    ws = SPECS["cong_doan"].tieu_de[:31]
    # File cũ: tiêu đề "Loại dụng cụ", chữ "Khuôn bế".
    cu = _wb_tu(["Mã", "Tên", "Cần dụng cụ", "Loại dụng cụ"],
                [["ZZXL", "ZZ ZZXL", "Có", "Khuôn bế, FIM"]], ten_sheet=ws, loai="cong_doan")
    kq = _nhap(client, h, PREFIX["cong_doan"], cu, mode="commit").json()
    assert kq["da_ghi"], kq
    tieu_de, dong = _chinh(client, h, "cong_doan")
    assert _dong_theo_ma(tieu_de, dong, "ZZXL")[tieu_de.index("Loại khuôn")] == "Khuôn bế đứt, FIM"

    xau = _wb_tu(["Mã", "Tên", "Loại khuôn"], [["ZZXL", "ZZ ZZXL", "dao lạ"]],
                 ten_sheet=ws, loai="cong_doan")
    assert not _nhap(client, h, PREFIX["cong_doan"], xau).json()["hop_le"]


def test_can_chot_khuon_theo_danh_sach():
    from app.services.lsx_service import can_chot_khuon

    assert can_chot_khuon(True, ["khuon_ep"]) and can_chot_khuon(True, ["khung_lua", "fim"])
    assert not can_chot_khuon(False, ["khuon_be"])
    assert not can_chot_khuon(True, ["khung_lua"])
    assert not can_chot_khuon(True, []) and not can_chot_khuon(True, None)


# --- Migration 0513 ---


def _db_cu():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        cn.execute(text("CREATE TABLE cong_doan (id INTEGER PRIMARY KEY, tooling_type VARCHAR(16))"))
        cn.execute(text("INSERT INTO cong_doan (id, tooling_type) VALUES (1, 'khuon_be'), (2, NULL), (3, '')"))
    return engine


def test_migration_chep_loai_cu_sang_danh_sach():
    engine = _db_cu()
    for _ in range(2):
        with Session(engine) as db:
            _migrate_cong_doan_nhieu_loai_khuon(db)
    import json

    with engine.begin() as cn:
        rows = dict(cn.execute(text("SELECT id, tooling_types FROM cong_doan")).all())
        giu = cn.execute(text("SELECT tooling_type FROM cong_doan WHERE id = 1")).scalar_one()
    assert json.loads(rows[1]) == ["khuon_be"] and rows[2] is None and rows[3] is None
    assert giu == "khuon_be"      # cột cũ giữ nguyên cho bản code đang chạy lúc deploy


def test_migration_da_duoc_dang_ky():
    assert ("0513_cong_doan_nhieu_loai_khuon", _migrate_cong_doan_nhieu_loai_khuon) in MIGRATIONS


def test_api_lenh_tra_du_danh_sach_loai_khuon():
    """Thiếu field ở schema thì pydantic lặng lẽ bỏ, ô chọn khuôn của bước mất bộ lọc."""
    from app.schemas.lsx import BuocMacDinhOut, LsxCongDoanOut

    for schema in (LsxCongDoanOut, BuocMacDinhOut):
        assert "tooling_types" in schema.model_fields, schema.__name__
