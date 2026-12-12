"""Xuất / Nhập Excel cho các màn Cấu hình danh mục đang hoạt động.

Cơ chế dùng chung sống ở `services/catalog_excel.py` + `services/catalog_excel_specs.py`; router
chỉ điều phối (`routers/catalog_base.make_catalog_router`, tham số `excel_spec`). Test đi qua
`TestClient` thật và dựng `.xlsx` bằng `openpyxl` trong bộ nhớ — cùng đường người dùng đi.

VÌ SAO GOM NHIỀU MÀN VÀO MỘT TEST: fixture `client` drop + create lại toàn bộ schema mỗi test
(~3 giây). Kiểm cấu trúc và round-trip từng màn bằng test riêng là hơn một phút chỉ để dựng
đi dựng lại cùng một DB. Các test cấu trúc vì thế lặp TRONG một test; test hành vi thì tách riêng
để khi đỏ còn biết vỡ ở luật nào.

Phủ theo đúng bảng nghiệm thu đã chốt:

* xuất: đúng sheet/cột từng màn · CẢ dòng đã ngừng · đủ công thức · sạch mọi trường lịch sử;
* round-trip: xuất → xem trước → chốt mà không sửa gì ⇒ toàn bộ `khong_doi`, KHÔNG đẻ nhật ký;
* sửa: công thức · bậc tính · thứ tự · dữ liệu con · xoá dòng con · ô trống · thiếu cột/sheet;
* chặn: sai màn · sai phiên bản · trùng mã · sai kiểu · công thức quẩn · tham chiếu ma;
* giao dịch: lỗi ở DÒNG CUỐI vẫn rollback sạch cả file;
* quyền: đọc thì xuất được, nhập cần CẢ `create` lẫn `update`;
* tương thích: file Excel đời cũ (không `_meta`, tên sheet/cột cũ) vẫn nhập được.
"""
from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models.audit import AuditLog
from app.models.department import Department
from app.models.role import SCOPE_ALL
from app.models.vat_lieu_kho import VatTuInAn
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import create_access_token, hash_password
from app.services.catalog_excel import PHIEN_BAN, SHEET_GIU, SHEET_META
from app.services.catalog_excel_specs import SPECS

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TO_TEST = "Hành chính nhân sự"
TO_SX_TEST = "Tổ thử Excel"


# ======================================================================================
# Tiện ích
# ======================================================================================


def _login(client, username="admin", password="admin123") -> dict[str, str]:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _bytes(wb: Workbook) -> bytes:
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _wb_tu(headers: list[str], rows: list[list], *, ten_sheet: str,
           loai: str | None = None, phien_ban: str | None = None) -> bytes:
    """Workbook TỐI THIỂU: sheet `_meta` (chỉ khi khai `loai`) + một sheet chính."""
    wb = Workbook()
    ws = wb.active
    if loai is None:
        ws.title = ten_sheet          # file đời cũ: không có `_meta`
    else:
        ws.title = SHEET_META
        ws.append(["khoa", "gia_tri"])
        ws.append(["loai", loai])
        ws.append(["phien_ban", phien_ban or PHIEN_BAN])
        ws = wb.create_sheet(ten_sheet)
    ws.append(headers)
    for r in rows:
        ws.append(r)
    return _bytes(wb)


def _xuat(client, h, prefix: str) -> Workbook:
    r = client.get(f"{prefix}/mau-excel", headers=h)
    assert r.status_code == 200, r.text
    return load_workbook(BytesIO(r.content))


def _nhap(client, h, prefix: str, noi_dung: bytes, mode: str = "preview"):
    return client.post(
        f"{prefix}/import-excel", params={"mode": mode},
        files={"file": ("import.xlsx", noi_dung, XLSX)}, headers=h,
    )


def _bang(ws) -> tuple[list, list[list]]:
    hang = list(ws.iter_rows(values_only=True))
    if not hang:
        return [], []
    return list(hang[0]), [list(r) for r in hang[1:]
                           if r and not all(o is None for o in r)]


def _chinh(client, h, loai: str) -> tuple[list, list[list]]:
    """`(tiêu đề, dòng)` của SHEET CHÍNH màn `loai`."""
    return _bang(_xuat(client, h, PREFIX[loai])[SPECS[loai].tieu_de[:31]])


def _dong_theo_ma(tieu_de: list, dong: list[list], ma: str) -> list:
    i = tieu_de.index("Mã")
    for d in dong:
        if d[i] == ma:
            return d
    raise AssertionError(f'Không thấy mã "{ma}".')


def _dem_nhat_ky() -> int:
    db = SessionLocal()
    try:
        return db.execute(select(func.count()).select_from(AuditLog)).scalar_one()
    finally:
        db.close()


def _to() -> tuple[int, str, str]:
    """`(id, mã, tên)` của một TỔ có thật — tổ phụ trách của Công đoạn. Phải là nút lá khối Sản xuất
    (07/10/2026); trước đó nền mượn phòng HCNS (`TO_TEST`) và server nhận mọi phòng ban."""
    db = SessionLocal()
    try:
        depts = DepartmentRepository(db)
        d = depts.get_by_name(TO_SX_TEST)
        if d is None:
            d = Department(name=TO_SX_TEST, code="PB-XL-TO", la_san_xuat=True)
            db.add(d)
            db.commit()
        return d.id, d.code, d.name
    finally:
        db.close()


# ======================================================================================
# Dữ liệu nền: MỘT dòng cho mỗi màn, đủ công thức + bảng con để round-trip có nghĩa
# ======================================================================================

PREFIX = {
    "kho_hang": "/api/kho",
    "khuon_be": "/api/khuon-be",
    "don_vi_do": "/api/don-vi",
    "giay": "/api/vat-lieu-kho/giay",
    "vat_tu": "/api/vat-lieu-kho/vat-tu-in-an",
    "thanh_pham": "/api/vat-lieu-kho/thanh-pham",
    "cong_doan": "/api/cong-doan",
    "may_thiet_bi": "/api/may-thiet-bi",
    "xe": "/api/xe",
}
assert set(PREFIX) == set(SPECS), "PREFIX và SPECS phải phủ đúng ngần ấy màn như nhau."

MA = {
    "kho_hang": "KHO-T1", "khuon_be": "KB-T1",
    "don_vi_do": "dvt1",
    "giay": "GI-T1", "vat_tu": "VT-T1", "thanh_pham": "TP-T1",
    "cong_doan": "CD-T1", "may_thiet_bi": "MAY-T1", "xe": "51K-99999",
}


def _tao(client, h, loai: str, payload: dict) -> dict:
    r = client.post(PREFIX[loai], json=payload, headers=h)
    assert r.status_code == 201, f"{loai}: {r.text}"
    return r.json()


def _tao_thanh_pham(client, h, **cot) -> dict:
    """Thành phẩm KHÔNG khai tay qua API được (18/09/2026, `_chan_tao_tay`) — dòng do chốt đơn
    sinh ra bằng cách ghi thẳng bảng. Nền làm đúng như vậy rồi đọc lại qua API cho cùng hình dạng
    với `_tao`."""
    db = SessionLocal()
    try:
        tp = VatTuInAn(la_thanh_pham=True, **cot)
        db.add(tp)
        db.commit()
        tp_id = tp.id
    finally:
        db.close()
    r = client.get(f"{PREFIX['thanh_pham']}/{tp_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _dung_nen(client, h) -> dict[str, dict]:
    """Một dòng cho MỖI màn. Thứ tự quan trọng: màn được trỏ tới phải có trước màn trỏ đi."""
    to_id = _to()[0]
    ra: dict[str, dict] = {}
    ra["kho_hang"] = _tao(client, h, "kho_hang", {
        "ma": MA["kho_hang"], "ten": "Kho thử", "vi_tri": "Dãy A", "ghi_chu": "ghi chú kho"})
    ra["khuon_be"] = _tao(client, h, "khuon_be", {
        "ma": MA["khuon_be"], "ten": "Khuôn thử", "loai": "khuon_be",
        "ghi_chu": "gc"})
    ra["don_vi_do"] = _tao(client, h, "don_vi_do", {
        "ma": MA["don_vi_do"], "ten": "Đơn vị thử", "ho": "thanh_pham",
        "ghi_chu": "gc", "hieu_luc_tu": "2026-01-01"})
    # Công thức nền dùng TÊN BIẾN THẬT (`bien_cong_thuc._BANG`). Trước 07/09/2026 chỗ này gõ
    # `khoi_luong * don_gia` · `so_kg * don_gia` · `so_to * 100` — ba tên không hề tồn tại, và
    # không ai phát hiện vì server chưa soi ô công thức lúc lưu. Nay có soi (`kiem_cong_thuc`) nên
    # nền phải là câu chạy được, đúng như dữ liệu thật.
    ra["giay"] = _tao(client, h, "giay", {
        "ma": MA["giay"], "ten": "Giấy thử", "gsm": 250,
        "caliper_micron": 300,
        "tho": "canh_dai", "don_vi_gia": "kg", "don_gia": 28000, "gia_thi_truong": 30000,
        "kho_tinh_gia": True, "ghi_chu": "gc", "cong_thuc_gia": "dinh_luong * don_gia_giay"})
    ra["vat_tu"] = _tao(client, h, "vat_tu", {
        "ma": MA["vat_tu"], "ten": "Mực thử", "don_vi_gia": "kg", "don_gia": 450000,
        "ghi_chu": "gc", "cong_thuc_gia": "to_sau_in * don_gia_vat_tu"})
    ra["thanh_pham"] = _tao_thanh_pham(
        client, h, ma=MA["thanh_pham"], ten="Thành phẩm thử", don_vi_gia="cai", ghi_chu="gc")
    ra["cong_doan"] = _tao(client, h, "cong_doan", {
        "ma": MA["cong_doan"], "ten": "Công đoạn thử", "ten_hien_thi": "CĐ thử",
        "nhom": "finishing", "don_vi_vao": "to", "don_vi_ra": "con",
        "cong_thuc_gia": "to_dau_vao * 100",
        # Bậc bù hao nay là SHEET CON của chính Công đoạn (22/09/2026, mg `0327`) — trước đó nền
        # phải dựng một dòng danh mục Bù hao riêng rồi trỏ sang bằng `bu_hao_id`.
        "kieu_bu_hao": "theo_bac",
        "bac_bu_hao": [{"sl_den": 1000, "gia_tri": 150, "don_vi": "to"},
                       {"sl_den": None, "gia_tri": 3, "don_vi": "pct"}],
        "che_do_tinh": "theo_san_luong", "pricing_basis": "per_other",
        "department_ids": [to_id], "khoan_ghi_theo": "khong",
        "nhom_may_cho_phep": ["Bế"], "setup_cost": 50000, "setup_time": 15,
        "rate_tiers": [{"from_qty": 0, "rate": 120, "kieu": "moi_dv", "driver": "so_to"},
                       {"from_qty": 5000, "rate": 90, "kieu": "moi_dv", "driver": "so_to"}],
        "size_tiers": [{"den_cm": 50, "don_gia": 1000}, {"den_cm": 80, "don_gia": 1500}],
        "ghi_chu": "gc",
        # Tab VẬT TƯ của công đoạn (mg `0316`) — thay tầng đầu việc định mức đã gỡ (mg `0320`).
        "vat_tus": [{"vat_tu_id": ra["vat_tu"]["id"]}]})
    ra["may_thiet_bi"] = _tao(client, h, "may_thiet_bi", {
        "ma": MA["may_thiet_bi"], "ten": "Máy thử", "loai_may": "Máy in",
        "hang_san_xuat": "Heidelberg", "model": "SM74", "so_seri": "X1",
        "toc_do": 8000, "toc_do_min": 4000, "toc_do_max": 12000, "don_vi_toc_do": "to",
        "makeready_time_default": 30,
        "kho_max_dai": 1020, "kho_max_rong": 720, "kho_min_dai": 300, "kho_min_rong": 200,
        "kho_kem_dai": 1000, "kho_kem_rong": 700, "vung_in_dai": 980, "vung_in_rong": 690,
        "nhip_giay_mm": 10, "le_hong_mm": 8, "duoi_thang_mau_mm": 12, "ghi_chu": "gc",
        "fields_theo_loai": {
            "chuan_bi_khoan": [{"ten": "Canh máy", "phut": 20}, {"ten": "Rửa lô", "phut": 15}],
            "lich_bao_tri": [{"id": "hm-1", "viec": "Tra dầu", "so": 1, "don_vi": "thang",
                              "ngay_bat_dau": "2026-01-05", "dung_phut": 60,
                              "hang_muc": [{"id": "hm-1-1", "ten": "Lô nước"},
                                           {"id": "hm-1-2", "ten": "Ru lô mực"}]}],
            "khoa_la_khong_hieu": {"a": 1}}})
    # Xe BẮT BUỘC có mức (14/09/2026) — dựng một mức trước, đúng thứ tự màn Xe đòi.
    r = client.post("/api/giao-hang/muc-khoan-km", json={"ten": "Mức thử Excel"}, headers=h)
    assert r.status_code == 201, r.text
    muc_id = next(m for m in r.json()["items"] if m["ten"] == "Mức thử Excel")["id"]
    ra["xe"] = _tao(client, h, "xe", {
        "ma": MA["xe"], "ten": "Xe thử 5 tấn", "tai_trong": 5, "muc_khoan_km_id": muc_id,
        "ghi_chu": "gc xe"})
    return ra


# ======================================================================================
# 1 · XUẤT — sheet, cột, chỉ dòng đang dùng, sạch lịch sử
# ======================================================================================


def test_xuat_dung_sheet_va_cot_cho_cac_man(client, seed_credentials):
    """Mọi màn phải ra `_meta` (ẩn) + sheet chính + đủ sheet con, tiêu đề khớp spec."""
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)

    for loai, spec in SPECS.items():
        wb = _xuat(client, h, PREFIX[loai])

        assert SHEET_META in wb.sheetnames, loai
        assert wb[SHEET_META].sheet_state == "hidden", loai
        meta = {r[0]: r[1] for r in wb[SHEET_META].iter_rows(values_only=True) if r and r[0]}
        assert meta["loai"] == spec.loai
        assert meta["phien_ban"] == PHIEN_BAN

        ten_chinh = spec.tieu_de[:31]
        assert ten_chinh in wb.sheetnames, f"{loai}: thiếu sheet chính {ten_chinh}"
        tieu_de, dong = _bang(wb[ten_chinh])
        assert tieu_de == [c.nhan for c in spec.cot if not c.chi_nhap], loai
        assert dong, f"{loai}: sheet chính rỗng — dữ liệu nền chưa dựng?"

        for sheet in spec.sheets_con:
            assert sheet.ten[:31] in wb.sheetnames, f"{loai}: thiếu sheet con {sheet.ten}"
            cot_du_lieu = [c for c in (*sheet.khoa_phu, *sheet.cot) if not c.chi_nhap]
            mong = ([] if sheet.toan_cuc else [sheet.cot_cha]) \
                + (["Thứ tự"] if sheet.thu_tu else []) \
                + [c.nhan for c in cot_du_lieu]
            assert _bang(wb[sheet.ten[:31]])[0] == mong, f"{loai}/{sheet.ten}"


def test_xuat_khong_kem_bat_ky_truong_lich_su_nao(client, seed_credentials):
    """Nhật ký · "lần trước công thức" · mốc hệ thống · id trần: KHÔNG được lộ ra file.

    Nhập ngược một cột lịch sử là ghi đè quá khứ bằng thứ người ta vừa gõ tay — đúng cái mà cột
    lịch sử sinh ra để chống.
    """
    for loai, spec in SPECS.items():
        for c in spec.cot:
            assert not c.field.endswith(("_truoc", "_sua_luc")), f"{loai}: cột lịch sử {c.field}"
            assert c.field not in ("id", "created_at", "updated_at", "anh_url"), \
                f"{loai}: cột dẫn xuất/hệ thống {c.field}"
        for sheet in spec.sheets_con:
            for c in (*sheet.khoa_phu, *sheet.cot):
                assert not c.field.endswith(("_truoc", "_sua_luc")), f"{loai}/{sheet.ten}"

    # Và trên file thật: không tiêu đề nào mời người ta sửa lịch sử.
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    cam = ("lần trước", "lịch sử", "nhật ký", "sửa lúc", "phiên bản giá")
    for loai in SPECS:
        wb = _xuat(client, h, PREFIX[loai])
        for ten in wb.sheetnames:
            if ten in (SHEET_META, SHEET_GIU):
                continue
            for nhan in _bang(wb[ten])[0]:
                for xau in cam:
                    assert xau not in str(nhan).lower(), f"{loai}/{ten}: cột lịch sử “{nhan}”"


def test_xuat_du_moi_o_cong_thuc_dang_chay(client, seed_credentials):
    """Mọi ô công thức của mọi màn phải có mặt KÈM GIÁ TRỊ — đây chính là thứ người ta mở file ra
    để sửa. Thiếu một cột thì lần nhập sau nó bị hiểu là "giữ nguyên", im lặng, mãi mãi."""
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)

    mong = {
        # Giấy hết cột "Công thức tính định mức" (mg `0348`) — chỉ còn công thức giá.
        "giay": {"Công thức giá": "dinh_luong * don_gia_giay"},
        "cong_doan": {"Công thức giá": "to_dau_vao * 100"},
    }
    # "Công thức sản lượng" + "Đơn vị sản lượng" của Công đoạn GỠ 18/09/2026 (mg `0324`).
    tieu_de, _ = _chinh(client, h, "cong_doan")
    assert "Công thức sản lượng" not in tieu_de and "Đơn vị sản lượng" not in tieu_de
    # Máy · Vật tư khác KHÔNG còn cột đo lượng nào (mg `0274`) — cách đo nay
    # khai ở drawer Công đoạn, file Excel của ba màn này không được mời sửa lại nó. Bắt cả hai
    # tên: tên cũ ("Công thức lượng") lẫn tên mới ("… định mức"), không thì đổi tên xong là test
    # xanh trong khi cột lặng lẽ mọc lại.
    for loai in ("vat_tu", "may_thiet_bi"):
        tieu_de, _ = _chinh(client, h, loai)
        assert "Công thức lượng" not in tieu_de, loai
        assert "Công thức tính định mức" not in tieu_de, loai
    for loai, cot in mong.items():
        tieu_de, dong = _chinh(client, h, loai)
        d = _dong_theo_ma(tieu_de, dong, MA[loai])
        for nhan, gia_tri in cot.items():
            assert nhan in tieu_de, f"{loai}: thiếu cột “{nhan}”"
            assert d[tieu_de.index(nhan)] == gia_tri, f"{loai}/{nhan}"


def test_xuat_ca_dong_da_ngung_kem_trang_thai_false(client, seed_credentials):
    """Dòng đã NGỪNG vẫn ra file, cột `Trạng thái` = FALSE.

    Bỏ chúng đi thì bộ file không tự nhập lại được sang máy khác (dòng còn hiệu lực ở màn này
    được phép trỏ tới dòng đã ngừng ở màn kia), và ngừng dùng thành đường một chiều.
    """
    h = _login(client, **seed_credentials)
    con = _tao(client, h, "kho_hang", {"ma": "KHO-SONG", "ten": "Kho còn dùng"})
    chet = _tao(client, h, "kho_hang", {"ma": "KHO-NGUNG", "ten": "Kho ngừng dùng"})
    assert client.patch(f"/api/kho/{chet['id']}/active", json={"active": False},
                        headers=h).status_code == 200

    tieu_de, dong = _chinh(client, h, "kho_hang")
    ma = [d[0] for d in dong]
    assert con["ma"] in ma and chet["ma"] in ma
    i = tieu_de.index("Trạng thái")
    assert _dong_theo_ma(tieu_de, dong, con["ma"])[i] == "Có"
    assert _dong_theo_ma(tieu_de, dong, chet["ma"])[i] == "Không"


def test_bat_lai_dong_da_ngung_bang_excel(client, seed_credentials):
    """Đã ngừng thì bật lại được bằng chính file xuất ra — chiều ngược của test trên."""
    h = _login(client, **seed_credentials)
    o = _tao(client, h, "kho_hang", {"ma": "KHO-BAT-LAI", "ten": "Kho bật lại"})
    assert client.patch(f"/api/kho/{o['id']}/active", json={"active": False},
                        headers=h).status_code == 200

    noi_dung = _wb_tu(["Mã", "Tên", "Trạng thái"], [["KHO-BAT-LAI", "Kho bật lại", True]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    kq = _nhap(client, h, "/api/kho", noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq
    assert client.get(f"/api/kho/{o['id']}", headers=h).json()["active"] is True


def test_xuat_dich_fk_thanh_ma_nghiep_vu_khong_phai_id(client, seed_credentials):
    """FK ra file dưới dạng MÃ (kèm cột tên để đối chiếu) — số id chỉ có nghĩa trong đúng một DB."""
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    _, ma_to, ten_to = _to()

    tieu_de, dong = _chinh(client, h, "cong_doan")
    d = _dong_theo_ma(tieu_de, dong, MA["cong_doan"])
    assert d[tieu_de.index("Mã tổ phụ trách")] == ma_to
    assert d[tieu_de.index("Tên tổ phụ trách")] == ten_to


def test_xuat_bang_con_ra_sheet_doc_duoc_khong_phai_json(client, seed_credentials):
    """Bậc bù hao · bậc đơn giá · gói bảo trì: mỗi thứ một sheet, một dòng một bậc."""
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)

    wb = _xuat(client, h, PREFIX["cong_doan"])
    tieu_de, dong = _bang(wb["Bậc bù hao"])
    assert tieu_de == ["Mã", "Thứ tự", "Đến SL", "Giá trị", "Đơn vị"]
    assert [d[2:] for d in dong] == [[1000, 150.0, "to"], [None, 3.0, "pct"]]

    # Bậc đơn giá / Bậc theo khổ KHÔNG có ô nhập trên form (UI ép `size_tiers=[]`) ⇒ không ra file.
    assert "Bậc theo khổ" not in wb.sheetnames and "Bậc đơn giá" not in wb.sheetnames
    assert "Nhóm máy cho phép" not in wb.sheetnames, "máy đi theo tổ từ 22/10/2026 (mg `0435`)"
    assert "Vật tư công đoạn" not in wb.sheetnames, "tab Vật tư của công đoạn gỡ 12/12/2026"
    assert "Đầu việc định mức" not in wb.sheetnames, "sheet của tầng đã gỡ (mg `0320`)"

    wb = _xuat(client, h, PREFIX["may_thiet_bi"])
    # Sheet "Khoản chuẩn bị" GỠ 08/11/2026 (bỏ tốc độ máy): máy thôi khai thời gian chuẩn bị.
    # Khoá `chuan_bi_khoan` cũ vẫn nằm trong DB — nó đi theo sheet ẨN để round-trip không mất.
    assert "Khoản chuẩn bị" not in wb.sheetnames
    assert _bang(wb["Gói bảo trì"])[1][0][2] == "hm-1"
    assert [d[2:] for d in _bang(wb["Hạng mục bảo trì"])[1]] == [
        ["hm-1", "hm-1-1", "Lô nước"], ["hm-1", "hm-1-2", "Ru lô mực"]]
    # Khoá JSON không diễn giải được: giữ ở sheet ẨN để round-trip không đánh rơi, nhưng KHÔNG
    # bày ra cho người khai sửa tay.
    assert SHEET_GIU in wb.sheetnames and wb[SHEET_GIU].sheet_state == "hidden"
    assert "khoa_la_khong_hieu" in _bang(wb[SHEET_GIU])[1][0][1]
    assert "chuan_bi_khoan" in _bang(wb[SHEET_GIU])[1][0][1]


# ======================================================================================
# 2 · ROUND-TRIP — xuất rồi nhập lại mà không sửa gì ⇒ KHÔNG có gì đổi
# ======================================================================================


def test_round_trip_cac_man_khong_doi_va_khong_de_nhat_ky(client, seed_credentials):
    """Xuất → xem trước → chốt, không sửa một ô nào ⇒ mọi dòng `khong_doi`, nhật ký đứng yên.

    Test này canh CẢ HAI chiều cùng lúc: xuất sai kiểu (số ra chuỗi, ngày ra số Excel) hay nhập
    sai kiểu đều lộ ra ngay dưới dạng một `cap_nhat` bất ngờ, khỏi cần assert từng ô.
    """
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)

    for loai in SPECS:
        prefix = PREFIX[loai]
        noi_dung = _bytes(_xuat(client, h, prefix))

        xem = _nhap(client, h, prefix, noi_dung).json()
        assert xem["hop_le"], f"{loai}: {xem['loi']}"
        assert xem["da_ghi"] is False, f"{loai}: xem trước KHÔNG được ghi"
        assert (xem["tao_moi"], xem["cap_nhat"]) == (0, 0), f"{loai}: {xem}"
        assert xem["khong_doi"] == xem["tong_dong"] > 0, f"{loai}: {xem}"

        truoc = _dem_nhat_ky()
        chot = _nhap(client, h, prefix, noi_dung, mode="commit").json()
        assert chot["hop_le"] and chot["da_ghi"], f"{loai}: {chot}"
        assert (chot["tao_moi"], chot["cap_nhat"]) == (0, 0), f"{loai}: {chot}"
        assert _dem_nhat_ky() == truoc, f"{loai}: dòng không đổi vẫn đẻ nhật ký"


# ======================================================================================
# 3 · SỬA — công thức, bậc tính, thứ tự, dữ liệu con, ô trống, thiếu cột/sheet
# ======================================================================================


def test_sua_cong_thuc_o_sheet_chinh(client, seed_credentials):
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix, ten = PREFIX["giay"], SPECS["giay"].tieu_de[:31]

    wb = _xuat(client, h, prefix)
    tieu_de = _bang(wb[ten])[0]
    i_ma, i_ct = tieu_de.index("Mã"), tieu_de.index("Công thức giá")
    for hang in wb[ten].iter_rows(min_row=2):
        if hang[i_ma].value == MA["giay"]:
            hang[i_ct].value = "dinh_luong * don_gia_giay * 1.1"

    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and (kq["tao_moi"], kq["cap_nhat"]) == (0, 1), kq
    r = client.get(f"{prefix}/{nen['giay']['id']}", headers=h).json()
    assert r["cong_thuc_gia"] == "dinh_luong * don_gia_giay * 1.1"


def test_giay_o_don_gia_trong_la_0_khong_vo_500(client, seed_credentials):
    """`giay_nguyen.don_gia` NOT NULL: ô Đơn giá trống ở dòng MỚI ghi 0 (trước 28/10/2026 nó đi thẳng
    None xuống DB và nổ 500); ở dòng CŨ thì giữ nguyên giá đang lưu (ô trống = giữ nguyên, 05/12/2026)."""
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix, ten = PREFIX["giay"], SPECS["giay"].tieu_de[:31]

    wb = _xuat(client, h, prefix)
    ws = wb[ten]
    tieu_de = _bang(ws)[0]
    i_ma, i_gia = tieu_de.index("Mã"), tieu_de.index("Đơn giá")
    for hang in ws.iter_rows(min_row=2):
        if hang[i_ma].value == MA["giay"]:
            hang[i_gia].value = None
    moi = [None] * len(tieu_de)
    moi[i_ma], moi[tieu_de.index("Tên")] = "GI-MOI", "Giấy mới chưa có giá"
    moi[tieu_de.index("Định lượng (gsm)")] = 300
    ws.append(moi)

    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and (kq["tao_moi"], kq["cap_nhat"]) == (1, 0), kq
    assert client.get(f"{prefix}/{nen['giay']['id']}", headers=h).json()["don_gia"] == 28000
    tim = client.get(prefix, params={"q": "GI-MOI"}, headers=h).json()
    assert [r["don_gia"] for r in tim["items"] if r["ma"] == "GI-MOI"] == [0]


def test_sua_bac_bu_hao_va_xoa_mot_bac(client, seed_credentials):
    """Sheet con CÓ MẶT ⇒ thay TRỌN tập con: xoá dòng khỏi file là xoá cấu hình con đó.

    Xoá bậc HỮU HẠN chứ không xoá bậc vô hạn: bậc cuối luôn phải là vô hạn (§6 thiết kế), bỏ nó
    đi thì cổng lưu chặn — đó là ca của `test_cong_doan.py`, không phải của import.
    """
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix = PREFIX["cong_doan"]

    wb = _xuat(client, h, prefix)
    ws = wb["Bậc bù hao"]
    ws.cell(row=3, column=4).value = 4            # bậc vô hạn: 3% → 4%
    ws.delete_rows(2)                             # xoá bậc ≤ 1.000

    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq
    bac = client.get(f"{prefix}/{nen['cong_doan']['id']}", headers=h).json()["bac_bu_hao"]
    assert [(b["sl_den"], b["gia_tri"], b["don_vi"]) for b in bac] == [(None, 4.0, "pct")]


def test_thu_tu_o_sheet_con_quyet_dinh_thu_tu_luu(client, seed_credentials):
    """Cột `Thứ tự` quyết định, KHÔNG phải vị trí dòng — người ta chèn dòng mới ở cuối file.

    Soi trên "Hạng mục bảo trì" của Máy chứ không phải "Bậc bù hao": bậc bù hao bắt mốc TĂNG DẦN
    nên đảo thứ tự là bị cổng lưu chặn, không đọc ra được thứ tự đã lưu. (Trước 08/11/2026 soi
    trên sheet "Khoản chuẩn bị" — sheet đó gỡ cùng tốc độ máy.)
    """
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix = PREFIX["may_thiet_bi"]

    wb = _xuat(client, h, prefix)
    ws = wb["Hạng mục bảo trì"]
    ws.cell(row=2, column=2).value = 2
    ws.cell(row=3, column=2).value = 1

    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"], kq
    may = client.get(f"{prefix}/{nen['may_thiet_bi']['id']}", headers=h).json()
    goi = may["fields_theo_loai"]["lich_bao_tri"][0]
    assert [k["ten"] for k in goi["hang_muc"]] == ["Ru lô mực", "Lô nước"]


def test_them_dong_con_moi_cho_ma_da_co(client, seed_credentials):
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix = PREFIX["may_thiet_bi"]

    wb = _xuat(client, h, prefix)
    wb["Hạng mục bảo trì"].append([MA["may_thiet_bi"], 3, "hm-1", "hm-1-3", "Bánh răng"])
    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    may = client.get(f"{prefix}/{nen['may_thiet_bi']['id']}", headers=h).json()
    goi = may["fields_theo_loai"]["lich_bao_tri"][0]
    assert [k["ten"] for k in goi["hang_muc"]] == ["Lô nước", "Ru lô mực", "Bánh răng"]


def test_xuat_may_khong_con_cot_toc_do_va_canh_may(client, seed_credentials):
    """Bỏ tốc độ máy (08/11/2026): file Máy không còn mời khai tốc độ, đơn vị tốc độ, canh máy."""
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)

    tieu_de, _ = _chinh(client, h, "may_thiet_bi")
    for xau in ("Tốc độ", "Đơn vị tốc độ", "Thời gian canh máy"):
        assert not [t for t in tieu_de if xau in str(t)], (xau, tieu_de)
    assert "Khoản chuẩn bị" not in _xuat(client, h, PREFIX["may_thiet_bi"]).sheetnames


def test_nhap_file_may_doi_cu_con_cot_toc_do_thi_bo_qua_khong_ghi_de(client, seed_credentials):
    """File xuất trước 08/11/2026 còn cột tốc độ / canh máy và sheet "Khoản chuẩn bị": vẫn nhập
    được, các cột đó bị bỏ qua — số đang có trong DB GIỮ NGUYÊN dù file ghi số khác."""
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix = PREFIX["may_thiet_bi"]

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_META
    ws.append(["khoa", "gia_tri"])
    ws.append(["loai", "may_thiet_bi"])
    ws.append(["phien_ban", PHIEN_BAN])
    ws = wb.create_sheet(SPECS["may_thiet_bi"].tieu_de[:31])
    ws.append(["Mã", "Tên", "Loại máy", "Tốc độ (trung bình)", "Tốc độ tối thiểu",
               "Tốc độ tối đa", "Đơn vị tốc độ", "Thời gian canh máy mặc định"])
    ws.append([MA["may_thiet_bi"], "Máy thử đổi tên", "Máy in", 1, 1, 2, "kem_gio", 99])
    ws = wb.create_sheet("Khoản chuẩn bị")
    ws.append(["Mã", "Thứ tự", "Tên khoản", "Số phút"])
    ws.append([MA["may_thiet_bi"], 1, "Khoản lạ", 77])

    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    may = client.get(f"{prefix}/{nen['may_thiet_bi']['id']}", headers=h).json()
    assert may["ten"] == "Máy thử đổi tên"
    assert (float(may["toc_do"]), float(may["toc_do_min"]), float(may["toc_do_max"])) == \
        (8000, 4000, 12000)
    assert may["don_vi_toc_do"] == "to"
    assert float(may["makeready_time_default"]) == 30
    assert [k["ten"] for k in may["fields_theo_loai"]["chuan_bi_khoan"]] == ["Canh máy", "Rửa lô"]


def test_sua_goi_bao_tri_khong_lam_mat_khoa_khong_co_cot(client, seed_credentials):
    """`dung_phut` / `lan_cuoi` của gói bảo trì không có cột Excel: sửa gói qua file phải giữ chúng."""
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix = PREFIX["may_thiet_bi"]

    wb = _xuat(client, h, prefix)
    wb["Gói bảo trì"].cell(row=2, column=4).value = "Tra dầu đổi tên"      # cột "Việc"
    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    goi = client.get(f"{prefix}/{nen['may_thiet_bi']['id']}",
                     headers=h).json()["fields_theo_loai"]["lich_bao_tri"][0]
    assert goi["viec"] == "Tra dầu đổi tên" and goi["dung_phut"] == 60


def test_o_trong_va_cot_vang_mat_deu_giu_nguyen(client, seed_credentials):
    """Ô trống (cột có mặt) và cột vắng mặt đều giữ nguyên giá trị đang lưu."""
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix, ten = PREFIX["kho_hang"], SPECS["kho_hang"].tieu_de[:31]

    # (a) cột "Ghi chú" CÓ mặt, ô để trống ⇒ GIỮ NGUYÊN (05/12/2026), không còn là xoá trắng.
    ghi_chu_cu = client.get(f"{prefix}/{nen['kho_hang']['id']}", headers=h).json()["ghi_chu"]
    wb = _xuat(client, h, prefix)
    tieu_de = _bang(wb[ten])[0]
    for hang in wb[ten].iter_rows(min_row=2):
        if hang[tieu_de.index("Mã")].value == MA["kho_hang"]:
            hang[tieu_de.index("Ghi chú")].value = None
    assert _nhap(client, h, prefix, _bytes(wb), mode="commit").json()["cap_nhat"] == 0
    r = client.get(f"{prefix}/{nen['kho_hang']['id']}", headers=h).json()
    assert r["ghi_chu"] == ghi_chu_cu and r["vi_tri"] == "Dãy A"

    # (b) file CHỈ có "Mã" + "Tên" ⇒ mọi cột khác giữ nguyên, không bị hiểu là xoá trắng.
    noi_dung = _wb_tu(["Mã", "Tên"], [[MA["kho_hang"], "Kho đổi tên"]],
                      ten_sheet=ten, loai="kho_hang")
    kq = _nhap(client, h, prefix, noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq
    r = client.get(f"{prefix}/{nen['kho_hang']['id']}", headers=h).json()
    assert r["ten"] == "Kho đổi tên" and r["vi_tri"] == "Dãy A"


def test_o_trang_thai_trong_khong_ngung_dung_ma_da_co(client, seed_credentials):
    """File chép dữ liệu vào mẫu, cột Trạng thái để trống: nhập đè lên mã đã có KHÔNG được ngưng dùng
    (05/12/2026: trước đây ô trống đọc là "Không" nên cả danh mục giấy thành ngưng dùng)."""
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix, ten = PREFIX["giay"], SPECS["giay"].tieu_de[:31]
    wb = _xuat(client, h, prefix)
    tieu_de = _bang(wb[ten])[0]
    for hang in wb[ten].iter_rows(min_row=2):
        if hang[tieu_de.index("Mã")].value == MA["giay"]:
            hang[tieu_de.index("Trạng thái")].value = None
            hang[tieu_de.index("Ghi chú")].value = None
    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 0, kq
    r = client.get(f"{prefix}/{nen['giay']['id']}", headers=h).json()
    assert r["active"] is True and r["ghi_chu"] == "gc"


def test_thieu_sheet_con_thi_giu_nguyen_du_lieu_con(client, seed_credentials):
    """File không có sheet con ⇒ dữ liệu con Ở NGUYÊN.

    Bẫy thật: `CongDoanRepository._sau_gan` thay TRỌN bảng định mức mỗi lần ghi, kể cả khi khoá
    vắng mặt — không gán lại thì nhập một file thiếu sheet cũng xoá sạch định mức mọi công đoạn.
    """
    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    prefix, ten = PREFIX["cong_doan"], SPECS["cong_doan"].tieu_de[:31]

    noi_dung = _wb_tu(["Mã", "Tên"], [[MA["cong_doan"], "Công đoạn đổi tên"]],
                      ten_sheet=ten, loai="cong_doan")
    kq = _nhap(client, h, prefix, noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    cd = client.get(f"{prefix}/{nen['cong_doan']['id']}", headers=h).json()
    assert cd["ten"] == "Công đoạn đổi tên"
    assert [v["vat_tu_id"] for v in cd["vat_tus"]] == [nen["vat_tu"]["id"]], \
        "thiếu sheet con KHÔNG được xoá vật tư định mức"
    assert len(cd["size_tiers"]) == 2 and cd["nhom_may_cho_phep"] == ["Bế"]


def test_tao_moi_va_cap_nhat_cung_mot_file(client, seed_credentials):
    """UPSERT theo mã; dòng KHÔNG có trong file thì giữ nguyên, không bị coi là đã xoá."""
    h = _login(client, **seed_credentials)
    _tao(client, h, "kho_hang", {"ma": "KHO-CU", "ten": "Kho cũ"})
    _tao(client, h, "kho_hang", {"ma": "KHO-YEN", "ten": "Kho không đụng tới"})

    noi_dung = _wb_tu(["Mã", "Tên", "Vị trí"],
                      [["KHO-CU", "Kho cũ đổi tên", "B2"], ["KHO-MOI", "Kho mới", "C3"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    kq = _nhap(client, h, "/api/kho", noi_dung, mode="commit").json()
    assert (kq["tao_moi"], kq["cap_nhat"], kq["khong_doi"]) == (1, 1, 0), kq

    dong = {d["ma"]: d for d in client.get("/api/kho", headers=h).json()["items"]}
    assert dong["KHO-CU"]["ten"] == "Kho cũ đổi tên"
    assert dong["KHO-MOI"]["vi_tri"] == "C3"
    assert dong["KHO-YEN"]["ten"] == "Kho không đụng tới"


def test_cong_doan_chua_gan_to_xuat_roi_nhap_lai_khong_bi_dem_la_cap_nhat(client, seed_credentials):
    """Ô "Mã tổ phụ trách" trống đọc ra None còn DB lưu `[]` — trước đây khác nhau nên công đoạn
    chưa gán tổ nào luôn bị đếm "cập nhật" sau khi xuất rồi nhập lại y nguyên."""
    h = _login(client, **seed_credentials)
    _tao(client, h, "cong_doan", {"ma": "CD-KHONG-TO", "ten": "Không tổ", "nhom": "prepress",
                                  "che_do_tinh": "theo_san_luong", "pricing_basis": "per_other"})
    prefix = PREFIX["cong_doan"]
    xem = _nhap(client, h, prefix, _bytes(_xuat(client, h, prefix))).json()
    assert xem["hop_le"], xem
    assert (xem["tao_moi"], xem["cap_nhat"]) == (0, 0), xem


def test_dong_moi_thieu_o_bat_buoc_bao_theo_ten_cot_khong_phai_ten_truong(client, seed_credentials):
    h = _login(client, **seed_credentials)
    # Giấy hết bắt buộc định lượng (mg 0475, 12/11/2026) nên không còn trong danh sách này.
    for loai, cot in (("cong_doan", "Nhóm"), ("may_thiet_bi", "Loại máy")):
        noi_dung = _wb_tu(["Mã", "Tên"], [["ZZ-MOI", "Dòng mới"]],
                          ten_sheet=SPECS[loai].tieu_de[:31], loai=loai)
        kq = _nhap(client, h, PREFIX[loai], noi_dung).json()
        assert not kq["hop_le"], (loai, kq)
        loi = kq["loi"][0]
        assert (loi["dong"], loi["cot"]) == (2, cot), (loai, loi)
        assert f'"{cot}"' in loi["ly_do"] and "Thiếu" in loi["ly_do"], (loai, loi)


def test_thanh_pham_MA_MOI_trong_file_bao_loi_dung_dong(client, seed_credentials):
    """Hết khai tay thành phẩm (18/09/2026) thì Excel cũng không đẻ được dòng: mã chưa có báo lỗi
    ĐÚNG dòng đó, mã đã có vẫn sửa được — nhưng cả file không ghi vì một file là một giao dịch."""
    h = _login(client, **seed_credentials)
    _tao_thanh_pham(client, h, ma="TP-CU", ten="Thành phẩm cũ")

    noi_dung = _wb_tu(["Mã", "Tên"],
                      [["TP-CU", "Thành phẩm cũ đổi tên"], ["TP-MOI", "Thành phẩm mới"]],
                      ten_sheet=SPECS["thanh_pham"].tieu_de[:31], loai="thanh_pham")
    kq = _nhap(client, h, PREFIX["thanh_pham"], noi_dung).json()
    assert not kq["hop_le"] and (kq["tao_moi"], kq["cap_nhat"]) == (0, 1), kq
    assert [x["dong"] for x in kq["loi"]] == [3], kq["loi"]
    assert "chốt đơn" in kq["loi"][0]["ly_do"]


def test_dat_trang_thai_false_de_ngung_dung(client, seed_credentials):
    """Muốn NGỪNG một dòng thì đặt `Trạng thái=FALSE` rồi nhập lại."""
    h = _login(client, **seed_credentials)
    o = _tao(client, h, "kho_hang", {"ma": "KHO-TAT", "ten": "Kho sắp tắt"})
    noi_dung = _wb_tu(["Mã", "Tên", "Trạng thái"], [["KHO-TAT", "Kho sắp tắt", False]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")

    kq = _nhap(client, h, "/api/kho", noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq
    assert client.get(f"/api/kho/{o['id']}", headers=h).json()["active"] is False


def test_xuat_ghi_nhan_viet_nhap_nhan_ca_ma(client, seed_credentials):
    """Enum ra file bằng NHÃN Việt (Có/Không, Khuôn bế); nhập nhận cả nhãn lẫn mã gốc."""
    h = _login(client, **seed_credentials)
    _tao(client, h, "khuon_be", {"ma": "KB-NV1", "ten": "Dao một", "loai": "khuon_be"})
    tieu_de, dong = _chinh(client, h, "khuon_be")
    d = _dong_theo_ma(tieu_de, dong, "KB-NV1")
    assert d[tieu_de.index("Loại khuôn")] == "Khuôn bế đứt"
    assert "Tình trạng" not in tieu_de and "Số kệ" not in tieu_de
    assert d[tieu_de.index("Trạng thái")] == "Có"

    # nhập lại: nhãn Việt, mã gốc và "Không" đều hiểu
    ws = SPECS["khuon_be"].tieu_de[:31]
    noi_dung = _wb_tu(["Mã", "Tên", "Loại dao", "Trạng thái"],
                      [["KB-NV1", "Dao một", "khuon_be", "Không"]],
                      ten_sheet=ws, loai="khuon_be")
    kq = _nhap(client, h, PREFIX["khuon_be"], noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq
    tieu_de, dong = _chinh(client, h, "khuon_be")
    # dòng đã ngừng vẫn xuất (Trạng thái = Không)
    d = _dong_theo_ma(tieu_de, dong, "KB-NV1")
    assert (d[tieu_de.index("Loại khuôn")], d[tieu_de.index("Trạng thái")]) == ("Khuôn bế đứt", "Không")

    xau = _wb_tu(["Mã", "Tên", "Loại dao"], [["KB-NV1", "Dao một", "dao lạ"]],
                 ten_sheet=ws, loai="khuon_be")
    kq = _nhap(client, h, PREFIX["khuon_be"], xau).json()
    assert not kq["hop_le"] and "Khuôn bế" in kq["loi"][0]["ly_do"], kq


def test_trang_thai_chu_la_bi_chan_khong_doan(client, seed_credentials):
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(["Mã", "Tên", "Trạng thái"], [["KHO-LA", "Kho", "có thể"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    kq = _nhap(client, h, "/api/kho", noi_dung).json()
    assert not kq["hop_le"] and "Có hoặc Không" in kq["loi"][0]["ly_do"], kq


# ======================================================================================
# 4 · CHẶN — sai màn, sai phiên bản, trùng mã, sai kiểu, công thức quẩn, tham chiếu ma
# ======================================================================================


def test_file_cua_man_khac_bi_tu_choi_422(client, seed_credentials):
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(["Mã", "Tên"], [["KHO-X", "Kho"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    r = _nhap(client, h, PREFIX["cong_doan"], noi_dung)
    assert r.status_code == 422, r.text
    assert "kho_hang" in r.json()["detail"]


def test_file_phien_ban_moi_hon_bi_tu_choi_422(client, seed_credentials):
    """File của một bản sau: cột có thể đã đổi nghĩa. Đọc bừa thì lỗi không lộ ra ở đây — nó lộ
    ra ở bảng giá sai mấy tuần sau."""
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(["Mã", "Tên"], [["KHO-X", "Kho"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang",
                      phien_ban=str(int(PHIEN_BAN) + 1))
    assert _nhap(client, h, "/api/kho", noi_dung).status_code == 422


def test_file_khong_doc_duoc_tra_422(client, seed_credentials):
    h = _login(client, **seed_credentials)
    assert _nhap(client, h, "/api/kho", b"khong-phai-xlsx").status_code == 422


def test_thieu_cot_ma_tra_422(client, seed_credentials):
    """Không có cột `Mã` thì không biết cập nhật dòng nào — từ chối cả file, đừng đoán."""
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(["Tên"], [["Kho gì đó"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    assert _nhap(client, h, "/api/kho", noi_dung).status_code == 422


def test_trung_ma_trong_cung_file(client, seed_credentials):
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(["Mã", "Tên"], [["KHO-A", "Kho A"], ["KHO-A", "Kho A lần hai"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    kq = _nhap(client, h, "/api/kho", noi_dung, mode="commit").json()
    assert kq["hop_le"] is False and kq["da_ghi"] is False
    assert (kq["loi"][0]["dong"], kq["loi"][0]["cot"]) == (3, "Mã")
    assert client.get("/api/kho", params={"q": "KHO-A"}, headers=h).json()["total"] == 0


def test_sai_kieu_bao_dung_cot_va_dong(client, seed_credentials):
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    noi_dung = _wb_tu(["Mã", "Tên", "Định lượng (gsm)"],
                      [[MA["giay"], "Giấy thử", "không-phải-số"]],
                      ten_sheet=SPECS["giay"].tieu_de[:31], loai="giay")
    kq = _nhap(client, h, PREFIX["giay"], noi_dung).json()
    assert kq["hop_le"] is False
    assert (kq["loi"][0]["dong"], kq["loi"][0]["cot"]) == (2, "Định lượng (gsm)")


def test_tham_chieu_khong_ton_tai(client, seed_credentials):
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    noi_dung = _wb_tu(["Mã", "Tên", "Mã khách hàng"],
                      [[MA["khuon_be"], "Khuôn thử", "KHONG-CO-MA-NAY"]],
                      ten_sheet=SPECS["khuon_be"].tieu_de[:31], loai="khuon_be")
    kq = _nhap(client, h, PREFIX["khuon_be"], noi_dung).json()
    assert kq["hop_le"] is False
    assert "KHONG-CO-MA-NAY" in kq["loi"][0]["ly_do"]
    # Câu lỗi phải chỉ luôn MÀN phải khai trước — thứ tự nhập giữa các màn là ràng buộc thật,
    # người nhập không có cách nào đoán ra từ chữ "không tìm thấy".
    assert "Khách hàng" in kq["loi"][0]["ly_do"]


def test_cap_quy_doi_tro_toi_don_vi_nam_DUOI_trong_cung_file(client, seed_credentials):
    """Cặp quy đổi tra mã ở NGAY TRONG danh mục này — đích nằm dưới nguồn vẫn phải chạy.

    Đây là lý do bộ file xuất ra không tự nhập lại được vào DB trắng trước 30/08/2026: `ram → to`
    mà `to` ở dòng 20 còn `ram` ở dòng 19. Cả file là MỘT giao dịch nên nhập hai lượt cũng vô ích.
    """
    h = _login(client, **seed_credentials)
    prefix = PREFIX["don_vi_do"]

    wb = _xuat(client, h, prefix)
    ws = wb[SPECS["don_vi_do"].tieu_de[:31]]
    tieu_de = [c.value for c in ws[1]]

    def _dong(ma: str, ten: str) -> list:
        o = dict.fromkeys(tieu_de)
        o.update({"Mã": ma, "Tên": ten, "Loại đo": "thanh_pham", "Trạng thái": True})
        return [o[t] for t in tieu_de]

    ws.append(_dong("zz-nguon", "Đơn vị nguồn"))     # nguồn TRƯỚC
    ws.append(_dong("zz-dich", "Đơn vị đích"))       # đích SAU
    wb["Các cặp quy đổi"].append(["zz-nguon", "zz-dich", 12, None])

    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"], kq["loi"]
    assert kq["tao_moi"] == 2, kq

    dong = _chinh(client, h, "don_vi_do")[1]
    assert "zz-dich" in [d[0] for d in dong]
    cap = _bang(_xuat(client, h, prefix)["Các cặp quy đổi"])[1]
    assert ["zz-nguon", "zz-dich", 12.0, None] in cap


def test_cong_thuc_khong_hop_le_bi_service_chan(client, seed_credentials):
    """Công thức giá viết dở (thừa dấu nhân cuối) ⇒ `CongDoanService._kiem_o` chặn.

    Vì lỗi nghiệp vụ đi cùng đường với lỗi ô nên nó thành một DÒNG LỖI đọc được chứ không phải
    500. Trước 18/09/2026 bài này dựng trên "Công thức sản lượng" quẩn `sl_ra` (E-CD-VONG-TRON) —
    ô ấy gỡ cùng mg `0324`.
    """
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    noi_dung = _wb_tu(
        ["Mã", "Tên", "Công thức giá"],
        [[MA["cong_doan"], "Công đoạn thử", "to_dau_vao *"]],
        ten_sheet=SPECS["cong_doan"].tieu_de[:31], loai="cong_doan")
    kq = _nhap(client, h, PREFIX["cong_doan"], noi_dung, mode="commit").json()
    assert kq["hop_le"] is False and kq["da_ghi"] is False
    assert "Công thức tính giá" in kq["loi"][0]["ly_do"], kq


def test_loi_o_dong_cuoi_van_rollback_toan_bo_file(client, seed_credentials):
    """Cả file là MỘT giao dịch — hai dòng đầu hợp lệ vẫn KHÔNG được ghi khi dòng cuối hỏng.

    Nhập nửa vời một bảng cấu hình là để lại một trạng thái chưa ai duyệt, mà không ai biết nó
    đã dừng ở dòng nào.
    """
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(
        ["Mã", "Tên", "Loại dao"],
        [["KB-A", "Khuôn A", "khuon_be"],
         ["KB-B", "Khuôn B", "khuon_be"],
         ["KB-C", "Khuôn C", "loai-khong-ton-tai"]],
        ten_sheet=SPECS["khuon_be"].tieu_de[:31], loai="khuon_be")

    kq = _nhap(client, h, PREFIX["khuon_be"], noi_dung, mode="commit").json()
    assert kq["hop_le"] is False and kq["da_ghi"] is False
    assert (kq["tong_dong"], kq["tao_moi"]) == (3, 2), kq   # đếm được, nhưng KHÔNG ghi
    assert client.get(PREFIX["khuon_be"], headers=h).json()["total"] == 0


def test_xem_truoc_khong_bao_gio_ghi(client, seed_credentials):
    h = _login(client, **seed_credentials)
    noi_dung = _wb_tu(["Mã", "Tên"], [["KHO-XT", "Kho xem trước"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")

    # DB nào cũng có sẵn Kho thành phẩm (mg 0398) ⇒ mốc đếm là 1.
    kq = _nhap(client, h, "/api/kho", noi_dung).json()
    assert kq["hop_le"] and kq["tao_moi"] == 1 and kq["da_ghi"] is False
    assert client.get("/api/kho", headers=h).json()["total"] == 1

    kq = _nhap(client, h, "/api/kho", noi_dung, mode="commit").json()
    assert kq["da_ghi"] and kq["tao_moi"] == 1
    assert client.get("/api/kho", headers=h).json()["total"] == 2


# ======================================================================================
# 5 · QUYỀN
# ======================================================================================


def _tai_khoan(username: str, **quyen) -> dict[str, str]:
    """Tài khoản mang MỘT vai chỉ có đúng các ô quyền được liệt kê trên `dm_kho_hang`."""
    db = SessionLocal()
    try:
        users, depts, roles = UserRepository(db), DepartmentRepository(db), RoleRepository(db)
        to = depts.get_by_name(TO_TEST)
        vai = roles.get_by_name_and_department(f"vai-{username}", to.id) \
            or roles.create(name=f"vai-{username}", department_id=to.id)
        roles.set_permission(role_id=vai.id, module_key="dm_kho_hang", scope=SCOPE_ALL, **quyen)
        u = users.get_by_username(username) or users.create(
            username=username, name=username, password_hash=hash_password("x"))
        users.set_assignment(u, department_id=to.id, role_id=vai.id, is_active=True)
        return {"Authorization": f"Bearer {create_access_token(str(u.id))}"}
    finally:
        db.close()


def test_quyen_doc_xuat_duoc_nhung_khong_nhap_duoc(client, seed_credentials):
    """XUẤT gác bằng quyền ĐỌC; NHẬP đòi CẢ `create` LẪN `update`.

    Không phải "một trong hai": tới lúc gác thì chưa ai biết file mang dòng mới hay dòng cũ —
    biết được thì đã đọc xong file rồi.
    """
    _login(client, **seed_credentials)          # seeder RBAC chạy khi app khởi động
    hd = _tai_khoan("dm-chi-doc", can_read=True)
    assert client.get("/api/kho/mau-excel", headers=hd).status_code == 200

    noi_dung = _wb_tu(["Mã", "Tên"], [["KHO-Q", "Kho quyền"]],
                      ten_sheet=SPECS["kho_hang"].tieu_de[:31], loai="kho_hang")
    assert _nhap(client, hd, "/api/kho", noi_dung).status_code == 403

    hc = _tai_khoan("dm-chi-tao", can_read=True, can_create=True)
    assert _nhap(client, hc, "/api/kho", noi_dung).status_code == 403

    hu = _tai_khoan("dm-chi-sua", can_read=True, can_update=True)
    assert _nhap(client, hu, "/api/kho", noi_dung).status_code == 403

    hdu = _tai_khoan("dm-du-quyen", can_read=True, can_create=True, can_update=True)
    r = _nhap(client, hdu, "/api/kho", noi_dung, mode="commit")
    assert r.status_code == 200, r.text
    assert r.json()["da_ghi"] is True


# ======================================================================================
# 6 · TƯƠNG THÍCH — file Excel đời cũ của 5 màn từng bật Excel
# ======================================================================================


def test_nhan_file_doi_cu_khong_co_meta_va_ten_cot_cu(client, seed_credentials):
    """File cũ: không `_meta`, sheet tên `cong_doan`, cột "Tổ phụ trách" ghi TÊN tổ, nhóm máy nằm
    trong MỘT ô ngăn bằng dấu phẩy.

    Người dùng còn giữ những file này trên máy. Từ chối chúng là bắt họ khai lại từ đầu chỉ vì hệ
    đổi định dạng.
    """
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    ten_to = _to()[2]

    noi_dung = _wb_tu(["Mã", "Tên", "Nhóm", "Tổ phụ trách", "Nhóm máy cho phép"],
                      [[MA["cong_doan"], "Công đoạn đời cũ", "Gia công sau in",
                        ten_to, "Bế, Máy in"]],
                      ten_sheet="cong_doan")
    kq = _nhap(client, h, PREFIX["cong_doan"], noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    cd = client.get(PREFIX["cong_doan"], params={"q": MA["cong_doan"]},
                    headers=h).json()["items"][0]
    assert cd["ten"] == "Công đoạn đời cũ"
    assert cd["nhom"] == "finishing", "nhãn tiếng Việt của dropdown phải dịch được về mã"
    # Cột "Nhóm máy cho phép" đời cũ nay bị bỏ qua (máy đi theo tổ, mg `0435`) — file vẫn nhận.
    assert cd["nhom_may_cho_phep"] != ["Bế", "Máy in"]


def test_nhan_file_doi_cu_cua_may_voi_cot_json_tho(client, seed_credentials):
    """Cột "Field theo loại (JSON)" đời cũ vẫn đọc được, dù nay đã tách thành ba sheet dễ đọc."""
    h = _login(client, **seed_credentials)
    _dung_nen(client, h)
    noi_dung = _wb_tu(
        ["Mã", "Tên", "Loại máy", "Field theo loại (JSON)"],
        [[MA["may_thiet_bi"], "Máy thử", "Máy in",
          '{"chuan_bi_khoan": [{"ten": "Canh máy", "phut": 25}]}']],
        ten_sheet="may_thiet_bi")
    kq = _nhap(client, h, PREFIX["may_thiet_bi"], noi_dung, mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    may = client.get(PREFIX["may_thiet_bi"], params={"q": MA["may_thiet_bi"]},
                     headers=h).json()["items"][0]
    assert may["fields_theo_loai"]["chuan_bi_khoan"] == [{"ten": "Canh máy", "phut": 25}]


# ======================================================================================
# 7 · GUARD — thêm cột cấu hình mà quên khai Excel thì test này ĐỎ
# ======================================================================================


def test_guard_moi_truong_ghi_duoc_deu_di_qua_excel_hoac_duoc_loai_tru():
    """Mọi field `repo.fields` phải có mặt ở Excel, hoặc nằm trong `loai_tru` kèm lý do.

    Đây là cái chốt của cả tính năng: thêm một ô công thức mới ở màn nào đó rồi quên khai spec thì
    nó lặng lẽ rơi khỏi file xuất — người dùng sửa file, nhập lại, và ô đó bị hiểu là "giữ nguyên"
    mãi mãi, không ai thấy gì sai.
    """
    for loai, spec in SPECS.items():
        assert spec.repo_cls is not None, f"{loai}: spec chưa khai `repo_cls` cho guard test"
        cua_cot = {c.field for c in spec.cot if not c.chi_doc}
        cua_sheet = {s.trong_json[0] if s.trong_json else s.field
                     for s in spec.sheets_con if s.field or s.trong_json}
        thieu = set(spec.repo_cls.fields) - cua_cot - cua_sheet - spec.loai_tru
        assert not thieu, (
            f"{loai}: field {sorted(thieu)} ghi được ở repo nhưng KHÔNG có trong Excel. "
            f"Khai cột/sheet ở `catalog_excel_specs.py`, hoặc thêm vào `loai_tru` kèm lý do.")


def test_guard_khong_khai_thua_field_khong_ai_ghi_duoc():
    """Chiều ngược: cột Excel trỏ vào field repo KHÔNG cho ghi thì nhập vào là rơi im lặng."""
    ngoai_le = {"ma"}          # `ma` do nền danh mục quản, không nằm trong `repo.fields`
    for loai, spec in SPECS.items():
        thua = {c.field for c in spec.cot if not c.chi_doc} - set(spec.repo_cls.fields) - ngoai_le
        assert not thua, f"{loai}: cột Excel {sorted(thua)} trỏ vào field repo không cho ghi"


def test_excel_cong_doan_may_chi_con_cach_tinh_gia():
    """Sheet con của công đoạn chở công thức GIÁ theo máy (sheet vật tư gỡ 12/12/2026).

    "Công thức giờ chạy" GỠ 08/11/2026 (bỏ tốc độ máy): máy thôi đo giờ chạy theo công thức.
    """
    from app.services.catalog_excel_specs import SPECS

    con = {s.field: [c.field for c in s.cot] for s in SPECS["cong_doan"].sheets_con}
    assert "dau_viec_dinh_muc" not in con, "tầng đầu việc định mức đã gỡ (mg `0320`)"
    assert "vat_tus" not in con, "tab Vật tư của công đoạn gỡ 12/12/2026"
    assert "cong_thuc_gia" in con["may_lam_duoc"]
    assert "cong_thuc_gio" not in con["may_lam_duoc"]
    nhan = [c.nhan for s in SPECS["cong_doan"].sheets_con for c in s.cot]
    assert "Công thức giờ chạy" not in nhan


def test_nhap_sheet_may_cua_cong_doan_giu_nguyen_cong_thuc_gio_trong_db(client, seed_credentials):
    """Sheet "Máy của công đoạn" không còn cột giờ chạy, nhưng nhập file KHÔNG được xoá trắng
    `cong_doan_may.cong_thuc_gio` đang có — cột DB còn đó, chỉ thôi bày ra."""
    from app.models.cong_doan import CongDoanMay

    h = _login(client, **seed_credentials)
    nen = _dung_nen(client, h)
    to_id = _to()[0]
    may = _tao(client, h, "may_thiet_bi", {"ma": "MAY-TO1", "ten": "Máy của tổ",
                                           "loai_may": "Máy in", "to_ids": [to_id]})
    db = SessionLocal()
    try:
        dong = db.execute(select(CongDoanMay).where(
            CongDoanMay.cong_doan_id == nen["cong_doan"]["id"],
            CongDoanMay.may_id == may["id"])).scalar_one()
        dong.cong_thuc_gio = "sl_vao * 2"
        db.commit()
    finally:
        db.close()

    prefix, ten = PREFIX["cong_doan"], SPECS["cong_doan"].tieu_de[:31]
    wb = _xuat(client, h, prefix)
    assert "Công thức giờ chạy" not in _bang(wb["Máy của công đoạn"])[0]
    tieu_de = _bang(wb[ten])[0]
    for hang in wb[ten].iter_rows(min_row=2):
        if hang[tieu_de.index("Mã")].value == MA["cong_doan"]:
            hang[tieu_de.index("Tên")].value = "Công đoạn đổi tên"
    kq = _nhap(client, h, prefix, _bytes(wb), mode="commit").json()
    assert kq["hop_le"] and kq["cap_nhat"] == 1, kq

    db = SessionLocal()
    try:
        gio = db.execute(select(CongDoanMay.cong_thuc_gio).where(
            CongDoanMay.cong_doan_id == nen["cong_doan"]["id"],
            CongDoanMay.may_id == may["id"])).scalar_one()
    finally:
        db.close()
    assert gio == "sl_vao * 2"


def test_vat_tu_dvt_chua_co_thi_tu_them_don_vi(client):
    """ĐVT chưa có trong danh mục Đơn vị & quy đổi ⇒ nhập Excel tự thêm đơn vị (mã sinh từ tên) và gắn
    vào mặt hàng; xem trước thì báo "sẽ thêm" mà không ghi gì (04/12/2026)."""
    from app.models.don_vi_do import DonViDo

    h = _login(client)
    spec = SPECS["vat_tu"]
    f = _wb_tu(["Mã", "Tên", "Đơn vị giá", "ĐVT thêm"],
               [["VT-DV1", "Nhãn dán", "chiếc", "Thùng to, chiếc"]],
               ten_sheet=spec.tieu_de[:31], loai=spec.loai)

    xem = _nhap(client, h, PREFIX["vat_tu"], f).json()
    assert xem["hop_le"] is True and xem["da_ghi"] is False, xem
    assert [c["noi_dung"] for c in xem["canh_bao"]] == [
        'ĐVT "chiếc" chưa có trong danh mục Đơn vị & quy đổi — sẽ thêm đơn vị mới mã "chiec" (1 dòng).',
        'ĐVT "Thùng to" chưa có trong danh mục Đơn vị & quy đổi — sẽ thêm đơn vị mới mã "thung_to" (1 dòng).',
    ]
    with SessionLocal() as s:
        assert s.query(DonViDo).filter(DonViDo.ma.in_(["chiec", "thung_to"])).count() == 0

    kq = _nhap(client, h, PREFIX["vat_tu"], f, "commit").json()
    assert (kq["hop_le"], kq["tao_moi"]) == (True, 1), kq
    with SessionLocal() as s:
        dv = {d.ma: d.ten for d in s.query(DonViDo).filter(DonViDo.ma.in_(["chiec", "thung_to"]))}
        assert dv == {"chiec": "chiếc", "thung_to": "Thùng to"}
        vt = s.query(VatTuInAn).filter_by(ma="VT-DV1").one()
        assert (vt.don_vi_gia, vt.don_vi_them) == ("chiec", ["thung_to"])

    lai = _nhap(client, h, PREFIX["vat_tu"], f, "commit").json()
    assert lai["canh_bao"] == [] and lai["hop_le"] is True, lai


def test_khuon_excel_kich_thuoc_phu_trach_va_file_cu(client):
    """Xuất có Dài, Rộng, Phụ trách (tên đăng nhập). File cũ ghi tiêu đề "Loại dao" với chữ
    "Khuôn bế" vẫn đọc được. Phụ trách không có thật thì báo đúng dòng."""
    h = _login(client)
    _tao(client, h, "khuon_be", {"ma": "KB-KT1", "ten": "Ép một", "loai": "khuon_ep",
                                 "dai_cm": 5.1, "rong_cm": 9.3})
    ws = SPECS["khuon_be"].tieu_de[:31]
    cu = _wb_tu(["Mã", "Tên", "Loại dao"], [["KB-KT1", "Ép một", "Khuôn bế"]],
                ten_sheet=ws, loai="khuon_be")
    assert _nhap(client, h, PREFIX["khuon_be"], cu, mode="commit").json()["da_ghi"]
    tieu_de, dong = _chinh(client, h, "khuon_be")
    d = _dong_theo_ma(tieu_de, dong, "KB-KT1")
    assert d[tieu_de.index("Loại khuôn")] == "Khuôn bế đứt"
    assert (d[tieu_de.index("Dài (cm)")], d[tieu_de.index("Rộng (cm)")]) == (5.1, 9.3)

    moi = _wb_tu(["Mã", "Tên", "Loại khuôn", "Dài (cm)", "Rộng (cm)", "Phụ trách"],
                 [["KB-KT1", "Ép một", "FIM", 7.2, 11.9, "admin"]], ten_sheet=ws, loai="khuon_be")
    assert _nhap(client, h, PREFIX["khuon_be"], moi, mode="commit").json()["da_ghi"]
    sau = client.get("/api/khuon-be?q=KB-KT1", headers=h).json()["items"][0]
    assert (sau["loai"], sau["dai_cm"], sau["rong_cm"]) == ("fim", 7.2, 11.9)
    assert sau["nguoi_phu_trach_id"]

    xau = _wb_tu(["Mã", "Tên", "Phụ trách"], [["KB-KT1", "Ép một", "khong.co.ai"]],
                 ten_sheet=ws, loai="khuon_be")
    kq = _nhap(client, h, PREFIX["khuon_be"], xau).json()
    assert not kq["hop_le"] and "khong.co.ai" in str(kq)
