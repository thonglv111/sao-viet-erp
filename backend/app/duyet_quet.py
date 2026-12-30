"""Vòng quét mỗi phút của quy trình duyệt: ủy quyền tới ngày, người bị khóa, nhắc hạn, quá hạn.

Vòng chạy ở mọi worker nhưng chỉ worker GIỮ VAI (`locks.giu_vai_chinh`) mới quét (khuôn `care_reminders`).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from .db import SessionLocal
from .locks import giu_vai_chinh
from .services.duyet import may

log = logging.getLogger(__name__)

CHU_KY = 60  # giây


def _scan_once() -> None:
    db = SessionLocal()
    try:
        may.quet(db, datetime.now(timezone.utc))
    finally:
        db.close()


async def run_duyet_quet_loop(interval: int = CHU_KY) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            if await asyncio.to_thread(giu_vai_chinh, "quet_duyet", ttl_ms=max(interval, 1) * 3000):
                await asyncio.to_thread(_scan_once)
        except Exception:  # noqa: BLE001 — vòng lặp nền phải sống sót mọi lỗi
            log.exception("Lượt quét duyệt hỏng")
