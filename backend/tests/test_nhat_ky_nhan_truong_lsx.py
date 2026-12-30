"""Câu "Sửa lệnh …" trong Nhật ký phải ghi tên tiếng Việt, không in tên cột."""
from app.audit_registry import nhan_truong_lsx
from app.schemas.lsx import LsxUpdateIn


def test_doi_ten_cot_sang_tieng_viet():
    assert nhan_truong_lsx(["is_rush", "ghi_chu"]) == "hàng gấp, ghi chú kế hoạch"


def test_nhieu_cot_quy_cach_gop_mot_lan():
    assert nhan_truong_lsx(["so_con", "quy_cach.so_mau", "quy_cach.so_kem"]) == "con trên tờ, quy cách"


def test_cot_sua_duoc_nao_cung_co_nhan():
    # `quy_cach` ghi theo từng khoá con; hai mốc số tờ máy chủ không nhận từ client.
    cot = set(LsxUpdateIn.model_fields) - {"quy_cach", "so_to_ke_hoach", "so_to_nguyen"}
    assert all(nhan_truong_lsx([c]) != c for c in cot)
