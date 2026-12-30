"""KHOÁ hành vi của `app.catalog_registry` — bảng khai một-nguồn cho 11 màn Cấu hình danh mục.

Đợt B8 gom bốn bản chép tay ở backend (seed quyền · `SCOPELESS_MODULES` · `LOAI_MODULE` của nhật
ký · `model_cua` của luồng xoá) về một chỗ. Rút trừu tượng kiểu này hỏng IM LẶNG: mất một khoá
quyền thì màn vẫn chạy, chỉ có vai không phải Giám đốc là mở ra thấy 403 — không test nào đỏ.

Nên mọi bảng ở đây được chép NGUYÊN VĂN từ bản TRƯỚC refactor và ghi CỨNG. So registry với chính
nó thì test luôn xanh kể cả khi registry sai.

Thêm màn danh mục MỚI thì các bảng dưới phải thêm ĐÚNG một dòng, kèm ghi chú vì sao — đừng nới
lỏng phép so sánh cho nó xanh, làm thế là giết đúng cái tác dụng của file này. Đã thêm:
`dm_thanh_pham` (19/08/2026, mg 0203 · docs/prd-thanh-pham.md). Gỡ một màn thì cũng bớt ĐÚNG một
dòng kèm ghi chú — đã gỡ: `dm_bu_hao` (22/09/2026, mg 0327 · bậc bù hao về thẳng Công đoạn);
`dm_loai_san_pham` + `dm_chung_loai_giay` (27/09/2026, mg 0342 · chủ bỏ hai danh mục).
"""
from __future__ import annotations

from app.catalog_registry import DANH_MUC, MODULE_KEYS, MODULE_THEO_LOAI, dang_ky_json
from app.models.cong_doan import CongDoan
from app.models.don_vi_do import DonViDo
from app.models.khuon_be import KhuonBe
from app.models.may_thiet_bi import MayThietBi
from app.models.vat_lieu_kho import GiayNguyen, VatTuInAn
from app.routers.nhat_ky_danh_muc import LOAI_MODULE
from app.seed import MODULES
from app.services.danh_muc_tham_chieu import DEM_THEO_LOAI, model_cua
from app.services.role_service import SCOPELESS_MODULES

# ── Bản gốc, chép tay từ code TRƯỚC đợt B8 ──────────────────────────────────────

#: `role_service.SCOPELESS_MODULES` bản cũ — 11 khoá danh mục + Kỹ thuật máy, cộng 4 màn khối
#: Sản xuất tách khoá riêng ngày 17/08/2026 (đã soi: không router nào của chúng đọc scope).
#: `san_xuat` KHÔNG có mặt — `lsx.py` đọc scope thật để thợ chỉ thấy lệnh của mình.
#: `bai_ghep` (màn cũ) rời danh sách 18/08/2026: mg `0216` chép quyền sang `bai_ghep_2` rồi xoá khoá;
#: `bai_ghep_2` gỡ nốt 23/12/2026 (mg `0535`), bài ghép theo quyền `san_xuat`.
#: `xep_lich` (màn cũ) rời danh sách 19/08/2026: mg `0219` chép quyền sang `xep_lich_2` rồi xoá khoá.
#: `yeu_cau_sua_chua` (20/08/2026) rời danh sách 24/09/2026: mg `0332` gỡ khoá, "Báo máy hỏng"
#: thành ô chi tiết `ky_thuat_may:can_request` — nó vốn là TAB của màn Sửa chữa máy, không phải
#: màn riêng. Việc "chỉ sửa lời báo của mình" vẫn do `_kiem_chu_yeu_cau` chặn theo người gửi.
#: `dm_kcs_tieu_chi` (31/08/2026, Task 3 KCS kiêm nhiệm): danh mục Tiêu chí KCS — checklist chuẩn
#: dùng chung cả xưởng, không có khái niệm "tiêu chí của tôi", scopeless như mọi màn danh mục khác.
SCOPELESS_CU = frozenset({
    # `dm_bu_hao` rời danh sách 22/09/2026: mg `0327` xoá khoá khỏi `modules` + `role_permissions`,
    # bậc bù hao nay khai trong chính màn Công đoạn nên không còn màn riêng để cấp quyền.
    # `dm_loai_san_pham` + `dm_chung_loai_giay` rời danh sách 27/09/2026: mg `0342` gỡ hai danh mục.
    "dm_thiet_bi", "dm_cong_doan",
    "dm_don_vi", "dm_giay", "dm_vat_tu", "khuon_be", "dm_kho_hang",
    # Thành phẩm (19/08/2026, mg 0203): danh mục thì KHÔNG có phạm vi — bỏ sót ở đây là màn mọc
    # ra dropdown Phạm vi, rồi scope `own` bó âm thầm quyền vừa cấp.
    "dm_thanh_pham",
    "ky_thuat_may",
    "ke_hoach_vat_tu", "phieu_bao_tri",
    # Xếp lịch (bàn cấp LỆNH, 10/09/2026) — không đọc scope lần nào. Khoá đi qua `xep_lich_2` rồi
    # `xep_lich_3`; 18/09/2026 gộp về đúng `xep_lich`, mg `0314` chép quyền rồi xoá hai khoá cũ.
    "xep_lich",
    "dm_kcs_tieu_chi",
    # Xe giao hàng (12/09/2026): danh mục biển số dùng chung cả xưởng, không có "xe của tôi".
    "dm_xe",
    # BA khoá vào danh sách 24/09/2026, cùng đợt dọn "một mục thanh bên = một ô quyền":
    #   • `quy_trinh_kinh_doanh` (mg `0329`) — bản đồ luồng TĨNH vẽ bằng SVG, không đọc dữ liệu
    #     của ai nên không có "quy trình của tôi".
    #   • `bao_cao_kho` (mg `0329`) — sổ của CẢ KHO; `kho_baocao.py` không đọc scope quyền, lọc
    #     theo kho người dùng chọn.
    #   • `noi_quy` (mg `0330`) — nội quy lao động là tài liệu CHUNG toàn công ty; chủ chốt:
    #     *"nội quy công ty mặc định tất cả và không cho chỉnh sửa"*.
    "quy_trinh_kinh_doanh", "bao_cao_kho", "noi_quy",
    # `ton_kho` (mg `0334`) ĐÃ RA KHỎI danh sách 05/10/2026: tách thành một dòng cho MỖI KHO
    # (`ton_kho_<id>`, mg `0369`) — scopeless theo tiền tố ở `role_service._la_scopeless`.
    # `activity_log` (25/09/2026) — nhật ký KHÔNG có "của tôi": nó ghi việc của cả hệ thống, và
    # cái quyết định ai thấy dòng nào là NGƯỜI XEM CÓ MỞ ĐƯỢC MÀN SINH RA DÒNG ĐÓ KHÔNG, không
    # phải scope của vai (`ActivityService._chan`). Để scope `own` ở đây là dựng một hàng rào giả
    # rồi tự tin vào nó.
    "activity_log",
    # Bốn màn sổ sách kế toán / tài sản (05/10/2026): `accounting.py` · `tai_san.py` không đọc
    # scope của các khoá này lần nào — ô Phạm vi trước đó bày ba lựa chọn mà chọn gì cũng như nhau.
    "phieu_chi", "phieu_thu", "tk_ngan_hang", "tai_san",
    # Hóa đơn bán, Hóa đơn mua (04/12/2026): chứng từ chung của kế toán, không có "của tôi".
    "hoa_don_ban", "hoa_don_mua",
    # KCS (09/10/2026, mg 0383): kiểm cả chuỗi mọi tổ — không có "lần kiểm của tôi".
    "kcs",
    # Mục thu chi + Báo cáo thu chi (11/10/2026, mg 0395): danh mục và sổ của cả công ty.
    "dm_muc_thu_chi", "bao_cao_thu_chi",
    # Mua hàng (14/10/2026, mg 0411): ai có màn Mua hàng thấy mọi phiếu mua — "để tất cả và không
    # chuyển đổi được".
    "thu_mua",
    # Chỉ In Hà Phương (08/11/2026): Hàng thương mại và Xe giao hàng kiểu Hà Phương — danh mục chung.
    "hang_thuong_mai", "xe_giao_hang",
    # Quy trình duyệt (24/12/2026, mg 0538): luồng duyệt của cả công ty, không có "của tôi".
    "quy_trinh_duyet",
})

#: `nhat_ky_danh_muc.LOAI_MODULE` — tên chính của từng màn, 2 tên đời cũ (`machine`/`operation`),
#: bảng phụ `don_vi_quy_doi`, các khoá Kỹ thuật máy.
LOAI_MODULE_CU = {
    # `loai_san_pham` / `product_type` / `chung_loai_giay` gỡ 27/09/2026 (mg `0342`).
    "may_thiet_bi": "dm_thiet_bi",
    "machine": "dm_thiet_bi",
    "cong_doan": "dm_cong_doan",
    "operation": "dm_cong_doan",
    "don_vi_do": "dm_don_vi",
    "don_vi_quy_doi": "dm_don_vi",
    "giay": "dm_giay",
    "vat_tu": "dm_vat_tu",
    # Thành phẩm (19/08/2026) — thiếu dòng này thì nhật ký của màn đó trả 404 dù bản ghi có đủ
    # lịch sử sửa ĐVT.
    "thanh_pham": "dm_thanh_pham",
    "khuon_be": "khuon_be",
    "kho_hang": "dm_kho_hang",
    # Xe giao hàng (12/09/2026) — thiếu dòng này thì nhật ký màn Xe trả 404.
    "xe": "dm_xe",
    "ky_thuat_sua_chua": "ky_thuat_may",
    "ky_thuat_bao_tri": "ky_thuat_may",
    # Yêu cầu báo hỏng: người báo phải đọc được lịch sử lời báo của chính mình (dòng "đã tạo
    # phiếu SC-0006" / "từ chối vì …" chính là câu trả lời cho họ). Trước 24/09/2026 phải khai
    # TUPLE hai khoá vì họ không có `ky_thuat_may`; nay ô "Báo máy hỏng" là ô chi tiết của chính
    # khoá đó (mg `0332`) và ô chi tiết tự hàm ý Xem, nên một khoá là đủ.
    "ky_thuat_yeu_cau": "ky_thuat_may",
    # Tiêu chí KCS (31/08/2026, Task 3 KCS kiêm nhiệm) — màn thứ 13, module riêng.
    "san_xuat_kcs_tieu_chi": "dm_kcs_tieu_chi",
    # Mục thu chi (11/10/2026).
    "muc_thu_chi": "dm_muc_thu_chi",
    # Chỉ In Hà Phương (08/11/2026).
    "hang_thuong_mai": "hang_thuong_mai",
    "xe_giao_hang": "xe_giao_hang",
}

#: `danh_muc_tham_chieu.model_cua` bản cũ — đúng 6 loại có model (`bu_hao` gỡ 22/09/2026,
#: `loai_san_pham` + `chung_loai_giay` gỡ 27/09/2026).
MODEL_CU = {
    "cong_doan": CongDoan, "don_vi_do": DonViDo, "khuon_be": KhuonBe,
    "giay": GiayNguyen, "vat_tu": VatTuInAn,
    # Máy vào bản đồ 15/08/2026 cùng cột `active` (mg `0202`): trước đó nó `model=None`
    # nên `kiem-xoa` trả 404 và hộp thoại xoá của màn Máy rơi vào ngõ cụt.
    "may_thiet_bi": MayThietBi,
}


# ── Khoá bốn nơi đọc registry ───────────────────────────────────────────────────
def test_scopeless_modules_y_nguyen_ban_cu():
    """Sót một khoá ⇒ danh mục đó lại có dropdown Phạm vi và scope `own` bó âm thầm quyền vừa cấp."""
    assert SCOPELESS_MODULES == SCOPELESS_CU


def test_loai_module_y_nguyen_ban_cu():
    """Sót một khoá ⇒ nhật ký của màn đó trả 404, kể cả khi bản ghi có đủ lịch sử."""
    assert LOAI_MODULE == LOAI_MODULE_CU


def test_model_cua_y_nguyen_ban_cu():
    """Đúng 6 loại có model. Tên đời cũ (`machine`…) và màn chưa có bộ đếm phải trả None —
    trả model theo tên lạ là mở thêm một đường vào luồng xoá bằng khoá không ai khai."""
    for loai, lop in MODEL_CU.items():
        assert model_cua(loai) is lop, f"{loai}: model_cua trả sai lớp"
    for loai in ("kho_hang", "machine", "product_type", "operation", "loai_san_pham",
                 "chung_loai_giay", "don_vi_quy_doi", "bu_hao", "khong_co_loai_nay"):
        assert model_cua(loai) is None, f"{loai}: phải là None, không được suy ra model"


def test_seed_modules_giu_du_o_quyen_va_khong_trung():
    """Ma trận quyền lấy dòng từ bảng `modules` do seed đẻ ra. Thiếu một dòng = không cấp được
    quyền cho màn đó; trùng một dòng = seed đè nhãn qua lại giữa hai lần chạy."""
    keys = [k for k, _ in MODULES]
    assert len(keys) == len(set(keys)), "MODULES có khoá trùng"
    nhan_theo_key = dict(MODULES)
    for dm in DANH_MUC:
        assert dm.module in nhan_theo_key, f"seed thiếu ô quyền cho màn {dm.nhan}"
        assert nhan_theo_key[dm.module] == dm.nhan


# ── Khoá chính bảng khai ────────────────────────────────────────────────────────
def test_khuon_be_giu_nguyen_chuoi_quyen():
    """`khuon_be` KHÔNG có tiền tố `dm_`. Chuỗi này đang nằm trong `role_permissions` của DB thật:
    đổi cho "nhất quán" là làm mồ côi mọi quyền đã cấp, phải có migration UPDATE đi kèm."""
    assert MODULE_THEO_LOAI["khuon_be"] == "khuon_be"
    assert "dm_khuon_be" not in MODULE_KEYS


def test_khong_trung_loai_khong_trung_module():
    loai = [d.loai for d in DANH_MUC] + [a for d in DANH_MUC for a in d.alias_loai]
    assert len(loai) == len(set(loai)), "trùng `loai` giữa tên chính và tên đời cũ"
    # 11 từ 11/10/2026 (thêm Mục thu chi); 10 sau khi gỡ Loại sản phẩm + Chủng loại giấy (27/09/2026); 12 sau khi Bù hao được hợp nhất
    # vào Công đoạn (22/09/2026; trước đó 13, từ đợt hợp nhất Công việc khoán 21/09). Con số phải
    # ĐỔI chứ không được bỏ — nó bắt cả trường hợp lỡ tay khai trùng một màn thành hai dòng.
    # 13 từ 08/11/2026: thêm Hàng thương mại + Xe giao hàng kiểu Hà Phương (chỉ In Hà Phương bật).
    assert len(MODULE_KEYS) == len(set(MODULE_KEYS)) == 13


def test_dem_theo_loai_phu_dung_cac_man_co_model():
    """Hai bảng phải khớp: khai model mà quên hàm đếm ⇒ luồng xoá trả "chưa rà được nơi dùng"
    cho một màn có thật, người dùng không xoá hẳn được gì."""
    assert set(DEM_THEO_LOAI) == {d.loai for d in DANH_MUC if d.model}


# ── Endpoint /api/danh-muc/dang-ky ──────────────────────────────────────────────
def _admin(client) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_dang_ky_tra_du_cac_man(client):
    r = client.get("/api/danh-muc/dang-ky", headers=_admin(client))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    # Bản cài mặc định (Sao Việt Nhật) tắt `thuong_mai` + `giao_hang_hp` ⇒ hai màn chỉ Hà Phương có
    # không vào bảng khai, vẫn đúng 11 màn như trước.
    assert len(items) == 11
    assert not {"hang_thuong_mai", "xe_giao_hang"} & {i["module"] for i in items}
# `test_dang_ky_tra_du_11_man` GỠ 21/08/2026 — trùng việc với `test_dang_ky_tra_du_cac_man`
# ngay trên (cả hai đếm số màn của endpoint đăng ký). Con số 14 (31/08/2026) rút còn 13
# (10/09/2026) khi màn "Lý do & lỗi SX" gỡ hẳn, rồi còn 12 (22/09/2026) khi màn Bù hao gỡ, rồi còn 10 (27/09/2026) khi Loại sản phẩm +
# Chủng loại giấy gỡ.


def test_dang_ky_khong_bi_nuot_vao_route_co_tham_so(client):
    """Route TĨNH `/dang-ky` phải khai TRƯỚC `/{loai}/...`. Nuốt nhầm thì chuỗi "dang-ky" đi vào
    `{loai}` và endpoint trả 404/422 thay vì bảng khai."""
    r = client.get("/api/danh-muc/dang-ky", headers=_admin(client))
    assert r.status_code == 200 and isinstance(r.json().get("items"), list)


def test_dang_ky_bat_dang_nhap(client):
    """Bảng khai tĩnh nên KHÔNG đẻ ô quyền mới, nhưng vẫn phải đăng nhập — nó lộ đúng cấu trúc
    menu của hệ thống."""
    assert client.get("/api/danh-muc/dang-ky").status_code in (401, 403)


def test_moi_man_deu_co_o_quyen_that_trong_db(client):
    """Khoá quyền trong registry phải TỒN TẠI trong bảng `modules` sau khi seed chạy — khai một
    chuỗi không ai seed thì ma trận quyền lặng lẽ bỏ qua dòng đó, không báo gì."""
    # Đọc thẳng bảng `modules`: ma trận (`/api/rbac/modules`) bỏ dòng của phân hệ đang tắt.
    from app.db import SessionLocal
    from app.models.module import Module
    with SessionLocal() as db:
        thuc = {m.key: m.label for m in db.query(Module).all()}
    thieu = [d.module for d in DANH_MUC if d.module not in thuc]
    assert not thieu, f"seed chưa đẻ ô quyền cho: {thieu}"
    lech = [(d.module, thuc[d.module], d.nhan) for d in DANH_MUC if thuc[d.module] != d.nhan]
    assert not lech, f"nhãn ô quyền lệch registry: {lech}"
