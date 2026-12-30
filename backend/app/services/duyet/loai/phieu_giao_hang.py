"""Loại "Phiếu giao hàng". Trạng thái duyệt của phiếu CHỈ đổi trong `khi_*` ở đây; không hàm nào commit.

`PhieuGiaoHangService` nhập muộn trong hàm vì chính nó gọi bộ máy duyệt.
"""
from __future__ import annotations

from decimal import Decimal

from .... import phan_he as cong_tac
from ....db import SessionLocal
from ....models.customer import Customer
from ....models.phieu_giao_hang import (
    PGH_BI_TRA_LAI,
    PGH_CHO_DUYET,
    PGH_NHAP,
    PhieuGiaoHang,
)
from ....models.stock_request import StockRequest
from ....models.user import User
from ....repositories import don_nhan_su_repo as repo_lo
from ....repositories import duyet_mua_ban_repo as repo
from ....repositories.loc_danh_sach import hom_nay_vn
from ....repositories.phieu_giao_hang_doc_repo import LocPhieu, PhieuGiaoHangDocRepository
from ....repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from ....repositories.rbac_repo import RoleRepository
from ...rbac_service import AuthorizationService
from ...thanh_pham_khai_bao import cum_ban
from ...thong_bao_man import sau_commit
from ..dang_ky import BanGhiDuyet, CotDong, LoaiDuyet, LoiDuyet, TruongDuyet, dang_ky

MODULE = "phieu_giao_hang"
SO_DONG_TOM_TAT = 5


def _dich_vu(db):
    from ...phieu_giao_hang.dung import dung_dich_vu

    return dung_dich_vu(db)


def _khach(db, tim: str, ids) -> list[tuple[str, str]]:
    return repo.danh_muc(db, Customer, tim, ids)


def _no_qua_han(db, customer_id: int) -> bool:
    """Khách còn khoản quá hạn: cùng luật màn Công nợ phải thu (còn nợ và đã qua hạn)."""
    from ....repositories.accounting_repo import AccountingRepository
    from ...accounting_service import receivable_rows

    hom_nay = hom_nay_vn()
    return any(r["remaining_amount"] > 0 and r["due_date"] is not None and r["due_date"] < hom_nay
               for r in receivable_rows(AccountingRepository(db), customer_id=customer_id))


class PhieuGiaoHangDuyet(LoaiDuyet):
    khoa = MODULE
    ten = "Phiếu giao hàng"
    phan_he = "ban_hang"
    ket_tu_choi = ("Trả lại để sửa", "phiếu được trả lại người lập để sửa rồi gửi lại")
    truong_tien = "tong"
    truong = (
        TruongDuyet("tong", "Tạm tính chưa thuế", "decimal", tien=True),
        TruongDuyet("khach_no_qua_han", "Khách còn nợ quá hạn", "boolean"),
        TruongDuyet("so_don", "Số đơn bán trên phiếu", "integer"),
    )
    cot_dong = (
        CotDong("ten", "Mặt hàng", "text"),
        CotDong("don", "Đơn bán", "text"),
        CotDong("so_luong", "Số giao", "number"),
        CotDong("don_vi", "Đơn vị", "text"),
        CotDong("don_gia", "Đơn giá", "money", tien=True),
        CotDong("thanh_tien", "Thành tiền", "money", tien=True),
    )

    def dang_bat(self):
        return not cong_tac.module_bi_tat(MODULE)

    # --- đọc ------------------------------------------------------------------------------------

    def khoa_dong(self, db, ban_ghi_id):
        return PhieuGiaoHangRepository(db).get(ban_ghi_id, khoa=True)

    def khoa_nhieu(self, db, ids):
        return PhieuGiaoHangRepository(db).theo_ids(ids, khoa=True)

    def doc_dong(self, db, ban_ghi_id):
        return db.get(PhieuGiaoHang, ban_ghi_id)

    def doc_dong_nhieu(self, db, ids):
        return repo_lo.doc(db, PhieuGiaoHang, ids)

    def mau_thu(self, db, limit):
        return [{"id": str(i), "number": so, "createdAt": luc.isoformat() if luc else None, "createdByName": ten or ""}
                for i, so, luc, ten in repo.moi_nhat(db, PhieuGiaoHang, PhieuGiaoHang.ma,
                                                     PhieuGiaoHang.nguoi_lap_id, limit)]

    def cho_san(self, db):
        return PhieuGiaoHangRepository(db).cho_duyet_chua_co_luot(self.khoa)

    def _dong_theo_phieu(self, db, ids) -> dict[int, list[dict]]:
        """Dòng hàng kèm tiền của nhiều phiếu, hai câu đọc. Ruột và bìa là một dòng."""
        cum: dict[int, dict] = {}
        ra: dict[int, list[dict]] = {}
        for pid, oid, lid, so_luong, order in PhieuGiaoHangDocRepository(db).dong_va_don(ids):
            if oid not in cum:
                cum[oid] = {c.dong_dau.id: c for c in cum_ban(order)}
            c = cum[oid].get(lid)
            if c is None:
                continue
            from ...phieu_giao_hang import _don_gia, _dvt
            from ...phieu_giao_hang.doc import _tien_dong

            ra.setdefault(pid, []).append({
                "id": f"{oid}-{lid}", "ten": c.ten, "don": order.order_no, "so_luong": float(so_luong),
                "don_vi": _dvt(c), "don_gia": _don_gia(c), "thanh_tien": _tien_dong(c, so_luong)})
        return ra

    def doc(self, db, obj) -> BanGhiDuyet:
        bg = self.doc_nhieu(db, [obj.id])[obj.id]
        bg.gia_tri.update(khach_no_qua_han=_no_qua_han(db, obj.customer_id),
                          so_don=len({d.order_id for d in obj.dong}))
        return bg

    def doc_nhieu(self, db, ids):
        ds = PhieuGiaoHangRepository(db).theo_ids(ids)
        dong = self._dong_theo_phieu(db, list(ds))
        khach = repo.danh_muc(db, Customer, "", [p.customer_id for p in ds.values()])
        ten = {int(i): t for i, t in khach}
        phong = repo.phong_cua_nguoi(db, {p.nguoi_lap_id for p in ds.values() if p.nguoi_lap_id})
        ra = {}
        for i, p in ds.items():
            tong = Decimal(sum(d["thanh_tien"] for d in dong.get(i, [])))
            ra[i] = BanGhiDuyet(
                gia_tri={"tong": tong}, so=p.ma, nguoi_lap_id=p.nguoi_lap_id or 0,
                dung_ten_id=p.nguoi_xac_nhan_id or p.nguoi_lap_id, phong_id=phong.get(p.nguoi_lap_id),
                doi_tac=ten.get(p.customer_id), so_tien=tong, mo_ta=f"Giao ngày {p.ngay_giao:%d/%m/%Y}")
        return ra

    def doc_xet(self, db, objs):
        return {i: self.doc(db, p) for i, p in objs.items()}

    def dong(self, db, obj):
        return self._dong_theo_phieu(db, [obj.id]).get(obj.id, [])

    def tom_tat(self, db, obj, user):
        bg, dong = self.doc(db, obj), self.dong(db, obj)
        su_that = [{"label": "Ngày giao", "value": obj.ngay_giao.strftime("%d/%m/%Y")},
                   {"label": "Đơn bán", "value": ", ".join(dict.fromkeys(d["don"] for d in dong))}]
        if obj.dia_chi:
            su_that.append({"label": "Giao tới", "value": obj.dia_chi})
        if bg.gia_tri["khach_no_qua_han"]:
            su_that.append({"label": "Công nợ", "value": "Khách còn nợ quá hạn", "tone": "danger"})
        return {
            "title": self.ten, "number": bg.so, "party": bg.doi_tac, "amount": int(bg.so_tien or 0),
            "columns": [{"key": c.ten, "label": c.nhan, "kind": c.kieu} for c in self.cot_dong],
            "rows": dong[:SO_DONG_TOM_TAT], "moreRows": max(0, len(dong) - SO_DONG_TOM_TAT),
            "facts": su_that, "open": {"nav": "phieu-giao-hang", "params": {"openPhieuGiaoId": obj.id}},
        }

    def trang_thai(self):
        return {
            "cho_duyet": PGH_CHO_DUYET,
            "states": [{"key": PGH_NHAP, "label": "Nháp", "tone": "neutral"},
                       {"key": PGH_CHO_DUYET, "label": "Chờ duyệt", "tone": "warning"},
                       {"key": "da_gui_kho", "label": "Chờ kho xuất", "tone": "success"},
                       {"key": PGH_BI_TRA_LAI, "label": "Bị trả lại", "tone": "danger"}],
            "moves": [{"from": PGH_NHAP, "to": PGH_CHO_DUYET, "label": "Gửi duyệt"},
                      {"from": PGH_CHO_DUYET, "to": "da_gui_kho", "label": "Duyệt"},
                      {"from": PGH_CHO_DUYET, "to": PGH_BI_TRA_LAI, "label": "Từ chối"},
                      {"from": PGH_BI_TRA_LAI, "to": PGH_CHO_DUYET, "label": "Gửi lại"}],
        }

    # --- quyền ----------------------------------------------------------------------------------

    def truong_an(self, db, user):
        xem = AuthorizationService(RoleRepository(db)).can(user, MODULE, "view_cost")
        return set() if xem else {"tong"}

    def xem_duoc_nhieu(self, db, user, ids):
        quyen = AuthorizationService(RoleRepository(db))
        if not quyen.can(user, MODULE, "read"):
            return set()
        dk = _dich_vu(db).orders.dieu_kien_pham_vi(scope=quyen.scope_for(user, MODULE) or "own", actor=user)
        loc = LocPhieu(hom_nay=hom_nay_vn(), da_huy=True, ids=tuple(ids))
        return {h[0].id for h in PhieuGiaoHangDocRepository(db).tim(loc, nguoi_xem=user.id, dk_don=dk)}

    def xem_duoc(self, db, user, obj):
        return obj.id in self.xem_duoc_nhieu(db, user, [obj.id])

    def lap_duoc(self, db, user):
        return AuthorizationService(RoleRepository(db)).can(user, MODULE, "create")

    # --- việc -----------------------------------------------------------------------------------

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if luc_duyet:
            if obj.trang_thai != PGH_CHO_DUYET:
                raise LoiDuyet("NOT_ALLOWED", "Phiếu giao hàng không còn chờ duyệt.", 409)
            return
        if obj.trang_thai not in (PGH_NHAP, PGH_BI_TRA_LAI, PGH_CHO_DUYET):
            raise LoiDuyet("NOT_ALLOWED", "Phiếu này đã xác nhận hoặc đã hủy.", 409)

    def khi_gui(self, db, obj, *, nguoi):
        from ..may import phai_qua_duyet

        if not phai_qua_duyet(db, self.khoa, obj):  # không qua ai thì gửi thẳng kho ở `khi_duyet`
            return
        svc = _dich_vu(db)
        self._chay(lambda: svc.kiem_gui(obj, actor=nguoi))
        obj.trang_thai = PGH_CHO_DUYET
        svc._nhat_ky(nguoi, "gui_duyet", obj, f"Gửi duyệt phiếu {obj.ma}")
        self._man_doi(db)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        svc = _dich_vu(db)
        gui = db.get(User, obj.nguoi_xac_nhan_id)
        sau_duyet = obj.trang_thai == PGH_CHO_DUYET
        req = self._chay(lambda: svc.gui_kho(obj, actor=gui, sau_duyet=sau_duyet))
        if sau_duyet:
            obj.ban_sua += 1
        if nguoi is not None:
            svc._nhat_ky(nguoi, "duyet", obj, f"Duyệt phiếu {obj.ma}, đề nghị xuất {req.ma}")
        else:
            svc._nhat_ky(gui, "xac_nhan", obj, f"Xác nhận phiếu {obj.ma}, đề nghị xuất {req.ma}")
        obj._de_nghi = req
        if not getattr(obj, "_qua_xac_nhan", False):
            self._bao_kho(db, req.id)
            self._bao_nguoi_giao(db, obj.id)

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        obj.trang_thai = PGH_BI_TRA_LAI
        obj.ban_sua += 1
        ly_do = f": {y_kien}" if y_kien else ""
        _dich_vu(db)._nhat_ky(nguoi, "tra_lai", obj, f"Trả lại phiếu {obj.ma}{ly_do}")
        self._man_doi(db)

    #: Phiếu không có trạng thái "bị từ chối hẳn": trả về cũng là để sửa rồi gửi lại.
    khi_tra_ve = khi_tu_choi

    def khi_rut(self, db, obj, *, nguoi):
        obj.trang_thai, obj.nguoi_xac_nhan_id, obj.xac_nhan_luc = PGH_NHAP, None, None
        obj.ban_sua += 1
        _dich_vu(db)._nhat_ky(nguoi, "rut", obj, f"Rút phiếu {obj.ma} về nháp")
        self._man_doi(db)

    def _chay(self, ham):
        from ...phieu_giao_hang import PhieuGiaoHangError

        try:
            return ham()
        except PhieuGiaoHangError as e:
            raise LoiDuyet("NOT_ALLOWED", str(e), 409) from None

    def _man_doi(self, db):
        from ...phieu_giao_hang.kho import bao_doi

        sau_commit(db, bao_doi)

    def _bao_nguoi_giao(self, db, phieu_id: int):
        """Duyệt xong phiếu mới gửi kho: lúc đó mới báo người giao (bản cài Hà Phương)."""
        from ...giao_hang_hp.phuong_thuc import bao_nguoi_giao_phieu

        def day():
            with SessionLocal() as s:
                bao_nguoi_giao_phieu(s, phieu_id)
                s.commit()

        if not cong_tac.tat(cong_tac.GIAO_HANG_HP):
            sau_commit(db, day)

    def _bao_kho(self, db, req_id: int):
        """Kho nhận đề nghị SAU commit; tin chuông ghi bằng phiên riêng vì phiên này đang đóng giao dịch."""
        def day():
            with SessionLocal() as s:
                _dich_vu(s).stock_requests.thong_bao_yeu_cau_moi(s.get(StockRequest, req_id))

        sau_commit(db, day)
        self._man_doi(db)


dang_ky(PhieuGiaoHangDuyet())
