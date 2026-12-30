"""Giao hàng — luật nghiệp vụ (docs/prd-giao-hang.md).

Router chỉ điều phối; mọi luật nằm ở đây. Sáu luật hay bị "sửa cho gọn" rồi vỡ:

1. **Trạng thái yêu cầu là HÀM** (`trang_thai_yeu_cau`) — chỉ `cho_len_ke_hoach`/`da_huy` được lưu.
   Đừng thêm cột: tầng dưới có 8 trạng thái × 4 kết quả, quên cập nhật ngược một nhánh là yêu cầu
   treo mãi ở "đang thực hiện".
2. **"Đã giao" luôn là `SUM`** từ `delivery_trip_lines` (repo). Không cache, không cột cộng dồn.
3. **Một yêu cầu chỉ MỘT lần giao đang chạy** (nghiệm thu #3) — điều kiện giữ cho luật 1 tính được.
4. **Trùng lịch tài xế thì CHẶN; sát giờ thì CẢNH BÁO** (PRD §6). Hai vế khác nhau, đừng gộp.
5. **`km >= 0`**, không phải `> 0`. Khách không nghe máy khi xe chưa lăn bánh thì 0 km là số THẬT.
   Số đồng hồ xuất phát LÙI so với số cuối của xe ⇒ CHẶN cho tới khi người bấm xác nhận
   (`xac_nhan_km_lon`); lớn hơn thì chỉ cảnh báo "chạy ngoài sổ". Số đồng hồ không còn ngưỡng
   `KM_CANH_BAO` (gỡ 13/10/2026) — ngưỡng đó chỉ còn cho ô km của chuyến ngoài lượt.
6. **Hàng ra khỏi kho thì PHẢI CÓ PHIẾU KHO — không có ngoại lệ cho giao khách.** Lên đơn giao
   ⇒ tạo luôn ĐÚNG MỘT `stock_requests` loại XUẤT cho mỗi chuyến, y như mọi bộ phận khác xin
   vật tư. Kho lập phiếu · ghi sổ · trừ tồn bằng chính luồng sẵn có; **không một dòng code nào
   bên kho bị sửa, kho không phải học gì mới**.

   Ba bản trước đều sai và đều bị chủ chốt bắt (19/08/2026): (a) tự sinh chứng từ lúc lưu kế
   hoạch; (b) dựng chứng từ song song `delivery_issue_requests` với nút *Duyệt* riêng — trong khi
   kho **không có bước duyệt** (bỏ từ 06/08/2026: tạo yêu cầu là duyệt luôn), họ **lập phiếu**;
   (c) lấy cớ "thành phẩm không có trong danh mục" để bỏ hẳn phiếu. Danh mục Giấy / Vật tư khác
   là danh mục PHẲNG, xưởng vẫn khai thành phẩm vào đó rồi nhập kho lấy số lượng — đường đã có
   sẵn, chỉ là tôi không hỏi.

   12/10/2026 bỏ hai nút bấm tay: *Gửi yêu cầu xuất kho* (lên đơn rồi thì kiểu gì cũng gửi) và
   *Đã lấy hàng* của tài xế (chỉ gác "đã gửi kho" nên bấm được cả khi kho chưa lập phiếu — hàng
   chưa ra mà chuyến đã giao xong). Nay KHO GHI SỔ phiếu xuất đủ (yêu cầu `done`) thì chuyến tự
   sang "Đã lấy hàng" (`sau_ghi_so_xuat`, móc ở `delivery_notify`).
"""
from __future__ import annotations

import secrets
import string
from datetime import date, datetime, time, timedelta, timezone

from .stock_request_service import StockRequestService
from .hoa_don_ban.gia_tri_luot import KIND_TRIP
from .hoa_don_ban.sua_xuat import so_khach_nhan_moi
from .thanh_pham_khai_bao import cum_ban, khai_mot_dong
from . import tin_dich_danh
from ..realtime import hub
from ..repositories.loc_danh_sach import ngay_vn
from ..repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from ..models.delivery import (
    HUONG_XU_LY,
    KM_CANH_BAO,
    LAN_GIAO_CO_HANG_DEN_TAY,
    LAN_GIAO_SUA_DUOC,
    LG_DA_HUY,
    LG_DA_LAY_HANG,
    LG_DA_LEN_KE_HOACH,
    LG_DA_TRA_HANG,
    LG_DANG_CHUAN_BI,
    LG_DANG_GIAO,
    LG_DANG_TRA_HANG,
    LG_GIAO_THIEU,
    LG_THANH_CONG,
    LG_THAT_BAI,
    XU_LY_TRA_VE,
    YC_CHO_LEN_KE_HOACH,
    YC_DA_HUY,
)
from ..models.delivery import LAN_GIAO_DANG_CHAY
from ..phan_he import GIAO_HANG, tat
from ..models.order import SOURCE_THUONG_MAI, STATUS_ORDERED
from ..models.stock_request import REQ_DONE
from ..models.role import SCOPE_ALL, SCOPE_DEPARTMENT, SCOPE_OWN

#: Ô Lượt xe lúc lên đơn = "Lượt mới" (PRD khoán km §14). Số nguyên = ghép vào lượt đang mở.
LUOT_MOI = "moi"
#: Ngày của lượt theo giờ VIỆT NAM — chuyến lấy hàng 6h sáng giờ VN là 23h hôm trước theo UTC.
_VN_TZ = timezone(timedelta(hours=7))
#: Chuyến còn CHƯA có kết quả — lượt còn điểm ở mấy trạng thái này thì chưa về kho được.
_CHUA_KET_QUA = (LG_DA_LEN_KE_HOACH, LG_DANG_CHUAN_BI, LG_DA_LAY_HANG, LG_DANG_GIAO)

#: Mốc "người gọi KHÔNG gửi trường này" — phân biệt với `None` nghĩa là "gửi lên để XOÁ".
#: Cần cho `doi_ke_hoach(phu_xe_employee_id=...)`: dùng `None` làm mặc định thì không có đường nào
#: gỡ phụ xe đã xếp, vì gỡ và không-đụng-tới trông giống hệt nhau.
_KHONG_GUI = object()

# Trạng thái dẫn xuất của yêu cầu — KHÔNG lưu, chỉ trả cho FE.
YC_DANG_THUC_HIEN = "dang_thuc_hien"
YC_DA_GIAO_DU = "da_giao_du"
YC_GIAO_THIEU = "giao_thieu"
YC_THAT_BAI = "that_bai"
YC_CHUYEN_DA_HUY = "chuyen_da_huy"


class DeliveryError(Exception):
    """Lỗi nghiệp vụ giao hàng — router dịch thành HTTP 400/403/404."""


class DeliveryNotFound(DeliveryError):
    pass


class DeliveryForbidden(DeliveryError):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def sinh_ma_chung_tu(tien_to: str, da_ton_tai) -> str:
    """`YCGH-yymmdd-XXXX` / `DNXGH-yymmdd-XXXX` — cùng khuôn `YCMH-` bên Thu mua. Dùng chung cho
    giao thẳng của gia công ngoài (không qua cửa lập yêu cầu)."""
    # Ngày giờ VN: 00:00–07:00 sáng UTC còn ngày hôm trước (lỗi #69).
    hom_nay = _utcnow().astimezone(timezone(timedelta(hours=7))).strftime("%y%m%d")
    bang_chu = string.ascii_uppercase + string.digits
    for _ in range(20):
        duoi = "".join(secrets.choice(bang_chu) for _ in range(4))
        ma = f"{tien_to}-{hom_nay}-{duoi}"
        if da_ton_tai(ma) is None:
            return ma
    raise DeliveryError("Không sinh được mã chứng từ duy nhất, vui lòng thử lại.")


class DeliveryService:
    def __init__(self, deliveries, orders, employees, users, departments,
                 stock_requests=None, stock_vouchers=None, xe=None, muc_km=None) -> None:
        self.deliveries = deliveries
        self.orders = orders
        self.employees = employees
        self.users = users
        self.departments = departments
        # Service YÊU CẦU KHO của chính họ. Giao hàng KHÔNG tự dựng chứng từ — nó gọi đúng cửa
        # mà mọi bộ phận khác đang gọi, nên luật kho (mặt hàng phải có trong danh mục, đơn vị
        # phải đổi được, tạo là duyệt luôn) áp cho giao hàng y hệt, miễn phí.
        self.stock_requests = stock_requests
        # Service PHIẾU kho — chỉ dùng cho đường TRẢ HÀNG VỀ (chuyến hỏng / giao thiếu). Giao hàng
        # vẫn không tự dựng chứng từ: nó gọi đúng cửa của kho, luật kho áp y hệt.
        self.stock_vouchers = stock_vouchers
        # REPO danh mục Xe + Mức khoán km (12/09/2026). Tuỳ chọn như `stock_*` để mọi nơi đang
        # dựng service bằng 5 tham số cũ không phải sửa; thiếu thì đường khai mức / gán xe báo
        # "không tìm thấy" chứ không lặng lẽ ghi bừa.
        self.xe = xe
        self.muc_km = muc_km

    # =====================================================================================
    # Mã chứng từ
    # =====================================================================================
    def _sinh_ma(self, tien_to: str, da_ton_tai) -> str:
        """`YCGH-yymmdd-XXXX` / `DNXGH-yymmdd-XXXX` — cùng khuôn `YCMH-` bên Thu mua."""
        return sinh_ma_chung_tu(tien_to, da_ton_tai)

    # =====================================================================================
    # Phạm vi — lọc DÒNG, không ẩn tab
    # =====================================================================================
    def _phong_duoc_xem(self, *, scope: str | None, actor) -> list[int] | None:
        """Danh sách `department_id` người gọi được xem. None = không giới hạn (Tất cả)."""
        if scope is None or scope == SCOPE_ALL:
            return None
        phong = getattr(actor, "department_id", None)
        if phong is None:
            return []
        if scope == SCOPE_DEPARTMENT:
            return [phong]
        return [phong]

    def _employee_cua_user(self, actor) -> int | None:
        emp = self.employees.get_by_user_id(actor.id) if actor is not None else None
        return emp.id if emp is not None else None

    def chan_ngoai_pham_vi_yeu_cau(self, request, *, scope, actor) -> None:
        """403 khi đọc/ghi một yêu cầu ngoài phạm vi. Gọi ở MỌI đường có id trên URL —
        lọc danh sách mà quên gác đường id là hàng rào chỉ có ở màn hình."""
        if scope is None or scope == SCOPE_ALL:
            return
        if scope == SCOPE_OWN:
            # Bán hàng: yêu cầu mình lập. Tài xế / phụ xe: yêu cầu có chuyến của mình.
            if request.created_by == getattr(actor, "id", None):
                return
            eid = self._employee_cua_user(actor)
            if eid is not None:
                for t in self.deliveries.trips_cua_yeu_cau(request.id):
                    if eid in (t.employee_id, t.phu_xe_employee_id):
                        return
            raise DeliveryForbidden("Bạn không có quyền xem yêu cầu giao hàng này")
        phong = self._phong_duoc_xem(scope=scope, actor=actor)
        if phong is not None and request.department_id not in phong:
            raise DeliveryForbidden("Bạn không có quyền xem yêu cầu giao hàng này")

    def chan_ngoai_pham_vi_trip(self, trip, *, scope, actor) -> None:
        if scope is None or scope == SCOPE_ALL:
            return
        if not self._xem_duoc_trip(
            trip, scope=scope, actor=actor,
            eid=self._employee_cua_user(actor) if scope == SCOPE_OWN else None,
            phong=self._phong_duoc_xem(scope=scope, actor=actor),
        ):
            raise DeliveryForbidden("Bạn không có quyền xem chuyến giao này")

    def _xem_duoc_trip(self, trip, *, scope, actor, eid, phong) -> bool:
        """Luật của `chan_ngoai_pham_vi_trip` với `eid`/`phong` tính sẵn — xét cả trang chuyến mà
        không hỏi lại nhân viên của người gọi cho từng chuyến."""
        if scope is None or scope == SCOPE_ALL:
            return True
        if scope == SCOPE_OWN and eid is not None and eid in (trip.employee_id, trip.phu_xe_employee_id):
            return True
        req = trip.request
        if scope == SCOPE_OWN:
            return req is not None and req.created_by == getattr(actor, "id", None)
        return req is not None and (phong is None or req.department_id in phong)

    # =====================================================================================
    # Số lượng — còn phải giao
    # =====================================================================================
    def dang_giu_hang(self, req) -> bool:
        """Yêu cầu còn GIỮ phần chưa giao của nó không (19/09/2026).

        Giữ khi: chưa có chuyến · chuyến đang chạy (kể cả đang chở hàng về) · chuyến giao thiếu mà
        phiếu nhập trả về chưa ghi sổ xong. Còn lại — chuyến đã huỷ, thất bại đã nhận lại hàng, giao
        thiếu đã nhận lại — thì NHẢ: phần đó quay về "giao được" để lập yêu cầu mới. Bản cũ giữ mãi
        mọi yêu cầu chưa huỷ, nên phần hỏng của một chuyến thất bại không bao giờ giao lại được.
        """
        return req.id in self.yeu_cau_dang_giu([req])

    def yeu_cau_dang_giu(self, reqs) -> set[int]:
        """Bản lô của `dang_giu_hang`: id các yêu cầu còn giữ hàng. Cùng luật, nhưng chuyến và phiếu
        nhập trả về đọc MỘT câu cho cả tập (13/10/2026) — trước đó mỗi yêu cầu 2–3 câu, mà
        `kha_dung_theo_ma` duyệt mọi yêu cầu chưa huỷ của cả mã (mọi đơn, kể cả đã giao xong) nên
        mở ngăn đơn của mã tái bản nhiều lần chậm dần theo lịch sử."""
        song = [r for r in reqs if r.trang_thai != YC_DA_HUY]
        if not song:
            return set()
        trips = self.deliveries.trips_cua_nhieu_yeu_cau([r.id for r in song])
        tra = self.deliveries.yeu_cau_kho_cua_nhieu_chuyen(
            [t.id for ds in trips.values() for t in ds if t.trang_thai == LG_GIAO_THIEU], "NHAP")
        giu: set[int] = set()
        for r in song:
            ds = trips.get(r.id) or []
            if not ds or any(
                t.trang_thai in LAN_GIAO_DANG_CHAY
                or (t.trang_thai == LG_GIAO_THIEU and t.id in tra and tra[t.id].trang_thai != REQ_DONE)
                for t in ds
            ):
                giu.add(r.id)
        return giu

    def _so_giao(self, order) -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
        """(đặt, đã giao, đang giữ) theo `order_line_id`."""
        dat = {ln.id: int(ln.qty or 0) for ln in order.lines}
        da_giao = self.deliveries.da_giao_theo_dong(order.id)
        dang_giu: dict[int, int] = {}
        reqs = self.deliveries.requests_mo_cua_don(order.id)
        giu = self.yeu_cau_dang_giu(reqs)
        da_giao_req = self.deliveries.da_giao_cua_nhieu_yeu_cau(sorted(giu))
        for req in reqs:
            if req.id not in giu:
                continue
            da_cua_req = da_giao_req[req.id]
            for ln in req.lines:
                chua_giao = int(ln.qty) - int(da_cua_req.get(ln.order_line_id, 0))
                if chua_giao > 0:
                    dang_giu[ln.order_line_id] = dang_giu.get(ln.order_line_id, 0) + chua_giao
        for o, cum, so in self._phieu_cho_duyet():
            if o.id == order.id:
                for od in cum.dong:
                    dang_giu[od.id] = dang_giu.get(od.id, 0) + so
        return dat, da_giao, dang_giu

    def _phieu_cho_duyet(self) -> list[tuple]:
        """`[(đơn, cụm, số)]` của các phiếu giao hàng đang chờ duyệt: chưa có yêu cầu giao nhưng đã
        giữ hàng, để lúc duyệt xong không bị hết. Nháp thì không. Bản còn module Giao hàng không có
        phiếu nên không hỏi DB."""
        if not tat(GIAO_HANG):
            return []
        rows = PhieuGiaoHangRepository(self.deliveries.db).dong_cho_duyet()
        if not rows:
            return []
        orders = self.orders.theo_ids_kem_dong([r[0] for r in rows])
        cums = {oid: {od.id: c for c in cum_ban(o) for od in c.dong} for oid, o in orders.items()}
        return [(orders[oid], cums[oid][lid], int(so))
                for oid, lid, so, _kho in rows if lid in cums.get(oid, {})]

    def con_phai_giao(self, order_id: int) -> dict[int, int]:
        """{order_line_id: còn phải giao} = đặt − đã giao − đang GIỮ (xem `dang_giu_hang`).

        Trừ cả phần yêu cầu đang giữ, nếu không thì lập hai yêu cầu liên tiếp là đặt vượt số đơn
        mà mỗi lần kiểm đều thấy "còn đủ".
        """
        order = self.orders.get_by_id(order_id)
        if order is None:
            raise DeliveryNotFound("Không tìm thấy đơn hàng bán")
        dat, da_giao, dang_giu = self._so_giao(order)
        return {
            lid: max(0, so - int(da_giao.get(lid, 0)) - int(dang_giu.get(lid, 0)))
            for lid, so in dat.items()
        }

    def kha_dung_theo_ma(self, tp_ids) -> dict[int, dict]:
        """Tồn của mã thành phẩm và phần các yêu cầu giao (MỌI đơn) đang giữ mà kho CHƯA xuất.

        `{tp_id: {"ton_kho": {kho_id: sl}, "ton": tổng, "giu": {order_id: sl}}}`. Thành phẩm thuộc
        về khách (11/10/2026), nên tồn của mã là hàng của khách — đơn nào của khách cũng dùng được,
        trừ phần đơn khác đã lập yêu cầu giao giữ. Phần giữ = SL dòng − max(đã xuất kho, đã giao): đã
        xuất thì tồn đã giảm (đang trên xe), đã giao thẳng thì chưa từng vào kho — trừ lần nữa là
        đếm hai lần.

        Tồn chỉ đếm Kho thành phẩm (12/10/2026) — thành phẩm chỉ vào / ra kho đó (`kho_thanh_pham`)."""
        from .kho_thanh_pham import ton_o_kho_thanh_pham

        ids = sorted({int(i) for i in tp_ids if i})
        if not ids:
            return {}
        ton = ton_o_kho_thanh_pham(self.deliveries.db, [("vat_tu", i) for i in ids])
        ra = {i: {"ton_kho": dict(ton.get(("vat_tu", i), {})), "giu": {}} for i in ids}
        for i in ids:
            ra[i]["ton"] = float(sum(ra[i]["ton_kho"].values()))
        dong = self.deliveries.dong_giu_theo_ma(ids)
        reqs = {req.id: req for req, _ln in dong}
        giu = self.yeu_cau_dang_giu(reqs.values())
        xuat = self.deliveries.da_xuat_theo_yeu_cau_giao(giu)
        da_giao = self.deliveries.da_giao_cua_nhieu_yeu_cau(sorted(giu))
        for req, ln in dong:
            if req.id not in giu:
                continue
            ra_khoi = max(xuat.get((req.id, int(ln.hang_id)), 0.0),
                          float(da_giao[req.id].get(ln.order_line_id, 0)))
            con = max(0.0, float(ln.qty) - ra_khoi)
            if con > 0:
                g = ra[int(ln.hang_id)]["giu"]
                g[req.order_id] = g.get(req.order_id, 0.0) + con
        from .thanh_pham_khai_bao import thanh_pham_cua_cum

        for o, cum, so in self._phieu_cho_duyet():
            tp = None if o.source_type == SOURCE_THUONG_MAI else thanh_pham_cua_cum(self.deliveries.db, o, cum)
            if tp is not None and tp.id in ra:
                g = ra[tp.id]["giu"]
                g[o.id] = g.get(o.id, 0.0) + so
        return ra

    def nguon_giao_theo_cum(self, order) -> list[dict]:
        """Mỗi cụm bán: đặt · đã giao · đang giữ · kho đã nhận · tồn thật · GIAO ĐƯỢC (19/09/2026).

        Luật chủ chốt: "không được giao phần chưa nhập kho". Từ 11/10/2026 (mg 0394) thành phẩm
        THUỘC VỀ KHÁCH, nên giao được đọc TỒN CỦA MÃ chứ không đọc "đơn nguồn" của lô nữa:
          giao được = min(còn phải giao, tồn thật của mã − phần mọi yêu cầu giao đang giữ chưa xuất).
        Đơn sau của cùng khách dùng được hàng làm dư của đơn trước (đơn 1.000 làm 1.500 ⇒ 500 dư là
        tồn của sản phẩm). Hai khách trùng tên hàng là hai mã nên không lấn nhau. Hai cụm cùng một
        mã dùng CHUNG phần kho — `giao_duoc` của từng cụm là trần riêng, `tao_yeu_cau` kiểm tổng.
        `kho_de_nghi` / `kho_da_nhan` vẫn đếm theo lệnh CỦA ĐƠN — đó là tiến độ sản xuất, không
        phải nguồn giao.
        """
        return self.nguon_giao_theo_cum_nhieu([order])[order.id]

    def nguon_giao_theo_cum_nhieu(self, orders) -> dict[int, list[dict]]:
        """Bản lô của `nguon_giao_theo_cum` — `{order_id: [cụm]}`, CÙNG luật, nhưng mỗi nguồn (đã giao,
        yêu cầu đang giữ, giao thẳng, lệnh, thành phẩm, tồn của mã, yêu cầu nhập từ KCS) đọc MỘT lần
        cho cả tập đơn. Danh sách đơn bán + badge "Đang chờ" từng dựng từng đơn (~16 câu SQL mỗi
        đơn, 26/10/2026). `nguon_giao_theo_cum` một đơn đi qua đây — một luật, không hai bản chép."""
        from types import SimpleNamespace

        from sqlalchemy import inspect as _inspect

        from ..models.stock_request import REQ_CANCELLED, REQ_REJECTED
        from ..repositories.kho_hang_repo import KhoHangRepository
        from ..repositories.vat_lieu_kho_repo import VatLieuKhoRepository
        from .thanh_pham_khai_bao import thanh_pham_cua_cum

        orders = [o for o in orders if o is not None]
        if not orders:
            return {}
        db = self.deliveries.db
        ids = [o.id for o in orders]
        # Dòng đơn: dùng `order.lines` khi đã nạp (đường một đơn trong luồng ghi), còn lại nạp gộp.
        chua_nap = [o.id for o in orders if "lines" in _inspect(o).unloaded]
        dong_nap = self.deliveries.dong_don_theo_don(chua_nap) if chua_nap else {}
        dong = {o.id: (dong_nap[o.id] if o.id in dong_nap else list(o.lines)) for o in orders}
        cums = {o.id: cum_ban(SimpleNamespace(lines=dong[o.id])) for o in orders}

        da_giao, dang_giu = self._da_giao_dang_giu(ids, cums)
        # Phần nhà gia công GIAO THẲNG cho khách: đã tới tay khách nhưng không qua KCS trên phần mềm,
        # không qua kho ⇒ là hàng ĐÃ CÓ của cụm.
        giao_thang = self.deliveries.giao_thang_theo_dong_nhieu_don(ids)
        lenh_don = self.deliveries.lenh_theo_dong_nhieu_don(ids)

        # Thành phẩm đóng dấu trên dòng nạp sẵn một lượt (giữ tham chiếu để `db.get` trong
        # `thanh_pham_cua_cum` tra trúng identity map, không SELECT từng cụm).
        _tp_nap = VatLieuKhoRepository(db).by_ids(
            "vat_tu", {getattr(ln, "thanh_pham_id", None) for ds in dong.values() for ln in ds})
        tp_cua_cum = {o.id: {c.khoa: thanh_pham_cua_cum(db, o, c) for c in cums[o.id]} for o in orders}
        kd = self.kha_dung_theo_ma({tp.id for m in tp_cua_cum.values() for tp in m.values() if tp is not None})
        ten_kho = KhoHangRepository(db).ten_theo_ids({k for v in kd.values() for k in v["ton_kho"]})

        # Yêu cầu NHẬP thành phẩm từ KCS: đếm theo lệnh CỦA TỪNG ĐƠN (tiến độ sản xuất).
        don_cua_lenh = {s: oid for oid, m in lenh_don.items() for ds in m.values() for s in ds}
        de_nghi: dict[int, dict[int, float]] = {i: {} for i in ids}
        da_nhan: dict[int, dict[int, float]] = {i: {} for i in ids}
        for req, ln in self.deliveries.dong_nhap_tp_cua_lenh(list(don_cua_lenh)):
            oid = don_cua_lenh[int(ln.lsx_id)]
            nhan = float(ln.sl_da_ung or 0)
            song = req.trang_thai not in (REQ_CANCELLED, REQ_REJECTED)
            de_nghi[oid][ln.hang_id] = de_nghi[oid].get(ln.hang_id, 0.0) + (
                StockRequestService.muc_tieu_hieu_luc(ln) if song else nhan)
            da_nhan[oid][ln.hang_id] = da_nhan[oid].get(ln.hang_id, 0.0) + nhan

        con_kho = {i: max(0.0, v["ton"] - sum(v["giu"].values())) for i, v in kd.items()}

        ket_qua: dict[int, list[dict]] = {}
        for order in orders:
            dat = {ln.id: int(ln.qty or 0) for ln in dong[order.id]}
            lenh = lenh_don.get(order.id, {})
            ra: list[dict] = []
            for c in cums[order.id]:
                tp = tp_cua_cum[order.id][c.khoa]
                d = c.dong_dau.id
                v = kd.get(tp.id) if tp is not None else None
                con = min(max(0, dat[od.id] - da_giao.get(od.id, 0) - dang_giu.get(od.id, 0))
                          for od in c.dong)
                ton_kho = sorted(
                    ({"kho_id": k, "kho_ten": ten_kho.get(k, f"Kho #{k}"), "so_luong": round(sl, 3)}
                     for k, sl in (v["ton_kho"].items() if v else []) if sl > 1e-9),
                    key=lambda r: r["kho_ten"])
                ra.append({
                    "cum": c,
                    "tp_id": tp.id if tp is not None else None,
                    "co_lenh": any(lenh.get(od.id) for od in c.dong),
                    "ton_kho": ton_kho,
                    "lsx_ids": sorted({s for od in c.dong for s in lenh.get(od.id, [])}),
                    "dat": int(c.so_luong),
                    "da_giao": int(da_giao.get(d, 0)),
                    "giao_thang": int(giao_thang.get(d, 0)),
                    "dang_giu": int(dang_giu.get(d, 0)),
                    "con_phai_giao": int(con),
                    # Khách đã THỰC NHẬN đủ mọi dòng của cụm. KHÁC `con_phai_giao` = 0: số đó còn trừ
                    # phần yêu cầu giao đang giữ (= "còn phải LẬP yêu cầu"), nên lập yêu cầu xong mà
                    # chưa giao thì nó đã về 0 — từng làm danh sách đơn báo "Hoàn tất" oan (07/10/2026).
                    "khach_nhan_du": all(da_giao.get(od.id, 0) >= dat[od.id] for od in c.dong),
                    "kho_de_nghi": de_nghi[order.id].get(tp.id, 0.0) if tp is not None else 0.0,
                    "kho_da_nhan": da_nhan[order.id].get(tp.id, 0.0) if tp is not None else 0.0,
                    "ton_that": v["ton"] if v else 0.0,
                    # Đơn KHÁC của khách đang giữ (chưa xuất) — hiện cho Kinh doanh biết vì sao tồn
                    # có mà giao được ít hơn.
                    "giu_don_khac": (round(sum(sl for o, sl in v["giu"].items() if o != order.id), 3)
                                     if v else 0.0),
                    "con_kho": con_kho.get(tp.id, 0.0) if tp is not None else 0.0,
                    "giao_duoc": int(min(con, con_kho.get(tp.id, 0.0))) if tp is not None else 0,
                })
            ket_qua[order.id] = ra
        del _tp_nap
        return ket_qua

    def _da_giao_dang_giu(self, ids, cums) -> tuple[dict[int, int], dict[int, int]]:
        """`_so_giao` gộp nhiều đơn: (đã giao, đang giữ) theo `order_line_id` (id dòng là duy nhất)."""
        da_giao = self.deliveries.da_giao_theo_dong_nhieu_don(ids)
        reqs = self.deliveries.requests_mo_cua_nhieu_don(ids)
        giu = self.yeu_cau_dang_giu([r for ds in reqs.values() for r in ds])
        da_giao_req = self.deliveries.da_giao_cua_nhieu_yeu_cau(sorted(giu))
        dang_giu: dict[int, int] = {}
        for ds in reqs.values():
            for req in ds:
                if req.id not in giu:
                    continue
                for ln in req.lines:
                    chua_giao = int(ln.qty) - int(da_giao_req[req.id].get(ln.order_line_id, 0))
                    if chua_giao > 0:
                        dang_giu[ln.order_line_id] = dang_giu.get(ln.order_line_id, 0) + chua_giao
        for o, cum, so in self._phieu_cho_duyet():
            if o.id in cums:
                for od in cum.dong:
                    dang_giu[od.id] = dang_giu.get(od.id, 0) + so
        return da_giao, dang_giu

    def so_giao_nhieu(self, orders) -> dict[int, list[tuple]]:
        """`{order_id: [(cụm, đã giao, còn phải giao)]}` — bản NHẸ của `nguon_giao_theo_cum_nhieu` cho
        danh sách: cùng luật đã giao / đang giữ, không đọc tồn kho. `orders` đã nạp sẵn dòng."""
        orders = list(orders)
        if not orders:
            return {}
        cums = {o.id: cum_ban(o) for o in orders}
        da_giao, dang_giu = self._da_giao_dang_giu([o.id for o in orders], cums)
        return {
            o.id: [(c, int(da_giao.get(c.dong_dau.id, 0)),
                    max(0, min(int(od.qty or 0) - da_giao.get(od.id, 0) - dang_giu.get(od.id, 0)
                               for od in c.dong)))
                   for c in cums[o.id]]
            for o in orders
        }

    def da_giao_du(self, order_id: int) -> bool:
        """Cờ cho kế toán: đơn đã giao đủ ⇒ đủ điều kiện xuất hoá đơn (PRD §16)."""
        order = self.orders.get_by_id(order_id)
        if order is None or not order.lines:
            return False
        da_giao = self.deliveries.da_giao_theo_dong(order_id)
        return all(int(da_giao.get(ln.id, 0)) >= int(ln.qty or 0) for ln in order.lines)

    def trang_thai_yeu_cau(self, request, *, trips: list | None = None,
                           da_giao: dict[int, int] | None = None) -> str:
        """Trạng thái HIỂN THỊ của yêu cầu — hàm, không lưu (PRD §7 tầng 1).

        `trips` / `da_giao` truyền vào khi nơi gọi đã nạp sẵn (gom nhiều yêu cầu một lượt) — khỏi
        hỏi DB lần nữa cho từng yêu cầu."""
        if request.trang_thai == YC_DA_HUY:
            return YC_DA_HUY
        if trips is None:
            trips = self.deliveries.trips_cua_yeu_cau(request.id)
        if not trips:
            return YC_CHO_LEN_KE_HOACH
        if da_giao is None:
            da_giao = self.deliveries.da_giao_cua_yeu_cau(request.id)
        if all(int(da_giao.get(ln.order_line_id, 0)) >= int(ln.qty) for ln in request.lines):
            return YC_DA_GIAO_DU
        if any(t.trang_thai in LAN_GIAO_DANG_CHAY for t in trips):
            return YC_DANG_THUC_HIEN
        # Mọi chuyến đã đóng mà chưa giao đủ. Bản cũ trả "chờ lên kế hoạch" — nhưng unique index
        # mg 0229 cấm chuyến thứ hai, nên yêu cầu treo ở hàng chờ mãi. Nay nói đúng kết cục; phần
        # chưa giao đã nhả về "giao được", giao lại = lập yêu cầu mới.
        cuoi = trips[-1].trang_thai
        if cuoi == LG_GIAO_THIEU:
            return YC_GIAO_THIEU
        if cuoi == LG_DA_HUY:
            return YC_CHUYEN_DA_HUY
        return YC_THAT_BAI

    # =====================================================================================
    # Yêu cầu giao hàng
    # =====================================================================================
    def _mat_hang_cua_dong_don(self, order, order_line):
        """Mặt hàng kho của MỘT dòng đơn — LƯỚI AN TOÀN cho đơn chốt TRƯỚC mg 0203.

        Đường chính là `OrderService.confirm()`: chốt đơn là khai thành phẩm vào danh mục
        (docs/prd-thanh-pham.md L1). Đơn đã chốt từ trước KHÔNG backfill (chủ chốt 19/08/2026 —
        "xoá", không nhét lại dữ liệu cũ), nên đơn cũ nào cần giao thì khai ở đây.

        Gọi ĐÚNG hàm mà `confirm()` gọi, không chép lại: chép hai bản là hai công thức mã, lệch
        nhau lúc nào không biết, và lúc đó một dòng đơn có hai dòng danh mục.
        """
        return khai_mot_dong(self.deliveries.db, order, order_line)

    def _noi_nhan(self, order, dia_chi_id=None, lien_he_id=None) -> tuple[str, str | None, str | None]:
        """Nơi nhận của một yêu cầu giao — (địa chỉ, người nhận, SĐT), CHỌN từ khách, không gõ tay.

        Không chọn gì ⇒ nơi nhận của đơn (đơn kế thừa từ báo giá, báo giá chọn từ sổ của khách).
        Chọn ⇒ id phải thuộc ĐÚNG khách của đơn, rồi chụp lại chữ: khách đổi địa chỉ sau này
        không làm phiếu giao cũ đổi theo.
        """
        from ..models.customer import CustomerAddress, CustomerContact

        db = self.deliveries.db
        dia_chi = order.delivery_address or ""
        nguoi = order.delivery_contact_name
        sdt = order.delivery_contact_phone
        if dia_chi_id is not None:
            a = db.get(CustomerAddress, dia_chi_id)
            if a is None or a.customer_id != order.customer_id:
                raise DeliveryError("Địa chỉ giao không thuộc khách hàng của đơn")
            dia_chi = a.address
            sdt = a.phone or sdt
        if lien_he_id is not None:
            c = db.get(CustomerContact, lien_he_id)
            if c is None or c.customer_id != order.customer_id:
                raise DeliveryError("Người nhận không thuộc khách hàng của đơn")
            nguoi, sdt = c.name, c.phone or sdt
        if not (dia_chi or "").strip():
            raise DeliveryError(
                "Khách chưa có địa chỉ giao — thêm địa chỉ ở hồ sơ khách hàng rồi chọn lại")
        return dia_chi, nguoi, sdt

    def tao_yeu_cau(self, *, order_id, ngay_can_giao, lines, actor, scope: str,
                    dia_chi_id=None, lien_he_id=None, noi_nhan: tuple | None = None) -> dict:
        """`noi_nhan` = (địa chỉ, người nhận, SĐT) đã ghi và đã kiểm trên chứng từ sinh ra yêu cầu
        (phiếu giao hàng): dùng nguyên, không đọc nơi giao của đơn hay sổ địa chỉ khách."""
        order = self.orders.get_by_id(order_id)
        # Đơn phải trong phạm vi người lập — cùng cổng xem đơn bán (chủ khách + nhóm dùng chung +
        # cây phòng); ngoài phạm vi = 404 như màn đơn, không để tài xế "Của tôi" lập cho đơn người khác.
        if order is None or not self.orders.can_access(order=order, scope=scope, actor=actor):
            raise DeliveryNotFound("Không tìm thấy đơn hàng bán")
        if order.status != STATUS_ORDERED:
            raise DeliveryError("Chỉ tạo yêu cầu giao từ đơn hàng ĐÃ CHỐT")
        if not lines:
            raise DeliveryError("Phải chọn ít nhất một dòng hàng để giao")

        con_lai = self.con_phai_giao(order_id)
        hop_le = {ln.id for ln in order.lines}
        # CỤM BÁN (design nhập kho thành phẩm §3): người lập chọn cụm và gõ SL MỘT lần. Gửi dòng
        # nào của cụm cũng được; hệ bung ra MỌI dòng của cụm với cùng SL, để đơn vẫn biết Ruột lẫn
        # Bìa đã giao đủ. Hai dòng cùng cụm mà khác SL là tự mâu thuẫn — chặn.
        cum_theo_dong = {ln.id: c for c in cum_ban(order) for ln in c.dong}
        theo_cum: dict[str, tuple] = {}
        for ln in lines:
            lid, qty = int(ln["order_line_id"]), int(ln["qty"])
            if lid not in hop_le:
                raise DeliveryError("Dòng hàng không thuộc đơn hàng này")
            if qty <= 0:
                raise DeliveryError("Số lượng giao phải lớn hơn 0")
            cum = cum_theo_dong[lid]
            da = theo_cum.get(cum.khoa)
            if da is not None and da[1] != qty:
                raise DeliveryError(
                    f"Các phần của «{cum.ten}» giao cùng nhau — số lượng phải bằng nhau"
                )
            theo_cum[cum.khoa] = (cum, qty)
        for cum, qty in theo_cum.values():
            for od in cum.dong:
                if qty > con_lai.get(od.id, 0):
                    raise DeliveryError(
                        f"Vượt số còn phải giao: «{cum.ten}» chỉ còn {con_lai.get(od.id, 0)}, "
                        f"đang yêu cầu {qty}"
                    )
        self._chan_vuot_giao_duoc(order, [(cum, qty) for cum, qty in theo_cum.values()])

        # CHẶN CỨNG, không phải cảnh báo (chủ chốt 20/08/2026: "nay ngày 20 tôi lập phiếu yêu
        # cầu thì sao mà chọn được ngày 19"). Bản đầu chỉ cảnh báo với lý do "nhập bù đơn hôm
        # qua" — nhưng yêu cầu giao là việc SẮP LÀM, không phải sổ ghi việc đã làm: hàng chưa ra
        # khỏi kho thì không có gì để nhập bù. Ngày quá khứ ở đây chỉ có thể là gõ nhầm, mà gõ
        # nhầm thì kéo lệch cả hàng chờ giao lẫn thống kê trễ hạn.
        self._chan_ngay_qua_khu(ngay_can_giao)
        dia_chi, nguoi_nhan, sdt_nguoi_nhan = noi_nhan or self._noi_nhan(order, dia_chi_id, lien_he_id)
        canh_bao: list[str] = []

        code = self._sinh_ma("YCGH", self.deliveries.get_request_by_code)
        req = self.deliveries.create_request(
            code=code,
            order_id=order_id,
            customer_id=getattr(order, "customer_id", None),
            department_id=getattr(actor, "department_id", None),
            ngay_can_giao=ngay_can_giao,
            # SNAPSHOT: đông lại ngay, không đọc-sống. Lưu ý giao luôn là của đơn.
            dia_chi=dia_chi,
            nguoi_nhan=nguoi_nhan,
            sdt_nguoi_nhan=sdt_nguoi_nhan,
            ghi_chu=order.delivery_note,
            trang_thai=YC_CHO_LEN_KE_HOACH,
            created_by=getattr(actor, "id", None),
        )
        for cum, qty in theo_cum.values():
            # Tự khai mặt hàng kho từ chính cụm — người lập KHÔNG phải chọn gì. CHỈ dòng đầu cụm
            # mang mã: phiếu xuất kho có một dòng cho cả cụm; mang mã ở mọi dòng là trừ kho hai lần.
            mh = self._mat_hang_cua_dong_don(order, cum.dong_dau)
            for i, od in enumerate(cum.dong):
                if i == 0:
                    self.deliveries.add_request_line(
                        req.id, od.id, qty, hang_loai="vat_tu", hang_id=mh.id, dvt=mh.don_vi_gia,
                    )
                else:
                    self.deliveries.add_request_line(req.id, od.id, qty)
        return {"request": req, "canh_bao": canh_bao}

    def _chan_vuot_giao_duoc(self, order, cum_qty: list[tuple]) -> None:
        """Chủ chốt 19/09/2026: "không được với phần chưa nhập kho" — xem `nguon_giao_theo_cum`."""
        nguon = {n["cum"].khoa: n for n in self.nguon_giao_theo_cum(order)}
        tong_tp: dict[int, int] = {}
        for cum, qty in cum_qty:
            n = nguon[cum.khoa]
            if qty > n["giao_duoc"]:
                goc = f"tồn Kho thành phẩm {n['ton_that']:g}"
                if n["giu_don_khac"] > 0:
                    goc += f", đơn khác đang giữ {n['giu_don_khac']:g}"
                raise DeliveryError(
                    f"«{cum.ten}» mới giao được {n['giao_duoc']} ({goc}, đã giao {n['da_giao']}, "
                    f"đang chờ giao {n['dang_giu']}) — đang yêu cầu {qty}. "
                    "Phần chưa nhập kho chưa lập yêu cầu giao được."
                )
            tong_tp[n["tp_id"]] = tong_tp.get(n["tp_id"], 0) + qty
            if tong_tp[n["tp_id"]] > n["con_kho"]:
                raise DeliveryError(
                    f"Các sản phẩm cùng mã với «{cum.ten}» chỉ còn {n['con_kho']:g} trong kho "
                    f"để giao, đang yêu cầu tổng {tong_tp[n['tp_id']]}."
                )

    def huy_yeu_cau(self, request_id: int, *, ly_do: str, actor, scope=None) -> None:
        req = self.deliveries.get_request(request_id)
        if req is None:
            raise DeliveryNotFound("Không tìm thấy yêu cầu giao hàng")
        self.chan_ngoai_pham_vi_yeu_cau(req, scope=scope, actor=actor)
        if req.trang_thai == YC_DA_HUY:
            raise DeliveryError("Yêu cầu đã huỷ rồi")
        # Chuyến đã HUỶ thì yêu cầu huỷ được — không thì nó kẹt: unique index mg 0229 cấm lên chuyến
        # thứ hai, mà chặn huỷ vì "còn chuyến" thì không còn đường nào đóng nó.
        if any(t.trang_thai != LG_DA_HUY for t in self.deliveries.trips_cua_yeu_cau(request_id)):
            raise DeliveryError("Đã lên kế hoạch — phải huỷ kế hoạch trước khi huỷ yêu cầu")
        if not (ly_do or "").strip():
            raise DeliveryError("Phải nhập lý do huỷ")
        req.trang_thai = YC_DA_HUY
        req.ly_do_huy = ly_do.strip()

    @staticmethod
    def _chan_ngay_qua_khu(ngay) -> None:
        """Ngày cần giao không được nằm trước hôm nay.

        Đặt thành hàm riêng vì có HAI cửa vào — lập mới và sửa. Bản đầu chỉ kiểm ở cửa lập, nên
        sửa yêu cầu là lùi ngày về quá khứ thoải mái: chặn một cửa mà để hở cửa kia thì coi như
        không chặn.
        """
        if ngay is not None and ngay < date.today():
            raise DeliveryError(
                f"Ngày cần giao không được ở quá khứ — hôm nay là {date.today():%d/%m/%Y}."
            )

    def sua_yeu_cau(self, request_id: int, *, actor, scope=None, **thay_doi) -> None:
        req = self.deliveries.get_request(request_id)
        if req is None:
            raise DeliveryNotFound("Không tìm thấy yêu cầu giao hàng")
        self.chan_ngoai_pham_vi_yeu_cau(req, scope=scope, actor=actor)
        if req.trang_thai == YC_DA_HUY:
            raise DeliveryError("Yêu cầu đã huỷ, không sửa được")
        if self.deliveries.trips_cua_yeu_cau(request_id):
            raise DeliveryError("Đã lên kế hoạch — không sửa được hàng và số lượng nữa")
        # Cửa vào THỨ HAI của ngày cần giao — chặn ở đây nữa, xem `_chan_ngay_qua_khu`.
        if thay_doi.get("ngay_can_giao") is not None:
            self._chan_ngay_qua_khu(thay_doi["ngay_can_giao"])
            req.ngay_can_giao = thay_doi["ngay_can_giao"]
        if "dia_chi_id" in thay_doi or "lien_he_id" in thay_doi:
            order = self.orders.get_by_id(req.order_id)
            req.dia_chi, req.nguoi_nhan, req.sdt_nguoi_nhan = self._noi_nhan(
                order, thay_doi.get("dia_chi_id"), thay_doi.get("lien_he_id"))

    def chan_huy_don_khi_con_yeu_cau_mo(self, order_id: int) -> None:
        """Nghiệm thu #12 — huỷ đơn bán khi còn yêu cầu giao chưa đóng thì bị chặn.

        Thông báo nêu ĐÚNG mã yêu cầu đang mở; bắt người ta đi mò là lỗi giao diện."""
        reqs = self.deliveries.requests_mo_cua_don(order_id)
        giu = self.yeu_cau_dang_giu(reqs)
        con_mo = [r.code for r in reqs if r.id in giu]
        if con_mo:
            raise DeliveryError(
                "Đơn còn yêu cầu giao hàng đang chạy: " + ", ".join(sorted(con_mo))
                + ". Huỷ các yêu cầu / chuyến đó trước."
            )

    # =====================================================================================
    # Lên kế hoạch — và đề nghị xuất hàng đi kèm
    # =====================================================================================
    # --- % chia tiền chuyến cho kíp xe (dữ liệu của PHÒNG: `departments.pct_*`) -----------------
    def khoan_km_pct(self, department_id: int) -> tuple[float, float]:
        """(% tài xế, % phụ xe) của phòng — cho màn Cấu hình lương hiện sẵn."""
        pb = self.departments.get_by_id(department_id) if self.departments else None
        return (float(getattr(pb, "pct_tai_xe", 60) or 60),
                float(getattr(pb, "pct_phu_xe", 40) or 40))

    @staticmethod
    def _kiem_cau_truc_bac(items: list[dict]) -> list[dict]:
        """Ba luật, mỗi cái chặn một kiểu sai làm tra bậc ra số vô nghĩa.

        1. Trần km phải TĂNG DẦN — bậc xếp lộn thì `MucKhoanKmRepository.tra_don_gia` (duyệt theo
           thứ tự) trả nhầm.
        2. Bậc vô hạn (`up_to_km=None`) chỉ một, và phải ở CUỐI — nó nuốt mọi km từ chỗ nó đứng.
        3. Trần trùng nhau thì có đoạn hai giá, không ai biết lấy giá nào.
        """
        sach = [it for it in (items or [])]
        vo_han = [i for i, it in enumerate(sach) if it.get("up_to_km") in (None, 0)]
        if len(vo_han) > 1:
            raise DeliveryError("Chỉ được một bậc 'từ … trở lên' (để trống trần km).")
        if vo_han and vo_han[0] != len(sach) - 1:
            raise DeliveryError("Bậc 'từ … trở lên' phải nằm CUỐI bảng.")
        tran = [it["up_to_km"] for it in sach if it.get("up_to_km")]
        if any(b <= a for a, b in zip(tran, tran[1:])):
            raise DeliveryError("Trần km phải tăng dần và không trùng nhau.")
        return [{"up_to_km": it.get("up_to_km") or None, "don_gia": it["don_gia"]} for it in sach]

    # --- MỨC khoán km: mỗi mức một bảng bậc, nhiều xe dùng chung một mức ---------------------
    def _muc_repo(self):
        if self.muc_km is None:
            raise DeliveryError("Chưa nối repo Mức khoán km.")
        return self.muc_km

    def danh_sach_muc(self) -> list[dict]:
        """Mọi mức + bảng bậc + SỐ XE đang dùng.

        Trả kèm `so_xe` để màn cấu hình nói được "sửa mức này là đổi giá của 3 xe" TRƯỚC khi người
        ta gõ — đó là khác biệt lớn nhất so với sửa bảng giá của riêng một chiếc.
        """
        ra = []
        muc_repo = self._muc_repo()
        cac_muc = muc_repo.list()
        # Bậc + số xe của mọi mức nạp GỘP (trước 26/10/2026: mỗi mức hai câu).
        bac = muc_repo.bac_theo_muc(m.id for m in cac_muc)
        so_xe = self.xe.dem_theo_cac_muc(m.id for m in cac_muc) if self.xe is not None else {}
        for m in cac_muc:
            ra.append({
                "id": m.id, "ten": m.ten,
                # `ma` RỖNG, cố ý: ô chọn dùng chung của nền danh mục (`RefSearchField`) vẽ
                # "mã · tên" nhưng tự giấu phần mã khi rỗng — mức chỉ có TÊN, và cái tên đã đủ.
                "ma": "",
                "ghi_chu": m.ghi_chu, "active": bool(m.active),
                "items": [{"up_to_km": b.up_to_km, "don_gia": float(b.don_gia)}
                          for b in bac.get(m.id, [])],
                "so_xe": so_xe.get(m.id, 0),
            })
        return ra

    def km_brackets_muc(self, muc_id: int) -> list[dict]:
        return [{"up_to_km": b.up_to_km, "don_gia": float(b.don_gia)}
                for b in self._muc_repo().bac_cua(muc_id)]

    def tao_muc(self, *, ten: str, ghi_chu=None) -> int:
        ten = (ten or "").strip()
        if not ten:
            raise DeliveryError("Tên mức không được trống.")
        if self._muc_repo().find_by_ten(ten) is not None:
            raise DeliveryError(f"Đã có mức tên “{ten}”.")
        return self._muc_repo().create(ten=ten, ghi_chu=ghi_chu).id

    def sua_muc(self, muc_id: int, **fields) -> None:
        m = self._muc_repo().get(muc_id)
        if m is None:
            raise DeliveryNotFound("Không tìm thấy mức khoán km")
        # `active` gửi `null` = không nói gì, KHÔNG phải "tắt": cột NOT NULL, ghi thẳng là vỡ.
        if "active" in fields and fields["active"] is None:
            fields.pop("active")
        if "ten" in fields:
            ten = (fields["ten"] or "").strip()
            if not ten:
                raise DeliveryError("Tên mức không được trống.")
            trung = self._muc_repo().find_by_ten(ten)
            if trung is not None and trung.id != muc_id:
                raise DeliveryError(f"Đã có mức tên “{ten}”.")
            fields["ten"] = ten
        self._muc_repo().update(m, **fields)

    def xoa_muc(self, muc_id: int) -> None:
        """Xoá một mức — CHẶN nếu còn xe đang gán.

        Xoá khi còn xe dùng là để lại những chiếc xe trỏ vào một mức không còn — chuyến của chúng
        hoặc bị chặn lên đơn, hoặc (chuyến cũ) âm thầm ăn đơn giá phẳng. Muốn bỏ mức thì chuyển xe
        sang mức khác trước.
        """
        m = self._muc_repo().get(muc_id)
        if m is None:
            raise DeliveryNotFound("Không tìm thấy mức khoán km")
        n = self.xe.dem_theo_muc(muc_id) if self.xe is not None else 0
        if n:
            raise DeliveryError(
                f"Còn {n} xe đang ăn mức này — chuyển các xe đó sang mức khác rồi mới xoá."
            )
        self._muc_repo().delete(m)

    def ghi_bac_muc(self, muc_id: int, items: list[dict]) -> list[dict]:
        """Ghi bảng bậc của MỘT MỨC — cấu hình chung, KHÔNG có tham số phòng ban (14/09/2026).

        CHẶN để trống bảng giá khi mức còn xe đang ăn. Từ 14/09 lên đơn bằng xe có mức rỗng bị
        chặn (`_doi_xe`), nên xoá trắng ở đây là âm thầm khoá đơn giao hàng của mọi xe đó — và
        người vấp là người lên đơn, người không có quyền sửa bảng giá.
        """
        m = self._muc_repo().get(muc_id)
        if m is None:
            raise DeliveryNotFound("Không tìm thấy mức khoán km")
        sach = self._kiem_cau_truc_bac(items)
        if not sach:
            n = self.xe.dem_theo_muc(muc_id) if self.xe is not None else 0
            if n:
                raise DeliveryError(
                    f"Còn {n} xe đang ăn mức “{m.ten}” — không để trống bảng giá được. "
                    "Chuyển các xe đó sang mức khác trước."
                )
        self._muc_repo().ghi_lai_bac(muc_id, sach)
        return self.km_brackets_muc(muc_id)

    def ghi_khoan_km_pct(self, department_id: int, *, pct_tai_xe, pct_phu_xe) -> tuple[float, float]:
        """Lưu % chia tiền một chuyến cho kíp xe.

        Trước 12/09/2026 hai ô này đi ké endpoint ghi bảng bậc cấp phòng. Bảng bậc đó đã GỠ (mọi
        xe ăn theo MỨC), nên % tách ra đường riêng — giữ lại vì nó vẫn là luật thật: tiền một
        chuyến chia cho tài xế và phụ xe, đi một mình thì tài xế ăn trọn.

        Kiểm cộng đúng 100 ở đây — cùng luật với `_dat_khoan_km` bên department_service, một chỗ
        chặn cho một đường ghi. Không đủ 100 thì tổng chi một chuyến đổi theo số người đi, và
        không ai giải thích được vì sao.
        """
        pb = self.departments.get_by_id(department_id) if self.departments else None
        if pb is None:
            raise DeliveryNotFound("Không tìm thấy phòng ban")
        tx = float(pct_tai_xe if pct_tai_xe is not None else pb.pct_tai_xe)
        px = float(pct_phu_xe if pct_phu_xe is not None else pb.pct_phu_xe)
        if abs(tx + px - 100.0) > 0.01:
            raise DeliveryError(
                f"% tài xế + % phụ xe phải bằng 100 (đang {tx:g} + {px:g} = {tx + px:g})."
            )
        pb.pct_tai_xe = tx
        pb.pct_phu_xe = px
        return tx, px

    def _chup_don_gia_km(self, trip) -> None:
        """CHỤP đơn giá + tỷ lệ chia của phòng ban vào chuyến, ngay lúc ghi kết quả (mg 0231).

        ⭐ Vì sao chụp chứ không đọc lúc tính lương: chủ chỉnh đơn giá tháng 9 thì bảng lương
        tháng 5 đã chốt sẽ đổi theo — số cũ không tái lập được, mà không ai thấy nó đổi. Đúng bài
        học `orders.commission_pct` ngày 21/08/2026.

        Lấy theo phòng ban của TÀI XẾ (người chịu trách nhiệm chuyến). Tài xế ngoài khối Giao hàng
        (`_thuoc_khoi_giao_hang` — cờ RIÊNG của phòng, không kế thừa) ⇒ để NGUYÊN `NULL`: nghĩa là
        "chuyến này không thuộc diện khoán km", engine bỏ qua. Ghi 0 vào đó là nói dối rằng đã chụp
        và bằng 0.

        ĐƠN GIÁ THEO BẬC (chủ chốt 24/08/2026): toàn km × đơn giá của bậc km rơi vào. Chụp lại
        ĐÚNG MỘT số (đơn giá đã tra) vào chuyến, nên engine lương / bảng chi tiết / chia kíp KHÔNG
        đổi gì: chúng vẫn đọc `trip.don_gia_km`.

        BẬC THEO MỨC CỦA XE (chủ chốt 12/09/2026 — PRD §11). Đường tra: chuyến → XE → MỨC của xe →
        bảng bậc. Ba nấc, dừng ở nấc đầu tiên có số:

            1. bảng bậc của MỨC mà xe đang ăn
            2. `pb.don_gia_km` (đơn giá phẳng) ← CHỈ còn cho chuyến không khai xe (chuyến cũ, hoặc
               lúc danh mục Xe còn trống)

        Bậc cấp PHÒNG (nấc giữa, có từ 24/08/2026) đã GỠ 12/09/2026: mọi xe đều ăn theo mức nên
        nó thành nơi thứ hai nói cùng một thứ — và là nơi âm thầm nuốt những xe khai thiếu. Từ
        14/09/2026 xe không mức / mức chưa có bậc bị chặn ở `_doi_xe` trước khi tới đây, nên nấc 2
        không còn nuốt được xe nào.
        """
        pb = self._phong_khoan_km(trip)
        if pb is None:
            return
        trip.don_gia_km = self._don_gia_chang(trip, int(trip.km or 0), pb=pb)
        trip.pct_tai_xe = pb.pct_tai_xe
        trip.pct_phu_xe = pb.pct_phu_xe

    def _phong_khoan_km(self, trip):
        """Phòng của TÀI XẾ chuyến, nếu chuyến thuộc diện khoán km — None nếu không."""
        if not self._thuoc_khoi_giao_hang(trip.employee_id):
            return None
        nv = self.employees.get_by_id(trip.employee_id)
        return self.departments.get_by_id(nv.department_id)

    def _don_gia_chang(self, trip, km: int, *, pb=None):
        """Đơn giá của MỘT quãng `km` chạy bằng xe của `trip` — bậc km theo MỨC của xe (PRD §11).

        Tách khỏi `_chup_don_gia_km` từ khi có lượt xe (§14): chặng VỀ KHO không có chuyến riêng,
        nó tra bậc theo km của chính nó trên xe + phòng của chuyến ở điểm cuối."""
        pb = pb if pb is not None else self._phong_khoan_km(trip)
        if pb is None:
            return None
        muc_id = None
        if trip.vehicle_id is not None and self.xe is not None:
            x = self.xe.get(trip.vehicle_id)
            muc_id = getattr(x, "muc_khoan_km_id", None) if x is not None else None
        theo_bac = (self.muc_km.tra_don_gia(muc_id, int(km or 0))
                    if self.muc_km is not None else None)
        return theo_bac if theo_bac is not None else pb.don_gia_km

    # =====================================================================================
    # Lượt xe — tiền km theo CHẶNG (PRD khoán km §14, chủ chốt 18/09/2026)
    # =====================================================================================
    def _xep_vao_luot(self, trip, *, luot_xe_id, actor):
        """Ô Lượt xe lúc lên đơn. `None` = không vào lượt (đường cũ: một ô km cho cả chuyến);
        `"moi"` = lượt mới; số = ghép vào lượt ĐANG MỞ của CÙNG xe.

        Một lượt một xe: số đồng hồ là của một chiếc xe, trộn hai xe là trừ số đồng hồ xe này cho
        số xe kia."""
        if luot_xe_id in (None, ""):
            return None
        if trip.vehicle_id is None:
            raise DeliveryError("Chọn xe trước khi xếp vào lượt — lượt là vòng chạy của một chiếc xe.")
        if str(luot_xe_id) == LUOT_MOI:
            luot = self.deliveries.create_luot(
                code=self._sinh_ma("LX", self.deliveries.get_luot_by_code),
                vehicle_id=trip.vehicle_id,
                ngay=datetime.now(_VN_TZ).date(),
                created_by=getattr(actor, "id", None),
            )
        else:
            luot = self.deliveries.get_luot(int(luot_xe_id))
            if luot is None:
                raise DeliveryNotFound("Không tìm thấy lượt xe")
            if luot.ve_kho_luc is not None:
                raise DeliveryError(f"Lượt {luot.code} đã về kho — chọn lượt mới.")
            if luot.vehicle_id != trip.vehicle_id:
                raise DeliveryError(
                    f"Lượt {luot.code} chạy xe khác — một lượt chỉ một xe, vì số đồng hồ là của "
                    "một chiếc xe.")
        self.deliveries.them_diem(luot.id, trip.id)
        return luot

    def luot_mo_cua_xe(self, vehicle_id: int) -> list[dict]:
        """Lượt chưa về kho của một xe — nuôi ô Lượt xe lúc lên đơn."""
        ra = []
        for luot in self.deliveries.luot_mo_cua_xe(int(vehicle_id)):
            trips = [self.deliveries.get_trip(d.delivery_trip_id) for d in luot.diem]
            dau = next((t for t in trips if t is not None), None)
            nv = self.employees.get_by_id(dau.employee_id) if dau is not None else None
            ra.append({
                "id": luot.id, "code": luot.code, "ngay": luot.ngay, "so_diem": len(luot.diem),
                "tai_xe": getattr(nv, "full_name", None),
                "da_xuat_phat": luot.so_dong_ho_xuat_phat is not None,
            })
        return ra

    def _tinh_lai_luot(self, luot) -> None:
        """Tính lại MỌI chặng của lượt từ số đồng hồ — gọi mỗi lần có số mới.

        Chặng xếp theo SỐ ĐỒNG HỒ tăng dần, không theo thứ tự xếp lúc lên đơn: ghé khách nào trước
        là chuyện ngoài đường, đồng hồ mới là sự thật. Km + đơn giá của chặng tới điểm nào chụp vào
        CHÍNH chuyến đó (`trip.km`, `trip.don_gia_km`) ⇒ bảng lương, bảng đối chiếu, chia kíp đọc
        như cũ. Chặng về kho chụp trên lượt, chia cho kíp của điểm cuối."""
        xp = luot.so_dong_ho_xuat_phat
        if xp is None:
            return
        diem = sorted((d for d in luot.diem if d.so_dong_ho is not None),
                      key=lambda d: (int(d.so_dong_ho), d.id))
        truoc, cuoi = int(xp), None
        for d in diem:
            trip = self.deliveries.get_trip(d.delivery_trip_id)
            trip.km = int(d.so_dong_ho) - truoc
            self._chup_don_gia_km(trip)
            truoc, cuoi = int(d.so_dong_ho), trip
        if luot.so_dong_ho_ve_kho is not None and cuoi is not None:
            luot.km_ve_kho = int(luot.so_dong_ho_ve_kho) - truoc
            luot.ve_kho_trip_id = cuoi.id
            luot.don_gia_ve_kho = self._don_gia_chang(cuoi, luot.km_ve_kho)

    def _chan_ngoai_pham_vi_luot(self, luot, *, scope, actor) -> list:
        """Trả các chuyến của lượt; 403 nếu người gọi không xem được chuyến NÀO trong lượt."""
        trips = [t for t in (self.deliveries.get_trip(d.delivery_trip_id) for d in luot.diem)
                 if t is not None]
        loi = None
        for t in trips:
            try:
                self.chan_ngoai_pham_vi_trip(t, scope=scope, actor=actor)
                return trips
            except DeliveryForbidden as e:
                loi = e
        raise loi or DeliveryForbidden("Bạn không có quyền với lượt xe này")

    def _canh_bao_xuat_phat(self, luot, so: int) -> list[str]:
        """Số lúc xuất phát lệch số cuối đã ghi của xe ⇒ NHẮC, không chặn (sổ cũ gõ nhầm mà chặn
        là xe không chạy được lượt nào nữa, trong khi chưa có màn sửa số)."""
        cuoi = self.deliveries.so_dong_ho_cuoi_cua_xe(luot.vehicle_id, bo_qua_luot_id=luot.id)
        if cuoi is None or so == cuoi:
            return []
        if so > cuoi:
            return [f"Xe chạy ngoài sổ {so - cuoi} km kể từ lượt trước (số cuối đã ghi {cuoi})."]
        return [f"Số đồng hồ {so} nhỏ hơn số cuối đã ghi của xe ({cuoi}) — kiểm lại."]

    def _chan_xuat_phat_bat_thuong(self, luot, so: int, xac_nhan_km_lon: bool) -> None:
        """Số xuất phát NHỎ HƠN số cuối của xe ⇒ chặn TRƯỚC khi lưu, đòi xác nhận; vẫn cho qua khi
        xác nhận vì chưa có màn sửa số cuối của xe. Số LỚN hơn bao nhiêu cũng không hỏi (chủ chốt
        13/10/2026 gỡ ngưỡng 500 km): từ lượt thứ hai số rời kho đã lấy sẵn số cuối, không gõ nữa."""
        if xac_nhan_km_lon:
            return
        cuoi = self.deliveries.so_dong_ho_cuoi_cua_xe(luot.vehicle_id, bo_qua_luot_id=luot.id)
        if cuoi is not None and so < cuoi:
            raise DeliveryError(
                f"Số đồng hồ {so} nhỏ hơn số cuối đã ghi của xe ({cuoi}) — bất thường. "
                "Kiểm lại số trên đồng hồ; xác nhận lại nếu đúng.")

    def goi_y_xuat_phat(self, luot) -> int | None:
        return self.deliveries.so_dong_ho_cuoi_cua_xe(luot.vehicle_id, bo_qua_luot_id=luot.id)

    def luot_cua_trip(self, trip) -> dict | None:
        """Lượt xe nhìn từ MỘT chuyến — bảng chuyến đọc để biết hiện nút nào (None = ngoài lượt)."""
        return self.luot_cua_nhieu_trip([trip]).get(trip.id)

    def _goi_y_nhieu_luot(self, luots) -> dict[int, int | None]:
        """`goi_y_xuat_phat` cho các lượt chưa ghi số xuất phát — một lần cho cả trang."""
        return {lid: (n["so"] if n else None) for lid, n in self._nguon_goi_y_nhieu_luot(luots).items()}

    def _nguon_goi_y_nhieu_luot(self, luots) -> dict[int, dict | None]:
        """Như `_goi_y_nhieu_luot` nhưng kèm lượt + lúc ghi số đó (hộp Bắt đầu giao nói nguồn)."""
        chua = [l for l in luots if l.so_dong_ho_xuat_phat is None]
        return self.deliveries.nguon_so_cuoi_theo_luot(chua) if chua else {}

    def luot_cua_nhieu_trip(self, trips) -> dict[int, dict]:
        """`luot_cua_trip` cho cả trang chuyến, số truy vấn cố định (07/10/2026: bảng giao từng hỏi
        điểm → lượt → từng chuyến của lượt → số đồng hồ của xe cho MỖI chuyến). Chuyến ngoài lượt
        vắng mặt trong kết quả."""
        diem_map = self.deliveries.diem_theo_trip([t.id for t in trips])
        luots = {d.luot.id: d.luot for d in diem_map.values() if d.luot is not None}
        if not luots:
            return {}
        trang_thai = self.deliveries.trang_thai_theo_trip(
            [d.delivery_trip_id for l in luots.values() for d in l.diem])
        goi_y = self._goi_y_nhieu_luot(luots.values())
        ra: dict[int, dict] = {}
        for tid, diem in diem_map.items():
            luot = luots.get(diem.luot_xe_id)
            if luot is None:
                continue
            so_da_ghi = [(int(d.so_dong_ho), d.delivery_trip_id) for d in luot.diem
                         if d.so_dong_ho is not None]
            cuoi = max(so_da_ghi)[1] if so_da_ghi else None
            gan_nhat = max([s for s, _ in so_da_ghi]
                           + ([int(luot.so_dong_ho_xuat_phat)]
                              if luot.so_dong_ho_xuat_phat is not None else []), default=None)
            con_chua_xong = any(trang_thai.get(d.delivery_trip_id) in _CHUA_KET_QUA for d in luot.diem)
            ra[tid] = {
                "id": luot.id, "code": luot.code, "vehicle_id": luot.vehicle_id, "ngay": luot.ngay,
                "so_diem": len(luot.diem),
                "so_dong_ho_xuat_phat": luot.so_dong_ho_xuat_phat,
                "so_dong_ho_ve_kho": luot.so_dong_ho_ve_kho,
                "ve_kho_luc": luot.ve_kho_luc, "km_ve_kho": luot.km_ve_kho,
                "so_dong_ho": diem.so_dong_ho,
                "so_dong_ho_gan_nhat": gan_nhat,
                "goi_y_xuat_phat": goi_y.get(luot.id) if luot.so_dong_ho_xuat_phat is None else None,
                "cho_ve_kho": (luot.ve_kho_luc is None and bool(so_da_ghi) and not con_chua_xong),
                "la_diem_cuoi": cuoi == tid,
            }
        return ra

    def ve_kho(self, luot_id, *, so_dong_ho, actor, scope=None) -> dict:
        """Ghi số đồng hồ VỀ KHO ⇒ đóng lượt, tính chặng về kho (PRD khoán km §14)."""
        luot = self.deliveries.get_luot(int(luot_id))
        if luot is None:
            raise DeliveryNotFound("Không tìm thấy lượt xe")
        trips = self._chan_ngoai_pham_vi_luot(luot, scope=scope, actor=actor)
        if luot.ve_kho_luc is not None:
            raise DeliveryError(f"Lượt {luot.code} đã về kho rồi.")
        if luot.so_dong_ho_xuat_phat is None:
            raise DeliveryError(f"Lượt {luot.code} chưa có số đồng hồ lúc xuất phát.")
        con = [t for t in trips if t.trang_thai in _CHUA_KET_QUA]
        if con:
            raise DeliveryError(
                f"Còn {len(con)} điểm chưa nhập kết quả — nhập xong mới về kho được.")
        so_diem = [int(d.so_dong_ho) for d in luot.diem if d.so_dong_ho is not None]
        if not so_diem:
            raise DeliveryError(f"Lượt {luot.code} chưa có điểm giao nào có số đồng hồ.")
        if so_dong_ho is None:
            raise DeliveryError("Phải nhập số đồng hồ lúc về kho")
        so, cuoi = int(so_dong_ho), max(so_diem)
        if so < cuoi:
            raise DeliveryError(
                f"Số đồng hồ về kho ({so}) nhỏ hơn số ở điểm giao cuối ({cuoi}).")
        luot.so_dong_ho_ve_kho = so
        luot.ve_kho_luc = _utcnow()
        self._tinh_lai_luot(luot)
        return {"luot": luot, "canh_bao": []}

    # -- Gom theo lượt: MỘT lần bấm cho cả lượt ---------------------------------------------
    # Chủ chốt 18/09/2026: "gom nhiều phiếu lại chạy 1 lượt" — MỖI yêu cầu vẫn MỘT chuyến, MỘT
    # phiếu xuất kho, MỘT kết cục; lượt chỉ gom ĐƯỜNG ĐI. Các hàm dưới gọi lại đúng hàm của từng
    # chuyến nên mọi luật cũ áp y hệt. Tất cả hoặc không gì: một chuyến hỏng là ném lỗi, router
    # không commit, cả lô không lưu — lưu nửa lô thì người bấm phải tự dò cái nào đã qua.
    def len_luot(self, *, request_ids, employee_id, vehicle_id, actor, luot_xe_id=LUOT_MOI, phu_xe_employee_id=None, ghi_chu_phan_cong=None,
                 scope=None) -> dict:
        """Lên đơn NHIỀU yêu cầu giao vào MỘT lượt xe (lượt mới hoặc lượt đang mở của xe đó)."""
        ids = list(dict.fromkeys(int(x) for x in (request_ids or [])))
        if not ids:
            raise DeliveryError("Chọn ít nhất một yêu cầu giao")
        if vehicle_id in (None, "", 0):
            raise DeliveryError("Chọn xe — lượt là vòng chạy của một chiếc xe.")
        luot = LUOT_MOI if luot_xe_id in (None, "") else luot_xe_id
        trips, canh_bao, phieu = [], [], []
        for rid in ids:
            try:
                kq = self.len_ke_hoach(
                    request_id=rid, employee_id=employee_id, actor=actor, scope=scope,
                    phu_xe_employee_id=phu_xe_employee_id, vehicle_id=vehicle_id,
                    ghi_chu_phan_cong=ghi_chu_phan_cong, luot_xe_id=luot, bao=False,
                )
            except DeliveryError as e:
                # Nói RÕ yêu cầu nào hỏng — cả lô bị bỏ, người bấm cần biết gỡ cái nào ra.
                req = self.deliveries.get_request(rid)
                raise type(e)(f"Yêu cầu {getattr(req, 'code', None) or f'#{rid}'}: {e}") from e
            trips.append(kq["trip"])
            canh_bao += kq["canh_bao"]
            if kq["phieu"] is not None:
                phieu.append(kq["phieu"])
            # Chuyến đầu mở lượt MỚI ⇒ các chuyến sau ghép vào CHÍNH lượt đó (và nhờ vậy không bị
            # nhắc "đang có chuyến" lẫn nhau — `len_ke_hoach` bỏ qua các chuyến cùng lượt).
            luot = self.deliveries.diem_cua_trip(kq["trip"].id).luot_xe_id
        luot_obj = self.deliveries.get_luot(int(luot))
        self.bao_tai_xe(trips[0], f"Bạn được phân lượt {luot_obj.code} — {len(trips)} điểm giao.",
                        viec="phan_chuyen")
        return {"luot": luot_obj, "trips": trips, "phieu": phieu,
                "canh_bao": list(dict.fromkeys(canh_bao))}

    def _lay_luot(self, luot_id):
        luot = self.deliveries.get_luot(int(luot_id))
        if luot is None:
            raise DeliveryNotFound("Không tìm thấy lượt xe")
        return luot

    def _trips_luot_duoc_lam(self, luot, *, scope, actor) -> list:
        """Chuyến của lượt mà người gọi được THAO TÁC, theo thứ tự xếp vào lượt. Chuyến ngoài phạm
        vi thì bỏ qua (không chặn cả lượt); không còn chuyến nào thì 403."""
        ra = []
        for d in luot.diem:
            t = self.deliveries.get_trip(d.delivery_trip_id)
            if t is None:
                continue
            try:
                self.chan_ngoai_pham_vi_trip(t, scope=scope, actor=actor)
            except DeliveryForbidden:
                continue
            ra.append(t)
        if not ra:
            raise DeliveryForbidden("Bạn không có quyền với lượt xe này")
        return ra

    def bat_dau_giao_ca_luot(self, luot_id, *, actor, scope=None, so_dong_ho_xuat_phat=None,
                             xac_nhan_km_lon=False) -> dict:
        """Xe rời kho với mọi chuyến ĐÃ LẤY HÀNG của lượt; số đồng hồ xuất phát ghi MỘT lần.

        Chuyến chưa lấy hàng thì để lại (không chặn) nhưng NHẮC: xe đi rồi mà còn đơn chưa lên xe
        là chuyện người lên đơn phải biết — hoặc huỷ khỏi lượt, hoặc đơn đó đi lượt sau."""
        luot = self._lay_luot(luot_id)
        trips = self._trips_luot_duoc_lam(luot, scope=scope, actor=actor)
        can = [t for t in trips if t.trang_thai == LG_DA_LAY_HANG]
        if not can:
            raise DeliveryError(f"Lượt {luot.code} không có chuyến nào đã lấy hàng để bắt đầu giao.")
        canh_bao: list[str] = []
        for t in can:
            canh_bao += self.bat_dau_giao(t.id, actor=actor, scope=scope,
                                          so_dong_ho_xuat_phat=so_dong_ho_xuat_phat,
                                          xac_nhan_km_lon=xac_nhan_km_lon)["canh_bao"]
        chua_lay = [t for t in trips if t.trang_thai in (LG_DA_LEN_KE_HOACH, LG_DANG_CHUAN_BI)]
        if chua_lay:
            canh_bao.append(f"Còn {len(chua_lay)} chuyến của lượt kho chưa xuất hàng — chưa bắt đầu giao.")
        return {"trips": can, "canh_bao": canh_bao}

    def chi_tiet_luot(self, luot_id, *, actor, scope=None) -> dict:
        """Cả lượt nhìn một chỗ: các điểm theo THỨ TỰ CHẶNG (số đồng hồ tăng dần; điểm chưa có số
        xếp cuối theo thứ tự xếp vào lượt) + số đếm để giao diện biết bày nút nào."""
        luot = self._lay_luot(luot_id)
        kq = self.chi_tiet_cac_luot([luot.id], actor=actor, scope=scope).get(luot.id)
        if kq is None:
            raise DeliveryForbidden("Bạn không có quyền xem chuyến giao này" if luot.diem
                                    else "Bạn không có quyền với lượt xe này")
        return kq

    def chi_tiet_cac_luot(self, luot_ids, *, actor, scope=None) -> dict[int, dict]:
        """`chi_tiet_luot` cho cả trang bảng giao, số truy vấn cố định (07/10/2026 — trước đây mỗi
        lượt nạp lại từng chuyến, hỏi yêu cầu kho từng chuyến, ba câu số đồng hồ của xe). Lượt đã
        xoá, hoặc người gọi không xem được chuyến NÀO trong lượt (luật `_chan_ngoai_pham_vi_luot`),
        thì vắng mặt."""
        luots = list(self.deliveries.luot_theo_ids(luot_ids).values())
        if not luots:
            return {}
        trip_map = self.deliveries.trips_theo_ids(
            [d.delivery_trip_id for l in luots for d in l.diem])
        eid = self._employee_cua_user(actor) if scope == SCOPE_OWN else None
        phong = self._phong_duoc_xem(scope=scope, actor=actor)
        xem_duoc: dict[int, tuple] = {}
        for l in luots:
            trips = [trip_map[d.delivery_trip_id] for d in l.diem if d.delivery_trip_id in trip_map]
            if any(self._xem_duoc_trip(t, scope=scope, actor=actor, eid=eid, phong=phong) for t in trips):
                xem_duoc[l.id] = (l, {t.id: t for t in trips})
        nguon = self._nguon_goi_y_nhieu_luot([l for l, _ in xem_duoc.values()])
        ra: dict[int, dict] = {}
        for lid, (luot, trips) in xem_duoc.items():
            ng = nguon.get(luot.id) if luot.so_dong_ho_xuat_phat is None else None
            diem = sorted(luot.diem, key=lambda d: (d.so_dong_ho is None, int(d.so_dong_ho or 0), d.id))
            ds = [trips[d.delivery_trip_id] for d in diem if d.delivery_trip_id in trips]
            co_so = {d.delivery_trip_id for d in diem if d.so_dong_ho is not None}

            def dem(tt) -> int:
                return sum(1 for t in ds if t.trang_thai == tt)

            so_da_ghi = [int(d.so_dong_ho) for d in diem if d.so_dong_ho is not None]
            ra[lid] = {
                "luot": luot,
                "trips": ds,
                "goi_y_xuat_phat": ng["so"] if ng else None,
                "goi_y_nguon": ng,
                "so_dong_ho_gan_nhat": max(
                    so_da_ghi + ([int(luot.so_dong_ho_xuat_phat)]
                                 if luot.so_dong_ho_xuat_phat is not None else []), default=None),
                "cho_ve_kho": (luot.ve_kho_luc is None and bool(so_da_ghi)
                               and not any(t.trang_thai in _CHUA_KET_QUA for t in ds)),
                # Chờ kho xuất: lên đơn đã gửi kho, kho ghi sổ xong thì tự sang "đã lấy hàng".
                "so_cho_lay_hang": dem(LG_DANG_CHUAN_BI),
                "so_cho_bat_dau": dem(LG_DA_LAY_HANG),
                "so_dang_giao": dem(LG_DANG_GIAO),
                # Km chặng chỉ có nghĩa khi điểm đã có số đồng hồ; + chặng về kho.
                "tong_km": sum(int(t.km or 0) for t in ds if t.id in co_so) + int(luot.km_ve_kho or 0),
            }
        return ra

    def _chuan_hoa_phu_xe(self, employee_id, phu_xe_employee_id):
        """Kiểm phụ xe và trả về id đã chuẩn hoá (None nếu không có).

        ⭐ Chặn xếp CÙNG MỘT NGƯỜI vào cả hai ô. Không chặn thì họ ăn `pct_tai_xe` + `pct_phu_xe`
        = 100% của chính chuyến đó — nhìn bảng lương không thấy gì bất thường, vì tổng vẫn đúng
        bằng tiền một chuyến. Chỉ có điều đáng ra phải chia cho hai người.
        """
        if phu_xe_employee_id in (None, "", 0):
            return None
        phu_xe_employee_id = int(phu_xe_employee_id)
        if phu_xe_employee_id == int(employee_id):
            raise DeliveryError("Tài xế và phụ xe không được là cùng một người")
        if self.employees.get_by_id(phu_xe_employee_id) is None:
            raise DeliveryNotFound("Không tìm thấy nhân viên phụ xe")
        return phu_xe_employee_id

    def nhac_kip_dang_ban(self, *, employee_id, phu_xe_employee_id, bo_qua_trip_id=None,
                          bo_qua_luot_id=None) -> list[str]:
        """NHẮC (không chặn) khi tài xế / phụ xe đang ôm chuyến chưa xong ở lượt khác.

        Trước mg 0400 chỗ này CHẶN trùng khoảng [giờ lấy, giờ giao]; hai giờ đó chỉ là số mặc định
        nên gỡ cùng cột. Một người có chuyến chiều nay và chuyến sáng mai là chuyện thường ⇒ chỉ
        nhắc để người lên đơn tự xem. Soi CẢ HAI VAI: người đang làm phụ xe cũng đang bận.
        """
        nhac: list[str] = []
        for nhan, eid in (("Tài xế", employee_id), ("Phụ xe", phu_xe_employee_id)):
            if not eid:
                continue
            dang = self.deliveries.chuyen_dang_chay_cua_kip(
                employee_id=int(eid), bo_qua_trip_id=bo_qua_trip_id, bo_qua_luot_id=bo_qua_luot_id)
            if dang:
                nhac.append(f"{nhan} đang có {len(dang)} chuyến chưa xong ở lượt khác.")
        return nhac

    def len_ke_hoach(self, *, request_id, employee_id, actor, ghi_chu_phan_cong=None, scope=None,
                     phu_xe_employee_id=None, vehicle_id=None, luot_xe_id=None,
                     bao: bool = True) -> dict:
        """`bao=False`: không đẩy tin cho tài xế — `len_luot` gọi hàm này N lần rồi báo MỘT tin cho
        cả lượt, thay vì N cái toast cùng lúc."""
        req = self.deliveries.get_request(request_id)
        if req is None:
            raise DeliveryNotFound("Không tìm thấy yêu cầu giao hàng")
        self.chan_ngoai_pham_vi_yeu_cau(req, scope=scope, actor=actor)
        if req.trang_thai == YC_DA_HUY:
            raise DeliveryError("Yêu cầu đã huỷ, không lên kế hoạch được")
        # MỘT YÊU CẦU = MỘT CHUYẾN (chủ chốt 22/08/2026, PRD `prd-giao-hang-mot-yeu-cau-mot-chuyen`).
        # Trước đây chỉ chặn chuyến ĐANG CHẠY, tức chuyến hỏng xong là xếp tiếp được chuyến thứ hai
        # trong cùng yêu cầu. Nay muốn giao lại thì lập YÊU CẦU MỚI — một yêu cầu chỉ có một kết cục.
        cu = self.deliveries.trips_cua_yeu_cau(request_id)
        if cu:
            raise DeliveryError(
                "Yêu cầu này đã có chuyến giao. Muốn giao lại thì lập yêu cầu giao mới."
            )
        if self.trang_thai_yeu_cau(req) == YC_DA_GIAO_DU:
            raise DeliveryError("Yêu cầu đã giao đủ")
        if self.employees.get_by_id(employee_id) is None:
            raise DeliveryNotFound("Không tìm thấy nhân viên giao hàng")
        phu_xe_employee_id = self._chuan_hoa_phu_xe(employee_id, phu_xe_employee_id)
        vehicle_id = self._chuan_hoa_xe(vehicle_id)
        self._doi_xe(employee_id, vehicle_id)

        # Ghép vào lượt đang mở ⇒ các chuyến CÙNG lượt là cùng một vòng xe, không nhắc.
        cung_luot = (int(luot_xe_id) if luot_xe_id not in (None, "")
                     and str(luot_xe_id) != LUOT_MOI else None)
        canh_bao = self.nhac_kip_dang_ban(
            employee_id=employee_id, phu_xe_employee_id=phu_xe_employee_id,
            bo_qua_luot_id=cung_luot,
        )

        # (đẩy realtime sau khi có `trip` — xem cuối hàm)
        trip = self.deliveries.create_trip(
            request_id=request_id,
            lan_thu=self.deliveries.lan_thu_ke_tiep(request_id),
            employee_id=employee_id,
            phu_xe_employee_id=phu_xe_employee_id,
            vehicle_id=vehicle_id,
            ghi_chu_phan_cong=ghi_chu_phan_cong,
            trang_thai=LG_DA_LEN_KE_HOACH,
            created_by=getattr(actor, "id", None),
        )
        self.deliveries.ghi_lich_su(
            trip_id=trip.id, tu_trang_thai=None, den_trang_thai=LG_DA_LEN_KE_HOACH,
            nguoi_thao_tac_id=getattr(actor, "id", None), ghi_chu=ghi_chu_phan_cong,
        )
        # Lượt xe (PRD khoán km §14): người lên đơn xếp chuyến vào lượt mới hoặc lượt đang mở.
        self._xep_vao_luot(trip, luot_xe_id=luot_xe_id, actor=actor)
        # Lên đơn = gửi kho luôn (luật 6, 12/10/2026). Phiếu tạo `commit=False` ⇒ người gọi commit
        # rồi mới báo kho (`thong_bao_yeu_cau_moi`).
        phieu = self._tu_gui_kho(trip, actor=actor, scope=scope)
        if bao:
            self.bao_tai_xe(trip, "Bạn được phân một chuyến giao mới.", viec="phan_chuyen")
        return {"trip": trip, "canh_bao": canh_bao, "phieu": phieu}

    def _tu_gui_kho(self, trip, *, actor, scope):
        """Đề nghị xuất kho của chuyến vừa lên đơn. Không ghi chú tự sinh nữa (12/10/2026): khách,
        đơn, lượt, xe, tài xế kho đọc ở khối "Giao hàng" của đề nghị; ô ghi chú để người lên đơn dặn
        kho ở bước gửi kho. Không nối service kho (vài bộ test dựng service trần) thì thôi."""
        if self.stock_requests is None:
            return None
        return self._gui_yeu_cau_xuat_kho(trip, actor=actor, ghi_chu=None)

    def yeu_cau_kho_cua_trip(self, trip_id: int):
        """Yêu cầu XUẤT kho còn sống của chuyến (None nếu chưa gửi hoặc đã huỷ)."""
        if self.stock_requests is None:
            return None
        return self.stock_requests.requests.tim_theo_delivery_trip(trip_id, loai="XUAT")

    def yeu_cau_tra_hang_cua_trip(self, trip_id: int):
        """Yêu cầu NHẬP kho (trả hàng về) của chuyến — None nếu chưa trả."""
        if self.stock_requests is None:
            return None
        return self.stock_requests.requests.tim_theo_delivery_trip(trip_id, loai="NHAP")

    def bao_tai_xe(self, trip, message: str, *, viec: str) -> None:
        """Đẩy REAL-TIME tới tài xế của chuyến (CLAUDE.md: gửi nội bộ phải tức thì).

        Tài xế không ngồi canh màn hình — họ đang ở kho hoặc trên đường. Bắt họ F5 để biết
        "kho soạn xong chưa" là bắt đoán, mà đoán sai thì hoặc đi sớm ngồi chờ, hoặc đi muộn.

        Im lặng khi không tìm được tài khoản: tài xế có thể chưa được cấp login (hồ sơ nhân sự
        có trước tài khoản). Ném lỗi ở đây là chặn cả thao tác nghiệp vụ chỉ vì không gửi được
        một cái toast.
        """
        if tat(GIAO_HANG):  # chuyến ẩn của Xuất hàng: người đứng tên là người bấm, không phải tài xế
            return
        emp = self.employees.get_by_id(getattr(trip, "employee_id", None) or 0)
        uid = getattr(emp, "user_id", None)
        if not uid:
            return
        req = self.deliveries.get_request(trip.request_id)
        hub.publish(int(uid), {
            "type": "giao_hang_chuyen",
            "viec": viec,
            "trip_id": trip.id,
            "request_code": getattr(req, "code", None),
            "khach": getattr(req, "customer_name", None),
            "message": message,
        })
        tin_dich_danh.giao_hang(self.employees.db, int(uid), message, link_loai="giao_hang", link_id=trip.id)

    def thong_ke_thang(self, employee_id: int, *, ngay: date | None = None) -> dict:
        """Số chuyến hoàn thành + tổng km trong THÁNG chứa `ngay` (tab Nhân viên giao hàng).

        Khác `thong_ke_ngay` ở đúng một chỗ: khung thời gian. Tách hàm chứ không thêm cờ vào hàm
        kia — hai câu hỏi khác nhau ("hôm nay tài xế này chạy bao nhiêu" để điều độ, "tháng này
        bao nhiêu" để theo dõi), và gộp thành một hàm có cờ thì nơi gọi phải nhớ cờ nghĩa là gì.
        """
        ngay = ngay or date.today()
        return _thong_ke_chuyen(
            self.deliveries.list_trips(employee_ids=[employee_id]),
            self.deliveries.ve_kho_cua_tai_xe(employee_id),
            lambda luc: (luc.year, luc.month) == (ngay.year, ngay.month),
        )

    def kho_da_lap_phieu(self, trip_id: int) -> bool:
        """Kho đã LẬP PHIẾU cho chuyến này chưa ⇒ "Kho đã chuẩn bị xong" (chủ chốt 20/08/2026).

        SUY RA, không phải trạng thái lưu sẵn — cùng luật với "đã giao = tổng số thực nhận": kho
        thao tác trên màn của HỌ, không ai bấm gì trên màn Giao hàng, nên một cột lưu ở đây sớm
        muộn lệch với sổ kho.

        Mốc là **lập phiếu**, KHÔNG phải ghi sổ: lập phiếu nghĩa là kho đã soạn hàng và viết
        chứng từ — tài xế tới lấy được. Ghi sổ (`REQ_DONE`) chỉ đến sau khi hàng đã ra khỏi kho,
        lúc đó thì muộn rồi.

        Phiếu đã HUỶ không tính — huỷ là quay về chưa chuẩn bị.

        Đọc qua repo giao hàng chứ không qua service kho: tiến độ đơn dựng service KHÔNG kèm kho,
        đi đường kia thì drawer đơn luôn báo "đang chuẩn bị" trong khi màn Giao hàng báo "xong".
        """
        yc = self.deliveries.yeu_cau_kho_cua_chuyen(trip_id, "XUAT")
        if yc is None:
            return False
        from ..models.stock_voucher import VOUCHER_CANCELLED, StockVoucher

        return self.deliveries.db.query(
            StockVoucher.id
        ).filter(
            StockVoucher.request_id == yc.id,
            StockVoucher.trang_thai != VOUCHER_CANCELLED,
        ).first() is not None

    def hang_can_xuat(self, trip) -> list[dict]:
        """Dòng xuất kho SUY RA từ yêu cầu giao — không ai gõ tay.

        = mặt hàng + đơn vị đã khai trên dòng yêu cầu, số lượng = phần CÒN PHẢI GIAO của chính
        yêu cầu đó (trừ các lần giao trước). Yêu cầu đã nói rõ giao cái gì bao nhiêu; bắt gõ lại
        ở bước xuất kho là mời gõ sai, mà sai thì kho xuất nhầm hàng.
        """
        req = self.deliveries.get_request(trip.request_id)
        if req is None:
            raise DeliveryNotFound("Không tìm thấy yêu cầu giao hàng")
        da_giao = self.deliveries.da_giao_cua_yeu_cau(req.id)
        theo_sau = self._dong_theo_sau_cum(req)
        ra: list[dict] = []
        for ln in req.lines:
            con = int(ln.qty) - int(da_giao.get(ln.order_line_id, 0))
            if con <= 0 or ln.order_line_id in theo_sau:
                continue
            if not ln.hang_loai or ln.hang_id is None or not ln.dvt:
                raise DeliveryError(
                    "Dòng hàng chưa khai mặt hàng kho — sửa yêu cầu giao và chọn mặt hàng trong "
                    "danh mục Giấy / Vật tư khác trước khi gửi kho."
                )
            ra.append({"hang_loai": ln.hang_loai, "hang_id": ln.hang_id,
                       "dvt": ln.dvt, "sl_de_nghi": con, "order_line_id": ln.order_line_id})
        if not ra:
            raise DeliveryError("Không còn hàng nào phải xuất cho chuyến này")
        return ra

    def _dong_theo_sau_cum(self, req) -> set[int]:
        """`order_line_id` các dòng THEO SAU trong cụm bán mà dòng đầu cụm có mặt trên yêu cầu.

        Những dòng này không xuất kho riêng (dòng đầu đã mang mã cả cụm). Dòng trống mặt hàng mà
        KHÔNG thuộc cụm nào vẫn phải báo lỗi như cũ, nên không lọc bừa theo `hang_id is None`.
        """
        order = self.orders.get_by_id(req.order_id)
        if order is None:
            return set()
        tren_yc = {ln.order_line_id for ln in req.lines if ln.hang_id is not None}
        ra: set[int] = set()
        for cum in cum_ban(order):
            if len(cum.dong) > 1 and cum.dong_dau.id in tren_yc:
                ra.update(od.id for od in cum.dong[1:])
        return ra

    def _gui_yeu_cau_xuat_kho(self, trip, *, actor, ghi_chu):
        """Gửi YÊU CẦU XUẤT KHO thật cho chuyến — không phải chứng từ riêng của Giao hàng.

        Gọi thẳng `StockRequestService.create()`: mọi luật của kho (mặt hàng phải có trong danh
        mục Giấy / Vật tư khác, đơn vị phải đổi được về đơn vị gốc, tạo là duyệt luôn) áp cho
        giao hàng y hệt mọi bộ phận khác — miễn phí, và không sửa gì bên kho.

        Dòng hàng KHÔNG nhận từ ngoài — suy ra từ chính yêu cầu giao (`hang_can_xuat`). Yêu cầu
        đã nói giao cái gì bao nhiêu, nên xuất kho phải khớp y hệt; cho gõ lại là mở đường cho
        lệch số và xuất nhầm hàng (chủ chốt 19/08/2026).

        Kho cũng KHÔNG nhận từ ngoài: hàng giao là thành phẩm, mà thành phẩm chỉ nằm ở Kho thành
        phẩm (12/10/2026, `kho_thanh_pham`) ⇒ đề nghị gắn sẵn kho đó, thủ kho khỏi chọn.
        """
        from .kho_thanh_pham import id_kho_thanh_pham

        lines = self.hang_can_xuat(trip)
        yc = self.deliveries.get_request(trip.request_id)
        ngay_can = getattr(yc, "ngay_can_giao", None) or datetime.now(_VN_TZ).date()
        kho_id = id_kho_thanh_pham(self.deliveries.db)
        self._chan_thieu_ton(lines, kho_id)
        req = self.stock_requests.create(
            user=actor,
            loai="XUAT",
            lines=lines,
            kho_id=kho_id,
            # Kho xếp thứ tự soạn theo cột "Cần lúc". Lúc lên đơn chưa ai hẹn giờ ⇒ ngày cần giao
            # của yêu cầu; người lên đơn hẹn giờ ở bước gửi kho ngay sau đó (`hen_kho`).
            ngay_can=ngay_can,
            ghi_chu=ghi_chu,
            delivery_trip_id=trip.id,
            # Kho mặc định tự commit từng phiếu — lượt nhiều đơn thì phiếu thứ ba hỏng là hai phiếu
            # đầu đã nằm sổ. Tắt đi để cả lần lên đơn là MỘT giao dịch; người gọi đẩy tin cho kho
            # SAU commit (`thong_bao_yeu_cau_moi`).
            commit=False,
        )
        # Kho đã nhận việc ⇒ chuyến sang "Chờ kho xuất". Không có bước duyệt nào ở giữa:
        # `create()` của họ duyệt luôn (bỏ bước duyệt 06/08/2026).
        self._doi_trang_thai(trip, LG_DANG_CHUAN_BI, actor=actor,
                             ghi_chu=f"Yêu cầu xuất kho {req.ma}")
        return req

    def sau_ghi_so_xuat(self, stock_request, *, actor):
        """Kho ghi sổ phiếu XUẤT của chuyến xong (yêu cầu `done`) ⇒ hàng đã ra khỏi kho, chuyến
        sang "Đã lấy hàng" (12/10/2026 — bỏ nút tài xế tự bấm: bấm được cả khi kho chưa lập phiếu).
        Xuất thiếu (yêu cầu chưa `done`) thì chuyến vẫn chờ. Trả chuyến vừa đổi, hoặc None —
        người gọi commit rồi mới báo tài xế."""
        if (getattr(stock_request, "loai", None) != "XUAT"
                or not getattr(stock_request, "delivery_trip_id", None)
                or stock_request.trang_thai != REQ_DONE):
            return None
        trip = self.deliveries.get_trip(int(stock_request.delivery_trip_id))
        if trip is None or trip.trang_thai != LG_DANG_CHUAN_BI:
            return None
        if tat(GIAO_HANG):
            # Không tài xế, không bước giao: hàng ra khỏi kho là đã giao (Xuất hàng ở đơn bán).
            req = self.deliveries.get_request(trip.request_id)
            self._ghi_dong_thuc_nhan(trip, req, ket_qua=LG_THANH_CONG, so_thuc_nhan=None)
            trip.thoi_gian_ket_thuc = datetime.now(timezone.utc)
            self._doi_trang_thai(trip, LG_THANH_CONG, actor=actor,
                                 ghi_chu=f"Kho đã xuất hàng — {stock_request.ma}")
            self._bao_luot_khach_nhan(trip, req, actor=actor)
            return trip
        self._doi_trang_thai(trip, LG_DA_LAY_HANG, actor=actor,
                             ghi_chu=f"Kho đã xuất hàng — {stock_request.ma}")
        return trip

    def giam_so_khach_nhan(self, stock_request, moi_theo_dong: dict[int, float]):
        """Kho sửa giảm phiếu xuất đã ghi sổ của một chuyến ẩn (bản tắt Giao hàng): số khách nhận hạ
        theo. `moi_theo_dong` = {dòng yêu cầu kho: tổng đã xuất mới}. Kiểm hết ở đây, chưa ghi gì; trả
        hàm áp (cùng giao dịch với phiếu kho), hoặc None khi không có gì phải sửa. Bản bật Giao hàng
        giữ nguyên: số khách nhận do tài xế báo."""
        trip_id = getattr(stock_request, "delivery_trip_id", None)
        if not trip_id or not tat(GIAO_HANG):
            return None
        trip = self.deliveries.get_trip(int(trip_id))
        if trip is None or trip.trang_thai != LG_THANH_CONG:
            return None
        req = self.deliveries.get_request(trip.request_id)
        order = self.orders.get_by_id(req.order_id)
        dong_chuyen = {d.order_line_id: d for d in trip.lines}
        # Dòng yêu cầu kho sinh từ `hang_can_xuat`: theo thứ tự dòng yêu cầu giao, bỏ dòng theo sau của
        # cụm và dòng các chuyến trước đã giao đủ. Nối lại đúng phép đó, lệch một chỗ là chặn.
        theo_sau = self._dong_theo_sau_cum(req)
        da_giao = self.deliveries.da_giao_cua_yeu_cau(req.id)
        dau = [
            ln for ln in req.lines
            if ln.order_line_id not in theo_sau
            and int(ln.qty) - int(da_giao.get(ln.order_line_id, 0))
            + int(getattr(dong_chuyen.get(ln.order_line_id), "qty_giao", 0)) > 0
        ]
        dong_kho = sorted(stock_request.lines, key=lambda r: r.id)
        khong_noi_duoc = (
            "Không đối chiếu được dòng phiếu xuất với hàng của đơn nên chưa sửa được số khách nhận.")
        if len(dau) != len(dong_kho) or any(
            (a.hang_loai, a.hang_id, a.dvt) != (b.hang_loai, b.hang_id, b.dvt)
            for a, b in zip(dau, dong_kho)
        ):
            raise DeliveryError(khong_noi_duoc)
        cum_theo_dau = {c.dong_dau.id: c for c in cum_ban(order)}
        sua: list[tuple] = []
        for ln, rl in zip(dau, dong_kho):
            if rl.id not in moi_theo_dong:
                continue
            cum = cum_theo_dau.get(ln.order_line_id)
            theo = [od.id for od in cum.dong[1:] if od.id in theo_sau] if cum else []
            ids = [i for i in [ln.order_line_id, *theo] if i in dong_chuyen]
            if ln.order_line_id not in ids:
                raise DeliveryError(khong_noi_duoc)
            so = so_khach_nhan_moi(self.deliveries.db, order_id=req.order_id, kind=KIND_TRIP,
                                   luot_id=trip.id, order_line_ids=ids, so_moi=moi_theo_dong[rl.id])
            sua += [(dong_chuyen[i], so) for i in ids]
        if not sua:
            return None

        def ap() -> int:
            for dong, so in sua:
                dong.qty_giao = so
            return req.order_id

        return ap

    def sau_kho_huy_xuat(self, stock_request, *, actor):
        """Kho huỷ đề nghị xuất của chuyến (huỷ yêu cầu, hoặc huỷ phiếu nháp cuối cùng) ⇒ kho không
        xuất nữa, chuyến rời "Chờ kho xuất" về "Đã lên kế hoạch" — trạng thái trước khi gửi kho — và
        lịch sử chuyến ghi lý do của kho (#32, 18/10/2026). Trước đó chuyến kẹt "Chờ kho xuất" mãi,
        điều phối không biết kho đã huỷ.

        Chỉ đổi khi chuyến còn ĐANG chờ kho: lời huỷ đến từ chính `huy_ke_hoach` thì chuyến đã
        `da_huy`, không kéo ngược. Trả chuyến vừa đổi, hoặc None — người gọi commit rồi mới báo."""
        from ..models.stock_request import REQ_CANCELLED

        if (getattr(stock_request, "loai", None) != "XUAT"
                or not getattr(stock_request, "delivery_trip_id", None)
                or stock_request.trang_thai != REQ_CANCELLED):
            return None
        trip = self.deliveries.get_trip(int(stock_request.delivery_trip_id))
        if trip is None or trip.trang_thai != LG_DANG_CHUAN_BI:
            return None
        ly_do = (getattr(stock_request, "ly_do_huy", None) or "").strip()
        if tat(GIAO_HANG):
            # Không ai lên đơn lại được ⇒ huỷ hẳn chuyến + yêu cầu, hàng thôi "đang giữ" cho đơn.
            ly = (f"Kho huỷ yêu cầu xuất {stock_request.ma}"
                  + (f": {ly_do}" if ly_do else ""))[:500]
            self._doi_trang_thai(trip, LG_DA_HUY, actor=actor, ly_do=ly)
            req = self.deliveries.get_request(trip.request_id)
            if req is not None:
                req.trang_thai, req.ly_do_huy = YC_DA_HUY, ly
            return trip
        self._doi_trang_thai(
            trip, LG_DA_LEN_KE_HOACH, actor=actor,
            ly_do=(f"Kho huỷ yêu cầu xuất {stock_request.ma}: {ly_do}" if ly_do
                   else f"Kho huỷ yêu cầu xuất {stock_request.ma}")[:500])
        return trip

    def _chan_thieu_ton(self, lines: list[dict], kho_id) -> None:
        """Kiểm lại TỒN THẬT ở Kho thành phẩm lúc gửi xuất (19/09/2026). Lúc lập yêu cầu hàng đã có,
        nhưng từ đó tới lúc xếp chuyến kho có thể đã xuất cho việc khác — gửi yêu cầu xuất mà kho
        không có hàng là để thủ kho và tài xế tự phát hiện ở cửa kho."""
        from ..repositories.stock_lot_repo import StockLotRepository
        from ..models.vat_lieu_kho import VatTuInAn

        ton = StockLotRepository(self.deliveries.db).on_hand_by_kho(
            [(ln["hang_loai"], ln["hang_id"]) for ln in lines])
        for ln in lines:
            theo_kho = ton.get((ln["hang_loai"], ln["hang_id"]), {})
            # `kho_id` None chỉ khi DB chưa có Kho thành phẩm (chưa migrate) ⇒ so với tổng mọi kho.
            co = (float(theo_kho.get(int(kho_id), 0.0)) if kho_id is not None
                  else float(sum(theo_kho.values())))
            if co + 1e-9 < float(ln["sl_de_nghi"]):
                h = self.deliveries.db.get(VatTuInAn, ln["hang_id"]) if ln["hang_loai"] == "vat_tu" else None
                ten = getattr(h, "ten", None) or f"mặt hàng #{ln['hang_id']}"
                raise DeliveryError(
                    f"Kho thành phẩm chỉ còn {co:g} «{ten}», chuyến cần {float(ln['sl_de_nghi']):g}. "
                    "Chờ nhập kho thêm.")

    def doi_ke_hoach(self, trip_id, *, actor, scope=None, employee_id=None, ghi_chu_phan_cong=None,
                     phu_xe_employee_id=_KHONG_GUI, vehicle_id=_KHONG_GUI) -> dict:
        """Đổi người / xe khi tài xế CHƯA cầm hàng. Giờ hẹn kho đổi ở bước gửi kho (`hen_kho`)."""
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        if trip.trang_thai not in LAN_GIAO_SUA_DUOC:
            raise DeliveryError("Tài xế đã nhận hàng — không đổi kế hoạch được nữa")

        moi_nv = employee_id if employee_id is not None else trip.employee_id
        # `_KHONG_GUI` chứ không phải `None`: người dùng GỠ phụ xe cũng gửi `None` lên. Lấy `None`
        # làm "không gửi" thì không có đường nào gỡ được phụ xe đã xếp.
        moi_phu = (trip.phu_xe_employee_id if phu_xe_employee_id is _KHONG_GUI
                   else self._chuan_hoa_phu_xe(moi_nv, phu_xe_employee_id))
        # `_KHONG_GUI` y như phụ xe: gỡ xe đã xếp cũng gửi `None` lên.
        moi_xe = (trip.vehicle_id if vehicle_id is _KHONG_GUI
                  else self._chuan_hoa_xe(vehicle_id))
        diem = self.deliveries.diem_cua_trip(trip.id)
        if diem is not None and moi_xe != trip.vehicle_id:
            # Chuyến trong lượt ăn số đồng hồ của XE lượt — đổi xe riêng một chuyến là trừ số
            # đồng hồ xe này cho số xe kia.
            luot = self.deliveries.get_luot(diem.luot_xe_id)
            raise DeliveryError(
                f"Chuyến thuộc lượt {getattr(luot, 'code', '')} — không đổi xe riêng một chuyến. "
                "Huỷ kế hoạch rồi lên đơn lại vào lượt của xe kia.")
        self._doi_xe(moi_nv, moi_xe)
        if moi_phu is not None and moi_phu == moi_nv:
            # Đổi TÀI XẾ thành đúng người đang làm phụ xe — hai ô hoá ra một người mà mỗi ô kiểm
            # riêng thì không ai bắt được.
            raise DeliveryError("Tài xế và phụ xe không được là cùng một người")
        canh_bao = self.nhac_kip_dang_ban(
            employee_id=moi_nv, phu_xe_employee_id=moi_phu,
            bo_qua_trip_id=trip.id,
            bo_qua_luot_id=diem.luot_xe_id if diem is not None else None,
        )

        # Đổi TÀI XẾ thì báo người MỚI. Người cũ không báo ở đây — họ chưa cầm hàng (điều kiện
        # đầu hàm), nên với họ chuyến này coi như chưa từng bắt đầu.
        doi_nguoi = moi_nv != trip.employee_id
        trip.employee_id = moi_nv
        trip.phu_xe_employee_id = moi_phu
        trip.vehicle_id = moi_xe
        if ghi_chu_phan_cong is not None:
            trip.ghi_chu_phan_cong = ghi_chu_phan_cong
        if doi_nguoi:
            self.bao_tai_xe(trip, "Bạn được phân một chuyến giao mới.", viec="phan_chuyen")
        return {"trip": trip, "canh_bao": canh_bao}

    # --- Bước gửi kho (12/10/2026): hẹn giờ + dặn kho trên chính đề nghị xuất của chuyến ----------
    def _de_nghi_cua_cac_chuyen(self, trip_ids, *, actor, scope) -> list[tuple]:
        """[(chuyến, đề nghị xuất còn sống)] theo đúng thứ tự `trip_ids`; chuyến ngoài phạm vi ⇒ 403,
        chuyến chưa có đề nghị (giao thẳng, dữ liệu cũ) ⇒ bỏ qua."""
        ids = list(dict.fromkeys(int(i) for i in trip_ids))
        trips = self.deliveries.trips_theo_ids(ids)
        yc = self.deliveries.yeu_cau_kho_cua_nhieu_chuyen(ids, "XUAT")
        ra = []
        for i in ids:
            t = trips.get(i)
            if t is None:
                raise DeliveryNotFound("Không tìm thấy chuyến giao")
            self.chan_ngoai_pham_vi_trip(t, scope=scope, actor=actor)
            if yc.get(i) is not None:
                ra.append((t, yc[i]))
        return ra

    def _yeu_cau_da_lap_phieu(self, request_ids) -> set[int]:
        """Đề nghị kho đã có phiếu chưa huỷ — kho đã bắt tay soạn, không hẹn lại được nữa."""
        from ..models.stock_voucher import VOUCHER_CANCELLED, StockVoucher

        ids = [int(i) for i in request_ids]
        if not ids:
            return set()
        return {int(r) for (r,) in self.deliveries.db.query(StockVoucher.request_id).filter(
            StockVoucher.request_id.in_(ids), StockVoucher.trang_thai != VOUCHER_CANCELLED).all()}

    def de_nghi_kho(self, trip_ids, *, actor, scope=None) -> list[dict]:
        """Đề nghị xuất kho của các chuyến cho bước gửi kho: khách, đơn, hàng (khoá), giờ hẹn."""
        from ..models.customer import Customer
        from ..models.kho_hang import KhoHang
        from ..models.stock_request import REQ_CANCELLED

        cap = self._de_nghi_cua_cac_chuyen(trip_ids, actor=actor, scope=scope)
        da_lap = self._yeu_cau_da_lap_phieu([y.id for _t, y in cap])
        db = self.deliveries.db
        ra = []
        for t, y in cap:
            req = t.request
            order = self.orders.get_by_id(req.order_id) if req is not None and req.order_id else None
            kho = db.get(KhoHang, y.kho_id) if y.kho_id else None
            kh = db.get(Customer, req.customer_id) if req is not None and req.customer_id else None
            ra.append({
                "id": y.id, "ma": y.ma, "trip_id": t.id,
                "request_code": getattr(req, "code", None),
                "customer_name": getattr(kh, "name", None),
                "order_code": getattr(order, "order_no", None),
                "ngay_can_giao": getattr(req, "ngay_can_giao", None),
                "ngay_can": y.ngay_can, "can_luc": y.can_luc, "ghi_chu": y.ghi_chu,
                "kho_ten": getattr(kho, "ten", None),
                "sua_duoc": (y.id not in da_lap and y.trang_thai not in (REQ_DONE, REQ_CANCELLED)),
                "dong": list(y.lines or []),
            })
        return ra

    def hen_kho(self, *, ngay_can, gio_can, dong, actor, scope=None) -> list:
        """Ghi giờ hẹn kho (chung) + ghi chú cho kho (riêng từng đề nghị) lên đề nghị xuất của các
        chuyến. Kho đã lập phiếu cho đề nghị nào thì CHẶN cả lô — hẹn lại khi kho đang soạn là nói
        hai giờ cho một việc. Trả các đề nghị vừa ghi; người gọi commit rồi báo kho."""
        from ..models.stock_request import REQ_CANCELLED
        from .san_xuat.vat_tu_de_nghi import _can_luc_luu

        ghi_chu = {int(d["trip_id"]): (d.get("ghi_chu") or "").strip() or None for d in dong}
        cap = self._de_nghi_cua_cac_chuyen(list(ghi_chu), actor=actor, scope=scope)
        if not cap:
            raise DeliveryError("Các chuyến này chưa có đề nghị xuất kho nào.")
        da_lap = self._yeu_cau_da_lap_phieu([y.id for _t, y in cap])
        for _t, y in cap:
            if y.id in da_lap or y.trang_thai in (REQ_DONE, REQ_CANCELLED):
                raise DeliveryError(f"Kho đã lập phiếu cho {y.ma} — không hẹn lại được nữa.")
        can_luc = None
        if gio_can:
            h, m = (int(x) for x in gio_can.split(":"))
            can_luc = _can_luc_luu(datetime(ngay_can.year, ngay_can.month, ngay_can.day, h, m))
        for t, y in cap:
            y.ngay_can = ngay_can
            y.can_luc = can_luc
            y.ghi_chu = ghi_chu.get(t.id)
        self.deliveries.db.flush()
        return [y for _t, y in cap]

    def huy_ke_hoach(self, trip_id, *, ly_do, actor, scope=None, cua_phieu: bool = False) -> None:
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        if trip.trang_thai not in LAN_GIAO_SUA_DUOC:
            raise DeliveryError("Tài xế đã nhận hàng — không huỷ kế hoạch được nữa")
        if not (ly_do or "").strip():
            raise DeliveryError("Phải nhập lý do huỷ kế hoạch")
        if trip.phieu_giao_hang_id and not cua_phieu:
            self._chan_chuyen_cua_phieu(trip, "hủy")
        # Đề nghị xuất kho đã gửi thì huỷ theo — để sống là kho vẫn soạn và xuất hàng cho một
        # chuyến không còn. Kho đã lập phiếu (hàng đã soạn) thì kho phải tự huỷ phiếu trước.
        # Chuyến của phiếu: đề nghị chung do phiếu tự hủy.
        yc_kho = None if cua_phieu else self.yeu_cau_kho_cua_trip(trip.id)
        if yc_kho is not None:
            if self.kho_da_lap_phieu(trip.id):
                raise DeliveryError(
                    "Kho đã lập phiếu xuất cho chuyến này — báo kho huỷ phiếu trước rồi mới huỷ chuyến")
            self.stock_requests.cancel_by_kho(yc_kho, f"Chuyến giao đã huỷ: {ly_do.strip()}")
        self._doi_trang_thai(trip, LG_DA_HUY, actor=actor, ly_do=ly_do.strip())
        # Chuyến huỷ thì xe không ghé điểm đó ⇒ rút khỏi lượt; lượt không còn điểm nào thì xoá.
        diem = self.deliveries.diem_cua_trip(trip.id)
        if diem is not None:
            luot = self.deliveries.get_luot(diem.luot_xe_id)
            self.deliveries.xoa_diem(diem)
            if luot is not None:
                self.deliveries.db.refresh(luot)
                if not luot.diem:
                    self.deliveries.xoa_luot(luot)

    def _chan_chuyen_cua_phieu(self, trip, viec: str) -> None:
        ma = self.deliveries.ma_phieu_giao_hang(trip.phieu_giao_hang_id)
        raise DeliveryError(f"Lần giao này thuộc phiếu giao hàng {ma}, {viec} ở phiếu giao hàng.")

    def bat_dau_giao(self, trip_id, *, actor, scope=None, so_dong_ho_xuat_phat=None,
                     xac_nhan_km_lon=False):
        """Chuyến ĐẦU của một lượt xe phải kèm số đồng hồ lúc xuất phát (PRD khoán km §14) — chặng
        đầu tiên trừ từ số này. Các chuyến sau của cùng lượt không phải nhập lại."""
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        if trip.trang_thai != LG_DA_LAY_HANG:
            raise DeliveryError("Chưa lấy hàng thì chưa bắt đầu giao được")
        canh_bao: list[str] = []
        diem = self.deliveries.diem_cua_trip(trip.id)
        if diem is not None:
            luot = self.deliveries.get_luot(diem.luot_xe_id)
            if luot.so_dong_ho_xuat_phat is None:
                if so_dong_ho_xuat_phat is None:
                    raise DeliveryError(
                        f"Nhập số đồng hồ lúc xuất phát của lượt {luot.code} (xe đi khỏi kho).")
                so = int(so_dong_ho_xuat_phat)
                if so < 0:
                    raise DeliveryError("Số đồng hồ không được âm")
                self._chan_xuat_phat_bat_thuong(luot, so, xac_nhan_km_lon)
                canh_bao = self._canh_bao_xuat_phat(luot, so)
                luot.so_dong_ho_xuat_phat = so
        self._doi_trang_thai(trip, LG_DANG_GIAO, actor=actor)
        return {"trip": trip, "canh_bao": canh_bao}

    def _chuan_hoa_xe(self, vehicle_id):
        """Kiểm xe rồi trả id đã chuẩn hoá (None nếu bỏ trống).

        KHÔNG đòi `active`: xe vừa ngưng dùng vẫn phải ghi được kết quả cho chuyến nó đang chạy dở.
        Cờ `active` chỉ giấu xe khỏi ô chọn của chuyến MỚI.
        """
        if vehicle_id in (None, "", 0):
            return None
        vehicle_id = int(vehicle_id)
        if self.xe is None or self.xe.get(vehicle_id) is None:
            raise DeliveryNotFound("Không tìm thấy xe")
        return vehicle_id

    def _phai_khai_xe(self, employee_id) -> bool:
        """Chuyến của tài xế này có BẮT BUỘC khai xe không?

        Hai điều kiện, phải đủ cả hai:

        1. Danh mục Xe đã có xe còn dùng. ⭐ Luật TỰ BẬT theo dữ liệu, cố ý: đòi vô điều kiện thì
           ngày triển khai — lúc chưa ai kịp khai chiếc nào — không lên nổi một đơn giao hàng nào,
           tức chặn cả phân hệ vì một ô vừa mới sinh ra. Khai chiếc xe đầu tiên = bật luật.
        2. Tài xế thuộc khối Giao hàng (`_thuoc_khoi_giao_hang`). Ngoài khối đó thì chuyến không ra
           tiền khoán km (`_chup_don_gia_km` trả sớm), đòi xe là bắt khai một thứ không dùng vào
           việc gì.
        """
        if self.xe is None or not self.xe.co_xe_dang_dung():
            return False
        return self._thuoc_khoi_giao_hang(employee_id)

    def _thuoc_khoi_giao_hang(self, employee_id) -> bool:
        """Người này có thuộc khối Giao hàng không — MỘT câu hỏi, MỘT hàm (chủ chốt 14/09/2026).

        Hỏi thẳng `DepartmentRepository.dept_ids_giao_hang()` — CÙNG hàm với ô chọn tài xế và tab
        Nhân viên giao hàng. Trước đó chỗ này đọc cờ riêng của phòng còn ô chọn đi kế thừa theo
        cây: tài xế ở tổ con được phân chuyến bình thường mà không có tiền khoán km, không ai báo.
        """
        if self.departments is None:
            return False
        nv = self.employees.get_by_id(employee_id)
        dept_id = getattr(nv, "department_id", None) if nv is not None else None
        return bool(dept_id) and dept_id in self.departments.dept_ids_giao_hang()

    def _doi_xe(self, employee_id, vehicle_id) -> None:
        """Chặn nếu chuyến thuộc diện khoán km mà không nói nó chạy xe nào.

        Gọi ở CẢ BA cửa (chủ chốt 12/09/2026): **lên đơn giao hàng**, **đổi kế hoạch** (API
        `PUT /plans/{id}`) và **ghi kết quả**. Ban đầu
        chỉ chặn lúc ghi kết quả với lý do "đổi xe phút chót là chuyện thường" — nhưng như thế thì
        người phân chuyến bỏ trống được, và cái giá phải trả dồn hết sang người đóng chuyến, lúc
        đó mới biết chuyến nào thiếu. Chủ chốt: bắt buộc ngay từ lúc lên đơn. Đổi xe vẫn làm được
        bình thường qua *Đổi kế hoạch* và qua chính ô Xe ở màn ghi kết quả.

        Có xe rồi thì xe đó phải RA ĐƯỢC GIÁ (14/09/2026): chưa gán mức, hoặc mức chưa khai bậc
        nào, là chặn. Để lọt thì chuyến đóng xong âm thầm ăn đơn giá phẳng `departments.don_gia_km`
        — đúng cái lỗ "xe không mức ăn 3.600đ/km mà không màn nào hiện" vừa bịt ở danh mục Xe.
        Chỉ kiểm cho tài xế THUỘC khối Giao hàng: ngoài khối thì chuyến không ra tiền khoán km, mức
        của xe không dùng vào việc gì.
        """
        if vehicle_id is None:
            if self._phai_khai_xe(employee_id):
                raise DeliveryError(
                    "Phải chọn xe cho chuyến này (đơn giá khoán km tra theo mức của xe).")
            return
        if self.xe is None or not self._thuoc_khoi_giao_hang(employee_id):
            return
        x = self.xe.get(vehicle_id)
        if x is None:
            return   # `_chuan_hoa_xe` đã chặn xe không tồn tại
        muc = (self.muc_km.get(x.muc_khoan_km_id)
               if self.muc_km is not None and x.muc_khoan_km_id else None)
        if muc is None:
            raise DeliveryError(
                f"Xe {x.ma} chưa gán mức khoán km — gán mức cho xe ở danh mục Xe giao hàng trước.")
        if not self.muc_km.bac_cua(muc.id):
            raise DeliveryError(
                f"Mức “{muc.ten}” của xe {x.ma} chưa có bảng giá — khai bậc km ở "
                "Cấu hình lương › Khoán km giao hàng trước.")

    def ghi_ket_qua(self, trip_id, *, ket_qua, km, actor, scope=None,
                    thoi_gian_ket_thuc=None, nguoi_nhan_thuc_te=None, ly_do_that_bai=None,
                    huong_xu_ly=None, ghi_chu=None, so_thuc_nhan=None,
                    xac_nhan_km_lon=False, vehicle_id=None, so_dong_ho=None) -> dict:
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        if trip.trang_thai != LG_DANG_GIAO:
            raise DeliveryError("Chỉ ghi kết quả cho chuyến đang giao")
        # `hen_lai` đã gỡ khỏi danh sách hợp lệ (22/08/2026) — khai nó ⇒ báo lỗi, không âm thầm bỏ.
        if ket_qua not in (LG_THANH_CONG, LG_GIAO_THIEU, LG_THAT_BAI):
            raise DeliveryError("Kết quả không hợp lệ")

        canh_bao: list[str] = []
        # LƯỢT XE (PRD khoán km §14): chuyến trong lượt KHÔNG gõ km — tài xế ghi số đồng hồ lúc TỚI
        # khách, máy trừ ra km chặng. Chuyến ngoài lượt giữ nguyên đường cũ (một ô km).
        diem = self.deliveries.diem_cua_trip(trip.id)
        luot = self.deliveries.get_luot(diem.luot_xe_id) if diem is not None else None
        if luot is not None:
            if luot.so_dong_ho_xuat_phat is None:
                raise DeliveryError(
                    f"Lượt {luot.code} chưa có số đồng hồ lúc xuất phát — bấm Bắt đầu giao để nhập.")
            if so_dong_ho is None:
                raise DeliveryError("Phải nhập số đồng hồ lúc tới khách")
            so = int(so_dong_ho)
            if so < int(luot.so_dong_ho_xuat_phat):
                raise DeliveryError(
                    f"Số đồng hồ {so} nhỏ hơn số lúc xuất phát ({luot.so_dong_ho_xuat_phat}).")
            # Thấp nhất là số của ĐIỂM LIỀN TRƯỚC trên lộ trình (chủ chốt 13/10/2026). Lộ trình xếp
            # điểm đã có số theo số tăng dần, điểm chưa có số xếp sau ⇒ điểm liền trước có số chính
            # là số lớn nhất đã ghi của các điểm khác. Hệ quả đã chấp nhận: quên ghi một điểm rồi ghi
            # điểm sau thì điểm bị quên không ghi số thấp hơn được nữa.
            truoc = max((int(d.so_dong_ho) for d in luot.diem
                         if d.id != diem.id and d.so_dong_ho is not None), default=None)
            if truoc is not None and so < truoc:
                raise DeliveryError(
                    f"Số đồng hồ {so} thấp hơn số ở điểm trước ({truoc}) — đồng hồ không chạy lùi.")
            if vehicle_id is not None and int(vehicle_id) != luot.vehicle_id:
                raise DeliveryError(
                    f"Chuyến thuộc lượt {luot.code} — xe của lượt, không đổi riêng một chuyến.")
            vehicle_id = None
            km = None
        else:
            if km is None:
                raise DeliveryError("Phải nhập số km thực tế")
            km = int(km)
            if km < 0:
                raise DeliveryError("Số km không được âm")
            if km > KM_CANH_BAO and not xac_nhan_km_lon:
                # KHÔNG chặn — chỉ bắt xác nhận lại. Lỗi hay gặp là gõ nhầm 180 thành 1800.
                raise DeliveryError(
                    f"Số km {km} lớn bất thường (> {KM_CANH_BAO}). Xác nhận lại nếu đúng."
                )

        req = self.deliveries.get_request(trip.request_id)
        if req is None:
            raise DeliveryNotFound("Không tìm thấy yêu cầu giao hàng")

        if ket_qua in (LG_THANH_CONG, LG_GIAO_THIEU):
            if not (nguoi_nhan_thuc_te or "").strip():
                raise DeliveryError("Phải nhập người nhận hàng")
            self._ghi_dong_thuc_nhan(trip, req, ket_qua=ket_qua, so_thuc_nhan=so_thuc_nhan)
        else:
            if not (ly_do_that_bai or "").strip():
                raise DeliveryError("Phải nhập lý do thất bại")
            if huong_xu_ly not in HUONG_XU_LY:
                raise DeliveryError("Phải chọn hướng xử lý hàng: trả về hoặc chờ giao lại")
            trip.ly_do_that_bai = ly_do_that_bai.strip()
            trip.huong_xu_ly = huong_xu_ly

        if vehicle_id is not None:
            trip.vehicle_id = self._chuan_hoa_xe(vehicle_id)
        self._doi_xe(trip.employee_id, trip.vehicle_id)
        if luot is not None:
            diem.so_dong_ho = int(so_dong_ho)
            # Số mới có thể chen GIỮA hai số cũ (ghi muộn một điểm) ⇒ tính lại cả lượt, không riêng
            # chặng này.
            self._tinh_lai_luot(luot)
        else:
            trip.km = km
            self._chup_don_gia_km(trip)
        trip.thoi_gian_ket_thuc = thoi_gian_ket_thuc or _utcnow()
        trip.nguoi_nhan_thuc_te = nguoi_nhan_thuc_te
        trip.ghi_chu_ket_qua = ghi_chu
        self._doi_trang_thai(trip, ket_qua, actor=actor, ly_do=ly_do_that_bai, ghi_chu=ghi_chu)
        if ket_qua in (LG_THANH_CONG, LG_GIAO_THIEU):
            self._bao_luot_khach_nhan(trip, req, actor=actor)

        # ⚠️ CHỈ ca THẤT BẠI mới đổi trạng thái sang "đang trả hàng". Ca GIAO THIẾU cũng phải trả
        # phần thừa về kho, nhưng KHÔNG được đổi trạng thái: `giao_thieu` là KẾT CỤC, mà mọi phép
        # cộng "đã giao" chỉ đếm chuyến ở `thanh_cong`/`giao_thieu`. Đẩy nó sang `dang_tra_hang`
        # là phần khách ĐÃ NHẬN biến mất khỏi sổ — thử rồi, test #08b đỏ ngay với `da_giao = 0`.
        # Ca giao thiếu nhận lại hàng thẳng từ trạng thái `giao_thieu` (xem `kho_nhan_lai_hang`).
        if ket_qua == LG_THAT_BAI and huong_xu_ly == XU_LY_TRA_VE:
            self._doi_trang_thai(trip, LG_DANG_TRA_HANG, actor=actor)
        # Hàng không tới tay khách ⇒ máy TỰ lập yêu cầu NHẬP trả về ngay (19/09/2026). Người xác
        # nhận "kho đã nhận lại" là THỦ KHO — bằng phiếu nhập ghi sổ trên màn Kho
        # (`sau_ghi_so_tra_hang`), không còn là tài xế tự bấm hộ kho.
        if ket_qua in (LG_THAT_BAI, LG_GIAO_THIEU):
            self._lap_yeu_cau_tra_hang(trip, actor=actor)
        return {"trip": trip, "canh_bao": canh_bao}

    def _bao_luot_khach_nhan(self, trip, req, *, actor) -> None:
        """Lượt vừa thành "khách đã nhận" ⇒ chấm mục Hóa đơn bán (hàng chờ "đã giao chưa ghi")."""
        from .hoa_don_ban.hang_cho import bao_luot_khach_nhan

        bao_luot_khach_nhan(self.deliveries.db, actor_id=getattr(actor, "id", None),
                            order_id=getattr(req, "order_id", None), ma=getattr(req, "code", None))

    def _lap_yeu_cau_tra_hang(self, trip, *, actor):
        """Yêu cầu NHẬP trả hàng về Kho thành phẩm (12/10/2026 — thành phẩm chỉ nằm ở kho đó, xem
        `kho_thanh_pham`). Không có gì để trả (chưa xuất / khách nhận đủ phần đã xuất) thì chuyến
        thất bại đi thẳng tới "đã trả hàng"."""
        from .kho_thanh_pham import id_kho_thanh_pham

        if self.stock_requests is None or self.yeu_cau_tra_hang_cua_trip(trip.id) is not None:
            return None
        # Dòng thực nhận vừa ghi cùng nhịp (`_ghi_dong_thuc_nhan`) chưa có trong `trip.lines` đã
        # nạp — không nạp lại là giao thiếu 80/100 mà trả về kho cả 100.
        self.deliveries.db.flush()
        self.deliveries.db.expire(trip, ["lines"])
        lines = self.hang_tra_ve(trip)
        if not lines:
            if trip.trang_thai == LG_DANG_TRA_HANG:
                self._doi_trang_thai(trip, LG_DA_TRA_HANG, actor=actor)
            return None
        return self.stock_requests.create(
            user=actor,
            loai="NHAP",
            lines=lines,
            kho_id=id_kho_thanh_pham(self.deliveries.db),
            ghi_chu=f"Trả hàng về — chuyến giao {trip.id}",
            delivery_trip_id=trip.id,
        )

    def sau_ghi_so_tra_hang(self, stock_request, *, actor) -> bool:
        """Kho ghi sổ phiếu nhập trả hàng xong (yêu cầu `done`) ⇒ chuyến thất bại sang "đã trả
        hàng". Giao thiếu giữ nguyên `giao_thieu` (kết cục, căn cứ cộng "đã giao"); dấu "kho đã nhận
        lại" của nó là yêu cầu nhập `done`. Trả True nếu có đổi gì."""
        if (getattr(stock_request, "loai", None) != "NHAP"
                or not getattr(stock_request, "delivery_trip_id", None)
                or stock_request.trang_thai != REQ_DONE):
            return False
        trip = self.deliveries.get_trip(int(stock_request.delivery_trip_id))
        if trip is None or trip.trang_thai != LG_DANG_TRA_HANG:
            return False
        self._doi_trang_thai(trip, LG_DA_TRA_HANG, actor=actor,
                             ghi_chu=f"Kho nhận lại hàng — {stock_request.ma}")
        return True

    def _ghi_dong_thuc_nhan(self, trip, req, *, ket_qua, so_thuc_nhan) -> None:
        """ĐIỀN LUÔN LUÔN — thành công thì bằng đúng số còn phải giao của yêu cầu.

        Một luật, không rẽ nhánh (PRD §13). Chỉ điền khi giao thiếu là tạo hai đường tính
        "đã giao bao nhiêu", mà hai đường thì sớm muộn lệch.
        """
        da_giao = self.deliveries.da_giao_cua_yeu_cau(req.id)
        con: dict[int, int] = {}
        for ln in req.lines:
            thieu = int(ln.qty) - int(da_giao.get(ln.order_line_id, 0))
            if thieu > 0:
                con[ln.order_line_id] = thieu

        if ket_qua == LG_THANH_CONG:
            nhan = dict(con)
        else:
            if not so_thuc_nhan:
                raise DeliveryError("Giao thiếu thì phải nhập số thực nhận từng dòng")
            nhan = {}
            # Cụm bán: khách nhận 480 cuốn nghĩa là nhận 480 ruột VÀ 480 bìa — gõ ở một dòng, ghi
            # cho mọi dòng của cụm.
            order = self.orders.get_by_id(req.order_id)
            cum_theo_dong = (
                {ln.id: c for c in cum_ban(order) for ln in c.dong} if order is not None else {}
            )
            for m in so_thuc_nhan:
                lid, qty = int(m["order_line_id"]), int(m["qty"])
                if lid not in con:
                    raise DeliveryError("Dòng hàng không nằm trong phần còn phải giao")
                if qty < 0:
                    raise DeliveryError("Số thực nhận không được âm")
                cum = cum_theo_dong.get(lid)
                cung_cum = [od.id for od in cum.dong if od.id in con] if cum else [lid]
                for dich in cung_cum:
                    if qty > con[dich]:
                        raise DeliveryError(
                            f"Số thực nhận {qty} vượt phần còn phải giao {con[dich]}"
                        )
                    if dich in nhan and nhan[dich] != qty:
                        raise DeliveryError(
                            f"Các phần của «{cum.ten}» nhận cùng nhau — số thực nhận phải bằng nhau"
                        )
                    nhan[dich] = qty
            if sum(nhan.values()) >= sum(con.values()):
                raise DeliveryError("Nhận đủ rồi thì chọn Giao thành công, không phải Giao thiếu")

        for lid, qty in nhan.items():
            self.deliveries.add_trip_line(trip.id, lid, qty)

    def hang_tra_ve(self, trip) -> list[dict]:
        """Phần hàng KHÔNG tới tay khách của chuyến — dòng cho phiếu NHẬP trả về kho.

        = số đã xuất cho chuyến TRỪ số khách thực nhận. Thất bại thì trả toàn bộ; giao thiếu thì
        chỉ trả phần thừa. Trả nguyên cả lô cho ca giao thiếu là thổi phồng tồn kho.

        Đơn vị KHÔNG phải quy đổi: yêu cầu xuất vốn dựng từ `hang_can_xuat` theo đúng `ln.dvt` của
        dòng yêu cầu giao, nên số xuất và số nhận cùng một thang.
        """
        req = self.deliveries.get_request(trip.request_id)
        if req is None:
            raise DeliveryNotFound("Không tìm thấy yêu cầu giao hàng")
        yc_xuat = self.yeu_cau_kho_cua_trip(trip.id)
        if yc_xuat is None:
            return []                       # chưa từng xuất kho ⇒ không có gì để trả

        # Số THẬT SỰ rời kho cho chuyến, theo mặt hàng. Phải đi qua `muc_tieu_hieu_luc` chứ KHÔNG
        # cộng thẳng `sl_duyet`: mệnh đề cũ ("tạo là duyệt luôn nên `sl_duyet` là số thật") hết đúng
        # từ khi có `stock_voucher_service.dieu_chinh_xuat` — kho hạ số xuống thì số chốt nằm ở
        # `sl_chot_thuc_xuat`, `sl_duyet` giữ nguyên con số ban đầu. Lấy `sl_duyet` là trả về kho
        # phần chưa bao giờ rời kho: xuất 500 → điều chỉnh 460 → khách nhận 440 ra 60 thay vì 20,
        # tức tồn phình 40 đơn vị ma kèm lô giá vốn dựng theo số đó.
        da_xuat: dict[tuple[str, int], float] = {}
        gia: dict[tuple[str, int], int] = {}
        for rl in yc_xuat.lines:
            khoa = (rl.hang_loai, rl.hang_id)
            da_xuat[khoa] = da_xuat.get(khoa, 0.0) + StockRequestService.muc_tieu_hieu_luc(rl)

        # Số khách THỰC NHẬN của chính chuyến này, quy về mặt hàng qua dòng yêu cầu giao.
        hang_cua_dong = {ln.order_line_id: (ln.hang_loai, ln.hang_id) for ln in req.lines}
        da_nhan: dict[tuple[str, int], float] = {}
        for tl in (trip.lines or []):          # quan hệ sẵn có trên model, không cần query riêng
            khoa = hang_cua_dong.get(tl.order_line_id)
            if khoa is None or khoa[0] is None:
                continue
            da_nhan[khoa] = da_nhan.get(khoa, 0.0) + float(tl.qty_giao or 0)

        # Giá vốn để dựng lại lô: lấy từ chính lô đã xuất, bình quân theo số lượng. Để 0 là đẻ ra
        # lô giá 0 — tồn còn đúng số nhưng giá trị kho tụt, kế toán không lần ra vì sao.
        gia = self._gia_von_da_xuat(yc_xuat)
        lo_xuat = self._lo_da_xuat(yc_xuat)

        ra: list[dict] = []
        for khoa, xuat in da_xuat.items():
            tra = xuat - float(da_nhan.get(khoa, 0.0))
            if tra <= 1e-9:
                continue
            dvt = next((rl.dvt for rl in yc_xuat.lines
                        if (rl.hang_loai, rl.hang_id) == khoa), None)
            # TÁCH THEO LÔ GỐC (mg 0401, 12/10/2026): hàng trả về là hàng của lô xuất SAU CÙNG trước
            # (xe bốc lô đó lên cuối). Dòng nhớ lô gốc ⇒ lô trả về thuộc họ lô gốc: nhận giá gốc kế
            # toán gõ sau (lô gốc còn 0 đ thì trước đây lô trả về kẹt 0 đ mãi) và vẫn thuộc đơn / khách.
            theo_goc: dict[int, list[float]] = {}     # lô gốc → [số lượng (ĐVT dòng), tiền]
            con = tra
            for goc_id, sl, gia_dv in reversed(lo_xuat.get(khoa, [])):
                if con <= 1e-9:
                    break
                lay = min(con, sl)
                o = theo_goc.setdefault(goc_id, [0.0, 0.0])
                o[0] += lay
                o[1] += lay * gia_dv
                con -= lay
            for goc_id, (sl, tien) in theo_goc.items():
                ra.append({"hang_loai": khoa[0], "hang_id": khoa[1], "dvt": dvt, "sl_de_nghi": sl,
                           "don_gia": int(round(tien / sl)) if sl else 0, "lo_goc_id": goc_id})
            if con > 1e-9:                            # không lần được lô (dữ liệu cũ) ⇒ như trước
                ra.append({"hang_loai": khoa[0], "hang_id": khoa[1], "dvt": dvt,
                           "sl_de_nghi": con, "don_gia": int(gia.get(khoa, 0))})
        return ra

    def _lo_da_xuat(self, yc_xuat) -> dict[tuple[str, int], list[tuple[int, float, float]]]:
        """{(hang_loai, hang_id): [(lô gốc, số lượng theo ĐVT dòng, giá vốn một ĐVT dòng)]} theo thứ
        tự ghi sổ — các lô mà phiếu xuất của yêu cầu đã ăn."""
        if self.stock_vouchers is None:
            return {}
        from ..repositories.stock_lot_repo import goc_cua

        ra: dict[tuple[str, int], list[tuple[int, float, float]]] = {}
        rows, _ = self.stock_vouchers.vouchers.list(request_id=yc_xuat.id, size=200)
        for v in sorted(rows, key=lambda x: x.id):
            if v.trang_thai != "posted":
                continue
            for ln in sorted(getattr(v, "lines", []) or [], key=lambda x: x.id):
                lot = self.stock_vouchers.lots.get(ln.lot_id) if ln.lot_id else None
                sl = float(ln.so_luong or 0)
                if lot is None or sl <= 0:
                    continue
                # Giá lô theo ĐƠN VỊ GỐC ⇒ quy về ĐVT dòng bằng chính tỉ lệ của dòng phiếu.
                gia_dv = float(lot.don_gia_nhap or 0) * float(ln.sl_goc or sl) / sl
                ra.setdefault((ln.hang_loai, ln.hang_id), []).append((goc_cua(lot), sl, gia_dv))
        return ra

    def _gia_von_da_xuat(self, yc_xuat) -> dict[tuple[str, int], int]:
        """{(hang_loai, hang_id): đơn giá bình quân} lấy từ các LÔ mà phiếu xuất đã ăn."""
        if self.stock_vouchers is None:
            return {}
        tong_tien: dict[tuple[str, int], float] = {}
        tong_sl: dict[tuple[str, int], float] = {}
        # `list()` trả CẶP (rows, total) — lặp thẳng lên nó là lặp qua cả con số tổng.
        rows, _ = self.stock_vouchers.vouchers.list(request_id=yc_xuat.id, size=200)
        for v in rows:
            if v.trang_thai == "cancelled":
                continue
            for ln in getattr(v, "lines", []) or []:
                if not ln.lot_id:
                    continue
                lot = self.stock_vouchers.lots.get(ln.lot_id)
                if lot is None:
                    continue
                khoa = (ln.hang_loai, ln.hang_id)
                sl = float(ln.sl_goc or 0)
                tong_tien[khoa] = tong_tien.get(khoa, 0.0) + sl * float(lot.don_gia_nhap or 0)
                tong_sl[khoa] = tong_sl.get(khoa, 0.0) + sl
        return {k: int(round(tong_tien[k] / tong_sl[k])) for k in tong_sl if tong_sl[k] > 0}

    def kho_nhan_lai_hang(self, trip_id, *, actor, scope=None):
        """Thủ kho xác nhận đã nhận lại hàng ⇒ LẬP PHIẾU NHẬP rồi mới đổi trạng thái.

        ⚠️ THỨ TỰ QUAN TRỌNG (PRD một-yêu-cầu-một-chuyến §3). Trước 22/08/2026 hàm này chỉ đổi
        nhãn, KHÔNG lập phiếu — hàng chở về mà sổ kho vẫn ghi là đã xuất. Lỗi đó chưa lộ vì đường
        "chờ giao lại" giữ hàng trên xe rồi giao tiếp, không xuất lần hai; bỏ đường đó đi thì mỗi
        lần giao lại trừ kho thêm một lần nữa.

        Đổi nhãn TRƯỚC rồi lập phiếu sau là mở cửa cho trạng thái nói một đằng, sổ kho một nẻo.
        """
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        # HAI ngả vào bước này:
        #   · `dang_tra_hang` — chuyến thất bại, xe chở toàn bộ về;
        #   · `giao_thieu`    — khách nhận một phần, phần thừa về kho. Trạng thái GIỮ NGUYÊN
        #     `giao_thieu` (nó là kết cục, và là căn cứ cộng "đã giao"), nên ngả này không có
        #     cổng trạng thái nào chặn bấm lần hai — phải chặn bằng phiếu đã lập.
        if trip.phieu_giao_hang_id:
            self._chan_chuyen_cua_phieu(trip, "trả hàng")
        if trip.trang_thai not in (LG_DANG_TRA_HANG, LG_GIAO_THIEU):
            raise DeliveryError("Chuyến này không có hàng nào phải trả về kho")

        da_co = self.yeu_cau_tra_hang_cua_trip(trip.id)
        if da_co is not None:
            raise DeliveryError(
                f"Đã có yêu cầu nhập trả hàng {da_co.ma} — thủ kho nhận lại bằng phiếu nhập bên Kho.")

        # Đường CŨ: chỉ còn cho chuyến ghi kết quả trước 19/09/2026 (chưa tự lập yêu cầu nhập).
        # Chuyến sang "đã trả hàng" khi THỦ KHO ghi sổ phiếu nhập (`sau_ghi_so_tra_hang`).
        self._lap_yeu_cau_tra_hang(trip, actor=actor)
        return trip

    # =====================================================================================
    # File minh chứng của chuyến (ảnh / PDF)
    # =====================================================================================
    #: Cùng hạn mức với đính kèm chứng từ kế toán — một luật cho cả hệ, đừng đẻ ngưỡng thứ hai.
    DINH_KEM_TOI_DA_BYTE = 10 * 1024 * 1024
    DINH_KEM_TOI_DA_FILE = 20
    DINH_KEM_THU_MUC = "giao-hang"

    def dinh_kem_cua_trip(self, trip_id: int, *, actor=None, scope=None) -> list:
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        if actor is not None:
            self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        return self.deliveries.dinh_kem_cua_trip(trip_id)

    def dinh_kem_them(self, trip_id: int, *, actor, file_name, content_type, data, scope=None):
        """Đính ảnh/PDF làm MINH CHỨNG cho chuyến.

        Cho đính ở BẤT KỲ lúc nào trong đời chuyến, cố ý: trước khi đi là hoá đơn tài xế cầm theo,
        giao xong là tờ khách đã ký. Chặn theo trạng thái ở đây là bắt người ta đoán đúng thời
        điểm mới tải được.
        """
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)

        ct = (content_type or "").lower()
        if not (ct.startswith("image/") or ct == "application/pdf"):
            raise DeliveryError("Chỉ nhận ảnh (image/*) hoặc PDF.")
        if not data:
            raise DeliveryError("Tệp rỗng.")
        if len(data) > self.DINH_KEM_TOI_DA_BYTE:
            raise DeliveryError("Tệp vượt quá 10 MB.")
        if len(self.deliveries.dinh_kem_cua_trip(trip_id)) >= self.DINH_KEM_TOI_DA_FILE:
            raise DeliveryError(f"Mỗi chuyến tối đa {self.DINH_KEM_TOI_DA_FILE} file đính kèm.")

        from ..storage import get_storage, make_key, url_from_key

        key, ten_sach = make_key(self.DINH_KEM_THU_MUC, trip.id, file_name)
        get_storage().save(key, data, content_type)
        return self.deliveries.them_dinh_kem(
            trip_id=trip.id, file_name=ten_sach, file_url=url_from_key(key),
            file_type=content_type, uploaded_by=getattr(actor, "id", None),
        )

    def dinh_kem_xoa(self, trip_id: int, attachment_id: int, *, actor, scope=None) -> None:
        """Xoá file đính kèm. CHO xoá kể cả khi chuyến đã có kết quả — tài xế chụp mờ, chụp nhầm
        là chuyện thường, khoá lại là buộc họ để rác trong hồ sơ. Ai xoá lúc nào nằm ở nhật ký."""
        trip = self.deliveries.get_trip(trip_id)
        if trip is None:
            raise DeliveryNotFound("Không tìm thấy chuyến giao")
        self.chan_ngoai_pham_vi_trip(trip, scope=scope, actor=actor)
        row = self.deliveries.get_dinh_kem(attachment_id)
        if row is None or row.trip_id != trip.id:
            raise DeliveryNotFound("Không tìm thấy file đính kèm của chuyến này")

        from ..storage import get_storage, key_from_url

        key = key_from_url(row.file_url)
        if key:
            try:
                get_storage().delete(key)
            except Exception:
                # Xoá được dòng là đủ để người dùng thấy đúng; bytes mồ côi không làm sai số liệu.
                pass
        self.deliveries.xoa_dinh_kem(row)

    # =====================================================================================
    # Nội bộ
    # =====================================================================================
    def _doi_trang_thai(self, trip, den, *, actor, ghi_chu=None, ly_do=None) -> None:
        truoc = trip.trang_thai
        trip.trang_thai = den
        self.deliveries.ghi_lich_su(
            trip_id=trip.id, tu_trang_thai=truoc, den_trang_thai=den,
            nguoi_thao_tac_id=getattr(actor, "id", None), ghi_chu=ghi_chu, ly_do=ly_do,
        )

    # =====================================================================================
    # Tab Nhân viên giao hàng
    # =====================================================================================
    def trang_thai_nhan_vien(self, employee_id: int, *, ngay: date | None = None) -> str:
        """Rảnh / có lịch / đang giao / đang trả hàng / nghỉ — TÍNH, không cho nhập tay.

        "Nghỉ" đọc từ đơn `nghi_phep` ĐÃ DUYỆT, không đẻ ô khai tay thứ hai (PRD §6).

        Tính theo cả vai PHỤ XE (12/10/2026) — người ngồi ghế phụ cũng đang bận. "Có lịch" = còn
        ôm chuyến chưa chạy (đã lên đơn, chờ kho xuất, đã lấy hàng) — chuyến không còn giờ (mg 0400).
        """
        ngay = ngay or date.today()
        if self._dang_nghi(employee_id, ngay):
            return "nghi"
        return _trang_thai_theo_chuyen(self.deliveries.chuyen_cua_kip(employee_id))

    def tinh_hinh_nhan_vien(self, employee_ids: list[int], *, ngay: date,
                            moc_thang: date) -> dict[int, dict]:
        """Tab Nhân viên giao hàng cho CẢ danh sách: `{employee_id: {trang_thai, dang, ke_tiep,
        ngay, thang}}` — cùng luật `trang_thai_nhan_vien` / `thong_ke_ngay` / `thong_ke_thang`,
        nhưng chuyến và chặng về kho nạp MỘT lần cho mọi người (26/10/2026: gọi từng người là
        ~20 câu SQL mỗi người)."""
        # Chỉ chuyến đang chạy + chuyến/lượt về kho quanh khung ngày ∪ tháng: trạng thái chỉ nhìn
        # chuyến đang chạy, thống kê chỉ đếm cái kết thúc trong khung. Nới mỗi đầu 2 ngày cho mốc
        # lưu UTC lệch múi giờ; lọc CHÍNH XÁC vẫn ở `_thong_ke_chuyen` như cũ.
        dau_thang = moc_thang.replace(day=1)
        sau_thang = (dau_thang + timedelta(days=32)).replace(day=1)
        tu = datetime.combine(min(ngay, dau_thang) - timedelta(days=2), time.min, tzinfo=timezone.utc)
        den = datetime.combine(max(ngay + timedelta(days=1), sau_thang) + timedelta(days=2), time.min,
                               tzinfo=timezone.utc)
        chuyen = self.deliveries.chuyen_cua_nhieu_kip(employee_ids, ket_thuc_tu=tu, ket_thuc_den=den)
        ve_kho = self.deliveries.ve_kho_cua_nhieu_tai_xe(employee_ids, tu=tu, den=den)
        ra: dict[int, dict] = {}
        for eid in employee_ids:
            trips = chuyen.get(eid, [])
            dang = next((t for t in trips if t.trang_thai in LAN_GIAO_DANG_CHAY), None)
            ke_tiep = next(
                (t for t in sorted(trips, key=lambda x: x.created_at)
                 if t.trang_thai in LAN_GIAO_DANG_CHAY and (dang is None or t.id != dang.id)),
                None,
            )
            vk = ve_kho.get(eid, [])
            ra[eid] = {
                "trang_thai": "nghi" if self._dang_nghi(eid, ngay) else _trang_thai_theo_chuyen(trips),
                "dang": dang,
                "ke_tiep": ke_tiep,
                # Mốc lưu UTC ⇒ quy về ngày VN rồi mới so: so thẳng thì chuyến kết thúc 0h–7h sáng
                # bị đếm sang hôm trước, ngày 1 thì sang tháng trước.
                "ngay": _thong_ke_chuyen(trips, vk, lambda luc: ngay_vn(luc) == ngay),
                "thang": _thong_ke_chuyen(
                    trips, vk,
                    lambda luc: (ngay_vn(luc).year, ngay_vn(luc).month) == (moc_thang.year, moc_thang.month)),
            }
        return ra

    def _dang_nghi(self, employee_id: int, ngay: date) -> bool:
        kiem = getattr(self.employees, "dang_nghi_phep", None)
        if kiem is None:
            # Chưa nối được nguồn nghỉ ⇒ trả False chứ KHÔNG bịa. Số giả tệ hơn khoảng trống.
            return False
        try:
            return bool(kiem(employee_id, ngay))
        except Exception:
            return False

    def thong_ke_ngay(self, employee_id: int, *, ngay: date | None = None) -> dict:
        """Số chuyến hoàn thành + tổng km trong ngày (tab Nhân viên giao hàng)."""
        ngay = ngay or date.today()
        return _thong_ke_chuyen(
            self.deliveries.list_trips(employee_ids=[employee_id]),
            self.deliveries.ve_kho_cua_tai_xe(employee_id),
            lambda luc: luc.date() == ngay,
        )


def _trang_thai_theo_chuyen(trips) -> str:
    """Rảnh / có lịch / đang giao / đang trả hàng từ các chuyến người này có mặt (cả hai vai)."""
    for t in trips:
        if t.trang_thai == LG_DANG_GIAO:
            return "dang_giao"
    for t in trips:
        if t.trang_thai == LG_DANG_TRA_HANG:
            return "dang_tra_hang"
    for t in trips:
        if t.trang_thai in (LG_DA_LEN_KE_HOACH, LG_DANG_CHUAN_BI, LG_DA_LAY_HANG):
            return "co_lich"
    return "ranh"


def _thong_ke_chuyen(trips, ve_kho, trong_khung) -> dict:
    """Số chuyến hoàn thành + tổng km của các chuyến KẾT THÚC trong khung (`trong_khung(luc)`),
    cộng chặng về kho của lượt xe trong khung. Chung cho thống kê ngày lẫn tháng."""
    xong, tong_km = 0, 0
    for t in trips:
        # Chuyến "nhà gia công giao thẳng" chỉ đứng tên người nhận phiếu — người đó không chạy xe.
        if t.tgc_phieu_nhan_id:
            continue
        if t.thoi_gian_ket_thuc is None or not trong_khung(t.thoi_gian_ket_thuc):
            continue
        if t.trang_thai in LAN_GIAO_CO_HANG_DEN_TAY:
            xong += 1
        tong_km += int(t.km or 0)
    # Chặng về kho của lượt xe (PRD khoán km §14) không nằm trong km chuyến nào.
    tong_km += sum(km for luc, km in ve_kho if trong_khung(luc))
    return {"so_chuyen_xong": xong, "tong_km": tong_km}
