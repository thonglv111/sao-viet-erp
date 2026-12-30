"""Phục vụ file người dùng tải lên — thay cho mount `/static` công khai trước đây.

Vì sao có router này: `/static` là public, ai có URL là đọc được scan CCCD, hợp đồng lao động,
chứng từ kế toán. Giờ mọi byte đi qua đây: phải ĐĂNG NHẬP, và với thư mục nhạy cảm còn phải có
quyền đọc module tương ứng.

Vì sao xác thực bằng cookie chứ không phải Bearer: `<img src>` / `<a download>` do trình duyệt
tự phát, không gắn được header `Authorization`, mà access token cố ý chỉ nằm trong RAM của tab
(`frontend/src/auth/AuthContext.tsx`). Chi tiết ở `app/deps.py::get_file_user`.
"""
from __future__ import annotations

import mimetypes
import re
from typing import Annotated, Iterator
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from sqlalchemy.orm import Session

from .. import phan_he
from ..db import get_db
from ..deps import FileUser, get_authorization_service, giu_viec_duyet
from ..models.role import SCOPE_ALL, SCOPE_OWN
from ..repositories.customer_repo import CustomerRepository
from ..repositories.delivery_repo import DeliveryRepository
from ..repositories.employee_repo import EmployeeRepository
from ..repositories.order_repo import OrderRepository
from ..repositories.purchase_repo import PurchaseRequestRepository
from ..repositories.quotation_repo import QuotationRepository
from ..repositories.rbac_repo import DepartmentRepository
from ..repositories.user_repo import UserRepository
from ..services import anh_cham_cong, anh_nho
from ..services.delivery_service import DeliveryError, DeliveryService
from ..services.quyen_loai_chung_tu import (module_cua_bao_gia, module_cua_bao_gia_id, module_cua_don,
                                            module_cua_don_id)
from ..services.quyen_to import VIEC_XEM, quyen_to_cua
from ..services.rbac_service import AuthorizationService
from ..config import settings
from ..storage import LuongTep, MinioStorage, StorageFileNotFound, get_storage, is_safe_key, url_from_key

router = APIRouter(prefix="/api/files", tags=["files"])

# Thư mục nào đòi quyền gì. KHÔNG có trong bảng → chỉ cần đăng nhập (vd `avatars/`: ảnh đại diện
# hiện khắp app, ai đăng nhập cũng thấy). Module key lấy từ hằng `MODULE` của router tương ứng.
_PREFIX_PERMISSION: dict[str, str] = {
    "hr": "nhan_su",
    "crm": "khach_hang",
    # Chứng từ đính kèm đi theo MÀN của nó, không còn dùng chung khoá `ke_toan`.
    "ke-toan": "phieu_chi",
    "ke-toan-thu": "phieu_thu",
    "don-hang": "don_hang_ban",
    "san-xuat": "san_xuat",
    "kho": "kho",  # đính kèm phiếu kho (chứng từ nhập/xuất) — chỉ người có quyền đọc kho xem được
    # Hợp đồng / hoá đơn / biên bản giao nhận của phiếu mua (06/08/2026).
    # Người xem Phiếu chi, Công nợ phải trả mở được đơn mua chỉ xem, nên `_PREFIX_CHUNG` mở thêm hai ô đó.
    "mua-hang": "thu_mua",
    # Scan hoá đơn mua (04/12/2026) — có số tiền và NCC, phải gác (bảng này fail-MỞ).
    "hoa-don-mua": "hoa_don_mua",
    # Tài liệu đính kèm nội bộ của báo giá (file khách gửi / mẫu thiết kế / ảnh tham khảo).
    "bao-gia": "bao_gia",
    # Ảnh hiện trạng hỏng + ảnh chứng thực sau sửa/bảo trì (12/08/2026). Gác quyền vì ảnh máy móc
    # cho thấy tình trạng nhà xưởng, không phải thứ ai đăng nhập cũng nên xem.
    "ky-thuat-may": "ky_thuat_may",
    # Hoá đơn / biên nhận khách đã ký của chuyến giao (mg 0230, 22/08/2026). PHẢI gác: trên tờ
    # hoá đơn có tên khách, mặt hàng và ĐƠN GIÁ — thiếu dòng này thì thư mục rơi vào nhánh
    # "không có khoá" ở dưới, tức ai đăng nhập cũng đọc được.
    "giao-hang": "giao_hang",
}

# Thư mục mà màn KHÁC cũng liệt kê tệp ra cho người dùng của nó bấm mở (24/12/2026).
_PREFIX_CHUNG: dict[str, tuple[str, ...]] = {"mua-hang": ("phieu_chi", "cong_no_phai_tra")}

# Thư mục chứa ảnh của HAI màn khác ô quyền — khoá có dạng `<thư mục>/<loại phiếu>/...` nên soi
# thêm đoạn thứ hai. Không làm bước này thì chỉ còn hai lựa chọn, cả hai đều dở: nới `ky-thuat-may`
# cho cả hai khoá (người chỉ có Phiếu bảo trì xem được ảnh máy hỏng), hoặc để nguyên một khoá
# (người chỉ có Phiếu bảo trì không xem được ảnh của chính phiếu mình đang làm).
_PREFIX_2_PERMISSION: dict[tuple[str, str], tuple[str, ...]] = {
    ("ky-thuat-may", "bao_tri"): ("phieu_bao_tri",),
    # Ảnh máy hỏng người ngoài tổ kỹ thuật gửi kèm yêu cầu. Trước 24/09/2026 phải khai HAI khoá
    # (`yeu_cau_sua_chua` cho người báo + `ky_thuat_may` cho tổ sửa chữa) vì lúc yêu cầu thành
    # phiếu, ảnh đổi chủ sang phiếu nhưng KHOÁ LƯU TRỮ vẫn mang đoạn `yeu_cau`. Nay "Báo máy hỏng"
    # là ô chi tiết của chính `ky_thuat_may` (mg `0332`) nên một khoá gác đủ cả hai bên.
    ("ky-thuat-may", "yeu_cau"): ("ky_thuat_may",),
}


def _khoa_quyen(db: Session, doan: list[str]) -> tuple[str, ...]:
    """Các ô quyền mở được tệp này, có MỘT là đủ. Rỗng = chỉ cần đăng nhập."""
    khoa = _PREFIX_2_PERMISSION.get((doan[0], doan[1] if len(doan) > 1 else ""))
    if khoa is not None:
        return khoa
    # Đơn bán và báo giá đi ô theo LOẠI chứng từ, cùng luật với các route của chính chứng từ đó: thương
    # mại tách khỏi in ấn khi bản cài bật phân hệ `thuong_mai`.
    if doan[0] in ("don-hang", "bao-gia") and len(doan) > 1 and doan[1].isascii() and doan[1].isdigit():
        tra = module_cua_don_id if doan[0] == "don-hang" else module_cua_bao_gia_id
        return (tra(db, int(doan[1])),)
    mot = _PREFIX_PERMISSION.get(doan[0])
    return (mot, *_PREFIX_CHUNG.get(doan[0], ())) if mot else ()


def _tep_ho_so_cua_toi(db: Session, key: str, user) -> bool:
    """Tệp trong hồ sơ nhân sự của CHÍNH người xem — màn Hồ sơ của tôi liệt kê chúng cho mọi nhân viên.
    Đối chiếu bản ghi đính kèm chứ không đọc mã nhân viên trên đường dẫn."""
    if not key.startswith("hr/"):
        return False
    repo = EmployeeRepository(db)
    ho_so = repo.get_by_user_id(user.id)
    if ho_so is None:
        return False
    url = url_from_key(key)
    return any(a.file_url == url for a in repo.list_attachments(ho_so.id))


def _ho_so_trong_pham_vi(db: Session, authz: AuthorizationService, doan: list[str], user) -> bool:
    """Tệp `hr/<mã hồ sơ>/…`: ô Hồ sơ nhân sự chỉ mở được tệp của người trong phạm vi của ô đó, cùng luật
    với tab Giấy tờ của hồ sơ (`EmployeeRepository.can_access`)."""
    pham_vi = authz.scope_for(user, "nhan_su") or "own"
    if pham_vi == SCOPE_ALL:
        return True
    if len(doan) < 3 or not (doan[1].isascii() and doan[1].isdigit()):
        return False
    repo = EmployeeRepository(db)
    ho_so = repo.get_by_id(int(doan[1]))
    return ho_so is not None and repo.can_access(employee=ho_so, scope=pham_vi, actor=user)


def _ban_ghi_trong_pham_vi(db: Session, authz: AuthorizationService, doan: list[str], key: str, user) -> bool:
    """Tệp của khách hàng, báo giá, đơn bán, chuyến giao: phải mở được CHÍNH bản ghi, cùng luật với route chi
    tiết của nó. Bản ghi tra theo đường dẫn đã lưu (một ảnh có thể được nhiều báo giá dùng), không còn dòng
    nào trỏ tới thì theo mã trên địa chỉ tệp."""
    thu_muc = doan[0]
    if thu_muc not in ("crm", "bao-gia", "don-hang", "giao-hang"):
        return True
    url = url_from_key(key)
    ma = {int(doan[1])} if len(doan) > 2 and doan[1].isascii() and doan[1].isdigit() else set()

    if thu_muc == "crm":
        repo = CustomerRepository(db)
        pham_vi = authz.scope_for(user, "khach_hang") or SCOPE_OWN
        rows = (repo.get_by_id(i) for i in repo.khach_co_tep(url) or ma)
        return pham_vi == SCOPE_ALL or any(
            r is not None and repo.can_access(customer=r, scope=pham_vi, actor=user) for r in rows)

    if thu_muc == "giao-hang":
        chuyen = DeliveryRepository(db)
        svc = DeliveryService(chuyen, OrderRepository(db), EmployeeRepository(db), UserRepository(db),
                              DepartmentRepository(db))
        pham_vi = authz.scope_for(user, "giao_hang") or SCOPE_OWN
        if pham_vi == SCOPE_ALL:
            return True
        for i in chuyen.chuyen_co_tep(url) or ma:
            try:
                svc.dinh_kem_cua_trip(i, actor=user, scope=pham_vi)
                return True
            except DeliveryError:
                continue
        return False

    don = thu_muc == "don-hang"
    repo = OrderRepository(db) if don else QuotationRepository(db)
    ids = (repo.don_co_tep(url) if don else repo.bao_gia_co_tep(url)) or ma
    con = [r for r in (repo.get_by_id(i) for i in ids) if r is not None]
    if not con:
        # Bản ghi đã xoá: chỉ người xem được mọi bản ghi mới mở được tệp còn sót.
        mod = (module_cua_don_id if don else module_cua_bao_gia_id)(db, next(iter(ma), 0))
        return authz.scope_for(user, mod) == SCOPE_ALL
    for r in con:
        mod = module_cua_don(r) if don else module_cua_bao_gia(r)
        if not authz.can(user, mod, "read"):
            continue
        pham_vi = authz.scope_for(user, mod) or SCOPE_OWN
        if pham_vi == SCOPE_ALL or repo.can_access(
                scope=pham_vi, actor=user, **{"order" if don else "quote": r}):
            return True
    return False


def _tep_cua_viec_duyet(db: Session, doan: list[str], key: str, user) -> bool:
    """Tệp của đúng báo giá, đơn mua mà người này đã gửi hay đã giữ việc duyệt: route chi tiết cho họ đọc
    chứng từ dù ngoài phạm vi hay không có ô quyền (`giu_viec_duyet`), tệp đi theo cùng luật."""
    if doan[0] == "bao-gia":
        loai, tra = "bao_gia", QuotationRepository(db).bao_gia_co_tep
    elif doan[0] == "mua-hang":
        loai, tra = "don_mua_hang", PurchaseRequestRepository(db).don_co_tep
    else:
        return False
    return any(giu_viec_duyet(db, user, loai, i) for i in tra(url_from_key(key)))


def _xem_ban_to(db: Session, thu_muc: str, user) -> bool:
    """Ảnh của Bàn tổ (`san-xuat/…`, ảnh lỗi KCS) còn mở cho người XEM được một tổ theo dòng quyền
    theo tổ (mg 0302) — thợ/tổ trưởng không nhất thiết có ô tĩnh `san_xuat`. Người có Xem ở dòng
    KCS cũng xem được: họ không giữ dòng quyền tổ nào, nên trước đây chụp ảnh lỗi xong mở lịch sử
    lần kiểm lại gặp 403 ngay trên ảnh của chính mình."""
    if thu_muc != "san-xuat":
        return False
    from ..services.san_xuat.kcs import xem_kcs

    return quyen_to_cua(db, user).co_viec(VIEC_XEM) or xem_kcs(db, user)


# Khoá tệp KHÔNG BAO GIỜ trỏ sang nội dung khác: mọi chỗ ghi đều sinh khoá mới có đoạn ngẫu nhiên
# (`storage.make_key` → `token_hex(4)`; ảnh đại diện → `token_hex(8)`; đính kèm phiếu kho tự ghép
# `token_hex(4)`), sửa tệp = tải tệp mới = khoá mới. Nên cache được vĩnh viễn — `private` để proxy
# dùng chung không giữ (tệp gắn với quyền của người xem). Trước đây 5 phút: danh sách 50 ảnh là 50
# lượt tải lại ảnh gốc mỗi lần mở màn.
_CACHE_VINH_VIEN = "private, max-age=31536000, immutable"


def _etag(key: str) -> str:
    # Header HTTP chỉ nhận latin-1, mà tên tệp có dấu tiếng Việt ⇒ mã hoá % (không đổi nghĩa: vẫn
    # là "khoá tệp", khớp 1-1).
    return f'"{quote(key, safe="/")}"'


def _khop_etag(if_none_match: str | None, etag: str) -> bool:
    """`If-None-Match` có thể là `*`, một danh sách `"a", "b"`, hoặc dạng yếu `W/"a"`."""
    if not if_none_match:
        return False
    for phan in if_none_match.split(","):
        phan = phan.strip()
        if phan == "*" or phan.removeprefix("W/") == etag:
            return True
    return False


def _phat(stream: LuongTep) -> Iterator[bytes]:
    """Bọc luồng để `finally` đóng nó cả khi client ngắt giữa chừng (Starlette bỏ dở vòng lặp,
    generator bị thu dọn ⇒ `finally` chạy). Hết luồng bình thường thì `BackgroundTask` đóng —
    `close()` gọi hai lần vô hại."""
    try:
        yield from stream
    finally:
        stream.close()


@router.get("/{key:path}")
def download_file(
    key: str,
    user: FileUser,
    db: Annotated[Session, Depends(get_db)],
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
    if_none_match: Annotated[str | None, Header()] = None,
    w: Annotated[int | None, Query(description="Ảnh thu nhỏ: 160 hoặc 320 (px, cạnh ngắn)")] = None,
) -> Response:
    # Kiểm khoá TRƯỚC khi chạm storage: `key` tới thẳng từ URL người dùng gõ.
    if not is_safe_key(key):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Đường dẫn tệp không hợp lệ")
    # Ảnh nhỏ mang quyền của ảnh GỐC; đọc thẳng `_thumb/…` là lách bảng quyền theo thư mục bên dưới.
    if key.startswith(anh_nho.TIEN_TO):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")
    if w is not None and w not in anh_nho.CO_CHO_PHEP:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cỡ ảnh thu nhỏ không hợp lệ")

    doan = key.split("/")
    # Ảnh khuôn mặt (08/12/2026): gác theo CHỦ ẢNH và phạm vi phòng ban, không theo bảng thư mục —
    # bảng đó mặc định mở cho ai đăng nhập. Đứng TRƯỚC nhánh 304 và ảnh thu nhỏ.
    if doan[0] in (anh_cham_cong.THU_MUC_ANH, anh_cham_cong.THU_MUC_MAU):
        if phan_he.tat(phan_he.KHUON_MAT):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp")
        chu = doan[1] if len(doan) == 3 else ""
        if not (chu.isascii() and chu.isdigit()
                and anh_cham_cong.duoc_xem_anh(db, authz, user, int(chu))):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền xem tệp này")
    khoa = _khoa_quyen(db, doan)
    # `any`: có MỘT khoá đọc được là đủ — nhiều khoá ở đây nghĩa là "nhiều nhóm người cùng có lý do
    # chính đáng nhìn tấm ảnh này", không phải "phải có đủ cả hai".
    duoc = not khoa or any(authz.can(user, m, "read") for m in khoa)
    if duoc and doan[0] == "hr":
        duoc = _ho_so_trong_pham_vi(db, authz, doan, user)
    elif duoc:
        duoc = _ban_ghi_trong_pham_vi(db, authz, doan, key, user)
    if not duoc and not (
            _xem_ban_to(db, doan[0], user) or _tep_ho_so_cua_toi(db, key, user)
            or _tep_cua_viec_duyet(db, doan, key, user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền xem tệp này")

    # Kiểm quyền ở TRÊN đã chạy xong: 304 chỉ nói "bản bạn đang giữ vẫn đúng", nhưng người mất
    # quyền vẫn phải nhận 403 chứ không được xác nhận gì.
    thu_nho = w is not None and anh_nho.thu_nho_duoc(key)
    etag = _etag(key)
    if thu_nho:
        etag = f'{etag[:-1]}@w{w}"'
    headers = {
        "Cache-Control": _CACHE_VINH_VIEN,
        "ETag": etag,
        # Tệp phục vụ CÙNG origin với app: không có `nosniff` + `attachment` thì một `.html`/`.svg`
        # chèn script, mở thẳng đường dẫn là script chạy với phiên của người đang xem. `nosniff`
        # chặn trình duyệt tự đoán lại kiểu; `attachment` ép tải về mọi thứ không nằm trong danh
        # sách xem-trước.
        "X-Content-Type-Options": "nosniff",
    }
    if _khop_etag(if_none_match, etag):
        # KHÔNG mở luồng MinIO — cả mục đích của 304 là khỏi kéo byte nào.
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)

    store = get_storage()
    if thu_nho:
        # Sinh lần đầu (một lần cho mỗi ảnh × cỡ), sau đó phục vụ y như tệp thường. Không thu nhỏ
        # được (ảnh hỏng, gốc > 25 MB) ⇒ phục vụ ảnh gốc: màn vẫn có ảnh, chỉ nặng hơn. Hai trường
        # hợp đó cố định theo tệp nên trình duyệt cache ảnh gốc dưới URL ảnh nhỏ cũng không sai.
        key = anh_nho.dam_bao_anh_nho(store, key, w) or key
    if settings.kho_tep_qua_nginx and isinstance(store, MinioStorage):
        # Quyền đã kiểm xong ⇒ giao nginx kéo byte thẳng từ MinIO. Python bơm từng khúc qua threadpool
        # thì 200 người mở màn có ảnh là nghẽn cả app (đo 29/09/2026: p50 54s, 3,5 lõi cho 3,4 MB/s).
        # Kiểu tệp lấy theo ĐUÔI (không hỏi MinIO — thêm một lượt mạng) và ký vào đường dẫn, nên
        # content-type người gửi khai lúc tải lên không bao giờ tới được trình duyệt. Header trả về
        # (ETag, Cache-Control, nosniff) do `location /_kho_tep/` gắn — xem frontend/nginx.conf.
        media = mimetypes.guess_type(key)[0] or "application/octet-stream"
        return Response(status_code=status.HTTP_200_OK, headers={
            "X-Accel-Redirect": "/_kho_tep/",
            "X-Kho-Duong": store.duong_ky_san(key, kieu=media, trinh_bay=_content_disposition(key, media)),
            "X-Tep-Etag": etag,
        })

    try:
        stream, size, content_type = store.open_stream(key)
    except StorageFileNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tệp") from None

    if size is not None:
        headers["Content-Length"] = str(size)
    # LocalStorage không giữ content-type → đoán theo đuôi file.
    media = content_type or mimetypes.guess_type(key)[0] or "application/octet-stream"
    headers["Content-Disposition"] = _content_disposition(key, media)
    return StreamingResponse(
        _phat(stream), media_type=media, headers=headers, background=BackgroundTask(stream.close),
    )


# Kiểu được MỞ NGAY trong trình duyệt — đúng những gì các màn xem trước (ảnh thu nhỏ, PDF trong
# khung). SVG cố ý KHÔNG có: nó là tài liệu chạy được script. `<img src>` vẫn vẽ được SVG vì thẻ ảnh
# bỏ qua `Content-Disposition` và không chạy script bên trong.
_XEM_TRONG_TRINH_DUYET = frozenset({
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "application/pdf",
})
# `storage.make_key` đặt 8 ký tự hex + "_" trước tên để hai tệp trùng tên không đè nhau.
_MA_NGAU_NHIEN = re.compile(r"^[0-9a-f]{8}_")


def _content_disposition(key: str, media: str) -> str:
    ten = _MA_NGAU_NHIEN.sub("", key.rsplit("/", 1)[-1], count=1) or "tep"
    kieu = "inline" if media.split(";", 1)[0].strip().lower() in _XEM_TRONG_TRINH_DUYET else "attachment"
    # Header HTTP chỉ nhận latin-1 ⇒ `filename` là bản ASCII dự phòng, tên có dấu đi qua
    # `filename*` (RFC 5987/6266) — trình duyệt hiện đại ưu tiên cái sau.
    ascii_ten = re.sub(r'[^\x20-\x7e]|["\\]', "_", ten)
    return f"{kieu}; filename=\"{ascii_ten}\"; filename*=UTF-8''{quote(ten, safe='')}"
