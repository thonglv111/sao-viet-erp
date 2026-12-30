"""Mười khâu chuyển việc, khai MỘT lần ở đây (bản gốc `server/assignment/steps.ts`).

Mỗi khâu: chứng từ nguồn, chứng từ phải lập, và `do_con_lai(db, ids)` đo còn bao nhiêu. Phép đo GỌI
ĐÚNG hàm mà màn hàng chờ đang chạy dùng; không viết công thức thứ hai. `do_con_lai` trả đủ mọi id được
hỏi: hết việc (hoặc nguồn không đủ điều kiện) thì `con == 0`. Nguồn bị hủy phân biệt với làm xong là việc
của máy sinh việc, không phải của phép đo.

Đổi nguồn một khâu (Phiếu giao hàng, gói G): thay `loai_nguon` và `do_con_lai` của đúng khâu đó, máy sinh
việc không đổi.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from types import SimpleNamespace

from sqlalchemy.orm import Session

from ...models.order import STATUS_ORDERED
from ...models.phan_viec import PhanViec
from ...models.purchase import PR_APPROVED, PR_DRAFT, PR_PARTIALLY_RECEIVED, PR_PURCHASED, PR_RECEIVED, PR_REJECTED
from ...models.role import SCOPE_ALL, SCOPE_DEPARTMENT
from ...models.quotation import STATUS_ACCEPTED
from ...models.stock_request import REQUEST_FULFILLABLE
from ...phan_he import module_bi_tat
from ...repositories.phan_viec_repo import PhanViecRepository


@dataclass(frozen=True)
class ConLai:
    #: Còn bao nhiêu: số lượng, số món, số dòng, hay số tiền với khâu thu chi.
    con: float = 0
    #: `{id dòng nguồn: còn}`; rỗng ở khâu đếm theo chứng từ hay theo tiền.
    dong: dict[int, float] = field(default_factory=dict)
    #: Tiền còn lại, chỉ có ở khâu `co_tien`; router chỉ trả cho người đọc được `module_dich`.
    tien: int | None = None
    #: `{id dòng nguồn: đã làm}`; None ở khâu không đếm được (theo chứng từ hay theo tiền).
    da: dict[int, float] | None = None
    #: `{id dòng nguồn: đơn vị tính}`.
    dvt: dict[int, str] = field(default_factory=dict)
    #: Còn việc nhưng chưa làm được (đơn còn phải giao mà kho chưa có hàng): chưa sinh việc mới, việc đang mở
    #: giữ nguyên chứ không tính là xong.
    cho_hang: bool = False


DoConLai = Callable[[Session, Sequence[int]], dict[int, ConLai]]


@dataclass(frozen=True)
class Khau:
    khoa: str
    ten: str
    loai_nguon: str
    loai_dich: str
    #: Module của chứng từ phải lập: quyền lập, quyền xem tiền, phân hệ bật hay tắt.
    module_dich: str
    do_con_lai: DoConLai
    #: Việc sinh ra lúc nào, nói đúng điều kiện của `do_con_lai`. Đổi phép đo thì sửa câu này.
    khi: str
    tach_dong: bool = False
    co_tien: bool = False
    #: `(db, ids) -> {id nguồn: {id dòng nguồn: id người | None}}`: màn nghiệp vụ đã có chỗ giao người thì
    #: việc theo người đó, không tạo người giữ việc thứ hai. Dòng chưa có chỗ ghi người thì không có mặt.
    nguoi_theo_dong: Callable[[Session, Sequence[int]], dict[int, dict[int, int | None]]] | None = None
    #: `(db, id nguồn, id dòng | None, id người | None, id người làm)`: ghi người giữ việc sang màn nghiệp vụ.
    ghi_nguoi: Callable[[Session, int, list[int] | None, int | None, int | None], None] | None = None
    #: "Người xong" là người bấm thao tác làm việc hết, không phải người đang giữ.
    xong_boi_nguoi_bam: bool = False
    #: Phần mềm thường tự làm xong ngay sau khi sinh: tin "việc mới" để lượt quét gửi nếu việc còn mở.
    bao_sau: bool = False
    #: Thao tác trên `module_dich` người làm phải có đủ thì nút làm mới hiện: màn lập đòi gì khai nấy.
    #: Trống là khâu chưa nối màn lập điền sẵn.
    quyen_lap: tuple[str, ...] = ()
    #: `(db, việc) -> {id việc: ô cần thêm ngoài quyen_lap}`: khâu mà ô cần có tùy phần còn lại của từng việc.
    quyen_theo_viec: Callable[[Session, Sequence[PhanViec]], dict[int, tuple[str, ...]]] | None = None
    #: `(phân hệ, ô, chữ trên ma trận)`: ô nằm ở phân hệ khác mà ma trận bày dưới màn của khâu, hoặc ô
    #: mà ma trận gọi tên khác.
    quyen_ngoai: tuple[tuple[str, str, str], ...] = ()
    #: Vai được chọn nhận việc phải có đủ các ô này, thiếu thì tab Phân việc cảnh báo bằng mã `canh_bao_vai`.
    #: Ô của `module_dich`; ô ở phân hệ khác ghi "phân_hệ:ô".
    quyen_vai: tuple[str, ...] = ("create",)
    canh_bao_vai: str = "cannotCreate"
    #: `(db, người, quyền, việc) -> {id việc: ô còn thiếu}`: cửa lưu đòi thêm thứ tùy chính chứng từ nguồn.
    thieu_them: Callable[[Session, object, object, Sequence[PhanViec]], dict[int, list[str]]] | None = None
    #: `() -> module vai nhận phải Xem được` để làm trọn việc; thiếu thì cảnh báo mã `canh_bao_xem`.
    vai_can_xem: Callable[[], tuple[str, ...]] | None = None
    canh_bao_xem: str = ""
    #: `(db, id nguồn) -> id còn mỗi phần cọc`, để thẻ việc nói "Còn thu cọc".
    chi_con_coc: Callable[[Session, Sequence[int]], set[int]] | None = None
    #: Nguồn chỉ còn phiếu đã lập mà chưa gửi duyệt.
    cho_gui: Callable[[Session, Sequence[int]], set[int]] | None = None
    #: Đơn mua đã duyệt mà chưa đặt nhà cung cấp: chưa ghi đợt nhận được.
    cho_dat: Callable[[Session, Sequence[int]], set[int]] | None = None


def _theo_dong(ids: Sequence[int], dong: dict[int, dict[int, float]], tien: dict[int, int] | None = None,
               da: dict[int, dict[int, float]] | None = None, dvt: dict[int, dict[int, str]] | None = None):
    return {i: ConLai(con=sum(dong.get(i, {}).values()), dong=dong.get(i, {}),
                      tien=None if tien is None else tien.get(i, 0),
                      da=None if da is None else da.get(i, {}), dvt=(dvt or {}).get(i, {})) for i in ids}


def _bao_gia(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Khách đồng ý mà đơn chưa chốt. Chốt đơn là báo giá sang `converted_to_order`."""
    st = PhanViecRepository(db).trang_thai_bao_gia(ids)
    return {i: ConLai(con=1 if st.get(i) == STATUS_ACCEPTED else 0) for i in ids}


def _lenh_sx(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Dòng đơn chưa có lệnh (điều kiện của `/api/lsx/chua-co-lenh`) hoặc có lệnh chưa Sẵn sàng. Chốt đơn
    đủ cọc thì lệnh Nháp tự sinh, nên đo riêng "chưa có lệnh" là việc đóng ngay lúc mở."""
    from ...repositories.lsx_repo import LsxRepository

    don = PhanViecRepository(db).don_ban(ids)
    repo = LsxRepository(db)
    ra: dict[int, dict[int, float]] = {}
    dong_ids = [ln.id for o in don for ln in o.lines]
    for order_id, line_id in repo.dong_don_trong_pham_vi(dong_ids, owner_ids=None):
        ra.setdefault(order_id, {})[line_id] = 1
    for x in repo.lenh_chua_san_sang_cua_don(ids):
        ra.setdefault(x.order_id, {})[x.order_line_id] = 1
    da = {o.id: {ln.id: 1 for ln in o.lines if ln.id not in ra.get(o.id, {})}
          for o in don if o.status == STATUS_ORDERED}
    return _theo_dong(ids, ra, da=da, dvt={o.id: {ln.id: "dòng" for ln in o.lines} for o in don})


def _nguoi_lam_lenh(db: Session, ids: Sequence[int]) -> dict[int, dict[int, int | None]]:
    """Người phụ trách của lệnh chưa Sẵn sàng (màn Lệnh sản xuất, nút Giao), theo dòng đơn."""
    from ...repositories.lsx_repo import LsxRepository

    ra: dict[int, dict[int, int | None]] = {}
    for x in LsxRepository(db).lenh_chua_san_sang_cua_don(ids):
        ra.setdefault(x.order_id, {})[x.order_line_id] = x.nguoi_phu_trach_id
    return ra


def _ghi_nguoi_lam_lenh(db: Session, don_id: int, dong_ids: list[int] | None, nguoi_id: int | None,
                        boi_id: int | None) -> None:
    """Người giữ việc thành người phụ trách lệnh, qua đúng hàm giao lệnh; `None` là về chưa giao."""
    from ...repositories.audit_repo import AuditLogRepository
    from ...repositories.document_sequence_repo import DocumentSequenceRepository
    from ...repositories.lsx_repo import LsxRepository
    from ..lsx_giao import LsxGiaoService
    from ..lsx_service import LsxService
    from ..sequence_service import SequenceService

    repo = LsxRepository(db)
    lsx_ids = [x.id for x in repo.lenh_chua_san_sang_cua_don([don_id])
               if dong_ids is None or x.order_line_id in dong_ids]
    if lsx_ids:
        LsxGiaoService(LsxService(db, repo, AuditLogRepository(db), SequenceService(
            DocumentSequenceRepository(db)))).dat_phu_trach(lsx_ids, nguoi_id, boi_id)


def _quyen_lam_lenh(db: Session, ds: Sequence[PhanViec]) -> dict[int, tuple[str, ...]]:
    """Còn dòng chưa có lệnh thì phải tạo được (nút tạo lệnh cho dòng đơn đòi Thêm và Giao lệnh); còn lệnh
    chưa Sẵn sàng thì phải sửa được lệnh."""
    from ...repositories.lsx_repo import LsxRepository

    repo = LsxRepository(db)
    ids = sorted({v.nguon_id for v in ds})
    chua_xuong: dict[int, set[int]] = {}
    for x in repo.lenh_chua_san_sang_cua_don(ids):
        chua_xuong.setdefault(x.order_id, set()).add(x.order_line_id)
    dong_ids = [ln.id for o in PhanViecRepository(db).don_ban(ids) for ln in o.lines]
    chua_co: dict[int, set[int]] = {}
    for order_id, line_id in repo.dong_don_trong_pham_vi(dong_ids, owner_ids=None):
        chua_co.setdefault(order_id, set()).add(line_id)

    def cua(v: PhanViec, dong: dict[int, set[int]]) -> bool:
        co = dong.get(v.nguon_id, set())
        return bool(co & set(v.dong_ids) if v.dong_ids else co)

    return {v.id: (*(("create", "reassign") if cua(v, chua_co) else ()),
                   *(("update",) if cua(v, chua_xuong) else ())) for v in ds}


def _phieu_giao(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Đúng số màn lập phiếu giao đang bày (`hang_de_giao`): đặt trừ đã giao trừ đang giữ cho phiếu đã gửi
    kho hay đang chờ duyệt. Kho chưa có món nào thì `cho_hang`."""
    from ..phieu_giao_hang.dung import dung_dich_vu

    don = [o for o in PhanViecRepository(db).don_ban(ids) if o.status == STATUS_ORDERED]
    hang = dung_dich_vu(db).hang_de_giao(don)
    dong = {o: {c["order_line_id"]: c["con_phai_giao"] for c in ds if c["con_phai_giao"] > 0}
            for o, ds in hang.items()}
    # "Đã làm" của việc này là số đã lên phiếu (đã giao hay còn chờ kho), phần bù của "Còn".
    da = {o: {c["order_line_id"]: max(c["dat"] - c["con_phai_giao"], 0) for c in ds} for o, ds in hang.items()}
    dvt = {o: {c["order_line_id"]: c["dvt"] for c in ds} for o, ds in hang.items()}
    ra = _theo_dong(ids, dong, da=da, dvt=dvt)
    for o, ds in hang.items():
        if ra[o].con > 0 and not any(c["giao_duoc"] > 0 for c in ds):
            ra[o] = replace(ra[o], cho_hang=True)
    return ra


def _thieu_xem_don_giao(db: Session, user, authz, ds: Sequence[PhanViec]) -> dict[int, list[str]]:
    """Màn lập phiếu giao chỉ mở đơn nằm trong phạm vi Phiếu giao hàng của người làm."""
    from ...repositories.order_repo import OrderRepository

    pham_vi = authz.scope_for(user, "phieu_giao_hang") or "own"
    duoc = OrderRepository(db).id_trong_pham_vi([v.nguon_id for v in ds], scope=pham_vi, actor=user)
    return {v.id: ["Xem đơn này ở Phiếu giao hàng"] for v in ds if v.nguon_id not in duoc}


def _hoa_don_ban(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Lượt khách đã nhận còn phần chưa ghi — `hoa_don_ban/hang_cho.py`. Nguồn đang là ĐƠN (một đơn nhiều
    lượt); có Phiếu giao hàng thì đổi nguồn sang phiếu."""
    from ...repositories.hoa_don_ban_repo import HoaDonBanRepository
    from ..hoa_don_ban.hang_cho import luot_chua_ghi_cua_don

    repo = HoaDonBanRepository(db)
    dong: dict[int, dict[int, float]] = {}
    tien: dict[int, int] = {}
    da: dict[int, dict[int, float]] = {}
    dvt: dict[int, dict[int, str]] = {}
    for don in repo.don_chot_co_luot(list(ids)):
        for (lid, _kind, _luot), ghi in repo.da_ghi_theo_cap(don.id).items():
            cua = da.setdefault(don.id, {})
            cua[lid] = cua.get(lid, 0) + int(ghi.get("qty", 0))
        da.setdefault(don.id, {})
        dvt[don.id] = {ln.id: ln.don_vi_tinh for ln in don.lines}
        for luot in luot_chua_ghi_cua_don(repo, don):
            tien[don.id] = tien.get(don.id, 0) + int(luot["gia_tri_con"])
            cua_don = dong.setdefault(don.id, {})
            for d in luot["dong"]:
                cua_don[d["order_line_id"]] = cua_don.get(d["order_line_id"], 0) + d["qty_con"]
    return _theo_dong(ids, dong, tien, da, dvt)


def _mon_dat_mua(db: Session, ids: Sequence[int]):
    """`(yêu cầu, món, đơn đang giữ, tình trạng)` từng món còn sống: "cho_lap" (cùng luật tab "Chờ lập
    đơn"), "cho_gui" (đã vào đơn nhưng đơn còn Nháp hay bị từ chối), "xong" (đơn đã rời Nháp)."""
    from ..purchase_service import don_theo_dong, mon_cho_lap

    for yc in PhanViecRepository(db).yeu_cau_mua(ids):
        for line, _bac, phieu, _pl in don_theo_dong(yc):
            if line.cancelled_at is not None:
                continue
            if mon_cho_lap(yc, line, phieu):
                yield yc, line, phieu, "cho_lap"
            elif phieu is not None and phieu.status in (PR_DRAFT, PR_REJECTED):
                yield yc, line, phieu, "cho_gui"
            else:
                yield yc, line, phieu, "xong"


def _dat_mua(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Món chưa vào đơn mua, hoặc đơn giữ nó chưa gửi đi: đơn nằm ở Nháp thì cả dây sau đứng yên."""
    ra: dict[int, dict[int, float]] = {}
    da: dict[int, dict[int, float]] = {}
    dvt: dict[int, dict[int, str]] = {}
    for yc, line, _phieu, tinh_trang in _mon_dat_mua(db, ids):
        (da if tinh_trang == "xong" else ra).setdefault(yc.id, {})[line.id] = float(line.quantity)
        dvt.setdefault(yc.id, {})[line.id] = line.unit
    return _theo_dong(ids, ra, da=da, dvt=dvt)


def _cho_gui(db: Session, ids: Sequence[int]) -> set[int]:
    """Yêu cầu không còn món chờ lập đơn, chỉ còn đơn chưa gửi duyệt."""
    cac: dict[int, set[str]] = {}
    for yc, _line, _phieu, tinh_trang in _mon_dat_mua(db, ids):
        cac.setdefault(yc.id, set()).add(tinh_trang)
    return {i for i, t in cac.items() if "cho_gui" in t and "cho_lap" not in t}


def _cho_dat(db: Session, ids: Sequence[int]) -> set[int]:
    from ...repositories.purchase_repo import PurchaseRequestRepository

    return {po.id for po in PurchaseRequestRepository(db).list_theo_ids(list(ids)) if po.status == PR_APPROVED}


def _nhan_hang(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Số đặt trừ số đã nhận (`da_giao_theo_dong`) của đơn mua đã duyệt còn chờ hàng."""
    from ...repositories.purchase_repo import PurchaseRequestRepository
    from ..purchase_service import da_giao_theo_dong, qty_thuc_nhan

    ra: dict[int, dict[int, float]] = {}
    da: dict[int, dict[int, float]] = {}
    dvt: dict[int, dict[int, str]] = {}
    for po in PurchaseRequestRepository(db).list_theo_ids(list(ids)):
        dvt[po.id] = {ln.id: ln.unit for ln in po.lines}
        if po.status == PR_RECEIVED:
            da[po.id] = {ln.id: float(ln.quantity) for ln in po.lines}
        if po.status not in (PR_APPROVED, PR_PURCHASED, PR_PARTIALLY_RECEIVED):
            continue
        da_giao = da_giao_theo_dong(po)
        con: dict[int, float] = {}
        for ln in po.lines:
            # Đơn chưa có đợt nào: chỉ đơn nhận dở kiểu cũ mới đọc cột số thực nhận, còn lại là chưa nhận gì.
            nhan = (qty_thuc_nhan(ln, da_giao)
                    if da_giao is not None or po.status == PR_PARTIALLY_RECEIVED else 0.0)
            if float(ln.quantity) - nhan > 0:
                con[ln.id] = float(ln.quantity) - nhan
            da.setdefault(po.id, {})[ln.id] = min(nhan, float(ln.quantity))
        ra[po.id] = con
    return _theo_dong(ids, ra, da=da, dvt=dvt)


def _hoa_don_mua(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Dòng đợt nhận còn chưa ghi hóa đơn — `hoa_don_mua/hang_cho.py`. Nguồn là ĐỢT NHẬN."""
    from ...repositories.hoa_don_mua_repo import HoaDonMuaRepository
    from ..hoa_don_mua.ghi import HoaDonMuaService

    svc = HoaDonMuaService(HoaDonMuaRepository(db), None)
    hoi = set(ids)
    phieu = svc.repo.phieu_co_dong_dot_chua_ghi_het(list(ids))
    dong: dict[int, dict[int, float]] = {}
    tien: dict[int, int] = {}
    for d in svc.dong_chua_ghi_cua_phieu(phieu) if phieu else []:
        dot = d["delivery_id"]
        if dot not in hoi:
            continue
        dong.setdefault(dot, {})[d["purchase_delivery_line_id"]] = d["con_lai"]
        tien[dot] = tien.get(dot, 0) + int(d["thanh_tien_goi_y"])
    da: dict[int, dict[int, float]] = {}
    dvt: dict[int, dict[int, str]] = {}
    for dot, lid, so, don_vi in PhanViecRepository(db).dong_dot(ids):
        da.setdefault(dot, {})[lid] = max(so - dong.get(dot, {}).get(lid, 0), 0)
        dvt.setdefault(dot, {})[lid] = don_vi
    return _theo_dong(ids, dong, tien, da, dvt)


def _phieu_kho(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """`StockRequestService.con_lai` của yêu cầu kho còn cấp được."""
    from ..stock_request_service import StockRequestService

    ra: dict[int, dict[int, float]] = {}
    da: dict[int, dict[int, float]] = {}
    dvt: dict[int, dict[int, str]] = {}
    for yc in PhanViecRepository(db).yeu_cau_kho(ids):
        if yc.trang_thai in REQUEST_FULFILLABLE:
            ra[yc.id] = {ln.id: con for ln in yc.lines if (con := StockRequestService.con_lai(ln)) > 0}
        da[yc.id] = {ln.id: float(ln.sl_da_ung or 0) for ln in yc.lines}
        dvt[yc.id] = {ln.id: ln.dvt for ln in yc.lines}
    return _theo_dong(ids, ra, da=da, dvt=dvt)


def _theo_tien(ids: Sequence[int], tien: dict[int, int]) -> dict[int, ConLai]:
    return {i: ConLai(con=tien.get(i, 0), tien=tien.get(i, 0)) for i in ids}


def _phieu_thu(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """Cọc chưa thu đủ và hóa đơn khách chưa trả hết — `ban_hang_cho_thu_chi.py`, theo đơn."""
    from ...repositories.accounting_repo import AccountingRepository
    from ..ban_hang_cho_thu_chi import coc_cho_thu, hoa_don_cho_thu

    svc = SimpleNamespace(repo=AccountingRepository(db))  # hai hàm này chỉ đọc `svc.repo`
    tien: dict[int, int] = {}
    for r in coc_cho_thu(svc, list(ids)):
        tien[r["order_id"]] = tien.get(r["order_id"], 0) + int(r["con_thieu"])
    for r in hoa_don_cho_thu(svc, list(ids)):
        tien[r["order_id"]] = tien.get(r["order_id"], 0) + int(r["con_no"])
    return _theo_tien(ids, tien)


def _coc_va_hoa_don(db: Session, ids: Sequence[int]) -> tuple[set[int], set[int]]:
    """`(đơn còn cọc, đơn còn nợ hóa đơn)`."""
    from ...repositories.accounting_repo import AccountingRepository
    from ..ban_hang_cho_thu_chi import coc_cho_thu, hoa_don_cho_thu

    svc = SimpleNamespace(repo=AccountingRepository(db))
    return ({r["order_id"] for r in coc_cho_thu(svc, list(ids))},
            {r["order_id"] for r in hoa_don_cho_thu(svc, list(ids))})


def _chi_con_coc(db: Session, ids: Sequence[int]) -> set[int]:
    coc, no = _coc_va_hoa_don(db, ids)
    return coc - no


def _thieu_xem_don(db: Session, user, authz, ds: Sequence[PhanViec]) -> dict[int, list[str]]:
    """Cửa thu cọc (`POST /orders/{id}/deposit-receipts`) còn đọc phạm vi Đơn hàng bán trên chính đơn đó."""
    from ...models.order import SOURCE_THUONG_MAI
    from ...repositories.order_repo import OrderRepository
    from ..quyen_loai_chung_tu import DON_SAN_XUAT, DON_THUONG_MAI, tach_loai

    coc, _no = _coc_va_hoa_don(db, [v.nguon_id for v in ds])
    if not coc:
        return {}
    repo = OrderRepository(db)
    nhom: dict[str, set[int]] = {}
    for don_id, nguon in repo.loai_don(coc).items():
        module = DON_THUONG_MAI if tach_loai() and nguon == SOURCE_THUONG_MAI else DON_SAN_XUAT
        nhom.setdefault(module, set()).add(don_id)
    cau: dict[int, str] = {}
    for module, ids in nhom.items():
        pham_vi = authz.scope_for(user, module)
        ten = "Đơn thương mại" if module == DON_THUONG_MAI else "Đơn hàng bán"
        for don_id in ids - repo.id_trong_pham_vi(ids, scope=pham_vi or "own", actor=user):
            cau[don_id] = f"Xem ở {ten}" if pham_vi is None else f"Xem đơn này ở {ten}"
    return {v.id: [cau[v.nguon_id]] for v in ds if v.nguon_id in cau}


def _thieu_xem_bao_gia(db: Session, user, authz, ds: Sequence[PhanViec]) -> dict[int, list[str]]:
    """Cửa `POST /api/orders` đọc phạm vi Đơn hàng bán trên chính báo giá."""
    from ...repositories.quotation_repo import QuotationRepository

    pham_vi = authz.scope_for(user, "don_hang_ban") or "own"
    duoc = QuotationRepository(db).id_trong_pham_vi([v.nguon_id for v in ds], scope=pham_vi, actor=user)
    return {v.id: ["Xem báo giá này ở Đơn hàng bán"] for v in ds if v.nguon_id not in duoc}


def _thieu_xem_yeu_cau(db: Session, user, authz, ds: Sequence[PhanViec]) -> dict[int, list[str]]:
    """Form đơn mua dựng từ chính yêu cầu: không thấy yêu cầu thì mở ra trống. Đơn chưa gửi của người khác
    mà ngoài phạm vi Mua hàng thì không mở, không gửi được."""
    from ..purchase_service import PurchaseService

    nguon = [v.nguon_id for v in ds]
    ra: dict[int, list[str]] = {}
    if not PurchaseService._sees_all_department_requests(SimpleNamespace(authz=authz), user):
        phong = {yc.id: yc.requesting_department_id for yc in PhanViecRepository(db).yeu_cau_mua(nguon)}
        for v in ds:
            if phong.get(v.nguon_id) != user.department_id:
                ra.setdefault(v.id, []).append("Xem yêu cầu này ở Yêu cầu mua hàng")
    nguoi_lap: dict[int, set[int]] = {}
    for _yc, line, phieu, tinh_trang in _mon_dat_mua(db, nguon):
        if tinh_trang == "cho_gui":
            nguoi_lap.setdefault(line.id, set()).add(phieu.created_by_user_id)
    duoc = _nguoi_lap_don_thay_duoc(db, user, authz) if nguoi_lap else None
    if duoc is not None:
        for v in ds:
            if any(nguoi_lap.get(d, set()) - duoc for d in (v.dong_ids or nguoi_lap)):
                ra.setdefault(v.id, []).append("Xem đơn này ở Mua hàng")
    return ra


def _thieu_nhan_hang(db: Session, user, authz, ds: Sequence[PhanViec]) -> dict[int, list[str]]:
    """Đơn phải nằm trong phạm vi Mua hàng của người làm, không thì mở và ghi đợt đều không được."""
    from ...repositories.purchase_repo import PurchaseRequestRepository

    duoc = _nguoi_lap_don_thay_duoc(db, user, authz)
    if duoc is None:
        return {}
    nguoi_lap = {po.id: po.created_by_user_id
                 for po in PurchaseRequestRepository(db).list_theo_ids([v.nguon_id for v in ds])}
    return {v.id: ["Xem đơn này ở Mua hàng"] for v in ds if nguoi_lap.get(v.nguon_id) not in duoc}


def _nguoi_lap_don_thay_duoc(db: Session, user, authz) -> set[int] | None:
    """Đơn mua của những ai thì người này mở được; None = của mọi người."""
    from ...repositories.user_repo import UserRepository
    from ..purchase_service import PurchaseService

    gia = SimpleNamespace(authz=authz, users=UserRepository(db))
    pham_vi = PurchaseService._purchase_scope(gia, user)
    if pham_vi == SCOPE_ALL:
        return None
    return set(PurchaseService._nguoi_cung_phong(gia, user)) if pham_vi == SCOPE_DEPARTMENT else {user.id}


def _module_don() -> tuple[str, ...]:
    from ..quyen_loai_chung_tu import DON_SAN_XUAT, DON_THUONG_MAI, tach_loai

    return (DON_SAN_XUAT, DON_THUONG_MAI) if tach_loai() else (DON_SAN_XUAT,)


def _phieu_chi(db: Session, ids: Sequence[int]) -> dict[int, ConLai]:
    """`khoan_cho_chi`, hàm nuôi tab "Mua hàng chờ chi"."""
    from ...repositories.purchase_repo import PurchaseRequestRepository
    from ..purchase_service import _business_today, khoan_cho_chi

    hom_nay = _business_today()
    tien = {po.id: int(k["tong_can_chi"])
            for po in PurchaseRequestRepository(db).list_theo_ids(list(ids))
            if (k := khoan_cho_chi(po, hom_nay)) is not None}
    return _theo_tien(ids, tien)


KHAU: tuple[Khau, ...] = (
    Khau("lap_don_ban", "Lập đơn hàng bán", "bao_gia", "don_hang_ban", "don_hang_ban", _bao_gia,
         khi="Khi khách đã đồng ý báo giá mà đơn chưa chốt", quyen_lap=("create",), thieu_them=_thieu_xem_bao_gia),
    Khau("lap_lenh_sx", "Lập lệnh sản xuất", "don_hang_ban", "lenh_san_xuat", "san_xuat", _lenh_sx,
         khi="Khi đơn bán đã chuyển sang sản xuất còn dòng chưa có lệnh hoặc lệnh chưa Sẵn sàng",
         tach_dong=True, nguoi_theo_dong=_nguoi_lam_lenh, ghi_nguoi=_ghi_nguoi_lam_lenh,
         xong_boi_nguoi_bam=True, bao_sau=True, quyen_lap=("read",), quyen_theo_viec=_quyen_lam_lenh,
         quyen_vai=("read", "create", "update", "reassign"), canh_bao_vai="cannotDoOrder"),
    Khau("lap_phieu_giao", "Lập phiếu giao hàng", "don_hang_ban", "phieu_giao_hang", "phieu_giao_hang",
         _phieu_giao, khi="Khi đơn bán đã chốt còn hàng chưa giao và kho đã có hàng",
         tach_dong=True, quyen_lap=("read", "create"), thieu_them=_thieu_xem_don_giao,
         quyen_vai=("read", "create"), canh_bao_vai="cannotDeliver"),
    Khau("lap_hoa_don_ban", "Lập hóa đơn bán", "don_hang_ban", "hoa_don_ban", "hoa_don_ban", _hoa_don_ban,
         khi="Khi khách đã nhận hàng còn phần chưa ghi hóa đơn",
         co_tien=True, quyen_lap=("read", "create")),
    Khau("dat_mua", "Đặt mua", "yeu_cau_mua_hang", "don_mua_hang", "thu_mua", _dat_mua,
         khi="Khi yêu cầu mua hàng còn món chưa vào đơn mua", tach_dong=True, quyen_lap=("read", "create", "update"), cho_gui=_cho_gui,
         quyen_vai=("read", "create", "update"), canh_bao_vai="cannotBuy", thieu_them=_thieu_xem_yeu_cau),
    Khau("nhan_hang", "Nhận hàng", "don_mua_hang", "dot_nhan_hang", "thu_mua", _nhan_hang,
         khi="Khi đơn mua đã duyệt còn hàng chưa nhận",
         quyen_lap=("read", "update"), thieu_them=_thieu_nhan_hang,
         # Lưu đợt là tạo luôn yêu cầu nhập kho.
         quyen_ngoai=(("kho", "request", "Ghi đợt giao"),),
         quyen_vai=("read", "update", "kho:request"), canh_bao_vai="cannotReceive", cho_dat=_cho_dat),
    Khau("ghi_hoa_don_mua", "Ghi hóa đơn mua", "dot_nhan_hang", "hoa_don_mua", "hoa_don_mua", _hoa_don_mua,
         khi="Khi đợt nhận hàng còn dòng chưa ghi hóa đơn",
         # Ma trận gọi ô ghi của Hóa đơn mua là "Thao tác".
         co_tien=True, quyen_lap=("read",), quyen_ngoai=(("hoa_don_mua", "create", "Thao tác"),),
         quyen_vai=("read", "create"), canh_bao_vai="cannotInvoice"),
    Khau("lap_phieu_kho", "Lập phiếu kho", "yeu_cau_kho", "phieu_kho", "kho", _phieu_kho,
         khi="Khi yêu cầu kho đã duyệt còn hàng chưa nhập hoặc chưa xuất", quyen_lap=("read", "create"),
         canh_bao_vai="cannotIssue"),
    Khau("lap_phieu_thu", "Lập phiếu thu", "don_hang_ban", "phieu_thu", "phieu_thu", _phieu_thu,
         khi="Khi đơn bán còn cọc chưa thu đủ hoặc hóa đơn chưa thu hết", co_tien=True,
         thieu_them=_thieu_xem_don, vai_can_xem=_module_don, canh_bao_xem="cannotSeeOrder",
         chi_con_coc=_chi_con_coc,
         quyen_lap=("read", "create")),
    Khau("lap_phieu_chi", "Lập phiếu chi", "don_mua_hang", "phieu_chi", "phieu_chi", _phieu_chi,
         khi="Khi đơn mua đã duyệt còn cọc hoặc đợt hàng chưa trả đủ", co_tien=True,
         quyen_lap=("read", "create")),
)

_THEO_KHOA = {k.khoa: k for k in KHAU}


def khau_theo_khoa(khoa: str) -> Khau:
    return _THEO_KHOA[khoa]


def khau_dang_dung() -> list[Khau]:
    """Khâu thuộc phân hệ đang tắt thì không sinh việc."""
    return [k for k in KHAU if not module_bi_tat(k.module_dich)]
