"""Dựng dịch vụ Phiếu giao hàng từ một phiên DB. Router, loại duyệt và khâu phân việc cùng gọi một chỗ."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...repositories.delivery_repo import DeliveryRepository
from ...repositories.employee_repo import EmployeeRepository
from ...repositories.order_repo import OrderRepository
from ...repositories.rbac_repo import DepartmentRepository
from ...repositories.user_repo import UserRepository
from ..delivery_service import DeliveryService
from . import PhieuGiaoHangService


def dung_yeu_cau_kho(db: Session):
    """Service YÊU CẦU KHO của chính họ — dựng đúng như `routers/kho_request.py` đang dựng.

    Giao hàng KHÔNG tự đẻ chứng từ; nó gọi đúng cửa mà mọi bộ phận khác gọi. Nhờ vậy luật kho
    (mặt hàng có thật, đơn vị đổi được, tạo là duyệt luôn) áp cho giao hàng miễn phí.
    """
    from ...repositories.don_vi_do_repo import DonViDoRepository
    from ...repositories.document_sequence_repo import DocumentSequenceRepository
    from ...repositories.stock_lot_repo import StockLotRepository, StockThresholdRepository
    from ...repositories.stock_request_repo import StockRequestRepository
    from ...repositories.vat_lieu_kho_repo import VatLieuKhoRepository
    from ..sequence_service import SequenceService
    from ..stock_request_service import StockRequestService
    from ..vat_lieu_kho_service import VatLieuKhoService

    return StockRequestService(
        StockRequestRepository(db),
        StockLotRepository(db),
        StockThresholdRepository(db),
        SequenceService(DocumentSequenceRepository(db)),
        hang=VatLieuKhoService(VatLieuKhoRepository(db), DonViDoRepository(db)),
    )


def dung_dich_vu(db: Session) -> PhieuGiaoHangService:
    # DeliveryService KHÔNG nối kho: lên chuyến không tự gửi kho, phiếu gom thành một đề nghị.
    delivery = DeliveryService(DeliveryRepository(db), OrderRepository(db), EmployeeRepository(db),
                               UserRepository(db), DepartmentRepository(db))
    return PhieuGiaoHangService(db, delivery=delivery, stock_requests=dung_yeu_cau_kho(db))
