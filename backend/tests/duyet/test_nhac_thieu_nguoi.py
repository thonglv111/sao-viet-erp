"""Nhắc trước ở màn Quy trình duyệt: bước nào đang không ra người duyệt, thiếu gì, khai ở đâu."""
from sqlalchemy import event, select

from app.db import SessionLocal, engine
from app.models.department import Department
from app.models.role import Role
from app.models.user import User

from test_api import LOAI, PHONG, _goi, w  # noqa: F401  (w là fixture)


def _so_do(*who, khi_trong="error"):
    nodes = [{"id": "start", "kind": "start", "next": "s0"}]
    for i, nguon in enumerate(who):
        nodes.append({"id": f"s{i}", "kind": "step", "title": f"Bước {i + 1}",
                      "next": f"s{i + 1}" if i + 1 < len(who) else "end", "who": nguon, "whenEmpty": khi_trong})
    return {"schema": 2, "nodes": [*nodes, {"id": "end", "kind": "end"}]}


TRUONG = [{"kind": "head", "level": 1}]


def _nhac(w, so_do, h=None, ma=200):
    return _goi(w, "POST", f"/types/{LOAI}/vacancies", h or w.h_qt, ma, json={"definition": so_do})


def _sua(ham):
    db = SessionLocal()
    try:
        ra = ham(db)
        db.commit()
        return ra
    finally:
        db.close()


def _khai_truong(w, uid):
    _sua(lambda db: setattr(db.get(Department, w.phong), "head_user_id", uid))


def test_don_vi_chua_khai_truong_thi_nhac_khai_xong_thi_het(w):
    ra = _nhac(w, _so_do(TRUONG))
    assert [(x["node"], x["skip"]) for x in ra] == [("s0", False)]
    assert PHONG in ra[0]["message"] and "chưa có trưởng" in ra[0]["message"] and "màn Phòng ban" in ra[0]["message"]

    _khai_truong(w, w.a)
    assert all(PHONG not in x["message"] for x in _nhac(w, _so_do(TRUONG)))


def test_truong_bi_khoa_coi_nhu_chua_co(w):
    _khai_truong(w, w.a)
    _sua(lambda db: setattr(db.get(User, w.a), "is_active", False))
    assert PHONG in _nhac(w, _so_do(TRUONG))[0]["message"]


def test_nhieu_don_vi_thieu_thi_ke_vai_ten_roi_con_lai(w):
    def them(db):
        for i in range(5):
            p = Department(name=f"Tổ thiếu {i}", code=f"TT{i}")
            db.add(p)
            db.flush()
            db.add(User(username=f"thieu{i}", name=f"Người {i}", password_hash="x", department_id=p.id))

    _sua(them)
    cau = _nhac(w, _so_do(TRUONG))[0]["message"]
    assert " đơn vị nữa" in cau and cau.count("Tổ thiếu") <= 3


def test_vai_chua_co_nguoi_va_buoc_bo_qua(w):
    def them(db):
        r = Role(name="Kiểm soát viên", department_id=w.phong)
        db.add(r)
        db.flush()
        return r.id

    vai = str(_sua(them))
    ra = _nhac(w, _so_do([{"kind": "role", "role": vai}], khi_trong="skip"))
    assert ra[0]["skip"] is True
    assert "Vai Kiểm soát viên chưa có người" in ra[0]["message"] and "màn Phòng ban, tab Nhân sự" in ra[0]["message"]
    assert "Bước này sẽ được bỏ qua" in ra[0]["message"]

    _sua(lambda db: setattr(db.get(User, w.a), "role_id", int(vai)))
    assert _nhac(w, _so_do([{"kind": "role", "role": vai}])) == []


def test_con_mot_nguon_ra_nguoi_thi_khong_nhac(w):
    assert _nhac(w, _so_do([*TRUONG, {"kind": "user", "userIds": [str(w.a)]}])) == []
    # Người theo ô của phiếu thì phải có phiếu mới biết.
    assert _nhac(w, _so_do([{"kind": "field", "field": "phu_trach"}])) == []
    # Bước đang dựng dở (chưa chọn ai) không làm hỏng lượt tính.
    assert _nhac(w, _so_do([])) == []


def test_can_quyen_xem_quy_trinh(w):
    _nhac(w, _so_do(TRUONG), w.h_lap, 403)


def test_so_cau_doc_khong_tang_theo_so_buoc(w):
    def dem(so_buoc):
        cau = []

        def ghi(*_a):
            cau.append(1)

        event.listen(engine, "before_cursor_execute", ghi)
        try:
            assert len(_nhac(w, _so_do(*[TRUONG] * so_buoc))) == so_buoc
        finally:
            event.remove(engine, "before_cursor_execute", ghi)
        return len(cau)

    assert dem(1) == dem(8)
