"""Ghép, rút, tan và lưu bài ghép ngay trong Lệnh sản xuất (spec 2026-12-23 mục 6.1, 6.7).

Đứng trên `BaiGhep2Service` để dùng lại engine số tờ / khâu chuẩn bị giấy / sơ đồ.
Lớp cha giữ phần tính số và sơ đồ; mọi thao tác ghi của người dùng đi qua lớp này.

Quyền "thấy mọi lệnh liên quan" do router gác (cùng cửa `_guard_scope` của lệnh), service không
biết người xem.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError

from ...phan_he import chu_con, chu_he_thong
from ...models.bai_ghep import BaiGhep, BaiGhepThanhVien
from ...models.bai_ghep_cong_doan import BaiGhepCongDoan
from ...models.cong_doan import CongDoan
from ...models.customer import Customer
from ...models.khuon_be import KhuonBe
from ...models.lsx import (
    LB_THUE_NGOAI, LB_TO, TRANG_THAI_SUA_DUOC, TT_NHAP, TT_SAN_SANG, Lsx, LsxCongDoan,
)
from ...models.order import Order
from ...models.purchase import DepartmentPurchaseRequest, YeuCauMuaNguonLenh
from ...models.stock_request import (
    REQ_CANCELLED, REQ_REJECTED, REQ_XUAT, StockRequest, StockRequestLine,
)
from ...models.thue_gia_cong import KIEU_TRON_GOI, TgcViec
from ...models.vat_lieu_kho import GiayNguyen
from ...repositories.thue_gia_cong_repo import ThueGiaCongRepository
from ..bai_ghep_2_service import BaiGhep2Service
from ..bai_ghep_graph import kiem_gop
from ..bai_ghep_service import (
    NHOM_PRINT, TT_DA_LAP_KE_HOACH, TT_DA_PHAT_HANH,
    BaiGhepConflict, BaiGhepError, BaiGhepNotFound, BaiGhepValidationError,
)
from ..chuan_bi_giay import KhoLay, nguon_dan_xuat
from ..kho_giay import chuan_kho
from ..lsx_service import _nhan_kho_lay, can_chot_khuon
from .dong_bo import dong_bo_buoc_chung, khoa_khop, phan_tich


class CanChonNguoi(BaiGhepConflict):
    """Các lệnh đang chọn khác người phụ trách mà chưa nói bài thuộc về ai."""

    def __init__(self, nguoi: list[dict]) -> None:
        super().__init__("Các lệnh đang chọn khác người phụ trách — chọn người phụ trách bài")
        self.nguoi = nguoi


class BaiThieu(BaiGhepConflict):
    """Chưa Sẵn sàng được. `thieu` = `[{ma, chu, lsx_id, step_key}]` để màn bấm tới đúng ô."""

    def __init__(self, thieu: list[dict]) -> None:
        super().__init__("Còn thiếu dữ liệu — bổ sung xong mới đánh dấu sẵn sàng")
        self.thieu = thieu


#: Câu của mã thiếu ở LỆNH CON, nối sau mã lệnh.
_CHU_THIEU_LENH = {
    "khong_co_ptg": "chưa có bài tính giá",
    "thieu_giay": "thiếu loại giấy",
    "thieu_kho": "thiếu kích thước",
    "thieu_kho_nguyen": "thiếu khổ nguyên của giấy",
    "thieu_routing": "chưa có công đoạn",
    "thieu_ngay_giao": "thiếu ngày giao",
    "thieu_bo_phan": "chưa có bộ phận nhận",
    "thieu_khuon": "chưa chọn khuôn",
    "thieu_con_tren_to": "chưa khai Con/tờ",
    "thieu_manh_xa": "chưa có số mảnh xả",
    "thieu_trang_moi_tay": "chưa khai Số trang / Trang mỗi tay",
}


def _muc(ma: str, chu: str, lsx_id: int | None = None, step_key: str | None = None) -> dict:
    return {"ma": ma, "chu": chu, "lsx_id": lsx_id, "step_key": step_key}


class GhepBaiService(BaiGhep2Service):
    _dang_doc_lo = False

    # ---------------------------------------------------------------- nền chung

    def _thanh_vien_cua(self, lsx_ids) -> dict[int, int]:
        """lsx_id → bai_ghep_id đang chứa nó."""
        if not lsx_ids:
            return {}
        return {
            lsx_id: bai_id for lsx_id, bai_id in self.db.execute(
                select(BaiGhepThanhVien.lsx_id, BaiGhepThanhVien.bai_ghep_id)
                .where(BaiGhepThanhVien.lsx_id.in_(list(lsx_ids)))
            ).all()
        }

    def lien_quan(self, lsx_ids: list[int], bai_ghep_id: int | None = None) -> list[int]:
        """Mọi lệnh mà một thao tác chạm tới: lệnh được chọn + lệnh con của bài dính vào.
        Router gác quyền trên đúng tập này, service khoá đúng tập này."""
        ids = {int(i) for i in lsx_ids if i}
        bai_ids = set(self._thanh_vien_cua(ids).values())
        if bai_ghep_id is not None:
            self._get(bai_ghep_id)
            bai_ids.add(int(bai_ghep_id))
        if bai_ids:
            ids.update(self.db.execute(
                select(BaiGhepThanhVien.lsx_id)
                .where(BaiGhepThanhVien.bai_ghep_id.in_(bai_ids))
            ).scalars())
        return sorted(ids)

    def _khoa(self, lsx_ids: list[int], bai_ghep_id: int | None) -> None:
        """Khoá dòng lệnh THEO THỨ TỰ ID rồi mới kiểm: hai người ghép cùng một lệnh thì người sau
        chờ người trước xong và đọc ra trạng thái mới."""
        self.db.execute(
            select(Lsx.id).where(Lsx.id.in_(lsx_ids)).order_by(Lsx.id).with_for_update()
        ).all()
        if bai_ghep_id is not None:
            self.db.execute(
                select(BaiGhep.id).where(BaiGhep.id == bai_ghep_id).with_for_update()
            ).all()
        self.db.expire_all()
        self._quen_bai()

    def _khoa_va_soat(self, lsx_ids, bai_ghep_id: int | None, da_gac: list[int] | None) -> None:
        """Khoá rồi tính lại tập lệnh liên quan. Khác tập router đã gác quyền (hay tập vừa khoá)
        thì dừng: không được thao tác lên lệnh chưa qua cửa quyền."""
        khoa = self.lien_quan(list(lsx_ids), bai_ghep_id)
        self._khoa(khoa, bai_ghep_id)
        try:
            sau = self.lien_quan(list(lsx_ids), bai_ghep_id)
        except BaiGhepNotFound:
            raise BaiGhepConflict("Bài vừa được người khác sửa — tải lại danh sách") from None
        if sau != (khoa if da_gac is None else sorted(da_gac)):
            raise BaiGhepConflict("Bài vừa được người khác sửa — tải lại danh sách")
        # Các bước sau hỏi công đoạn và giấy theo từng bước. Identity map giữ tham chiếu yếu nên phải cầm.
        self._cam = [
            *self.db.execute(select(CongDoan).where(CongDoan.id.in_(
                select(LsxCongDoan.cong_doan_id).where(LsxCongDoan.lsx_id.in_(sau))))).scalars(),
            *self.db.execute(select(GiayNguyen).where(GiayNguyen.id.in_({
                g for (qc,) in self.db.execute(select(Lsx.quy_cach_json).where(Lsx.id.in_(sau)))
                if (g := (qc or {}).get("giay_id"))}))).scalars(),
        ]

    def _quen_bai(self) -> None:
        """Thành viên bài vừa đổi ⇒ quên câu trả lời "lệnh này đang trong bài nào" đã nhớ."""
        self._lsx_svc().__dict__.pop("_ghep_nho", None)

    def _ve_nhap(self, lsxs) -> None:
        for lsx in lsxs:
            lsx.trang_thai = TT_NHAP
            self._lsx_svc()._roi_khay_xep_lich(lsx)

    def _yeu_cau_xuat_con_hieu_luc(self, *, lsx_ids=(), bai_ghep_id: int | None = None):
        """`[(mã yêu cầu, lsx_id)]` — yêu cầu xuất kho chưa huỷ/từ chối. Phiếu xuất luôn đi theo
        một yêu cầu nên soi yêu cầu là đủ."""
        dk = (StockRequestLine.bai_ghep_id == bai_ghep_id if bai_ghep_id is not None
              else StockRequestLine.lsx_id.in_(list(lsx_ids)))
        return self.db.execute(
            select(StockRequest.ma, StockRequestLine.lsx_id)
            .join(StockRequestLine, StockRequestLine.request_id == StockRequest.id)
            .where(dk, StockRequest.loai == REQ_XUAT,
                   StockRequest.trang_thai.notin_((REQ_CANCELLED, REQ_REJECTED)))
            .order_by(StockRequest.ma)
        ).all()

    # ---------------------------------------------------------------- ghép

    def _kiem_ghep_duoc(self, ids: list[int], lsx_map: dict[int, Lsx]) -> None:
        for i in ids:
            if i not in lsx_map:
                raise BaiGhepValidationError(f"LSX #{i} không tồn tại")
        tron_goi = sorted(lsx_map[i].ma for i in self.db.execute(
            select(TgcViec.lsx_id).where(TgcViec.lsx_id.in_(ids), TgcViec.kieu == KIEU_TRON_GOI)
        ).scalars())
        if tron_goi:
            raise BaiGhepValidationError(
                f"{', '.join(tron_goi)} đang thuê gia công trọn gói nên không ghép bài được")
        self._validate_them(ids, lsx_map)
        self._chan_lenh_dang_giu_cho(ids)
        if yc := self._yeu_cau_xuat_con_hieu_luc(lsx_ids=ids):
            ma, lsx_id = yc[0]
            raise BaiGhepConflict(
                f"{lsx_map[lsx_id].ma} đã có yêu cầu xuất kho {ma} còn hiệu lực — "
                "huỷ yêu cầu đó rồi mới ghép")

    def _chon_nguoi(self, lsxs, nguoi_phu_trach_id: int | None, actor, duoc_giao: bool) -> int | None:
        hien = {lsx.nguoi_phu_trach_id for lsx in lsxs}
        if len(hien) == 1:
            return next(iter(hien))
        svc = self._lsx_svc()
        co = {i for i in hien if i}
        ten = svc._user_names(co)
        chon = {i: ten.get(i, f"#{i}") for i in sorted(co)}
        if duoc_giao:
            chon.update({r["id"]: r["ten"] for r in svc.nguoi_lam_lenh_chon_duoc(actor)})
        if nguoi_phu_trach_id is None:
            raise CanChonNguoi([{"id": i, "ten": t} for i, t in chon.items()])
        if nguoi_phu_trach_id not in chon:
            raise BaiGhepValidationError(
                "Người phụ trách bài phải là một trong những người đang phụ trách các lệnh đã chọn")
        return nguoi_phu_trach_id

    def _gan_nguoi(self, bg: BaiGhep, lsxs, nguoi_id: int | None, actor) -> list[int]:
        """Bài và mọi lệnh con cùng một người. Trả các lệnh đã đổi người."""
        bg.nguoi_phu_trach_id = nguoi_id
        doi: list[int] = []
        ten = self._lsx_svc()._user_names({nguoi_id} if nguoi_id else set()).get(nguoi_id)
        bay_gio = datetime.now(timezone.utc)
        for lsx in lsxs:
            if lsx.nguoi_phu_trach_id == nguoi_id:
                continue
            cu = lsx.nguoi_phu_trach_id
            lsx.nguoi_phu_trach_id = nguoi_id
            lsx.giao_luc = bay_gio
            lsx.nguoi_giao_id = actor.id
            lsx.phu_trach_mo_luc = bay_gio if nguoi_id == actor.id else None
            doi.append(lsx.id)
            self.audit.create(
                actor_user_id=actor.id, action="giao_lsx" if cu is None else "giao_lai_lsx",
                target=f"lsx:{lsx.id}", detail=f"Giao theo bài {bg.ma} cho {ten}", commit=False)
        return doi

    @staticmethod
    def _giay_kho_chung(lsxs) -> tuple[int | None, int | None, int | None]:
        """Cùng giấy / cùng khổ in thì điền, khác nhau (hoặc có lệnh chưa khai) thì để trống."""
        giay = {(lsx.quy_cach_json or {}).get("giay_id") for lsx in lsxs}
        kho = {((lsx.quy_cach_json or {}).get("kho_in_dai"),
                (lsx.quy_cach_json or {}).get("kho_in_rong")) for lsx in lsxs}
        dai, rong = next(iter(kho)) if len(kho) == 1 else (None, None)
        if not (dai and rong):
            dai = rong = None
        return (next(iter(giay)) if len(giay) == 1 else None,
                int(dai) if dai else None, int(rong) if rong else None)

    def _chan_vong_in(self, bg: BaiGhep) -> None:
        """Gộp In của mọi lệnh mà sinh vòng (ruột/bìa chờ nhau) thì không cho ghép."""
        theo_khoa: dict[tuple, list[str]] = {}
        for lsx in self._lsx_map(bg).values():
            buoc_in = next((cd for cd in sorted(lsx.cong_doans, key=lambda c: c.thu_tu or 0)
                            if cd.nhom == NHOM_PRINT and cd.cong_doan_id), None)
            if buoc_in is not None:
                theo_khoa.setdefault(khoa_khop(lsx, buoc_in), []).append(buoc_in.step_key)
        nhom = [ks for ks in theo_khoa.values() if len(ks) >= 2]
        if not nhom:
            return
        buocs, canhs = self._do_thi_cua(bg)
        if vong := kiem_gop(buocs, canhs, [*self._nhom_hien_co(bg), *nhom]):
            theo_buoc = {b.key: b.lsx_ma for b in buocs}
            ma = sorted({theo_buoc[k] for c in vong.nhan_chung for k in (c.truoc, c.sau)
                         if k in theo_buoc})
            raise BaiGhepConflict(
                f"{', '.join(ma)} phụ thuộc nhau nên không in chung được. {vong.thong_diep}")

    def ghep(self, *, lsx_ids: list[int], bai_ghep_id: int | None,
             nguoi_phu_trach_id: int | None, actor, duoc_giao: bool,
             da_gac: list[int] | None = None) -> tuple[BaiGhep, list[int]]:
        """Trả `(bài, các lệnh vừa đổi người phụ trách)`."""
        chon = list(dict.fromkeys(int(i) for i in lsx_ids if i))
        if not chon:
            raise BaiGhepValidationError("Chưa chọn lệnh nào")
        try:
            self._khoa_va_soat(chon, bai_ghep_id, da_gac)
            trong = self._thanh_vien_cua(chon)
            # Lệnh đang ở bài khác với bài được tick (hoặc không tick bài nào) — người bấm đang nhìn
            # danh sách cũ, không tự thêm vào bài đó.
            for i in chon:
                if i in trong and trong[i] != bai_ghep_id:
                    raise BaiGhepConflict(
                        f"{self.db.get(Lsx, i).ma} đã nằm trong {self.db.get(BaiGhep, trong[i]).ma}"
                        " — tải lại danh sách")
            bg = self._get(bai_ghep_id) if bai_ghep_id is not None else None
            moi = [i for i in chon if i not in trong]
            if not moi:
                raise BaiGhepValidationError("Các lệnh đã chọn đều đã nằm trong bài")
            if bg is None and len(moi) < 2:
                raise BaiGhepValidationError("Chọn ít nhất 2 lệnh để ghép")
            if bg is not None:
                self._chan_da_lap(bg)
                self._chan_dang_giu_cho(bg)
            cu = [tv.lsx_id for tv in bg.thanh_viens] if bg is not None else []
            lsx_map = self.repo.lsx_by_ids(cu + moi)
            self._kiem_ghep_duoc(moi, lsx_map)
            lsxs = [lsx_map[i] for i in cu + moi]
            nguoi = self._chon_nguoi(lsxs, nguoi_phu_trach_id, actor, duoc_giao)

            tao_moi = bg is None
            if tao_moi:
                ma = self.sequence.generate_code("bai_ghep")
                giay_id, dai, rong = self._giay_kho_chung(lsxs)
                bg = BaiGhep(
                    ma=ma, ten=f"Bài ghép {ma}", is_rush=any(bool(x.is_rush) for x in lsxs),
                    trang_thai=TT_NHAP, created_by=actor.id,
                    giay_id=giay_id, kho_in_dai=dai, kho_in_rong=rong,
                )
            for i in moi:
                # Con trên tờ để TRỐNG (0) cho người bình bài khai, không lấy `lsx.so_con`.
                bg.thanh_viens.append(BaiGhepThanhVien(lsx_id=i, so_con_tren_to=0))
            if tao_moi:
                self.repo.add(bg)
            self.db.flush()
            self._quen_bai()
            doi_nguoi = self._gan_nguoi(bg, lsxs, nguoi, actor)
            bg.trang_thai = TT_NHAP
            bg.updated_at = datetime.now(timezone.utc)
            self._ve_nhap(lsxs)
            self._chan_vong_in(bg)
            self._dong_bo(bg, actor)
            ten_lenh = ", ".join(lsx_map[i].ma for i in moi)
            self.audit.create(
                actor_user_id=actor.id, action="tao_bai_ghep" if tao_moi else "them_thanh_vien",
                target=f"bai_ghep:{bg.id}",
                detail=(f"Ghép bài {bg.ma} từ {ten_lenh}" if tao_moi
                        else f"Thêm {ten_lenh} vào {bg.ma}"),
                commit=False,
            )
            self.repo.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise BaiGhepConflict(
                "Có lệnh vừa được ghép ở nơi khác — tải lại danh sách rồi thử lại") from exc
        except BaiGhepError:
            self.db.rollback()
            raise
        return self._get(bg.id), doi_nguoi

    def _dong_bo(self, bg: BaiGhep, actor, *, chon_lai: bool = True) -> None:
        """Dựng lại phần chạy chung sau khi thành viên / giấy / routing đổi. KHÔNG commit.

        `chon_lai` = chọn lại nguồn giấy theo tồn; sửa routing lệnh thì không (giấy không đổi)."""
        dong_bo_buoc_chung(self, bg, self._lsx_map(bg), actor=actor)
        self._dung_khau_chuan_bi_bai(bg, chon_lai=chon_lai)
        self._sap_lai_thu_tu(bg)
        self._tinh_lai(bg)

    def dong_bo_sau_routing(self, bg: BaiGhep, actor) -> None:
        """Cửa cho `LsxService`: routing hoặc kiểu in của một lệnh con vừa đổi. KHÔNG commit."""
        self.db.flush()
        self._dong_bo(bg, actor, chon_lai=False)

    def _thieu_buoc_chung(self, c: BaiGhepCongDoan) -> list[str]:
        """Bước chung không cần máy — chỉ thiếu khi chưa có bộ phận nhận (trừ thuê ngoài)."""
        if c.loai_buoc != LB_THUE_NGOAI and not c.department_id:
            return ["Chưa chọn bộ phận"]
        return []

    # ---------------------------------------------------------------- trạng thái (spec 6.6)

    @contextmanager
    def _doc_lo(self, bg: BaiGhep):
        """Nạp lô những thứ hỏi theo từng lệnh, từng bước của bài. Trong khối này chỉ ĐỌC."""
        if self._dang_doc_lo:
            yield
            return
        lsxs = list(self._lsx_map(bg).values())
        ids = [x.id for x in lsxs]
        svc = self._lsx_svc()
        self.nap_truoc([bg.id], ids)
        svc.nap_kiem_thieu(lsxs, self._gop_nap[bg.id])
        self._dang_doc_lo = True
        try:
            yield
        finally:
            self._dang_doc_lo = False
            self._chung_nap = self._gop_nap = None
            svc._ghep_nap = None
            svc.bo_kiem_thieu()

    def thieu_day_du(self, bg: BaiGhep, kq=None) -> list[dict]:
        """Mọi thứ còn chặn Sẵn sàng: của bài, của bước làm chung, rồi của từng lệnh con."""
        with self._doc_lo(bg):
            return self._thieu_day_du(bg, kq)

    def _thieu_day_du(self, bg: BaiGhep, kq=None) -> list[dict]:
        lsx_map = self._lsx_map(bg)
        ra: list[dict] = []
        if len(bg.thanh_viens) < 2:
            ra.append(_muc("thieu_thanh_vien", "Cần ít nhất 2 lệnh"))
        if not bg.giay_id:
            ra.append(_muc("thieu_giay", "Chưa chọn giấy chạy chung"))
        if not (bg.kho_in_dai and bg.kho_in_rong):
            ra.append(_muc("thieu_kho_in", "Chưa có khổ tờ in chung"))
        for tv in bg.thanh_viens:
            if int(tv.so_con_tren_to or 0) <= 0 and tv.lsx_id in lsx_map:
                ra.append(_muc("thieu_ups", f"{lsx_map[tv.lsx_id].ma} chưa khai số {chu_con()}/tờ", tv.lsx_id))
        kq = kq or phan_tich(self, bg, lsx_map)
        theo_ma = {lsx.ma: lsx.id for lsx in lsx_map.values()}
        if kq.loi_in:
            ra.append(_muc("khong_in_chung", kq.loi_in))
        ra += [_muc("het_o_in", f"{ma} chưa có công đoạn sau In để tách hàng", theo_ma.get(ma))
               for ma in kq.het_o_in]
        ra += self._thieu_o_buoc_chung(bg)
        svc = self._lsx_svc()
        for tv in bg.thanh_viens:
            lsx = lsx_map.get(tv.lsx_id)
            if lsx is None:
                continue
            ma_thieu, buoc = svc.kiem_thieu(lsx)
            theo_id = {cd.id: cd for cd in lsx.cong_doans}
            for ma in ma_thieu:
                cau = chu_he_thong(_CHU_THIEU_LENH.get(ma, ma))
                if ma not in buoc:
                    ra.append(_muc(ma, f"{lsx.ma} {cau}", lsx.id))
                    continue
                ra += [_muc(ma, f"{lsx.ma} bước {theo_id[i].ten} {cau}", lsx.id, theo_id[i].step_key)
                       for i in buoc[ma]]
        return ra

    def _thieu_o_buoc_chung(self, bg: BaiGhep) -> list[dict]:
        chungs = self._buoc_chungs(bg)
        cd_ids = {c.cong_doan_id for c in chungs if c.cong_doan_id}
        cong_doan = {
            x.id: x for x in self.db.execute(
                select(CongDoan).where(CongDoan.id.in_(cd_ids))).scalars()
        } if cd_ids else {}
        ra: list[dict] = []
        for c in chungs:
            if c.loai_buoc == LB_THUE_NGOAI:
                continue
            if not c.department_id:
                ra.append(_muc("thieu_bo_phan_chung", f"Bước chung {c.ten} chưa có bộ phận nhận",
                               step_key=c.step_key))
            cd = cong_doan.get(c.cong_doan_id)
            if cd is not None and can_chot_khuon(cd.requires_tooling, cd.tooling_types) and not c.khuon_ids:
                ra.append(_muc("thieu_khuon_chung", f"Bước chung {c.ten} chưa chọn khuôn",
                               step_key=c.step_key))
        return ra

    def theo_bai(self, bg: BaiGhep) -> None:
        """Sau một thay đổi dữ liệu: bài Sẵn sàng mà phát sinh thiếu thì cả bài về Nháp; lệnh con luôn
        cùng trạng thái với bài. KHÔNG commit."""
        if bg.trang_thai not in (TT_NHAP, TT_SAN_SANG):
            return
        self.db.flush()
        if bg.trang_thai == TT_SAN_SANG and self.thieu_day_du(bg):
            bg.trang_thai = TT_NHAP
        self._dong_trang_thai(bg)

    def _dong_trang_thai(self, bg: BaiGhep) -> None:
        for lsx in self._lsx_map(bg).values():
            if lsx.trang_thai in TRANG_THAI_SUA_DUOC:
                lsx.trang_thai = bg.trang_thai
                self._lsx_svc()._roi_khay_xep_lich(lsx)

    def doi_trang_thai(self, *, bai_ghep_id: int, trang_thai: str, actor,
                       da_gac: list[int] | None = None) -> BaiGhep:
        """Sẵn sàng / Mở lại để sửa: đổi CẢ bài và mọi lệnh con một lượt. Đồng bộ phần chung trước rồi
        mới kiểm thiếu."""
        if trang_thai not in (TT_NHAP, TT_SAN_SANG):
            raise BaiGhepValidationError("Trạng thái không hợp lệ")
        try:
            self._khoa_va_soat([], bai_ghep_id, da_gac)
            bg = self._get(bai_ghep_id)
            self._chan_da_lap(bg)
            # Đang giữ chỗ thì số của bài không được đổi — không đồng bộ lại.
            if not bg.giu_cho_bat:
                self._dong_bo(bg, actor, chon_lai=False)
                self.db.flush()
            if trang_thai == TT_SAN_SANG and (thieu := self.thieu_day_du(bg)):
                bg.trang_thai = TT_NHAP
                self._dong_trang_thai(bg)
                self.repo.commit()    # giữ phần vừa đồng bộ: danh sách thiếu trỏ vào bước của nó
                raise BaiThieu(thieu)
            bg.trang_thai = trang_thai
            bg.updated_at = datetime.now(timezone.utc)
            self._dong_trang_thai(bg)
            self.audit.create(
                actor_user_id=actor.id, action="bai_ghep_trang_thai", target=f"bai_ghep:{bg.id}",
                detail=f"Bài ghép {bg.ma} → {'Sẵn sàng' if trang_thai == TT_SAN_SANG else 'Nháp'}",
                commit=False)
            self.repo.commit()
        except BaiGhepError:
            self.db.rollback()
            raise
        return self._get(bai_ghep_id)

    # ---------------------------------------------------------------- bước chung

    def _buoc_cua(self, bg: BaiGhep, step_key: str) -> BaiGhepCongDoan:
        chung = next((c for c in self._buoc_chungs(bg) if c.step_key == step_key), None)
        if chung is None:
            raise BaiGhepNotFound("Không tìm thấy bước chung")
        return chung

    def sua_buoc(self, *, bai_ghep_id: int, step_key: str, data: dict, actor,
                 da_gac: list[int] | None = None) -> BaiGhep:
        """Bộ phận, giờ kế hoạch, ghi chú, vật tư, khuôn của một bước làm chung."""
        try:
            self._khoa_va_soat([], bai_ghep_id, da_gac)
            bg = self._get(bai_ghep_id)
            self._chan_da_lap(bg)
            self._kiem_moc(bg, data)
            self._chan_dang_giu_cho(bg)
            chung = self._buoc_cua(bg, step_key)
            cd_obj = self.db.get(CongDoan, chung.cong_doan_id) if chung.cong_doan_id else None
            if "department_id" in data and data["department_id"] != chung.department_id:
                self._kiem_bo_phan(chung, cd_obj, data["department_id"])
                chung.department_id = data["department_id"]
            if "so_gio_ke_hoach" in data:
                chung.so_gio_ke_hoach = data["so_gio_ke_hoach"] or 0
            if "ghi_chu" in data:
                chung.ghi_chu = data["ghi_chu"]
            if data.get("vat_tus") is not None:
                self._thay_vat_tu_chung(chung, data["vat_tus"])
            if data.get("khuon_be_ids") is not None:
                self._dat_khuon(chung, cd_obj, data["khuon_be_ids"])
            if chung.loai_buoc == LB_TO:
                chung.so_luot_chay = 1
            bg.updated_at = datetime.now(timezone.utc)
            self.db.flush()
            self._ap_so_luong_chung(bg)
            self.theo_bai(bg)
            self.audit.create(
                actor_user_id=actor.id, action="ke_hoach_buoc_chung",
                target=f"bai_ghep:{bg.id}", detail=f'Cập nhật bước "{chung.ten}" của {bg.ma}',
                commit=False)
            self.repo.commit()
        except BaiGhepError:
            self.db.rollback()
            raise
        return self._get(bai_ghep_id)

    def _kiem_bo_phan(self, chung, cd_obj, department_id: int | None) -> None:
        """Cùng luật bộ phận nhận của bước lệnh (`LsxService.replace_routing`)."""
        if department_id is None or chung.loai_buoc == LB_THUE_NGOAI:
            if department_id is not None:
                raise BaiGhepValidationError("Bước thuê ngoài không chọn bộ phận")
            return
        if cd_obj is None or not cd_obj.department_ids:
            return
        chon = {u["id"] for u in self._lsx_svc().ung_vien_bo_phan(cd_obj)}
        if (department_id not in chon) if chon else (department_id not in cd_obj.department_ids):
            raise BaiGhepValidationError(
                f'Bộ phận đã chọn không làm công đoạn "{cd_obj.ten}" — chọn một trong các bộ phận '
                "có nhóm tick ở danh mục Công đoạn.")

    def _dat_khuon(self, chung, cd_obj, ids: list[int]) -> None:
        ids = [int(i) for i in ids]
        if len(ids) != len(set(ids)):
            raise BaiGhepValidationError("Một khuôn không được chọn trùng trong cùng một bước")
        loai_cua = dict(self.db.execute(
            select(KhuonBe.id, KhuonBe.loai).where(KhuonBe.id.in_(ids))).all()) if ids else {}
        hop = set(cd_obj.tooling_types or []) if cd_obj is not None else set()
        for i in ids:
            if i not in loai_cua:
                raise BaiGhepValidationError(
                    f"Khuôn #{i} không tồn tại — chọn lại khuôn trong danh sách.")
            if hop and loai_cua[i] not in hop and i not in chung.khuon_ids:
                raise BaiGhepValidationError(
                    f'Khuôn đã chọn không đúng loại của công đoạn "{cd_obj.ten}"')
        chung.dat_khuons(ids)

    def khuon_chon_duoc(self, bg: BaiGhep, *, loai: list[str], dang_chon: list[int]) -> list[dict]:
        """Khuôn của MỌI khách có lệnh trong bài và khuôn không gắn khách, đúng loại."""
        order_ids = {x.order_id for x in self._lsx_map(bg).values()}
        khach = list(self.db.execute(
            select(Customer.id).join(Order, Order.customer_id == Customer.id)
            .where(Order.id.in_(order_ids))).scalars())
        dk = [KhuonBe.active.is_(True),
              KhuonBe.khach_hang_id.in_(khach) | KhuonBe.khach_hang_id.is_(None)]
        if loai:
            dk.append(KhuonBe.loai.in_(loai))
        rows = list(self.db.execute(select(KhuonBe).where(*dk).order_by(KhuonBe.ma)).scalars())
        co = {k.id for k in rows}
        giu = [cu for i in dang_chon if i not in co and (cu := self.db.get(KhuonBe, i)) is not None]
        return [
            {"id": k.id, "ma": k.ma, "ten": k.ten, "loai": k.loai,
             "dai_cm": None if k.dai_cm is None else float(k.dai_cm),
             "rong_cm": None if k.rong_cm is None else float(k.rong_cm)}
            for k in giu + rows
        ]

    # ---------------------------------------------------------------- rút / tan

    def rut(self, *, bai_ghep_id: int, lsx_id: int, actor,
            da_gac: list[int] | None = None) -> dict:
        try:
            self._khoa_va_soat([], bai_ghep_id, da_gac)
            bg = self._get(bai_ghep_id)
            tv = next((t for t in bg.thanh_viens if t.lsx_id == lsx_id), None)
            if tv is None:
                raise BaiGhepNotFound("Lệnh không nằm trong bài này")
            viecs = self._chan_rut(bg)

            ma_bai = bg.ma
            con_lai = [t.lsx_id for t in bg.thanh_viens if t.lsx_id != lsx_id]
            da_tan = len(con_lai) < 2
            ma_mua = sorted(set(self.db.execute(
                select(DepartmentPurchaseRequest.code)
                .join(YeuCauMuaNguonLenh,
                      YeuCauMuaNguonLenh.department_request_id == DepartmentPurchaseRequest.id)
                .where(YeuCauMuaNguonLenh.bai_ghep_id == bg.id)
            ).scalars()))
            roi = [lsx_id] + (con_lai if da_tan else [])
            bg.thanh_viens.remove(tv)
            self.db.flush()
            self._quen_bai()
            self._go_lop_de(bg, lsx_id)
            if da_tan:
                for viec in viecs:
                    self.db.delete(viec)
                self.db.flush()
                self.repo.delete(bg)
                self.db.flush()
                self._quen_bai()
            else:
                bg.trang_thai = TT_NHAP
                bg.updated_at = datetime.now(timezone.utc)
            self._tinh_lai_lenh(None if da_tan else bg, roi)
            self._tra_khau_rieng(roi)
            lsx_map = self.repo.lsx_by_ids(roi + con_lai)
            self._ve_nhap(lsx_map.values())
            if not da_tan:
                self._dong_bo(bg, actor)

            duoi = f". Phiếu mua liên quan: {', '.join(ma_mua)}" if ma_mua else ""
            self.audit.create(
                actor_user_id=actor.id, action="bo_thanh_vien", target=f"bai_ghep:{bai_ghep_id}",
                detail=f"Rút {lsx_map[lsx_id].ma} khỏi {ma_bai}{duoi if not da_tan else ''}",
                commit=False)
            if da_tan:
                self.audit.create(
                    actor_user_id=actor.id, action="xoa_bai_ghep",
                    target=f"bai_ghep:{bai_ghep_id}",
                    detail=f"Bài {ma_bai} chỉ còn một lệnh nên đã tan{duoi}", commit=False)
            # Lệnh đã rời bài thì nhật ký của lệnh không còn gom dòng của bài: ghi một dòng ở chính lệnh.
            for i in roi:
                self.audit.create(
                    actor_user_id=actor.id, action="bo_thanh_vien", target=f"lsx:{i}",
                    detail=(f"Rút khỏi {ma_bai}" if i == lsx_id
                            else f"Ra khỏi {ma_bai} vì bài đã tan"), commit=False)
            self.repo.commit()
        except BaiGhepError:
            self.db.rollback()
            raise
        return {"da_tan": da_tan, "ma_bai": ma_bai}

    def _chan_rut(self, bg: BaiGhep) -> list[TgcViec]:
        """Bốn lý do không rút/tan được. Trả việc thuê ngoài chưa đặt đơn để dọn khi bài tan."""
        self._chan_dang_giu_cho(bg)
        if bg.trang_thai == TT_DA_PHAT_HANH:
            raise BaiGhepConflict(
                f"Bài {bg.ma} đã phát hành — thu hồi ở Xếp lịch trước rồi mới rút lệnh")
        if bg.trang_thai == TT_DA_LAP_KE_HOACH:
            raise BaiGhepConflict(
                f"Bài {bg.ma} đang trong kế hoạch — gỡ ở Xếp lịch trước rồi mới rút lệnh")
        if yc := self._yeu_cau_xuat_con_hieu_luc(bai_ghep_id=bg.id):
            so = ", ".join(sorted({ma for ma, _ in yc}))
            raise BaiGhepConflict(
                f"Bài {bg.ma} đã có yêu cầu xuất kho {so} còn hiệu lực — huỷ yêu cầu đó trước")
        tgc = ThueGiaCongRepository(self.db)
        viecs = tgc.viec_cua_bai_ghep(bg.id)
        if dat := tgc.dong_song_cua_viec([v.id for v in viecs]):
            raise BaiGhepConflict(
                f"Việc thuê ngoài của bài {bg.ma} đang nằm trong đơn gia công "
                f"{', '.join(sorted(set(dat.values())))} — huỷ dòng đơn trước")
        return viecs

    # ---------------------------------------------------------------- một nút lưu

    _LUU_THANG = ("giay_id", "kho_in_dai", "kho_in_rong", "ghi_chu", "tach_sau_cong_doan_id")
    _DOI_PHAN_CHUNG = {"giay_id", "kho_in_dai", "kho_in_rong", "tach_sau_cong_doan_id"}

    @staticmethod
    def _kiem_moc(bg: BaiGhep, data: dict) -> None:
        """Hai người cùng mở trang bài: người lưu sau phải tải lại."""
        moc = data.get("updated_at")
        if moc is not None and _utc(moc) != _utc(bg.updated_at):
            raise BaiGhepConflict(f"Bài {bg.ma} vừa được người khác sửa — tải lại rồi lưu lại")

    def luu(self, *, bai_ghep_id: int, data: dict, actor,
            da_gac: list[int] | None = None) -> BaiGhep:
        try:
            self._khoa_va_soat([], bai_ghep_id, da_gac)
            bg = self._get(bai_ghep_id)
            self._chan_da_lap(bg)
            self._kiem_moc(bg, data)
            doi_so = self._DOI_PHAN_CHUNG | {"so_con", "giay_kho"}
            if doi_so & set(data):
                self._chan_dang_giu_cho(bg)
            kho_cu = self.kho_lay_bai(bg)
            con_cu = {tv.lsx_id: tv.so_con_tren_to for tv in bg.thanh_viens}
            self._ap_du_lieu(bg, data, actor)
            bg.updated_at = datetime.now(timezone.utc)
            self.db.flush()
            self.theo_bai(bg)
            cau = f"Cập nhật bài ghép {bg.ma}"
            doi_con = [(tv.lsx_id, con_cu.get(tv.lsx_id), tv.so_con_tren_to) for tv in bg.thanh_viens
                       if con_cu.get(tv.lsx_id) != tv.so_con_tren_to]
            if doi_con:
                lsx_map = self._lsx_map(bg)
                cau += f". {chu_con(hoa=True)} trên tờ: " + ", ".join(
                    f"{lsx_map[i].ma} {cu or 'trống'} → {moi or 'trống'}" for i, cu, moi in doi_con)
            if (kho_moi := self.kho_lay_bai(bg)) != kho_cu:
                cau += f". Giấy lấy kho: {_nhan_kho_lay(kho_cu)} → {_nhan_kho_lay(kho_moi)}"
            self.audit.create(
                actor_user_id=actor.id, action="sua_bai_ghep", target=f"bai_ghep:{bg.id}",
                detail=cau, commit=False)
            self.repo.commit()
        except BaiGhepError:
            self.db.rollback()
            raise
        return self._get(bai_ghep_id)

    def _ap_du_lieu(self, bg: BaiGhep, data: dict, actor) -> None:
        """Ghi các ô của trang bài lên đối tượng rồi dựng lại phần chung. KHÔNG commit.

        Dùng chung cho Lưu và Tính thử, để số xem trước đúng bằng số sau khi lưu."""
        doi_chung = any(f in data and data[f] != getattr(bg, f) for f in self._DOI_PHAN_CHUNG)
        if (moc_tach := data.get("tach_sau_cong_doan_id")) is not None:
            hop = {d["cong_doan_id"] for d in phan_tich(self, bg, self._lsx_map(bg)).doan_chung}
            if moc_tach not in hop:
                raise BaiGhepValidationError(
                    "Công đoạn này không còn khớp ở mọi lệnh nên không tách sau được")
        for field in self._LUU_THANG:
            if field in data:
                setattr(bg, field, data[field])
        doi_con = False
        theo_lsx = {tv.lsx_id: tv for tv in bg.thanh_viens}
        for dong in data.get("so_con") or []:
            tv = theo_lsx.get(dong["lsx_id"])
            if tv is None:
                raise BaiGhepValidationError("Có lệnh không nằm trong bài — tải lại trang")
            if tv.so_con_tren_to != dong["so_con_tren_to"]:
                tv.so_con_tren_to = dong["so_con_tren_to"]
                doi_con = True
        self.db.flush()
        if "giay_kho" in data:
            self._chon_tay_kho(bg, data["giay_kho"])
        # Bài nháp: mọi lần ghi đều đưa bước chung về đúng luật đang hiện trên trang.
        if doi_chung or (bg.trang_thai == TT_NHAP and not bg.giu_cho_bat):
            self._dong_bo(bg, actor, chon_lai=doi_chung)
        elif doi_con:
            self._tinh_lai(bg)

    def _chon_tay_kho(self, bg: BaiGhep, chon: dict | None) -> None:
        """Người chọn khổ lấy kho (`{rong, dai}`, cuộn `dai` = 0); null = về phương án điểm cao nhất."""
        if bg.trang_thai != TT_NHAP:
            raise BaiGhepConflict(f"Bài {bg.ma} không còn ở trạng thái nháp — không đổi giấy lấy kho.")
        if chon is None:
            bg.giay_kho_tay = False
            return
        dv = self.dau_vao_giay_bai(bg, self._lsx_map(bg))
        if dv is None or not all(dv.kho_in):
            raise BaiGhepValidationError("Bài chưa có giấy hoặc khổ tờ in — không có gì để chọn.")
        kho = (KhoLay("to", *chuan_kho(chon["rong"], chon["dai"])) if chon["dai"]
               else KhoLay("cuon", chon["rong"], 0))
        if kho == self.kho_lay_bai(bg) and bg.giay_kho_tay:
            return
        if kho not in [p.kho for p in self.phuong_an_giay_bai(dv)]:
            raise BaiGhepValidationError("Khổ này không còn trong danh sách phương án — tải lại để chọn lại.")
        bg.giay_kho_rong, bg.giay_kho_dai, bg.giay_kho_tay = kho.rong, kho.dai, True
        bg.nguon_giay = nguon_dan_xuat(kho, dv.kho_in)
        self.db.flush()

    def tinh_thu(self, *, bai_ghep_id: int, data: dict, actor, dong_goi):
        """Số của bài nếu lưu các ô đang gõ. Chạy đúng đường của Lưu rồi HOÀN TÁC, không ghi gì.

        `dong_goi(chi_tiet, so_do)` phải dựng xong kết quả trước khi hoàn tác."""
        def _cam(_session):
            raise RuntimeError("Tính thử không được ghi dữ liệu")

        event.listen(self.db, "before_commit", _cam)
        try:
            bg = self._get(bai_ghep_id)
            moc = bg.updated_at
            if bg.trang_thai == TT_NHAP and not bg.giu_cho_bat:
                self._ap_du_lieu(bg, data, actor)
                self.db.flush()
            chi_tiet = self.detail_dict(bg)
            chi_tiet["updated_at"] = moc
            return dong_goi(chi_tiet, self.so_do(bg))
        finally:
            self.db.rollback()
            event.remove(self.db, "before_commit", _cam)
            self._quen_bai()

    def detail_dict(self, bg: BaiGhep) -> dict:
        with self._doc_lo(bg):
            return self._detail_dict(bg)

    def _detail_dict(self, bg: BaiGhep) -> dict:
        row = super().detail_dict(bg)
        row["updated_at"] = bg.updated_at
        row["giu_cho_bat"] = bool(bg.giu_cho_bat)
        row["giay_kho_tay"] = bool(bg.giay_kho_tay)
        row["vat_lieu"] = self.vat_lieu_bai(bg)
        row["tach_sau_cong_doan_id"] = bg.tach_sau_cong_doan_id
        kq = phan_tich(self, bg, self._lsx_map(bg))
        row["doan_chung"] = kq.doan_chung
        row["tach_tu_dong"] = kq.tu_dong
        row["loi_in"] = kq.loi_in
        row["thieu_chu"] = kq.thieu_chu
        row["thieu"] = self.thieu_day_du(bg, kq)
        return row

    def so_do(self, bg: BaiGhep) -> dict:
        """Thêm nguồn hai ô chọn của bước chung: bộ phận nhận được, loại khuôn bước cần."""
        with self._doc_lo(bg):
            return self._so_do(bg)

    def _so_do(self, bg: BaiGhep) -> dict:
        sd = super().so_do(bg)
        svc = self._lsx_svc()
        khuon = svc._khuon_map({i for g in sd["gop"] for i in g["khuon_ids"]})
        for g in sd["gop"]:
            g["khuons"] = [khuon[i] for i in g["khuon_ids"] if i in khuon]
            cd = self.db.get(CongDoan, g["cong_doan_id"]) if g["cong_doan_id"] else None
            g["bo_phan_chon"] = svc.ung_vien_bo_phan(cd)
            g["requires_tooling"] = bool(cd and can_chot_khuon(cd.requires_tooling, cd.tooling_types))
            g["tooling_types"] = list(cd.tooling_types or []) if cd else []
        return sd


def _utc(moc: datetime) -> datetime:
    """SQLite trả mốc không múi giờ, Postgres trả có — quy về một kiểu để so."""
    return moc.astimezone(timezone.utc).replace(tzinfo=None) if moc.tzinfo else moc
