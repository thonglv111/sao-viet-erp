"""Máy sinh việc và thao tác của người (bản gốc `server/assignment/service.ts`). Không commit.

`dong_bo` đo lại các chứng từ nguồn vừa đổi: sinh việc, cập nhật, tự xong, mở lại, hủy. Không service
nghiệp vụ nào gọi nó; `nghe.py` gọi ngay trước commit.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ... import audit_context
from ...phan_he import chia_viec_bat
from ...models.phan_viec import (
    CACH_AI_RANH, CACH_CHIA, CACH_MOT_NGUOI, VIEC_CHO, VIEC_DA_GIAO, VIEC_HUY, VIEC_XONG,
    PhanViec, PhanViecNhan,
)
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.duyet_repo import DuyetRepository
from ...repositories.phan_viec_repo import PhanViecRepository
from ..duyet.nguon import ToChuc
from . import thong_bao
from .khau import ConLai, Khau, khau_dang_dung, khau_theo_khoa

_DANG_MO = (VIEC_CHO, VIEC_DA_GIAO)


class LoiPhanViec(Exception):
    """`ma`: khong_thay, da_co_nguoi_nhan, khong_duoc, da_dong, thieu_ly_do, nguoi_khong_hop_le,
    dong_khong_hop_le."""

    def __init__(self, ma: str, thong_diep: str) -> None:
        super().__init__(thong_diep)
        self.ma = ma


def _bay_gio() -> datetime:
    return datetime.now(timezone.utc)


def _kieu_hang(n: PhanViecNhan | None) -> str:
    """Việc chưa có người vào hàng nào. Phần chia việc ẩn thì mọi vai đều "ai rảnh thì nhận"."""
    if not chia_viec_bat():
        return CACH_AI_RANH
    return CACH_AI_RANH if n is not None and n.cach == CACH_AI_RANH else CACH_CHIA


class _May:
    def __init__(self, db: Session, actor_id: int | None = None) -> None:
        self.db, self.repo, self.actor_id = db, PhanViecRepository(db), actor_id
        self.luc = _bay_gio()
        self._to_chuc: ToChuc | None = None
        self._vet: list[tuple] = []
        self._so: dict[int, tuple] = {}

    def nho_so(self, v: PhanViec, do: ConLai) -> None:
        cua = v.dong_ids
        con = sum(do.dong.get(d, 0) for d in cua) if cua else do.con
        da = None if do.da is None else sum(x for d, x in do.da.items() if not cua or d in cua)
        # Đơn vị của các món còn lại; xong hết thì của mọi món. Lẫn nhiều đơn vị thì để trống.
        mo = [d for d, x in do.dong.items() if x > 0 and (not cua or d in cua)]
        don_vi = {do.dvt.get(d) for d in (mo or cua or do.dvt)}
        self._so[v.id] = (con, do.tien, da, don_vi.pop() if len(don_vi) == 1 else None)

    def ket(self) -> None:
        """Ghi số còn lại và lịch sử đã gom trong lượt."""
        self.repo.ghi_so(self._so)
        self._so = {}
        self.ghi_lich_su()

    # --- lịch sử -------------------------------------------------------------------------------

    def vet(self, v: PhanViec, hanh_dong: str, mau: str, *nguoi: int, cu: int | None = None,
            ly_do: str | None = None) -> None:
        """Một dòng lịch sử, kèm tin chuông; `{0}` trong `mau` là tên người thứ nhất của `nguoi`. `cu` là
        người vừa mất việc này."""
        self._vet.append((v, hanh_dong, mau, list(nguoi), cu, ly_do))

    def ghi_lich_su(self) -> None:
        if not self._vet:
            return
        ten = self.repo.ten_nguoi([i for x in self._vet for i in x[3]])
        ai = self.actor_id if self.actor_id is not None else audit_context.nguoi()
        AuditLogRepository(self.db).create_many([
            {"actor_user_id": ai, "action": hanh_dong, "target": f"phan_viec:{v.id}",
             "detail": mau.format(*(ten.get(i, "người đã xóa") for i in ds))}
            for v, hanh_dong, mau, ds, _cu, _ly_do in self._vet])
        thong_bao.theo_vet(self.db, [(x[0], x[1], x[4], x[5], x[3]) for x in self._vet], ai)
        self._vet.clear()

    def _noi_toi(self, v: PhanViec) -> tuple[str, list[int]]:
        return ("giao cho {0}", [v.nguoi_id]) if v.nguoi_id is not None else ("vào hàng chờ", [])

    # --- giá trị của một lần việc đổi chỗ ------------------------------------------------------

    def _han(self, ban_id: int | None, cot: str) -> dict:
        gio = self.repo.noi_dung_ban(ban_id).get(cot)
        return {"han_luc": self.luc + timedelta(hours=gio) if gio else None,
                "bao_tiep_luc": self.luc + timedelta(hours=2 * gio) if gio else None,
                "nhac_luc": None, "bao_cap_tren_luc": None}

    def vao_hang(self, v: PhanViec, vai_id: int | None, kieu: str) -> dict:
        return {"trang_thai": VIEC_CHO, "vai_id": vai_id, "hang_cho": kieu, "nguoi_id": None,
                "nguoi_giao_id": None, "giao_luc": None, "xong_luc": None, "nguoi_xong_id": None, "huy_luc": None,
                "seq": (v.seq or 0) + 1, **self._han(v.khau_ban_id, "han_chia_gio" if chia_viec_bat() else None)}

    def giao(self, v: PhanViec, nguoi_id: int, vai_id: int | None) -> dict:
        return {"trang_thai": VIEC_DA_GIAO, "vai_id": vai_id, "hang_cho": None, "nguoi_id": nguoi_id,
                "nguoi_giao_id": self.actor_id, "giao_luc": self.luc,
                "xong_luc": None, "nguoi_xong_id": None, "huy_luc": None, "seq": (v.seq or 0) + 1,
                **self._han(v.khau_ban_id, "han_lam_gio")}

    def dong(self, v: PhanViec, trang_thai: str) -> dict:
        moc = ({"xong_luc": self.luc, "nguoi_xong_id": v.nguoi_id} if trang_thai == VIEC_XONG
               else {"huy_luc": self.luc})
        return {"trang_thai": trang_thai, "hang_cho": None, "han_luc": None, "bao_tiep_luc": None,
                "seq": v.seq + 1, **moc}

    @staticmethod
    def ap(v: PhanViec, gia_tri: dict) -> None:
        for cot, x in gia_tri.items():
            setattr(v, cot, x)

    # --- ai nhận -------------------------------------------------------------------------------

    def _giu_duoc(self, nguoi_id: int, vai_id: int | None) -> bool:
        vai, con_lam = self.repo.nguoi([nguoi_id]).get(nguoi_id, (None, False))
        return con_lam and vai_id is not None and vai == vai_id

    def khong_con_giu(self, viec: list[PhanViec]) -> list[PhanViec]:
        """Trong các việc đang có người, việc nào người giữ không còn được giữ. Một luật cho lượt quét và cho
        lúc người đổi vai, bị khóa; đọc theo lô, không đọc từng người.

        Được giữ tiếp khi còn làm việc và: giữ vai nhận, hoặc là người đã có sẵn ở màn nghiệp vụ, hoặc tự
        nhận việc (không ai giao) mà đang là người chia việc của vai đó."""
        if not viec:
            return []
        nguoi = self.repo.nguoi(list({v.nguoi_id for v in viec}))
        ra, lech = [], []
        for v in viec:
            vai, con_lam = nguoi.get(v.nguoi_id, (None, False))
            if not con_lam:
                ra.append(v)
            elif vai != v.vai_id:
                lech.append(v)
        if not lech:
            return ra
        vai_tu_nhan = list({v.vai_id for v in lech if v.nguoi_giao_id == v.nguoi_id and v.vai_id is not None})
        chia = self.repo.nguoi_chia_nhieu(vai_tu_nhan) if vai_tu_nhan else {}
        san_co: dict[str, dict] = {}
        for khoa in {v.khau for v in lech}:
            k = khau_theo_khoa(khoa)
            if k.nguoi_theo_dong:
                san_co[khoa] = k.nguoi_theo_dong(self.db, sorted({v.nguon_id for v in lech if v.khau == khoa}))
        for v in lech:
            tu_chia = v.nguoi_giao_id == v.nguoi_id and v.nguoi_id in chia.get(v.vai_id, ())
            giu = {u for d, u in san_co.get(v.khau, {}).get(v.nguon_id, {}).items()
                   if not v.dong_ids or d in v.dong_ids}
            if not tu_chia and v.nguoi_id not in giu:
                ra.append(v)
        return ra

    def _nguoi_thay(self, nguoi_id: int, k: Khau) -> int:
        """Người được giao thay đang hiệu lực (một bậc), theo đúng luật của bộ máy duyệt."""
        if self._to_chuc is None:
            self._to_chuc = ToChuc(DuyetRepository(self.db), self.luc)
        for loai in (k.loai_dich, k.loai_nguon):
            if (thay := self._to_chuc.nguoi_nhan_uy_quyen(loai, nguoi_id, -1)) is not None:
                return thay
        return nguoi_id

    def _may_giao(self, v: PhanViec, nguoi_id: int, vai_id: int | None) -> dict:
        """Giao theo cấu hình hay theo người đã chọn ở màn nghiệp vụ. Người gây ra lần giao trùng người nhận
        thì vẫn là máy giao (để trống), không phải tự nhận."""
        g = self.giao(v, nguoi_id, vai_id)
        return {**g, "nguoi_giao_id": None} if g["nguoi_giao_id"] == nguoi_id else g

    def dua_toi(self, v: PhanViec, k: Khau, nhan: PhanViecNhan | None, san_co: int | None) -> None:
        """Đưa việc tới người đã có sẵn, người luôn nhận, hoặc hàng chờ của vai."""
        if san_co is not None and self.repo.nguoi([san_co]).get(san_co, (None, False))[1]:
            self.ap(v, self._may_giao(v, san_co, nhan.vai_id if nhan else v.vai_id))
            return
        vai_id = nhan.vai_id if nhan else v.vai_id
        if nhan is not None and nhan.cach == CACH_MOT_NGUOI and nhan.nguoi_id is not None:
            ai = self._nguoi_thay(nhan.nguoi_id, k)
            if self._giu_duoc(ai, vai_id):
                self.ap(v, self._may_giao(v, ai, vai_id))
                return
        self.ap(v, self.vao_hang(v, vai_id, _kieu_hang(nhan)))

    # --- đo lại nguồn --------------------------------------------------------------------------

    def dong_bo(self, loai: str, ids: set[int]) -> None:
        cac_khau = [k for k in khau_dang_dung() if k.loai_nguon == loai]
        if not cac_khau:
            return
        nhan, cau_hinh = self.repo.nhan(), self.repo.khau()
        song = self.repo.nguon_con_song(loai, list(ids))
        viec = self.repo.viec_cua_nguon(loai, list(ids))
        for k in cac_khau:
            cua: dict[int, list[PhanViec]] = {}
            for v in viec:
                if v.khau == k.khoa:
                    cua.setdefault(v.nguon_id, []).append(v)
            n = nhan.get(k.loai_dich)
            bat, ban_id = cau_hinh.get(k.khoa, (True, None))
            sinh = n is not None and bat
            can_do = set(cua) | (set(song) if sinh else set())
            if not can_do:
                continue
            do = k.do_con_lai(self.db, sorted(can_do & set(song))) if can_do & set(song) else {}
            for i in sorted(can_do):
                if i not in song:
                    for v in cua.get(i, []):
                        if v.trang_thai in _DANG_MO:
                            self._huy(v)
                elif i not in cua:
                    if do[i].con > 0 and not do[i].cho_hang:
                        cua[i] = [self._sinh(k, n, i, song[i], ban_id)]
                else:
                    self._cap_nhat(k, n, cua[i], do[i], sinh)
            if k.nguoi_theo_dong:
                self._theo_nguoi_man_nghiep_vu(k, n, {i: cua[i] for i in cua if i in song}, do)
            for i, ds in cua.items():
                if i in song:
                    for v in ds:
                        self.nho_so(v, do[i])

    def _sinh(self, k: Khau, nhan: PhanViecNhan, nguon_id: int, so: str, ban_id: int | None) -> PhanViec:
        v = PhanViec(khau=k.khoa, khau_ban_id=ban_id, loai_nguon=k.loai_nguon, nguon_id=nguon_id, nguon_so=so,
                     loai_dich=k.loai_dich, seq=0, den_luc=self.luc)
        self.dua_toi(v, k, nhan, None)
        self.repo.them(v)
        toi, ai = self._noi_toi(v)
        self.vet(v, "phan_viec_sinh", f"{k.ten} từ {so.replace('{', '(').replace('}', ')')}, {toi}", *ai)
        return v

    def _huy(self, v: PhanViec) -> None:
        self.ap(v, self.dong(v, VIEC_HUY))
        self.vet(v, "phan_viec_huy", "Chứng từ nguồn đã hủy hoặc bị kéo lại")

    def _cap_nhat(self, k: Khau, nhan: PhanViecNhan | None, ds: list[PhanViec], do: ConLai,
                  sinh: bool) -> None:
        if k.tach_dong and all(v.dong_ids for v in ds):  # món mới thêm chưa ai giữ thì vào phần đầu còn mở
            moi = [d for d in do.dong if not any(d in v.dong_ids for v in ds)]
            if moi:
                v = next((x for x in ds if x.trang_thai in _DANG_MO), ds[0])
                v.dong_ids = [*v.dong_ids, *moi]
        for v in ds:
            con = sum(do.dong.get(d, 0) for d in v.dong_ids) if v.dong_ids else do.con
            mo = v.trang_thai in _DANG_MO
            if mo and con <= 0:
                xong = self.dong(v, VIEC_XONG)
                # Người xong là người bấm thao tác làm việc hết; không ai bấm thì ghi người đang giữ.
                boi = self.actor_id or audit_context.nguoi()
                if boi is not None or k.xong_boi_nguoi_bam:
                    xong["nguoi_xong_id"] = boi
                self.ap(v, xong)
                self.vet(v, "phan_viec_xong", "Không còn gì phải làm")
            elif not mo and con > 0 and sinh:  # mở lại: về đúng người cũ nếu người đó còn nhận được
                cu = v.nguoi_id
                vai_id = nhan.vai_id if nhan else v.vai_id
                tu_chia = (cu is not None and v.nguoi_giao_id == cu and vai_id is not None
                           and self.repo.nguoi([cu]).get(cu, (None, False))[1] and cu in self.repo.nguoi_chia(vai_id))
                if cu is not None and (tu_chia or self._giu_duoc(cu, vai_id)):
                    self.ap(v, {**self.giao(v, cu, vai_id), "nguoi_giao_id": v.nguoi_giao_id})  # giữ người giao cũ
                else:
                    self.dua_toi(v, k, nhan, None)
                toi, ai = self._noi_toi(v)
                self.vet(v, "phan_viec_mo_lai", f"Mở lại, {toi}", *ai)

    # --- người giữ ở màn nghiệp vụ -------------------------------------------------------------

    def _theo_nguoi_man_nghiep_vu(self, k: Khau, nhan: PhanViecNhan | None,
                                  cua: dict[int, list[PhanViec]], cac_do: dict[int, ConLai]) -> None:
        """Màn nghiệp vụ giao theo dòng: việc đang mở đi theo người ở đó (nhiều người thì tách theo dòng);
        dòng chưa ai giữ mà việc đã có người thì ghi người đó sang."""
        if not cua:
            return
        theo_don = k.nguoi_theo_dong(self.db, sorted(cua))
        song = self.repo.nguoi(list({u for d in theo_don.values() for u in d.values() if u is not None}))
        for nguon_id, ds in cua.items():
            giu = theo_don.get(nguon_id, {})
            do = cac_do[nguon_id]
            for v in [x for x in ds if x.trang_thai in _DANG_MO]:
                cac_dong = v.dong_ids or sorted(do.dong)
                nhom: dict[int | None, list[int]] = {}
                for d in cac_dong:
                    if do.dong.get(d, 0) <= 0:
                        continue
                    u = giu.get(d)
                    if u is None or not song.get(u, (None, False))[1]:
                        u = v.nguoi_id
                    nhom.setdefault(u, []).append(d)
                if not nhom:
                    continue
                chinh = v.nguoi_id if v.nguoi_id in nhom else next(iter(nhom))
                for u, dong in nhom.items():
                    if u == chinh:
                        continue
                    cot = {c: getattr(v, c) for c in ("khau", "khau_ban_id", "loai_nguon", "nguon_id", "nguon_so",
                                                      "loai_dich", "vai_id", "den_luc")}
                    moi = PhanViec(**cot, dong_ids=dong, seq=0)
                    self.dua_toi(moi, k, nhan, u)
                    cac_dong = [d for d in cac_dong if d not in dong]
                    v.dong_ids = cac_dong
                    ds.append(self.repo.them(moi))
                    self.vet(moi, "phan_viec_tach", f"Tách {len(dong)} món theo người ở màn nghiệp vụ")
                if chinh is not None and chinh != v.nguoi_id:
                    lai, cu = v.nguoi_id is not None, v.nguoi_id
                    self.dua_toi(v, k, nhan, chinh)
                    toi, ai = self._noi_toi(v)
                    self.vet(v, "phan_viec_chia_lai" if lai else "phan_viec_giao",
                             f"Đổi người ở màn nghiệp vụ, {toi}", *ai, cu=cu)
                for x in [v, *(y for y in ds if y is not v)]:
                    thieu = [d for d in (x.dong_ids or sorted(do.dong)) if d in giu and giu[d] is None]
                    if x.trang_thai in _DANG_MO and x.nguoi_id is not None and thieu:
                        k.ghi_nguoi(self.db, nguon_id, thieu, x.nguoi_id, x.nguoi_giao_id)
                        giu.update(dict.fromkeys(thieu, x.nguoi_id))

    def ghi_sang_man(self, v: PhanViec, nguoi_id: int | None) -> None:
        """Người bấm nhận, chia, trả lại ở phần Công việc: màn nghiệp vụ thấy đúng người đó."""
        k = khau_theo_khoa(v.khau)
        if k.ghi_nguoi:
            k.ghi_nguoi(self.db, v.nguon_id, v.dong_ids, nguoi_id, self.actor_id)

    # --- đổi người nhận ------------------------------------------------------------------------

    def doi_nguoi_nhan(self, loai_dich: str) -> None:
        """Bỏ người nhận thì việc còn mở bị hủy; đổi vai hay cách nhận thì việc đang chờ sang hàng mới.
        Việc đã có người giữ thì người đó làm tiếp."""
        n = self.repo.nhan().get(loai_dich)
        for v in self.repo.viec_mo_theo_dich(loai_dich):
            if n is None:
                self.ap(v, self.dong(v, VIEC_HUY))
                self.vet(v, "phan_viec_huy", "Không còn vai nào nhận việc này")
                continue
            kieu = _kieu_hang(n)
            if v.trang_thai != VIEC_CHO or (v.vai_id == n.vai_id and v.hang_cho == kieu
                                            and n.cach != CACH_MOT_NGUOI):
                continue
            k = khau_theo_khoa(v.khau)
            self.dua_toi(v, k, n, None)
            if v.nguoi_id is not None:
                self.ghi_sang_man(v, v.nguoi_id)
            toi, ai = self._noi_toi(v)
            self.vet(v, "phan_viec_ve_hang", f"Đổi người nhận việc, {toi}", *ai)

    # --- người nghỉ, khóa, đổi vai --------------------------------------------------------------

    def ve_hang_nguoi_roi(self, user_ids: set[int]) -> None:
        viec = self.khong_con_giu(self.repo.viec_dang_giu(list(user_ids)))
        if not viec:
            return
        nhan = self.repo.nhan()
        for v in viec:
            cu = v.nguoi_id
            n = nhan.get(v.loai_dich)
            self.ap(v, self.vao_hang(v, n.vai_id if n else v.vai_id, _kieu_hang(n)))
            self.ghi_sang_man(v, None)
            self.vet(v, "phan_viec_ve_hang", "{0} không còn nhận được việc này, về hàng chờ", cu)

    # --- thao tác của người --------------------------------------------------------------------

    def tim(self, viec_id: int) -> PhanViec:
        v = self.repo.viec(viec_id)
        if v is None:
            raise LoiPhanViec("khong_thay", "Không thấy việc này.")
        return v

    def phai_la_nguoi_chia(self, v: PhanViec) -> None:
        if not chia_viec_bat():
            raise LoiPhanViec("khong_duoc", "Phần trưởng phòng chia việc đang tắt.")
        if self.actor_id not in self.repo.nguoi_chia(v.vai_id):
            raise LoiPhanViec("khong_duoc", "Chỉ người chia việc làm được thao tác này.")

    def ghi(self, v: PhanViec, gia_tri: dict, seq: int | None) -> None:
        if not self.repo.ghi_neu_con(v, v.seq if seq is None else seq, gia_tri):
            raise self.da_nhan(v)

    def da_nhan(self, v: PhanViec) -> LoiPhanViec:
        """Người bấm sau được biết ai đã nhận trước."""
        ten = self.repo.ten_nguoi([v.nguoi_id]).get(v.nguoi_id) if v.nguoi_id else None
        return LoiPhanViec("da_co_nguoi_nhan", f"{ten} đã nhận việc này." if ten
                           else "Việc vừa đổi. Tải lại danh sách.")


def dong_bo(db: Session, theo_loai: dict[str, set[int]]) -> None:
    may = _May(db)
    for loai in sorted(theo_loai):  # cùng một thứ tự khóa ở mọi giao dịch
        may.dong_bo(loai, theo_loai[loai])
    may.ket()


def ve_hang_nguoi_roi(db: Session, user_ids: set[int]) -> None:
    """Người giữ việc nghỉ việc, bị khóa tài khoản hay đổi vai thì việc quay về hàng chờ."""
    may = _May(db)
    may.ve_hang_nguoi_roi(user_ids)
    may.ghi_lich_su()


def nguoi_khong_con_giu_duoc(db: Session, gioi_han: int) -> list[int]:
    """Người đang giữ ít nhất một việc mà không còn được giữ, cho lượt quét."""
    may = _May(db)
    viec = may.khong_con_giu(may.repo.viec_giu_lech_vai())
    return sorted({v.nguoi_id for v in viec})[:gioi_han]


def doi_nguoi_nhan(db: Session, loai_dich: str, actor_id: int) -> None:
    may = _May(db, actor_id)
    may.doi_nguoi_nhan(loai_dich)
    with thong_bao.im_lang(db):
        may.ket()


def nguoi_chia(db: Session, vai_id: int) -> set[int]:
    return PhanViecRepository(db).nguoi_chia(vai_id)


def nhan(db: Session, viec_id: int, actor_id: int, *, seq: int | None = None) -> None:
    """"Nhận" ở hàng ai rảnh thì nhận: người bấm trước được."""
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    if not may._giu_duoc(actor_id, v.vai_id):  # ngoài vai thì coi như không có việc này
        raise LoiPhanViec("khong_thay", "Không thấy việc này.")
    if v.trang_thai == VIEC_DA_GIAO:
        raise may.da_nhan(v)
    if v.trang_thai != VIEC_CHO:
        raise LoiPhanViec("da_dong", "Việc này không còn mở.")
    if chia_viec_bat() and v.hang_cho != CACH_AI_RANH:
        raise LoiPhanViec("khong_duoc", "Hàng chờ này do người chia việc giao.")
    may.ghi(v, may.giao(v, actor_id, v.vai_id), seq)
    may.ghi_sang_man(v, actor_id)
    may.vet(v, "phan_viec_nhan", "Nhận việc")
    may.ghi_lich_su()


def chia(db: Session, viec_id: int, actor_id: int, nguoi_id: int, *, seq: int | None = None) -> None:
    """Giao việc đang chờ, hoặc chia lại việc đang có người, cho một người giữ vai."""
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    may.phai_la_nguoi_chia(v)
    if v.trang_thai not in _DANG_MO:
        raise LoiPhanViec("da_dong", "Việc này không còn mở.")
    if not may._giu_duoc(nguoi_id, v.vai_id):
        raise LoiPhanViec("nguoi_khong_hop_le", "Người được giao không còn giữ vai nhận việc này.")
    if (cu := v.nguoi_id) != nguoi_id:
        may.ghi(v, may.giao(v, nguoi_id, v.vai_id), seq)
        may.ghi_sang_man(v, nguoi_id)
        if cu is None:
            may.vet(v, "phan_viec_giao", "Giao cho {0}", nguoi_id)
        else:
            may.vet(v, "phan_viec_chia_lai", "Chia lại từ {0} sang {1}", cu, nguoi_id, cu=cu)
        may.ghi_lich_su()


def tu_lam(db: Session, viec_id: int, actor_id: int, *, seq: int | None = None) -> None:
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    may.phai_la_nguoi_chia(v)
    if v.trang_thai == VIEC_DA_GIAO:
        raise may.da_nhan(v)
    if v.trang_thai != VIEC_CHO:
        raise LoiPhanViec("da_dong", "Việc này không còn mở.")
    may.ghi(v, may.giao(v, actor_id, v.vai_id), seq)
    may.ghi_sang_man(v, actor_id)
    may.vet(v, "phan_viec_tu_lam", "Tự làm")
    may.ghi_lich_su()


def tra_lai(db: Session, viec_id: int, actor_id: int, ly_do: str, *, seq: int | None = None) -> None:
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    if v.trang_thai != VIEC_DA_GIAO or v.nguoi_id != actor_id:
        raise LoiPhanViec("da_dong", "Việc này không còn ở chỗ bạn để trả lại.")
    if not (ly_do := ly_do.strip()):
        raise LoiPhanViec("thieu_ly_do", "Ghi lý do trả lại.")
    vai_id, kieu = v.vai_id, CACH_CHIA
    if not chia_viec_bat():  # về hàng của vai ĐANG nhận, kẻo nằm ở vai không còn ai trông
        n = may.repo.nhan().get(v.loai_dich)
        vai_id, kieu = (n.vai_id if n else v.vai_id), CACH_AI_RANH
    may.ghi(v, {**may.vao_hang(v, vai_id, kieu), "ghi_chu": ly_do[:500]}, seq)
    may.ghi_sang_man(v, None)
    may.vet(v, "phan_viec_tra_lai", "Lý do: " + ly_do[:500].replace("{", "{{").replace("}", "}}"),
            ly_do=ly_do)
    may.ghi_lich_su()


def thu_lai(db: Session, viec_id: int, actor_id: int, *, seq: int | None = None) -> None:
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    may.phai_la_nguoi_chia(v)
    if v.trang_thai not in _DANG_MO or (v.trang_thai == VIEC_CHO and v.hang_cho == CACH_CHIA):
        raise LoiPhanViec("da_dong", "Việc này đang ở hàng chờ chia, không có gì để thu lại.")
    cu = v.nguoi_id
    may.ghi(v, may.vao_hang(v, v.vai_id, CACH_CHIA), seq)
    if cu is not None:
        may.ghi_sang_man(v, None)
    if cu is None:
        may.vet(v, "phan_viec_thu_lai", "Thu lại về hàng chờ chia")
    else:
        may.vet(v, "phan_viec_thu_lai", "Thu lại từ {0}", cu, cu=cu)
    may.ghi_lich_su()


def chia_theo_mon(db: Session, viec_id: int, actor_id: int, dong_ids: list[int], *, seq: int | None = None) -> int:
    """Tách vài món thành việc riêng, cùng hàng chờ; phần còn lại giữ nguyên. Trả id việc mới."""
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    may.phai_la_nguoi_chia(v)
    if v.trang_thai != VIEC_CHO:
        raise LoiPhanViec("da_co_nguoi_nhan", "Việc này đã có người nhận, thu lại rồi mới chia theo món.")
    k = khau_theo_khoa(v.khau)
    if not k.tach_dong:
        raise LoiPhanViec("dong_khong_hop_le", "Khâu này không chia theo món được.")
    do = k.do_con_lai(db, [v.nguon_id])[v.nguon_id]
    cac_dong = v.dong_ids or list(do.dong)
    tach = [d for d in cac_dong if d in set(dong_ids)]
    con = [d for d in cac_dong if d not in set(dong_ids)]
    if not tach or not con or set(dong_ids) - set(cac_dong):
        raise LoiPhanViec("dong_khong_hop_le", "Chọn một vài món của việc này, không phải tất cả.")
    cot = {c: getattr(v, c) for c in ("khau", "khau_ban_id", "loai_nguon", "nguon_id", "nguon_so", "loai_dich",
                                      "trang_thai", "vai_id", "hang_cho", "den_luc", "han_luc", "bao_tiep_luc")}
    may.ghi(v, {"dong_ids": con, "seq": v.seq + 1}, seq)
    moi = may.repo.them(PhanViec(**cot, dong_ids=tach, seq=0))
    may.vet(v, "phan_viec_tach", f"Tách {len(tach)} món thành việc riêng")
    may.vet(moi, "phan_viec_tach", f"Tách từ việc số {viec_id}, {len(tach)} món")
    may.nho_so(v, do)
    may.nho_so(moi, do)
    may.ket()
    return moi.id


def giao_mon(db: Session, viec_id: int, actor_id: int, dong_id: int, nguoi_id: int) -> None:
    """Một món cho một người: món rời phần đang giữ nó, phần còn lại vẫn ở người cũ."""
    may = _May(db, actor_id)
    v = may.tim(viec_id)
    may.phai_la_nguoi_chia(v)
    if v.trang_thai not in _DANG_MO:
        raise LoiPhanViec("da_dong", "Việc này không còn mở.")
    k = khau_theo_khoa(v.khau)
    do = k.do_con_lai(db, [v.nguon_id])[v.nguon_id]
    cac_dong = v.dong_ids or list(do.dong)
    if dong_id not in cac_dong:
        raise LoiPhanViec("dong_khong_hop_le", "Món này không còn thuộc việc đó.")
    dich = v
    if [d for d in cac_dong if do.dong.get(d, 0) > 0] != [dong_id]:
        if not k.tach_dong:
            raise LoiPhanViec("dong_khong_hop_le", "Khâu này không chia theo món được.")
        if v.nguoi_id == nguoi_id:
            return
        cot = {c: getattr(v, c) for c in ("khau", "khau_ban_id", "loai_nguon", "nguon_id", "nguon_so",
                                          "loai_dich", "vai_id", "den_luc")}
        may.ghi(v, {"dong_ids": [d for d in cac_dong if d != dong_id], "seq": v.seq + 1}, None)
        moi = may.repo.them(PhanViec(**cot, dong_ids=[dong_id], trang_thai=VIEC_CHO, hang_cho=CACH_CHIA, seq=0))
        may.ap(moi, may.vao_hang(moi, v.vai_id, CACH_CHIA))
        may.vet(v, "phan_viec_tach", "Tách 1 món thành việc riêng")
        may.vet(moi, "phan_viec_tach", f"Tách từ việc số {viec_id}, 1 món")
        may.nho_so(v, do)
        may.nho_so(moi, do)
        may.ket()
        db.flush()
        dich = moi
    if nguoi_id == actor_id and not may._giu_duoc(nguoi_id, dich.vai_id):
        tu_lam(db, dich.id, actor_id)
    else:
        chia(db, dich.id, actor_id, nguoi_id)
