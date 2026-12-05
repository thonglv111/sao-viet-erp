"""Tự thêm đơn vị vào danh mục Đơn vị & quy đổi khi NHẬP FILE gặp ĐVT chưa có (04/12/2026).

Chủ dự án chốt: mọi đường nhập file có cột ĐVT (nhập MISA, nhập Excel danh mục Giấy / Vật tư khác /
Thành phẩm / Hàng thương mại, nhập kho tạo mã mới) gặp ĐVT lạ thì tự thêm đơn vị và tự sinh mã, không
bắt người dùng sang danh mục Đơn vị khai trước rồi nhập lại.

Đơn vị tự thêm: tên = đúng chữ trong file, loại đo "khac", chưa có cặp quy đổi; mã sinh từ tên (bỏ dấu,
chữ thường). Tên đang trùng ở hai đơn vị thì KHÔNG thêm đơn vị thứ ba, vì không biết người dùng muốn
đơn vị nào (`DonViDoRepository.ma_theo_ten` cũng bỏ tên trùng khỏi bảng tra).

Lớp này chỉ `add` + `flush`, KHÔNG commit: nơi gọi đang chạy trong giao dịch của lượt nhập, xem trước
hoặc có lỗi thì rollback cả đơn vị mới theo.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

from ..models.don_vi_do import DonViDo
from ..repositories.audit_repo import AuditLogRepository
from ..van_ban import bo_dau

#: Rộng cột `don_vi_do.ma`.
DAI_MA = 24
#: Rộng cột `don_vi_do.ten`.
DAI_TEN = 60


def khoa_dvt(s: str | None) -> str:
    return unicodedata.normalize("NFC", s or "").strip().lower()


def khoa_tran(s: str | None) -> str:
    """Chữ ĐVT bỏ dấu để so lỏng: NFC, strip, thường, `đ` thành `d`, bỏ dấu thanh."""
    return bo_dau(unicodedata.normalize("NFC", s or ""))


@dataclass(frozen=True)
class KetQuaKhop:
    """Kết quả tra một chữ ĐVT. `loai`: `dung` (trùng mã hoặc tên duy nhất), `bo_dau` (khớp khi bỏ dấu
    và chỉ ra một đơn vị), `nhieu` (từ hai đơn vị trở lên, `ung_vien` là các tên), `khong`."""

    loai: str
    ma: str | None = None
    ten: str | None = None
    ung_vien: tuple[str, ...] = ()


def ma_don_vi_moi(ten: str, da_co: set[str]) -> str:
    """Mã cho đơn vị tự thêm: tên bỏ dấu, chữ thường, ký tự lạ thành `_`, tối đa 24 ký tự. Trùng mã
    đã có thì nối `_2`, `_3`… Ghi luôn mã mới vào `da_co`."""
    goc = re.sub(r"[^a-z0-9]+", "_", bo_dau(ten)).strip("_")[:DAI_MA] or "dv"
    ma, n = goc, 1
    while ma in da_co:
        n += 1
        duoi = f"_{n}"
        ma = goc[:DAI_MA - len(duoi)] + duoi
    da_co.add(ma)
    return ma


class TuThemDonVi:
    """Tra chữ ĐVT ra mã đơn vị; chưa có thì thêm. Một đối tượng cho một lượt nhập."""

    def __init__(self, db, *, actor_id: int | None, nguon: str) -> None:
        self.db = db
        self.actor_id = actor_id
        self.nguon = nguon                      # "nhập từ MISA", "nhập Excel"… — ghi vào nhật ký
        rows = list(db.query(DonViDo).all())
        self._ma = {(d.ma or "").strip().lower() for d in rows}
        dem: dict[str, int] = {}
        self._theo_ten: dict[str, str] = {}
        for d in rows:
            t = khoa_dvt(d.ten)
            if t and (d.ma or "").strip():
                dem[t] = dem.get(t, 0) + 1
                self._theo_ten[t] = d.ma.strip().lower()
        self._ten_trung = {t for t, n in dem.items() if n > 1}
        # Bảng bỏ dấu: chữ trần của mã và của tên → tập mã đơn vị (một đơn vị là MỘT ứng viên dù khớp
        # cả mã lẫn tên) cùng tên hiển thị của từng mã.
        self._ten_cua_ma: dict[str, str] = {}
        self._tran: dict[str, set[str]] = {}
        for d in rows:
            ma = (d.ma or "").strip().lower()
            if not ma:
                continue
            self._ten_cua_ma.setdefault(ma, (d.ten or "").strip() or ma)
            for chu in (d.ma, d.ten):
                k = khoa_tran(chu)
                if k:
                    self._tran.setdefault(k, set()).add(ma)
        for t in self._ten_trung:
            self._theo_ten.pop(t, None)
        #: Đơn vị đã thêm trong lượt: `[(mã, tên)]`, theo thứ tự gặp.
        self.da_them: list[tuple[str, str]] = []

    def tra(self, chu: str | None) -> str | None:
        """Mã của chữ ĐVT — đúng mã thì giữ, đúng tên (duy nhất) thì đổi ra mã. Không có ⇒ None."""
        k = khoa_dvt(chu)
        if not k:
            return None
        if k in self._ma:
            return k
        return self._theo_ten.get(k)

    def khop(self, chu: str | None) -> KetQuaKhop:
        """Luật chung của mọi đường nhập file. Một: trùng tên duy nhất thì lấy luôn; trùng mã mà không trùng tên thì chỉ lấy khi chữ bỏ dấu
        ra đúng một đơn vị. Hai: không
        trùng thì so lại sau khi bỏ dấu cả hai phía, gom ứng viên theo MÃ; đúng một ứng viên thì lấy
        (kèm cảnh báo ở nơi gọi), từ hai thì báo nhiều, không tự chọn. Không ứng viên nào thì `khong`."""
        k = khoa_dvt(chu)
        if not k:
            return KetQuaKhop("khong")
        ma = self._theo_ten.get(k)
        if ma is None and k in self._ma:
            # Trùng MÃ mà không trùng tên: mã sinh từ tên bỏ dấu (bộ → bo), nên chỉ lấy khi chữ bỏ dấu
            # chỉ ra đúng đơn vị đó; từ hai đơn vị (bó, bộ) thì để rơi xuống báo nhiều.
            if len(self._tran.get(khoa_tran(chu), set())) <= 1:
                ma = k
        if ma is not None:
            return KetQuaKhop("dung", ma, self._ten_cua_ma.get(ma, ma))
        if k in self._ten_trung:
            ds = sorted({m for m, t in self._ten_cua_ma.items() if khoa_dvt(t) == k})
            return KetQuaKhop("nhieu", ung_vien=tuple(self._ten_cua_ma[m] for m in ds))
        ung = self._tran.get(khoa_tran(chu), set())
        if len(ung) == 1:
            (m,) = ung
            return KetQuaKhop("bo_dau", m, self._ten_cua_ma.get(m, m))
        if len(ung) > 1:
            return KetQuaKhop("nhieu", ung_vien=tuple(self._ten_cua_ma[m] for m in sorted(ung)))
        return KetQuaKhop("khong")

    def cau_loi_nhieu(self, chu: str | None, kq: KetQuaKhop) -> str:
        return f'ĐVT "{(chu or "").strip()}" khớp nhiều đơn vị: {", ".join(kq.ung_vien)}. Ghi đúng dấu.'

    def la_ten_trung(self, chu: str | None) -> bool:
        return khoa_dvt(chu) in self._ten_trung

    def ma_se_them(self, chu: str) -> str | None:
        """Mã sẽ dùng nếu thêm đơn vị cho `chu` (không ghi gì). None khi đã có, trùng tên, hoặc rỗng."""
        if not khoa_dvt(chu) or self.khop(chu).loai != "khong":
            return None
        return ma_don_vi_moi(chu.strip(), set(self._ma))

    def dam_bao(self, chu: str | None) -> str | None:
        """Mã của chữ ĐVT; chưa có thì THÊM đơn vị mới (flush, ghi nhật ký) rồi trả mã. Rỗng, dài quá
        cột tên, hoặc tên đang trùng ở hai đơn vị ⇒ None (để nơi gọi báo như cũ)."""
        kq = self.khop(chu)
        if kq.ma is not None:
            return kq.ma
        ten = (chu or "").strip()
        if not ten or len(ten) > DAI_TEN or kq.loai == "nhieu":
            return None
        ma = ma_don_vi_moi(ten, self._ma)
        dv = DonViDo(ma=ma, ten=ten, ho="khac", hieu_luc_tu=date.today(), active=True)
        self.db.add(dv)
        self.db.flush()
        self._theo_ten[khoa_dvt(ten)] = ma
        self._ma.add(ma)
        self._ten_cua_ma[ma] = ten
        for chu_k in (ma, ten):
            self._tran.setdefault(khoa_tran(chu_k), set()).add(ma)
        self.da_them.append((ma, ten))
        AuditLogRepository(self.db).create(
            actor_user_id=self.actor_id, action="create_don_vi", target=f"don_vi_do:{dv.id}",
            detail=f"Thêm đơn vị {ma} ({ten}) ({self.nguon})", commit=False)
        return ma
