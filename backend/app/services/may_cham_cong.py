"""Máy chấm công — chặn chấm công hộ (spec 2026-12-04-may-cham-cong-design).

Lượt chấm GPS chỉ nhận từ trình duyệt là máy `dang_dung` của chính nhân viên, nhận diện bằng cookie
HttpOnly `cham_cong_may` (mã ngẫu nhiên 32 byte, DB chỉ giữ SHA-256). Luật luôn bật (đợt 2, 05/12/2026):
lần chấm đầu tự nhận máy, máy khác thì tự gửi yêu cầu đổi máy, trùng vân tay thì giữ lại chờ duyệt.
Luật nằm ở đây; truy vấn DB nằm ở `AttendanceRepository`. `AttendanceService` giữ một `MayChamCong`
(thuộc tính `may`) để `check`/`my_status` áp luật.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from ..models.attendance import (
    DEV_CHO_DUYET,
    DEV_DANG_DUNG,
    DEV_HUY,
    DEV_THU_HOI,
    DEV_TU_CHOI,
    LOAI_APP,
    LOAI_WEB,
)
from ..phan_he import APP_DIEN_THOAI, tat
from .rbac_service import AuthorizationService
from .app_cham_cong import ThongTinApp, la_ua_dien_thoai, phien_ban_nho_hon
from ..repositories.duyet_repo import DuyetRepository
from ..repositories.rbac_repo import RoleRepository
from .duyet import may as duyet_may
from .duyet import thong_bao as duyet_tin
from .duyet.dang_ky import LoiDuyet
from .duyet.loai import _don_nhan_su as don_duyet

COOKIE_MAY = "cham_cong_may"
COOKIE_PATH = "/api/attendance"
COOKIE_MAX_AGE = 400 * 24 * 3600

TRANG_THAI_LOC = ("cho_duyet", "dang_dung", "all")

# Ghi chú do luật J ghi (app chấm công 05/12/2026): `tu_chuyen` của DeviceOut suy ra từ ghi chú này.
GHI_CHU_TU_CHUYEN = "Tự chuyển sang app"
GHI_CHU_MAY_WEB_CU = "Chuyển sang app"

LOI_APP_CU = "Bản app đã cũ. Hãy tải bản mới."
LOI_THIEU_MA = "App không đọc được mã điện thoại. Cài lại app."
LOI_GPS_GIA = "Điện thoại đang dùng vị trí giả. Tắt ứng dụng giả vị trí rồi chấm lại."
LOI_DIEN_THOAI_CUA_NGUOI_KHAC = ("Điện thoại này đang là máy chấm công của người khác. "
                                 "Hãy chấm công trên điện thoại của bạn.")


def bam_ma(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def sinh_ma() -> str:
    return secrets.token_urlsafe(32)


def ten_may_tu_ua(ua: str | None) -> str:
    """"Chrome trên Android", "Safari trên iPhone"… đọc từ User-Agent; không nhận ra thì
    "Trình duyệt không rõ". Thứ tự kiểm quan trọng: Cốc Cốc/Edge/Zalo đều giả danh Chrome."""
    s = ua or ""
    low = s.lower()
    if "zalo" in low:
        trinh_duyet = "Zalo"
    elif "coc_coc" in low or "coccoc" in low:
        trinh_duyet = "Cốc Cốc"
    elif "edg/" in low or "edga/" in low or "edgios/" in low or "edge/" in low:
        trinh_duyet = "Edge"
    elif "opr/" in low or "opera" in low:
        trinh_duyet = "Opera"
    elif "samsungbrowser" in low:
        trinh_duyet = "Samsung Internet"
    elif "firefox/" in low or "fxios" in low:
        trinh_duyet = "Firefox"
    elif "crios" in low or "chrome/" in low:
        trinh_duyet = "Chrome"
    elif "safari/" in low:
        trinh_duyet = "Safari"
    else:
        return "Trình duyệt không rõ"
    if "android" in low:
        he = "Android"
    elif "iphone" in low:
        he = "iPhone"
    elif "ipad" in low:
        he = "iPad"
    elif "windows" in low:
        he = "Windows"
    elif "macintosh" in low or "mac os x" in low:
        he = "Mac"
    elif "cros" in low:
        he = "ChromeOS"
    elif "linux" in low:
        he = "Linux"
    else:
        he = None
    return f"{trinh_duyet} trên {he}" if he else trinh_duyet


def ten_may_app(he_dieu_hanh: str | None) -> str:
    return {"android": "App trên Android", "ios": "App trên iPhone"}.get(
        he_dieu_hanh or "", "App")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MayChamCong:
    def __init__(self, svc) -> None:
        # `svc` là AttendanceService: dùng lại kho dữ liệu, phạm vi, nhật ký và các lỗi chung.
        self.svc = svc
        self.repo = svc.attendance
        self.employees = svc.employees
        self.audit = svc.audit

    # --- trạng thái của trình duyệt hiện tại --------------------------------------

    def _may_cua(self, emp, token: str | None):
        """(máy khớp cookie hoặc None, máy đang dùng của `emp` hoặc None)."""
        dev = self.repo.get_device_by_hash(bam_ma(token)) if token else None
        dang = self.repo.devices_of_employee(emp.id, DEV_DANG_DUNG)
        return dev, (dang[0] if dang else None)

    def _may_hien_tai(self, emp, token: str | None, app: ThongTinApp | None):
        """(máy quyết định trạng thái của lượt này hoặc None, `cai_lai`).

        Web: máy khớp cookie. App (luật H, I): cookie là máy `dang_dung` của chính mình chỉ tính khi đó
        là máy app đúng mã điện thoại này (cookie là máy web của mình thì bỏ qua để luật J/C xét); không
        có máy nào từ cookie thì tra theo mã điện thoại: máy của NGƯỜI KHÁC thắng, rồi máy `cho_duyet`,
        rồi máy `dang_dung` của chính mình (`cai_lai=True`: cookie mất, nhận lại bằng mã máy)."""
        dev, _ = self._may_cua(emp, token)
        if (dev is not None and app is not None and dev.employee_id == emp.id
                and dev.trang_thai == DEV_DANG_DUNG
                and not (dev.loai == LOAI_APP and dev.ma_thiet_bi == app.ma)):
            dev = None
        if dev is not None and dev.trang_thai in (DEV_CHO_DUYET, DEV_DANG_DUNG):
            return dev, False
        if app is not None and app.ma:
            theo_ma = self.repo.may_theo_ma_thiet_bi(app.ma)
            khac = [d for d in theo_ma if d.employee_id != emp.id]
            if khac:
                return khac[0], False
            cua_minh = sorted((d for d in theo_ma if d.employee_id == emp.id),
                              key=lambda d: d.trang_thai != DEV_DANG_DUNG)
            if cua_minh:
                return cua_minh[0], cua_minh[0].trang_thai == DEV_DANG_DUNG
        return dev, False

    def phan_loai(self, emp, dev) -> str:
        """`trang_thai_may_nay` của trình duyệt này đối với `emp`:
        `dang_dung` | `chua_co_may` (chấm sẽ tự nhận) | `can_duyet` (chấm sẽ gửi yêu cầu đổi máy) |
        `cho_duyet` | `cua_nguoi_khac`. Cookie là máy đã `tu_choi`/`huy`/`thu_hoi` (của mình hay của
        ai) hay không khớp máy nào thì không nói lên điều gì, xét theo việc người đó ĐANG có máy dùng không
        (máy bị thu hồi thì như chưa có máy, chủ dự án chốt 06/12/2026)."""
        if dev is not None:
            if dev.employee_id != emp.id:
                if dev.trang_thai in (DEV_CHO_DUYET, DEV_DANG_DUNG):
                    return "cua_nguoi_khac"
            elif dev.trang_thai in (DEV_DANG_DUNG, DEV_CHO_DUYET):
                return dev.trang_thai
        return "can_duyet" if self.repo.devices_of_employee(emp.id, DEV_DANG_DUNG) else "chua_co_may"

    @staticmethod
    def ly_do_chan(trang_thai: str, *, app: bool = False) -> str | None:
        """Lý do khoá nút chấm — chỉ hai trạng thái khoá. Còn lại bấm được (tự nhận / gửi yêu cầu)."""
        if trang_thai == DEV_CHO_DUYET:
            return "Máy này đang chờ duyệt. Chờ người duyệt xong mới chấm công được."
        if trang_thai == "cua_nguoi_khac":
            return (LOI_DIEN_THOAI_CUA_NGUOI_KHAC if app else
                    "Máy này đang là máy chấm công của người khác. Hãy chấm công trên máy của bạn.")
        return None

    def ly_do_chan_dau(self, app: ThongTinApp | None) -> str | None:
        """Luật M (app quá cũ, thiếu mã điện thoại) — kiểm tra đứng đầu `POST /check`, cũng khoá nút ở
        `GET /me/status`."""
        if app is None:
            return None
        if phien_ban_nho_hon(app.phien_ban, self.svc.app_cfg.hien_tai().phien_ban_toi_thieu):
            return LOI_APP_CU
        if not app.ma:
            return LOI_THIEU_MA
        return None

    def web_trung_may_app(self, emp, app: ThongTinApp | None, van_tay: str | None) -> bool:
        """Luật K: lượt WEB (không header app) mà vân tay trùng máy loại `app` `dang_dung`/`cho_duyet` của
        NGƯỜI KHÁC ⇒ coi như máy của người khác (trạng thái `cua_nguoi_khac`, lời của luật E). Xét mọi lượt
        web, kể cả máy web đã duyệt. Trùng máy app của chính mình hay máy web của người khác thì không
        (máy web trùng web vẫn theo luật D). Phân hệ `app_dien_thoai` tắt thì không áp."""
        if app is not None or not van_tay or tat(APP_DIEN_THOAI):
            return False
        return any(d.loai == LOAI_APP
                   for d, _ in self.repo.may_trung_van_tay(van_tay, tru_employee_id=emp.id))

    def kiem_gps_gia(self, *, user, emp, app: ThongTinApp | None, gps_gia: bool,
                     latitude, longitude) -> None:
        """Luật L: app báo vị trí giả ⇒ từ chối trước mọi kiểm tra khác, ghi nhật ký, không tạo gì.
        Cờ từ web bị bỏ qua."""
        if app is None or not gps_gia:
            return
        self.audit.create(actor_user_id=user.id, action="fake_gps_attempt",
                          target=f"employee:{emp.id}",
                          detail=f"{emp.code} {latitude},{longitude} ({app.he_dieu_hanh or '?'} {app.phien_ban})")
        raise self.svc_loi(LOI_GPS_GIA)

    def kiem_cho_cham(self, emp, token: str | None, app: ThongTinApp | None = None):
        """Chặn sớm (luật E và H, 400, không tạo gì): cookie hoặc mã điện thoại là máy `cho_duyet`/`dang_dung`
        của người khác, hoặc là yêu cầu `cho_duyet` của chính mình. Trả `(máy, cai_lai)`: máy `dang_dung`
        của chính `emp` khớp cookie (hoặc khớp mã điện thoại khi `cai_lai=True`, luật I), hoặc
        `(None, False)` (chưa có máy hợp lệ — `chon_may_de_ghi` quyết định tự nhận hay gửi yêu cầu)."""
        dev, cai_lai = self._may_hien_tai(emp, token, app)
        if dev is None:
            return None, False
        if dev.employee_id == emp.id:
            if dev.trang_thai == DEV_DANG_DUNG:
                return dev, cai_lai
            if dev.trang_thai == DEV_CHO_DUYET:
                raise self.svc_loi(self.ly_do_chan(DEV_CHO_DUYET))
        elif dev.trang_thai in (DEV_CHO_DUYET, DEV_DANG_DUNG):
            raise self.svc_loi(self.ly_do_chan("cua_nguoi_khac", app=app is not None))
        return None, False

    def svc_loi(self, msg: str) -> Exception:
        from .attendance_service import AttendanceValidationError
        return AttendanceValidationError(msg)

    def ghi_nhan_dung(self, dev, van_tay: str | None = None, app: ThongTinApp | None = None) -> None:
        """Lượt chấm thành công bằng máy này: cập nhật lần dùng cuối, điền vân tay nếu máy chưa có,
        và (máy app) phiên bản app đang dùng."""
        fields = {"last_used_at": _now()}
        if van_tay and not dev.van_tay:
            fields["van_tay"] = van_tay
        if app is not None and dev.loai == LOAI_APP:
            fields["phien_ban_app"] = app.phien_ban
            if app.he_dieu_hanh:
                fields["he_dieu_hanh"] = app.he_dieu_hanh
        self.repo.update_device(dev, **fields)

    @staticmethod
    def _truong_loai(app: ThongTinApp | None, ua: str) -> dict:
        """Cột riêng của loại máy + tên máy cho dòng sắp tạo."""
        if app is None:
            return {"loai": LOAI_WEB, "ten_may": ten_may_tu_ua(ua)}
        return {"loai": LOAI_APP, "ten_may": ten_may_app(app.he_dieu_hanh),
                "he_dieu_hanh": app.he_dieu_hanh, "ma_thiet_bi": app.ma,
                "phien_ban_app": app.phien_ban}

    def chon_may_de_ghi(self, *, user, emp, may, van_tay: str | None, user_agent: str | None,
                        app: ThongTinApp | None = None, cai_lai: bool = False) -> dict:
        """Gọi NGAY TRƯỚC khi ghi lượt chấm (đã qua kiểm tra giờ/ca, toạ độ, sai số, trong vùng).

        `may` = máy `dang_dung` của chính `emp` khớp cookie (hoặc khớp mã điện thoại khi `cai_lai`; None
        nếu chưa có). Thứ tự luật: I, J, rồi B, C, D. Trả một trong:
        - `{"may": máy, "cookie_token": None}`: ghi lượt chấm bằng máy này (đã hợp lệ, hoặc vừa tự nhận /
          tự chuyển / nhận lại); `cookie_token` có giá trị khi vừa cấp mã mới (router đặt cookie).
        - `{"giu": {...}}`: KHÔNG ghi lượt chấm; đã tạo yêu cầu `cho_duyet` (luật C, hoặc D khi trùng vân tay).
        Vân tay CHỈ dùng để giữ lại chờ duyệt (và điều kiện của luật J), không bao giờ để cho phép chấm."""
        if may is not None and cai_lai:
            return self._nhan_lai(user=user, emp=emp, may=may)
        if may is not None:
            return {"may": may, "cookie_token": None}
        ua = (user_agent or "").strip()
        now = _now()
        if app is not None:
            chuyen = self._thu_chuyen_sang_app(user=user, emp=emp, app=app, van_tay=van_tay, now=now)
            if chuyen is not None:
                return chuyen
        # Không có máy đang dùng (chưa từng có, hoặc máy cũ đã bị thu hồi) ⇒ tự nhận như lần đầu (luật B).
        dang = self.repo.devices_of_employee(emp.id, DEV_DANG_DUNG)
        if not dang:
            trung = self.repo.may_trung_van_tay(van_tay, tru_employee_id=emp.id) if van_tay else []
            if not trung:
                return self._tu_nhan(user=user, emp=emp, ua=ua, van_tay=van_tay, now=now, app=app)
            thong_bao = "Máy này cần người duyệt xác nhận trước khi chấm. Đã gửi yêu cầu, chờ duyệt."
            ghi_chu = "trùng vân tay"
        else:
            thong_bao = (f"Máy chấm công của bạn là \"{dang[0].ten_may}\". "
                         "Đã gửi yêu cầu đổi sang máy này, chờ duyệt.")
            ghi_chu = ""
        # Mỗi người tối đa MỘT yêu cầu chờ: yêu cầu cũ (ở trình duyệt khác) chuyển `huy`.
        cu = self.repo.devices_of_employee(emp.id, DEV_CHO_DUYET)
        for c in cu:
            self._huy_cho(c, "Đã có yêu cầu mới.")
        ma = sinh_ma()
        moi = self.repo.create_device(
            commit=False, employee_id=emp.id, token_hash=bam_ma(ma),
            user_agent=ua[:400] or None, trang_thai=DEV_CHO_DUYET, requested_at=now,
            van_tay=van_tay, **self._truong_loai(app, ua))
        vuong = self._gui_duyet(moi, user)
        if vuong:
            thong_bao = f"Đã ghi yêu cầu đổi máy nhưng chưa có người duyệt. {vuong}"
        elif moi.trang_thai == DEV_DANG_DUNG:  # luồng không có bước duyệt: máy dùng được ngay
            thong_bao = "Đã nhận máy này. Bấm chấm công lại."
        self.audit.create(actor_user_id=user.id, action="register_attendance_device",
                          target=f"attendance_device:{moi.id}",
                          detail=f"{emp.code} {moi.ten_may}" + (f" ({ghi_chu})" if ghi_chu else ""))
        return {"giu": {"message": thong_bao, "cookie_token": ma, "bao_nguoi_duyet": not cu and not vuong
                        and moi.trang_thai == DEV_CHO_DUYET}}

    def _nhan_lai(self, *, user, emp, may) -> dict:
        """Luật I: cài lại app (cookie mất) nhưng mã điện thoại khớp máy `dang_dung` của chính mình ⇒
        dùng máy đó, ghi đè `token_hash` bằng mã cookie mới (router đặt lại cookie)."""
        ma = sinh_ma()
        self.repo.update_device(may, token_hash=bam_ma(ma))
        self.audit.create(actor_user_id=user.id, action="rebind_attendance_device",
                          target=f"attendance_device:{may.id}", detail=f"{emp.code} {may.ten_may}")
        return {"may": may, "cookie_token": ma}

    def _thu_chuyen_sang_app(self, *, user, emp, app: ThongTinApp, van_tay: str | None, now) -> dict | None:
        """Luật J: người đang có máy `dang_dung` loại web là ĐIỆN THOẠI, lượt chấm đến từ app có vân tay
        TRÙNG vân tay máy web đó, và không ai khác có máy `dang_dung`/`cho_duyet` trùng vân tay ⇒ app thành
        máy `dang_dung` ngay, máy web `thu_hoi` ("Chuyển sang app"). Điều kiện 4 (lượt đã qua đủ kiểm tra)
        do chỗ gọi bảo đảm. Thiếu điều kiện nào trả None để đi tiếp luật C."""
        if not van_tay:
            return None
        web = next((d for d in self.repo.devices_of_employee(emp.id, DEV_DANG_DUNG)
                    if d.loai == LOAI_WEB and la_ua_dien_thoai(d.user_agent)), None)
        if web is None or not web.van_tay or web.van_tay != van_tay:
            return None
        if self.repo.may_trung_van_tay(van_tay, tru_employee_id=emp.id):
            return None
        for c in self.repo.devices_of_employee(emp.id, DEV_CHO_DUYET):
            self._huy_cho(c, "Đã chuyển sang máy khác, không cần duyệt nữa.")
        self.repo.update_device(web, commit=False, trang_thai=DEV_THU_HOI, revoked_by=user.id, revoked_at=now,
                                decision_note=GHI_CHU_MAY_WEB_CU)
        ma = sinh_ma()
        moi = self.repo.create_device(
            commit=False, employee_id=emp.id, token_hash=bam_ma(ma), user_agent=None, trang_thai=DEV_DANG_DUNG,
            requested_at=now, decided_at=now, decision_note=GHI_CHU_TU_CHUYEN, van_tay=van_tay,
            **self._truong_loai(app, ""))
        self.audit.create(actor_user_id=user.id, action="auto_switch_attendance_device",
                          target=f"attendance_device:{moi.id}",
                          detail=f"{emp.code} {web.ten_may} sang {moi.ten_may}")
        return {"may": moi, "cookie_token": ma}

    def _tu_nhan(self, *, user, emp, ua: str, van_tay: str | None, now,
                 app: ThongTinApp | None = None) -> dict:
        """Luật B: người không có máy đang dùng (chưa từng có, hoặc đã bị thu hồi) mà chấm hợp lệ ⇒ máy này
        thành máy `dang_dung` ngay."""
        for c in self.repo.devices_of_employee(emp.id, DEV_CHO_DUYET):
            self._huy_cho(c, "Đã chuyển sang máy khác, không cần duyệt nữa.")
        ma = sinh_ma()
        moi = self.repo.create_device(
            commit=False, employee_id=emp.id, token_hash=bam_ma(ma),
            user_agent=ua[:400] or None, trang_thai=DEV_DANG_DUNG, requested_at=now,
            decided_at=now, van_tay=van_tay, **self._truong_loai(app, ua))
        self.audit.create(actor_user_id=user.id, action="auto_attendance_device",
                          target=f"attendance_device:{moi.id}", detail=f"{emp.code} {moi.ten_may}")
        return {"may": moi, "cookie_token": ma}

    def trang_thai_cho_man(self, emp, token: str | None, app: ThongTinApp | None = None,
                           van_tay: str | None = None) -> dict:
        """Khối `may_cham` của GET /me/status + lý do chặn (None nếu không chặn). Áp M, K rồi H/E như
        `POST /check` để khoá nút sẵn."""
        dev, _ = self._may_hien_tai(emp, token, app)
        trung_app = self.web_trung_may_app(emp, app, van_tay)
        tt = "cua_nguoi_khac" if trung_app else self.phan_loai(emp, dev)
        cua_minh = dev if (dev is not None and dev.employee_id == emp.id) else None
        dang = self.repo.devices_of_employee(emp.id, DEV_DANG_DUNG)
        out = {
            "trang_thai_may_nay": tt,
            "may_nay": self.out(cua_minh, emp) if cua_minh is not None else None,
            "may_dang_dung": self.out(dang[0], emp) if dang else None,
            "trung_may_app": trung_app,
        }
        ly_do = self.ly_do_chan_dau(app) or self.ly_do_chan(tt, app=app is not None)
        return {"may_cham": out, "ly_do_chan": ly_do}

    # --- huỷ yêu cầu (nhân viên) -------------------------------------------------

    def huy_yeu_cau(self, *, user, app: ThongTinApp | None = None):
        from .attendance_service import AttendanceValidationError
        emp = self.svc._employee_for_user(user)
        cho = self.repo.devices_of_employee(emp.id, DEV_CHO_DUYET)
        if not cho:
            raise AttendanceValidationError("Bạn không có yêu cầu máy chấm công nào đang chờ duyệt.")
        if app is not None and app.ma and cho[0].ma_thiet_bi != app.ma:
            # Yêu cầu đang chờ thuộc máy khác (web hoặc điện thoại khác): không huỷ từ điện thoại này.
            raise AttendanceValidationError("Điện thoại này không có yêu cầu máy chấm công nào đang chờ duyệt.")
        dev = self._huy_cho(cho[0], "Người xin đã hủy yêu cầu.")
        self.audit.create(actor_user_id=user.id, action="cancel_attendance_device",
                          target=f"attendance_device:{dev.id}", detail=f"{emp.code} {dev.ten_may}")
        return dev, emp

    # --- người duyệt -------------------------------------------------------------

    def _lay_trong_pham_vi(self, device_id: int, scope, actor):
        from .attendance_service import AttendanceNotFound
        dev = self.repo.get_device(device_id)
        if dev is None:
            raise AttendanceNotFound("Không tìm thấy máy chấm công.")
        emp = self.svc._employee_in_scope(dev.employee_id, scope, actor)
        return dev, emp

    def duyet(self, *, actor, scope, device_id: int):
        from .attendance_service import AttendanceValidationError
        dev, emp = self._lay_trong_pham_vi(device_id, scope, actor)
        if dev.trang_thai != DEV_CHO_DUYET:
            raise AttendanceValidationError("Yêu cầu đã được xử lý.")
        self._quyet(dev, actor=actor, scope=scope, duyet=True, y_kien=None)
        return dev, emp

    def tu_choi(self, *, actor, scope, device_id: int, note: str):
        from .attendance_service import AttendanceValidationError
        dev, emp = self._lay_trong_pham_vi(device_id, scope, actor)
        if dev.trang_thai != DEV_CHO_DUYET:
            raise AttendanceValidationError("Yêu cầu đã được xử lý.")
        note = (note or "").strip()
        if not note:
            raise AttendanceValidationError("Phải ghi lý do từ chối.")
        self._quyet(dev, actor=actor, scope=scope, duyet=False, y_kien=note)
        return dev, emp

    # --- nối quy trình duyệt ---------------------------------------------------------

    def _huy_cho(self, dev, ly_do: str):
        """Hủy yêu cầu chờ và đóng lượt duyệt của nó. Không commit: đi chung giao dịch với việc gây ra."""
        duyet_may.dong_luot(self.repo.db, "may_cham_cong", dev.id, ly_do=ly_do)
        return self.repo.update_device(dev, commit=False, trang_thai=DEV_HUY)

    def _gui_duyet(self, dev, user) -> str | None:
        """Gửi duyệt. Không tìm được người duyệt thì KHÔNG làm hỏng lần chấm: yêu cầu nằm chờ ở "Chứng từ
        chưa mở được lượt", người sửa được Quy trình duyệt nhận tin, và trả câu vướng cho người gửi."""
        try:
            with self.repo.db.begin_nested():
                don_duyet.gui(self.repo.db, "may_cham_cong", dev.id, actor=user)
        except LoiDuyet as e:
            db = self.repo.db
            nv = self.employees.get_by_id(dev.employee_id)
            ma = f"máy của {nv.full_name} ({dev.ten_may})"[:64]  # người đọc không hiểu mã MCC
            duyet_tin.ghi(db, [duyet_tin.tin(duyet_tin.THIEU_NGUOI, u, user.id, ma)
                               for u in RoleRepository(db).user_ids_co_o("quy_trinh_duyet", "can_update")])
            return e.message
        return None

    def _quyet(self, dev, *, actor, scope, duyet: bool, y_kien: str | None) -> None:
        from .attendance_service import AttendanceConflict, AttendanceForbidden, AttendanceValidationError
        db = self.repo.db
        try:
            don_duyet.quyet(db, "may_cham_cong", dev.id, actor=actor, duyet=duyet, y_kien=y_kien,
                            con_cho=True, employee_id=dev.employee_id, scope=scope)
        except LoiDuyet as e:
            db.rollback()
            loai = {403: AttendanceForbidden, 409: AttendanceConflict}
            raise loai.get(e.http, AttendanceValidationError)(e.message) from None
        db.commit()

    def thu_hoi(self, *, actor, scope, device_id: int, note: str | None):
        from .attendance_service import AttendanceValidationError
        dev, emp = self._lay_trong_pham_vi(device_id, scope, actor)
        if dev.trang_thai != DEV_DANG_DUNG:
            raise AttendanceValidationError("Chỉ thu hồi được máy đang dùng.")
        note = (note or "").strip() or None
        fields = {"decision_note": note[:500]} if note else {}  # không ghi chú ⇒ giữ ghi chú cũ (tự chuyển)
        dev = self.repo.update_device(dev, trang_thai=DEV_THU_HOI, revoked_by=actor.id,
                                      revoked_at=_now(), **fields)
        self.audit.create(actor_user_id=actor.id, action="revoke_attendance_device",
                          target=f"attendance_device:{dev.id}",
                          detail=f"{emp.code} {dev.ten_may}" + (f" · {note}" if note else ""))
        return dev, emp

    def danh_sach(self, *, scope, actor, trang_thai: str | None, q: str | None,
                  page: int, size: int):
        allowed = self.svc._allowed_employee_ids(scope, actor)
        rows, total, dem = self.repo.loc_devices(
            trang_thai=None if trang_thai in (None, "all") else trang_thai,
            employee_ids=allowed, q=q, limit=size, offset=max(0, (page - 1) * size))
        nguoi = self.employees.map_by_user_ids({d.decided_by for d, _, _ in rows if d.decided_by})
        dang_theo_nv: dict[int, str | None] = {}
        trung_theo: dict[tuple, str | None] = {}
        items = []
        for d, e, phong in rows:
            if e.id not in dang_theo_nv:
                dang = self.repo.devices_of_employee(e.id, DEV_DANG_DUNG)
                dang_theo_nv[e.id] = dang[0].ten_may if dang else None
            ten_duyet = nguoi[d.decided_by].full_name if d.decided_by in nguoi else None
            o = self.out(d, e, phong=phong, ten_nguoi_duyet=ten_duyet)
            # Chỉ có nghĩa ở dòng chờ duyệt: "đổi máy" khi người đó đang có máy khác.
            o["may_dang_dung_cu"] = dang_theo_nv[e.id] if d.trang_thai == DEV_CHO_DUYET else None
            khoa = (d.van_tay, e.id, d.loai, d.ma_thiet_bi if d.loai == LOAI_APP else None)
            if d.trang_thai in (DEV_CHO_DUYET, DEV_DANG_DUNG) and d.van_tay and e.user_id != actor.id:  # luật N
                if khoa not in trung_theo:
                    trung_theo[khoa] = self.trung_voi(d)
                o["trung_voi"] = trung_theo[khoa]
            items.append(o)
        return items, total, dem

    def trung_voi(self, d) -> str | None:
        """Tên người khác có máy cùng vân tay. Hai máy app khác mã điện thoại chắc chắn là hai điện
        thoại: không báo trùng."""
        kia = [(m, n) for m, n in self.repo.may_trung_van_tay(d.van_tay, tru_employee_id=d.employee_id)
               if not (d.loai == LOAI_APP and m.loai == LOAI_APP and m.ma_thiet_bi != d.ma_thiet_bi)]
        return kia[0][1].full_name if kia else None

    def trung_voi_cho(self, user, d) -> str | None:
        """`trung_voi` cho đúng người được đọc: người giữ hay từng giữ việc duyệt, hoặc người duyệt máy trong
        phạm vi. Người đứng tên máy không bao giờ thấy, kể cả khi họ cũng có quyền duyệt: câu này nêu tên
        đồng nghiệp và nói họ đang bị nghi."""
        emp = self.employees.get_by_id(d.employee_id)
        if not d.van_tay or emp is None or emp.user_id == user.id:
            return None
        if not DuyetRepository(self.employees.db).lien_quan_trong(user.id, "may_cham_cong", [d.id]):
            authz = AuthorizationService(RoleRepository(self.employees.db))
            if not (authz.can(user, "cham_cong", "approve_devices") and self.employees.can_access(
                    employee=emp, scope=authz.scope_for(user, "cham_cong") or "own", actor=user)):
                return None
        return self.trung_voi(d)

    def mot(self, device_id: int, user) -> dict | None:
        """Một máy cho ngăn chi tiết; quyền xem do router gác."""
        dev = self.repo.get_device(device_id)
        if dev is None:
            return None
        o = self.ket_qua(dev, self.employees.get_by_id(dev.employee_id))
        if dev.trang_thai == DEV_CHO_DUYET:
            dang = self.repo.devices_of_employee(dev.employee_id, DEV_DANG_DUNG)
            o["may_dang_dung_cu"] = dang[0].ten_may if dang else None
        if dev.trang_thai in (DEV_CHO_DUYET, DEV_DANG_DUNG):
            o["trung_voi"] = self.trung_voi_cho(user, dev)
        return o

    def dem_cho_duyet(self, *, scope, actor) -> int:
        return self.repo.count_devices_cho_duyet(employee_ids=self.svc._allowed_employee_ids(scope, actor))

    def ket_qua(self, dev, emp) -> dict:
        """Một dòng đầy đủ (cả tên phòng, người duyệt) cho phản hồi duyệt/từ chối/thu hồi/huỷ yêu cầu."""
        ten_duyet = None
        if dev.decided_by:
            nd = self.employees.get_by_user_id(dev.decided_by)
            ten_duyet = nd.full_name if nd is not None else None
        phong = self.repo.ten_phong(emp.department_id) if emp is not None else None
        return self.out(dev, emp, phong=phong, ten_nguoi_duyet=ten_duyet)

    @staticmethod
    def out(dev, emp=None, *, phong: str | None = None, ten_nguoi_duyet: str | None = None) -> dict:
        tu_chuyen = (dev.loai == LOAI_APP and dev.decided_by is None
                     and dev.decision_note == GHI_CHU_TU_CHUYEN)
        return {
            # Tự nhận ở lần chấm đầu = không ai duyệt mà vẫn đã/từng dùng được.
            "tu_nhan": (dev.decided_by is None and dev.trang_thai in (DEV_DANG_DUNG, DEV_THU_HOI)
                        and not tu_chuyen),
            "tu_chuyen": tu_chuyen,
            "loai": dev.loai or LOAI_WEB, "he_dieu_hanh": dev.he_dieu_hanh,
            "phien_ban_app": dev.phien_ban_app,
            "trung_voi": None,
            "id": dev.id, "employee_id": dev.employee_id,
            "ten_nhan_vien": getattr(emp, "full_name", None),
            "ma_nhan_vien": getattr(emp, "code", None),
            "phong_ban": phong,
            "ten_may": dev.ten_may, "trang_thai": dev.trang_thai,
            "requested_at": dev.requested_at,
            "decided_by_name": ten_nguoi_duyet, "decided_at": dev.decided_at,
            "decision_note": dev.decision_note, "last_used_at": dev.last_used_at,
            "may_dang_dung_cu": None,
        }
