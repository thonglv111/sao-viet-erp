"""Phần đã sửa giữa vòng bị trả và vòng gửi lại (theo `server/approval/changes.ts` của qt-mold).

`ban` là `{"header": {trường: giá trị}, "lines": [{"id", "ten", ...}]}`, đã ở dạng ghi được vào JSON.
Dòng được ghép theo mã; lưu chứng từ mà mã đổi thì ghép dòng thứ n của một món với dòng thứ n của món đó.
"""
from __future__ import annotations

import json
from collections.abc import Mapping

BANG = "lines"


def _bang_nhau(a, b) -> bool:
    if a == b:
        return True
    if a is None or b is None:
        return False
    so = (int, float)
    if isinstance(a, so) or isinstance(b, so):  # "10.000000" và 10 là cùng một số lượng
        try:
            return float(a) == float(b)
        except (TypeError, ValueError):
            return False
    return False


def _khac(truoc: Mapping, sau: Mapping) -> list[dict]:
    ra = []
    for ten in dict.fromkeys([*truoc, *sau]):
        tu, den = truoc.get(ten), sau.get(ten)
        tu, den = None if tu == "" else tu, None if den == "" else den
        if ten != "id" and not _bang_nhau(tu, den):
            ra.append({"field": ten, "from": tu, "to": den})
    return ra


def _la_gi(dong: Mapping) -> str:
    """Dòng này là món nào, dù lần lưu có cho nó mã mới."""
    return json.dumps([dong.get("ten"), dong.get("don_vi")], ensure_ascii=False, default=str)


def _ghep(cu: list, moi: list) -> dict[int, int]:
    """Vị trí dòng mới → vị trí dòng cũ."""
    theo_ma = {str(d.get("id")): i for i, d in enumerate(cu)}
    ghep = {j: theo_ma[str(d.get("id"))] for j, d in enumerate(moi) if str(d.get("id")) in theo_ma}
    con: dict[str, list[int]] = {}
    for i, d in enumerate(cu):
        if i not in ghep.values():
            con.setdefault(_la_gi(d), []).append(i)
    for j, d in enumerate(moi):
        if j not in ghep and (ds := con.get(_la_gi(d))):
            ghep[j] = ds.pop(0)
    return ghep


def thay_doi(truoc: Mapping, sau: Mapping) -> dict:
    cu, moi = truoc.get("lines") or [], sau.get("lines") or []
    ghep = _ghep(cu, moi)
    dong, matched = [], {}
    for j, d in enumerate(moi):
        i = ghep.get(j)
        khac = _khac(cu[i] if i is not None else {}, d)
        if i is not None:
            matched[str(cu[i].get("id"))] = str(d.get("id"))
        if i is None or khac:
            dong.append({"table": BANG, "lineId": str(d.get("id")), "position": j + 1, "fields": khac,
                         "kind": "added" if i is None else "changed",
                         **({} if i is None else {"previousLineId": str(cu[i].get("id"))})})
    giu = set(ghep.values())
    dong += [{"table": BANG, "lineId": str(d.get("id")), "position": i + 1, "kind": "removed", "fields": _khac(d, {})}
             for i, d in enumerate(cu) if i not in giu]
    return {"fields": _khac(truoc.get("header") or {}, sau.get("header") or {}), "lines": dong, "matched": matched}


def che(doi: Mapping | None, an: set[str], cot_tien_dong: tuple[str, ...]) -> dict | None:
    """Bỏ trường người xem không được thấy; cột tiền của dòng đi cùng quyền xem tiền của đầu phiếu."""
    if doi is None or not an:
        return dict(doi) if doi is not None else None
    kin = {*an, *cot_tien_dong}
    return {
        "matched": doi["matched"],
        "fields": [x for x in doi["fields"] if x["field"] not in an],
        "lines": [{**d, "fields": [x for x in d["fields"] if x["field"] not in kin]} for d in doi["lines"]],
    }
