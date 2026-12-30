"""Bài ghép 2 - luật hàng chờ, metadata, bước chung và migration dùng chung bảng cũ."""
from __future__ import annotations

from datetime import date, timedelta
from importlib import import_module

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.lsx import (
    TT_CHO_BO_SUNG,
    TT_DA_LAP_KE_HOACH,
    TT_DA_PHAT_HANH,
    TT_NHAP,
    TT_SAN_SANG,
)
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.document_sequence_repo import DocumentSequenceRepository
from app.services.bai_ghep_service import BaiGhepConflict, BaiGhepValidationError
from app.services.sequence_service import SequenceService

# Tái dùng fixture dựng đơn -> LSX thật của bộ Bài ghép hiện hữu; test mới chỉ tập trung vào luật BG2.
from tests.ho_tro_buoc_chung import gop_buoc
from tests.test_bai_ghep_service import (  # noqa: F401
    _hai_lsx_san_sang,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)


def _bg2_svc(db):
    service_mod = import_module("app.services.bai_ghep_2_service")
    repo_mod = import_module("app.repositories.bai_ghep_2_repo")
    return service_mod.BaiGhep2Service(
        db,
        repo_mod.BaiGhep2Repository(db),
        AuditLogRepository(db),
        SequenceService(DocumentSequenceRepository(db)),
    )


def test_bg2_nhan_lenh_ba_trang_thai_khong_can_giay_hay_buoc_in_va_chan_phan_con_lai(
    db, orders, lsx_svc, admin, customer,
):
    lsxs = _hai_lsx_san_sang(
        db, orders, lsx_svc, admin, customer,
        sl_them=(7_000, 6_000, 5_000, 4_000, 3_000, 2_000),
    )
    trang_thai = (
        TT_NHAP, TT_CHO_BO_SUNG, TT_SAN_SANG,
        TT_DA_LAP_KE_HOACH, TT_DA_PHAT_HANH, TT_NHAP, TT_NHAP, TT_NHAP,
    )
    for lsx, tt in zip(lsxs, trang_thai):
        lsx.trang_thai = tt

    # Giấy, khổ, màu, bước in không phải điều kiện vào bài.
    lsxs[0].quy_cach_json = {}
    lsxs[0].cong_doans.clear()
    # Hai cửa loại độc lập còn lại: đang giữ chỗ và ruột sách nhiều tay.
    lsxs[5].giu_cho_bat = True
    lsxs[6].quy_cach_json = {**(lsxs[6].quy_cach_json or {}), "so_trang": 32, "trang_moi_tay": 16}
    lsxs[7].quy_cach_json = {**(lsxs[7].quy_cach_json or {}), "so_trang": 16, "trang_moi_tay": 16}
    db.commit()

    svc = _bg2_svc(db)
    for khong_duoc in (lsxs[3], lsxs[4], lsxs[5]):   # đã xếp lịch, đã phát hành, đang giữ chỗ
        with pytest.raises((BaiGhepValidationError, BaiGhepConflict)):
            svc.tao(lsx_ids=[khong_duoc.id, lsxs[1].id], actor=admin)
        db.rollback()
    bg = svc.tao(lsx_ids=[lsxs[i].id for i in (7, 0, 2)], actor=admin)
    assert {tv.lsx_id for tv in bg.thanh_viens} == {lsxs[i].id for i in (7, 0, 2)}
    with pytest.raises(BaiGhepValidationError, match="là sách gấp tay, mỗi cuốn 2 tay"):
        svc.tao(lsx_ids=[lsxs[6].id, lsxs[1].id], actor=admin)


def test_tao_bg2_can_hai_lsx_khoi_tao_metadata_mot_lan_va_cho_sua(
    db, orders, lsx_svc, admin, customer,
):
    lsxs = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer, sl_them=(5_000,))
    lsxs[0].trang_thai = TT_NHAP
    lsxs[1].trang_thai = TT_CHO_BO_SUNG
    lsxs[2].trang_thai = TT_SAN_SANG
    lsxs[0].han_giao_khach = date.today() + timedelta(days=5)
    lsxs[1].han_giao_khach = date.today() + timedelta(days=2)
    lsxs[2].han_giao_khach = date.today() + timedelta(days=1)
    lsxs[1].is_rush = True
    db.commit()
    svc = _bg2_svc(db)

    with pytest.raises(BaiGhepValidationError, match="ít nhất 2"):
        svc.tao(lsx_ids=[lsxs[0].id], actor=admin)

    bg = svc.tao(lsx_ids=[lsxs[0].id, lsxs[1].id], actor=admin)
    assert bg.ten == f"Bài ghép {bg.ma}"
    # 08/11/2026 hạn SX nội bộ đã gỡ: bài không tự đặt hạn, chỉ ĐỌC ra hạn giao sớm nhất của lệnh con.
    assert bg.han_hoan_thanh_sx is None
    assert _bg2_svc(db).detail_dict(bg)["han_giao_khach"] == lsxs[1].han_giao_khach
    assert bg.is_rush is True
    assert bg.nguoi_phu_trach_id == admin.id
    assert _bg2_svc(db).detail_dict(bg)["nguoi_phu_trach_ten"] == admin.name

    custom_han = date.today() + timedelta(days=20)
    svc.sua(
        bai_ghep_id=bg.id,
        patch={
            "ten": "Bài gấp ca tối",
            "han_hoan_thanh_sx": custom_han,
            "is_rush": False,
            "nguoi_phu_trach_id": None,
        },
        actor=admin,
    )
    svc.them_thanh_vien(bai_ghep_id=bg.id, lsx_ids=[lsxs[2].id], actor=admin)
    sau_them = svc._get(bg.id)
    tv_moi = next(tv for tv in sau_them.thanh_viens if tv.lsx_id == lsxs[2].id)
    svc.bo_thanh_vien(bai_ghep_id=bg.id, thanh_vien_id=tv_moi.id, actor=admin)
    sau = svc._get(bg.id)

    # Gửi hạn SX khi sửa thì bị bỏ qua.
    assert (sau.ten, sau.han_hoan_thanh_sx, sau.is_rush, sau.nguoi_phu_trach_id) == (
        "Bài gấp ca tối", None, False, None,
    )


def test_gop_bg2_chi_ke_thua_nhan_dien_danh_muc_don_vi_va_thu_tu(
    db, orders, lsx_svc, admin, customer,
):
    lsxs = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    mau = sorted(lsx_svc.get(lsxs[0].id).cong_doans, key=lambda x: x.thu_tu)[0]
    mau.department_id = 123
    mau.may_id = 456
    mau.so_gio_ke_hoach = 4.5
    mau.ghi_chu = "Không được bê sang lượt chung"
    db.commit()

    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[l.id for l in lsxs], actor=admin)
    keys = [
        sorted(lsx_svc.get(l.id).cong_doans, key=lambda x: x.thu_tu)[0].step_key
        for l in lsxs
    ]
    gop_buoc(svc, bai_ghep_id=bg.id, step_keys=keys, actor=admin)
    chung = svc._buoc_chungs(svc._get(bg.id))[0]

    assert (chung.cong_doan_id, chung.ten, chung.nhom, chung.loai_buoc) == (
        mau.cong_doan_id, mau.ten, mau.nhom, mau.loai_buoc,
    )
    assert (chung.don_vi_vao, chung.don_vi_ra, chung.thu_tu) == (
        mau.don_vi_vao, mau.don_vi_ra, mau.thu_tu,
    )
    # Máy không bê của lệnh mẫu (456): lượt chung nhận máy mặc định của công đoạn. Bộ phận chỉ điền
    # khi mọi lệnh cùng một bộ phận; ở đây hai lệnh khác nhau nên để trống cho người chọn.
    from app.models.cong_doan import CongDoan

    assert chung.may_id == db.get(CongDoan, mau.cong_doan_id).may_lam_duoc[0].may_id != 456
    assert chung.department_id is None
    # Số giờ kế hoạch là số của TỪNG lệnh — lượt chung khai lại từ 0, không bê của lệnh mẫu.
    assert float(chung.so_gio_ke_hoach) == 0
    assert chung.ghi_chu is None
    assert list(chung.vat_tus) == []


def test_muc_gop_rong_khi_lech_kieu_in(db, orders, lsx_svc, admin, customer):
    a, b = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    bg_svc = _bg2_svc(db)
    bg = bg_svc.tao(lsx_ids=[a.id, b.id], actor=admin)
    created = bg_svc._get(bg.id)
    lsx_map = bg_svc._lsx_map(created)
    lsx_map[a.id].quy_cach_json = {**(lsx_map[a.id].quy_cach_json or {}), "quy_cach_in": "mot_mat"}
    lsx_map[b.id].quy_cach_json = {**(lsx_map[b.id].quy_cach_json or {}), "quy_cach_in": "tu_tro"}
    db.commit()
    created = bg_svc._get(bg.id)
    lsx_map = bg_svc._lsx_map(created)
    assert bg_svc.muc_gop(created, lsx_map) == {}


def test_bai_dang_giu_cho_chan_doi_cau_truc_vat_tu_nhung_khong_chan_metadata(
    db, orders, lsx_svc, admin, customer,
):
    lsxs = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[l.id for l in lsxs], actor=admin)
    keys = [
        sorted(lsx_svc.get(l.id).cong_doans, key=lambda x: x.thu_tu)[0].step_key
        for l in lsxs
    ]
    bg.giu_cho_bat = True
    db.commit()

    with pytest.raises(BaiGhepConflict, match="đang giữ hàng"):
        svc.sua(bai_ghep_id=bg.id, patch={"giay_id": 999}, actor=admin)

    # Tên/hạn/gấp/phụ trách/ghi chú không đổi lượng vật tư nên vẫn sửa được khi đang giữ.
    svc.sua(
        bai_ghep_id=bg.id,
        patch={"ten": "Tên khi đang giữ", "is_rush": True, "ghi_chu": "metadata thuần"},
        actor=admin,
    )

    bg = svc._get(bg.id)
    bg.giu_cho_bat = False
    db.commit()
    gop_buoc(svc, bai_ghep_id=bg.id, step_keys=keys, actor=admin)
    chung = svc._buoc_chungs(svc._get(bg.id))[0]
    bg = svc._get(bg.id)
    bg.giu_cho_bat = True
    db.commit()

    with pytest.raises(BaiGhepConflict, match="đang giữ hàng"):
        svc.lap_ke_hoach_buoc_chung(
            bai_ghep_id=bg.id,
            gang_step_key=chung.step_key,
            patch={"vat_tus": []},
            actor=admin,
        )

    sau = svc._get(bg.id)
    assert (sau.ten, sau.is_rush, sau.ghi_chu) == (
        "Tên khi đang giữ", True, "metadata thuần",
    )


def test_da_phat_hanh_khoa_mutation_xoa_va_khong_duoc_keo_nguoc_trang_thai(
    db, orders, lsx_svc, admin, customer,
):
    lsxs = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[l.id for l in lsxs], actor=admin)
    bg.trang_thai = TT_DA_PHAT_HANH
    db.commit()

    with pytest.raises(BaiGhepConflict, match="phát hành"):
        svc.sua(bai_ghep_id=bg.id, patch={"ten": "Không được sửa"}, actor=admin)
    with pytest.raises(BaiGhepConflict, match="phát hành"):
        svc.xoa(bai_ghep_id=bg.id, actor=admin)
    with pytest.raises(BaiGhepConflict, match="phát hành"):
        svc.set_trang_thai(bai_ghep_id=bg.id, trang_thai=TT_NHAP, actor=admin)


def test_sua_thanh_vien_ghi_audit_va_race_unique_duoc_map_conflict(
    db, orders, lsx_svc, admin, customer, monkeypatch,
):
    lsxs = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[l.id for l in lsxs], actor=admin)
    tv = bg.thanh_viens[0]

    svc.sua_thanh_vien(
        bai_ghep_id=bg.id, thanh_vien_id=tv.id, so_con_tren_to=3, actor=admin,
    )
    assert any(
        row.action == "sua_thanh_vien"
        for row in AuditLogRepository(db).list_by_target(f"bai_ghep:{bg.id}")
    )

    # Mô phỏng cửa sổ hai request cùng qua pre-check rồi DB unique mới là nơi phân xử.
    svc2 = _bg2_svc(db)
    monkeypatch.setattr(
        svc2.repo,
        "add",
        lambda _bg: (_ for _ in ()).throw(IntegrityError("unique lsx_id", {}, Exception())),
    )
    with pytest.raises(BaiGhepConflict, match="bài ghép khác"):
        svc2.tao(lsx_ids=[l.id for l in lsxs], actor=admin)
    assert db.is_active


def _legacy_db(*, duplicate_member: bool = False) -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    session = Session(engine)
    session.execute(text(
        "CREATE TABLE bai_ghep (id INTEGER PRIMARY KEY, ma VARCHAR(30) NOT NULL, created_by INTEGER)"
    ))
    session.execute(text(
        "CREATE TABLE lsx (id INTEGER PRIMARY KEY, han_hoan_thanh_sx DATE, "
        "is_rush BOOLEAN NOT NULL DEFAULT FALSE)"
    ))
    session.execute(text(
        "CREATE TABLE bai_ghep_thanh_vien (id INTEGER PRIMARY KEY, bai_ghep_id INTEGER NOT NULL, "
        "lsx_id INTEGER NOT NULL)"
    ))
    session.execute(text("INSERT INTO bai_ghep VALUES (1, 'GB26-0001', 9)"))
    session.execute(text(
        "INSERT INTO lsx VALUES (10, '2026-09-20', FALSE), (11, '2026-09-05', TRUE)"
    ))
    session.execute(text("INSERT INTO bai_ghep_thanh_vien VALUES (1, 1, 10), (2, 1, 11)"))
    if duplicate_member:
        session.execute(text("INSERT INTO bai_ghep_thanh_vien VALUES (3, 1, 10)"))
    session.commit()
    return session


def test_migration_bg2_backfill_idempotent_va_tao_unique_lsx_id():
    db = _legacy_db()
    migrate = import_module("app.db_migrations")._migrate_bai_ghep_2

    migrate(db)
    migrate(db)

    row = db.execute(text(
        "SELECT ten, han_hoan_thanh_sx, is_rush, nguoi_phu_trach_id FROM bai_ghep WHERE id = 1"
    )).one()
    assert tuple(row) == ("Bài ghép GB26-0001", "2026-09-05", 1, 9)
    assert {"ten", "han_hoan_thanh_sx", "is_rush", "nguoi_phu_trach_id"} <= {
        c["name"] for c in inspect(db.get_bind()).get_columns("bai_ghep")
    }
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO bai_ghep_thanh_vien VALUES (4, 2, 10)"))


def test_migration_bg2_khong_bat_lai_co_gap_nguoi_dung_da_tat():
    """Retry migration KHÔNG được đè metadata người lập kế hoạch đã sửa.

    `is_rush` sinh ra từ thành viên, nhưng sau đó là ô người dùng bấm được: bài gồm một lệnh gấp
    mà cả bài vẫn chạy kịp thì họ tắt cờ. Cột thêm kèm DEFAULT FALSE nên "đã tắt" và "chưa
    backfill" cùng là FALSE — chỉ lượt tạo cột mới được phép suy lại.
    """
    db = _legacy_db()
    migrate = import_module("app.db_migrations")._migrate_bai_ghep_2

    migrate(db)
    assert db.execute(text("SELECT is_rush FROM bai_ghep WHERE id = 1")).scalar_one() == 1

    db.execute(text("UPDATE bai_ghep SET is_rush = FALSE WHERE id = 1"))
    db.commit()
    migrate(db)

    assert db.execute(text("SELECT is_rush FROM bai_ghep WHERE id = 1")).scalar_one() == 0


def test_migration_bg2_bao_ro_data_trung_va_khong_tu_xoa():
    db = _legacy_db(duplicate_member=True)
    migrate = import_module("app.db_migrations")._migrate_bai_ghep_2

    with pytest.raises(RuntimeError, match=r"lsx_id=10.*2"):
        migrate(db)

    assert db.execute(text(
        "SELECT COUNT(*) FROM bai_ghep_thanh_vien WHERE lsx_id = 10"
    )).scalar_one() == 2
    # Duplicate phải được phát hiện trước mọi ALTER/backfill để retry không ở trạng thái nửa vời.
    assert "ten" not in {c["name"] for c in inspect(db.get_bind()).get_columns("bai_ghep")}


def test_gop_dien_may_cho_luot_chung(db, orders, lsx_svc, admin, customer):
    """Lượt chạy chung không ra đời trống máy (12/10/2026): các bước gộp cùng một máy ⇒ giữ máy đó;
    khác máy ⇒ máy mặc định của công đoạn (máy còn dùng đứng đầu danh sách)."""
    from app.models.cong_doan import CongDoan, CongDoanMay
    from app.models.may_thiet_bi import MayThietBi, MayTo

    a, b = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[a.id, b.id], actor=admin)
    lsx_map = svc._lsx_map(svc._get(bg.id))
    sa = next(cd for cd in lsx_map[a.id].cong_doans if cd.loai_buoc == "may")
    sb = next(cd for cd in lsx_map[b.id].cong_doans if cd.cong_doan_id == sa.cong_doan_id)
    m1 = MayThietBi(ma="T-M1", ten="Máy một", loai_may="Máy thử", toc_do=1,
                    don_vi_toc_do="to_gio", active=True)
    m2 = MayThietBi(ma="T-M2", ten="Máy hai", loai_may="Máy thử", toc_do=1,
                    don_vi_toc_do="to_gio", active=True)
    db.add_all([m1, m2])
    db.flush()
    cd = db.get(CongDoan, sa.cong_doan_id)
    for d in cd.department_ids:   # máy thuộc tổ của công đoạn (mg 0435)
        db.add_all([MayTo(may_id=m1.id, department_id=d), MayTo(may_id=m2.id, department_id=d)])
    cd.may_khai.clear()
    db.flush()
    cd.may_khai.append(CongDoanMay(may_id=m2.id, thu_tu=0))
    cd.may_khai.append(CongDoanMay(may_id=m1.id, thu_tu=1))
    sa.may_id, sb.may_id = m1.id, None
    db.commit()

    gop_buoc(svc, bai_ghep_id=bg.id, step_keys=[sa.step_key, sb.step_key], actor=admin)
    chung = svc._buoc_chungs(svc._get(bg.id))[0]
    assert chung.may_id == m2.id, "khác máy ⇒ máy đầu danh sách của công đoạn"

    db.delete(chung)
    sb.may_id = m1.id
    db.commit()
    gop_buoc(svc, bai_ghep_id=bg.id, step_keys=[sa.step_key, sb.step_key], actor=admin)
    chung = svc._buoc_chungs(svc._get(bg.id))[0]
    assert chung.may_id == m1.id, "các bước cùng một máy ⇒ lượt chung giữ máy đó"


@pytest.mark.parametrize("tt", [TT_DA_LAP_KE_HOACH, TT_DA_PHAT_HANH])
def test_bai_da_chot_may_chu_chan_bo_lenh_va_xoa(db, orders, lsx_svc, admin, customer, tt):
    """Bài đã lập kế hoạch / đã phát hành: máy chủ chặn Bỏ lệnh và Xóa (UI khoá theo `baiDaChot`)."""
    lsxs = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[l.id for l in lsxs], actor=admin)
    tv_id = svc._get(bg.id).thanh_viens[0].id
    bg.trang_thai = tt
    db.commit()

    with pytest.raises(BaiGhepConflict, match="trước khi sửa"):
        svc.bo_thanh_vien(bai_ghep_id=bg.id, thanh_vien_id=tv_id, actor=admin)
    with pytest.raises(BaiGhepConflict, match="trước khi sửa"):
        svc.xoa(bai_ghep_id=bg.id, actor=admin)
    assert len(svc._get(bg.id).thanh_viens) == 2


def test_lenh_trong_bai_noi_so_to_va_may_cua_bai_go_ra_ve_so_rieng(
    db, orders, lsx_svc, admin, customer,
):
    """Màn lệnh nói số tờ + máy của BÀI (máy nằm ở bước in chung, không ở cột cũ `bai_ghep.may_id`);
    số kế hoạch riêng của lệnh trong DB không đổi, gỡ khỏi bài thì khối `bai_ghep` biến mất."""
    from app.models.may_thiet_bi import MayThietBi

    a, b = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    so_to_rieng = (a.so_to_ke_hoach, b.so_to_ke_hoach)
    svc = _bg2_svc(db)
    bg = svc.tao(lsx_ids=[a.id, b.id], actor=admin)
    lsx_map = svc._lsx_map(svc._get(bg.id))
    sa = next(cd for cd in lsx_map[a.id].cong_doans if cd.nhom == "print" and cd.loai_buoc == "may")
    sb = next(cd for cd in lsx_map[b.id].cong_doans if cd.cong_doan_id == sa.cong_doan_id)
    gop_buoc(svc, bai_ghep_id=bg.id, step_keys=[sa.step_key, sb.step_key], actor=admin)
    chung = next(c for c in svc._buoc_chungs(svc._get(bg.id)) if c.nhom == "print")
    may = MayThietBi(ma="T-BG", ten="Máy của bài", loai_may="Máy thử", toc_do=1,
                     don_vi_toc_do="to_gio", active=True)
    db.add(may)
    db.flush()
    chung.may_id = may.id
    db.commit()

    kh = lsx_svc._bai_ghep_dict(db.get(type(a), a.id))
    assert kh["may_ten"] == "Máy của bài" and kh["may_id"] == may.id
    so_to = svc.tinh_so_to(svc._get(bg.id), svc._lsx_map(svc._get(bg.id)))
    assert kh["so_to_tot"] == so_to["so_to_tot"] > 0
    assert kh["to_nguyen_can"] == so_to["to_nguyen_can"] > 0
    assert kh["so_con_tren_to"] == svc._get(bg.id).thanh_viens[0].so_con_tren_to
    assert (a.so_to_ke_hoach, b.so_to_ke_hoach) == so_to_rieng, "số kế hoạch riêng của lệnh giữ nguyên"

    tv_a = next(t for t in svc._get(bg.id).thanh_viens if t.lsx_id == a.id)
    svc.bo_thanh_vien(bai_ghep_id=bg.id, thanh_vien_id=tv_a.id, actor=admin)
    assert lsx_svc._bai_ghep_dict(db.get(type(a), a.id)) is None
