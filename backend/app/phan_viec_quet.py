"""Vòng quét mỗi phút của phân việc: người nghỉ, đo lại, nhắc hạn, báo lên trên.

Chỉ worker GIỮ VAI mới quét (khuôn `duyet_quet`).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from .db import SessionLocal
from .locks import giu_vai_chinh
from .services.phan_viec import thong_bao

log = logging.getLogger(__name__)

CHU_KY = 60  # giây


def _scan_once() -> None:
    db = SessionLocal()
    try:
        thong_bao.quet_han(db, datetime.now(timezone.utc))
    finally:
        db.close()


async def run_phan_viec_quet_loop(interval: int = CHU_KY) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            if await asyncio.to_thread(giu_vai_chinh, "quet_phan_viec", ttl_ms=max(interval, 1) * 3000):
                await asyncio.to_thread(_scan_once)
        except Exception:  # noqa: BLE001 — vòng lặp nền phải sống sót mọi lỗi
            log.exception("Lượt quét phân việc hỏng")
