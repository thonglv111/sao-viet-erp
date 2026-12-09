"""Nạp bản APK mới khi deploy: `python -m app.nap_apk <đường dẫn tệp> <x.y.z>`.

Deploy staging tự build APK rồi chạy lệnh này trong container backend (spec app điện thoại, mục "Phát bản
tự động, không ô nhập"). Mã thoát 0 = thành công (hoặc phân hệ `app_dien_thoai` tắt: in một dòng, không ghi
gì); khác 0 = lỗi kèm lời tiếng Việt. Logic nằm ở `CauHinhApp.nap_apk`, file này chỉ đọc tệp và nối DB.
"""
from __future__ import annotations

import os
import sys

from .phan_he import APP_DIEN_THOAI, tat
from .services.app_cham_cong import MAX_APK_BYTES


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("Cách dùng: python -m app.nap_apk <đường dẫn tệp APK> <phiên bản x.y.z>")
        return 2
    duong_dan, phien_ban = args
    if tat(APP_DIEN_THOAI):
        print("Phân hệ app điện thoại đang tắt: bỏ qua, không nạp bản app.")
        return 0
    from .db import SessionLocal
    from .repositories.attendance_repo import AttendanceRepository
    from .repositories.audit_repo import AuditLogRepository
    from .services.app_cham_cong import CauHinhApp
    from .services.attendance_service import AttendanceValidationError

    if not os.path.isfile(duong_dan):
        print(f"LỖI: không thấy tệp {duong_dan}.")
        return 1
    if os.path.getsize(duong_dan) > MAX_APK_BYTES:
        print("LỖI: tệp APK quá lớn (tối đa 100 MB).")
        return 1
    with open(duong_dan, "rb") as f:
        data = f.read()
    db = SessionLocal()
    try:
        kq = CauHinhApp(AttendanceRepository(db), AuditLogRepository(db)).nap_apk(
            data=data, phien_ban=phien_ban)
    except AttendanceValidationError as exc:
        print(f"LỖI: {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001 — deploy cần lời rõ ràng + mã thoát khác 0
        print(f"LỖI khi nạp bản app: {exc}")
        return 1
    finally:
        db.close()
    print(f"Đã nạp bản app Android {kq['apk_phien_ban']} ({kq['apk_kich_thuoc']} byte); "
          f"phiên bản tối thiểu = {kq['phien_ban_toi_thieu']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
