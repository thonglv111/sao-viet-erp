"""Đối chiếu HAI CHIỀU ô quyền: máy chủ / giao diện hỏi ô nào ↔ màn Phòng ban bày ô nào (26/12/2026).

Chiều 1: máy chủ hỏi một ô mà ma trận không bày ⇒ ngoài admin không ai cấp được.
Chiều 2: ma trận bày một ô mà không đâu hỏi ⇒ người cấp quyền tưởng đã cấp được gì đó.
Ô đã biết là lệch nằm ở `GIU_KHONG_BAY` / `GIU_BAY` kèm lý do.

Quét cả `authz.can(...)` trong thân hàm (bằng cây cú pháp), không chỉ `require_*`."""
from __future__ import annotations

import ast
import re
from functools import lru_cache
from pathlib import Path

from app.deps import O_CHET_DA_XAC_MINH, o_quyen_co_tac_dung
from app.main import app  # noqa: F401 — nạp router cho `require_*` đăng ký ô
from app.seed import MODULES

from tests.test_o_quyen_chet_tu_sinh import _giao_dien_hoi, _sidebar_hoi

GOC = Path(__file__).resolve().parents[2]
BE = GOC / "backend" / "app"
TSX = (GOC / "frontend" / "src" / "components" / "PermissionMatrix.tsx").read_text(encoding="utf-8")
GHI = ("create", "update", "delete")


def _than_ham_hoi() -> set[tuple[str, str]]:
    """Mọi `x.can(user, MÀN, VIỆC)` mà MÀN và VIỆC là chuỗi hoặc hằng khai ở đầu tệp."""
    cay = [ast.parse(p.read_text(encoding="utf-8")) for p in BE.rglob("*.py")]
    def hang_cua(t) -> dict[str, str]:
        ra = {}
        for n in t.body:
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                ra.update({tg.id: n.value.value for tg in n.targets if isinstance(tg, ast.Name)})
        return ra
    chung: dict[str, set[str]] = {}
    for t in cay:
        for k, v in hang_cua(t).items():
            chung.setdefault(k, set()).add(v)
    hoi: set[tuple[str, str]] = set()
    for t in cay:
        rieng = hang_cua(t)
        def gia_tri(a):
            if isinstance(a, ast.Constant):
                return {a.value}
            if isinstance(a, ast.Name):
                if a.id in rieng:
                    return {rieng[a.id]}
                # Hằng nhập từ tệp khác: chỉ nhận khi cả mã nguồn khai tên đó đúng MỘT giá trị
                # (`MODULE` khai ở hàng chục router, gộp hết sẽ sinh cặp ma).
                if a.id.isupper() and len(chung.get(a.id, ())) == 1:
                    return chung[a.id]
            return set()
        for n in ast.walk(t):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "can" and len(n.args) == 3:
                hoi |= {(m, v) for m in gia_tri(n.args[1]) for v in gia_tri(n.args[2])}
    return hoi


def _khoi(mo: str, dong: str) -> str:
    bat_dau = TSX.index(mo) + len(mo)
    return TSX[bat_dau:TSX.index(dong, bat_dau)]


def _tap_chuoi(ten: str) -> set[str]:
    than = re.sub(r"//.*", "", _khoi(f"const {ten} = new Set([", "]);"))
    return set(re.findall(r'"([a-z_0-9]+)"', than))


def _o_chi_tiet() -> set[tuple[str, str]]:
    """Ô chi tiết trong `FINE_ACTIONS`, kể cả ô soi (`mod`) và ô gộp (`keys`)."""
    than = _khoi("const FINE_ACTIONS: Record<string, FineAction[]> = {", "\n};")
    than = re.sub(r"(?m)^\s*//.*$", "", than)
    don_da_chot = _khoi("const O_DON_DA_CHOT = {", "};")
    than = than.replace("O_DON_DA_CHOT", "{" + don_da_chot + "}")
    than = re.sub(r"xemGiaKho\(\s*\"(?:[^\"\\]|\\.)*\",?\s*\)", '{ key: "can_view_cost" }', than)
    than = re.sub(r'(hint|label|chung): ("(?:[^"\\]|\\.)*"|NHAN_BAN_HINT)', r"\1: _", than)
    ra: set[tuple[str, str]] = set()
    moc = list(re.finditer(r"(?m)^  (\w+): \[", than))
    for i, m in enumerate(moc):
        khoi = than[m.end(): moc[i + 1].start() if i + 1 < len(moc) else len(than)]
        sau, mo = [], 0
        for j, c in enumerate(khoi):
            if c == "{":
                if mo == 0:
                    dau = j
                mo += 1
            elif c == "}":
                mo -= 1
                if mo == 0:
                    sau.append(khoi[dau:j + 1])
        for o in sau:
            man = (re.search(r'\bmod: "(\w+)"', o) or [None, m.group(1)])[1]
            gop = re.search(r"\bkeys: (\[[^\]]*\]|WRITE_ACTIONS)", o)
            if gop and gop[1] == "WRITE_ACTIONS":
                cot = list(GHI)
            elif gop:
                cot = re.findall(r'"can_(\w+)"', gop[1])
            else:
                cot = re.findall(r'\bkey: "can_(\w+)"', o)[:1]
            assert cot, f"không đọc được ô chi tiết ở {m.group(1)}: {o[:80]}"
            ra |= {(man, c) for c in cot}
    return ra


def _cot_thao_tac(khoa: str) -> list[str]:
    than = _khoi("const cotThaoTac = ", ": WRITE_ACTIONS;")
    for cum, cot in re.findall(r'moduleKey === "(\w+)"\s*\?\s*\[([^\]]*)\]', than):
        if cum == khoa:
            return re.findall(r'"can_(\w+)"', cot)
    return list(GHI)


def _cot_tinh(khoa: str, cot: list[str]) -> list[str]:
    """Như `cotTinh` trên màn: công tắc gộp chỉ mang nghĩa ở cột máy chủ gác; không gác cột nào
    thì cả công tắc là một ô đang bày."""
    gac = o_quyen_co_tac_dung() - set(O_CHET_DA_XAC_MINH)
    return [v for v in cot if v not in GHI or (khoa, v) in gac] or cot


@lru_cache(maxsize=1)
def _bay() -> frozenset[tuple[str, str]]:
    ngung = _tap_chuoi("MODULE_DA_NGUNG")
    man = [m[0] for m in MODULES if m[0] not in ngung]
    o = {(k, "read") for k in man}
    o |= {(k, v) for k in man for v in _cot_tinh(k, _cot_thao_tac(k))}
    chi_tiet = _o_chi_tiet()
    for k in {k for k, _ in chi_tiet if k not in ngung}:
        cot = {v for m, v in chi_tiet if m == k}
        o |= {(k, v) for v in cot - set(GHI)}
        ghi = [v for v in GHI if v in cot]
        o |= {(k, v) for v in (_cot_tinh(k, ghi) if ghi else [])}
    return frozenset(o)


def _hoi() -> set[tuple[str, str]]:
    return o_quyen_co_tac_dung() | _than_ham_hoi() | _giao_dien_hoi() | _sidebar_hoi()


#: Máy chủ hỏi mà ma trận KHÔNG bày — ghi lý do.
GIU_KHONG_BAY: dict[tuple[str, str], str] = {
    ("phieu_thu", "manage_status"):
        "Nút Đã thu chỉ còn nghĩa với phiếu cũ đang chờ (phiếu lập mới là đã thu). Điều phối chốt 26/12: "
        "giữ, không bày lại ô.",
}

#: Ma trận bày mà không đâu hỏi — ghi lý do.
GIU_BAY: dict[tuple[str, str], str] = {}


def test_o_may_chu_hoi_thi_man_phai_bay():
    khoa = {m[0] for m in MODULES}
    thieu = {(k, v) for k, v in (o_quyen_co_tac_dung() | _than_ham_hoi()) if k in khoa} - _bay()
    lech = sorted(thieu - set(GIU_KHONG_BAY))
    assert not lech, "Máy chủ hỏi mà ma trận không bày:\n" + "\n".join(f"  {k}:{v}" for k, v in lech)
    assert set(GIU_KHONG_BAY) <= thieu, f"khai thừa: {set(GIU_KHONG_BAY) - thieu}"


def test_o_man_bay_thi_phai_co_noi_hoi():
    thua = set(_bay()) - _hoi() - set(O_CHET_DA_XAC_MINH)
    lech = sorted(thua - set(GIU_BAY))
    assert not lech, "Ma trận bày mà không đâu hỏi:\n" + "\n".join(f"  {k}:{v}" for k, v in lech)
    assert set(GIU_BAY) <= thua, f"khai thừa: {set(GIU_BAY) - thua}"
