"""Chữ "bát" và công đoạn "Cắt giấy trước in" của bản cài bật `chu_bat` (In Hà Phương, 28/12/2026).

Cờ tắt (Sao Việt Nhật) thì y nguyên từng chữ."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.audit_registry import nhan_truong_lsx
from app.config import get_settings
from app.db_migrations import _migrate_chu_bat
from app.models.cong_doan import cong_doan_he_thong
from app.models.don_vi_do import nhan_tram
from app.phan_he import chu_con, chu_he_thong
from app.repositories.don_vi_do_repo import nhan_don_vi
from app.services.bien_cong_thuc import BIEN, hien_thi, nhan


def _dat(monkeypatch, bat: bool) -> None:
    monkeypatch.setattr(get_settings(), "phan_he_bat", "chu_bat" if bat else "")


def test_co_tat_y_nguyen(monkeypatch):
    _dat(monkeypatch, False)
    assert chu_con() == "con" and chu_con(hoa=True) == "Con"
    assert nhan_tram("con") == "Con" and nhan_tram("con", ngan=True) == "con"
    assert nhan_don_vi({"con": "con"}, "con") == "con"
    assert cong_doan_he_thong("TGI")["ten"] == "Tề giấy in"
    assert nhan("so_con") == "Số con/tờ in"
    assert nhan_truong_lsx(["so_con"]) == "con trên tờ"


def test_co_bat_doi_chu(monkeypatch):
    _dat(monkeypatch, True)
    assert chu_con() == "bát" and chu_con(hoa=True) == "Bát"
    assert nhan_tram("con") == "Bát" and nhan_tram("con", ngan=True) == "bát"
    assert nhan_don_vi({"con": "con"}, "con") == "bát"
    assert nhan_don_vi({}, "con") == "bát"
    assert cong_doan_he_thong("TGI")["ten"] == "Cắt giấy trước in"
    assert cong_doan_he_thong("TS")["ten"] == "Tề sóng"
    assert nhan("so_con") == "Số bát/tờ in"
    assert nhan_truong_lsx(["so_con"]) == "bát trên tờ"
    so_con = next(hien_thi(b) for b in BIEN if b["ma"] == "so_con")
    assert so_con["ma"] == "so_con" and so_con["don_vi"] == "bát"
    # Không đụng mã biến, "còn", tên chip trong ngoặc nhọn.
    assert chu_he_thong("so_con · còn {con} con") == "so_con · còn {con} bát"


def _dung_db():
    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE don_vi_do (id INTEGER PRIMARY KEY, ma TEXT, ten TEXT, ghi_chu TEXT)"))
        c.execute(text("CREATE TABLE cong_doan (id INTEGER PRIMARY KEY, ma TEXT, ten TEXT)"))
        for bang in ("lsx_cong_doan", "bai_ghep_cong_doan"):
            c.execute(text(f"CREATE TABLE {bang} (id INTEGER PRIMARY KEY, cong_doan_id INTEGER, ten TEXT)"))
        c.execute(text("CREATE TABLE san_xuat_cong_viec (id INTEGER PRIMARY KEY, lsx_cong_doan_id INTEGER, "
                       "bai_ghep_cong_doan_id INTEGER, ten_cong_doan TEXT)"))
        c.execute(text("INSERT INTO don_vi_do VALUES (1,'con','con','1 tờ ra nhiều con'),(2,'cai','con','x')"))
        c.execute(text("INSERT INTO cong_doan VALUES (1,'TGI','Tề giấy in'),(2,'X','Tề giấy in')"))
        c.execute(text("INSERT INTO lsx_cong_doan VALUES (1,1,'Tề giấy in'),(2,1,'Tên tự sửa'),(3,2,'Tề giấy in')"))
        c.execute(text("INSERT INTO bai_ghep_cong_doan VALUES (1,1,'Tề giấy in'),(2,2,'Tề giấy in')"))
        c.execute(text("INSERT INTO san_xuat_cong_viec VALUES (1,1,NULL,'Tề giấy in'),(2,NULL,1,'Tề giấy in'),"
                       "(3,3,NULL,'Tề giấy in'),(4,NULL,2,'Tề giấy in')"))
    return eng


def _chup(eng) -> dict:
    cau = {
        "dv": "SELECT ten, ghi_chu FROM don_vi_do ORDER BY id",
        "cd": "SELECT ten FROM cong_doan ORDER BY id",
        "lsx": "SELECT ten FROM lsx_cong_doan ORDER BY id",
        "bai": "SELECT ten FROM bai_ghep_cong_doan ORDER BY id",
        "viec": "SELECT ten_cong_doan FROM san_xuat_cong_viec ORDER BY id",
    }
    with eng.connect() as c:
        return {k: [tuple(r) if len(r) > 1 else r[0] for r in c.execute(text(q))] for k, q in cau.items()}


@pytest.mark.parametrize("bat", [False, True])
def test_migration_0553_hai_trang_thai_co_chay_hai_lan(monkeypatch, bat):
    _dat(monkeypatch, bat)
    eng = _dung_db()
    truoc = _chup(eng)
    with Session(eng) as db:
        _migrate_chu_bat(db)
        _migrate_chu_bat(db)
    sau = _chup(eng)
    if not bat:
        assert sau == truoc
        return
    moi, cu = "Cắt giấy trước in", "Tề giấy in"
    assert sau["dv"] == [("bát", "1 tờ ra nhiều bát"), ("con", "x")]
    assert sau["cd"] == [moi, cu]
    assert sau["lsx"] == [moi, "Tên tự sửa", cu]
    assert sau["bai"] == [moi, cu]
    assert sau["viec"] == [moi, moi, cu, cu]


# --- Quét mã nguồn: không chỗ nào viết cứng chữ "con" ra màn -----------------------------------------
_GOC = Path(__file__).resolve().parents[2]
_CUNG = re.compile(r"số con\b|\bcon/tờ|đ/con\b|\bcon trên tờ|\bcon / tờ", re.I)
# Câu cố định ở đầu module, đổi chữ LÚC BÀY ra bằng `chu_he_thong` / `hien_thi`; và script nạp dữ liệu mẫu.
_MIEN_TRU = {
    "audit_registry.py": {"con trên tờ"},
    "services/bien_cong_thuc.py": {"Số con/tờ in", "Số con/tờ — 1 tờ in ra mấy cái"},
    "services/ghep_bai/ghep.py": {"chưa khai Con/tờ"},
    "seed_luong_ban_sx.py": None,
    "import_danh_muc_prod.py": None,
    "db_migrations.py": None,
}


def _chuoi_python(tep: Path):
    """Mọi hằng chuỗi (kể cả phần chữ của f-string), bỏ docstring."""
    cay = ast.parse(tep.read_text(encoding="utf-8"))
    bo = set()
    for nut in ast.walk(cay):
        if isinstance(nut, ast.Expr) and isinstance(nut.value, ast.Constant):
            bo.add(id(nut.value))
    for nut in ast.walk(cay):
        if isinstance(nut, ast.Constant) and isinstance(nut.value, str) and id(nut) not in bo:
            yield nut.lineno, nut.value


def test_quet_may_chu_khong_viet_cung_chu_con():
    app = _GOC / "backend" / "app"
    loi = []
    for tep in app.rglob("*.py"):
        ten = tep.relative_to(app).as_posix()
        if ten in _MIEN_TRU and _MIEN_TRU[ten] is None:
            continue
        for dong, chuoi in _chuoi_python(tep):
            if _CUNG.search(chuoi) and chuoi not in _MIEN_TRU.get(ten, set()):
                loi.append(f"{ten}:{dong}: {chuoi[:80]}")
    assert not loi, 'Dùng chu_con() / chu_he_thong() thay chữ "con":\n' + "\n".join(loi)


def test_quet_giao_dien_khong_viet_cung_chu_con():
    src = _GOC / "frontend" / "src"
    if not src.is_dir():
        pytest.skip("không có mã giao diện cạnh backend")
    loi = []
    for tep in [*src.rglob("*.ts"), *src.rglob("*.tsx")]:
        if ".test." in tep.name:
            continue
        noi = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), tep.read_text(encoding="utf-8"), flags=re.S)
        for so, dong in enumerate(noi.split("\n"), 1):
            if _CUNG.search(re.sub(r"(^|[^:\"'])//.*$", r"\1", dong)):
                loi.append(f"{tep.relative_to(src).as_posix()}:{so}: {dong.strip()[:80]}")
    assert not loi, 'Dùng chuCon() / chuConHoa() thay chữ "con":\n' + "\n".join(loi)


@pytest.mark.parametrize("bat", [False, True])
def test_may_chu_noi_ro_co_chu_bat(client, monkeypatch, bat):
    """Giao diện chỉ hiện "bát" khi `/api/auth/permissions` trả `chu_bat` = true."""
    _dat(monkeypatch, bat)
    token = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    r = client.get("/api/auth/permissions", headers={"Authorization": f"Bearer {token}"})
    assert r.json()["chu_bat"] is bat
