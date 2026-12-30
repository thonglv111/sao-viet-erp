"""Ai duyệt một bước: đọc tổ chức MỘT lần cho cả lượt tính, dù gửi một hay ba trăm chứng từ."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from functools import cached_property

from ...repositories.duyet_repo import DuyetRepository
from .dang_ky import BanGhiDuyet


def _ma(gia_tri) -> int | None:
    try:
        return int(gia_tri)
    except (TypeError, ValueError):
        return None


class ToChuc:
    def __init__(self, repo: DuyetRepository, luc: datetime) -> None:
        self.repo, self.luc = repo, luc

    @cached_property
    def _phong(self) -> dict[int, tuple[int | None, int | None]]:
        return {i: (cha, truong) for i, cha, truong in self.repo.phong_ban()}

    @cached_property
    def _nguoi(self) -> dict[int, tuple[str, int | None, int | None, bool]]:
        return {i: (ten, vai, phong, bat) for i, ten, vai, phong, bat in self.repo.nguoi_dung()}

    @cached_property
    def _uy_quyen(self) -> list:
        return self.repo.uy_quyen_con_hieu_luc(self.luc)

    def con_lam(self, uid: int) -> bool:
        return uid in self._nguoi and self._nguoi[uid][3]

    def ten(self, uid: int) -> str | None:
        return self._nguoi[uid][0] if uid in self._nguoi else None

    def phong_cua(self, uid: int) -> int | None:
        return self._nguoi[uid][2] if uid in self._nguoi else None

    def co_phong(self, uid: int) -> bool:
        """Đang thuộc một phòng, hoặc làm trưởng một phòng."""
        return self.phong_cua(uid) in self._phong or any(t == uid for _c, t in self._phong.values())

    def day_len(self, phong: int | None) -> list[int]:
        """Phòng này rồi các phòng cấp trên của nó."""
        chuoi: list[int] = []
        while phong is not None and phong in self._phong and phong not in chuoi:
            chuoi.append(phong)
            phong = self._phong[phong][0]
        return chuoi

    def trong_phong(self, phong, goc) -> bool:
        """`phong` là `goc` hoặc nằm dưới nó (phép `within` của điều kiện)."""
        return _ma(goc) in self.day_len(_ma(phong))

    def giu_vai(self, vai: str) -> list[int]:
        ma = _ma(vai)
        return sorted(i for i, (_t, v, _p, _b) in self._nguoi.items() if v is not None and v == ma)

    def truong_gan_nhat(self, uid: int, tranh: set[int]) -> int | None:
        """Trưởng phòng của người này, leo lên khi phòng chưa có trưởng hoặc trưởng không nhận được."""
        for phong in self.day_len(self.phong_cua(uid)):
            truong = self._phong[phong][1]
            if truong is not None and truong != uid and truong not in tranh and self.con_lam(truong):
                return truong
        return None

    def nguoi_nhan_uy_quyen(self, loai: str, tu: int, chu: int) -> int | None:
        """Người đang được `tu` giao việc loại này. Một bậc; không giao cho chính người đứng tên đơn."""
        u = self.uy_quyen_cua(loai, tu, chu)
        return u.den_nguoi_id if u else None

    def uy_quyen_cua(self, loai: str, tu: int, chu: int):
        nhan = None
        for u in self._uy_quyen:
            if u.tu_nguoi_id != tu or (u.cac_loai is not None and loai not in u.cac_loai):
                continue
            if u.den_nguoi_id != chu and self.con_lam(u.den_nguoi_id):
                nhan = u
        return nhan

    # --- Trưởng theo cây phòng ban (qt-mold `organization/tree.ts`), bỏ hẳn phó ------------------

    def _truong(self, phong: int) -> int | None:
        """Trưởng đang làm việc của đúng phòng này. Khóa tài khoản thì coi như phòng không có trưởng."""
        truong = self._phong[phong][1] if phong in self._phong else None
        return truong if truong is not None and self.con_lam(truong) else None

    def _tu_bac_mot(self, goc: int | None, tranh: int | None) -> list[int]:
        """Các phòng từ bậc 1 lên đỉnh. Người đứng tên là trưởng phòng gốc thì bậc 1 là phòng trên."""
        chuoi = self.day_len(goc)
        return chuoi[1:] if chuoi and self._truong(chuoi[0]) == tranh is not None else chuoi

    def truong_bac(self, goc: int | None, bac: int, tranh: int | None) -> list[int]:
        chuoi = self._tu_bac_mot(goc, tranh)
        for phong in chuoi[bac - 1:]:
            if (truong := self._truong(phong)) is not None:
                return [] if truong == tranh else [truong]
        return []

    def chuoi_truong(self, goc: int | None, tranh: int | None, so_bac: int | None, dung_o: int | None) -> list[int]:
        ra: list[int] = []
        for i, phong in enumerate(self._tu_bac_mot(goc, tranh)):
            if so_bac is not None and i >= so_bac:
                break
            truong = self._truong(phong)
            if truong is not None and truong != tranh and ra[-1:] != [truong]:
                ra.append(truong)
            if phong == dung_o:
                break
        return ra

    def _tu_nguon(self, nguon: Mapping, ban_ghi: BanGhiDuyet, chu: int) -> list[int]:
        kind = nguon["kind"]
        if kind == "user":
            return [i for x in nguon["userIds"] if (i := _ma(x)) is not None]
        if kind == "role":
            ds = self.giu_vai(nguon["role"])
            if nguon.get("scope") == "unit":
                chuoi = set(self.day_len(ban_ghi.phong_id))
                ds = [i for i in ds if self.phong_cua(i) in chuoi]
            elif nguon.get("scope") == "ownUnit":  # không tính phòng cấp trên
                ds = [i for i in ds if ban_ghi.phong_id is not None and self.phong_cua(i) == ban_ghi.phong_id]
            return ds
        if kind == "field":
            i = _ma(ban_ghi.gia_tri.get(nguon["field"]))
            return [i] if i is not None else []
        tranh = None if nguon.get("allowSelf") else chu
        if kind == "head":
            return self.truong_bac(ban_ghi.phong_id, nguon["level"], tranh)
        if kind == "headChain":
            return self.chuoi_truong(ban_ghi.phong_id, tranh, nguon.get("levels"), _ma(nguon.get("stopAt")))
        truong = self._truong(_ma(nguon["unitId"]))  # unitHead: đúng phòng đã chọn, không leo lên
        return [] if truong is None else [truong]

    def nguoi_cua_buoc(self, nut: Mapping, ban_ghi: BanGhiDuyet, chu: int) -> list[int]:
        """Hợp của các nguồn, theo thứ tự khai. Người đứng tên đơn chỉ được nhận từ nguồn bật `allowSelf`."""
        ra: list[int] = []
        for nguon in nut["who"]:
            ds = self._tu_nguon(nguon, ban_ghi, chu)
            if nguon.get("alsoRole"):
                giu = set(self.giu_vai(nguon["alsoRole"]))
                ds = [i for i in ds if i in giu]
            for i in ds:
                if (i != chu or nguon.get("allowSelf")) and self.con_lam(i) and i not in ra:
                    ra.append(i)
        return ra
