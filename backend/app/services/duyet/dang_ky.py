"""Hợp đồng nối một loại chứng từ vào bộ máy duyệt, và sổ đăng ký các loại.

Bộ máy không biết gì về báo giá hay đơn mua: mỗi loại khai một lớp con `LoaiDuyet` rồi `dang_ky()`.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any


class LoiDuyet(Exception):
    """Lỗi nghiệp vụ: `message` là câu tiếng Việt hiện thẳng cho người dùng."""

    def __init__(self, code: str, message: str, http: int = 400, issues: list | None = None):
        super().__init__(message)
        self.code, self.message, self.http, self.issues = code, message, http, issues


@dataclass(frozen=True)
class TruongDuyet:
    ten: str
    nhan: str
    kieu: str
    ref: str | None = None
    lua_chon: tuple[tuple[str, str], ...] = ()
    #: Trường chọn từ danh mục (khách hàng, nhà cung cấp): `danh_muc(db, tim, ids) -> [(id, tên)]`.
    danh_muc: Callable | None = None
    #: Số tiền: màn cấu hình đọc bằng chữ, người không được xem tiền thì máy chủ bỏ giá trị.
    tien: bool = False


@dataclass(frozen=True)
class CotDong:
    """Một cột của `dong()`: nhãn để màn kể phần đã sửa. `tien` thì đi cùng quyền xem tiền của đầu phiếu."""

    ten: str
    nhan: str
    kieu: str
    tien: bool = False


@dataclass
class BanGhiDuyet:
    gia_tri: dict
    so: str | None
    nguoi_lap_id: int
    dung_ten_id: int | None
    phong_id: int | None
    doi_tac: str | None
    so_tien: Decimal | None
    #: Câu ngắn phân biệt hai chứng từ cùng loại cùng người, hiện trên dòng danh sách. Để trống thì không hiện.
    mo_ta: str | None = None


#: Trường điều kiện mà loại nào cũng có, máy tự điền (`gia_tri_du`). Loại khai trùng tên thì lấy của loại.
TRUONG_CHUNG = (
    TruongDuyet("phong_id", "Phòng của đơn", "string", ref="unit"),
    TruongDuyet("nguoi_dung_ten", "Người đứng tên", "string", ref="user"),
    TruongDuyet("nguoi_lap", "Người lập", "string", ref="user"),
    TruongDuyet("so_chung_tu", "Số chứng từ", "string"),
)


class LoaiDuyet:
    """Lớp nối một loại chứng từ.

    `kiem` và các `khi_*` PHẢI ném `LoiDuyet` khi không làm được: loại nối với dịch vụ sẵn có thì tự đổi lỗi
    của dịch vụ (ValueError, HTTPException...) sang `LoiDuyet`, kèm câu tiếng Việt người dùng đọc được.
    """

    khoa: str
    ten: str
    phan_he: str
    truong: tuple[TruongDuyet, ...] = ()
    truong_tien: str | None = None
    tra_ve_nguoi_lap: bool = False
    #: Bị từ chối ở bước kết thúc thì người gửi còn sửa chính chứng từ đó rồi gửi duyệt lại được không.
    sua_gui_lai: bool = True
    #: Luồng từ chối tới hết thì chứng từ ra sao, nói đúng việc `khi_tu_choi` làm: (nhãn ngắn, câu đầy đủ).
    ket_tu_choi: tuple[str, str] = ("Chứng từ bị từ chối", "chứng từ bị từ chối")
    #: Người đứng tên khác người gửi (lập hộ) cũng nhận tin kết quả của bộ máy.
    bao_dung_ten: bool = False
    #: Tên của MỘT phiếu khi khác `ten` (tên ở màn cấu hình, lọc): loại gộp nhiều thứ thì `ten` kể đủ.
    ten_don: str = ""
    #: `((đầu mã, tên), ...)`: phiếu có mã bắt đầu như vậy thì gọi tên đó.
    ten_theo_tien_to: tuple[tuple[str, str], ...] = ()
    tat_ca_hoac_khong: bool = False
    #: Kết cục lượt mà `khi_*` của loại KHÔNG ghi nhật ký — bộ máy ghi thay (`may._nhat_ky_quyet`).
    khong_tu_ghi: tuple[str, ...] = ()
    #: Cột của `dong()`.
    cot_dong: tuple[CotDong, ...] = ()

    @property
    def cot_tien_dong(self) -> tuple[str, ...]:
        """Người bị che trường tiền đầu phiếu thì các cột này cũng bị bỏ."""
        return tuple(c.ten for c in self.cot_dong if c.tien)

    def cac_truong(self) -> tuple[TruongDuyet, ...]:
        """Trường đặt được điều kiện: của loại, rồi trường chung."""
        rieng = {t.ten for t in self.truong}
        return (*self.truong, *(t for t in TRUONG_CHUNG if t.ten not in rieng))

    def dang_bat(self) -> bool:
        return True

    def gui_lai_duoc(self, obj) -> bool:
        return self.sua_gui_lai

    def ten_cua(self, so: str | None) -> str:
        """Tên gọi phiếu mang mã `so` ở dòng việc, tin, ngăn."""
        return next((t for p, t in self.ten_theo_tien_to if (so or "").startswith(p)), self.ten_don or self.ten)

    def khoa_dong(self, db, ban_ghi_id: int) -> Any:
        """Đọc và khóa dòng chứng từ (`SELECT ... FOR UPDATE`), None nếu không có."""
        raise NotImplementedError

    def khoa_nhieu(self, db, ids: list[int]) -> dict[int, Any]:
        """Như `khoa_dong` cho nhiều dòng. Loại có gửi hàng loạt thì viết lại thành một câu."""
        return {i: o for i in ids if (o := self.khoa_dong(db, i)) is not None}

    def doc_dong(self, db, ban_ghi_id: int) -> Any:
        """Đọc KHÔNG khóa, cho các câu trả lời chỉ xem. Loại nào cũng phải tự viết: mượn `khoa_dong` thì một
        lần mở xem đã khóa chứng từ."""
        raise NotImplementedError

    def doc_dong_nhieu(self, db, ids: list[int]) -> dict[int, Any]:
        """Như `doc_dong` cho cả lô. Loại nào đọc được một câu thì tự viết đè."""
        return {i: o for i in ids if (o := self.doc_dong(db, i)) is not None}

    def nap_truoc(self, db, objs: list) -> None:
        """Nạp theo lô những gì `kiem` sẽ đọc cho từng chứng từ (trong `repositories.nap_truoc.chi_doc`)."""

    def doc(self, db, obj) -> BanGhiDuyet:
        raise NotImplementedError

    def doc_nhieu(self, db, ids: list[int]) -> dict[int, BanGhiDuyet]:
        raise NotImplementedError

    def doc_xet(self, db, objs: dict) -> dict[int, BanGhiDuyet]:
        """Đủ mọi trường điều kiện, để xét đường đi khi gửi hàng loạt. Loại có trường tính nặng thì
        `doc_nhieu` chỉ đọc phần danh sách cần (số, đối tác, tổng tiền, phòng) và viết lại hàm này."""
        return self.doc_nhieu(db, list(objs))

    def tom_tat(self, db, obj, user) -> dict:
        ban_ghi = self.doc(db, obj)
        return {"title": self.ten, "number": ban_ghi.so, "party": ban_ghi.doi_tac, "amount": None,
                "columns": [], "rows": [], "moreRows": 0, "facts": [], "open": None}

    def o_nhap(self, db, obj) -> list[dict]:
        return []

    def kiem(self, db, obj, *, luc_duyet: bool, nhap: dict) -> None:
        """Chạy lúc gửi và ở từng lần bấm Duyệt; vướng thì `raise LoiDuyet`."""

    def kiem_lo(self, db, objs: dict, *, duyet: bool) -> dict[int, str]:
        """Quyết cả lô (loại `tat_ca_hoac_khong`): `{mã chứng từ: câu vướng}`. Loại có kiểm phải hỏi DB thì
        viết lại để hỏi một lượt cho cả lô."""
        loi: dict[int, str] = {}
        if duyet:
            for i, o in objs.items():
                try:
                    self.kiem(db, o, luc_duyet=True, nhap={})
                except LoiDuyet as e:
                    loi[i] = e.message
        return loi

    def canh_bao_duyet(self, db, obj, user) -> str | None:
        """Điều người này sẽ bị chặn nếu lần duyệt của họ làm chứng từ xong, để khối duyệt nói trước khi bấm."""
        return None

    def sau_quyet(self, db) -> None:
        """Chạy một lần cuối mỗi thao tác gửi hay quyết, sau mọi `khi_*`: chỗ để loại gom nhật ký và tin của
        cả lô thành một lượt ghi."""

    def khi_gui(self, db, obj, *, nguoi) -> None:
        """Chứng từ vừa được gửi, trước khi lượt chạy: đổi sang trạng thái chờ."""

    def khi_duyet(self, db, obj, *, nguoi, y_kien: str | None, nhap: dict) -> None: ...

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien: str | None, nhap: dict) -> None: ...

    def khi_tra_ve(self, db, obj, *, nguoi, y_kien: str | None, nhap: dict) -> None: ...

    def khi_rut(self, db, obj, *, nguoi) -> None: ...

    def xem_duoc(self, db, user, obj) -> bool:
        return False

    def xem_duoc_nhieu(self, db, user, ids: list[int]) -> set[int]:
        """Trong các mã này, chứng từ người này đọc được. Danh sách gọi hàm này: loại thật viết lại thành một câu."""
        return {i for i in ids if (o := self.doc_dong(db, i)) is not None and self.xem_duoc(db, user, o)}

    def lap_duoc(self, db, user) -> bool:
        """Người này lập được chứng từ loại này: được xem trước đường đi khi chưa lưu."""
        return False

    def dong(self, db, obj) -> list[dict]:
        """Dòng hàng `{id, ten, ...}`, để tick dòng cần sửa và so lần gửi sau."""
        return []

    def truong_an(self, db, user) -> set[str]:
        """Trường tiền người này không được xem; máy chủ bỏ khỏi mọi câu trả lời."""
        return set()

    def truong_an_cua(self, db, user, obj) -> set[str]:
        """Như `truong_an` cho một chứng từ cụ thể: loại giấu theo từng phiếu thì viết lại."""
        return self.truong_an(db, user)

    def tu_di_tiep(self, db, obj) -> bool:
        """Chứng từ chờ duyệt từ trước mà luồng nay không cần duyệt: đưa đi tiếp ngay lúc khởi động, CHỈ khi
        không sinh tiền, công nợ hay tin cho ai. False = giữ nguyên, người lập tự gửi lại trên màn."""
        return False

    def cho_san(self, db) -> list[tuple[int, int | None]]:
        """`(mã, người lập)` của chứng từ đang chờ duyệt mà chưa có lượt (chờ từ trước khi có luồng)."""
        return []

    def trang_thai(self) -> dict:
        return {"states": [], "moves": []}

    def mau_thu(self, db, limit: int) -> list[dict]:
        return []


def gia_tri_du(ban_ghi: BanGhiDuyet, chu: int) -> BanGhiDuyet:
    """Chứng từ kèm trường chung, để xét đường đi. Bản gốc (đem chụp và so lần gửi sau) không đổi."""
    chung = {"phong_id": str(ban_ghi.phong_id) if ban_ghi.phong_id else None, "nguoi_dung_ten": str(chu),
             "nguoi_lap": str(ban_ghi.nguoi_lap_id), "so_chung_tu": ban_ghi.so}
    return replace(ban_ghi, gia_tri={**chung, **ban_ghi.gia_tri})


_LOAI: dict[str, LoaiDuyet] = {}


def dang_ky(loai: LoaiDuyet) -> LoaiDuyet:
    _LOAI[loai.khoa] = loai
    return loai


def bo_dang_ky(khoa: str) -> None:
    _LOAI.pop(khoa, None)


def lay(khoa: str) -> LoaiDuyet:
    loai = _LOAI.get(khoa)
    if loai is None:
        raise LoiDuyet("TYPE_NOT_FOUND", "Không có loại chứng từ này trong quy trình duyệt.", 404)
    return loai


def tim(khoa: str) -> LoaiDuyet | None:
    return _LOAI.get(khoa)


def tat_ca() -> list[LoaiDuyet]:
    return list(_LOAI.values())
