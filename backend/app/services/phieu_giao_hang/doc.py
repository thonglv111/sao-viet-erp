"""Đọc phiếu giao hàng: trạng thái hiện trên màn, danh sách, Excel, sổ kho, nhật ký, dữ liệu in.

Không ghi gì (trừ dòng nhật ký "đã in"). Số tiền chỉ được dựng khi `xem_tien`: máy chủ bỏ số, không chỉ
ẩn trên màn.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import math
from datetime import datetime
from io import BytesIO

from ...models.customer import Customer
from ...models.kho_hang import KhoHang
from ...models.stock_voucher import VOUCHER_NHAP
from ...models.order import SOURCE_THUONG_MAI
from ...models.phieu_giao_hang import (
    PGH_BI_TRA_LAI, PGH_CHO_DUYET, PGH_DA_GUI_KHO, PGH_DA_HUY, PGH_NHAP,
)
from ...models.user import User
from ...phan_he import GIAO_HANG_HP, tat
from ...models.vat_lieu_kho import VatTuInAn
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.giao_hang_hp_repo import GiaoHangHpRepository
from ...repositories.phieu_giao_hang_doc_repo import (
    CHO_HOA_DON, CHO_KHO, DA_TRA_HANG, HOA_DON_MOT_PHAN, HOAN_THANH, XUAT_MOT_PHAN, LocPhieu,
    PhieuGiaoHangDocRepository,
)
from ..kho_giay import khoa_ton_dong
from ..thanh_pham_khai_bao import cum_ban
from .kho import _DA_CHOT, so_kho

NHAN_TRANG_THAI = {
    PGH_NHAP: "Nháp", PGH_CHO_DUYET: "Chờ duyệt", PGH_BI_TRA_LAI: "Bị trả lại", CHO_KHO: "Chờ kho xuất",
    XUAT_MOT_PHAN: "Kho xuất một phần", CHO_HOA_DON: "Chờ lập hóa đơn",
    HOA_DON_MOT_PHAN: "Đã lập hóa đơn một phần", HOAN_THANH: "Hoàn thành", DA_TRA_HANG: "Đã trả hàng",
    PGH_DA_HUY: "Đã hủy",
}
MAU_IN = {"co_gia": "phiếu xuất kho bán hàng (có giá)", "khong_gia": "phiếu xuất kho 02-VT (không giá)"}


def trang_thai_hien(trang_thai: str, *, cho_xuat: bool, da_ra: bool, da_giao: float, da_ghi: float) -> str:
    """CÙNG luật với `_sql_trang_thai` ở repo. Sau khi gửi kho thì tính từ số kho và hóa đơn thật."""
    if trang_thai != PGH_DA_GUI_KHO:
        return trang_thai
    if cho_xuat:
        return XUAT_MOT_PHAN if da_ra else CHO_KHO
    if da_giao <= 0:
        return DA_TRA_HANG
    if da_ghi <= 0:
        return CHO_HOA_DON
    return HOAN_THANH if da_ghi >= da_giao else HOA_DON_MOT_PHAN


def _so_hien(p, cho_xuat, da_ra, da_giao, da_ghi, thieu, tra, *, hom_nay) -> dict:
    tt = trang_thai_hien(p.trang_thai, cho_xuat=bool(cho_xuat), da_ra=bool(da_ra),
                         da_giao=float(da_giao or 0), da_ghi=float(da_ghi or 0))
    da_gui = p.trang_thai == PGH_DA_GUI_KHO
    return {"trang_thai_hien": tt,
            "giao_thieu": da_gui and not cho_xuat and bool(da_ra) and bool(thieu),
            "co_hang_tra": bool(tra),
            "so_ngay_cho_hoa_don": max(0, (hom_nay - p.ngay_giao).days) if tt == CHO_HOA_DON else None}


class PhieuGiaoHangDocService:
    def __init__(self, svc) -> None:
        """`svc` = `PhieuGiaoHangService`: cổng đọc một phiếu (phạm vi) nằm ở đó."""
        self.svc, self.db, self.orders = svc, svc.db, svc.orders
        self.repo = PhieuGiaoHangDocRepository(svc.db)

    # ===================================================================== Danh sách
    def _trang(self, loc: LocPhieu, *, actor, scope, xem_tien: bool, bo=0, lay=None) -> list[dict]:
        # Tạm tính là số dựng từ cụm bán ở đây, SQL không có: sắp theo nó thì dựng cả tập khớp rồi mới cắt.
        theo_tien = loc.sap_xep == "tam_tinh"
        if theo_tien and not xem_tien:
            loc, theo_tien = replace(loc, sap_xep=None), False  # thiếu quyền: bỏ qua, không lộ thứ tự tiền
        hang = self.repo.tim(loc, nguoi_xem=actor.id, dk_don=self._pham_vi(actor, scope),
                             bo=0 if theo_tien else bo, lay=None if theo_tien else lay)
        phieu = [h[0] for h in hang]
        khach = self.repo.ten_khach(p.customer_id for p in phieu)
        kho = self.repo.ten_kho(p.kho_id for p in phieu)
        nguoi = self.repo.ten_nguoi(p.nguoi_lap_id for p in phieu)
        don: dict[int, dict[int, tuple]] = {}
        tien: dict[int, int] = {}
        cum: dict[int, dict] = {}
        for pid, oid, lid, so_luong, order in self.repo.dong_va_don([p.id for p in phieu]):
            don.setdefault(pid, {})[oid] = (order.order_no, order.source_type == SOURCE_THUONG_MAI)
            if xem_tien:
                if oid not in cum:
                    cum[oid] = {c.dong_dau.id: c for c in cum_ban(order)}
                tien[pid] = tien.get(pid, 0) + _tien_dong(cum[oid].get(lid), so_luong)
        giao = {}
        if not tat(GIAO_HANG_HP):
            hp = GiaoHangHpRepository(self.db)
            theo = hp.theo_phieu(p.id for p in phieu)
            ten = hp.ten_nguoi(r.nguoi_giao_id for r in theo.values())
            giao = {pid: (r.loai, ten.get(r.nguoi_giao_id)) for pid, r in theo.items()}
        ra = []
        for p, *so in hang:
            d = {"id": p.id, "ma": p.ma, "customer_id": p.customer_id, "khach_ten": khach.get(p.customer_id),
                 "kho_id": p.kho_id, "kho_ten": kho.get(p.kho_id), "ngay_giao": p.ngay_giao,
                 "trang_thai": p.trang_thai, "nguoi_lap_id": p.nguoi_lap_id,
                 "nguoi_lap_ten": nguoi.get(p.nguoi_lap_id),
                 "nguoi_nhan": p.nguoi_nhan, "sdt_nguoi_nhan": p.sdt_nguoi_nhan,
                 "orders": [{"id": i, "no": no, "thuong_mai": tm} for i, (no, tm) in don.get(p.id, {}).items()],
                 **_so_hien(p, *so, hom_nay=loc.hom_nay)}
            if not tat(GIAO_HANG_HP):
                d["cach_giao"], d["nguoi_giao_ten"] = giao.get(p.id, (None, None))
            if xem_tien:
                d["tam_tinh"] = tien.get(p.id, 0)
            ra.append(d)
        if theo_tien:
            ra.sort(key=lambda d: (d["tam_tinh"], d["id"]), reverse=loc.chieu == "desc")
            ra = ra[bo:None if lay is None else bo + lay]
        return ra

    def _pham_vi(self, actor, scope):
        return self.orders.dieu_kien_pham_vi(scope=scope, actor=actor)

    def danh_sach(self, loc: LocPhieu, *, actor, scope, xem_tien: bool, trang: int, moi_trang: int) -> dict:
        dk = self._pham_vi(actor, scope)
        return {"items": self._trang(loc, actor=actor, scope=scope, xem_tien=xem_tien,
                                     bo=(trang - 1) * moi_trang, lay=moi_trang),
                "tong": self.repo.dem(loc, nguoi_xem=actor.id, dk_don=dk),
                "trang": trang, "moi_trang": moi_trang,
                "dem": self.repo.dem_tab(loc, nguoi_xem=actor.id, dk_don=dk)}

    def excel(self, loc: LocPhieu, *, actor, scope, xem_tien: bool) -> bytes:
        from openpyxl import Workbook
        from openpyxl.styles import Font

        wb = Workbook()
        ws = wb.active
        ws.title = "Phiếu giao hàng"
        tien = ["Tạm tính chưa thuế"] if xem_tien else []
        ws.append(["Số", "Khách hàng", *tien, "Trạng thái", "Ngày giao", "Kho xuất", "Đơn bán", "Người lập"])
        for o in ws[1]:
            o.font = Font(bold=True)
        for d in self._trang(loc, actor=actor, scope=scope, xem_tien=xem_tien):
            ws.append([d["ma"], d["khach_ten"], *([d["tam_tinh"]] if xem_tien else []),
                       NHAN_TRANG_THAI[d["trang_thai_hien"]], d["ngay_giao"], d["kho_ten"],
                       ", ".join(x["no"] for x in d["orders"]), d["nguoi_lap_ten"]])
            ws.cell(ws.max_row, 4 + len(tien)).number_format = "DD/MM/YYYY"
            if xem_tien:
                ws.cell(ws.max_row, 3).number_format = "#,##0"
        do_rong = (12, 36, *([18] if xem_tien else []), 24, 14, 20, 28, 22)
        for cot, rong in zip("ABCDEFGH", do_rong):
            ws.column_dimensions[cot].width = rong
        ra = BytesIO()
        wb.save(ra)
        return ra.getvalue()

    # ===================================================================== Một phiếu
    def bo_loc(self, *, actor, scope) -> dict:
        ra = self.repo.bo_loc(nguoi_xem=actor.id, dk_don=self._pham_vi(actor, scope))
        return {k: [{"id": i, "ten": ten} for i, ten in v] for k, v in ra.items()}

    def them_vao_chi_tiet(self, ra: dict, p, *, hom_nay, xem_tien: bool) -> dict:
        """Trạng thái hiện, các đơn, lý do đơn nào chưa ghi hóa đơn được, số của từng dòng và dải tổng quan."""
        so = self.repo.so_cua(p.id)
        ra.update(_so_hien(p, *so, hom_nay=hom_nay))
        chuyen = {t.request.order_id: t for t in self.repo.chuyen_cua_phieu(p.id)}
        luot = {x.order_id: x for x in self.repo.luot_cua_phieu(p.id)}
        don: dict[int, str] = {}
        for d in ra["dong"]:
            don.setdefault(d["order_id"], d["order_no"])
        orders = {i: self.orders.get_by_id(i) for i in don}
        ra["orders"] = [{"id": i, "no": no, "thuong_mai": orders[i].source_type == SOURCE_THUONG_MAI,
                         "chua_ghi_duoc_vi": _chua_ghi_vi(p, chuyen.get(i), luot.get(i))}
                        for i, no in don.items()]
        kh = self.db.get(Customer, p.customer_id) if p.customer_id else None
        ra.update(khach_ma_so_thue=getattr(kh, "tax_code", None), khach_dia_chi=getattr(kh, "address", None))

        kho = so_kho(self.svc.repo.de_nghi_cua_phieu(p.id))
        phieu_kho = self.repo.so_kho(p.id)
        ten_lo = self.repo.ma_lo(ln.lot_id for _v, ln, _loai, _d in phieu_kho)
        lo: dict[int, list[str]] = {}
        for _v, ln, loai, dong_id in phieu_kho:
            ma = ten_lo.get(ln.lot_id)
            if loai == "XUAT" and ma and ma not in lo.setdefault(dong_id, []):
                lo[dong_id].append(ma)
        hd = self.repo.dong_hoa_don(p.id)
        da_ghi: dict[tuple[int, int], int] = {}
        for _id, _ma, oid, lid, qty, _tien in hd:
            da_ghi[(oid, lid)] = da_ghi.get((oid, lid), 0) + int(qty)
        nhom = {i: {c.dong_dau.id: [ln.id for ln in c.dong] for c in cum_ban(o)} for i, o in orders.items()}
        for d in ra["dong"]:
            s = kho.get(d["id"])
            so_giao = _khach_nhan(d["order_line_id"], chuyen.get(d["order_id"]), luot.get(d["order_id"]))
            cho_tra = int(round(s.cho_tra)) if s else 0
            # Còn trả được = cùng phép tính với `tra_hang`: đơn đã chốt giao, trừ phần đang chờ kho nhập lại.
            con_tra = max(0, s.nhan - cho_tra) if s and so_giao is not None and p.trang_thai == PGH_DA_GUI_KHO else 0
            # Trả ngay được = còn trả được trừ phần đã lập hóa đơn (ruột và bìa ghi cùng số, lấy số lớn).
            ghi_cum = max(da_ghi.get((d["order_id"], lid), 0)
                          for lid in nhom[d["order_id"]].get(d["order_line_id"], [d["order_line_id"]]))
            tra_ngay = max(0, min(con_tra, con_tra - ghi_cum))
            d.update(lo=lo.get(d["id"], []), so_xuat=s.ra if s else 0, so_giao=so_giao,
                     cho_tra=cho_tra, con_tra=con_tra, tra_ngay=tra_ngay,
                     da_ghi=da_ghi.get((d["order_id"], d["order_line_id"]), 0))
        ra["tong_quan"] = self._tong_quan(p, hd, orders, len(ra["dong"]), xem_tien=xem_tien)
        ra["yeu_cau_kho"] = self._yeu_cau_kho(p.id, phieu_kho)
        return ra

    def _yeu_cau_kho(self, phieu_id: int, phieu_kho: list) -> list[dict]:
        """Yêu cầu kho của phiếu kèm các phiếu kho ĐÃ ghi sổ của từng yêu cầu (`phieu_kho` = `repo.so_kho`)."""
        theo: dict[int, dict[int, str]] = {}
        for v, *_ in phieu_kho:
            theo.setdefault(v.request_id, {})[v.id] = v.ma
        return [{"id": r.id, "ma": r.ma, "loai": r.loai, "trang_thai": r.trang_thai,
                 "phieu_kho": [{"id": i, "ma": ma} for i, ma in theo.get(r.id, {}).items()]}
                for r in self.repo.yeu_cau_kho(phieu_id)]

    def _tong_quan(self, p, hd: list, orders: dict, so_mat_hang: int, *, xem_tien: bool) -> dict:
        chung_tu = {i: ma for i, ma, *_ in hd}
        hoa_don = {"chung_tu": [{"id": i, "ma": ma} for i, ma in chung_tu.items()]}
        ra = {"so_mat_hang": so_mat_hang, "hoa_don": hoa_don}
        if not xem_tien:
            return ra
        from ...repositories.hoa_don_ban_repo import HoaDonBanRepository
        from ..hoa_don_ban.ghi import HoaDonBanService
        from ..hoa_don_ban.hang_cho import luot_chua_ghi_cua_don

        hdrepo = HoaDonBanRepository(self.db)
        cua_phieu = {("trip", t.id) for t in self.repo.chuyen_cua_phieu(p.id)}
        cua_phieu |= {("tm", x.id) for x in self.repo.luot_cua_phieu(p.id)}
        # Cùng phép tính với màn ghi hóa đơn: phần chưa ghi của đúng các lần giao trên phiếu.
        hoa_don["tien_da_ghi"] = sum(int(x[5]) for x in hd)
        hoa_don["tien_con_lai"] = sum(
            l["gia_tri_con"] for o in orders.values() for l in luot_chua_ghi_cua_don(hdrepo, o)
            if (l["kind_luot"], l["luot_id"]) in cua_phieu)
        ds = self.repo.hoa_don(chung_tu)
        cong_no = HoaDonBanService(hdrepo, AuditLogRepository(self.db))._cong_no_nhieu(ds)
        # Tiền thu đi theo CHỨNG TỪ (một hóa đơn có thể gộp hàng của nhiều phiếu) nên ghi kèm tổng chứng từ.
        ra["thu"] = {"da_thu": sum(int(r["received_amount"]) for d in cong_no.values() for r in d.values()),
                     "tong": sum(int(x.amount_vnd or 0) for x in ds)}
        return ra

    def so_kho(self, phieu_id: int, *, actor, scope) -> list[dict]:
        p = self.svc._phieu(phieu_id, actor=actor, scope=scope)
        dong = {d.id: d for d in p.dong}
        ten = self._ten_dong(p)
        ra = []
        cua_phieu = self.repo.so_kho(p.id)
        ton_sau = self._ton_sau([(v, ln) for v, ln, _loai, _d in cua_phieu])
        ma_lo = self.repo.ma_lo(ln.lot_id for _v, ln, _loai, _d in cua_phieu)
        ten_kho = self.repo.ten(KhoHang, KhoHang.ten, (v.kho_id for v, _ln, _loai, _d in cua_phieu))
        for v, ln, loai, dong_id in cua_phieu:
            d = dong.get(dong_id)
            ra.append({"voucher_id": v.id, "phieu_ma": v.ma, "loai": loai, "ngay": v.ngay,
                       "kho_id": v.kho_id, "kho_ten": ten_kho.get(v.kho_id), "ma_lo": ma_lo.get(ln.lot_id),
                       "ton_sau": ton_sau[ln.id],
                       "order_id": d.order_id if d else None,
                       "order_no": ten[dong_id][0] if d else None, "ten": ten[dong_id][1] if d else None,
                       "dvt": ten[dong_id][2] if d else None, "so_luong": float(ln.so_luong)})
        return ra

    def _ton_sau(self, dong_so: list) -> dict[int, float]:
        """`{id dòng phiếu kho: tồn của mặt hàng ở kho đó ngay sau khi dòng được ghi sổ}`, theo đơn vị của
        dòng. Sổ không lưu tồn luỹ kế nên lùi từ tồn thật hiện tại (tổng `sl_con_lai` các lô) qua mọi dòng
        ghi SAU nó. Không cộng xuôi từ các phiếu vì lô tồn đầu kỳ có thể không có phiếu nhập."""
        if not dong_so:
            return {}
        kho_ids = {v.kho_id for v, _ln in dong_so}
        hang_ids = {ln.hang_id for _v, ln in dong_so}

        def khoa(kho_id, x):
            return (kho_id, x.hang_loai, x.hang_id, *khoa_ton_dong(x))

        ton: dict[tuple, float] = defaultdict(float)
        for lo in self.repo.lo_cua_hang(kho_ids, hang_ids):
            ton[khoa(lo.kho_id, lo)] += float(lo.sl_con_lai)
        can = {ln.id for _v, ln in dong_so}
        ra: dict[int, float] = {}
        # Đi ngược từ lần ghi mới nhất: `ton` đang là số ngay SAU dòng đang xét.
        for v, ln in reversed(self.repo.phat_sinh_tu(kho_ids, hang_ids, min(v.ghi_so_luc for v, _ln in dong_so))):
            k = khoa(v.kho_id, ln)
            goc = float(ln.sl_goc)
            if ln.id in can:
                ra[ln.id] = round(ton[k] * float(ln.so_luong) / goc, 4)
            ton[k] -= goc if v.loai == VOUCHER_NHAP else -goc
        return ra

    def _ten_dong(self, p) -> dict[int, tuple]:
        """`{id dòng phiếu: (số đơn, tên hàng, đơn vị, cụm)}`."""
        cum: dict[int, tuple] = {}
        ra = {}
        for d in p.dong:
            if d.order_id not in cum:
                order = self.orders.get_by_id(d.order_id)
                cum[d.order_id] = (order, {c.dong_dau.id: c for c in cum_ban(order)})
            order, theo = cum[d.order_id]
            c = theo.get(d.order_line_id)
            ra[d.id] = (order.order_no, c.ten if c else "", c.dvt if c else None, c)
        return ra

    def nhat_ky(self, phieu_id: int, *, actor, scope) -> list[dict]:
        """Vết của phiếu cộng các lần kho ghi sổ, mới trước."""
        p = self.svc._phieu(phieu_id, actor=actor, scope=scope)
        vet = AuditLogRepository(self.db).list_by_target(f"phieu_giao_hang:{p.id}")
        kho = {v.id: (v, loai) for v, _ln, loai, _d in self.repo.so_kho(p.id)}
        nguoi = self.repo.ten_nguoi(
            [x.actor_user_id for x in vet] + [v.nguoi_ghi_so_id for v, _ in kho.values()])
        ra = [(x.created_at, nguoi.get(x.actor_user_id), x.detail) for x in vet]
        for v, loai in kho.values():
            viec = "xuất" if loai == "XUAT" else "nhận lại hàng khách trả"
            ra.append((v.ghi_so_luc, nguoi.get(v.nguoi_ghi_so_id), f"Kho {viec}, phiếu {v.ma}"))
        ra.sort(key=lambda x: _khong_mui(x[0]), reverse=True)
        return [{"luc": luc.isoformat(timespec="seconds") if luc else None, "nguoi": ai, "noi_dung": cau}
                for luc, ai, cau in ra]

    def ghi_in(self, phieu_id: int, *, mau: str, actor, scope) -> None:
        p = self.svc._phieu(phieu_id, actor=actor, scope=scope)
        self.svc._nhat_ky(actor, "in", p, f"In {MAU_IN[mau]} của phiếu {p.ma}")

    def du_lieu_in(self, phieu_id: int, *, actor, scope, xem_tien: bool) -> dict:
        """Một tờ cho cả phiếu, dòng nào cũng kèm đơn. Chỉ in được sau khi kho ghi sổ phiếu xuất."""
        from ..phieu_xuat_ban_hang import PhieuXuatChuaCo

        p = self.svc._phieu(phieu_id, actor=actor, scope=scope)
        phieu_kho = list({v.id: v for v, _ln, loai, _d in self.repo.so_kho(p.id) if loai == "XUAT"}.values())
        if not phieu_kho:
            raise PhieuXuatChuaCo("Kho chưa xuất hàng cho phiếu này — kho ghi sổ phiếu xuất xong mới in được.")
        de_nghi = self.svc.repo.de_nghi_cua_phieu(p.id)
        so = so_kho(de_nghi)
        hang = {rl.phieu_giao_hang_dong_id: (rl.hang_loai, rl.hang_id)
                for r in de_nghi if r.loai == "XUAT" for rl in r.lines}
        ma_hang = self.repo.ten(VatTuInAn, VatTuInAn.ma,
                                [i for loai, i in hang.values() if loai == "vat_tu"])
        chuyen = {t.request.order_id: t for t in self.repo.chuyen_cua_phieu(p.id)}
        luot = {x.order_id: x for x in self.repo.luot_cua_phieu(p.id)}
        ten = self._ten_dong(p)
        dong, don = [], {}
        for d in p.dong:
            order = self.orders.get_by_id(d.order_id)
            don.setdefault(d.order_id, order)
            order_no, mo_ta, dvt, c = ten[d.id]
            s = so.get(d.id)
            xuat = s.ra if s else 0.0
            nhan = _khach_nhan(d.order_line_id, chuyen.get(d.order_id), luot.get(d.order_id))
            if nhan is None:
                nhan = (s.ra - s.tra) if s else 0.0
            loai, hang_id = hang.get(d.id, (None, None))
            ra = {"order_id": d.order_id, "order_no": order_no, "order_line_id": d.order_line_id,
                  "ten": mo_ta, "dvt": dvt, "ma_hang": ma_hang.get(hang_id) if loai == "vat_tu" else None,
                  "so_luong": min(xuat, nhan), "so_xuat": xuat, "so_yeu_cau": float(d.so_luong or 0)}
            if xem_tien and c and c.so_luong:
                ti_le = ra["so_luong"] / c.so_luong
                truoc = sum(float(ln.line_total or 0) for ln in c.dong)
                # Làm tròn từng dòng đơn kiểu nửa-lên như bản in đang chạy ở trình duyệt.
                vat = sum(math.floor(float(ln.line_total or 0) * float(ln.vat_pct_estimate or 0) / 100 + 0.5)
                          for ln in c.dong)
                muc = {ln.vat_pct_estimate for ln in c.dong}
                ra.update(thanh_tien=truoc * ti_le, tien_vat=vat * ti_le,
                          vat_pct=muc.pop() if len(muc) == 1 else None)
            dong.append(ra)
        kh = self.db.get(Customer, p.customer_id) if p.customer_id else None
        sale = self.repo.ten_nguoi(o.sale_user_id for o in don.values())
        lap = self.db.get(User, phieu_kho[-1].nguoi_lap_id) if phieu_kho[-1].nguoi_lap_id else None
        nhan_thuc = next((t.nguoi_nhan_thuc_te for t in chuyen.values() if t.nguoi_nhan_thuc_te), None)
        return {
            "ma": p.ma,
            # Hai mẫu in chỉ thêm dòng biển số ở bản cài Hà Phương.
            "bien_so_xe": None if tat(GIAO_HANG_HP) else p.bien_so_xe,
            "so_phieu": [v.ma for v in phieu_kho], "ngay": phieu_kho[-1].ngay,
            "kho_ten": getattr(self.db.get(KhoHang, p.kho_id), "ten", None),
            "nguoi_lap": getattr(lap, "name", None), "nguoi_mua": nhan_thuc or p.nguoi_nhan,
            "khach_ten": getattr(kh, "name", None), "khach_ma_so_thue": getattr(kh, "tax_code", None),
            # Khách chưa khai thì lấy của phiếu, cùng cách với bản in ở đơn bán.
            "khach_dia_chi": getattr(kh, "address", None) or p.dia_chi or None,
            "khach_dien_thoai": getattr(kh, "phone", None) or p.sdt_nguoi_nhan,
            "orders": [{"id": i, "no": o.order_no, "po": o.customer_po_no,
                        "sale_name": sale.get(o.sale_user_id)} for i, o in don.items()],
            "dong": dong,
        }


def cua_don(db: Session, order_id: int, *, hom_nay) -> list[dict]:
    """Các phiếu có hàng của một đơn (kể cả nháp và đã hủy), cũ trước. Không có số tiền. Người gọi đã
    kiểm quyền xem ĐƠN; chỉ trả dòng của đơn đó."""
    repo = PhieuGiaoHangDocRepository(db)
    ids = repo.phieu_cua_don(order_id)
    if not ids:
        return []
    ra = []
    for p, *so in repo.tim(LocPhieu(hom_nay=hom_nay, da_huy=True, ids=tuple(ids)), nguoi_xem=0, dk_don=None):
        chuyen = next((t for t in repo.chuyen_cua_phieu(p.id) if t.request.order_id == order_id), None)
        luot = next((x for x in repo.luot_cua_phieu(p.id) if x.order_id == order_id), None)
        ra.append({
            "id": p.id, "ma": p.ma, "ngay_giao": p.ngay_giao,
            "trang_thai_hien": _so_hien(p, *so, hom_nay=hom_nay)["trang_thai_hien"],
            "dong": [{"order_line_id": d.order_line_id, "so_luong": d.so_luong,
                      "so_giao": _khach_nhan(d.order_line_id, chuyen, luot)}
                     for d in p.dong if d.order_id == order_id]})
    return sorted(ra, key=lambda x: x["id"])


def _tien_dong(cum, so_luong: int) -> int:
    if cum is None or not cum.so_luong:
        return 0
    return round(sum(int(ln.line_total or 0) for ln in cum.dong) * so_luong / cum.so_luong)


def _khong_mui(luc: datetime | None) -> datetime:
    return luc.replace(tzinfo=None) if luc else datetime.min


def _khach_nhan(order_line_id: int, chuyen, luot) -> float | None:
    """Số khách thực nhận đã chốt ở chuyến / lượt; None nếu đơn chưa chốt."""
    if chuyen is not None and chuyen.trang_thai in _DA_CHOT:
        return next((float(ln.qty_giao) for ln in chuyen.lines if ln.order_line_id == order_line_id), None)
    if luot is not None and luot.trang_thai == "da_xuat":
        return next((float(ln.qty_thuc or 0) for ln in luot.dong if ln.order_line_id == order_line_id), None)
    return None


def _chua_ghi_vi(p, chuyen, luot) -> str | None:
    if p.trang_thai == PGH_DA_HUY:
        return "Phiếu đã hủy."
    if p.trang_thai != PGH_DA_GUI_KHO:
        return "Phiếu chưa gửi kho."
    if chuyen is not None:
        chot = chuyen.trang_thai in _DA_CHOT
        so = sum(float(ln.qty_giao or 0) for ln in chuyen.lines) if chot else 0
    elif luot is not None:
        chot = luot.trang_thai == "da_xuat"
        so = sum(float(ln.qty_thuc or 0) for ln in luot.dong) if chot else 0
    else:
        return "Đơn này không còn lần giao trên phiếu."
    if not chot:
        return "Kho chưa xuất xong hàng của đơn này."
    return None if so > 0 else "Khách không nhận hàng nào của đơn này."
