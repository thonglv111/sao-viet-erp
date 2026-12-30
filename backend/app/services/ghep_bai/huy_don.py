"""Huỷ đơn kéo theo lệnh còn ở kế hoạch (spec 2026-12-23 mục 5.5).

Chạy SAU khi việc huỷ đơn đã ghi: mỗi lệnh một giao dịch riêng, lệnh nào không gỡ được thì nằm lại
kèm câu nói rõ vì sao. Không lỗi nào ở đây được làm hỏng thao tác huỷ đơn.
"""
from __future__ import annotations

import logging

from sqlalchemy import select

from ...models.lsx import (
    TRANG_THAI_SUA_DUOC, TT_DA_LAP_KE_HOACH, TT_DA_PHAT_HANH, TT_NHAP, Lsx,
)
from ...realtime import hub
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.bai_ghep_2_repo import BaiGhep2Repository
from ...repositories.document_sequence_repo import DocumentSequenceRepository
from ...repositories.notification_repo import NotificationRepository
from ...repositories.thue_gia_cong_repo import ThueGiaCongRepository
from ..bai_ghep_service import BaiGhepError
from ..giu_cho_service import GiuChoError
from ..lsx_service import LsxError
from ..sequence_service import SequenceService
from ..xep_lich.du_vat_tu import dung_giu_cho
from .ghep import GhepBaiService

_log = logging.getLogger(__name__)


#: Lệnh đã đi quá khâu lập: giữ nguyên, chỉ báo cho người huỷ biết. Lệnh đã đóng thì thôi.
_GIU_NGUYEN = {TT_DA_LAP_KE_HOACH: "đã lập kế hoạch", TT_DA_PHAT_HANH: "đã phát hành"}


class _GiuLai(Exception):
    """Lệnh phải nằm lại; chuỗi lỗi nối thẳng sau mã lệnh thành câu."""


def _cau(loi: str) -> str:
    """Lỗi của tầng khác viết "lý do — cách xử lý": tách thành hai câu."""
    return ". ".join(p[:1].upper() + p[1:] for p in loi.rstrip(". ").split(" — ")) + "."


def go_lenh_cua_don_huy(db, order, *, actor) -> list[str]:
    """Gỡ lệnh Nháp / Chờ bổ sung / Sẵn sàng của đơn vừa huỷ. Lệnh đã lập kế hoạch, đã phát
    hành giữ nguyên. Trả câu cho từng lệnh còn nằm lại."""
    lenhs = db.execute(
        select(Lsx.id, Lsx.ma, Lsx.trang_thai)
        .where(Lsx.order_id == order.id,
               Lsx.trang_thai.in_((*TRANG_THAI_SUA_DUOC, *_GIU_NGUYEN)))
        .order_by(Lsx.id)
    ).all()
    so_don, con_lai = order.order_no, []
    for lsx_id, ma, trang_thai in lenhs:
        da_rut: list[str] = []      # mã bài đã rút lệnh ra (đã commit, không quay lại được)
        try:
            if trang_thai in _GIU_NGUYEN:
                raise _GiuLai(f"{_GIU_NGUYEN[trang_thai]}, giữ nguyên.")
            _go_mot(db, lsx_id, so_don, actor, da_rut)
            continue
        except _GiuLai as e:
            cau = f"{ma} {e}"
        except (BaiGhepError, LsxError, GiuChoError) as e:
            cau = f"{_dau_cau(ma, da_rut)} {_cau(str(e))}"
        except Exception:  # noqa: BLE001 — huỷ đơn đã ghi, không được nổ ngược lên
            _log.exception("Không gỡ được lệnh %s của đơn huỷ %s", ma, so_don)
            cau = f"{_dau_cau(ma, da_rut)} Xoá tay ở Lệnh sản xuất."
        db.rollback()
        con_lai.append(cau)
        AuditLogRepository(db).create(
            actor_user_id=actor.id, action="cancel_order", target=f"order:{order.id}",
            detail=f"Hủy đơn {so_don}: {cau}")
    return con_lai


def _dau_cau(ma: str, da_rut: list[str]) -> str:
    return f"{ma} đã rút khỏi {da_rut[0]} nhưng chưa xoá được." if da_rut else f"{ma} chưa xoá được."


def _go_mot(db, lsx_id: int, so_don: str, actor, da_rut: list[str]) -> None:
    svc = GhepBaiService(db, BaiGhep2Repository(db), AuditLogRepository(db),
                         SequenceService(DocumentSequenceRepository(db)))
    lsx_svc = svc._lsx_svc()
    lsx = db.get(Lsx, lsx_id)
    if lsx is None:
        return
    if yc := svc._yeu_cau_xuat_con_hieu_luc(lsx_ids=[lsx_id]):
        raise _GiuLai(f"đã có yêu cầu xuất kho {yc[0][0]} còn hiệu lực. "
                      "Huỷ yêu cầu đó rồi xoá lệnh.")
    tgc = ThueGiaCongRepository(db)
    viecs = tgc.viec_cua_lenh(lsx_id)
    if dat := tgc.dong_song_cua_viec([v.id for v in viecs]):
        raise _GiuLai(
            f"có việc thuê ngoài trong đơn gia công {', '.join(sorted(set(dat.values())))}. "
            "Huỷ dòng đơn gia công rồi xoá lệnh.")
    if (ghep := lsx_svc._ghep_cua(lsx)) is not None:
        bg = ghep[0]
        if bg.giu_cho_bat:
            _bao_nguoi_phu_trach(db, bg, lsx.ma, so_don)
            raise _GiuLai(
                f"còn trong {bg.ma}. Bài đang giữ hàng: mở Kế hoạch vật tư, xem theo Lệnh, "
                f"bấm Nhả hàng ở dòng {bg.ma} rồi rút lệnh.")
        ma_bai = bg.ma
        svc.rut(bai_ghep_id=bg.id, lsx_id=lsx_id, actor=actor)
        da_rut.append(ma_bai)
        lsx = db.get(Lsx, lsx_id)
    if lsx.giu_cho_bat:
        dung_giu_cho(db).tat(lsx_id=lsx_id)
    for viec in viecs:
        db.delete(viec)
    lsx.trang_thai = TT_NHAP
    lsx_svc._roi_khay_xep_lich(lsx)
    lsx_svc.xoa(lsx_id=lsx_id, actor=actor)


def _bao_nguoi_phu_trach(db, bg, ma_lenh: str, so_don: str) -> None:
    nguoi = bg.nguoi_phu_trach_id
    if not nguoi:
        return
    NotificationRepository(db).add(
        user_id=nguoi, loai="don_huy_con_lenh",
        tieu_de=f"Đơn {so_don} đã huỷ, {ma_lenh} còn trong {bg.ma}",
        noi_dung=(f"Bài đang giữ hàng. Mở Kế hoạch vật tư, xem theo Lệnh, bấm Nhả hàng ở dòng {bg.ma} "
                  "rồi rút lệnh khỏi bài."),
        link_loai="bai_ghep", link_id=bg.id)
    hub.publish(nguoi, {"type": "notification_new"})
