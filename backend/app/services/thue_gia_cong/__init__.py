"""Thuê gia công — service (spec docs/superpowers/specs/2026-11-13-module-gia-cong-ngoai-design.md).

Lệnh sản xuất chỉ gắn cờ "Thuê ngoài" trên bước. Phát hành sinh VIỆC gia công vào danh sách
(`viec.py`); màn chỉ có một danh sách việc (`danh_sach_viec.py`, spec 2026-12-24) và bốn thao tác Đặt
nhà, Mang đi, Nhận về, Huỷ lần cuối (`thao_tac.py`), phía sau vẫn là Đơn / Phiếu giao / Phiếu nhận. Việc của tổ,
ghi sản lượng, KCS chỉ nhìn công việc thuê ngoài, không ghi.
"""
from __future__ import annotations

# Câu chặn chung cho mọi cửa xưởng (bàn tổ, ghi lần, KCS) gặp công việc thuê gia công.
CHAN_XUONG = (
    "Công việc thuê gia công — giao nhận ở màn Thuê gia công, không làm ở Việc của tổ hay KCS."
)

def cau_chan_xuong() -> str:
    """`CHAN_XUONG` theo bản cài: `kcs` tắt thì không nhắc KCS."""
    from ...phan_he import KCS, tat

    return CHAN_XUONG.replace(" hay KCS", "") if tat(KCS) else CHAN_XUONG


# Bàn giao của bước trước sang công việc thuê gia công: nhà gia công nhận bằng nút Mang đi.
CHAN_NHAN_TAY = (
    "Bước sau là việc thuê gia công — hàng đi bằng nút Mang đi ở màn Thuê gia công, "
    "không xác nhận tay ở đây."
)


class TgcXungDot(ValueError):
    """Chứng từ vừa bị người khác đổi (lệch `version`) — router dịch 409."""


def la_thue_ngoai(cv) -> bool:
    """Công việc thuộc một việc thuê gia công (không vào bàn tổ, không ghi sản lượng, không KCS)."""
    return getattr(cv, "tgc_viec_id", None) is not None


def so_vi(v) -> str:
    """Số kiểu Việt cho câu nhật ký: 5.000 · 1.250,5 · 1.000.000 (định dạng LÚC GHI)."""
    x = round(float(v), 3)
    nguyen, _, le = f"{abs(x):,.3f}".partition(".")
    le = le.rstrip("0")
    chu = nguyen.replace(",", ".") + ("," + le if le else "")
    return ("-" if x < 0 else "") + chu


def nhan_dv_chang(bang: dict[str, str], ma: str | None) -> str:
    """Nhãn đơn vị của bán thành phẩm / dòng đơn: cột giữ MÃ CHẶNG (`to` → "tờ in"), mã ngoài
    chặng mới tra danh mục Đơn vị. Cùng luật `nhanChang` ở `frontend/src/pages/lsxBuoc.ts`, để câu
    máy chủ dựng (chip trên lệnh, nhật ký, câu chặn) nói cùng chữ với màn."""
    from ...models.don_vi_do import nhan_tram
    from ...repositories.don_vi_do_repo import nhan_don_vi
    return nhan_tram(ma, ngan=True) or nhan_don_vi(bang, ma)


def kiem_version(obj, expected: int | None, ten: str = "Chứng từ") -> None:
    if expected is not None and int(expected) != int(obj.version):
        raise TgcXungDot(f"{ten} vừa được người khác cập nhật — tải lại rồi làm tiếp.")


def chot(db, sau: list | None, *viec) -> None:
    """Kết thúc một bước ghi. `sau` bỏ trống: commit rồi chạy `viec` (báo kho, nạp lại nhu cầu…). Có
    danh sách: chỉ flush và xếp `viec` vào đó — bên gọi gộp nhiều bước trong MỘT giao dịch
    (`thao_tac.py`), commit một lần rồi mới chạy."""
    if sau is None:
        db.commit()
        for f in viec:
            f()
    else:
        db.flush()
        sau.extend(viec)
