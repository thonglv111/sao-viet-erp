"""G1 Phiếu giao hàng: module quyền chỉ có khi tắt Giao hàng, quyền chuyển từ ô Xuất hàng (mg 0544)."""
from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.db_migrations import MIGRATIONS, _migrate_phieu_giao_hang
from app.deps import O_CHET_DA_XAC_MINH
from app.models.module import Module
from app.phan_he import module_bi_tat

_O = ("can_read", "can_create", "can_update", "can_delete", "can_handover", "can_view_cost", "can_request",
      "scope")


def _db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        cn.execute(text("CREATE TABLE modules (key VARCHAR(64) PRIMARY KEY, label VARCHAR(255), created_at TIMESTAMP)"))
        cn.execute(text(
            "CREATE TABLE role_permissions (id INTEGER PRIMARY KEY, role_id INTEGER, module_key VARCHAR(64),"
            " can_read BOOLEAN NOT NULL DEFAULT 0, can_create BOOLEAN NOT NULL DEFAULT 0,"
            " can_update BOOLEAN NOT NULL DEFAULT 0, can_delete BOOLEAN NOT NULL DEFAULT 0,"
            " can_handover BOOLEAN NOT NULL DEFAULT 0, can_view_cost BOOLEAN NOT NULL DEFAULT 0,"
            " can_request BOOLEAN NOT NULL DEFAULT 0, scope VARCHAR(16) NOT NULL DEFAULT 'own')"))
        for lenh in (
            "INSERT INTO role_permissions (role_id, module_key, can_read, can_request, scope) VALUES"
            " (1, 'don_hang_ban', 1, 1, 'all'),"        # trợ lý
            " (2, 'don_hang_ban', 1, 0, 'own'),"        # sale: không tự được thêm gì
            " (3, 'don_hang_ban', 1, 1, 'all'),"        # đã có dòng phiếu giao hàng từ trước
            " (4, 'don_hang_ban', 0, 1, 'department')",  # xuất được mà không xem đơn
            "INSERT INTO role_permissions (role_id, module_key, can_read, scope) VALUES (3, 'phieu_giao_hang', 1, 'own')",
        ):
            cn.execute(text(lenh))
    return engine


def _quyen(engine, role_id: int, module: str = "phieu_giao_hang") -> dict | None:
    with engine.begin() as cn:
        r = cn.execute(text(f"SELECT {', '.join(_O)} FROM role_permissions WHERE role_id = :r AND module_key = :m"),
                       {"r": role_id, "m": module}).mappings().all()
    assert len(r) <= 1
    return dict(r[0]) if r else None


def _chay(engine) -> None:
    with Session(engine) as db:
        _migrate_phieu_giao_hang(db)


def test_chuyen_quyen_tu_o_xuat_hang():
    engine = _db()
    _chay(engine)
    assert _quyen(engine, 1) == {"can_read": 1, "can_create": 1, "can_update": 1, "can_delete": 0,
                                 "can_handover": 0, "can_view_cost": 1, "can_request": 0, "scope": "all"}
    assert _quyen(engine, 2) is None
    assert _quyen(engine, 3)["can_create"] == 0 and _quyen(engine, 3)["scope"] == "own"
    bon = _quyen(engine, 4)
    assert (bon["can_create"], bon["can_view_cost"], bon["scope"]) == (1, 0, "department")
    # Nút Xuất hàng trên đơn còn sống tới khi màn mới thay nó (gói G7) ⇒ ô cũ giữ nguyên.
    assert _quyen(engine, 1, "don_hang_ban")["can_request"] == 1


def test_chay_lai_khong_cap_lai_quyen_da_go():
    engine = _db()
    _chay(engine)
    with engine.begin() as cn:
        cn.execute(text("UPDATE role_permissions SET can_create = 0, can_update = 0 "
                        "WHERE role_id = 1 AND module_key = 'phieu_giao_hang'"))
    _chay(engine)
    assert _quyen(engine, 1)["can_create"] == 0


def test_dang_ky_0544():
    ds = [m for m, _f in MIGRATIONS]
    assert ds.index("0544_phieu_giao_hang") > ds.index("0543_hop_thu_chua_doc")


def test_module_chi_co_khi_tat_giao_hang(client, monkeypatch):
    with SessionLocal() as db:
        assert db.query(Module).filter(Module.key == "phieu_giao_hang").one().label == "Phiếu giao hàng"
    monkeypatch.setattr(settings, "phan_he_tat", "")
    assert module_bi_tat("phieu_giao_hang")
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    assert not module_bi_tat("phieu_giao_hang")
    # Bản dùng giao hàng kiểu Hà Phương cũng đi bằng phiếu (G8).
    monkeypatch.setattr(settings, "phan_he_bat", "giao_hang_hp")
    assert not module_bi_tat("phieu_giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert ("phieu_giao_hang", "delete") in O_CHET_DA_XAC_MINH
