"""Màn Lệnh sản xuất gộp bài ghép: danh sách "bài + lệnh lẻ", dòng đơn chưa có lệnh, giao lệnh
(spec 2026-12-23 mục 5.3, 5.4). Phạm vi và quyền do router tính rồi truyền xuống. Không trả tiền."""
from __future__ import annotations

from datetime import datetime, timezone

from ..models.bai_ghep import BaiGhep
from ..models.lsx import Lsx
from ..repositories.lsx_repo import TAB_CHO
from ..repositories.vat_lieu_kho_repo import VatLieuKhoRepository
from .lsx_service import LsxConflict, LsxService, LsxValidationError

# Ô của bài lấy từ các lệnh con: giống nhau thì hiện, khác nhau thì để trống + ghi tên ô vào `nhieu`.
_O_CHUNG = (
    "ten", "order_id", "order_no", "customer_name", "so_luong_dat", "don_vi_tinh", "han_giao_khach",
    "giay_ten", "dinh_luong", "kho_giay_dai", "kho_giay_rong", "so_mau_a", "so_mau_b", "quy_cach_in",
    "kho_in_dai", "kho_in_rong", "trang_thai",
)


class LsxGiaoService:
    def __init__(self, svc: LsxService) -> None:
        self.svc = svc
        self.db = svc.db
        self.repo = svc.repo

    # ================= danh sách =================

    def danh_sach(self, *, tab: str, pham_vi: set[int] | None, trang_thai: str | None,
                  page: int, size: int, nguoi_xem_id: int, **bo_loc) -> dict:
        loc = self.repo.dk_loc_danh_sach(**bo_loc)
        don_vi, tong = self.repo.trang_don_vi(
            tab=tab, pham_vi=pham_vi, loc=loc, trang_thai=trang_thai, page=page, size=size)
        dem = self.repo.dem_don_vi(tab=tab, pham_vi=pham_vi, loc=loc)

        bai_ids = [b for b, _ in don_vi if b]
        cua_bai = self.repo.lenh_cua_bai(bai_ids)
        le = {x.id: x for x in self.repo.lenh_theo_ids_tran([i for b, i in don_vi if not b])}
        tat_ca = [*le.values(), *(x for ds in cua_bai.values() for x in ds)]
        bai = {b.id: b for b in self.repo.bai_theo_ids(bai_ids)}

        dong_lenh = self._dong_lenh(tat_ca, bai, nguoi_xem_id=nguoi_xem_id, kem_ton=tab == TAB_CHO)
        giay = {g.id: g for g in VatLieuKhoRepository(self.db).by_ids(
            "giay", [b.giay_id for b in bai.values()])}
        nguoi = self.svc._user_names({b.nguoi_phu_trach_id for b in bai.values() if b.nguoi_phu_trach_id})

        dong: list[dict] = []
        for bai_id, lsx_id in don_vi:
            if not bai_id:
                dong.append(dong_lenh[lsx_id])
                continue
            bg = bai[bai_id]
            con = [dong_lenh[x.id] for x in cua_bai.get(bai_id, [])]
            dong.append(self._dong_bai(bg, con, giay.get(bg.giay_id), nguoi))
        return {"dong": dong, "tong": tong, "dem": dem}

    def _dong_lenh(self, lenh: list[Lsx], bai: dict, *, nguoi_xem_id: int, kem_ton: bool) -> dict[int, dict]:
        if not lenh:
            return {}
        don = {o.id: o for o in self.repo.don_kem_dong(list({x.order_id for x in lenh}))}
        khach = self.svc._customer_names({o.customer_id for o in don.values() if o.customer_id})
        nguoi = self.svc._user_names({x.nguoi_phu_trach_id for x in lenh if x.nguoi_phu_trach_id})
        ton = self.svc.ton_san_nhieu_don(list(don.values())) if kem_ton else {}
        ra: dict[int, dict] = {}
        for x in lenh:
            o = don.get(x.order_id)
            qc = x.quy_cach_json or {}
            t = ton.get(x.order_line_id) or {}
            ra[x.id] = {
                "loai": "lenh", "id": x.id, "ma": x.ma, "ten": x.ten,
                "order_id": x.order_id, "order_no": o.order_no if o else None,
                "customer_name": khach.get(o.customer_id) if o else None,
                "so_luong_dat": x.so_luong_dat, "don_vi_tinh": x.don_vi_tinh,
                "han_giao_khach": x.han_giao_khach, "is_rush": bool(x.is_rush),
                "giay_ten": qc.get("giay_ten"), "dinh_luong": qc.get("gsm") or qc.get("dinh_luong"),
                "kho_giay_dai": qc.get("kho_nguyen_dai"), "kho_giay_rong": qc.get("kho_nguyen_rong"),
                "so_mau_a": qc.get("so_mau_a"), "so_mau_b": qc.get("so_mau_b"),
                "quy_cach_in": qc.get("quy_cach_in"),
                "kho_in_dai": qc.get("kho_in_dai"), "kho_in_rong": qc.get("kho_in_rong"),
                "nguoi_phu_trach_id": x.nguoi_phu_trach_id,
                "nguoi_phu_trach_ten": nguoi.get(x.nguoi_phu_trach_id),
                "trang_thai": x.trang_thai, "created_at": x.created_at,
                "chua_mo": x.nguoi_phu_trach_id == nguoi_xem_id and x.phu_trach_mo_luc is None,
                "ton_san": t.get("ton_san"), "ton_dvt": t.get("ton_dvt"),
                "nhieu": [], "con": [],
            }
        return ra

    def _dong_bai(self, bg: BaiGhep, con: list[dict], giay, nguoi: dict[int, str]) -> dict:
        ra: dict = {"nhieu": []}
        for k in _O_CHUNG:
            gia_tri = {c[k] for c in con}
            ra[k] = next(iter(gia_tri)) if len(gia_tri) == 1 else None
            if len(gia_tri) > 1:
                ra["nhieu"].append(k)
        # Giấy và khổ in của BÀI đã chốt thì nó đúng hơn số của từng lệnh.
        rieng = {
            "giay_ten": giay.ten if giay else None, "dinh_luong": giay.gsm if giay else None,
            "kho_giay_dai": giay.kho_dai if giay else None,
            "kho_giay_rong": giay.kho_rong if giay else None,
            "kho_in_dai": bg.kho_in_dai, "kho_in_rong": bg.kho_in_rong,
        }
        for k, v in rieng.items():
            if v:
                ra[k] = v
                if k in ra["nhieu"]:
                    ra["nhieu"].remove(k)
        ra.update({
            "loai": "bai", "id": bg.id, "ma": bg.ma,
            "is_rush": bool(bg.is_rush) or any(c["is_rush"] for c in con),
            "nguoi_phu_trach_id": bg.nguoi_phu_trach_id,
            "nguoi_phu_trach_ten": nguoi.get(bg.nguoi_phu_trach_id),
            "created_at": bg.created_at, "chua_mo": any(c["chua_mo"] for c in con),
            "ton_san": None, "ton_dvt": None, "con": con,
        })
        return ra

    # ================= dòng đơn chưa có lệnh =================

    def chua_co_lenh(self, *, page: int, size: int, **loc) -> dict:
        cap = self.repo.dong_chua_co_lenh(page=page, size=size, **loc)
        tong = self.repo.dem_chua_co_lenh(**loc)
        don = {o.id: o for o in self.repo.don_kem_dong(list({o for o, _ in cap}))}
        khach = self.svc._customer_names({o.customer_id for o in don.values() if o.customer_id})
        ton = self.svc.ton_san_nhieu_don(list(don.values()))
        dong = []
        for order_id, line_id in cap:
            o = don[order_id]
            ln = next(x for x in o.lines if x.id == line_id)
            t = ton.get(line_id) or {}
            dong.append({
                "order_id": o.id, "order_line_id": ln.id, "order_no": o.order_no,
                "customer_name": khach.get(o.customer_id), "ten": ln.description or "",
                "so_luong_dat": int(ln.qty or 0), "don_vi_tinh": ln.don_vi_tinh,
                "han_giao_khach": o.delivery_committed_date, "is_rush": bool(o.is_rush),
                "ton_san": t.get("ton_san"), "ton_dvt": t.get("ton_dvt"), "created_at": o.created_at,
            })
        return {"dong": dong, "tong": tong}

    # ================= giao =================

    def giao(self, *, lsx_ids: list[int], bai_ghep_ids: list[int], nguoi_nhan_id: int, actor,
             owner_ids: set[int] | None, phu_trach_ids: set[int] | None) -> dict:
        """Giao (hoặc giao lại) lệnh lẻ và bài cho MỘT người; giao bài = giao mọi lệnh trong bài.
        Một giao dịch. Trả thêm `lsx_ids` đã đổi người (router dùng để báo)."""
        chon = {r["id"]: r["ten"] for r in self.svc.nguoi_lam_lenh_chon_duoc(actor)}
        if nguoi_nhan_id not in chon:
            raise LsxValidationError(
                "Người này không nhận được lệnh: phải cùng phòng với bạn và có quyền Thao tác ở Lệnh sản xuất")
        le_ids = list(dict.fromkeys(lsx_ids))
        bai_ids = list(dict.fromkeys(bai_ghep_ids))
        trong_bai = self.repo.bai_cua_lenh(le_ids)
        if trong_bai:
            raise LsxConflict(f"Lệnh nằm trong {sorted(set(trong_bai.values()))[0]}, giao ở bài")

        le = self.repo.lenh_theo_ids_tran(le_ids)
        bai = self.repo.bai_theo_ids(bai_ids)
        cua_bai = self.repo.lenh_cua_bai(bai_ids)
        don_cua_toi: set[int] | None = None
        if owner_ids is not None:
            moi = {x.order_id for x in le} | {x.order_id for ds in cua_bai.values() for x in ds}
            don_cua_toi = self.repo.don_cua_chu(list(moi), owner_ids)

        def _thay(x: Lsx) -> bool:
            return (don_cua_toi is None or x.order_id in don_cua_toi
                    or phu_trach_ids is None or x.nguoi_phu_trach_id in phu_trach_ids)

        if (len(le) != len(le_ids) or len(bai) != len(bai_ids) or not all(_thay(x) for x in le)
                or not all(any(_thay(x) for x in cua_bai.get(b.id, [])) for b in bai)):
            raise LsxConflict("Có lệnh không còn hoặc ngoài phạm vi của bạn — tải lại danh sách")

        kq = self._gan_nguoi(le, bai, cua_bai, nguoi_nhan_id, actor.id, ten_moi=chon[nguoi_nhan_id])
        doi = kq.pop("doi")
        self.repo.commit()
        kq["lsx_ids"] = doi
        return kq

    def _gan_nguoi(self, le: list, bai: list, cua_bai: dict, nguoi_nhan_id: int | None,
                   boi_id: int | None, *, ten_moi: str | None = None) -> dict:
        """Gán người phụ trách cho lệnh lẻ và bài, ghi nhật ký. Không commit, không kiểm quyền."""
        if ten_moi is None and nguoi_nhan_id is not None:
            ten_moi = self.svc._user_names({nguoi_nhan_id}).get(nguoi_nhan_id, f"#{nguoi_nhan_id}")
        ten_cu = self.svc._user_names(
            {x.nguoi_phu_trach_id for x in le if x.nguoi_phu_trach_id}
            | {b.nguoi_phu_trach_id for b in bai if b.nguoi_phu_trach_id})
        bay_gio = datetime.now(timezone.utc)
        kq: dict = {"nguoi_nhan_ten": ten_moi, "da_giao": [], "giao_lai": [], "bo_qua": 0}
        doi: list[int] = []

        def _gan(x: Lsx) -> bool:
            if x.nguoi_phu_trach_id == nguoi_nhan_id:
                return False
            x.nguoi_phu_trach_id = nguoi_nhan_id
            x.giao_luc = bay_gio if nguoi_nhan_id else None
            x.nguoi_giao_id = boi_id if nguoi_nhan_id else None
            # Tự giao cho mình thì không có gì "chưa mở" để báo.
            x.phu_trach_mo_luc = bay_gio if nguoi_nhan_id and nguoi_nhan_id == boi_id else None
            doi.append(x.id)
            return True

        def _ghi(dich: str, ma: str, cu: int | None) -> None:
            lai = cu is not None
            kq["giao_lai" if lai else "da_giao"].append(ma)
            self.svc.audit.create(
                actor_user_id=boi_id, action="giao_lai_lsx" if lai else "giao_lsx", target=dich,
                detail=(f"Bỏ giao {ma}, trước do {ten_cu.get(cu, f'#{cu}')} phụ trách" if nguoi_nhan_id is None
                        else f"Giao lại {ma} từ {ten_cu.get(cu, f'#{cu}')} sang {ten_moi}" if lai
                        else f"Giao {ma} cho {ten_moi} phụ trách"),
                commit=False)

        for x in le:
            cu = x.nguoi_phu_trach_id
            if _gan(x):
                _ghi(f"lsx:{x.id}", x.ma, cu)
            else:
                kq["bo_qua"] += 1
        for b in bai:
            cu_bai = b.nguoi_phu_trach_id
            doi_con = []
            for x in cua_bai.get(b.id, []):
                cu = x.nguoi_phu_trach_id
                if _gan(x):
                    doi_con.append((x, cu))
            if cu_bai == nguoi_nhan_id and not doi_con:
                kq["bo_qua"] += 1
                continue
            b.nguoi_phu_trach_id = nguoi_nhan_id
            _ghi(f"bai_ghep:{b.id}", b.ma, cu_bai)
            # Nhật ký của từng lệnh con: tab Lịch sử của lệnh phải kể được ai giao.
            for x, cu in doi_con:
                self.svc.audit.create(
                    actor_user_id=boi_id, action="giao_lsx" if cu is None else "giao_lai_lsx",
                    target=f"lsx:{x.id}", detail=f"Giao theo bài {b.ma} cho {ten_moi}" if nguoi_nhan_id else f"Bỏ giao theo bài {b.ma}", commit=False)
        kq["doi"] = doi
        return kq

    def dat_phu_trach(self, lsx_ids: list[int], nguoi_id: int | None, boi_id: int | None) -> None:
        """Đặt người phụ trách từ phần Công việc: lệnh trong bài thì cả bài; `None` là về chưa giao. Người
        nhận đã do phần Công việc kiểm theo vai nhận. KHÔNG commit."""
        bai_cua = self.repo.bai_id_cua_lenh(lsx_ids)
        le = self.repo.lenh_theo_ids_tran([i for i in lsx_ids if i not in bai_cua])
        bai = self.repo.bai_theo_ids(sorted(set(bai_cua.values())))
        self._gan_nguoi(le, bai, self.repo.lenh_cua_bai([b.id for b in bai]), nguoi_id, boi_id)

    def danh_dau_da_mo(self, lsx: Lsx, user_id: int) -> bool:
        """Người phụ trách mở lệnh ⇒ tắt chấm; lệnh trong bài thì tắt cả bài. True nếu có đổi."""
        ds = self.repo.lenh_cung_bai(lsx.id) or [lsx]
        bay_gio = datetime.now(timezone.utc)
        doi = [x for x in ds if x.nguoi_phu_trach_id == user_id and x.phu_trach_mo_luc is None]
        for x in doi:
            x.phu_trach_mo_luc = bay_gio
        if doi:
            self.repo.commit()
        return bool(doi)
