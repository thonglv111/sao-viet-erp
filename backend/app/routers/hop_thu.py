"""Hộp thư. Không đòi quyền màn nào: mỗi người chỉ thấy việc và tin của chính mình."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import CurrentUser, get_authorization_service
from ..services import cong_viec_duyet, hop_thu
from ..services.rbac_service import AuthorizationService

router = APIRouter(prefix="/api/hop-thu", tags=["hop-thu"])
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]
Db = Annotated[Session, Depends(get_db)]


class DocIn(BaseModel):
    ids: list[str] = Field(max_length=1000)


class DocNgayIn(BaseModel):
    day: date


class XemTruocIn(BaseModel):
    taskIds: list[str] = Field(max_length=100)


@router.get("")
def liet_ke(db: Db, authz: Authz, user: CurrentUser, tab: str = "all", loai: str | None = None,
            overdue: bool = False, q: str = Query("", max_length=100), cursor: str | None = None,
            limit: int = hop_thu.SO_DONG) -> dict:
    return hop_thu.liet_ke(db, authz, user, tab=tab, loai=loai, tre=overdue, tim=q, con_tro=cursor, limit=limit)


@router.get("/dem")
def dem(db: Db, authz: Authz, user: CurrentUser) -> dict:
    return hop_thu.dem(db, authz, user)


@router.post("/da-doc", status_code=status.HTTP_204_NO_CONTENT)
def da_doc(payload: DocIn, db: Db, authz: Authz, user: CurrentUser) -> Response:
    hop_thu.doc(db, authz, user, payload.ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/chua-doc", status_code=status.HTTP_204_NO_CONTENT)
def chua_doc(payload: DocIn, db: Db, authz: Authz, user: CurrentUser) -> Response:
    try:
        hop_thu.chua_doc(db, authz, user, payload.ids)
    except hop_thu.KhongCoTin:
        raise HTTPException(status_code=404, detail="Không có tin này trong hộp thư của bạn.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/xoa", status_code=status.HTTP_204_NO_CONTENT)
def xoa(payload: DocIn, db: Db, authz: Authz, user: CurrentUser) -> Response:
    try:
        hop_thu.xoa(db, authz, user, payload.ids)
    except hop_thu.KhongCoTin:
        raise HTTPException(status_code=404, detail="Không có tin này trong hộp thư của bạn.")
    except hop_thu.ViecDangCho:
        raise HTTPException(status_code=409, detail="Việc còn chờ bạn duyệt thì chưa xóa được.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/da-doc-ngay", status_code=status.HTTP_204_NO_CONTENT)
def da_doc_ngay(payload: DocNgayIn, db: Db, authz: Authz, user: CurrentUser) -> Response:
    hop_thu.doc_ngay(db, authz, user, payload.day)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/da-doc-het", status_code=status.HTTP_204_NO_CONTENT)
def da_doc_het(db: Db, authz: Authz, user: CurrentUser) -> Response:
    hop_thu.doc_het(db, authz, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/viec/{task_id}/dong")
def dong_hang(task_id: str, db: Db, user: CurrentUser) -> dict:
    ds = hop_thu.dong_hang(db, user, task_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="Không có việc này trong danh sách của bạn.")
    return {"items": ds}


@router.get("/dong")
def mot_dong(db: Db, user: CurrentUser, authz: Authz, viec: str | None = None, tin: str | None = None) -> dict:
    ra = hop_thu.mot_dong(db, authz, user, viec=viec, tin=tin)
    if ra is None:
        raise HTTPException(status_code=404, detail="Không có việc này trong hộp thư của bạn.")
    return ra


@router.get("/viec/{task_id}/ket-qua")
def ket_qua_viec(task_id: str, db: Db, user: CurrentUser) -> dict:
    ra = hop_thu.ket_qua_viec(db, user, task_id)
    if ra is None:
        raise HTTPException(status_code=404, detail="Không có việc này trong danh sách của bạn.")
    return ra


@router.get("/tin/{notice_id}/chung-tu")
def chung_tu_cua_tin(notice_id: int, db: Db, user: CurrentUser) -> dict:
    """Chứng từ mà một tin kết quả duyệt nói tới. Chỉ người nhận tin đọc được."""
    ket_qua = hop_thu.chung_tu_cua_tin(db, user, notice_id)
    if ket_qua is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy chứng từ của tin này.")
    return ket_qua


@router.get("/duyet")
def bang_duyet(db: Db, user: CurrentUser, view: str = "waiting", loai: str | None = None, overdue: bool = False,
               q: str = "", status_: str = Query("", alias="status"), sort: str = "time", dir: str = "desc",
               page: int = 1, size: int = 25) -> dict:
    """Bảng Công việc › Duyệt."""
    return cong_viec_duyet.bang(db, user, view=view, loai=loai, tre=overdue, q=q, tinh_trang=status_, sap=sort,
                                giam=dir != "asc", trang=page, co=size)


@router.get("/duyet/luot/{run_id}")
def chung_tu_da_gui(run_id: str, db: Db, user: CurrentUser) -> dict:
    ket_qua = hop_thu.chung_tu_luot_toi_gui(db, user, run_id)
    if ket_qua is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy lượt bạn đã gửi.")
    return ket_qua


@router.post("/xem-truoc-duyet")
def xem_truoc_duyet(payload: XemTruocIn, db: Db, user: CurrentUser) -> dict:
    return hop_thu.xem_truoc_duyet(db, user, payload.taskIds)
