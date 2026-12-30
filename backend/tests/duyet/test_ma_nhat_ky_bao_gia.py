"""Duyệt, từ chối báo giá qua bộ máy duyệt vẫn ghi đúng mã nhật ký cũ."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.audit import AuditLog
from tests.duyet.test_bao_gia_don_mua import _bg, _dat_luong, _so_do, _tr, _viec, admin, sep  # noqa: F401


def _ma(quote_id: int) -> set[str]:
    with SessionLocal() as db:
        return set(db.scalars(select(AuditLog.action).where(
            AuditLog.target == f"quote:{quote_id}", AuditLog.action.like("quote_exception_%"))))


def test_duyet_va_tu_choi_bao_gia_ghi_dung_ma(client, admin, sep):  # noqa: F811
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid))
    for quyet in ("approved", "rejected"):
        q = _bg(client, admin)
        assert _tr(client, admin, q, "pending_approval").status_code == 200
        viec, lam = _viec(client, h), "approve" if quyet == "approved" else "reject"
        than = {"comment": "được"} if quyet == "approved" else {"reason": "thấp"}
        r = client.post(f"/api/duyet/tasks/{viec}/{lam}", json=than, headers=h)
        assert r.status_code < 300, r.text
        assert _ma(q["id"]) == {f"quote_exception_{quyet}"}
