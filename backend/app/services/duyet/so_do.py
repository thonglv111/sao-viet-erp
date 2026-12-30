"""Phần tính thuần trên sơ đồ duyệt: chuẩn hóa, đường đi của một chứng từ, kiểm lỗi, các bước của một lượt.

Bản Python của `packages/approval-graph` (qt-mold). Giao diện dùng bản TypeScript, hai bên chạy chung ca thử
`backend/tests/duyet/ca_so_do.json`, sửa một bên thì sửa cả bên kia. Sơ đồ là dict JSON schema 2, tên trường giữ
nguyên camelCase như `types.ts`. Không đọc DB.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

GIOI_HAN = {
    "nodes": 80, "steps": 40, "pathSteps": 20, "conditionBranches": 10, "parallelBranches": 5, "nesting": 3,
    "conditions": 10, "bounds": 9, "sources": 10, "users": 50, "hours": 8760,
}
LOAI_NGUON = ("user", "role", "field", "head", "headChain", "unitHead")
PHEP_SO = ("eq", "ne", "in", "gt", "gte", "lt", "lte", "within", "empty", "notEmpty")
CO_THU_TU = {"integer", "decimal", "date", "datetime"}
KIEU_SO = {"integer", "decimal"}

MA_LOI = frozenset({
    "cycle", "unreachable", "deadEnd", "badNesting", "noOtherwise", "neverTaken", "boundsOrder", "rangeField",
    "refuseWithSteps", "noApprover", "deadline", "limit", "field", "roleNobody", "earlyInParallel", "returnTarget",
})


class LoiSoDo(Exception):
    """Sơ đồ sai hình dạng. `field` là đường dẫn trong định nghĩa, như `nodes.2.who.0.role`."""

    def __init__(self, message: str, field: str):
        super().__init__(message)
        self.field = field


def bang_truong(truong: Any) -> dict[str, dict]:
    """Trường của một loại chứng từ: nhận dict sẵn, hoặc dãy `TruongDuyet`."""
    if isinstance(truong, Mapping):
        return dict(truong)
    return {t.ten: {"kind": t.kieu, "ref": t.ref} for t in truong}


# =====================================================================================================
# Giá trị và điều kiện
# =====================================================================================================

_NGAY = re.compile(r"^\d{4}-\d{2}-\d{2}([T ].*)?$")


def _moc_gio(gia_tri: datetime) -> Decimal:
    if gia_tri.tzinfo is None:
        gia_tri = gia_tri.replace(tzinfo=timezone.utc)
    return Decimal(int(gia_tri.timestamp() * 1000))


def _chu(gia_tri: Any) -> str:
    if gia_tri is None:
        return ""
    if isinstance(gia_tri, str):
        return gia_tri
    if isinstance(gia_tri, bool):
        return "true" if gia_tri else "false"
    if isinstance(gia_tri, (int, float, Decimal)):
        return str(gia_tri)
    if isinstance(gia_tri, (date, datetime)):
        return gia_tri.isoformat()
    return json.dumps(gia_tri, ensure_ascii=False, sort_keys=True)


def _so(chu: str) -> Decimal | None:
    if not chu.strip() or "_" in chu:
        return None
    try:
        so = Decimal(chu.strip())
    except InvalidOperation:
        return None
    return so if so.is_finite() else None


def _ngay(chu: str) -> Decimal | None:
    if not _NGAY.match(chu):
        return None
    try:
        return _moc_gio(datetime.fromisoformat(chu.replace("Z", "+00:00")))
    except ValueError:
        return None


def so_sanh_duoc(gia_tri: Any) -> Decimal | str | None:
    """Số và ngày về Decimal (ngày là mốc giờ), còn lại là chữ; trống là None."""
    if gia_tri is None or gia_tri == "":
        return None
    if isinstance(gia_tri, datetime):
        return _moc_gio(gia_tri)
    if isinstance(gia_tri, date):
        return _moc_gio(datetime(gia_tri.year, gia_tri.month, gia_tri.day))
    chu = _chu(gia_tri)
    so = _so(chu)
    if so is not None:
        return so
    moc = _ngay(chu)
    return chu if moc is None else moc


def _bang(thuc: Any, mong: Any) -> bool:
    a, b = so_sanh_duoc(thuc), so_sanh_duoc(mong)
    if isinstance(a, Decimal) and isinstance(b, Decimal):
        return a == b
    return _chu(thuc) == _chu(mong)


def _trong(gia_tri: Any) -> bool:
    return gia_tri is None or gia_tri == ""


Trong = Callable[[str, str], bool]


def _chinh_no(phong: str, goc: str) -> bool:
    return phong == goc


def dieu_kien_dung(dieu_kien: Iterable[Mapping], ban_ghi: Mapping, trong_phong: Trong) -> bool:
    for dk in dieu_kien:
        thuc = ban_ghi.get(dk["field"])
        phep, mong = dk["op"], dk.get("value")
        if phep == "empty":
            ok = _trong(thuc)
        elif phep == "notEmpty":
            ok = not _trong(thuc)
        elif phep == "eq":
            ok = _bang(thuc, mong)
        elif phep == "ne":
            ok = not _bang(thuc, mong)
        elif phep == "in":
            ok = isinstance(mong, list) and any(_bang(thuc, m) for m in mong)
        elif phep == "within":
            ok = isinstance(thuc, str) and isinstance(mong, str) and trong_phong(thuc, mong)
        else:
            a, b = so_sanh_duoc(thuc), so_sanh_duoc(mong)
            if a is None or b is None or type(a) is not type(b):
                ok = False
            else:
                ok = {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[phep]
        if not ok:
            return False
    return True


# =====================================================================================================
# Chuẩn hóa
# =====================================================================================================

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,63}")


def _hong(field: str, message: str):
    raise LoiSoDo(message, field)


def _chu_bat_buoc(v: Any, field: str, toi_da: int) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > toi_da:
        _hong(field, f"Cần một đoạn chữ từ 1 đến {toi_da} ký tự.")
    return v.strip()


def _chu_tuy(v: Any, field: str, toi_da: int) -> str | None:
    return None if v is None or v == "" else _chu_bat_buoc(v, field, toi_da)


def _nguyen(v: Any, field: str, nho: int, lon: int) -> int:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if not isinstance(v, int) or isinstance(v, bool) or not nho <= v <= lon:
        _hong(field, f"Cần số nguyên từ {nho} đến {lon}.")
    return v


def _mot_trong(v: Any, field: str, cho_phep: tuple[str, ...], mac_dinh: str) -> str:
    if v is None:
        return mac_dinh
    if not isinstance(v, str) or v not in cho_phep:
        _hong(field, f"Chỉ nhận một trong {', '.join(cho_phep)}.")
    return v


def _co(v: Any, field: str, mac_dinh: bool) -> bool:
    if v is None:
        return mac_dinh
    if not isinstance(v, bool):
        _hong(field, "Cần true hoặc false.")
    return v


def _ma(v: Any, field: str) -> str:
    if not isinstance(v, str) or not _ID.fullmatch(v):
        _hong(field, "Mã không hợp lệ.")
    return v


def _gio(v: Any, field: str) -> int | None:
    return None if v is None else _nguyen(v, field, 1, GIOI_HAN["hours"])


def chuan_hoa_dieu_kien(v: Any, truong: Mapping, path: str) -> list[dict]:
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > GIOI_HAN["conditions"]:
        _hong(path, f"Nhiều nhất {GIOI_HAN['conditions']} điều kiện.")
    ra = []
    for i, raw in enumerate(v):
        at = f"{path}.{i}"
        if not isinstance(raw, Mapping):
            _hong(at, "Cần một điều kiện.")
        field = _chu_bat_buoc(raw.get("field"), f"{at}.field", 64)
        dich = truong.get(field)
        if not dich:
            _hong(f"{at}.field", "Loại chứng từ không có trường này.")
        kieu = dich["kind"]
        phep = _mot_trong(raw.get("op"), f"{at}.op", PHEP_SO, "eq")
        if phep in ("gt", "gte", "lt", "lte") and kieu not in CO_THU_TU:
            _hong(f"{at}.op", "Trường này không phải số hay ngày.")
        if phep == "within" and dich.get("ref") != "unit":
            _hong(f"{at}.op", "Trường này không chứa phòng ban.")
        if phep in ("empty", "notEmpty"):
            ra.append({"field": field, "op": phep})
            continue

        def mot(cd: Any, cho: str, kieu=kieu):
            if kieu in KIEU_SO:
                so = None if cd is None or isinstance(cd, bool) else _so(_chu(cd))
                if so is None:
                    _hong(cho, "Cần một số.")
                return _so_json(so)
            if kieu == "boolean":
                if cd is True or cd == "true":
                    return "true"
                if cd is False or cd == "false":
                    return "false"
                _hong(cho, "Cần có hoặc không.")
            if isinstance(cd, bool) or not isinstance(cd, (str, int, float)) or len(_chu(cd)) > 200:
                _hong(cho, "Cần giá trị không quá 200 ký tự.")
            return _chu(cd)

        gia_tri = raw.get("value")
        if phep == "in":
            if not isinstance(gia_tri, list) or not 1 <= len(gia_tri) <= 50:
                _hong(f"{at}.value", "Cần danh sách từ 1 đến 50 giá trị.")
            ra.append({"field": field, "op": phep, "value": [mot(x, f"{at}.value.{j}") for j, x in enumerate(gia_tri)]})
        else:
            ra.append({"field": field, "op": phep, "value": mot(gia_tri, f"{at}.value")})
    return ra


def chuan_hoa_nguon(raw: Any, truong: Mapping, path: str) -> dict:
    if not isinstance(raw, Mapping):
        _hong(path, "Cần một nguồn người duyệt.")
    kind = _mot_trong(raw.get("kind"), f"{path}.kind", LOAI_NGUON, "user")
    them: dict = {}
    also = _chu_tuy(raw.get("alsoRole"), f"{path}.alsoRole", 64)
    if also:
        them["alsoRole"] = also
    if _co(raw.get("allowSelf"), f"{path}.allowSelf", False):
        them["allowSelf"] = True
    if kind == "user":
        ids = raw.get("userIds")
        if not isinstance(ids, list) or not 1 <= len(ids) <= GIOI_HAN["users"]:
            _hong(f"{path}.userIds", f"Cần từ 1 đến {GIOI_HAN['users']} người.")
        sach = list(dict.fromkeys(_ma(x, f"{path}.userIds.{i}") for i, x in enumerate(ids)))
        return {"kind": kind, "userIds": sach, **them}
    if kind == "role":
        role = _chu_bat_buoc(raw.get("role"), f"{path}.role", 64)
        # unit: phòng của đơn hoặc phòng cấp trên; ownUnit: đúng phòng của đơn.
        pham_vi = _mot_trong(raw.get("scope"), f"{path}.scope", ("all", "unit", "ownUnit"), "all")
        if pham_vi != "all":
            them = {"scope": pham_vi, **them}
        return {"kind": kind, "role": role, **them}
    if kind == "field":
        field = _chu_bat_buoc(raw.get("field"), f"{path}.field", 64)
        if (truong.get(field) or {}).get("ref") != "user":
            _hong(f"{path}.field", "Trường này không chứa người.")
        return {"kind": kind, "field": field, **them}
    if kind == "head":
        level = raw.get("level")
        return {"kind": kind, "level": _nguyen(1 if level is None else level, f"{path}.level", 1, 20), **them}
    if kind == "headChain":
        if raw.get("levels") is not None:
            them["levels"] = _nguyen(raw["levels"], f"{path}.levels", 1, 20)
        if raw.get("stopAt") is not None:
            them["stopAt"] = _ma(raw["stopAt"], f"{path}.stopAt")
        return {"kind": kind, **them}
    return {"kind": kind, "unitId": _ma(raw.get("unitId"), f"{path}.unitId"), **them}


def _nhanh(raw: Any, path: str, khoa: set[str], la_dieu_kien: bool) -> dict:
    if not isinstance(raw, Mapping):
        _hong(path, "Cần một nhánh.")
    key = _ma(raw.get("key"), f"{path}.key")
    if key in khoa:
        _hong(f"{path}.key", "Hai nhánh trùng mã.")
    khoa.add(key)
    label = _chu_tuy(raw.get("label"), f"{path}.label", 200)
    end = _mot_trong(raw.get("end"), f"{path}.end", ("continue", "approve", "refuse"), "continue")
    if not la_dieu_kien and end != "continue":
        _hong(f"{path}.end", "Chỉ nhánh của điều kiện mới được kết thúc sớm.")
    loi_nhan = _chu_tuy(raw.get("refuseMessage"), f"{path}.refuseMessage", 500)
    ra = {"key": key}
    if label:
        ra["label"] = label
    ra["active"] = _co(raw.get("active"), f"{path}.active", True)
    ra["next"] = _ma(raw.get("next"), f"{path}.next")
    if end != "continue":
        ra["end"] = end
    if loi_nhan:
        ra["refuseMessage"] = loi_nhan
    return ra


def _buoc(raw: Mapping, at: str, truong: Mapping) -> dict:
    who = raw.get("who")
    if not isinstance(who, list) or not 1 <= len(who) <= GIOI_HAN["sources"]:
        _hong(f"{at}.who", f"Cần từ 1 đến {GIOI_HAN['sources']} nguồn người duyệt.")
    who = [chuan_hoa_nguon(s, truong, f"{at}.who.{i}") for i, s in enumerate(who)]
    decide = _mot_trong(raw.get("decide"), f"{at}.decide", ("one", "all", "sequential", "quorum"), "one")
    # Chuỗi trưởng đi lên phải đứng một mình trong bước, và bước đó luôn quyết theo kiểu lần lượt.
    if any(s["kind"] == "headChain" for s in who):
        if len(who) > 1:
            _hong(f"{at}.who", "Chuỗi trưởng phòng phải đứng một mình trong bước.")
        decide = "sequential"
    return_to = _mot_trong(raw.get("returnTo"), f"{at}.returnTo", ("submitter", "previous", "step", "choose", "end"), "submitter")
    ra = {
        "id": _ma(raw.get("id"), f"{at}.id"),
        "kind": "step",
        "next": _ma(raw.get("next"), f"{at}.next"),
        "title": _chu_bat_buoc(raw.get("title"), f"{at}.title", 200),
        "who": who,
        "decide": decide,
    }
    if decide == "quorum":
        ra["quorum"] = _nguyen(raw.get("quorum"), f"{at}.quorum", 1, 50)
    ra["whenEmpty"] = _mot_trong(raw.get("whenEmpty"), f"{at}.whenEmpty", ("skip", "error"), "error")
    ra["remindAfterHours"] = _gio(raw.get("remindAfterHours"), f"{at}.remindAfterHours")
    ra["dueAfterHours"] = _gio(raw.get("dueAfterHours"), f"{at}.dueAfterHours")
    ra["onOverdue"] = _mot_trong(raw.get("onOverdue"), f"{at}.onOverdue", ("none", "escalate", "approve", "reject"), "none")
    ra["returnTo"] = return_to
    if return_to == "step":
        ra["returnStep"] = _ma(raw.get("returnStep"), f"{at}.returnStep")
    ra["resubmit"] = _mot_trong(raw.get("resubmit"), f"{at}.resubmit", ("restart", "resume"), "restart")
    ra["allowAdd"] = _co(raw.get("allowAdd"), f"{at}.allowAdd", False)
    ra["allowTransfer"] = _co(raw.get("allowTransfer"), f"{at}.allowTransfer", False)
    # Ô riêng của bên mình: bắt ghi ý kiến khi duyệt (spec "Luật chạy"). Chỉ ghi khi bật.
    if _co(raw.get("requireComment"), f"{at}.requireComment", False):
        ra["requireComment"] = True
    return ra


def _dieu_kien(raw: Mapping, at: str, truong: Mapping) -> dict:
    ds = raw.get("branches")
    if not isinstance(ds, list) or not 2 <= len(ds) <= GIOI_HAN["conditionBranches"]:
        _hong(f"{at}.branches", f"Cần từ 2 đến {GIOI_HAN['conditionBranches']} nhánh.")
    khoa: set[str] = set()
    nhanh = []
    for i, b in enumerate(ds):
        ra = _nhanh(b, f"{at}.branches.{i}", khoa, True)
        when = chuan_hoa_dieu_kien(b.get("when"), truong, f"{at}.branches.{i}.when")
        if when:
            ra["when"] = when
        nhanh.append(ra)
    rule = raw.get("rule")
    if not isinstance(rule, Mapping):
        _hong(f"{at}.rule", "Cần cách rẽ nhánh.")
    kind = _mot_trong(rule.get("kind"), f"{at}.rule.kind", ("ranges", "rules"), "rules")
    dau = {"id": _ma(raw.get("id"), f"{at}.id"), "kind": "condition", "join": _ma(raw.get("join"), f"{at}.join")}
    if kind == "rules":
        return {**dau, "rule": {"kind": "rules"}, "branches": nhanh}
    field = _chu_bat_buoc(rule.get("field"), f"{at}.rule.field", 64)
    dich = truong.get(field)
    if not dich:
        _hong(f"{at}.rule.field", "Loại chứng từ không có trường này.")
    if dich["kind"] not in CO_THU_TU:
        _hong(f"{at}.rule.field", "Trường này không phải số hay ngày.")
    moc = rule.get("bounds")
    if not isinstance(moc, list) or not 1 <= len(moc) <= GIOI_HAN["bounds"]:
        _hong(f"{at}.rule.bounds", f"Cần từ 1 đến {GIOI_HAN['bounds']} mốc.")
    sach = []
    for i, b in enumerate(moc):
        cho = f"{at}.rule.bounds.{i}"
        if dich["kind"] in KIEU_SO:
            so = None if isinstance(b, bool) or not isinstance(b, (str, int, float, Decimal)) else _so(str(b))
            if so is None:
                _hong(cho, "Cần một số.")
            sach.append(_so_json(so))
        else:
            if not isinstance(b, str) or _ngay(b) is None:
                _hong(cho, "Cần một ngày.")
            sach.append(b)
    if len(nhanh) != len(sach) + 1:
        _hong(f"{at}.branches", f"{len(sach)} mốc cần {len(sach) + 1} nhánh.")
    empty = _ma(rule.get("empty"), f"{at}.rule.empty")
    if empty not in khoa:
        _hong(f"{at}.rule.empty", "Không có nhánh mang mã này.")
    return {**dau, "rule": {"kind": "ranges", "field": field, "bounds": sach, "empty": empty}, "branches": nhanh}


def _song_song(raw: Mapping, at: str) -> dict:
    ds = raw.get("branches")
    if not isinstance(ds, list) or not 2 <= len(ds) <= GIOI_HAN["parallelBranches"]:
        _hong(f"{at}.branches", f"Cần từ 2 đến {GIOI_HAN['parallelBranches']} nhánh.")
    khoa: set[str] = set()
    return {
        "id": _ma(raw.get("id"), f"{at}.id"),
        "kind": "parallel",
        "join": _ma(raw.get("join"), f"{at}.join"),
        "branches": [_nhanh(b, f"{at}.branches.{i}", khoa, False) for i, b in enumerate(ds)],
        "whenAllEmpty": _mot_trong(raw.get("whenAllEmpty"), f"{at}.whenAllEmpty", ("skip", "error"), "error"),
    }


def chuan_hoa(raw: Any, truong: Any) -> dict:
    """Kiểm hình dạng từng ô và điền mặc định. Các ô có khớp với nhau không là việc của `kiem_so_do`."""
    truong = bang_truong(truong)
    if not isinstance(raw, Mapping):
        _hong("", "Cần một định nghĩa luồng.")
    if raw.get("schema") != 2:
        _hong("schema", "Chỉ nhận sơ đồ phiên bản 2.")
    nodes = raw.get("nodes")
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= GIOI_HAN["nodes"]:
        _hong("nodes", f"Cần từ 1 đến {GIOI_HAN['nodes']} ô.")
    da_co: set[str] = set()
    ra = []
    for i, nut in enumerate(nodes):
        at = f"nodes.{i}"
        if not isinstance(nut, Mapping):
            _hong(at, "Cần một ô.")
        ma = _ma(nut.get("id"), f"{at}.id")
        if ma in da_co:
            _hong(f"{at}.id", "Hai ô trùng mã.")
        da_co.add(ma)
        kind = nut.get("kind")
        if kind == "start":
            if ma != "start":
                _hong(f"{at}.id", 'Ô bắt đầu mang mã "start".')
            ra.append({"id": "start", "kind": "start", "next": _ma(nut.get("next"), f"{at}.next")})
        elif kind == "end":
            if ma != "end":
                _hong(f"{at}.id", 'Ô kết thúc mang mã "end".')
            ra.append({"id": "end", "kind": "end"})
        elif kind == "step":
            ra.append(_buoc(nut, at, truong))
        elif kind == "condition":
            ra.append(_dieu_kien(nut, at, truong))
        elif kind == "parallel":
            ra.append(_song_song(nut, at))
        elif kind == "join":
            ra.append({"id": ma, "kind": "join", "of": _ma(nut.get("of"), f"{at}.of"), "next": _ma(nut.get("next"), f"{at}.next")})
        else:
            _hong(f"{at}.kind", "Không có loại ô này.")
    return {"schema": 2, "nodes": ra}


# =====================================================================================================
# Đường đi của một chứng từ
# =====================================================================================================

def _so_json(so: Decimal) -> int | float:
    return int(so) if so == so.to_integral_value() else float(so)


def _json(gia_tri: Any) -> Any:
    if isinstance(gia_tri, Decimal):
        return _so_json(gia_tri)
    if isinstance(gia_tri, (date, datetime)):
        return gia_tri.isoformat()
    if isinstance(gia_tri, float) and not math.isfinite(gia_tri):
        return None
    return gia_tri


def gia_tri_json(gia_tri: Mapping) -> dict:
    """Giá trị chứng từ ở dạng ghi được vào cột JSON (số thập phân, ngày giờ)."""
    return {k: _json(v) for k, v in gia_tri.items()}


def _nhanh_bat_gan_nhat(nhanh: list[dict], i: int) -> dict:
    """Nhánh đang bật gần `i` nhất: chính nó, rồi bên phải, rồi bên trái."""
    for b in nhanh[i:]:
        if b["active"]:
            return b
    for b in reversed(nhanh[:i]):
        if b["active"]:
            return b
    return nhanh[min(i, len(nhanh) - 1)]


def chon_nhanh(nut: Mapping, ban_ghi: Mapping, trong_phong: Trong, gia_tri_doc: dict) -> dict:
    rule, nhanh = nut["rule"], nut["branches"]
    if rule["kind"] == "ranges":
        thuc = ban_ghi.get(rule["field"])
        gia_tri_doc[rule["field"]] = _json(thuc)
        if _trong(thuc):
            at = next((i for i, b in enumerate(nhanh) if b["key"] == rule["empty"]), 0)
            return _nhanh_bat_gan_nhat(nhanh, at)
        gia_tri = so_sanh_duoc(thuc)
        i = 0
        for moc in rule["bounds"]:
            gioi_han = so_sanh_duoc(moc)
            if gioi_han is not None and type(gioi_han) is type(gia_tri) and gia_tri >= gioi_han:
                i += 1
        return _nhanh_bat_gan_nhat(nhanh, i)
    for b in nhanh:
        if not b["active"]:
            continue
        for dk in b.get("when", []):
            gia_tri_doc[dk["field"]] = _json(ban_ghi.get(dk["field"]))
        if not b.get("when") or dieu_kien_dung(b["when"], ban_ghi, trong_phong):
            return b
    return nhanh[-1]


def _theo_ma(so_do: Mapping) -> dict[str, dict]:
    return {n["id"]: n for n in so_do["nodes"]}


def duong_di(so_do: Mapping, gia_tri: Mapping, trong_phong: Trong = _chinh_no) -> dict:
    """Đường một chứng từ đi qua sơ đồ: các bước theo thứ tự, mỗi bước kèm `after` là vị trí các bước ngay trước.

    Mọi lựa chọn được chốt ngay, lượt duyệt về sau không đọc lại sơ đồ.
    """
    theo_ma = _theo_ma(so_do)
    buoc: list[dict] = []
    song_song: list[dict] = []
    duong = {"nodes": [], "choices": {}, "values": {}}
    ket: dict = {}
    dem = [0]

    def rut_gon(duoi: list[int]) -> list[int]:
        rieng = sorted(set(duoi))
        phu: set[int] = set()
        cho = list(rieng)
        while cho:
            for truoc in buoc[cho.pop()]["after"]:
                if truoc not in phu:
                    phu.add(truoc)
                    cho.append(truoc)
        return [i for i in rieng if i not in phu]

    def roi(nut: Mapping) -> str:
        diem_gop = theo_ma.get(nut["join"])
        if not diem_gop or diem_gop["kind"] != "join":
            raise LoiSoDo("Ô rẽ nhánh không có điểm gộp.", nut["id"])
        duong["nodes"].append(diem_gop["id"])
        return diem_gop["next"]

    def di(tu: str, duoi: list[int], dung: str | None) -> list[int]:
        hien, duoi = tu, list(duoi)
        while "refused" not in ket and "early" not in ket and hien != dung:
            dem[0] += 1
            if dem[0] > 5000:
                raise LoiSoDo("Sơ đồ chạy vòng.", hien)
            nut = theo_ma.get(hien)
            if not nut:
                raise LoiSoDo("Sơ đồ trỏ tới ô không có.", hien)
            kind = nut["kind"]
            if kind == "start":
                duong["nodes"].append(nut["id"])
                hien = nut["next"]
            elif kind == "end":
                duong["nodes"].append(nut["id"])
                return duoi
            elif kind == "step":
                buoc.append({"node": nut, "after": duoi})
                duoi = [len(buoc) - 1]
                duong["nodes"].append(nut["id"])
                hien = nut["next"]
            elif kind == "condition":
                chon = chon_nhanh(nut, gia_tri, trong_phong, duong["values"])
                duong["nodes"].append(nut["id"])
                duong["choices"][nut["id"]] = chon["key"]
                duoi = di(chon["next"], duoi, nut["join"])
                if chon.get("end") == "refuse":
                    ket["refused"] = {"node": nut["id"], "branch": chon["key"]}
                    if chon.get("refuseMessage"):
                        ket["refused"]["message"] = chon["refuseMessage"]
                    return duoi
                if chon.get("end") == "approve":
                    ket["early"] = {"node": nut["id"], "branch": chon["key"]}
                    return duoi
                hien = roi(nut)
            elif kind == "parallel":
                dau = len(buoc)
                duong["nodes"].append(nut["id"])
                cuoi: list[int] = []
                for b in nut["branches"]:
                    if not b["active"]:
                        continue
                    cuoi += di(b["next"], duoi, nut["join"])
                    if "refused" in ket or "early" in ket:
                        return duoi
                song_song.append({"node": nut["id"], "from": dau, "to": len(buoc), "whenAllEmpty": nut["whenAllEmpty"]})
                duoi = rut_gon(cuoi or duoi)
                hien = roi(nut)
            else:
                duong["nodes"].append(nut["id"])
                hien = nut["next"]
        return duoi

    di("start", [], None)
    # "Một bước ở trên": mã bước thành vị trí trong đường đi, lượt duyệt khỏi cần sơ đồ.
    cho = {e["node"]["id"]: i for i, e in enumerate(buoc)}
    for e in buoc:
        nut = e["node"]
        if nut.get("returnTo") == "step" and nut.get("returnStep") in cho:
            e["returnIndex"] = cho[nut["returnStep"]]
    return {"steps": buoc, "route": duong, "parallels": song_song, **ket}


# =====================================================================================================
# Kiểm sơ đồ
# =====================================================================================================

def _luu_y(code: str, message: str, node: str | None = None, branch: str | None = None, params: dict | None = None) -> dict:
    ra: dict = {"code": code, "level": "error" if code in MA_LOI else "warning"}
    if node:
        ra["node"] = node
    if branch:
        ra["branch"] = branch
    ra["message"] = message
    if params is not None:
        ra["params"] = params
    return ra


def keo_theo(a: Mapping, b: Mapping) -> bool:
    """Chứng từ nào thỏa `a` cũng thỏa `b` (cùng trường; không chắc thì coi là không)."""
    if a["field"] != b["field"]:
        return False
    op_a, op_b = a["op"], b["op"]

    def ds(dk):
        v = dk.get("value")
        return v if isinstance(v, list) else [] if v is None else [v]

    if op_a == op_b:
        if op_a in ("empty", "notEmpty"):
            return True
        if op_a in ("eq", "ne", "within"):
            return so_sanh_duoc(a.get("value")) == so_sanh_duoc(b.get("value"))
        if op_a == "in":
            cua_b = [so_sanh_duoc(x) for x in ds(b)]
            return all(so_sanh_duoc(x) in cua_b for x in ds(a))
    x, y = so_sanh_duoc(a.get("value")), so_sanh_duoc(b.get("value"))
    x = x if isinstance(x, Decimal) else None
    y = y if isinstance(y, Decimal) else None
    if op_b == "notEmpty":
        return op_a not in ("empty", "ne")
    if op_b == "in":
        return op_a == "eq" and any(so_sanh_duoc(i) == so_sanh_duoc(a.get("value")) for i in ds(b))
    if op_b == "ne":
        if op_a == "eq":
            return so_sanh_duoc(a.get("value")) != so_sanh_duoc(b.get("value"))
        if op_a == "in":
            return not any(so_sanh_duoc(i) == so_sanh_duoc(b.get("value")) for i in ds(a))
        return False
    if x is None or y is None:
        return False
    if op_b in ("gt", "gte"):
        chat = op_b == "gt"
        if op_a == "eq":
            return x > y if chat else x >= y
        if op_a == "gt":
            return x >= y
        if op_a == "gte":
            return x > y if chat else x >= y
        return False
    if op_b in ("lt", "lte"):
        chat = op_b == "lt"
        if op_a == "eq":
            return x < y if chat else x <= y
        if op_a == "lt":
            return x <= y
        if op_a == "lte":
            return x < y if chat else x <= y
    return False


def _bao_ca(truoc: list | None, sau: list | None) -> bool:
    if not truoc:
        return True
    if not sau:
        return False
    return all(any(keo_theo(d, c) for d in sau) for c in truoc)


def _cac_nhanh(nut: Mapping) -> list:
    return nut["branches"] if nut["kind"] in ("condition", "parallel") else []


def _cau_truc(so_do: Mapping, theo_ma: dict) -> tuple[list, bool, int, set]:
    """R1 đến R4. Trả (lưu ý, sơ đồ đủ lành để đo đường, độ lồng sâu nhất, các ô rẽ nằm trong song song)."""
    loi: list = []
    da_qua: set[str] = set()
    dang_mo: set[str] = set()
    tren_duong: set[str] = set()
    trong_song_song: set[str] = set()
    lanh = [True]
    sau_nhat = [0]

    def hong(code, message, node=None, branch=None):
        lanh[0] = False
        loi.append(_luu_y(code, message, node, branch))

    dau = [n for n in so_do["nodes"] if n["kind"] == "start"]
    cuoi = [n for n in so_do["nodes"] if n["kind"] == "end"]
    if len(dau) != 1 or len(cuoi) != 1:
        loi.append(_luu_y("unreachable", "Luồng phải có đúng một ô bắt đầu và một ô kết thúc.",
                          "start" if len(dau) != 1 else "end"))
        return loi, False, 0, trong_song_song

    def di(tu, dung, sau, song_song, nhan) -> bool:
        cua_toi: list[str] = []

        def chay() -> bool:
            hien = tu
            while True:
                if hien == dung:
                    return True
                nut = theo_ma.get(hien)
                if not nut:
                    hong("deadEnd", "Có đường dẫn tới ô không tồn tại.", *nhan)
                    return False
                if hien in dang_mo or hien in tren_duong:
                    hong("cycle", "Sơ đồ quay vòng lại một ô đã đi qua.", hien)
                    return False
                if hien in da_qua:
                    hong("badNesting", "Một ô được tới từ hai chỗ.", hien)
                    return False
                da_qua.add(hien)
                tren_duong.add(hien)
                cua_toi.append(hien)
                kind = nut["kind"]
                if kind in ("start", "step"):
                    hien = nut["next"]
                elif kind == "end":
                    if dung is not None:
                        hong("deadEnd", "Một nhánh đi thẳng tới kết thúc, không qua điểm gộp.", *nhan)
                        return False
                    return True
                elif kind == "join":
                    hong("badNesting", "Điểm gộp bị đi tới từ ngoài các nhánh của nó.", nut["id"])
                    return False
                else:
                    dang_mo.add(nut["id"])
                    sau_nhat[0] = max(sau_nhat[0], sau + 1)
                    if song_song:
                        trong_song_song.add(nut["id"])
                    for b in _cac_nhanh(nut):
                        if not di(b["next"], nut["join"], sau + 1, song_song or kind == "parallel", (nut["id"], b["key"])):
                            dang_mo.discard(nut["id"])
                            return False
                    dang_mo.discard(nut["id"])
                    gop = theo_ma.get(nut["join"])
                    if not gop or gop["kind"] != "join" or gop["of"] != nut["id"]:
                        hong("badNesting", "Ô rẽ nhánh không có điểm gộp của nó.", nut["id"])
                        return False
                    if gop["id"] in da_qua:
                        hong("badNesting", "Một điểm gộp được dùng hai lần.", gop["id"])
                        return False
                    da_qua.add(gop["id"])
                    hien = gop["next"]

        try:
            return chay()
        finally:
            tren_duong.difference_update(cua_toi)

    di("start", None, 0, False, (None, None))
    if lanh[0]:
        for n in so_do["nodes"]:
            if n["id"] not in da_qua:
                loi.append(_luu_y("unreachable", "Có ô không tới được từ chỗ bắt đầu.", n["id"]))
    return loi, lanh[0] and not loi, sau_nhat[0], trong_song_song


def _khoang_ro(theo_ma: dict, nut: Mapping) -> tuple[int, int]:
    """Số bước ít nhất và nhiều nhất một ô rẽ cộng vào đường đi."""
    khoang = [_khoang_buoc(theo_ma, b["next"], nut["join"]) for b in nut["branches"]]
    dung = [k for k, b in zip(khoang, nut["branches"]) if b["active"]] or khoang
    nho = min if nut["kind"] == "condition" else max
    return nho(k[0] for k in dung), max(k[1] for k in dung)


def _sau_gop(theo_ma: dict, nut: Mapping) -> str:
    gop = theo_ma.get(nut["join"])
    return gop["next"] if gop and gop["kind"] == "join" else "end"


def _khoang_buoc(theo_ma: dict, tu: str, dung: str | None) -> tuple[int, int]:
    nho = lon = 0
    hien = tu
    for _ in range(500):
        if hien == dung:
            break
        nut = theo_ma.get(hien)
        if not nut or nut["kind"] == "end":
            break
        if nut["kind"] == "step":
            nho, lon, hien = nho + 1, lon + 1, nut["next"]
        elif nut["kind"] in ("condition", "parallel"):
            a, b = _khoang_ro(theo_ma, nut)
            nho, lon, hien = nho + a, lon + b, _sau_gop(theo_ma, nut)
        else:
            hien = nut["next"]
    return nho, lon


def _dau_van(theo_ma: dict, tu: str, dung: str | None) -> str:
    """Nội dung một nhánh bỏ mã, để hai nhánh làm cùng một việc thì bằng nhau."""
    phan: list[str] = []
    hien = tu
    for _ in range(500):
        if hien == dung:
            break
        nut = theo_ma.get(hien)
        if not nut or nut["kind"] == "end":
            break
        if nut["kind"] == "step":
            con = {k: v for k, v in nut.items() if k not in ("id", "next", "title")}
            phan.append(json.dumps(con, sort_keys=True, ensure_ascii=False))
            hien = nut["next"]
        elif nut["kind"] in ("condition", "parallel"):
            trong = "|".join(
                f"{b.get('end', 'continue')}:{json.dumps(b.get('when'), sort_keys=True)}:"
                f"{_dau_van(theo_ma, b['next'], nut['join'])}"
                for b in nut["branches"]
            )
            phan.append(f"{nut['kind']}[{trong}]")
            hien = _sau_gop(theo_ma, nut)
        else:
            hien = nut["next"]
    return ";".join(phan)


def _nguon_chet(s: Mapping, giu_vai: Mapping | None, co_that: Mapping | None) -> dict:
    """Vì sao nguồn này không còn ra được ai; rỗng nếu còn (hay không đủ dữ liệu để biết)."""
    if giu_vai is not None:
        for r in (s.get("role") if s["kind"] == "role" else None, s.get("alsoRole")):
            if not r:
                continue
            if r not in giu_vai:
                return {"goneRoles": [r]}
            if giu_vai[r].get("total") == 0:
                return {"emptyRoles": [r]}
    if co_that is not None:
        if s["kind"] == "user" and s.get("userIds") and all(u in co_that["goneUsers"] for u in s["userIds"]):
            return {"goneUsers": list(s["userIds"])}
        if s["kind"] == "unitHead" and s.get("unitId") and s["unitId"] not in co_that["units"]:
            return {"goneUnits": [s["unitId"]]}
    return {}


#: Câu cho từng lý do một nguồn không còn ra được ai; màn viết cùng ý kèm tên (`luong/chu.ts`).
LY_DO_CHET = (("goneRoles", "Vai này không còn"), ("emptyRoles", "Chưa ai giữ vai này"),
              ("goneUsers", "Người được chỉ đã nghỉ hoặc bị khóa"), ("goneUnits", "Đơn vị được chọn không còn"))


def _gop(chet: Iterable[Mapping]) -> tuple[dict, str]:
    """(tham số gộp, câu lý do) của những nguồn không còn ra được ai."""
    gop: dict[str, list] = {}
    for c in chet:
        for khoa, ds in c.items():
            gop[khoa] = list(dict.fromkeys([*gop.get(khoa, []), *ds]))
    vai = [*gop.get("goneRoles", []), *gop.get("emptyRoles", [])]
    cau = "; ".join(chu for khoa, chu in LY_DO_CHET if khoa in gop)
    return {**({"roles": vai} if vai else {}), **{k: v for k, v in gop.items() if k != "emptyRoles"}}, cau


def _kiem_buoc(buoc: Mapping, truong: Mapping, giu_vai: Mapping | None, ra: list,
               co_that: Mapping | None = None) -> None:
    node, ten = buoc["id"], buoc["title"]
    who = buoc["who"]
    if not who or any((s["kind"] == "user" and not s.get("userIds")) or (s["kind"] == "role" and not s.get("role")) for s in who):
        ra.append(_luu_y("noApprover", f'Bước "{ten}" chưa có người duyệt.', node, params={"title": ten}))
    nhac, han = buoc.get("remindAfterHours"), buoc.get("dueAfterHours")
    if nhac is not None and han is not None and nhac >= han:
        ra.append(_luu_y("deadline", "Giờ nhắc phải trước giờ hạn.", node))
    elif buoc.get("onOverdue", "none") != "none" and han is None:
        ra.append(_luu_y("deadline", "Muốn làm gì khi quá hạn thì phải đặt hạn.", node))
    for i, s in enumerate(who):
        if s["kind"] == "field" and (truong.get(s["field"]) or {}).get("ref") != "user":
            ra.append(_luu_y("field", "Loại chứng từ không có trường người này.", node, params={"field": s["field"], "source": i}))
    vai = [s["role"] for s in who if s["kind"] == "role"]
    chet = [_nguon_chet(s, giu_vai, co_that) for s in who]
    if who and all(chet):
        tham, ly_do = _gop(chet)
        chan = buoc.get("whenEmpty") == "error"
        if tham.keys() == {"roles"}:  # chỉ là vai còn đó mà chưa ai giữ
            ly_do = "Cả công ty chưa ai giữ vai này"
        ra.append(_luu_y("roleNobody" if chan else "roleEmpty",
                         f"{ly_do}, " + ("chứng từ sẽ không gửi được." if chan else "bước sẽ bị bỏ qua."),
                         node, params=tham))
    else:
        for s, c in zip(who, chet):
            # Vai còn đó mà chưa ai giữ, trộn với nguồn khác: như cũ, không nhắc.
            if c and "emptyRoles" not in c:
                tham, ly_do = _gop([c])
                ra.append(_luu_y("roleEmpty", f"{ly_do}, bước chỉ còn người duyệt từ nguồn khác.", node,
                                 params={**tham, "partial": True}))
        if giu_vai is not None:
            for r in vai:
                giu = giu_vai.get(r)
                if giu and giu.get("total", 0) > 0 and giu.get("emptyUnits"):
                    ra.append(_luu_y("roleEmpty", f"Chưa ai giữ vai này ở {', '.join(giu['emptyUnits'])}.", node,
                                     params={"role": r, "units": giu["emptyUnits"]}))
    # Mặc định người đứng tên đã bị loại, chỉ nguồn trưởng nhận cả họ mới đáng nhắc.
    if any(s["kind"] in ("head", "headChain") and s.get("allowSelf") for s in who):
        ra.append(_luu_y("selfApprove", "Người lập có thể chính là người duyệt.", node))
    if buoc.get("decide") == "quorum" and buoc.get("quorum") is not None:
        tong = None
        if all(s["kind"] == "user" for s in who):
            tong = len({u for s in who for u in s["userIds"]})
        elif len(vai) == len(who) and giu_vai is not None:
            tong = sum((giu_vai.get(r) or {}).get("total", 0) for r in vai)
        if tong and buoc["quorum"] > tong:
            ra.append(_luu_y("quorumHigh", f"Cần {buoc['quorum']} người duyệt nhưng chỉ có {tong} người.", node,
                             params={"quorum": buoc["quorum"], "people": tong}))


def _kiem_dieu_kien(nut: Mapping, truong: Mapping, theo_ma: dict, lanh: bool, trong_song_song: bool, ra: list) -> None:
    rule, nhanh, node = nut["rule"], nut["branches"], nut["id"]
    for b in nhanh:
        for dk in b.get("when", []):
            if dk["field"] not in truong:
                ra.append(_luu_y("field", "Loại chứng từ không có trường này.", node, b["key"], {"field": dk["field"]}))
        if trong_song_song and b.get("end", "continue") != "continue":
            ra.append(_luu_y("earlyInParallel", "Nhánh nằm trong Song song không được kết thúc duyệt sớm.", node, b["key"]))
        if b.get("end") == "refuse" and lanh and _khoang_buoc(theo_ma, b["next"], nut["join"])[1] > 0:
            ra.append(_luu_y("refuseWithSteps", f'Nhánh "{b.get("label", b["key"])}" không cho gửi mà vẫn có bước duyệt.',
                             node, b["key"]))
    if rule["kind"] == "ranges":
        dich = truong.get(rule["field"])
        if not dich:
            ra.append(_luu_y("field", "Loại chứng từ không có trường này.", node, params={"field": rule["field"]}))
        elif dich["kind"] not in CO_THU_TU:
            ra.append(_luu_y("rangeField", "Trường này không phải số hay ngày, hãy dùng Tự đặt điều kiện.", node,
                             params={"field": rule["field"]}))
        truoc = None
        for i, moc in enumerate(rule["bounds"]):
            gia_tri = so_sanh_duoc(moc)
            if truoc is not None and gia_tri is not None and type(gia_tri) is type(truoc) and gia_tri <= truoc:
                ra.append(_luu_y("boundsOrder", f"Mốc {moc} không lớn hơn mốc trước nó.", node,
                                 params={"index": i, "value": moc}))
            if gia_tri is not None:
                truoc = gia_tri
        return
    cuoi = nhanh[-1] if nhanh else None
    if not cuoi or cuoi.get("when") or not cuoi["active"]:
        ra.append(_luu_y("noOtherwise", 'Nhánh cuối phải là "Còn lại".', node, cuoi["key"] if cuoi else None))
    for i in range(1, len(nhanh)):
        sau = nhanh[i]
        if not sau["active"]:
            continue
        truoc = next((b for b in nhanh[:i] if b["active"] and _bao_ca(b.get("when"), sau.get("when"))), None)
        if truoc:
            ra.append(_luu_y("neverTaken",
                             f'Chứng từ khớp "{sau.get("label", sau["key"])}" đều đã khớp "{truoc.get("label", truoc["key"])}".',
                             node, sau["key"], {"before": truoc["key"]}))


def _kiem_tra_ve(theo_ma: dict, ra: list) -> None:
    """R15: bước được trả về phải nằm trên mọi đường tới bước từ chối."""
    chac: dict[str, set[str]] = {}

    def di(tu, dung, phai: list[str]) -> list[str]:
        them: list[str] = []
        hien = tu
        for _ in range(500):
            if hien == dung:
                break
            nut = theo_ma.get(hien)
            if not nut or nut["kind"] == "end":
                break
            if nut["kind"] == "step":
                chac[nut["id"]] = set(phai) | set(them)
                them.append(nut["id"])
                hien = nut["next"]
            elif nut["kind"] in ("condition", "parallel"):
                goc = phai + them
                trong = [di(b["next"], nut["join"], goc) for b in nut["branches"]]
                # Mọi nhánh song song đều chạy nên bước trong đó nằm trên đường tới phần sau điểm gộp.
                if nut["kind"] == "parallel":
                    them += [x for ds in trong for x in ds]
                gop = theo_ma.get(nut["join"])
                hien = gop["next"] if gop and gop["kind"] == "join" else ""
            else:
                hien = nut["next"]
        return them

    di("start", None, [])
    for nut in theo_ma.values():
        if nut["kind"] == "step" and nut.get("returnTo") == "step":
            dich = nut.get("returnStep")
            if not dich or dich not in chac.get(nut["id"], set()):
                ra.append(_luu_y("returnTarget", f'Bước "{nut["title"]}" trả về một bước không chắc đã đi qua.',
                                 nut["id"], params={"target": dich}))


def kiem_so_do(so_do: Mapping, truong: Any, nguoi_giu_vai: Mapping | None = None,
               co_that: Mapping | None = None) -> list[dict]:
    """Mọi điều sai của một sơ đồ, lỗi trước lưu ý (luong-duyet-dag.md mục 4).

    `nguoi_giu_vai` là {vai: {"total": n, "emptyUnits": [tên phòng]}}; không truyền thì bỏ các kiểm về vai.
    `co_that` là {"goneUsers": mã người không còn làm, "units": mã đơn vị đang có}; không truyền thì bỏ hai kiểm đó.
    """
    truong = bang_truong(truong)
    theo_ma = _theo_ma(so_do)
    ra, lanh, sau_nhat, trong_song_song = _cau_truc(so_do, theo_ma)

    def qua_han_muc(message, what, **them):
        node = them.pop("node", None)
        ra.append(_luu_y("limit", message, node, params={"what": what, "limit": GIOI_HAN[what], **them}))

    nodes = so_do["nodes"]
    if len(nodes) > GIOI_HAN["nodes"]:
        qua_han_muc(f"Nhiều nhất {GIOI_HAN['nodes']} ô.", "nodes")
    if sum(n["kind"] == "step" for n in nodes) > GIOI_HAN["steps"]:
        qua_han_muc(f"Nhiều nhất {GIOI_HAN['steps']} bước duyệt.", "steps")
    if sau_nhat > GIOI_HAN["nesting"]:
        qua_han_muc(f"Rẽ nhánh lồng nhiều nhất {GIOI_HAN['nesting']} tầng.", "nesting")
    for n in nodes:
        for kind, khoa in (("condition", "conditionBranches"), ("parallel", "parallelBranches")):
            if n["kind"] == kind and len(n["branches"]) > GIOI_HAN[khoa]:
                ra.append(_luu_y("limit", f"Nhiều nhất {GIOI_HAN[khoa]} nhánh.", n["id"],
                                 params={"what": "branches", "limit": GIOI_HAN[khoa]}))
    if lanh:
        dai = _khoang_buoc(theo_ma, "start", None)[1]
        if dai > GIOI_HAN["pathSteps"]:
            qua_han_muc(f"Một đường có {dai} bước, nhiều nhất {GIOI_HAN['pathSteps']}.", "pathSteps", steps=dai)
    for n in nodes:
        if n["kind"] == "step":
            _kiem_buoc(n, truong, nguoi_giu_vai, ra, co_that)
        elif n["kind"] == "condition":
            _kiem_dieu_kien(n, truong, theo_ma, lanh, n["id"] in trong_song_song, ra)
    if lanh:
        _kiem_tra_ve(theo_ma, ra)
        _kiem_hinh(theo_ma, ra)
    ra.sort(key=lambda x: x["level"] != "error")
    return ra


def _kiem_hinh(theo_ma: dict, ra: list) -> None:
    """Lưu ý đọc từ hình: nhánh rỗng, hai nhánh giống nhau, một người duyệt hai bước liền."""

    def canh_bao(nut, truoc: int, sau: int):
        for b in nut["branches"]:
            if (nut["kind"] == "condition" and b["active"] and _khoang_buoc(theo_ma, b["next"], nut["join"])[1] == 0
                    and b.get("end") != "refuse" and truoc + sau == 0):
                ra.append(_luu_y("emptyBranch",
                                 f'Nhánh "{b.get("label", b["key"])}" không có bước nào, gửi là duyệt ngay.',
                                 nut["id"], b["key"]))
        if nut["kind"] != "condition":
            return
        thay: dict[str, str] = {}
        for b in nut["branches"]:
            if not b["active"]:
                continue
            trong = _dau_van(theo_ma, b["next"], nut["join"])
            van = f"{b.get('end', 'continue')}|{trong}"
            if van in thay and trong:
                ra.append(_luu_y("sameBranches", f'Nhánh "{thay[van]}" và "{b.get("label", b["key"])}" làm như nhau.',
                                 nut["id"], b["key"], {"other": thay[van]}))
            else:
                thay[van] = b["key"]

    def tham(tu, dung, truoc: int, sau: int):
        hien = tu
        for _ in range(500):
            if hien == dung:
                return
            nut = theo_ma.get(hien)
            if not nut or nut["kind"] == "end":
                return
            if nut["kind"] == "step":
                ke = theo_ma.get(nut["next"])
                if ke and ke["kind"] == "step" and nut["who"] == ke["who"]:
                    ra.append(_luu_y("twiceInRow", "Cùng những người đó duyệt hai bước liền nhau.", ke["id"],
                                     params={"previous": nut["id"]}))
                truoc += 1
                hien = nut["next"]
            elif nut["kind"] in ("condition", "parallel"):
                tiep = _sau_gop(theo_ma, nut)
                con = _khoang_buoc(theo_ma, tiep, dung)[0]
                canh_bao(nut, truoc, sau + con)
                for b in nut["branches"]:
                    tham(b["next"], nut["join"], truoc, sau + con)
                truoc += _khoang_ro(theo_ma, nut)[0]
                hien = tiep
            else:
                hien = nut["next"]

    tham("start", None, 0, 0)


def luu_duoc(loi: Iterable[Mapping]) -> bool:
    return not any(x["level"] == "error" for x in loi)


# =====================================================================================================
# Các bước của một lượt (đồ thị theo `after`)
# =====================================================================================================

DA_QUA = ("passed", "carried")


def truoc_cua(buoc: Mapping) -> list[int]:
    sau = buoc.get("after")
    if sau is not None:
        return list(sau)
    return [] if buoc["index"] == 0 else [buoc["index"] - 1]


def san_sang(buoc: list, i: int) -> bool:
    """Mọi đường vào bước `i` đã đi qua: đã duyệt, được mang sang, hoặc bỏ qua mà trước nó đã xong."""
    nho: dict[int, bool] = {}

    def xong(at: int) -> bool:
        if at in nho:
            return nho[at]
        if not 0 <= at < len(buoc):
            kq = True
        elif buoc[at]["status"] in DA_QUA:
            kq = True
        elif buoc[at]["status"] == "skipped":
            kq = all(xong(t) for t in truoc_cua(buoc[at]))
        else:
            kq = False
        nho[at] = kq
        return kq

    return all(xong(t) for t in truoc_cua(buoc[i]))


def gan_nhat_da_qua(buoc: list, i: int) -> list[int]:
    """Các bước đã qua ngay trước `i`, nhìn xuyên qua bước bị bỏ."""
    thay: set[int] = set()
    da_xet: set[int] = set()
    cho = truoc_cua(buoc[i])
    while cho:
        at = cho.pop()
        if at in da_xet or not 0 <= at < len(buoc):
            continue
        da_xet.add(at)
        if buoc[at]["status"] in DA_QUA:
            thay.add(at)
        elif buoc[at]["status"] == "skipped":
            cho += truoc_cua(buoc[at])
    return sorted(thay)


def to_tien(buoc: list, i: int) -> set[int]:
    kq: set[int] = set()
    cho = [i]
    while cho:
        for t in truoc_cua(buoc[cho.pop()]):
            if t not in kq:
                kq.add(t)
                cho.append(t)
    return kq


def hau_due(buoc: list, goc: Iterable[int]) -> set[int]:
    """Các bước đi sau một trong `goc`, gồm cả `goc`. `after` luôn trỏ ngược nên quét một lượt là đủ."""
    kq = set(goc)
    for b in buoc:
        if any(t in kq for t in truoc_cua(b)):
            kq.add(b["index"])
    return kq
