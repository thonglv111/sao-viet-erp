"""Engine tính giá vốn THEO THÀNH PHẦN — hàm THUẦN (không I/O, không ORM).

Bản REDESIGN (theo `docs/redesign-tinh-gia.md` §0/§1.6): giá vốn theo SẢN LƯỢNG, KHÔNG hệ số.
CHI PHÍ CHỈ 2 LOẠI DÒNG (không còn rổ A/B/C/D):

  • Nguyên vật liệu (nvl) ← giấy + vật tư in ấn (kẽm/mực/keo/màng…).
  • Công đoạn (cong_doan) ← MỌI công đoạn (chế bản/kẽm · in · gia công) theo thứ tự routing.

Quy cách in (mẫu/cách/màu/kẽm) chỉ MÔ TẢ + phơi biến (so_mau/so_mat/so_kem) cho công thức — KHÔNG
phải rổ chi phí. Giá vốn = Σ dòng nvl + Σ dòng công đoạn.

BỐN KHỔ (mm) — không lẫn:
  ① khổ giấy nguyên (kho_ng_dai/rong) — MUA về, tính tiền giấy.
  ② khổ tờ in (kho_in_dai/rong)       — chạy máy, tính số lượt + bình bài. Thiếu → = ① (không xả).
  ③ khổ thành phẩm (dai/rong_thanh_pham) — input bình bài.
  ④ con/tờ = tự bình bài ③ lên ② (trừ chừa); override bằng so_con khi con_auto=False.

HAI PHÉP CHIA:
  • Xả giấy ① → ②: số mảnh = fit hình học của ② lên ① (min 1).
  • Bình bài ② → ④: con = fit hình học của ③ lên (② − chừa).

KHÔNG hệ số (mọi hệ số khoán/quy đổi = 1 → đã gỡ). Giá vốn → BỎ QUA lợi nhuận dòng finishing.
"""
from __future__ import annotations

import ast
import operator
import re
from collections.abc import Iterable
from functools import lru_cache
from math import ceil, floor

from ..phan_he import chu_con
from .routing_engine import basis_qty, compute_step_cost
# TRẠM dòng giấy, KHÔNG phải mã đơn vị: chuỗi bù hao khoá hệ số và đọc mốc số tờ theo trạm, để
# xưởng khai mã riêng cho một chặng (`to_in` gắn cờ *tờ in*) vẫn khớp. Xem `services/dong_giay.py`.
from ..models.don_vi_do import TRAM_CAI, TRAM_CON, TRAM_TAY, TRAM_TO, TRAM_TO_NGUYEN
from ..models.khuon_be import LOAI_KHUON
from .bien_cong_thuc import MA_TANG_BUOC_TIEN, ma_hop_le, ngu_canh_phieu
from .bu_hao_engine import chuoi_nguoc_dv, kiem_chuoi_don_vi
from .dong_giay import dich_chuoi


def tran_len(x: float) -> int:
    """`ceil` có dung sai 1e-9: hệ số phân số (`con / k`) nhân ngược lại hay lệch float vài e-16,
    `ceil` thường đẩy một tờ thừa (vd 1062 / (9/125) ra 14750,0000000002 → 14751 thay vì 14750)."""
    return ceil(x - 1e-9)


def san_xuong(x: float) -> int:
    """`floor` có dung sai 1e-9, cùng lý do với `tran_len`."""
    return floor(x + 1e-9)


def so_mat_in(quy_cach_in) -> int:
    """Số MẶT in của một tờ: 1 mặt = 1; 2 mặt, tự trở, trở nhíp = 2 (bằng số lượt qua máy)."""
    return 1 if (quy_cach_in or "mot_mat") == "mot_mat" else 2


def so_to_moi_sp(so_trang, trang_moi_tay, quy_cach_in) -> int:
    """Số TỜ in mỗi sản phẩm (`so_to_per_sp`). NGUỒN DUY NHẤT.

    - SÁCH (trang mỗi tay > 1): số tay = `ceil(so_trang / trang_moi_tay)`.
    - TỜ RỜI (trang mỗi tay = 1): mỗi tờ chứa `số mặt` trang → `ceil(so_trang / số mặt)`; làm tròn
      lên theo từng sản phẩm. `so_trang = 1` luôn ra 1 tờ, y như trước.
    """
    st = max(int(_f(so_trang) or 1), 1)
    tmt = max(int(_f(trang_moi_tay) or 1), 1)
    if tmt > 1:
        return max(ceil(st / tmt), 1)
    return max(ceil(st / so_mat_in(quy_cach_in)), 1)


def so_kem_goi_y(muc_a, muc_b, quy_cach_in, so_trang, trang_moi_tay) -> int:
    """Số kẽm máy GỢI Ý = kẽm mỗi tay × (số tay nếu sách, 1 nếu tờ rời). Tờ rời coi mọi trang cùng
    nội dung; trang khác nhau thì người sửa số kẽm tay (`so_kem_tay`)."""
    kem = so_kem_moi_tay(muc_a, muc_b, quy_cach_in)
    if max(int(_f(trang_moi_tay) or 1), 1) > 1:
        return kem * so_tay_moi_cuon(trang_moi_tay=trang_moi_tay, so_trang=so_trang)
    return kem


# Đổi một trong các thông số này thì số kẽm đã sửa tay bị bỏ, quay về số gợi ý. Dùng chung cho
# phiếu (FE) và lệnh SX (`ap_quy_cach`).
KHOA_DIEN_LAI_KEM = frozenset({"muc_a", "muc_b", "quy_cach_in", "so_trang", "trang_moi_tay"})


def cau_to_sang_cai(*, trang_moi_tay, so_trang, con, quy_cach_in=None) -> float:
    """Hệ số cầu `tờ in → cái` của MỘT sản phẩm. NGUỒN SỰ THẬT DUY NHẤT cho cả tính giá, lệnh sản
    xuất và bài ghép — ba tầng tự suy riêng thì ba số khác nhau cho cùng một cuốn sách.

    BA KIỂU, `trang_moi_tay` và số trang là thứ phân biệt (không cần thêm cờ nào):

    - **GẤP TAY** (sách, trang mỗi tay > 1): tờ in gấp NGUYÊN VẸN thành một tay → 1 tờ = 1 tay,
      một cuốn cần `so_tay` tờ. Hệ số **`1/so_tay`**, NHỎ HƠN 1. Tờ không bị cắt rời nên `con`
      KHÔNG vào công thức — nó chỉ để vẽ sơ đồ bình bài và kiểm khổ có vừa tờ.
    - **CẮT RỜI** (tờ rơi, danh thiếp, hộp; số trang 1): một tờ cắt ra `con` cái.
    - **TỜ RỜI NHIỀU TỜ** (sổ ruột kẻ 100 tờ…): mỗi sản phẩm cần `k = so_to_moi_sp` tờ, một tờ ra
      `con` mảnh → hệ số **`con / k`**. `k = 1` thì quay về nhánh cắt rời.

    Lấy `con` cho cả hai kiểu là sai hẳn với sách: 10 tờ mới ra 1 cuốn mà tính thành 1 tờ ra N
    cuốn thì số giấy hụt đúng `con × so_tay` lần, và hụt một chiều (không bao giờ thừa).

    `so_tay` TÍNH LẠI từ `so_trang / trang_moi_tay`; đừng nhận `so_to_per_sp` đã lưu — đó là số
    engine GHI RA, snapshot của nó thiu ngay khi ai sửa số trang mà không chạy lại.
    """
    tmt = max(int(_f(trang_moi_tay) or 1), 1)
    if tmt > 1:
        return 1.0 / so_tay_moi_cuon(trang_moi_tay=trang_moi_tay, so_trang=so_trang)
    c = float(max(int(_f(con) or 0), 1))
    k = so_to_moi_sp(so_trang, trang_moi_tay, quy_cach_in)
    return c / k


def so_tay_moi_cuon(*, trang_moi_tay, so_trang) -> int:
    """Số TAY (= số tờ in) của một cuốn. `ceil(số trang / trang mỗi tay)`, tối thiểu 1."""
    tmt = max(int(_f(trang_moi_tay) or 1), 1)
    return max(ceil(max(_f(so_trang), 1.0) / tmt), 1)


def la_gap_tay(quy_cach) -> bool:
    """Sản phẩm GẤP TAY (sách) hay CẮT RỜI?

    Dùng ĐÚNG tiêu chí `cau_to_sang_cai` dùng để chọn nhánh `1/so_tay` — hai chỗ hỏi cùng một câu
    thì không thể trả lời lệch nhau. Ai cần biết "lệnh này có phải sách không" thì gọi hàm này,
    đừng tự gõ lại `trang_moi_tay > 1` ở chỗ khác.
    """
    return max(int(_f((quy_cach or {}).get("trang_moi_tay")) or 1), 1) > 1


def la_nhieu_to_roi(quy_cach) -> bool:
    """Tờ RỜI mà mỗi sản phẩm cần HƠN MỘT tờ (sổ ruột 100 tờ…): không ghép bài được, vì mỗi sản phẩm
    góp `k` tờ chứ không góp một bố cục tờ như mô hình bài ghép giả định."""
    qc = quy_cach or {}
    if la_gap_tay(qc):
        return False
    return so_to_moi_sp(qc.get("so_trang"), qc.get("trang_moi_tay"), qc.get("quy_cach_in")) > 1


MUC_PROCESS = ("C", "M", "Y", "K")


def tap_muc(v) -> list[str]:
    """Chuẩn hoá tập mực của MỘT mặt: viết hoa, bỏ khoảng trắng thừa, bỏ trùng, GIỮ THỨ TỰ khai.

    Không có danh mục mực nên chuẩn hoá chuỗi là hàng rào duy nhất chống `185C` / `185 c` /
    ` 185C ` thành ba mực khác nhau. An toàn vì hợp `A ∪ B` chỉ tính trong phạm vi MỘT thành phần
    (ruột và bìa là hai bộ bản riêng), tức mã chỉ cần khớp trong tầm một cái form — và UI cho bấm
    lại mã của mặt kia thay vì gõ lại.
    """
    if not isinstance(v, (list, tuple)):
        return []
    out: list[str] = []
    for x in v:
        ma = " ".join(str(x or "").split()).upper()
        if ma and ma not in out:
            out.append(ma)
    return out


def tap_muc_tu_so(so_mau_a, so_mau_b, so_mau_pha) -> tuple[list[str], list[str]]:
    """Dựng tập mực TỪ ba con số cũ — luật DUY NHẤT để đọc dữ liệu chưa khai mực.

    Dùng ở hai chỗ và phải giống hệt nhau: migration `0154` backfill DB, và engine đọc thành phần
    do seed/script dựng tay (chúng bơm số chứ không bơm tập). Viết hai bản là hai chỗ để lệch.

    `N màu process` → tiền tố `[K, C, M, Y]` (đen trước — xưởng gọi "1 màu" là đen), màu pha gắn
    vào mặt A. Hệ quả CỐ Ý: tập bên ít màu luôn là con của bên nhiều màu, nên `|A ∪ B| = max` —
    đúng bằng số kẽm tự trở mà engine cũ tính, và ba số dẫn xuất quay về y hệt giá trị vào.
    Nói cách khác: dữ liệu chỉ-có-số KHÔNG đổi giá; chỉ ai khai mực thật mới thấy số kẽm khác.
    """
    n_a = max(int(_f(so_mau_a)), 0)
    n_b = max(int(_f(so_mau_b)), 0)
    n_pha = max(int(_f(so_mau_pha)), 0)
    proc = list(("K", "C", "M", "Y"))
    # Quá 4 là dữ liệu lạ (process chỉ có 4) — phần dư thành mực chưa rõ tên nhưng vẫn đếm đủ bản.
    # Đặt tên theo MẶT để hai bên không vô tình gộp làm một khi hợp tập.
    a = proc[:n_a] + [f"MỰC A{i}" for i in range(5, n_a + 1)]
    b = proc[:n_b] + [f"MỰC B{i}" for i in range(5, n_b + 1)]
    a += [f"PHA {i}" for i in range(1, n_pha + 1)]
    return a, b


def muc_hieu_luc(muc_a, muc_b, quy_cach_in) -> tuple[list[str], list[str]]:
    """`(mực mặt A, mực mặt B)` ĐANG CÓ HIỆU LỰC theo quy cách in. LUẬT DUY NHẤT: in 1 mặt thì
    mặt B KHÔNG tồn tại với mọi phép đếm màu/mực và mọi chỗ hiển thị.

    UI chỉ ẩn mặt B khi chọn 1 mặt chứ không xoá `muc_b` (đổi lại AB thì mực B hiện lại — cố ý giữ),
    nên phiếu nhân bản từ mẫu 2 mặt còn mực B sót trong DB. Mọi nơi đếm/hiện mực B phải đi qua đây."""
    a, b = tap_muc(muc_a), tap_muc(muc_b)
    if quy_cach_in == "mot_mat":
        return a, []
    return a, b


def so_kem_moi_tay(muc_a, muc_b, quy_cach_in: str) -> int:
    """Số bản kẽm cho MỘT tay (một bài in). NGUỒN SỰ THẬT DUY NHẤT của công thức kẽm.

    - **AB** (sheetwise): hai mặt hai bộ bản riêng → `|A| + |B|`. Cùng một Pantone dùng ở cả hai
      mặt vẫn phải ra hai bản, nên cộng chứ không hợp.
    - **Tự trở / trở nhíp** (work-and-turn / work-and-tumble): cả hai mặt nằm CHUNG một bộ bản,
      in xong lật tờ chạy lại chính bản đó → `|A ∪ B|`. Mỗi mực riêng biệt vẫn cần một bản riêng.
      Hai kiểu này khác nhau ở TRỤC LẬT (rủi ro chồng màu, khổ giấy), không khác số bản.
    - **1 mặt**: `|A|`.

    `max(|A|, |B|)` là rút gọn SAI cho nhánh tự trở — nó chỉ đúng khi tập mặt ít màu nằm gọn trong
    tập mặt kia. Mặt A `CMYK` với mặt B `185C` phải ra 5 bản, `max` ra 4 và thiếu đúng bản Pantone.
    """
    a, b = tap_muc(muc_a), tap_muc(muc_b)
    if quy_cach_in == "mot_mat":
        return len(a)
    if quy_cach_in in ("tu_tro", "tro_nhip"):
        return len(set(a) | set(b))
    return len(a) + len(b)


def so_mau_dan_xuat(muc_a, muc_b) -> tuple[int, int, int]:
    """`(so_mau_a, so_mau_b, so_mau_pha)` suy từ tập mực — GIỮ ĐÚNG NGHĨA CŨ của ba cột đó.

    `so_mau_a/b` đếm mực PROCESS mỗi mặt; `so_mau_pha` đếm mực pha PHÂN BIỆT của cả hai mặt gộp
    lại (một Pantone dùng ở hai mặt vẫn là một màu pha phải pha). Giữ nguyên nghĩa để công thức
    mực `so_mau_a + so_mau_b + so_mau_pha`, `_may_fit`, lệnh SX, bài ghép và báo giá không phải
    sửa dòng nào — và để phiếu cũ sau backfill ra y hệt số đang lưu.
    """
    a, b = tap_muc(muc_a), tap_muc(muc_b)
    proc = set(MUC_PROCESS)
    pha = {m for m in a + b if m not in proc}
    return (
        sum(1 for m in a if m in proc),
        sum(1 for m in b if m in proc),
        len(pha),
    )


def dem_mau_cong_thuc(muc_a, muc_b, quy_cach_in: str) -> tuple[int, int, int]:
    """Ba biến màu của công thức — `(so_mau, so_mau_pha, so_mau_phu)`. NGUỒN DUY NHẤT cho phiếu,
    lệnh và bài ghép (16/10/2026).

    - `so_mau` "Số màu in" = SỐ KẼM MỘT TAY, đổi theo quy cách in (`so_kem_moi_tay`): mặt A CMYK +
      Pantone, mặt B y hệt ⇒ AB 10 · tự trở/trở nhíp 5 · 1 mặt 5. Tiền in tính theo bản lên máy.
    - `so_mau_pha` "Số màu pha" = số KẼM màu pha, cùng luật: AB đếm riêng từng mặt (Pantone ở hai
      mặt là hai bản), tự trở/trở nhíp hợp hai mặt. Nhờ vậy `so_mau - so_mau_pha` = kẽm màu thường.
    - `so_mau_phu` "Số màu phủ giấy" = màu process mặt A + mặt B + màu pha phân biệt — ĐÚNG nghĩa
      cũ của `so_mau` (trước 16/10/2026). Tự trở vẫn phủ mực cả hai mặt giấy, nên mực, giờ máy
      (`so_mau / so_mat <= 4`), bình bài phải đếm theo số này; mg 0414 đã chuyển các công thức đó.
    """
    a, b = muc_hieu_luc(muc_a, muc_b, quy_cach_in)
    sa, sb, sp = so_mau_dan_xuat(a, b)
    proc = set(MUC_PROCESS)
    pa = [m for m in a if m not in proc]
    pb = [m for m in b if m not in proc]
    if quy_cach_in == "mot_mat":
        kem_pha = len(pa)
    elif quy_cach_in in ("tu_tro", "tro_nhip"):
        kem_pha = len(set(pa) | set(pb))
    else:
        kem_pha = len(pa) + len(pb)
    return so_kem_moi_tay(a, b, quy_cach_in), kem_pha, sa + sb + sp


def _f(v, d: float = 0.0) -> float:
    if v is None:
        return d
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _i(v, d: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


def _r(v: float) -> float:
    """Làm tròn 2 số lẻ → number (JSON)."""
    return round(_f(v), 2)


OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

# So sánh — CHỈ dùng làm điều kiện của `if(...)`, không hỗ trợ chuỗi kiểu `1 < x < 10` (đó là AND
# ẩn, ngoài phạm vi đã chốt: có nhiều điều kiện thì lồng `if` chứ không AND/OR).
COMPARATORS = {
    ast.Lt: operator.lt,
    ast.Gt: operator.gt,
    ast.LtE: operator.le,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}

FUNCTIONS = {
    'ceil': ceil,
    'floor': floor,
    'round': round,
    'max': max,
    'min': min,
    'if': lambda dieu_kien, dung, sai: dung if dieu_kien else sai,
}

MATH_FUNCS = {"ceil", "floor", "round", "max", "min", "if"}


def _eval_node(node, variables: dict) -> float:
    if isinstance(node, ast.Num):
        return float(node.n)
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError(f"Hằng số không hợp lệ: {node.value}")
    elif isinstance(node, ast.Name):
        name = node.id
        if name in variables:
            return float(variables[name] or 0.0)
        raise ValueError(f"Biến không xác định: {name}")
    elif isinstance(node, ast.BinOp):
        left = _eval_node(node.left, variables)
        right = _eval_node(node.right, variables)
        op_type = type(node.op)
        if op_type in OPERATORS:
            return OPERATORS[op_type](left, right)
        raise ValueError(f"Toán tử không được hỗ trợ: {op_type}")
    elif isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand, variables)
        op_type = type(node.op)
        if op_type in OPERATORS:
            return OPERATORS[op_type](operand)
        raise ValueError(f"Toán tử một ngôi không được hỗ trợ: {op_type}")
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Gọi hàm không hợp lệ")
        func_name = node.func.id
        if func_name == 'if_':  # 'if' là từ khoá Python, xem ghi chú tại _CHUYEN_TU_IF trong safe_eval
            func_name = 'if'
        if func_name not in FUNCTIONS:
            raise ValueError(f"Hàm không được hỗ trợ: {func_name}")
        args = [_eval_node(arg, variables) for arg in node.args]
        if func_name == 'if':
            return FUNCTIONS['if'](*args)
        return float(FUNCTIONS[func_name](*args))
    elif isinstance(node, ast.Compare):
        if len(node.ops) != 1:
            raise ValueError("Chỉ so sánh 1 điều kiện (vd a > b), không so chuỗi kiểu a > b > c")
        op_type = type(node.ops[0])
        if op_type not in COMPARATORS:
            raise ValueError(f"Toán tử so sánh không được hỗ trợ: {op_type}")
        left = _eval_node(node.left, variables)
        right = _eval_node(node.comparators[0], variables)
        return COMPARATORS[op_type](left, right)
    else:
        raise ValueError(f"Cú pháp không được hỗ trợ: {type(node)}")


# `if` là từ khoá Python — ast.parse("if(...)") nổ SyntaxError trước khi kịp vào _eval_node.
# Đổi tên thành `if_(` chỉ để qua cửa parser; _eval_node dịch ngược lại 'if' khi tra FUNCTIONS.
_CHUYEN_TU_IF = re.compile(r'\bif\s*\(')


def _chuan_hoa(expr_str: str) -> str:
    """Chữ người gõ → cú pháp Python: × ÷ − và `if(` (xem `_CHUYEN_TU_IF`).

    Tách khỏi `safe_eval` để `kiem_cong_thuc` chuẩn hoá y hệt. Hai nơi chuẩn hoá lệch nhau thì có câu
    lưu được mà chạy không được — đúng cái bệnh muốn vá.
    """
    expr_str = expr_str.replace('×', '*').replace('÷', '/').replace('−', '-')
    return _CHUYEN_TU_IF.sub('if_(', expr_str).strip()


def _loi(msg: str):
    def ham(variables):
        raise ValueError(msg)
    return ham


def _bien_dich(node):
    """Cây → hàm `(variables) → số`, ra ĐÚNG số và ĐÚNG câu lỗi như `_eval_node` — lỗi nổ lúc CHẠY,
    cùng thứ tự duyệt (vế trái trước, đối số trước toán tử). Kỳ lương chạy một công thức cho hàng
    nghìn lần ghi: duyệt cây bằng chuỗi `isinstance` mỗi lần là phần đắt của `safe_eval`."""
    if isinstance(node, ast.Num):
        n = node.n
        return lambda variables: float(n)
    if isinstance(node, ast.Constant):
        val = node.value
        if isinstance(val, (int, float)):
            return lambda variables: float(val)
        return _loi(f"Hằng số không hợp lệ: {val}")
    if isinstance(node, ast.Name):
        name = node.id

        def bien(variables):
            if name in variables:
                return float(variables[name] or 0.0)
            raise ValueError(f"Biến không xác định: {name}")
        return bien
    if isinstance(node, ast.BinOp):
        trai, phai, op_type = _bien_dich(node.left), _bien_dich(node.right), type(node.op)

        def hai_ngoi(variables):
            left = trai(variables)
            right = phai(variables)
            if op_type in OPERATORS:
                return OPERATORS[op_type](left, right)
            raise ValueError(f"Toán tử không được hỗ trợ: {op_type}")
        return hai_ngoi
    if isinstance(node, ast.UnaryOp):
        con, op_type = _bien_dich(node.operand), type(node.op)

        def mot_ngoi(variables):
            operand = con(variables)
            if op_type in OPERATORS:
                return OPERATORS[op_type](operand)
            raise ValueError(f"Toán tử một ngôi không được hỗ trợ: {op_type}")
        return mot_ngoi
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            return _loi("Gọi hàm không hợp lệ")
        func_name = node.func.id
        if func_name == 'if_':  # xem `_eval_node`
            func_name = 'if'
        if func_name not in FUNCTIONS:
            return _loi(f"Hàm không được hỗ trợ: {func_name}")
        doi = [_bien_dich(arg) for arg in node.args]

        def goi(variables):
            args = [d(variables) for d in doi]
            if func_name == 'if':
                return FUNCTIONS['if'](*args)
            return float(FUNCTIONS[func_name](*args))
        return goi
    if isinstance(node, ast.Compare):
        if len(node.ops) != 1:
            return _loi("Chỉ so sánh 1 điều kiện (vd a > b), không so chuỗi kiểu a > b > c")
        op_type = type(node.ops[0])
        if op_type not in COMPARATORS:
            return _loi(f"Toán tử so sánh không được hỗ trợ: {op_type}")
        trai, phai = _bien_dich(node.left), _bien_dich(node.comparators[0])

        def so_sanh(variables):
            left = trai(variables)
            right = phai(variables)
            return COMPARATORS[op_type](left, right)
        return so_sanh
    return _loi(f"Cú pháp không được hỗ trợ: {type(node)}")


@lru_cache(maxsize=2048)
def _ham_cong_thuc(expr_str: str):
    """Hàm tính của một công thức (`_bien_dich` cây của nó) — kỳ lương chạy cùng một công thức hàng
    nghìn lần ghi. Câu lỗi cú pháp không vào cache (ngoại lệ không được nhớ)."""
    return _bien_dich(ast.parse(_chuan_hoa(expr_str), mode='eval').body)


def safe_eval(expr_str: str, variables: dict) -> float:
    if not expr_str or not expr_str.strip():
        return 0.0
    try:
        result = _ham_cong_thuc(expr_str)(variables)
        if isinstance(result, bool):
            raise ValueError("Kết quả là điều kiện đúng/sai — cần bọc trong if(dieu_kien, dung, sai)")
        return float(result)
    except Exception as e:
        raise ValueError(f"Lỗi công thức: {e}")


class _MoiBienDeuCo(dict):
    """Bộ biến “cái gì cũng có” — dùng khi chỉ muốn xét CÚ PHÁP, không xét tên biến."""

    def __contains__(self, key) -> bool:
        return True

    def __getitem__(self, key) -> float:
        return 1.0


# Lỗi do CHÍNH bộ số giả gây ra chứ không phải do câu khai sai: mọi biến đều bằng 1 nên `a - b`
# thành 0 rồi có ai đó chia cho nó, hoặc `2 ** 99999` tràn số. Câu vẫn hợp lệ — số THẬT lúc chạy
# mới quyết định được, và chặn ở đây là chặn oan.
_LOI_CUA_SO_GIA = (ZeroDivisionError, OverflowError)


def kiem_cong_thuc(cong_thuc: str | None, *, nhan: str, loai: str | None = None,
                   bien_them: Iterable[str] = ()) -> None:
    """Kiểm MỘT câu công thức lúc LƯU, khi chưa có số thật. Hợp lệ thì im, sai thì `ValueError`.

    Trước 07/09/2026 không tầng nào ở server kiểm: `PUT /api/vat-lieu-kho/giay/6` với
    `dinh_luong * dai_nguyen * rong_nguyen *` (thừa dấu nhân cuối) trả về 200 OK, câu hỏng nằm im
    trong DB tới lúc bảng cân đối vật tư gọi mới nổ — nổ ở MÀN KHÁC, cách chỗ gõ sai nhiều ngày,
    nên chẳng ai lần được về ô đã gõ. `bien_cong_thuc.ma_hop_le` vốn đã ghi "validator hai tầng
    dùng chung tập này": tầng trình duyệt có sẵn (`fields/FormulaField.tsx` — nhưng nó chỉ đếm
    ngoặc và soi tên chip, không bắt được dấu phép tính thừa), tầng này là tầng còn thiếu, và là
    tầng DUY NHẤT chặn được hai đường không đi qua màn khai: nhập Excel và gọi thẳng API.

    Chạy chính `_eval_node` với bộ số giả thay vì viết một bộ luật riêng: luật chỉ nằm ở engine,
    thêm hàm/toán tử ở đó là ô khai nhận ngay, không phải sửa hai chỗ rồi lệch. Đổi lại phải bỏ
    qua lỗi số học của chính bộ số giả — xem `_LOI_CUA_SO_GIA`.

    `loai` = một trong `bien_cong_thuc.LOAI`, tra ra tập biến ô ấy cho phép; để None thì chỉ xét
    cú pháp. `nhan` = tên ô ĐÚNG NHƯ TRÊN MÀN KHAI, vì câu lỗi này hiện thẳng cho người gõ.
    """
    if not cong_thuc or not cong_thuc.strip():
        return
    if loai:
        bien = {**dict.fromkeys(ma_hop_le(loai), 1.0), **dict.fromkeys(bien_them, 1.0)}
    else:
        bien = _MoiBienDeuCo()
    try:
        node = ast.parse(_chuan_hoa(cong_thuc), mode='eval').body
    except SyntaxError:
        raise ValueError(
            f"{nhan}: câu “{cong_thuc.strip()}” chưa viết xong hoặc sai cú pháp — soi lại dấu "
            f"phép tính thừa/thiếu và dấu ngoặc.")
    try:
        ket_qua = _eval_node(node, bien)
    except _LOI_CUA_SO_GIA:
        return
    except Exception as e:  # noqa: BLE001 — mọi lỗi còn lại đều là câu khai sai
        raise ValueError(f"{nhan}: {e}")
    if isinstance(ket_qua, bool):
        raise ValueError(
            f"{nhan}: câu này ra ĐÚNG/SAI chứ không ra số — bọc trong if(dieu_kien, dung, sai).")


# Biến ĐƠN GIÁ mà công thức vật tư / giấy có thể dùng. Đặt hết = 1 thì công thức tiền nhả ra chính
# LƯỢNG — xem `luong_tu_cong_thuc`. Mỗi ô một biến giá, tên nói rõ của ai (11/08/2026).
_BIEN_DON_GIA = ("don_gia_giay", "don_gia_vat_tu")


def _don_gia_co_so(don_gia: float, don_vi_gia: str | None) -> float:
    """Đơn giá quy về ĐƠN VỊ CƠ SỞ mà công thức đang đếm — khai đ/tấn thì về đ/kg.

    Trước 11/08/2026 việc này làm bằng một biến RIÊNG (`don_gia_kg`) phơi ra cho người dùng, thành
    ra ô Giấy có hai chip "Đơn giá" và "Đơn giá theo cân" cho cùng một số ở mọi mặt hàng đang có
    (23/23 dòng giấy khai đ/kg), rồi lặng lẽ lệch 1.000 lần ở đúng ca hiếm. Chủ chốt bỏ: quy đổi
    là việc của MÁY, người khai chỉ nên thấy một chip.
    """
    return don_gia / 1000.0 if don_vi_gia == "tan" else don_gia


def luong_tu_cong_thuc(formula_str: str, eval_ctx: dict) -> float | None:
    """LƯỢNG tiêu thụ suy ngược từ công thức TIỀN — đặt mọi biến đơn giá = 1 (Đợt 4 · L).

    Công thức tiền của vật tư luôn có dạng *lượng × đơn giá* (tiền bắt buộc tỉ lệ thuận với giá),
    nên thay đơn giá bằng 1 thì kết quả chính là lượng, theo đúng đơn vị của đơn giá::

        mực CMYK  `so_mau_phu * dai_in * rong_in * don_gia_vat_tu * to_dau_vao * 0.0003` → **kg**
        màng bóng `dai_in * rong_in * don_gia_vat_tu * to_sau_in`                → **m²**

    (Chú thích cũ ở đây nói hai công thức trên "sai thang 10⁶ vì `dai_in`/`rong_in` là milimét" —
    ĐÃ LỖI THỜI, gỡ 11/08/2026. Engine chia 1000 TRƯỚC khi bơm nên trong công thức chúng là MÉT:
    mực CMYK ra 14,02 kg cho 11.683 m² = 1,20 g/m², đúng mức thực tế của offset 4 màu.)

    Hàm này trả đúng cái công thức nói, kể cả khi công thức sai: nó không có cách nào biết xưởng
    định lấy đơn vị gì.

    Cách này KHÔNG đụng công thức tính giá và KHÔNG bắt khai định mức riêng — đúng ranh giới plan
    chốt: kế hoạch chỉ *hỏi* "lệnh này cần bao nhiêu" rồi đọc con số.

    Trả `None` (KHÔNG đoán) khi công thức không hề nhắc tới đơn giá — vd một khoản phí phẳng
    `50000`: đặt đơn giá = 1 sẽ ra "50000 kg", một con số vô nghĩa mà lại trông như thật.
    """
    if not formula_str or not formula_str.strip():
        return None
    if not any(re.search(rf"\b{b}\b", formula_str) for b in _BIEN_DON_GIA):
        return None
    ctx = dict(eval_ctx)
    for b in _BIEN_DON_GIA:
        ctx[b] = 1.0
    try:
        luong = safe_eval(formula_str, ctx)
    except Exception:
        return None
    return luong if luong > 0 else None


_CO_HAM_RUT_GON = re.compile(r'\b(if|max|min)\s*\(')


def _rut_gon_the_so(formula_str: str, variables: dict) -> tuple[str, dict[str, str]]:
    """Rút gọn câu TRƯỚC khi thế số, để dòng thế số chỉ nói cái đã quyết định ra tiền:

    · `if(đk, đúng, sai)` → chỉ còn NHÁNH đang được dùng (không in lại cả cây if với số).
    · `max(...)` / `min(...)` → giữ hàm, nhưng mỗi vế PHỨC HỢP được tính sẵn ra một số, để người
      đọc so ngay vế nào thắng. Vế đơn (một biến / một hằng) giữ nguyên để còn thấy tên + đơn vị.

    Vế tính sẵn được thay bằng tên giữ chỗ, trả kèm bảng {tên giữ chỗ: số đã định dạng} cho
    `format_substituted_formula` thay lại sau cùng. Lỗi (thiếu biến…) thì trả nguyên câu: thà thế
    cả câu còn hơn thế sai nhánh."""
    giu_cho: dict[str, str] = {}
    if not formula_str or not _CO_HAM_RUT_GON.search(formula_str):
        return formula_str, giu_cho

    class _RutGon(ast.NodeTransformer):
        def visit_Call(self, node):
            ten = node.func.id if isinstance(node.func, ast.Name) else None
            if ten == "if_" and len(node.args) == 3:
                dk = _eval_node(node.args[0], variables)
                return self.visit(node.args[1] if dk else node.args[2])
            if ten in ("max", "min"):
                args = []
                for a in node.args:
                    if isinstance(a, (ast.Name, ast.Constant)):
                        args.append(a)
                        continue
                    ma = f"giu_cho_{len(giu_cho)}"
                    giu_cho[ma] = _vi_dau_vao(_eval_node(a, variables))
                    args.append(ast.Name(id=ma, ctx=ast.Load()))
                node.args = args
                return node
            self.generic_visit(node)
            return node

    try:
        cay = ast.parse(_chuan_hoa(formula_str), mode="eval")
        return ast.unparse(_RutGon().visit(cay).body), giu_cho
    except Exception:  # noqa: BLE001 — chỉ là cách BÀY, tiền đã tính ở `safe_eval`
        return formula_str, {}


def format_substituted_formula(formula_str: str, variables: dict) -> str:
    if not formula_str or not formula_str.strip():
        return ""
    formula_str, giu_cho = _rut_gon_the_so(formula_str, variables)
    # Hằng số người khai gõ thẳng vào câu (150000, 1300…) cũng định dạng vi-VN như số đã thế, nếu
    # không thì cùng một dòng có "79.520,61" cạnh "150000" (15/10/2026). Đổi sang tên giữ chỗ để
    # các bước chèn khoảng trắng phía dưới không đụng vào dấu "."/"," của số.
    def _giu_hang(m):
        ma = f"hang_so_{len(giu_cho)}"
        giu_cho[ma] = _vi_dau_vao(float(m.group(0)))
        return ma
    formula_str = re.sub(r'(?<![\w.])\d+(?:\.\d+)?(?![\w.])', _giu_hang, formula_str)
    word_regex = re.compile(r'\b([a-zA-Z_][a-zA-Z0-9_]*)\b')
    def replacer(match):
        word = match.group(1)
        if word in MATH_FUNCS:
            return word
        if word in variables:
            val = variables[word]
            return f"{word}({_vi_dau_vao(val)})"
        return word
    substituted = word_regex.sub(replacer, formula_str)
    substituted = substituted.replace('*', ' × ').replace('/', ' ÷ ').replace('-', ' − ').replace('+', ' + ')
    substituted = re.sub(r'\s+', ' ', substituted).strip()
    # Thay vế đã tính sẵn của max/min và hằng số SAU CÙNG — số có thể mang dấu "−"/"." mà các bước trên
    # lại đi chèn khoảng trắng quanh dấu phép tính.
    for ma, so in giu_cho.items():
        substituted = re.sub(rf"\b{ma}\b", so, substituted)
    return substituted


# 2 nhóm duy nhất (§1.6): Nguyên vật liệu (giấy + vật tư) · Công đoạn (chế bản/in/gia công).
_COLS = {
    "nvl": [
        {"key": "ten", "label": "Nguyên vật liệu", "align": "left", "kind": "text"},
        {"key": "so_to", "label": "SL tờ", "align": "right", "kind": "number"},
        {"key": "don_gia", "label": "Đơn giá", "align": "right", "kind": "money"},
        {"key": "thanh_tien", "label": "Số tiền", "align": "right", "kind": "money"},
        {"key": "gia_don_sp", "label": "đ/TP", "align": "right", "kind": "money"},
        {"key": "cong_thuc", "label": "Công thức thế số", "align": "left", "kind": "formula"},
    ],
    "cong_doan": [
        {"key": "ten", "label": "Công đoạn", "align": "left", "kind": "text"},
        {"key": "thanh_tien", "label": "Số tiền", "align": "right", "kind": "money"},
        {"key": "gia_don_sp", "label": "đ/TP", "align": "right", "kind": "money"},
        # Bỏ cột "Ghi chú" (25/08/2026): 100% dòng để trống nên bảng gánh một cột rỗng. Hai thứ
        # từng rơi vào đó nay về đúng chỗ — lỗi công thức đã nằm ở `warnings` + ô Diễn giải, còn
        # "thuê ngoài" đi liền TÊN BƯỚC (xem dưới) để đọc một dòng là biết ai làm.
        {"key": "cong_thuc", "label": "Công thức thế số", "align": "left", "kind": "formula"},
    ],
    # GIAO HÀNG — nhóm thứ ba, CHỈ mọc khi sản phẩm có khai phí (xem `compute_phieu`). Cùng bộ cột
    # với Công đoạn vì cùng bản chất "một khoản tiền + diễn giải", không có số tờ để bày.
    "giao_hang": [
        {"key": "ten", "label": "Giao hàng", "align": "left", "kind": "text"},
        {"key": "thanh_tien", "label": "Số tiền", "align": "right", "kind": "money"},
        {"key": "gia_don_sp", "label": "đ/TP", "align": "right", "kind": "money"},
        {"key": "cong_thuc", "label": "Công thức thế số", "align": "left", "kind": "formula"},
    ],
    # CHI PHÍ KHÁC — nhóm thứ tư, CHỈ mọc khi sản phẩm có khai khoản nào (xem `compute_phieu`).
    # Cùng bộ cột với Giao hàng: cũng là "một khoản tiền + diễn giải", không có số tờ để bày.
    "chi_phi_khac": [
        {"key": "ten", "label": "Chi phí khác", "align": "left", "kind": "text"},
        {"key": "thanh_tien", "label": "Số tiền", "align": "right", "kind": "money"},
        {"key": "gia_don_sp", "label": "đ/TP", "align": "right", "kind": "money"},
        {"key": "cong_thuc", "label": "Công thức thế số", "align": "left", "kind": "formula"},
    ],
}
_NAMES = {"nvl": "Nguyên vật liệu", "cong_doan": "Công đoạn", "giao_hang": "Giao hàng",
          "chi_phi_khac": "Chi phí khác"}
# Thứ tự nhóm trong kết quả — dùng CHUNG cho vòng gom, vòng dựng `groups` và `rows` rỗng ban đầu.
# Ba chỗ đó từng khai ba tuple giống nhau; thêm nhóm mà quên một chỗ là dòng tiền biến mất trong
# im lặng (nhóm có rows nhưng không ai gom, hoặc gom rồi không ai dựng).
_NHOM = ("nvl", "cong_doan", "giao_hang", "chi_phi_khac")


def chuan_hoa_cot(result: dict | None) -> dict | None:
    """Đắp lại `columns` của ẢNH CHỤP cũ theo khai báo HIỆN TẠI (`_COLS`) — trả bản MỚI, không sửa.

    Cột là CÁCH BÀY, không phải dữ liệu: ảnh chụp giữ nguyên số tiền của lần tính cũ (chủ ý —
    xem `tinh_gia_service`), còn bảng bày mấy cột là chuyện của hôm nay. Không có hàm này thì
    phiếu tính trước 25/08/2026 vẫn kéo theo cột "Ghi chú" đã bỏ, tới khi ai đó bấm Tính giá lại.
    """
    if not result or not isinstance(result.get("groups"), list):
        return result
    # Ảnh chụp trước khi có cột Sản phẩm: tách tiền tố "SP · " theo tên sản phẩm trong meta.
    ten_sp = sorted({(c.get("name") or "").strip()
                     for c in ((result.get("meta") or {}).get("components") or [])} - {""},
                    key=len, reverse=True)

    def _tach(r: dict) -> dict:
        if "ten_dong" in r:
            return r
        ten = r.get("ten") or ""
        for sp in ten_sp:
            if ten.startswith(f"{sp} · "):
                return {**r, "san_pham": sp, "ten_dong": ten[len(sp) + 3:]}
        return r

    groups = [{**g, "columns": _COLS.get(g.get("idx")) or g.get("columns"),
               "rows": [_tach(r) for r in g.get("rows") or []]}
              for g in result["groups"]]
    return {**result, "groups": groups}

# Loại dụng cụ ĐƯỢC PHÉP mang phí khuôn — dao lưu kho, mua một lần rồi cất kho dùng lại.
# `kem` (bản kẽm) CỐ Ý ĐỨNG NGOÀI: nó là vật tư tiêu hao, mỗi bài phơi mới, và tiền nó đã nằm
# trong công thức của bước chế bản (`so_kem × đơn giá`). Cho nó ô phí nữa là tính hai lần.
TOOLING_CO_PHI = frozenset(LOAI_KHUON)
# Nhãn đọc được của loại dao — vào thẳng tên dòng tiền ("Xén 3 mặt · phí khuôn bế"). Khớp
# `DAO_CO_PHI` bên frontend; lệch thì hai màn gọi cùng một con dao bằng hai tên.
TOOLING_NHAN = {"khuon_be": "khuôn bế đứt", "khuon_be_noi": "khuôn bế nổi",
                "khuon_ep": "khuôn ép kim", "fim": "FIM"}


def loai_khuon_cua_buoc(cd: dict) -> list[str]:
    """Loại khuôn bước này cần (chỉ loại có phí). Rỗng = bước không nhận phí khuôn."""
    if not cd.get("requires_tooling"):
        return []
    return [t for t in cd.get("tooling_types") or [] if t in TOOLING_CO_PHI]


def _loai_cua_phi_khuon(row: dict, loai_buoc: list[str]) -> str | None:
    """MỘT loại để gọi tên dòng tiền khuôn, hoặc None nếu nhiều loại. Đọc các dòng làm mới; dòng
    chưa ghi loại (phiếu cũ) thì theo loại của công đoạn."""
    loais = {k.get("loai") for k in row.get("khuons") or [] if k.get("nguon") == "lam_moi"}
    if not loais or loais == {None}:
        loais = set(loai_buoc)
    loai = next(iter(loais)) if len(loais) == 1 else None
    return loai if loai in TOOLING_CO_PHI else None


def _canh_bao_khuon(chain: list[dict]) -> list[str]:
    """Lời nhắc về phí khuôn, đọc theo NGUỒN KHUÔN sale đã chọn (chốt 04/09/2026).

    · `co_san` → im lặng: đó là một câu trả lời đúng, không phải chỗ trống bị bỏ quên.
    · `lam_moi` mà 0đ → nhắc: đã chọn làm dao mới thì phải có tiền, không thì báo giá thiếu.
    · chưa chọn (NULL, phiếu cũ) → giữ nguyên lời nhắc cũ.

    Gom MỘT câu cho cả chuỗi thay vì kêu từng bước — ba bước cần dao là ba dòng đọc rất mệt, mà
    nhắc nhiều thì người lập phiếu tắt mắt với lời nhắc.
    """
    thieu_cu: list[str] = []
    thieu_moi: list[str] = []
    for row in chain:
        cd = row.get("cong_doan") or {}
        if not loai_khuon_cua_buoc(cd):
            continue
        ten_b = row.get("ten") or cd.get("ten") or "Công đoạn"
        if any(k.get("nguon") == "lam_moi" and _f(k.get("chi_phi")) <= 0
               for k in row.get("khuons") or []):
            thieu_moi.append(ten_b)
            continue
        if _f(row.get("phi_khuon")) > 0:
            continue
        nguon = row.get("khuon_nguon")
        if nguon == "co_san":
            continue
        (thieu_moi if nguon == "lam_moi" else thieu_cu).append(ten_b)
    ra: list[str] = []
    if thieu_moi:
        ra.append(
            "Đã chọn làm khuôn mới nhưng chưa nhập tiền khuôn: "
            + ", ".join(thieu_moi) + " — báo giá đang thiếu khoản này."
        )
    if thieu_cu:
        ra.append(
            "Chưa cho biết khuôn có sẵn hay làm mới: " + ", ".join(thieu_cu)
            + " — để trống thì hiểu là dùng khuôn cũ, không tính tiền."
        )
    return ra


def _pre(name: str, label: str) -> str:
    name = (name or "").strip()
    return f"{name} · {label}" if name else label


def _ten_buoc(row: dict) -> str:
    """Tên bước để HIỆN — dòng gắn danh mục thì lấy tên SỐNG của danh mục.

    Phiếu chỉ chụp ảnh SỐ TIỀN (xem `tinh_gia_service.danh_muc_doi_sau_khi_tinh`), KHÔNG chụp
    ảnh CÁI TÊN: xưởng đổi tên một công đoạn là mọi phiếu phải gọi nó bằng tên mới, nếu không
    người đọc phiếu và người đứng máy nói hai tên cho cùng một việc. `row["ten"]` (tên chép lúc
    thêm bước) chỉ còn dùng cho dòng TỰ NHẬP — dòng không có `cong_doan_id` thì không có danh
    mục nào để hỏi. Ưu tiên `ten_hien_thi` cho khớp chip bên màn phiếu (`cdName` bên FE).
    """
    cd = row.get("cong_doan") or {}
    return cd.get("ten_hien_thi") or cd.get("ten") or row.get("ten") or "Công đoạn"


def _fit(outer_d: float, outer_r: float, inner_d: float, inner_r: float) -> int:
    """Số ô (inner) xếp vừa vào (outer) — thử cả 2 hướng, lấy max. 0 nếu không vừa."""
    if inner_d <= 0 or inner_r <= 0 or outer_d <= 0 or outer_r <= 0:
        return 0
    straight = floor(outer_d / inner_d) * floor(outer_r / inner_r)
    rotated = floor(outer_d / inner_r) * floor(outer_r / inner_d)
    return max(straight, rotated)


def _suc_chua(usable: float, canh: float) -> int:
    """Số ô xếp sát nhau trên 1 chiều: k×cạnh ≤ usable. >= 0."""
    if canh <= 0 or usable <= 0:
        return 0
    return max(floor(usable / canh), 0)


def chua_theo_chieu(tp: dict) -> tuple[float, float]:
    """Chừa của một thành phần → (chừa chiều DÀI, chừa chiều RỘNG), mm.

    NGUỒN LÀ DANH MỤC MÁY. Chừa tờ in là đặc tính của máy in, không phải của bài — khai một lần ở
    máy thì mọi phiếu chọn máy đó ăn theo:
      · DÀI  ← nhíp GIẤY (1 đầu, cạnh nạp) + đuôi/thanh màu (`nhip_giay_mm` + `duoi_thang_mau_mm`).
      · RỘNG ← lề hông ×2 (`le_hong_mm`, trừ mỗi bên).

    KHÔNG gộp một số trừ đều hai chiều — nhíp là mép máy kẹp ở CẠNH NẠP, không ăn chiều rộng.
    Chỉ dùng nhíp GIẤY; mép nhíp trên BẢN KẼM (~44mm) là chuyện khác, dùng nhầm là hụt 14-19% số con.

    Đè duy nhất còn lại: `chua_nhip` trên phiếu — khoản đổi theo job (hướng bài, cạnh nạp). Lề hông
    · đuôi · xén · cả gáy đã bỏ khỏi phiếu (mig 0139): chúng chưa từng có chỗ nhập, mà xén/gáy còn
    bị cộng đều cả hai chiều nên chỉ làm số con sai lệch âm thầm.

    ĐÂY LÀ BẢN DUY NHẤT của phép cộng này. Màn lệnh sản xuất từng tự cộng năm khoản thành một số
    rồi trừ đều hai chiều nên vẽ sơ đồ ra 105 con trong khi phiếu tính giá ra 99 — cùng một tờ,
    hai hình khác nhau.
    """
    nhip = _f(tp.get("chua_nhip")) or _f(tp.get("nhip_giay_mm"))
    duoi = _f(tp.get("duoi_thang_mau_mm"))
    le_hong = _f(tp.get("le_hong_mm"))
    return nhip + duoi, le_hong * 2


# Hộp: người dùng chỉ gõ dài × rộng × cao; phép trải ra phẳng chạy ngầm ở đây, không lộ ra UI.
# Nguồn: hộp bánh tiramisu 640 g (Want Want) 340 × 150 × 305 → khổ trải trên bảng báo giá thật 1004 × 575.
#   ngang: 2 × (340 + 150) = 980, cộng tai dán 23 = 1003 (≈ 1004 báo giá)
#   dọc:   305 + 1,8 × 150 = 575 (nắp + đáy = 1,8 × rộng)
TAI_DAN_MM = 23.0
HE_SO_NAP_DAY = 1.8


def tam_de_binh(dai: float, rong: float, cao: float = 0.0) -> dict:
    """(dài, rộng, cao) mm → tấm đem đi bình bài. ĐÂY LÀ NƠI DUY NHẤT đổi kích thước thành phẩm
    thành tấm: mọi chỗ bình bài hay lấy diện tích tấm (phiếu, lệnh, bài ghép, kho giấy) đều qua đây.

    cao ≤ 0: tấm = dài × rộng, phần lồng = 0 — y như trước khi có ô Cao.
    cao > 0: tấm_dài = 2 × (dài + rộng) + tai dán; tấm_rộng = cao + 1,8 × rộng;
             phần lồng = 0,9 × rộng (một đầu nắp; hai tấm xếp đối đầu thì nắp lồng vào nhau).
    Trả {dai, rong, long}. `long` là phần lồng dọc theo trục `rong` của tấm.
    """
    dai, rong, cao = _f(dai), _f(rong), _f(cao)
    if cao <= 0:
        return {"dai": dai, "rong": rong, "long": 0.0}
    if dai <= 0 or rong <= 0:
        return {"dai": 0.0, "rong": 0.0, "long": 0.0}
    return {"dai": 2 * (dai + rong) + TAI_DAN_MM,
            "rong": cao + HE_SO_NAP_DAY * rong,
            "long": HE_SO_NAP_DAY / 2 * rong}


def dien_tich_tam_mm2(dai: float, rong: float, cao: float = 0.0) -> float:
    """Diện tích một tấm (mm²) — dài × rộng khi không có cao. Không trừ phần lồng."""
    t = tam_de_binh(dai, rong, cao)
    return t["dai"] * t["rong"]


def dien_tich_moi_con_mm2(dai: float, rong: float, cao: float = 0.0, con: int = 1) -> float:
    """Diện tích giấy MỘT con chiếm (mm²). Có phần lồng và từ 2 con trở lên thì hai tấm kề nhau
    chồng lên phần lồng — mỗi con chỉ chiếm tấm trừ (lồng × tấm_dài). Ước cho chuỗi dài, đủ cho
    tỉ lệ lấp đầy và kg giấy; số con và số tờ KHÔNG đọc từ đây."""
    t = tam_de_binh(dai, rong, cao)
    dt = t["dai"] * t["rong"]
    return dt - t["long"] * t["dai"] if (t["long"] > 0 and _f(con) > 1) else dt


def kich_thuoc_tp_chu(dai, rong, cao=None) -> str:
    """'dài×rộng mm' hoặc 'dài×rộng×cao mm' (khi cao > 0). Rỗng nếu thiếu dài/rộng."""
    d, r, c = _f(dai), _f(rong), _f(cao)
    if d <= 0 or r <= 0:
        return ""
    ghep = [d, r] + ([c] if c > 0 else [])
    return "×".join(f"{x:g}" for x in ghep) + " mm"


def _suc_chua_long(usable: float, canh: float, long_mm: float) -> int:
    """Số tấm xếp đối đầu trên 1 chiều: n × cạnh − (n−1) × lồng ≤ usable. long_mm = 0 ⇒ như `_suc_chua`."""
    if long_mm <= 0:
        return _suc_chua(usable, canh)
    if canh <= 0 or usable < canh:
        return 0
    buoc = canh - long_mm
    if buoc <= 0:
        return 0
    return max(floor((usable - long_mm) / buoc), 0)


def binh_bai_layout(*, kho_in_dai: float, kho_in_rong: float, dai_tp: float, rong_tp: float,
                    cao_tp: float = 0.0,
                    chua_mm: float = 0.0, chua_dai_mm: float | None = None,
                    chua_rong_mm: float | None = None) -> dict:
    """Bình bài ③ lên ② (trừ chừa) — trả LAYOUT đầy đủ để FE vẽ sơ đồ ĐÚNG engine.

    CHỪA TÁCH THEO CHIỀU: `chua_dai_mm` (nhíp giấy + đuôi/thanh màu — cạnh nạp, ăn chiều DÀI) và
    `chua_rong_mm` (lề hông 2 bên — ăn chiều RỘNG). Bỏ trống CẢ HAI thì lùi về `chua_mm` trừ đều
    mỗi chiều như bản cũ — caller cũ giữ nguyên hành vi.

    Con để bình = tấm của `tam_de_binh(dai_tp, rong_tp, cao_tp)`, xếp sát nhau. Có cao thì tấm là
    hộp trải phẳng và các con xếp ĐỐI ĐẦU dọc trục tấm_rộng (xen xuôi ngược, nắp lồng vào nhau);
    thử cả hai hướng đặt tấm lên tờ. cao = 0 ⇒ ra y hệt cách xếp sát như trước.
    Bleed (tràn lề) và khe cắt giữa con đã GỠ 07/11/2026 (mg 0454).

    Trả {con, cols, rows, rotated, usable_dai, usable_rong, chua_dai, chua_rong, piece_dai,
    piece_rong, kho_in_dai, kho_in_rong, dai_tp, rong_tp, cao_tp, long_mm, long_truc}. piece_* là
    kích thước TẤM. cols = theo chiều RỘNG, rows = chiều DÀI. `long_truc` ('dai'|'rong'|None) là
    trục tờ có các con lồng nhau, `long_mm` là phần lồng giữa hai con liền kề.
    """
    chua_d = _f(chua_mm) if chua_dai_mm is None else _f(chua_dai_mm)
    chua_r = _f(chua_mm) if chua_rong_mm is None else _f(chua_rong_mm)
    tam = tam_de_binh(dai_tp, rong_tp, cao_tp)
    piece_d, piece_r, long_mm = tam["dai"], tam["rong"], tam["long"]
    usable_d = max(kho_in_dai - chua_d, 0.0)
    usable_r = max(kho_in_rong - chua_r, 0.0)
    base = {"kho_in_dai": kho_in_dai, "kho_in_rong": kho_in_rong,
            "dai_tp": dai_tp, "rong_tp": rong_tp, "cao_tp": _f(cao_tp),
            "usable_dai": usable_d, "usable_rong": usable_r,
            "chua_dai": chua_d, "chua_rong": chua_r,
            "piece_dai": piece_d, "piece_rong": piece_r,
            "long_mm": 0.0, "long_truc": None}
    if piece_d <= 0 or piece_r <= 0 or usable_d <= 0 or usable_r <= 0:
        return {**base, "con": 0, "cols": 0, "rows": 0, "rotated": False}
    # thẳng: tấm_dài dọc DÀI tờ, trục lồng (tấm_rộng) nằm trên RỘNG tờ
    s_rows = _suc_chua(usable_d, piece_d)
    s_cols = _suc_chua_long(usable_r, piece_r, long_mm)
    # xoay 90°: tấm_rộng nằm trên DÀI tờ, trục lồng là DÀI tờ
    r_rows = _suc_chua_long(usable_d, piece_r, long_mm)
    r_cols = _suc_chua(usable_r, piece_d)
    if r_rows * r_cols > s_rows * s_cols:
        rows, cols, rot = r_rows, r_cols, True
    else:
        rows, cols, rot = s_rows, s_cols, False
    con = rows * cols
    if con == 0:                      # không vừa → không vẽ lưới lệch (1 chiều lọt vẫn = 0 con)
        rows = cols = 0
    truc = None
    if long_mm > 0 and con > 0 and (rows if rot else cols) > 1:
        truc = "dai" if rot else "rong"
    return {**base, "con": con, "cols": cols, "rows": rows, "rotated": rot,
            "long_mm": long_mm if truc else 0.0, "long_truc": truc}


def binh_bai_con(*, kho_in_dai: float, kho_in_rong: float, dai_tp: float, rong_tp: float,
                 cao_tp: float = 0.0, chua_mm: float = 0.0, chua_dai_mm: float | None = None,
                 chua_rong_mm: float | None = None) -> int:
    """Số con/tờ in (chỉ số) — bọc `binh_bai_layout`. mm. >= 0."""
    return binh_bai_layout(kho_in_dai=kho_in_dai, kho_in_rong=kho_in_rong,
                           dai_tp=dai_tp, rong_tp=rong_tp, cao_tp=cao_tp, chua_mm=chua_mm,
                           chua_dai_mm=chua_dai_mm, chua_rong_mm=chua_rong_mm)["con"]


def _vi(n) -> str:
    """Số → chuỗi vi-VN (chấm ngăn nghìn, phẩy thập phân) cho ghi chú diễn giải."""
    n = _f(n)
    if n == int(n):
        return f"{int(n):,}".replace(",", ".")
    return f"{n:,.2f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _vi_dau_vao(n) -> str:
    """Số ĐẦU VÀO trong dòng thế số — giữ đủ số lẻ (tối đa 6), bỏ số 0 thừa. KHÔNG ép 2 số lẻ như
    `_vi`: rộng 395 mm = 0,395 m mà in "0,40" thì người kiểm nhân tay ra kết quả khác (15/10/2026)."""
    n = _f(n)
    if n == int(n):
        return f"{int(n):,}".replace(",", ".")
    s = f"{n:,.6f}".rstrip("0").rstrip(".")
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _ct(dan: str, tien: float, sl: int) -> str:
    """Công thức đã-THAY-SỐ cho phiếu in: '<dẫn giải> ÷ <SL> = <đ/sp>'. sl≤0 → chỉ tổng.

    `dan` = chuỗi dẫn giải cho ra `tien` (vd '24 × 28.000đ'). Cho người đọc tự cộng lại được.
    """
    tien = _f(tien)
    if sl <= 0:
        return f"{dan} = {_vi(tien)}đ"
    # Diễn giải đã có phép chia của CHÍNH NÓ ⇒ đóng ngoặc trước khi nối "÷ SL". Không ngoặc thì
    # đọc lên là "a ÷ b ÷ 4.000" — không ai biết vế nào chia cho vế nào. Trước 25/08/2026 chỗ gọi
    # xử lý bằng cách BỎ LUÔN vế "÷ SL" khi thấy dấu ÷, nên công thức có phép chia thì mất hẳn số
    # đ/sp — đúng chỗ người dùng kêu ở dòng Giấy.
    ve = f"({dan})" if "÷" in dan else dan
    return f"{ve} ÷ {_vi(sl)} = {_vi(round(tien / sl, 2))}đ/sp"


def _chia_duoc(dan: str) -> bool:
    """`dan` là diễn giải THẬT hay là câu báo lỗi ('thiếu công thức — 0đ')? Câu báo lỗi mà nối
    thêm '÷ 4.000 = 0đ/sp' thì đọc như một phép tính có thật."""
    return "đ/sp" not in dan and "thiếu" not in dan and "lỗi" not in dan


def co_tien_giay(don_gia, cong_thuc: str | None) -> bool:
    """Giấy cấp SẢN PHẨM có đủ để engine lập dòng tiền giấy không (đơn giá hoặc công thức). Sóng và
    vật tư của bước không tính là giấy. Dòng lập rồi vẫn có thể ra 0đ: xem `co_giay` ở `_compute_one`."""
    return _f(don_gia) > 0 or bool((cong_thuc or "").strip())


def _step_cost_safe(cd: dict, ctx: dict, warnings: list[str], ten: str) -> tuple[float, str]:
    """Tiền 1 công đoạn theo compute_step_cost, KHÔNG crash. Ghi chú = diễn giải `số × đơn giá`."""
    try:
        res = compute_step_cost(cd, ctx)
    except Exception as e:  # noqa: BLE001 — không crash, gom vào warnings
        warnings.append(f"Công đoạn '{ten}': không tính được ({e}) — tính 0đ.")
        return 0.0, "lỗi cấu hình — 0đ"
    rate = res.get("rate_used")
    bq = res.get("basis_qty")
    ghi = f"{_vi_dau_vao(bq)} × {_vi_dau_vao(rate)}đ" if (rate is not None and bq is not None) else ""
    return _f(res.get("total")), ghi


# Công thức tiền giấy / sóng có dùng biến định lượng không — định lượng không bắt buộc (mg 0475) nên
# thiếu mà công thức cần thì báo ở cảnh báo của phiếu, không lặng lẽ ra 0đ.
_CAN_DINH_LUONG = re.compile(r"\bdinh_luong\b")
_CAN_KHO_NGUYEN = re.compile(r"\b(dai_nguyen|rong_nguyen)\b")


def _dong_song(song: dict, *, chain: list[dict], buoc: dict, to_sau_in: float, ten_tp: str, sl: int,
               dai_in_m: float, rong_in_m: float, ctx_vars: dict, warnings: list[str]) -> dict:
    """Dòng tiền SÓNG của sản phẩm (spec 2026-10-24-chuan-bi-giay §4). `buoc` = phân rã dòng giấy theo
    chỉ số bước gốc; bước bồi ngoài dòng giấy (thiếu đơn vị) thì lấy tờ sau in."""
    from ..models.cong_doan import CD_BOI

    ten = song.get("ten") or "Sóng"
    i_boi = next((i for i, r in enumerate(chain) if (r.get("cong_doan") or {}).get("ma") in CD_BOI), None)
    if i_boi is None:
        warnings.append(f"Thành phần '{ten_tp}': có sóng nhưng chuỗi chưa có bước bồi — chưa tính tiền sóng.")
        so_to = 0
    else:
        b = buoc.get(i_boi)
        so_to = tran_len(b["vao"]) if b else tran_len(to_sau_in)
    don_gia = _f(song.get("don_gia"))
    don_vi = song.get("don_vi_gia") or "to"
    he_so = song.get("he_so")
    # Sóng tính theo MÉT VUÔNG (12/11/2026): mã chưa khai công thức thì tiền = diện tích tấm × số tấm
    # × đơn giá một m², không cần định lượng. Khớp `CONG_THUC_GIA_SONG` ở form danh mục Giấy.
    formula = (song.get("cong_thuc_gia") or "").strip() or "dai_nguyen * rong_nguyen * to_nguyen * don_gia_giay"
    if _CAN_DINH_LUONG.search(formula) and not _f(song.get("gsm")):
        warnings.append(f"Thành phần '{ten_tp}': sóng '{ten}' chưa khai định lượng — phần tiền tính theo định lượng ra 0đ.")
    ctx = {**ctx_vars, "dinh_luong": _f(song.get("gsm")) / 1000.0, "dai_nguyen": dai_in_m,
           "rong_nguyen": rong_in_m, "to_nguyen": so_to,
           "don_gia_giay": don_gia * float(he_so) if he_so is not None else _don_gia_co_so(don_gia, don_vi)}
    try:
        tien = safe_eval(formula, ctx)
        dan = _ct(format_substituted_formula(formula, ctx), tien, sl)
    except Exception as e:  # noqa: BLE001 — công thức người khai, lỗi gì cũng chỉ báo
        warnings.append(f"Thành phần '{ten_tp}': lỗi công thức sóng '{ten}' ({e}) — tính 0đ.")
        tien, dan = 0.0, "lỗi công thức — 0đ"
    return {
        "loai": "song",
        "cong_thuc_goc": formula,
        "ten": _pre(ten_tp, ten),
        "so_to": so_to,
        "don_gia": _r(don_gia),
        "thanh_tien": _r(tien),
        "gia_don_sp": _r(tien / sl) if sl > 0 else 0.0,
        "cong_thuc": dan,
        "vat_tu_id": song.get("vat_tu_id"),
    }


def _compute_one(tp: dict, so_luong_mac_dinh: int, warnings: list[str], flags: dict) -> dict:
    """Tính chi phí 1 SẢN PHẨM → 2 nhóm (nvl · cong_doan). Trả {name, rows, total, meta}."""
    name = tp.get("ten") or ""
    sl = _i(tp.get("so_luong")) or _i(so_luong_mac_dinh)   # SL của sản phẩm này; 0 → SL mặc định phiếu
    # Số TRANG nội dung của 1 sản phẩm + số trang mỗi tay gấp — người dùng khai, engine LƯU.
    # Số tờ in đi thẳng từ đây (`sl × so_trang / con`), không qua "số bài in" nữa: chia số TAY cho
    # số CON là chia hai đại lượng khác đơn vị, sách bình tay vì thế ra sai.
    so_trang = max(_i(tp.get("so_trang"), 1), 1)
    trang_moi_tay = max(_i(tp.get("trang_moi_tay"), 1), 1)
    # Số TAY = số bài in (khuôn) — DẪN XUẤT, mỗi tay 1 bộ kẽm. Sách 160 trang tay 16 → 10 tay.
    # Tờ rời 1/1 → 1 tay, y như trước.
    qc = tp.get("quy_cach_in", "mot_mat")
    passes = so_mat_in(qc)                                  # số mặt qua máy (2 mặt / tự trở = 2)
    # Sách: số tay. Tờ rời: số tờ mỗi sản phẩm `ceil(so_trang / số mặt)` (xem `so_to_moi_sp`).
    so_to_per_sp = so_to_moi_sp(so_trang, trang_moi_tay, qc)

    # --- Khổ (mm) ---
    kho_ng_d = _f(tp.get("kho_dai"))     # giấy nguyên ①
    kho_ng_r = _f(tp.get("kho_rong"))
    kho_in_d = _f(tp.get("kho_in_dai"))  # tờ in ② (= VÙNG IN khi chọn máy) → bình bài con + m²
    kho_in_r = _f(tp.get("kho_in_rong"))
    if kho_in_d <= 0 or kho_in_r <= 0:   # thiếu khổ in → in thẳng khổ giấy nguyên (không xả)
        kho_in_d, kho_in_r = kho_ng_d, kho_ng_r
    # Cảnh báo: khổ tờ in > khổ giấy nguyên (bất khả thi vật lý) → bình bài trên vùng ảo, số con
    # thổi phồng, giá thành thiếu. MÁY CHỈ GHI NHẬN — chỉ nhắc, KHÔNG tự sửa/chặn.
    if kho_ng_d > 0 and kho_ng_r > 0 and (kho_in_d > kho_ng_d or kho_in_r > kho_ng_r):
        warnings.append(
            f"Thành phần '{name}': khổ tờ in {kho_in_d:g}×{kho_in_r:g} lớn hơn khổ giấy "
            f"{kho_ng_d:g}×{kho_ng_r:g} — số {chu_con()} có thể sai (bình bài vượt khổ giấy)."
        )
    # Khổ giấy CHẠY máy (cho XẢ GIẤY): khác khổ tờ in ② (vùng in) khi chọn máy. Thiếu → = khổ tờ in.
    kho_may_d = _f(tp.get("kho_may_dai")) or kho_in_d
    kho_may_r = _f(tp.get("kho_may_rong")) or kho_in_r
    # A: khổ tờ in KHÔNG lọt khổ giấy MÁY nhận (kho_may = kho_max máy) — máy không kẹp/chạy được tờ
    # này (xét cả XOAY qua `_fit`). Chỉ nhắc, không chặn. Không có máy → kho_may = kho_in → luôn lọt.
    if kho_may_d > 0 and kho_may_r > 0 and _fit(kho_may_d, kho_may_r, kho_in_d, kho_in_r) < 1:
        warnings.append(
            f"Thành phần '{name}': khổ tờ in {kho_in_d:g}×{kho_in_r:g} lớn hơn khổ giấy máy nhận "
            f"{kho_may_d:g}×{kho_may_r:g} — máy không chạy được tờ này."
        )
    dai_tp = _f(tp.get("dai_thanh_pham"))    # thành phẩm ③
    rong_tp = _f(tp.get("rong_thanh_pham"))
    cao_tp = _f(tp.get("cao_thanh_pham"))     # hộp: có cao thì bình bài trên tấm trải (tam_de_binh)
    chua_dai, chua_rong = chua_theo_chieu(tp)

    # --- ④ con/tờ: auto bình bài, override được ---
    con_auto = tp.get("con_auto", True)
    con = 0
    if con_auto and dai_tp > 0 and rong_tp > 0 and kho_in_d > 0 and kho_in_r > 0:
        lay = binh_bai_layout(kho_in_dai=kho_in_d, kho_in_rong=kho_in_r,
                              dai_tp=dai_tp, rong_tp=rong_tp, cao_tp=cao_tp,
                              chua_dai_mm=chua_dai, chua_rong_mm=chua_rong)
        con = lay["con"]
        # Bài (phần đặt con, chưa kể chừa) phải lọt VÙNG IN máy — chỉ nhắc, KHÔNG chặn/tự sửa.
        vung_d, vung_r = _f(tp.get("vung_in_dai")), _f(tp.get("vung_in_rong"))
        if con > 0 and vung_d > 0 and vung_r > 0:
            lg = lay["long_mm"]
            n_d = lay["rows"] * (lay["piece_rong"] if lay["rotated"] else lay["piece_dai"])
            n_r = lay["cols"] * (lay["piece_dai"] if lay["rotated"] else lay["piece_rong"])
            bai_d = n_d - (lay["rows"] - 1) * lg if lay["long_truc"] == "dai" else n_d
            bai_r = n_r - (lay["cols"] - 1) * lg if lay["long_truc"] == "rong" else n_r
            if bai_d > vung_d + 1e-6 or bai_r > vung_r + 1e-6:
                warnings.append(
                    f"Thành phần '{name}': bài bình {bai_d:g}×{bai_r:g} vượt vùng in máy "
                    f"{vung_d:g}×{vung_r:g} — máy không in hết bài."
                )
        if con < 1:
            warnings.append(f"Thành phần '{name}': khổ thành phẩm lớn hơn khổ tờ in — bình bài = 0, tạm 1 {chu_con()}/tờ.")
            con = 1
    if con < 1:
        con = max(_i(tp.get("so_con"), 1), 1)   # fallback: nhập tay

    # --- Số mảnh xả (② lên ①): cắt TỜ IN (kho_in) từ giấy nguyên (16/10/2026) — khớp lệnh sản xuất,
    # nơi thợ xả đúng khổ tờ in. Khổ máy chỉ còn dùng để cảnh báo tờ in vượt máy.
    xa = _fit(kho_ng_d, kho_ng_r, kho_in_d, kho_in_r) if (kho_ng_d > 0 and kho_ng_r > 0) else 1
    xa = max(xa, 1)

    # --- Số tờ CẦN in (net) — tính TRƯỚC để tra bù hao THEO SỐ TỜ (không phải số lượng) ---
    # HAI KIỂU LÀM khác hẳn nhau, `trang_moi_tay` là thứ phân biệt (không cần thêm cờ nào):
    #  · GẤP TAY (sách, trang mỗi tay > 1): tờ in gấp NGUYÊN VẸN thành một tay → 1 tờ = 1 tay, một
    #    cuốn cần `so_tay` tờ. Tờ không bị cắt rời nên `con` KHÔNG vào công thức — nó chỉ để vẽ sơ
    #    đồ bình bài và kiểm khổ có vừa tờ. Bật/tắt `con_auto` vì thế không làm sai số giấy.
    #  · CẮT RỜI (tờ rơi, danh thiếp, hộp): một tờ cắt ra `con` cái.
    # `cai_moi_to` dùng lại làm HỆ SỐ quy đổi tờ↔cái cho chuỗi bù hao ngược ở dưới — một nguồn duy
    # nhất, khỏi hai chỗ tính lệch nhau.
    cai_moi_to = cau_to_sang_cai(trang_moi_tay=trang_moi_tay, so_trang=so_trang, con=con,
                                 quy_cach_in=qc)
    to_net = tran_len(sl / cai_moi_to) if sl > 0 and cai_moi_to > 0 else 0

    # --- Bù hao NGƯỢC theo công đoạn: đi từ CUỐI chuỗi lên, mỗi bước tra bậc theo số đi qua CHÍNH
    # NÓ, ở ĐÚNG đơn vị của nó (bước in rơi bậc cao hơn bước xén cuối — cộng xuôi phẳng theo
    # `to_net` thì mọi bước tra cùng một bậc). LUÔN tính: cột `tinh_bu_hao_cd` đã XOÁ (mg `0201`),
    # tắt bù hao tự là mở đường cho báo giá hụt giấy mà không ai biết. Muốn cộng thêm thì có ô
    # "+ Bù thêm"; muốn bớt thì đi sửa định mức của công đoạn. ---
    chain = tp.get("thanh_phams") or []

    def _tram(cd: dict, dau: str) -> str | None:
        """TRẠM dòng giấy ở một đầu của bước. Tầng gọi (`tinh_gia_service`) tra danh mục rồi bơm
        `tram_vao`/`tram_ra` vào đây — engine này là hàm THUẦN, không đụng DB được.

        Thiếu khoá đó thì lùi về chính mã đơn vị: đúng với dữ liệu thời chỉ 5 mã dòng giấy khai
        được, và giữ cho các test gọi thẳng engine bằng dict tự dựng vẫn chạy như cũ.
        """
        return cd.get(f"tram_{dau}", cd.get(f"don_vi_{dau}"))

    # Bước ở trên DÒNG GIẤY = CẢ HAI đầu đứng ở một chặng. Bước ngoài dòng giấy BỎ TRỐNG cả hai ô
    # đơn vị (06/09/2026; trước đó khai đơn vị thật `bai → kem`) nên tự rơi ra khỏi đây — không cần
    # luật riêng theo `nhom`.
    idx_giay = [i for i, r in enumerate(chain)
                if _tram(r.get("cong_doan") or {}, "vao")
                and _tram(r.get("cong_doan") or {}, "ra")]
    # Bước rơi khỏi dòng giấy thì bù hao của nó biến mất KHÔNG kèn không trống — phải kêu, đừng để
    # số 0 im lặng. Trừ chế bản: nó vốn không chạm giấy, kêu là kêu oan mỗi phiếu.
    for i, r in enumerate(chain):
        cd = r.get("cong_doan") or {}
        if i not in idx_giay and cd.get("nhom") != "prepress":
            thieu = not (cd.get("don_vi_vao") and cd.get("don_vi_ra"))
            ly_do = ("chưa khai đơn vị vào/ra" if thieu
                     else f"đơn vị {cd.get('don_vi_vao')} → {cd.get('don_vi_ra')} không nằm trên "
                          f"dòng giấy")
            warnings.append(
                f"Thành phần '{name}': công đoạn '{r.get('ten') or cd.get('ten') or '?'}' {ly_do} "
                f"— không được tính vào dòng giấy (bù hao của nó bỏ qua)."
            )
    # Đơn vị vào/ra KHAI ở danh mục công đoạn. HỆ SỐ thì phiếu cấp — `con` (bình bài) và `xa`
    # (số mảnh xả) đã tính ở trên, khai lại vào danh mục là đẻ nguồn sự thật thứ hai.
    # Ranh giới tờ in → cái: cắt rời thì 1 tờ ra `con` cái; GẤP TAY thì ngược chiều — phải gom
    # `so_tay` tờ mới ra 1 cuốn (hệ số 1/so_tay). Không có nó, chuỗi ngược chạy 1:1 và mỗi cuốn
    # hỏng ở bước xén chỉ đòi bù 1 tờ thay vì `so_tay` tờ.
    # Sách còn đi ĐƯỜNG DÀI qua TAY: gấp (tờ in → tay) rồi bắt tay + vào keo (tay → cuốn). Cầu
    # đầu là 1 — gấp không sinh không mất tờ; cầu sau vì thế phải gánh trọn `cai_moi_to`, và lấy
    # THẲNG biến đó chứ không gõ lại `1/so_tay`: tích hai cầu buộc phải bằng đúng cầu tắt
    # `to → cai`, hai công thức song song là hai chỗ để lệch nhau.
    # Tờ rời cũng có ĐƯỜNG DÀI qua CON, tuỳ người khai đặt đầu ra bước bế/cắt là `con` hay thẳng
    # `thành phẩm`: 1 tờ cắt ra 49 con, mỗi con là một thẻ nên `con → thành phẩm` = 1. Viết dạng
    # CHIA thay vì hằng số 1 để tích hai cầu luôn khoá bằng cầu tắt — mai kia có hàng cần 2 con
    # ghép thành 1 thành phẩm (thân hộp + nắp) thì `cai_moi_to` đổi là cầu này tự đổi theo.
    # Số giấy hai đường ra như nhau; khác nhau ở chỗ bù hao tra bậc theo CON hay theo TỜ.
    # Thiếu hai cầu này thì lệnh sản xuất (đã có đủ) và phiếu tính giá ra hai số giấy khác nhau.
    # Khoá theo TRẠM (không theo mã đơn vị): xưởng khai mã riêng cho một chặng thì cặp mã không có
    # trong bảng này, engine ăn hệ số 1 và số giấy sai — im lặng.
    so_con_qd = float(max(int(con or 0), 1))
    he_so_dv = {
        (TRAM_TO, TRAM_CAI): cai_moi_to, (TRAM_TO_NGUYEN, TRAM_TO): float(xa),
        (TRAM_TO, TRAM_TAY): 1.0, (TRAM_TAY, TRAM_CAI): cai_moi_to,
        (TRAM_TO, TRAM_CON): so_con_qd, (TRAM_CON, TRAM_CAI): cai_moi_to / so_con_qd,
    }
    buoc_in = []
    for i in idx_giay:
        cd = chain[i].get("cong_doan") or {}
        buoc_in.append({
            "cd": cd,
            "ten": chain[i].get("ten") or cd.get("ten") or "Công đoạn",
            "dv_vao": cd.get("don_vi_vao"),
            "dv_ra": cd.get("don_vi_ra"),
            "tram_vao": _tram(cd, "vao"),
            "tram_ra": _tram(cd, "ra"),
        })
    # Đích của chuỗi nói bằng đúng thứ bước CUỐI nhả ra — kết ở thành phẩm thì là SL đặt, kết ở con
    # thì là số con, kết ở tờ thì là số tờ. Một công thức chung với lệnh sản xuất, xem `dich_chuoi`.
    tram_cuoi = buoc_in[-1]["tram_ra"] if buoc_in else None
    to_can = dich_chuoi(sl, tram_ra_cuoi=tram_cuoi, cai_moi_to=cai_moi_to, he_so=he_so_dv)
    buoc_giay, canh_bao_dv = chuoi_nguoc_dv(buoc_in, to_can=to_can, he_so=he_so_dv)
    # Chuỗi ĐỨT đơn vị là LỖI chặn ra giá (lỗi #8, 18/10/2026), không phải cảnh báo: số tính trên
    # chuỗi đứt chia số con hai lần, bù hao âm, giá vốn thấp hơn thật. Engine vẫn chạy hết để màn
    # xem trước có số mà soi, nhưng `loi_chuoi` báo đích danh bước và máy chủ từ chối LƯU phiếu.
    _dut = kiem_chuoi_don_vi(buoc_in)
    loi_chuoi = [f"Thành phần '{name}': {_c}" for _c in _dut]
    for _c in canh_bao_dv:
        if _c not in _dut:
            warnings.append(f"Thành phần '{name}': {_c}")

    # --- Số tờ: đọc RA KHỎI CHUỖI tại đúng ranh giới đơn vị, không tính riêng bên ngoài ---

    def _vao_tai(tram: str) -> float | None:
        """Số lượng VÀO của bước đầu tiên đứng ở TRẠM `tram` — mốc cần ở ranh giới đó.

        Dò theo TRẠM chứ không theo mã: xưởng khai mã riêng cho chặng tờ in (`to_in`) thì dò mã
        không thấy, mốc rơi về `to_net` và MẤT SẠCH bù hao — hỏng im lặng, không cảnh báo nào.
        """
        return next((b["vao"] for b in buoc_giay if b.get("tram_vao") == tram), None)

    to_can_vao = _vao_tai(TRAM_TO)
    if to_can_vao is None:      # chuỗi rỗng, hoặc toàn bước không chạm tờ in
        to_can_vao = float(to_net)
    finishing_spoilage_sum = tran_len(to_can_vao) - to_net       # Σ bù hao công đoạn (hiện trên panel)
    to_dau_vao = tran_len(to_can_vao)
    # Chuỗi CÓ bước xả giấy → tờ nguyên đọc thẳng từ bước đó; không có thì quy đổi ở đây như cũ.
    _vao_nguyen = _vao_tai(TRAM_TO_NGUYEN)
    if _vao_nguyen is not None:
        to_nguyen = tran_len(_vao_nguyen)
    else:
        to_nguyen = tran_len(to_dau_vao / xa) if to_dau_vao > 0 else 0
    # Tờ TỐT còn lại sau in = `ra` của bước IN (bước in cuối nếu chuỗi có nhiều) — nuôi công thức
    # tiền của công đoạn sau in. Chuỗi không có bước in → giữ nguyên tờ vào máy (tương thích cũ).
    to_sau_in = float(to_dau_vao)
    for _i_row, _b in zip(idx_giay, buoc_giay):
        if (chain[_i_row].get("cong_doan") or {}).get("nhom") == "print":
            to_sau_in = float(tran_len(_b["ra"]))
    # Phân rã từng bước cho UI: bước nào ăn bao nhiêu tờ. Chế bản KHÔNG có mặt (không chạm tờ).
    buoc = {i: b for i, b in zip(idx_giay, buoc_giay)}   # tra theo chỉ số dòng GỐC
    bu_hao_chi_tiet = [
        {
            # KHÓA GHÉP với dòng tiền (`rows["cong_doan"][].buoc_idx`): cùng là chỉ số dòng trong
            # `chain`. Bắt buộc phải có khóa vì hai danh sách KHÔNG cùng độ dài — chế bản không
            # chạm tờ nên vắng mặt ở đây mà vẫn có dòng tiền. Ghép bằng cách so TÊN thì hôm nào
            # xưởng đổi tên một công đoạn là tiền rơi khỏi thẻ mà không lỗi nào báo.
            "buoc_idx": i,
            "ten": _ten_buoc(chain[i]),
            "nhom": (chain[i].get("cong_doan") or {}).get("nhom"),   # UI neo "Tờ sau in" vào bước in
            "dv_vao": b["dv_vao"], "dv_ra": b["dv_ra"],   # UI hiện chỗ ĐỔI đơn vị
            "vao": tran_len(b["vao"]),
            "ra": tran_len(b["ra"]),
            # `ra` QUY về đơn vị vào + hệ số đã dùng. Không có hai số này thì dòng đổi đơn vị đọc
            # lên vô lý: "55 tờ in → 5.070 con" mà 55 × 210 = 11.550, người xem không kiểm được.
            # Ràng buộc: ra_quy + hao == vao (đúng theo cách `hao` tính ngay dưới).
            "ra_quy": tran_len(b["ra"] / (he_so_dv.get((b["tram_vao"], b["tram_ra"])) or 1.0)),
            "he_so": he_so_dv.get((b["tram_vao"], b["tram_ra"])) or 1.0,
            # Hao đo bằng ĐƠN VỊ VÀO: bước bế vào 74 tờ ra 15.540 con thì hao là 50 TỜ, không phải
            # hiệu hai con số khác đơn vị.
            "hao": tran_len(b["vao"]) - tran_len(b["ra"] / (he_so_dv.get((b["tram_vao"], b["tram_ra"])) or 1.0)),
        }
        for i, b in zip(idx_giay, buoc_giay)
    ]
    # Khép mạch về ĐƠN VỊ KHÁCH ĐẶT: số ra khỏi bước cuối → số thành phẩm thật sự có.
    # Không có dòng này thì panel nhảy thẳng từ "5.000 cái" sang "24 tờ" mà giấu chỗ quy đổi.
    #
    # Bước cuối nhả ra thứ gì thì chia lại đúng cầu đó — nghịch đảo của `dich_chuoi`: kết ở thành
    # phẩm giữ nguyên, kết ở TỜ thì × số cái mỗi tờ, kết ở CON thì × cái/con. Bản cũ chỉ tách hai
    # ca (`cai` hay không) nên chuỗi kết ở `con` bị nhân nguyên `cai_moi_to` — đếm thừa `con` lần.
    to_ra_cuoi = tran_len(buoc_giay[-1]["ra"]) if buoc_giay else to_dau_vao
    cau_cuoi = (1.0 if not tram_cuoi or tram_cuoi == TRAM_TO
                else float(he_so_dv.get((TRAM_TO, tram_cuoi)) or 1.0))
    so_tp_ra = san_xuong(to_ra_cuoi * cai_moi_to / cau_cuoi) if cau_cuoi > 0 else 0

    # --- Mực in: TẬP mã mỗi mặt là nguồn sự thật; ba số màu là dẫn xuất ---
    muc_a, muc_b = tap_muc(tp.get("muc_a")), tap_muc(tp.get("muc_b"))
    if not muc_a and not muc_b:
        # Thành phần chỉ có ba con số (seed/script dựng tay, phiếu chưa qua backfill) → dựng tập
        # theo ĐÚNG luật migration `0154` dùng. Không có nhánh này thì chúng ra 0 kẽm lặng lẽ.
        muc_a, muc_b = tap_muc_tu_so(
            tp.get("so_mau_a"), tp.get("so_mau_b"), tp.get("so_mau_pha"))
    # Ba số dẫn xuất đếm trên mực CÓ HIỆU LỰC (1 mặt ⇒ bỏ mặt B); `muc_a`/`muc_b` giữ nguyên làm
    # dữ liệu người dùng khai (trả ngược lên UI ở `meta`).
    so_mau_a, so_mau_b, so_mau_pha = so_mau_dan_xuat(*muc_hieu_luc(muc_a, muc_b, qc))
    # Ba BIẾN công thức (khác ba cột trên): Số màu in = số kẽm một tay, đổi theo quy cách in.
    bien_mau, bien_mau_pha, bien_mau_phu = dem_mau_cong_thuc(muc_a, muc_b, qc)
    co_in = bool(tp.get("co_in", True))

    # --- Biến đổi đơn vị cho biến công thức (mm -> m) ---
    dai_tp_m = dai_tp / 1000.0
    rong_tp_m = rong_tp / 1000.0
    cao_tp_m = cao_tp / 1000.0
    dai_nguyen_m = kho_ng_d / 1000.0
    rong_nguyen_m = kho_ng_r / 1000.0
    dai_in_m = kho_in_d / 1000.0
    rong_in_m = kho_in_r / 1000.0
    dinh_luong = _f(tp.get("gsm")) / 1000.0  # gsm / 1000 -> kg/m2 (0.25)

    # --- Số kẽm --- mỗi TAY một bộ bản (mỗi tay một nội dung khác), xem `so_kem_moi_tay`.
    kem_mau = so_kem_moi_tay(muc_a, muc_b, qc)
    kem_goi_y = so_kem_goi_y(muc_a, muc_b, qc, so_trang, trang_moi_tay)
    _kem_tay = tp.get("so_kem_tay")
    so_kem_tay = max(int(_kem_tay), 0) if _kem_tay is not None else None
    so_kem = so_kem_tay if so_kem_tay is not None else kem_goi_y    # số DÙNG THẬT
    so_luot = to_dau_vao * passes

    # --- Ngữ cảnh biến dùng chung: dựng từ TỪ ĐIỂN, không khai lại dict ở đây ---
    # Trước 11/08/2026 đây là một dict rời, còn danh sách chip thì nằm cứng bên frontend — hai nửa
    # của cùng một sự thật, không gì ép khớp, và đã lệch thật (`so_mau_pha` có giá trị mà không gõ
    # được). Nay `bien_cong_thuc` là nguồn duy nhất; thiếu biến là TypeError ngay, không im lặng.
    ctx_vars = ngu_canh_phieu(
        dai_tp=dai_tp_m, rong_tp=rong_tp_m, cao_tp=cao_tp_m,
        dai_nguyen=dai_nguyen_m, rong_nguyen=rong_nguyen_m,
        dai_in=dai_in_m, rong_in=rong_in_m,
        so_luong=sl, so_con=con,
        so_trang=so_trang, trang_moi_tay=trang_moi_tay,
        to_dau_vao=to_dau_vao, to_sau_in=to_sau_in, to_nguyen=to_nguyen,
        so_mau=bien_mau, so_mau_pha=bien_mau_pha, so_mau_phu=bien_mau_phu,
        so_mat=passes, so_kem=so_kem,
        dinh_luong=dinh_luong,
    )

    # 2 nhóm chính: nvl (giấy + vật tư) · cong_doan (chế bản/in/gia công theo thứ tự routing);
    # hai nhóm khoản-một-lần chỉ mọc khi có khai (giao_hang · chi_phi_khac).
    rows: dict[str, list[dict]] = {k: [] for k in _NHOM}

    # --- Giấy (Nguyên vật liệu) ---
    # 24/10/2026 (spec 2026-10-24-chuan-bi-giay §4): giấy chọn MỘT lần ở SẢN PHẨM — một dòng tiền theo
    # tờ nguyên của cả chuỗi. Bước không mang giấy nữa (khâu chuẩn bị giấy do lệnh tự dựng).
    # GỠ 2026-08-09 (Đợt 4 · K): nhánh "khách cấp giấy → 0đ". Cột `nguon_giay` còn trong DB nhưng
    # engine KHÔNG đọc nữa — mọi thành phần đều tính tiền giấy theo công thức.
    giay_cap_sp = co_tien_giay(tp.get("don_gia_giay"), tp.get("cong_thuc_gia"))
    if not giay_cap_sp:
        if tp.get("giay_ten"):   # đã chọn giấy mà danh mục chưa có đơn giá lẫn công thức
            warnings.append(f"Thành phần '{name}': giấy chưa khai đơn giá, tiền giấy ra 0đ.")
        else:
            warnings.append(f"Thành phần '{name}': chưa chọn giấy — chưa tính tiền giấy.")
    don_gia_giay = _f(tp.get("don_gia_giay"))
    don_vi = tp.get("don_gia_don_vi", "to")
    giay_ten = tp.get("giay_ten") or tp.get("kho_nguyen") or "Giấy"

    formula = tp.get("cong_thuc_gia")
    if not formula or not formula.strip():
        if don_vi in ("kg", "tan"):   # giấy bán theo CÂN → tiền = khối lượng × đ/kg
            formula = "dinh_luong * dai_nguyen * rong_nguyen * don_gia_giay * to_nguyen"
        else:                          # to | ram | cai → tính theo tờ
            formula = "don_gia_giay * to_nguyen"

    thieu_dinh_luong = bool(_CAN_DINH_LUONG.search(formula)) and not _f(tp.get("gsm"))
    if giay_cap_sp and thieu_dinh_luong:
        warnings.append(f"Thành phần '{name}': giấy chưa khai định lượng — phần tiền tính theo định lượng ra 0đ.")
    eval_ctx = dict(ctx_vars)
    # Hệ số quy về giá MỘT tờ (hoặc một kg với giấy bán theo cân) do tầng service tra bằng cặp
    # đơn vị đã khai (`he_so_gia_giay`) — khai đ/ram thì 1/500. Vắng (gọi thẳng engine) thì lùi về
    # luật cứng cũ chỉ biết tấn → kg.
    he_so = tp.get("don_gia_giay_he_so")
    eval_ctx["don_gia_giay"] = (don_gia_giay * float(he_so) if he_so is not None
                                else _don_gia_co_so(don_gia_giay, don_vi))

    loi_cong_thuc = False
    try:
        gia_giay = safe_eval(formula, eval_ctx)
    except Exception as e:
        warnings.append(f"Thành phần '{name}': lỗi công thức giấy ({e}) — tính 0đ.")
        gia_giay, loi_cong_thuc = 0.0, True

    # Có tiền giấy là TIỀN ra lớn hơn 0, không phải "đã chọn giấy": cổng duyệt báo giá đọc cờ này.
    co_giay = giay_cap_sp and _r(gia_giay) > 0
    # Chọn giấy rồi mà ra 0đ thì nói đúng một câu về nguyên nhân (lỗi công thức và thiếu định lượng đã nói ở trên).
    if giay_cap_sp and not co_giay and not loi_cong_thuc:
        if _CAN_KHO_NGUYEN.search(formula) and (kho_ng_d <= 0 or kho_ng_r <= 0):
            ly_do = "chưa nhập Dài nguyên, Rộng nguyên, tiền giấy ra 0đ"
        elif thieu_dinh_luong:
            ly_do = None
        elif don_gia_giay <= 0:
            ly_do = "giấy chưa khai đơn giá, tiền giấy ra 0đ"
        else:
            ly_do = "tiền giấy tính ra 0đ, xem lại công thức của giấy trong danh mục"
        if ly_do:
            warnings.append(f"Thành phần '{name}': {ly_do}.")

    rows["nvl"].extend([] if not giay_cap_sp else [{
        # Nhóm `nvl` trộn GIẤY với vật tư (mực/màng/keo) trong cùng một danh sách. Panel số tờ của
        # sản phẩm cần tách riêng dòng giấy nên phải có cờ — dò bằng "dòng đầu tiên" là đúng hôm
        # nay và sai ngay hôm engine đổi thứ tự.
        "loai": "giay",
        "cong_thuc_goc": (formula or "").strip(),   # xem chú thích ở nhóm `cong_doan`
        "ten": _pre(name, giay_ten),
        "so_to": to_nguyen,
        "don_gia": _r(don_gia_giay),
        "thanh_tien": _r(gia_giay),
        "gia_don_sp": _r(gia_giay / sl) if sl > 0 else 0.0,
        # Nối vế "÷ SL = đ/sp" y như dòng công đoạn. Tiền giấy là khoản to nhất phiếu mà lại là
        # dòng DUY NHẤT không quy ra đơn giá/sản phẩm — người lập phiếu phải bấm máy tính tay để
        # so với mấy dòng công đoạn ngay bên dưới (kêu 25/08/2026).
        "cong_thuc": _ct(format_substituted_formula(formula, eval_ctx), gia_giay, sl),
    }])

    # --- Sóng (24/10/2026): dòng cấp sản phẩm. Số tờ = SL VÀO của bước bồi hệ thống ĐẦU TIÊN (tấm sóng
    # bồi vào từng tờ in), khổ sóng = khổ in. Công thức giá của mã sóng chạy với `to_nguyen` = số tờ
    # sóng và khổ in ở chỗ khổ nguyên; trống thì theo đơn vị giá: tờ ⇒ đơn giá × tờ, kg ⇒ kg × đơn giá.
    song = tp.get("song")
    if song:
        rows["nvl"].append(_dong_song(song, chain=chain, buoc=buoc, to_sau_in=to_sau_in, ten_tp=name,
                                      sl=sl, dai_in_m=dai_in_m, rong_in_m=rong_in_m,
                                      ctx_vars=ctx_vars, warnings=warnings))

    # --- Vật tư THEO BƯỚC (01/10/2026): mỗi bước mang danh sách vật tư riêng + số chip nhập ở phiếu.
    # Vật tư → Nguyên vật liệu: thế biến vào CÔNG THỨC của vật tư
    # (HỆT giấy — công thức nằm ở danh mục vật tư, engine chỉ thế số). ---
    #
    # 03/10/2026: công thức giá dùng ĐỦ bộ chip của công thức định mức, kể cả số của CHÍNH bước
    # (`sl_vao`/`sl_ra`/`so_luot_chay`/`so_mat`) — vật tư nay đứng ở bước nên có số đó, bơm y như
    # vòng công đoạn dưới đây. Kết quả công thức LÀ tiền — máy không tự nhân thêm gì.
    for idx_vt, r_buoc in enumerate(chain):
        _b_vt = buoc.get(idx_vt)
        _cd_vt = r_buoc.get("cong_doan") or {}
        if _cd_vt.get("nhom") == "print":
            _so_mat_vt = passes
        else:
            _rm_vt = _i(r_buoc.get("so_mat"))
            _so_mat_vt = _rm_vt if _rm_vt > 0 else passes
        _buoc_vt = {
            "sl_vao": tran_len(_b_vt["vao"]) if _b_vt else to_dau_vao,
            "sl_ra": tran_len(_b_vt["ra"]) if _b_vt else to_dau_vao,
            "so_luot_chay": max(_i(r_buoc.get("so_luot_chay"), 1), 1),
            "so_mat": _so_mat_vt,
        }
        for vt in (r_buoc.get("vat_tus") or []):
            vt_ten = vt.get("ten") or "Vật tư"
            vt_formula = vt.get("cong_thuc_gia")
            vt_don_gia = _f(vt.get("don_gia"))
            vt_don_vi = vt.get("don_vi_gia", "kg")
            luong_vt = None
            # Ngữ cảnh dựng TRƯỚC, ngoài nhánh công thức giá: công thức ĐỊNH MỨC (dưới) cần nó kể
            # cả khi vật tư chưa khai công thức giá.
            eval_ctx = {**ctx_vars, **_buoc_vt}
            eval_ctx["don_gia_vat_tu"] = _don_gia_co_so(vt_don_gia, vt_don_vi)
            gia_tri_chip = vt.get("gia_tri_chip") or {}
            for c in vt.get("chips") or []:
                eval_ctx[c["ma"]] = _f(gia_tri_chip.get(c["ma"]))
            # ĐỊNH MỨC (04/10/2026): lượng vật tư bước này ăn, chạy CÔNG THỨC ĐỊNH MỨC của chính vật
            # tư (`vat_tu_in_an.cong_thuc_dinh_muc` — cùng ô Lệnh SX dùng để bung BOM) trên số của
            # phiếu. Thẻ công đoạn hiện số này cạnh từng vật tư. KHÔNG đoán: chưa khai / lỗi / ra 0
            # ⇒ `dinh_muc=None` kèm lý do ngắn, ô hiện gạch thay vì một con số bịa.
            ct_dm = (vt.get("cong_thuc_dinh_muc") or "").strip()
            dinh_muc_vt: float | None = None
            dinh_muc_ly_do: str | None = None
            dinh_muc_the_so = ""
            if not ct_dm:
                dinh_muc_ly_do = "chưa khai công thức định mức"
            else:
                try:
                    _gt = float(safe_eval(ct_dm, eval_ctx))
                    # Bản thế số cho tooltip ở thẻ công đoạn — cùng khuôn `cong_thuc` của dòng tiền.
                    dinh_muc_the_so = format_substituted_formula(ct_dm, eval_ctx)
                    if _gt > 0:
                        dinh_muc_vt = _gt
                    else:
                        dinh_muc_ly_do = "công thức định mức ra 0"
                except Exception as e:   # noqa: BLE001 — công thức người khai, lỗi gì cũng chỉ báo
                    dinh_muc_ly_do = f"công thức định mức lỗi ({e})"
            if not vt_formula or not vt_formula.strip():
                warnings.append(f"Vật tư '{vt_ten}' (thành phần '{name}'): chưa có công thức — tính 0đ.")
                tien_vt, dan_vt = 0.0, "thiếu công thức — 0đ"
            else:
                # CHIP RIÊNG của vật tư (spec 2026-10-01): số nhập ở phiếu, theo từng bước — đã
                # bơm vào `eval_ctx` ở trên; ở đây chỉ nhắc chip công thức giá dùng mà còn 0.
                for c in vt.get("chips") or []:
                    v_chip = eval_ctx[c["ma"]]
                    if v_chip == 0 and re.search(rf"\b{re.escape(c['ma'])}\b", vt_formula):
                        warnings.append(
                            f"Vật tư '{vt_ten}': chip '{c.get('ten') or c['ma']}' chưa nhập số — tính theo 0.")
                try:
                    tien_vt = safe_eval(vt_formula, eval_ctx)
                    dan_vt = format_substituted_formula(vt_formula, eval_ctx)
                    # LƯỢNG suy ngược từ công thức tiền (đặt đơn giá = 1) — `don_gia` đã quy về
                    # đơn vị cơ sở ở trên, nên lượng ra theo kg kể cả khi giá khai đ/tấn.
                    luong_vt = luong_tu_cong_thuc(vt_formula, eval_ctx)
                except Exception as e:
                    warnings.append(f"Vật tư '{vt_ten}': lỗi công thức ({e}) — tính 0đ.")
                    tien_vt, dan_vt = 0.0, "lỗi công thức — 0đ"
            rows["nvl"].append({
                "loai": "vat_tu",
                "hang_loai": "vat_tu",
                "cong_thuc_goc": (vt_formula or "").strip(),
                "ten": _pre(name, vt_ten),
                "so_to": to_dau_vao,
                "don_gia": _r(vt_don_gia),
                "thanh_tien": _r(tien_vt),
                "gia_don_sp": _r(tien_vt / sl) if sl > 0 else 0.0,
                "cong_thuc": _ct(dan_vt, tien_vt, sl) if _chia_duoc(dan_vt) else dan_vt,
                # Kế hoạch vật tư đọc hai field này. `None` = công thức không suy được lượng ⇒ KHÔNG
                # có dòng cân đối, thà thiếu còn hơn bịa một con số để đi mua hàng theo.
                # 4 số lẻ chứ KHÔNG dùng `_r` (2 số lẻ như tiền): lượng mực cho một lệnh nhỏ có thể là
                # 0,003 kg — làm tròn 2 số lẻ là biến nó thành 0 và dòng cân đối biến mất.
                "luong": round(luong_vt, 4) if luong_vt is not None else None,
                "luong_don_vi": vt_don_vi if luong_vt is not None else None,
                "vat_tu_id": vt.get("vat_tu_id"),
                # Khoá ghép với bước của chuỗi (cùng nghĩa `rows["cong_doan"][].buoc_idx`) — một vật
                # tư có thể nằm ở nhiều bước (kẽm ở In lẫn Gấp), chỉ `vat_tu_id` thì không phân được.
                "buoc_idx": idx_vt,
                "dinh_muc": round(dinh_muc_vt, 4) if dinh_muc_vt is not None else None,
                "dinh_muc_don_vi": vt_don_vi,
                "dinh_muc_ly_do": dinh_muc_ly_do,
                "dinh_muc_cong_thuc_goc": ct_dm,
                "dinh_muc_cong_thuc": dinh_muc_the_so,
            })

    # Chuỗi công đoạn là NGUỒN DUY NHẤT: In phải nằm trong routing như mọi công đoạn khác. KHÔNG
    # tự đẻ dòng thay thế khi chuỗi thiếu — chỉ NHẮC để người dùng tự thêm.
    # Không nhắc thiếu CHẾ BẢN nữa (04/10/2026): kẽm nay là VẬT TƯ gắn vào bước In, chuỗi không có
    # bước nhóm prepress vẫn đủ tiền kẽm — lời nhắc cũ báo sai.
    chain_nhoms = {((r.get("cong_doan") or {}).get("nhom")) for r in (tp.get("thanh_phams") or [])}
    if co_in and "print" not in chain_nhoms:
        warnings.append(f"Thành phần '{name}': chuỗi chưa có công đoạn IN — chưa tính tiền in.")

    # --- Công đoạn trong chuỗi (chế bản/in/gia công) theo thứ tự routing ---
    ctx_base = {
        "so_to_in_gross": to_net,
        "so_luong_thanh_pham": sl,
        "dt_to_in_cm2": (kho_in_d / 10.0) * (kho_in_r / 10.0),
        "so_con": con,
        "size_cm": max(dai_tp, rong_tp) / 10.0,
        "so_trang": 0, "so_cuon": 0, "so_bao": 0, "so_thung": 0,
    }

    for idx_buoc, row in enumerate(chain):
        cd = row.get("cong_doan") or {}
        ten_r = _ten_buoc(row)

        ctx = dict(ctx_base)
        # SỐ CỦA CHÍNH BƯỚC NÀY (đọc từ chuỗi ngược) — đây là hai chip `sl_vao`/`sl_ra` ở ô Công
        # thức tính giá của danh mục Công đoạn. Không có chúng thì công thức tiền chỉ với được
        # `to_dau_vao` — số tờ vào máy đã gồm bù hao của CẢ chuỗi — nên bước đứng sau in tính tiền
        # cả trên số tờ mà bước trước đã đốt. Đo trên phiếu thật: gấp tay chạm 5.000 mà tính 5.200.
        #
        # Đo bằng ĐƠN VỊ CỦA BƯỚC, đúng như hai con số panel đang hiện trên thẻ (`bu_hao_chi_tiet`):
        # bước gấp là 5.000 tờ → 5.000 tay, bước vào keo là 5.000 tay → 1.000 cuốn.
        #
        # Bước không nằm trên dòng giấy (chế bản: nhả kẽm, không chạm tờ) rơi về tờ vào máy — kẽm
        # phục vụ cả lượt in. KHÔNG để trống: công thức lỡ gõ `sl_vao` sẽ thiếu biến rồi ra 0đ.
        _b_nay = buoc.get(idx_buoc)
        ctx["sl_vao"] = tran_len(_b_nay["vao"]) if _b_nay else to_dau_vao
        ctx["sl_ra"] = tran_len(_b_nay["ra"]) if _b_nay else to_dau_vao
        # Ô công đoạn không có chip này, nhưng bộ tầng bước bơm chung với ô giá vật tư.
        ctx["so_luot_chay"] = max(_i(row.get("so_luot_chay"), 1), 1)
        # so_mat: dòng IN (nhom=print) LUÔN theo số mặt cách in (passes) — KHÔNG để field mặc định=1
        # nuốt (N2: model so_mat default=1 khiến fallback passes thành code chết). Finishing tự set
        # so_mat (cán 1/2 mặt); ≤0 → dùng passes.
        if cd.get("nhom") == "print":
            ctx["so_mat"] = passes
        else:
            _rm = _i(row.get("so_mat"))
            ctx["so_mat"] = _rm if _rm > 0 else passes
        ctx["so_vi_tri"] = _i(row.get("so_vi_tri"))
        ctx["dt_thanh_pham_cm2"] = _f(row.get("dien_tich"))

        formula = cd.get("cong_thuc_gia") if cd else None
        if formula and formula.strip():
            eval_ctx = dict(ctx_vars)
            eval_ctx["so_mat"] = ctx["so_mat"]
            # Bơm ĐỦ bộ biến tầng bước — `ngu_canh_phieu` không bơm được (nó chạy một lần cho cả
            # thành phần, chưa biết bước nào). Đọc theo danh sách khai thay vì gõ tay từng tên:
            # thêm biến tầng bước sau này mà quên bơm thì `KeyError` nổ ngay, không ra 0đ im lặng.
            for _ma in MA_TANG_BUOC_TIEN:
                eval_ctx[_ma] = ctx[_ma]

            try:
                tien = safe_eval(formula, eval_ctx)
                dan_d = format_substituted_formula(formula, eval_ctx)
            except Exception as e:
                warnings.append(f"Dòng '{ten_r}': lỗi công thức ({e}) — tính 0đ.")
                tien = 0.0
                dan_d = "lỗi công thức — 0đ"
        else:
            # Formula-only (chốt 2026-07-22, siết trọn 11/08/2026): công đoạn CHƯA khai công thức
            # → 0đ, KHÔNG trừ nhóm nào. Không dùng fallback đơn giá routing / rate cũ (tránh "×400đ
            # ma" không ai chủ ý nhập). Không đẩy vào `warnings` (04/10/2026): cột diễn giải của
            # chính dòng đã ghi "thiếu công thức — 0đ", nhắc lại trên băng cảnh báo chỉ là nhiễu.
            tien = 0.0
            dan_d = "thiếu công thức — 0đ"

        cong_thuc = _ct(dan_d, tien, sl) if _chia_duoc(dan_d) else dan_d
        # Thuê ngoài đi LIỀN TÊN BƯỚC (chỗ cũ là cột "Ghi chú" đã bỏ): ai làm việc này là một
        # phần của việc, đọc rời sang cột khác thì mắt phải bắc cầu qua ba cột số.
        ten_dong = f"{ten_r} · thuê ngoài: {row['nha_cung_cap']}" if row.get("nha_cung_cap") else ten_r

        # MỌI công đoạn (chế bản/in/gia công) vào chung nhóm "Công đoạn", giữ thứ tự routing.
        rows["cong_doan"].append({
            "buoc_idx": idx_buoc,   # khóa ghép với `bu_hao_chi_tiet[].buoc_idx` — xem chú thích ở đó
            # Công thức NGUYÊN VĂN như người ta khai trong danh mục. `cong_thuc` bên dưới là bản đã
            # thế số — hai thứ khác nhau và panel cần CẢ HAI: một dòng nói "tính bằng gì", một dòng
            # nói "ra số nào". Chỉ có bản thế số thì người đọc không biết `5.200` là biến nào.
            "cong_thuc_goc": (formula or "").strip(),
            "ten": _pre(name, ten_dong),
            "thanh_tien": _r(tien),
            "gia_don_sp": _r(tien / sl) if sl > 0 else 0.0,
            "cong_thuc": cong_thuc,
        })


    # --- PHÍ KHUÔN: khoản MỘT LẦN, GỘP vào giá vốn ---------------------------------------------
    #
    # Chốt 15/08/2026: gộp thẳng thành dòng tiền trong nhóm Công đoạn để báo giá chỉ còn MỘT dòng.
    # Bản đầu tách riêng (giá vốn không gồm dao, báo giá đẻ dòng thứ hai) — chủ dự án đổi sang gộp
    # cho gọn khâu báo giá. Hệ quả đã biết: tiền dao bị chia theo sản lượng, xem chú thích ở dưới.
    #
    # CHỈ nhận phí ở bước có cờ dụng cụ là dao lưu kho. `kem` bị loại: bản kẽm là vật tư tiêu hao và
    # tiền nó đã nằm trong công thức của bước chế bản — lấy thêm ở đây là tính hai lần.
    khuon_dong: list[dict] = []
    for row in chain:
        cd = row.get("cong_doan") or {}
        loais = loai_khuon_cua_buoc(cd)
        if not loais:
            continue
        ten_b = row.get("ten") or cd.get("ten") or "Công đoạn"
        tien = _f(row.get("phi_khuon"))
        if tien > 0:
            loai = _loai_cua_phi_khuon(row, loais)
            nhan_dao = TOOLING_NHAN.get(loai or "", "khuôn")
            khuon_dong.append({"ten": ten_b, "loai": loai, "thanh_tien": _r(tien)})
            # Thành DÒNG TIỀN THẬT trong nhóm Công đoạn ⇒ `total` cộng nó vào, kéo theo `gia_von_tp`
            # và đơn giá/sản phẩm. Chủ dự án chọn gộp (15/08/2026) để báo giá chỉ còn MỘT dòng.
            #
            # ⚠️ Hệ quả đã biết và đã chấp nhận: tiền dao KHÔNG đổi theo sản lượng nên khi bị chia,
            # đơn nhỏ gánh nặng hơn đơn lớn — cùng con dao 734.300đ, đơn 500 cuốn thành 1.469 đ/cuốn
            # còn đơn 5.000 cuốn chỉ 147 đ/cuốn.
            #
            # KHÔNG gắn `buoc_idx`: khoá đó dùng để ghép dòng tiền với thẻ số tờ của bước. Gắn vào
            # đây là hai dòng cùng khoá, map `tienTheoBuoc` bên FE nuốt mất một — thẻ bước sẽ hiện
            # tiền dao thay cho tiền công chạy máy.
            rows["cong_doan"].append({
                "loai": "khuon",
                "ten": _pre(name, f"{ten_b} · phí {nhan_dao}"),
                "thanh_tien": _r(tien),
                "gia_don_sp": _r(tien / sl) if sl > 0 else 0.0,
                # Cũng phải quy ra đ/sp. Tiền dao KHÔNG co giãn theo sản lượng (chú thích ở trên),
                # nhưng nó ĐANG bị chia vào giá vốn — giấu con số bị chia đi thì người lập phiếu
                # không thấy đơn nhỏ đang gánh bao nhiêu, mà đó chính là lúc cần thấy nhất.
                "cong_thuc": _ct(f"{_vi(_r(tien))}đ làm {nhan_dao}, một lần", tien, sl),
            })
    # NHẮC, không chặn: dùng lại dao cũ là chuyện thường ngày, chặn là phiền vô cớ. Nội dung lời
    # nhắc do `_canh_bao_khuon` quyết theo nguồn khuôn sale đã chọn.
    for _cb in _canh_bao_khuon(chain):
        warnings.append(f"Thành phần '{name}': {_cb}")

    # --- PHÍ GIAO HÀNG: khoản MỘT LẦN của CẢ SẢN PHẨM, GỘP vào giá vốn --------------------------
    #
    # Người lập phiếu gõ TỔNG tiền chở hàng cho toàn bộ sản lượng của sản phẩm này (v1: số phẳng
    # nhập tay — chưa tính theo vùng/km/khối lượng). Cộng vào giá vốn ⇒ sang Báo giá nó chịu markup
    # cùng phần còn lại, đúng ý "phí giao hàng là một phần giá thành", KHÔNG phải khoản thu hộ.
    #
    # KHÔNG gắn vào bước nào nên đứng thành NHÓM RIÊNG: nhét chung nhóm Công đoạn thì nó lọt vào
    # danh sách "các bước chạy máy" ở panel sản phẩm và bị đếm thành một công đoạn.
    #
    # 0 = không thu ⇒ KHÔNG đẻ dòng: dòng 0đ chỉ tổ làm dài bảng, và nhóm rỗng ở bản in đọc như
    # "có giao hàng mà quên nhập tiền".
    phi_gh = _f(tp.get("phi_giao_hang"))
    if phi_gh > 0:
        rows["giao_hang"].append({
            "loai": "giao_hang",
            "ten": _pre(name, "Giao hàng"),
            "thanh_tien": _r(phi_gh),
            # Cũng quy ra đ/sp — hệt tiền dao, khoản này KHÔNG co giãn theo sản lượng nên đơn nhỏ
            # gánh nặng hơn đơn lớn; giấu con số bị chia đi thì đúng lúc cần thấy nhất lại không thấy.
            "gia_don_sp": _r(phi_gh / sl) if sl > 0 else 0.0,
            "cong_thuc": _ct(f"{_vi(_r(phi_gh))}đ phí giao hàng, một lần", phi_gh, sl),
        })

    # --- CHI PHÍ KHÁC: các khoản LẺ người lập phiếu tự khai, GỘP vào giá vốn ---------------------
    #
    # Mỗi dòng là một cặp (tên tự gõ, số tiền) — làm kẽm ngoài, phí thiết kế, tiền mẫu… Máy KHÔNG
    # hiểu cái tên: không tra danh mục, không suy ra bước nào, không có công thức. Nó chỉ cộng tiền
    # và chép lại đúng cái tên ấy để người đọc phiếu biết tiền đi đâu.
    #
    # MỘT LẦN cho cả sản lượng (như phí chở, như tiền dao) ⇒ khi chia vào giá vốn, đơn nhỏ gánh
    # nặng hơn đơn lớn. Cố ý — cùng lý do đã ghi ở hai khoản kia.
    #
    # Dòng 0đ KHÔNG đẻ: người dùng bấm "+" xong chưa kịp gõ tiền thì dòng đó chưa phải một khoản
    # chi, bày ra bảng chỉ tổ dài thêm. Tên trống mà CÓ tiền thì vẫn đẻ, gọi là "Chi phí khác" —
    # tiền có thật thì không được im lặng nuốt.
    chi_phi_khac_dong: list[dict] = []
    for cp in (tp.get("chi_phi_khacs") or []):
        tien_cp = _f(cp.get("so_tien"))
        if tien_cp <= 0:
            continue
        ten_cp = (str(cp.get("ten") or "")).strip() or "Chi phí khác"
        chi_phi_khac_dong.append({"ten": ten_cp, "thanh_tien": _r(tien_cp)})
        rows["chi_phi_khac"].append({
            "loai": "chi_phi_khac",
            "ten": _pre(name, ten_cp),
            "thanh_tien": _r(tien_cp),
            "gia_don_sp": _r(tien_cp / sl) if sl > 0 else 0.0,
            "cong_thuc": _ct(f"{_vi(_r(tien_cp))}đ {ten_cp}, một lần", tien_cp, sl),
        })

    total = sum(_f(r.get("thanh_tien")) for grp in rows.values() for r in grp)
    return {
        "name": name,
        "rows": rows,
        "phi_khuon_dong": khuon_dong,
        "phi_khuon": _r(sum(_f(d["thanh_tien"]) for d in khuon_dong)),
        "phi_giao_hang": _r(phi_gh),
        "chi_phi_khac_dong": chi_phi_khac_dong,
        "chi_phi_khac": _r(sum(_f(d["thanh_tien"]) for d in chi_phi_khac_dong)),
        "total": _r(total),
        "co_giay": co_giay,
        "meta": {
            "so_luong": sl, "gia_von_don": _r(total / sl) if sl > 0 else 0.0,
            "con": con, "con_auto": bool(con_auto), "so_manh_xa": xa,
            "to_net": to_net, "to_gross": to_dau_vao, "to_nguyen": to_nguyen,
            "so_kem": so_kem, "so_luot": so_luot,
            "so_kem_goi_y": kem_goi_y, "so_kem_tay": so_kem_tay,
            # Mực + ba số dẫn xuất trả ngược lên UI: người dùng gõ TẬP, engine chốt SỐ — client
            # khỏi phải cài lại luật đếm process/pha rồi lệch với backend.
            "muc_a": muc_a, "muc_b": muc_b, "kem_moi_tay": kem_mau,
            "so_mau_a": so_mau_a, "so_mau_b": so_mau_b, "so_mau_pha": so_mau_pha,
            "to_dau_vao": to_dau_vao, "to_sau_in": to_sau_in,
            "bu_hao_auto": _r(finishing_spoilage_sum),   # Σ bù hao công đoạn (chuỗi ngược)
            "loi_chuoi": loi_chuoi,                      # chuỗi đứt đơn vị — LỖI chặn lưu phiếu
            "bu_hao_chi_tiet": bu_hao_chi_tiet,          # phân rã: bước nào ăn bao nhiêu tờ
            "so_trang": so_trang, "trang_moi_tay": trang_moi_tay,   # người dùng khai
            "so_to_per_sp": so_to_per_sp,                # sách: số tay; tờ rời: số tờ mỗi sản phẩm
            "to_ra_cuoi": to_ra_cuoi, "so_tp_ra": so_tp_ra,  # khép mạch tờ → thành phẩm
            # Hai ô nhập tay đã bỏ hẳn ("− Hao" trước, "+ Bù thêm" 15/08/2026) — giữ khoá trả về
            # ở 0 để phiếu cũ và màn cũ đọc không vỡ; đừng dựng lại ô nào ở đây.
            "bu_hao_tay": 0, "hao_tay": 0,
        },
    }


def cum_san_pham(ds: list[tuple[str, str | None, int]]) -> list[dict]:
    """Gom các thành phần thành SẢN PHẨM khách mua — đúng luật gộp dòng của bản in báo giá
    (`frontend/src/utils/gop-nhom.ts`): cùng nhãn `nhom_bao_gia` (bỏ khoảng trắng, không phân biệt
    hoa thường) VÀ cùng SL mới là một sản phẩm. Ruột 1.000 + bìa 1.000 của cụm "Sách A5" là MỘT
    sản phẩm 1.000 cuốn, không phải 2.000. Thành phần không nhãn đứng riêng.

    `ds` = [(tên thành phần, nhãn nhóm, SL đã rơi về SL mặc định phiếu)]. Trả [{ten, so_luong}]
    theo thứ tự thành phần đầu của mỗi cụm; cụm lấy tên NHÃN, SL của cụm (không cộng dồn)."""
    out: list[dict] = []
    vi_tri: dict[tuple[str, int], int] = {}
    for ten, nhom, sl in ds:
        nhan = (nhom or "").strip()
        if not nhan:
            out.append({"ten": ten, "so_luong": sl})
            continue
        khoa = (nhan.lower(), sl)
        if khoa not in vi_tri:
            vi_tri[khoa] = len(out)
            out.append({"ten": nhan, "so_luong": sl})
    return out


def compute_phieu(*, so_luong: int, thanh_phans: list[dict], warnings: list[str] | None = None) -> dict:
    """Tính giá vốn 1 phiếu theo thành phần → 2 nhóm (nvl · cong_doan).

    Returns:
        {meta:{so_luong, so_thanh_phan, gia_von_don, components:[{idx,name,gia_von_tp,...}]},
         groups:[{idx,name,columns,rows,subtotal}], grand_total, warnings}.
    """
    warns = warnings if warnings is not None else []
    so_luong = _i(so_luong)
    flags: dict = {}

    grouped: dict[str, list[dict]] = {k: [] for k in _NHOM}
    components: list[dict] = []

    for i, tp in enumerate(thanh_phans or []):
        one = _compute_one(tp, so_luong, warns, flags)
        # `san_pham` + `ten_dong` để bảng chi tiết bày cột Sản phẩm riêng thay vì đọc tên ghép
        # "SP · dòng". `ten` giữ nguyên dạng ghép vì nơi khác (in, lệnh SX, test) còn đọc nó.
        dau = f"{(one['name'] or '').strip()} · "
        for idx in _NHOM:
            for r in one["rows"][idx]:
                ten = r.get("ten") or ""
                r["san_pham"] = (one["name"] or "").strip()
                r["ten_dong"] = ten[len(dau):] if dau != " · " and ten.startswith(dau) else ten
            grouped[idx].extend(one["rows"][idx])
        components.append({
            "idx": i, "name": one["name"], "gia_von_tp": one["total"],
            # Giá vốn trên có tiền giấy không: báo giá chụp cùng lúc với con số (`quote_items.thieu_giay`).
            "co_giay": one["co_giay"],
            # ⚠️ Phí khuôn ĐÃ NẰM TRONG `gia_von_tp` — nó là một dòng tiền của nhóm Công đoạn
            # (xem `_compute_one`) nên `total` cộng rồi. Hai khoá dưới chỉ để BÀY RA "trong giá vốn
            # có bao nhiêu tiền dao"; cộng thêm lần nữa là tính hai lần, mà báo giá lấy thẳng
            # `gia_von_tp` làm giá vốn khoá nên sai sẽ chạy tới tận hoá đơn.
            "phi_khuon": one["phi_khuon"], "phi_khuon_dong": one["phi_khuon_dong"],
            # ⚠️ Phí giao hàng CŨNG đã nằm trong `gia_von_tp` (một dòng của nhóm Giao hàng). Khoá
            # này chỉ để BÀY RA, cộng thêm lần nữa là tính hai lần — mà Báo giá lấy thẳng
            # `gia_von_tp` làm giá vốn khoá nên sai sẽ chạy tới tận hoá đơn.
            "phi_giao_hang": one["phi_giao_hang"],
            # ⚠️ Chi phí khác CŨNG đã nằm trong `gia_von_tp` (các dòng của nhóm `chi_phi_khac`).
            # Hai khoá dưới chỉ để BÀY RA "trong giá vốn có những khoản lẻ nào"; cộng thêm lần nữa
            # là tính hai lần — mà Báo giá lấy thẳng `gia_von_tp` làm giá vốn khoá.
            "chi_phi_khac": one["chi_phi_khac"], "chi_phi_khac_dong": one["chi_phi_khac_dong"],
            **one["meta"],
        })

    if not thanh_phans:
        warns.append("Phiếu chưa có thành phần nào — giá vốn = 0.")

    groups = []
    grand_total = 0.0
    for idx in _NHOM:
        rws = grouped[idx]
        # Hai nhóm khoản-một-lần chỉ tồn tại khi CÓ khai: phiếu cũ và phiếu không thu tiền chở /
        # không có khoản lẻ nào phải ra đúng hai nhóm như trước, không thêm khối rỗng nào vào bảng
        # chi tiết lẫn bản in.
        if idx in ("giao_hang", "chi_phi_khac") and not rws:
            continue
        subtotal = sum(_f(r.get("thanh_tien")) for r in rws)
        grand_total += subtotal
        groups.append({"idx": idx, "name": _NAMES[idx], "columns": _COLS[idx],
                       "rows": rws, "subtotal": _r(subtotal)})

    # Đếm theo SẢN PHẨM khách mua, không theo thành phần (13/10/2026): cuốn sách = ruột + bìa cùng
    # nhóm báo giá là MỘT sản phẩm. Cộng SL từng thành phần thì 1.000 cuốn thành 2.000 SP và giá vốn
    # mỗi sản phẩm ra một nửa số đúng (PTG-2026-0005: 10.206 đ thay vì 20.412 đ/cuốn).
    cum = cum_san_pham([
        (str(c.get("name") or ""), (thanh_phans[c["idx"]] or {}).get("nhom_bao_gia"), _i(c.get("so_luong")))
        for c in components
    ])
    tong_sl = sum(_i(k["so_luong"]) for k in cum)
    gia_von_don = (grand_total / tong_sl) if tong_sl > 0 else 0.0
    return {
        "meta": {
            "so_luong": so_luong,            # SL mặc định phiếu (dùng khi sản phẩm chưa nhập SL)
            "tong_so_luong": tong_sl,        # Σ SL các SẢN PHẨM (cụm báo giá, xem `cum_san_pham`)
            "so_thanh_phan": len(thanh_phans or []),   # số THÀNH PHẦN (ruột, bìa tính riêng)
            "so_san_pham": len(cum),                   # số SẢN PHẨM khách mua (ruột + bìa = 1)
            "gia_von_don": _r(gia_von_don),            # đơn giá BÌNH QUÂN (Σ giá vốn / Σ SL sản phẩm)
            # Σ phí khuôn CẢ PHIẾU — số để SOI, đã nằm SẴN trong `grand_total` và `gia_von_don`.
            # Báo giá KHÔNG đẻ dòng riêng cho nó: nó lấy `gia_von_tp` của từng sản phẩm làm giá vốn
            # rồi markup, nên tiền dao được markup cùng phần còn lại. Đừng cộng nó vào đâu nữa.
            "phi_khuon": _r(sum(_f(c.get("phi_khuon")) for c in components)),
            "components": components,
        },
        "groups": groups,
        "grand_total": _r(grand_total),
        "warnings": warns,
        # LỖI chặn LƯU phiếu (khác `warnings`): số đã tính là số sai, không được thành giá vốn.
        "loi": [s for c in components for s in (c.get("loi_chuoi") or [])],
    }
