"""Giấu số của trường bị che trong sơ đồ và đường đã đi, trước khi gửi ra cho người xem chứng từ."""
from __future__ import annotations

from collections.abc import Callable, Mapping

from sqlalchemy.orm import Session

from .dang_ky import LoaiDuyet


def truong_ra(loai: LoaiDuyet, an: set[str] = frozenset()) -> list[dict]:
    """Trường đặt được điều kiện, đúng hình màn cấu hình đọc; bỏ trường người xem không được thấy."""
    ra = []
    for t in loai.cac_truong():
        if t.ten in an:
            continue
        dong = {"name": t.ten, "title": t.nhan, "kind": "danh_muc" if t.danh_muc else t.kieu}
        if ref := ("danh_muc" if t.danh_muc else t.ref):
            dong["ref"] = ref
        if t.tien:
            dong["money"] = True
        if t.lua_chon:
            dong["options"] = [{"value": v, "title": nhan} for v, nhan in t.lua_chon]
        ra.append(dong)
    return ra


def cot_ra(loai: LoaiDuyet, an: set[str]) -> list[dict]:
    """Cột dòng hàng; người bị che trường tiền thì không có cột tiền (khớp `thay_doi.che`)."""
    return [{"name": c.ten, "title": c.nhan, "kind": c.kieu, **({"money": True} if c.tien else {})}
            for c in loai.cot_dong if not (an and c.tien)]


def _ten_gia_tri(db: Session, loai: LoaiDuyet, cap: list[tuple[str, object]], ten_phong: Mapping[int, str],
                 ten_nguoi: Callable[[int], str | None]) -> dict[str, str]:
    """Tên của phòng (khóa là mã), của người và mục danh mục (khóa `"<trường>:<mã>"`).

    Mỗi trường danh mục hỏi một lần cho mọi mã, nên số câu đọc không theo số giá trị.
    """
    truong = {t.ten: t for t in loai.cac_truong()}
    ra: dict[str, str] = {}
    danh_muc: dict[str, list[str]] = {}
    for ten, gia_tri in cap:
        t = truong.get(ten)
        for x in gia_tri if isinstance(gia_tri, list) else [gia_tri]:
            if t is None or x is None or x == "":
                continue
            ma = str(x)
            if t.danh_muc:
                danh_muc.setdefault(ten, []).append(ma)
            elif t.ref == "unit" and ma.isdigit() and int(ma) in ten_phong:
                ra[ma] = ten_phong[int(ma)]
            elif t.ref == "user" and ma.isdigit() and (nguoi := ten_nguoi(int(ma))):
                ra[f"{ten}:{ma}"] = nguoi
    for ten, cac_ma in danh_muc.items():
        for ma, nhan in truong[ten].danh_muc(db, "", list(dict.fromkeys(cac_ma))):
            ra[f"{ten}:{ma}"] = nhan
    return ra


def che_so_do(db: Session, loai: LoaiDuyet, do_: Mapping | None, an: set[str], ten_phong: Mapping[int, str],
              ten_nguoi: Callable[[int], str | None], duong: Mapping | None = None,
              sua: list[dict] = ()) -> dict | None:
    """Sơ đồ gửi ra cho người xem chứng từ: giấu số của trường bị che, kèm `names` cho các giá trị mà điều kiện
    so với, giá trị thật đã đọc (`duong` là đường đã che) và giá trị trước, sau của phần đã sửa (`sua`)."""
    if do_ is None:
        return None
    cap: list[tuple[str, object]] = list((duong or {}).get("values", {}).items())
    cap += [(f["field"], f.get(ben)) for f in sua for ben in ("from", "to")]
    nodes = []
    for n in do_["nodes"]:
        if n["kind"] == "condition":
            rule, nhanh = n["rule"], n["branches"]
            kin = (rule.get("field") in an if rule["kind"] == "ranges"
                   else any(dk["field"] in an for b in nhanh for dk in b.get("when", [])))
            if kin:
                nhanh = [{k: v for k, v in b.items() if k != "label"} for b in nhanh]
                for b in nhanh:
                    if "when" in b:
                        b["when"] = [{"field": dk["field"], "op": dk["op"]} if dk["field"] in an else dk
                                     for dk in b["when"]]
                if rule["kind"] == "ranges":
                    rule = {**rule, "bounds": []}
                n = {**n, "rule": rule, "branches": nhanh}
            cap += [(dk["field"], dk.get("value")) for b in n["branches"] for dk in b.get("when", [])]
        nodes.append(n)
    cap = [(ten, v) for ten, v in cap if ten not in an]
    return {**do_, "nodes": nodes, "names": _ten_gia_tri(db, loai, cap, ten_phong, ten_nguoi)}


def che_duong(duong: Mapping | None, an: set[str]) -> dict | None:
    if not duong:
        return None
    return {**duong, "values": {k: v for k, v in duong.get("values", {}).items() if k not in an}}
