"""Hàng đợi việc nền. Postgres: PGMQ (cài bằng `app/sql/pgmq.sql`, migration 0505). Nơi khác (SQLite
của pytest): danh sách trong bộ nhớ, cùng cách cư xử.

Giao dịch:
- `gui` KHÔNG commit: việc đi cùng giao dịch của người gọi; rollback (kể cả rollback savepoint) thì mất.
- `lay`, `xong`, `cat_di` TỰ commit. `lay` phải chốt ngay lượt ẩn và số lần đã lấy, để tiến trình chết
  giữa chừng thì việc hiện lại sau `an_giay` và `so_lan` vẫn tăng.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

from sqlalchemy import event, text
from sqlalchemy.orm import Session

HANG_KHUON_MAT = "cham_cong_mat"


@dataclass
class ViecHangDoi:
    id: int
    so_lan: int
    noi_dung: dict


def _la_postgres(db: Session) -> bool:
    return db.get_bind().dialect.name == "postgresql"


def gui(db: Session, hang: str, noi_dung: dict) -> None:
    if _la_postgres(db):
        db.execute(text("SELECT pgmq.send(:hang, CAST(:noi_dung AS jsonb))"),
                   {"hang": hang, "noi_dung": json.dumps(noi_dung)})
        return
    db.connection()  # chắc chắn có giao dịch để bám vào
    giao_dich = db.get_nested_transaction() or db.get_transaction()
    db.info.setdefault(_CHO, []).append((giao_dich, hang, json.dumps(noi_dung)))


def lay(db: Session, hang: str, an_giay: int = 60) -> ViecHangDoi | None:
    """Lấy một việc đang hiện và ẩn nó `an_giay` giây."""
    if _la_postgres(db):
        dong = db.execute(
            text("SELECT msg_id, read_ct, message FROM pgmq.read(:hang, :an, 1)"),
            {"hang": hang, "an": int(an_giay)},
        ).first()
        db.commit()
        return None if dong is None else ViecHangDoi(id=dong[0], so_lan=dong[1], noi_dung=dong[2])
    db.commit()
    bay_gio = time.monotonic()
    with _khoa:
        for viec in _hang.get(hang, []):
            if viec["hien_luc"] <= bay_gio:
                viec["hien_luc"] = bay_gio + an_giay
                viec["so_lan"] += 1
                return ViecHangDoi(viec["id"], viec["so_lan"], json.loads(viec["noi_dung"]))
    return None


def xong(db: Session, hang: str, id: int) -> None:
    """Làm xong: xoá hẳn việc."""
    if _la_postgres(db):
        db.execute(text("SELECT pgmq.delete(:hang, CAST(:id AS bigint))"), {"hang": hang, "id": id})
        db.commit()
        return
    db.commit()
    _bo_khoi_bo_nho(hang, id)


def cat_di(db: Session, hang: str, id: int) -> None:
    """Hỏng quá nhiều lần: chuyển việc vào kho lưu của PGMQ (không lấy lại nữa)."""
    if _la_postgres(db):
        db.execute(text("SELECT pgmq.archive(:hang, CAST(:id AS bigint))"), {"hang": hang, "id": id})
        db.commit()
        return
    db.commit()
    _bo_khoi_bo_nho(hang, id)


# --- bản trong bộ nhớ (không phải Postgres) -------------------------------------------------

_CHO = "hang_doi_cho"   # khoá trong Session.info: việc đã gửi mà giao dịch chưa commit
_khoa = threading.Lock()
_hang: dict[str, list[dict]] = {}
_so_id = 0


def xoa_het() -> None:
    """Chỉ cho test: xoá sạch hàng đợi trong bộ nhớ."""
    with _khoa:
        _hang.clear()


def _bo_khoi_bo_nho(hang: str, id: int) -> None:
    with _khoa:
        _hang[hang] = [v for v in _hang.get(hang, []) if v["id"] != id]


@event.listens_for(Session, "after_commit")
def _sau_commit(session: Session) -> None:
    global _so_id
    if session.in_nested_transaction():  # mới nhả savepoint, giao dịch ngoài còn có thể rollback
        return
    cho = session.info.pop(_CHO, None)
    if not cho:
        return
    with _khoa:
        for _, hang, noi_dung in cho:
            _so_id += 1
            _hang.setdefault(hang, []).append(
                {"id": _so_id, "so_lan": 0, "noi_dung": noi_dung, "hien_luc": 0.0})


@event.listens_for(Session, "after_soft_rollback")
def _sau_rollback(session: Session, da_rollback) -> None:
    cho = session.info.get(_CHO)
    if not cho:
        return

    def nam_trong(giao_dich) -> bool:
        while giao_dich is not None:
            if giao_dich is da_rollback:
                return True
            giao_dich = giao_dich.parent
        return False

    session.info[_CHO] = [v for v in cho if not nam_trong(v[0])]


@event.listens_for(Session, "after_transaction_end")
def _het_giao_dich(session: Session, giao_dich) -> None:
    # Giao dịch ngoài cùng đóng mà chưa commit (vd `close()`): việc đang chờ bỏ luôn.
    if giao_dich.parent is None:
        session.info.pop(_CHO, None)
