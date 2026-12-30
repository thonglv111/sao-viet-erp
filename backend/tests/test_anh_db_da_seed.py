"""Ảnh DB nền của cả bộ test không được phụ thuộc test chạy trước nó trong cùng tiến trình."""
from __future__ import annotations

from app.db import Base, SessionLocal, engine
from app.db_migrations import run_migrations
from app.models.kho_hang import MA_KHO_THANH_PHAM, KhoHang
from tests import conftest


def test_anh_nen_van_du_du_lieu_cua_migration_khi_test_truoc_de_lai_so_migration():
    # Đúng việc nhiều fixture `db` làm: tự dựng bảng + chạy migrations trên engine chung. `drop_all`
    # không đụng `schema_migrations` (bảng raw SQL) nên sổ còn nguyên sau đó.
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as s:
        run_migrations(s)
    conftest._ANH.clear()
    for db in conftest.phien_da_seed():
        assert db.query(KhoHang).filter(KhoHang.ma == MA_KHO_THANH_PHAM).count() == 1
