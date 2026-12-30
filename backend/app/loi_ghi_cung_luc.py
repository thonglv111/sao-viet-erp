"""Postgres huỷ một bên khi hai lượt ghi khoá chéo nhau (deadlock) hoặc đọc phải số vừa đổi: giao dịch đã
rollback trọn, người dùng chỉ cần bấm lại. Báo đúng câu đó thay vì lỗi 500.

Mã 423 chứ không 409 / 503: màn kho hiểu 409 lúc ghi sổ là câu hỏi "xuất âm, đồng ý không", còn 503 thì
trình duyệt thay câu báo bằng câu "máy chủ đang bận"."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

_MA_THU_LAI = {"40P01", "40001", "55P03"}   # deadlock · serialization · không lấy được khoá
CAU_BAM_LAI = "Có người đang ghi cùng lúc nên thao tác vừa rồi chưa được lưu. Bấm lại."


async def loi_ghi_cung_luc(request: Request, exc: DBAPIError) -> JSONResponse:
    if getattr(exc.orig, "pgcode", None) not in _MA_THU_LAI:
        raise exc   # lỗi CSDL khác: vẫn là 500, `BatLoiChung` lo
    return JSONResponse(status_code=423, content={"detail": CAU_BAM_LAI})
