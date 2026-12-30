"""Tin chuông, SSE và vòng quét của quy trình duyệt."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.module_notification import ModuleNotification
from app.realtime import hub
from app.repositories.module_notification_repo import ModuleNotificationRepository
from app.services.chuong_thong_bao import cau_cua
from app.services.duyet import may

from test_may import (LOAI, _uy_quyen, buoc, cho, ct, dat_luong, db, gui, loai, nguoi, quyet, thang)  # noqa: F401


def _tin(db, nguoi_) -> list[tuple[str, str | None]]:
    db.expire_all()
    return [(t.event_type, t.source_code) for t in db.scalars(select(ModuleNotification)
            .where(ModuleNotification.recipient_user_id == nguoi_.id).order_by(ModuleNotification.id))]


def _hai_buoc(db, loai, ct, **kw):
    dat_luong(db, thang(buoc("s1", "s2", nguoi(ct.a), **kw), buoc("s2", "", nguoi(ct.b))))
    gui(db, loai, ct)


def test_nguoi_co_viec_va_nguoi_gui_nhan_tin(db, loai, ct):
    _hai_buoc(db, loai, ct)
    [(su_kien, ma)] = _tin(db, ct.a)
    assert su_kien == "duyet_viec_moi" and ma.startswith(loai.ten)
    assert _tin(db, ct.b) == [] and _tin(db, ct.lap) == []
    # Đích danh nên thấy được không cần ô quyền nào, và câu chữ là tiếng Việt, không có số tiền.
    assert ModuleNotificationRepository(db).dem_chua_xem(ct.a.id, []) == 1
    assert cau_cua("duyet", su_kien, ma) == f"Chờ bạn duyệt: {ma}"
    quyet(db, ct, ct.a)
    assert [s for s, _ in _tin(db, ct.b)] == ["duyet_viec_moi"]
    assert _tin(db, ct.lap) == []
    quyet(db, ct, ct.b)
    assert [s for s, _ in _tin(db, ct.lap)] == ["duyet_ket_qua_duyet"]


@pytest.mark.parametrize("ve,su_kien", [("submitter", "duyet_ket_qua_tra"), ("end", "duyet_ket_qua_tu_choi")])
def test_bi_tra_hay_tu_choi_thi_nguoi_gui_biet(db, loai, ct, ve, su_kien):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a), returnTo=ve)))
    gui(db, loai, ct)
    quyet(db, ct, ct.a, duyet=False)
    assert [s for s, _ in _tin(db, ct.lap)] == [su_kien]


def test_gui_ma_khong_phai_qua_ai_thi_khong_tu_bao_cho_minh(db, loai, ct):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.lap), whenEmpty="skip")))
    gui(db, loai, ct)
    assert _tin(db, ct.lap) == []


def test_nhac_han_va_uy_quyen_bat_dau(db, loai, ct):
    _hai_buoc(db, loai, ct, remindAfterHours=1)
    _uy_quyen(db, ct.b, ct.c)
    may.quet(db, datetime.now(timezone.utc) + timedelta(hours=2))
    assert [s for s, _ in _tin(db, ct.a)] == ["duyet_viec_moi", "duyet_nhac_han"]
    assert [s for s, _ in _tin(db, ct.c)] == ["duyet_uy_quyen"]


def _nghe(monkeypatch) -> list:
    nghe = []
    monkeypatch.setattr(hub, "gui", lambda su_kien, **kw: nghe.append((su_kien["type"], set(kw.get("nguoi") or ()))))
    return nghe


def _nhan_duyet(nghe) -> set:
    return set().union(*[n for loai_, n in nghe if loai_ == "duyet"] or [set()])


def test_sse_chi_day_sau_khi_commit(db, loai, ct, monkeypatch):
    nghe = _nghe(monkeypatch)
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    loai.them(1, lap=ct.lap.id)
    may.gui_duyet(db, LOAI, 1, actor=ct.lap)
    assert nghe == []
    db.commit()
    assert _nhan_duyet(nghe) == {ct.a.id, ct.lap.id}
    nghe.clear()
    may.rut_lai(db, LOAI, 1, actor=ct.lap)
    db.commit()
    assert _nhan_duyet(nghe) == {ct.a.id, ct.lap.id}  # người mất việc cũng phải nhảy số


def test_duyet_nhieu_khong_day_truoc_commit_ngoai_cung(db, loai, ct, monkeypatch):
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    gui(db, loai, ct, 1)
    gui(db, loai, ct, 2)
    ids = [cho(db, i)[ct.a.id].id for i in (1, 2)]
    nghe = _nghe(monkeypatch)
    may.quyet_nhieu(db, ids, actor=ct.a, duyet=True, y_kien=None)
    assert nghe == []
    db.commit()
    assert _nhan_duyet(nghe) == {ct.a.id, ct.lap.id}
    assert {t for t, _ in nghe} == {"duyet", "thong_bao_man"}


def test_rollback_thi_khong_day(db, loai, ct, monkeypatch):
    nghe = _nghe(monkeypatch)
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a))))
    loai.them(1, lap=ct.lap.id)
    may.gui_duyet(db, LOAI, 1, actor=ct.lap)
    db.rollback()
    db.commit()
    assert nghe == []


def test_vong_quet_chi_quet_khi_giu_vai(monkeypatch):
    from app import duyet_quet

    chay = []
    monkeypatch.setattr(duyet_quet, "_scan_once", lambda: chay.append(1))

    async def _mot_vong(giu: bool):
        monkeypatch.setattr(duyet_quet, "giu_vai_chinh", lambda *_a, **_k: giu)
        viec = asyncio.create_task(duyet_quet.run_duyet_quet_loop(0))
        await asyncio.sleep(0.2)
        viec.cancel()

    asyncio.run(_mot_vong(False))
    assert chay == []
    asyncio.run(_mot_vong(True))
    assert chay


def test_mot_lan_quet_dung_phien_rieng(db, loai, ct):
    from app.duyet_quet import _scan_once

    _hai_buoc(db, loai, ct, remindAfterHours=1)
    cho(db)[ct.a.id].nhac_luc = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    _scan_once()
    assert "duyet_nhac_han" in [s for s, _ in _tin(db, ct.a)]
