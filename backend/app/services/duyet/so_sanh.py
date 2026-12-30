"""Hai bản của một sơ đồ khác nhau những gì (dời từ `frontend/src/lib/so-do-duyet/diff.ts`).

So theo mã nút nên một bước giữ được danh tính qua các bản. Kết quả chỉ nêu TÊN thứ đổi, câu chữ do màn viết.
Ca thử chung hai phía: `tests/duyet/ca_so_do.json`, mục `diff`.
"""
from __future__ import annotations

import copy
from collections.abc import Mapping


def _re(nut) -> bool:
    return bool(nut) and nut["kind"] in ("condition", "parallel")


def _theo_ma(do_: Mapping) -> dict[str, dict]:
    return {n["id"]: n for n in do_["nodes"]}


def _di(do_: Mapping) -> tuple[list[str], dict[str, tuple], dict[str, str | None]]:
    """Thứ tự đọc, chỗ đứng (câu hỏi, nhánh) và nút liền trước của từng nút."""
    theo = _theo_ma(do_)
    thu_tu: list[str] = []
    cho: dict[str, tuple] = {}
    truoc: dict[str, str | None] = {}
    da: set[str] = set()

    def di(tu: str, dung: str | None, o: tuple, lien_truoc: str | None) -> None:
        hien, cuoi = tu, lien_truoc
        for _ in range(2000):
            nut = theo.get(hien)
            if hien == dung or nut is None or hien in da:
                return
            da.add(hien)
            thu_tu.append(hien)
            cho[hien], truoc[hien] = o, cuoi
            if nut["kind"] == "end":
                return
            if _re(nut):
                for nhanh in nut["branches"]:
                    di(nhanh["next"], nut["join"], (nut, nhanh["key"]), nut["id"])
                noi = theo.get(nut["join"])
                if not noi or noi["kind"] != "join":
                    return
                da.add(noi["id"])
                thu_tu.append(noi["id"])
                cho[noi["id"]], truoc[noi["id"]] = o, nut["id"]
                cuoi, hien = noi["id"], noi["next"]
                continue
            cuoi, hien = hien, nut["next"]

    di("start", None, (), None)
    return thu_tu, cho, truoc


def _buoc_ben_trong(do_: Mapping, re: Mapping, chi: str | None = None) -> list[str]:
    theo = _theo_ma(do_)
    ten: list[str] = []

    def di(tu: str, dung: str) -> None:
        hien = tu
        for _ in range(2000):
            nut = theo.get(hien)
            if hien == dung or nut is None or nut["kind"] == "end":
                return
            if nut["kind"] == "step":
                ten.append(nut["title"])
            if _re(nut):
                for nhanh in nut["branches"]:
                    di(nhanh["next"], nut["join"])
                noi = theo.get(nut["join"])
                if not noi or noi["kind"] != "join":
                    return
                hien = noi["next"]
                continue
            hien = nut["next"]

    for nhanh in re["branches"]:
        if chi is None or nhanh["key"] == chi:
            di(nhanh["next"], re["join"])
    return ten


_MUC_BUOC = (
    ("title", lambda s: s.get("title")),
    ("who", lambda s: s.get("who")),
    ("decide", lambda s: [s.get("decide"), s.get("quorum")]),
    ("due", lambda s: [s.get("dueAfterHours"), s.get("remindAfterHours")]),
    ("overdue", lambda s: s.get("onOverdue")),
    ("reject", lambda s: [s.get("returnTo"), s.get("returnStep")]),
    ("resubmit", lambda s: s.get("resubmit")),
    ("whenEmpty", lambda s: s.get("whenEmpty")),
    ("permissions", lambda s: [s.get("allowAdd"), s.get("allowTransfer"), s.get("requireComment") or False]),
)
_DOC = dict(_MUC_BUOC)


def _nhanh_khac(truoc: Mapping, sau: Mapping) -> list[tuple[str, object, object]]:
    """(mục, giá trị cũ, giá trị mới) của một nhánh có ở cả hai bản."""
    ra = []
    if (truoc.get("label") or "") != (sau.get("label") or ""):
        ra.append(("label", truoc.get("label") or "", sau.get("label") or ""))
    if truoc.get("active") != sau.get("active"):
        ra.append(("active", truoc.get("active"), sau.get("active")))
    if truoc.get("when") != sau.get("when"):
        ra.append(("when", truoc.get("when"), sau.get("when")))
    ket_cu, ket_moi = truoc.get("end") or "continue", sau.get("end") or "continue"
    if ket_cu != ket_moi or (truoc.get("refuseMessage") or "") != (sau.get("refuseMessage") or ""):
        ra.append(("end", ket_cu, ket_moi))
    return ra


def _go_lai(truoc: Mapping, sau: Mapping) -> tuple[dict, list[str]]:
    """Bản sau, kèm mỗi nút đã bỏ đặt lại đúng chỗ nó đứng; dùng để xếp thay đổi theo thứ tự đọc."""
    theo_truoc = _theo_ma(truoc)
    co_sau = {n["id"] for n in sau["nodes"]}
    nut = {n["id"]: copy.deepcopy(n) for n in sau["nodes"]}
    thu_tu, cho, lien_truoc = _di(truoc)
    da_bo: list[str] = []
    for ma in thu_tu:
        n = theo_truoc.get(ma)
        cha = lien_truoc.get(ma)
        if ma in co_sau or not n or n["kind"] in ("join", "end") or not cha or cha not in nut:
            continue
        tu = nut[cha]
        o = cho.get(ma)
        if _re(tu) and o and o[0]["id"] == tu["id"]:
            nhanh = next((b for b in tu["branches"] if b["key"] == o[1]), None)
            if nhanh is None:
                continue
            khe, nhanh["next"] = nhanh["next"], ma
        elif tu["kind"] in ("start", "step", "join"):
            khe, tu["next"] = tu["next"], ma
        else:
            continue
        if _re(n):
            noi = theo_truoc.get(n["join"])
            if not noi or noi["kind"] != "join":
                continue
            nut[ma] = {**n, "branches": [{**b, "next": n["join"]} for b in n["branches"]]}
            nut[noi["id"]] = {**noi, "next": khe}
        elif n["kind"] == "step":
            nut[ma] = {**n, "next": khe}
        da_bo.append(ma)
    return {"schema": 2, "nodes": list(nut.values())}, da_bo


def so_sanh(truoc: Mapping, sau: Mapping) -> list[dict]:
    """Các thay đổi từ `truoc` sang `sau`, theo thứ tự đọc sơ đồ."""
    theo_truoc, theo_sau = _theo_ma(truoc), _theo_ma(sau)
    gop, da_bo = _go_lai(truoc, sau)
    hang = {ma: i for i, ma in enumerate(_di(gop)[0])}
    _t, cho_sau, truoc_sau = _di(sau)
    _t, cho_truoc, truoc_truoc = _di(truoc)
    them = [n["id"] for n in sau["nodes"] if n["id"] not in theo_truoc and n["kind"] not in ("join", "end")]
    ra: list[tuple[int, int, dict]] = []

    def day(ma: str, phu: int, doi: dict) -> None:
        ra.append((hang.get(ma, 10**9), phu, doi))

    def ten_buoc(theo: dict, ma) -> str | None:
        n = theo.get(ma) if ma else None
        return n["title"] if n and n["kind"] == "step" else None

    def buoc_truoc(ma: str) -> str | None:
        hien = truoc_sau.get(ma)
        for _ in range(2000):
            if not hien:
                break
            if (n := theo_sau.get(hien)) and n["kind"] == "step":
                return n["title"] or None
            hien = truoc_sau.get(hien)
        return None

    def o_cua(cho: tuple) -> dict:
        return {"in": cho[0], "branch": cho[1]} if cho else {}

    def gom(cho: tuple, ban_kia: dict) -> bool:
        """Nút nằm trong câu hỏi hay nhánh cũng mới thêm (hay mới bỏ) thì thuộc về thay đổi đó."""
        if not cho:
            return False
        kia = ban_kia.get(cho[0]["id"])
        if kia is None:
            return True
        return _re(kia) and all(b["key"] != cho[1] for b in kia["branches"])

    for op, cac, do_, theo, theo_kia, cho, lien in (
            ("add", them, sau, theo_sau, theo_truoc, cho_sau, truoc_sau),
            ("remove", da_bo, truoc, theo_truoc, theo_sau, cho_truoc, truoc_truoc)):
        for ma in cac:
            n, o = theo[ma], cho.get(ma, ())
            if gom(o, theo_kia):
                continue
            truoc_no = ten_buoc(theo, lien.get(ma))
            goc = {"op": op, "node": ma, **o_cua(o), **({"after": truoc_no} if truoc_no else {})}
            if n["kind"] == "step":
                day(ma, 0, {**goc, "what": "step", "title": n["title"]})
            elif _re(n):
                day(ma, 0, {**goc, "what": n["kind"], "steps": _buoc_ben_trong(do_, n)})

    for n in sau["nodes"]:
        cu = theo_truoc.get(n["id"])
        if not cu or cu["kind"] != n["kind"]:
            continue
        ma = n["id"]
        o_moi = cho_sau.get(ma, ())
        cho = o_cua(o_moi)
        if n["kind"] == "step":
            muc = [ten for ten, doc in _MUC_BUOC if doc(cu) != doc(n)]
            o_cu = cho_truoc.get(ma, ())
            if (o_cu and (o_cu[0]["id"], o_cu[1])) != (o_moi and (o_moi[0]["id"], o_moi[1])):
                muc.append("place")
            for ten in muc:
                goc = {"op": "change", "what": "step", "node": ma, "title": n["title"], "field": ten, **cho}
                if ten != "place":
                    for khoa, gia_tri in (("from", _DOC[ten](cu)), ("to", _DOC[ten](n))):
                        if gia_tri is not None:
                            goc[khoa] = gia_tri
                if ten == "reject":
                    for khoa, gia_tri in (("fromStep", ten_buoc(theo_truoc, cu.get("returnStep"))),
                                          ("toStep", ten_buoc(theo_sau, n.get("returnStep"))),
                                          ("previous", buoc_truoc(ma))):
                        if gia_tri:
                            goc[khoa] = gia_tri
                day(ma, 1, goc)
        if not _re(n):
            continue
        if n["kind"] == "parallel" and n["whenAllEmpty"] != cu["whenAllEmpty"]:
            day(ma, 1, {"op": "change", "what": "parallel", "node": ma, "field": "whenAllEmpty",
                        "from": cu["whenAllEmpty"], "to": n["whenAllEmpty"], **cho})
        if n["kind"] == "condition":
            a, b = cu["rule"], n["rule"]
            if a["kind"] == "ranges" and b["kind"] == "ranges" and a["field"] == b["field"]:
                mat = [v for v in a["bounds"] if v not in b["bounds"]]
                moi = [v for v in b["bounds"] if v not in a["bounds"]]
                cap = min(len(mat), len(moi))
                goc = {"what": "bound", "node": ma, "in": n}
                for i in range(cap):
                    day(ma, 2, {**goc, "op": "change", "field": "rule", "from": mat[i], "to": moi[i]})
                for v in moi[cap:]:
                    day(ma, 2, {**goc, "op": "add", "to": v})
                for v in mat[cap:]:
                    day(ma, 2, {**goc, "op": "remove", "in": cu, "from": v})
            elif a != b:
                day(ma, 2, {"op": "change", "what": "condition", "node": ma, "field": "rule",
                            "from": a["field"] if a["kind"] == "ranges" else a["kind"],
                            "to": b["field"] if b["kind"] == "ranges" else b["kind"], "in": n})
        cu_theo = {x["key"]: x for x in cu["branches"]}
        for nhanh in n["branches"]:
            khoa = nhanh["key"]
            goc = {"what": "branch", "node": ma, "branch": khoa, "in": n}
            if khoa not in cu_theo:
                ten = {"title": nhanh["label"]} if nhanh.get("label") else {}
                day(ma, 3, {**goc, "op": "add", **ten, "steps": _buoc_ben_trong(sau, n, khoa)})
                continue
            for muc, tu, den in _nhanh_khac(cu_theo[khoa], nhanh):
                doi = {**goc, "op": "change", "field": muc}
                doi.update({k: v for k, v in (("from", tu), ("to", den)) if v is not None})
                day(ma, 3, doi)
        con = {x["key"] for x in n["branches"]}
        for nhanh in cu["branches"]:
            if nhanh["key"] not in con:
                ten = {"title": nhanh["label"]} if nhanh.get("label") else {}
                day(ma, 3, {"op": "remove", "what": "branch", "node": ma, "branch": nhanh["key"], "in": cu, **ten,
                            "steps": _buoc_ben_trong(truoc, cu, nhanh["key"])})
    return [doi for _h, _p, doi in sorted(ra, key=lambda x: (x[0], x[1]))]
