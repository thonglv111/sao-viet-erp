"""Phần tính trên sơ đồ duyệt. Ca thử nằm ở `ca_so_do.json`, giao diện chạy cùng tệp đó."""
import json
from pathlib import Path

import pytest

from app.services.duyet import so_do, so_sanh

CA = json.loads((Path(__file__).parent / "ca_so_do.json").read_text(encoding="utf-8"))
TRUONG = CA["fields"]

MA_LOI = {
    "cycle", "unreachable", "deadEnd", "badNesting", "noOtherwise", "neverTaken", "boundsOrder", "rangeField",
    "refuseWithSteps", "noApprover", "deadline", "limit", "field", "roleNobody", "earlyInParallel", "returnTarget",
}
MA_LUU_Y = {"roleEmpty", "selfApprove", "twiceInRow", "quorumHigh", "emptyBranch", "sameBranches"}


def trong_phong(phong: str, goc: str) -> bool:
    return phong == goc or phong.startswith(goc + "/")


def ten(ca):
    return ca["name"]


@pytest.mark.parametrize("ca", CA["route"], ids=ten)
def test_duong_di(ca):
    kq = so_do.duong_di(ca["diagram"], ca["record"], trong_phong)
    mong = ca["expect"]
    if "steps" in mong:
        assert [b["node"]["id"] for b in kq["steps"]] == mong["steps"]
    if "after" in mong:
        assert [b["after"] for b in kq["steps"]] == mong["after"]
    if "returnIndex" in mong:
        assert [b.get("returnIndex") for b in kq["steps"]] == mong["returnIndex"]
    if "choices" in mong:
        assert kq["route"]["choices"] == mong["choices"]
    if "values" in mong:
        assert kq["route"]["values"] == mong["values"]
    if "routeNodes" in mong:
        assert kq["route"]["nodes"] == mong["routeNodes"]
    for khoa in ("parallels", "refused", "early"):
        if khoa in mong:
            assert kq.get(khoa) == mong[khoa]


@pytest.mark.parametrize("ca", CA["check"], ids=ten)
def test_kiem_so_do(ca):
    giu_vai = ca.get("facts", {}).get("roleHolders")
    loi = so_do.kiem_so_do(ca["diagram"], TRUONG, giu_vai)
    ma = [x["code"] for x in loi]
    mong = ca["expect"]
    if "codes" in mong:
        assert ma == mong["codes"]
    for m in mong.get("contains", []):
        assert m in ma
    for m in mong.get("excludes", []):
        assert m not in ma
    for m, so in mong.get("count", {}).items():
        assert ma.count(m) == so
    if "find" in mong:
        dau = next(x for x in loi if x["code"] == mong["find"]["code"])
        assert {k: dau.get(k) for k in mong["find"]} == mong["find"]
    if "canSave" in mong:
        assert so_do.luu_duoc(loi) == mong["canSave"]
    for x in loi:
        assert x["level"] == ("error" if x["code"] in MA_LOI else "warning")
        assert x["message"]


def test_ca_thu_co_du_moi_ma():
    thay = set()
    for ca in CA["check"]:
        loi = so_do.kiem_so_do(ca["diagram"], TRUONG, ca.get("facts", {}).get("roleHolders"))
        thay |= {x["code"] for x in loi}
    assert thay == MA_LOI | MA_LUU_Y


@pytest.mark.parametrize("a,b,mong", CA["implies"])
def test_keo_theo(a, b, mong):
    assert so_do.keo_theo(a, b) is mong


@pytest.mark.parametrize("ca", CA["steps"], ids=ten)
def test_cac_buoc_cua_luot(ca):
    buoc = ca["steps"]
    for i, mong in ca.get("after", []):
        assert so_do.truoc_cua(buoc[i]) == mong
    for i, mong in ca.get("ready", []):
        assert so_do.san_sang(buoc, i) is mong
    for i, mong in ca.get("nearestDone", []):
        assert so_do.gan_nhat_da_qua(buoc, i) == mong
    for i, mong in ca.get("ancestors", []):
        assert sorted(so_do.to_tien(buoc, i)) == mong
    for goc, mong in ca.get("descendants", []):
        assert sorted(so_do.hau_due(buoc, goc)) == mong


@pytest.mark.parametrize("ca", CA["normalize"], ids=ten)
def test_chuan_hoa(ca):
    if "errorField" in ca:
        with pytest.raises(so_do.LoiSoDo) as loi:
            so_do.chuan_hoa(ca["input"], TRUONG)
        assert loi.value.field == ca["errorField"]
        return
    ra = so_do.chuan_hoa(ca["input"], TRUONG)
    nut = next(n for n in ra["nodes"] if n["id"] == ca["node"])
    assert {k: nut[k] for k in ca["expect"]} == ca["expect"]


def test_chuan_hoa_roi_chay_duoc():
    """Sơ đồ đã chuẩn hóa đi cùng đường với sơ đồ gốc."""
    for ca in CA["route"]:
        ra = so_do.chuan_hoa(ca["diagram"], TRUONG)
        a = so_do.duong_di(ra, ca["record"], trong_phong)
        b = so_do.duong_di(ca["diagram"], ca["record"], trong_phong)
        assert [x["node"]["id"] for x in a["steps"]] == [x["node"]["id"] for x in b["steps"]], ca["name"]


def test_so_tien_decimal_va_ngay():
    from datetime import date
    from decimal import Decimal

    so = CA["route"][0]["diagram"]
    kq = so_do.duong_di(so, {"total": Decimal("20000000.00")})
    assert kq["route"]["choices"] == {"amount": "high"}
    assert kq["route"]["values"] == {"total": 20000000}
    assert json.dumps(kq["route"])
    assert so_do.so_sanh_duoc(date(2026, 1, 2)) > so_do.so_sanh_duoc("2026-01-01")


@pytest.mark.parametrize("ca", CA["diff"], ids=ten)
def test_so_sanh_hai_ban(ca):
    assert so_sanh.so_sanh(ca["before"], ca["after"]) == ca["expect"]
