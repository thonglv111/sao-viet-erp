"""Pydantic models for the Chấm công GPS API (module `nhan_su`)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


# --- work locations ---------------------------------------------------------


class WorkLocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_m: int = Field(default=100, gt=0, le=100000)
    note: str | None = Field(default=None, max_length=500)
    is_active: bool = True


class WorkLocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    latitude: float
    longitude: float
    radius_m: int
    is_active: bool
    note: str | None = None
    created_at: datetime | None = None


class WorkLocationsOut(BaseModel):
    items: list[WorkLocationOut]


# --- work shifts / ca kíp ---------------------------------------------------


class WorkShiftIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    start_time: str = Field(
        min_length=1,
        max_length=5,
        description='HH:MM hoặc dạng rút gọn, vd "08:00", "8", "730"',
    )
    end_time: str = Field(min_length=1, max_length=5)
    is_overnight: bool = False
    # Hệ số ca đêm (1.3 = +30%) cho giờ rơi 22h–06h trong ca — chỉ áp ca qua đêm.
    night_multiplier: float = Field(default=1.3, ge=1.0, le=3.0)
    grace_minutes: int = Field(default=5, ge=0, le=240)
    # Nghỉ giữa ca (07/09/2026): cả hai hoặc không cái nào. Rỗng = ca không khai nghỉ (như cũ).
    break_start_time: str | None = Field(default=None, max_length=5)
    break_end_time: str | None = Field(default=None, max_length=5)
    # Phụ cấp khai theo ca (đ): cơm (tăng ca 17h30→24h) · ca (áp ca ngày/đêm).
    meal_allowance: float = Field(default=25000, ge=0)
    shift_allowance: float = Field(default=50000, ge=0)
    note: str | None = Field(default=None, max_length=500)
    is_active: bool = True
    # Ca chạy dưới xưởng SX — nuôi khung giờ Xếp lịch + mẫu số % tải máy (xem model). Mặc định
    # BẬT: bên gọi cũ không gửi trường này thì ca vẫn vào lịch như trước, không biến mất.
    ca_san_xuat: bool = True


class WorkShiftOut(BaseModel):
    id: int
    name: str
    start_time: str          # "HH:MM" (router convert từ start_minute)
    end_time: str
    is_overnight: bool
    night_multiplier: float = 1.3
    grace_minutes: int
    break_start_time: str | None = None   # "HH:MM" nghỉ giữa ca, None = không khai
    break_end_time: str | None = None
    meal_allowance: float = 25000
    shift_allowance: float = 50000
    is_active: bool
    ca_san_xuat: bool = True
    note: str | None = None


class WorkShiftsOut(BaseModel):
    items: list[WorkShiftOut]
    # Mẫu số đang áp cho mọi ca (Cấu hình lương) — màn Khai ca hiện "giờ làm thực 8h ✓ / lệch".
    gio_cong_chuan: float | None = None
    ca_khop_gio_chuan: bool = False


# `CaLamRefRow` / `CaLamRefListOut` ĐÃ XOÁ (2026-08-10) cùng endpoint `/ca-lam` và hai ô "Ca làm
# riêng" ở màn Máy / Phòng ban — ca chỉ còn khai ở danh mục Ca kíp (`WorkShiftOut` ở trên).


# --- attendance logs --------------------------------------------------------


class AttendanceLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    employee_name: str | None = None       # filled by the router (HR table)
    work_location_id: int | None = None
    location_name: str | None = None        # filled by the router
    check_type: str
    checked_at: datetime
    latitude: float | None = None
    longitude: float | None = None
    distance_m: float | None = None
    accuracy_m: float | None = None
    within_range: bool = True
    note: str | None = None
    device_id: int | None = None  # máy chấm công đã dùng (04/12/2026)
    # Ảnh khuôn mặt (08/12/2026). Router xoá `anh_url`, `mat_*` tuỳ người gọi (xem `_an_mat`).
    anh_url: str | None = None
    mat_ket_qua: str | None = None
    mat_giong_ten: str | None = None        # filled by the router
    mat_khong_giong: bool = False            # lượt nghi mặt giả mà mặt cũng không khớp; router điền
    bo_luc: datetime | None = None
    bo_ly_do: str | None = None
    ngay_cong: date | None = None           # ngày công của lượt (RA rạng sáng ca đêm = ngày vào ca)
    is_manual: bool = False                  # lượt nhân sự chấm bù

    @field_serializer("bo_luc")
    def _utc_bo_luc(self, dt: datetime | None) -> str | None:
        return None if dt is None else self._utc_checked_at(dt)

    @field_serializer("checked_at")
    def _utc_checked_at(self, dt: datetime) -> str:
        """checked_at ghi UTC nhưng SQLite trả naive → serialize KÈM nhãn UTC ('...Z')
        để client (new Date) hiểu đúng múi giờ, khỏi lệch 7h."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class AttendanceLogsOut(BaseModel):
    items: list[AttendanceLogOut]
    # Nhật ký của HCNS phân trang ở máy chủ (06/10/2026); `/me/logs` để None.
    total: int | None = None
    page: int | None = None
    size: int | None = None
    # Số lượt theo nhãn (tat_ca, khong_dung, khong_ro, khong_anh, da_bo), cùng kỳ và bộ lọc, không
    # tính nhãn đang chọn. Chỉ người xem được ảnh và cờ bật, còn lại None.
    facets: dict[str, int] | None = None


# --- nhật ký theo ngày + thu hồi ngày công (08/12/2026) --------------------


class ThuHoiOut(BaseModel):
    luc: datetime
    ly_do: str
    nguoi: str | None = None            # tên tài khoản thu hồi

    @field_serializer("luc")
    def _utc_luc(self, dt: datetime) -> str:
        return _utc_z(dt)


class NgayChamCongOut(BaseModel):
    employee_id: int
    employee_code: str | None = None
    employee_name: str | None = None
    ngay: date
    luot: list[AttendanceLogOut]        # MỌI lượt của ngày, cũ trước, kể cả đã thu hồi
    thu_hoi: ThuHoiOut | None = None    # lần thu hồi gần nhất còn hiệu lực


class NhatKyNgayOut(BaseModel):
    items: list[NgayChamCongOut]
    total: int
    page: int
    size: int
    facets: dict[str, int] | None = None   # đếm theo DÒNG


class NgayCongIn(BaseModel):
    employee_id: int
    ngay: date


class ThuHoiNgayIn(NgayCongIn):
    ly_do: str = Field(max_length=300)

    @field_validator("ly_do")
    @classmethod
    def _co_ly_do(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Phải ghi lý do thu hồi.")
        return v


class AnhMauOut(BaseModel):
    anh_url: str | None = None          # None = người này chưa có ảnh mẫu
    updated_at: datetime | None = None
    nguon: str | None = None            # tu_dong / nhan_su
    nguoi_doi: str | None = None        # tên tài khoản đổi, chỉ khi nguon = nhan_su

    @field_serializer("updated_at")
    def _utc_updated_at(self, dt: datetime | None) -> str | None:
        return _utc_z(dt)


class LamAnhMauOut(AnhMauOut):
    canh_bao: str | None = None         # lượt đó từng mang nhãn giống người khác


class SoMatIn(BaseModel):
    # JPEG base64 không tiền tố `data:`. 409.600 ký tự = 300 KB ảnh: to hơn thì chặn ngay ở đây.
    anh: str = Field(max_length=409_600)


class SoMatOut(BaseModel):
    # dung / chua_khop / khong_ro / chua_co_mau; None = chưa kết luận được. Không mang tên hay id ai.
    ket_qua: str | None = None


# --- self check-in ----------------------------------------------------------


class CheckIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    # `coords.accuracy` (mét) của trình duyệt. Rỗng = client cũ, chấm như trước.
    accuracy: float | None = Field(default=None, ge=0)
    # Chiều đang hiện trên nút người bấm ("in"/"out"): máy chủ chỉ gộp lượt gửi lại CÙNG chiều và từ
    # chối khi màn đã cũ. Rỗng / giá trị lạ = client cũ, chấm như trước.
    luot: str | None = None
    # SHA-256 hex (64 ký tự) vân tay phần cứng do FE tính. Sai dạng / quá dài / không phải chuỗi ⇒ coi như
    # không gửi (None), KHÔNG 422: vân tay chỉ để giữ lại chờ duyệt, thiếu nó thì chấm vẫn chạy.
    van_tay: str | None = None
    # App (05/12/2026). `gps_gia` chỉ có nghĩa khi request có header `X-App-Phien-Ban` (từ web bị bỏ qua).
    gps_gia: bool = False
    # Ảnh khuôn mặt: JPEG base64, không tiền tố `data:`. Hỏng kiểu gì cũng KHÔNG 422 — coi như không
    # gửi (`anh_cham_cong.giai_ma` kiểm nội dung).
    anh: str | None = None

    @field_validator("anh", mode="before")
    @classmethod
    def _anh_la_chuoi(cls, v):
        return v if isinstance(v, str) else None

    @field_validator("van_tay", mode="before")
    @classmethod
    def _van_tay_hop_le(cls, v):
        if isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdefABCDEF" for c in v):
            return v.lower()
        return None


class NearestLocationOut(BaseModel):
    id: int
    name: str
    radius_m: int


class CheckResultOut(BaseModel):
    success: bool
    within_range: bool
    check_type: str | None = None
    ot_mode: bool = False                  # lượt vừa chấm thuộc phiên TĂNG CA (vào/ra tăng ca)
    distance_m: float | None = None
    nearest_location: NearestLocationOut | None = None
    vi_tri_gan_dung: bool = False          # bị từ chối vì trình duyệt chỉ cho vị trí gần đúng
    message: str
    log: AttendanceLogOut | None = None
    may_cho_duyet: bool = False            # lượt bị giữ lại chờ duyệt máy (đổi máy / trùng vân tay), không ghi


class PreviewOut(BaseModel):
    """Dry-run geofence cho card chấm 'sống' (không ghi log)."""
    locations_configured: bool = False
    within_range: bool = False
    distance_m: float | None = None
    meters_out: float | None = None       # còn cách bao nhiêu mét mới vào vùng (0 nếu đã trong)
    nearest_name: str | None = None
    radius_m: int | None = None
    next_action: str | None = None        # "in" | "out" — nhãn nút kế tiếp
    ot_mode: bool = False                  # lượt kế tiếp thuộc phiên TĂNG CA (vào/ra tăng ca)
    vi_tri_gan_dung: bool = False          # sai số cỡ vị trí gần đúng ⇒ không đo được khoảng cách
    message: str


class MyShiftOut(BaseModel):
    id: int
    name: str
    start_time: str          # "HH:MM"
    end_time: str
    is_overnight: bool = False


class TodaySummaryOut(BaseModel):
    first_in: str | None = None    # "HH:MM"
    last_out: str | None = None
    cong: float | None = None      # công dự kiến hôm nay theo ca
    reason: str | None = None      # lý do khi công chưa đủ (thiếu chấm RA / vào trễ / về sớm…)
    late: bool = False
    early: bool = False
    ot_minutes: int = 0


def _utc_z(dt: datetime | None) -> str | None:
    """Giờ ghi UTC nhưng SQLite trả naive ⇒ gắn nhãn UTC ('...Z') để client không lệch 7 giờ."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class DeviceOut(BaseModel):
    """Một máy chấm công. Màn "Chấm công của tôi" chỉ cần nửa đầu; tab Máy chấm công cần cả hàng."""

    id: int
    employee_id: int
    ten_nhan_vien: str | None = None
    ma_nhan_vien: str | None = None
    phong_ban: str | None = None
    ten_may: str
    trang_thai: str  # cho_duyet | dang_dung | tu_choi | thu_hoi | huy
    requested_at: datetime
    decided_by_name: str | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None
    last_used_at: datetime | None = None
    # Tên máy đang dùng hiện tại của người đó — chỉ có ở dòng chờ duyệt (để biết đây là đổi máy).
    may_dang_dung_cu: str | None = None
    # Máy tự nhận ở lần chấm đầu (không ai duyệt): suy ra từ `decided_by IS NULL` ở máy dang_dung/thu_hoi.
    tu_nhan: bool = False
    # Tên nhân viên có máy `dang_dung`/`cho_duyet` khác cùng vân tay — chỉ tính ở dòng chờ duyệt của GET /devices.
    trung_voi: str | None = None
    # App chấm công (05/12/2026): loại máy, hệ điều hành + phiên bản (chỉ máy app), và máy app tạo theo
    # luật J (tự chuyển từ máy web cùng điện thoại).
    loai: str = "web"  # web | app
    he_dieu_hanh: str | None = None  # android | ios
    phien_ban_app: str | None = None
    tu_chuyen: bool = False

    @field_serializer("requested_at", "decided_at", "last_used_at")
    def _utc(self, dt: datetime | None) -> str | None:
        return _utc_z(dt)


class MayChamOut(BaseModel):
    # dang_dung | chua_co_may (bấm chấm sẽ tự nhận) | can_duyet (bấm chấm sẽ gửi yêu cầu đổi máy)
    # | cho_duyet | cua_nguoi_khac
    trang_thai_may_nay: str
    may_nay: DeviceOut | None = None
    may_dang_dung: DeviceOut | None = None
    # Luật K: trình duyệt này trùng vân tay điện thoại đã cài app của người khác (trạng thái là
    # `cua_nguoi_khac`). Các ca khác false.
    trung_may_app: bool = False


class DevicesOut(BaseModel):
    items: list[DeviceOut]
    total: int
    page: int
    size: int
    dem_theo_tab: dict[str, int]


class RejectDeviceIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)


class RevokeDeviceIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class MyStatusOut(BaseModel):
    has_employee: bool
    employee_name: str | None = None
    next_action: str | None = None          # "in" | "out"
    ot_mode: bool = False                    # lượt kế tiếp thuộc phiên TĂNG CA → FE đổi nhãn nút
    can_check: bool = False
    check_block_reason: str | None = None
    may_cham: MayChamOut | None = None       # Máy chấm công (04/12/2026)
    last_check: AttendanceLogOut | None = None
    locations_configured: bool = False
    shift: MyShiftOut | None = None          # ca mặc định của NV (nếu đã gán)
    today: TodaySummaryOut | None = None     # tóm tắt "Hôm nay của tôi"


# --- bảng công tháng --------------------------------------------------------


class TimesheetDay(BaseModel):
    shift_id: int | None = None
    shift_name: str | None = None
    first_in: str | None = None    # "HH:MM"
    last_out: str | None = None
    hours: float | None = None
    present: bool = True
    # Đối chiếu ca kíp (null/False khi NV chưa gán ca).
    cong: float | None = None      # công theo ca (0..1, 2 chữ số)
    late: bool = False             # đi muộn
    early: bool = False            # về sớm
    ot_minutes: int = 0            # tăng ca (phút vượt giờ ca)
    # Có phiếu TC đã duyệt mà KHÔNG có cặp bấm tăng ca (ngày đã qua) ⇒ tiền TC = 0 nếu cứ chốt.
    ot_thieu_cap: bool = False
    night: bool = False            # ca đêm
    leave: str | None = None       # tên loại nghỉ (nếu ngày này nghỉ đã duyệt) HOẶC tên ngày lễ
    leave_paid: bool = False       # nghỉ có lương (P) hay không (KL)
    holiday: bool = False          # ngày nghỉ lễ hưởng lương (cộng 1 công tự động, không cần chấm)
    # LOẠI NGÀY khi CÓ ĐI LÀM — ba cờ loại trừ nhau (`plain > holiday > restday`, đúng thứ tự
    # nhánh tính tiền). Ô lịch cần chúng để nói "→ tính N công": không có cờ thì ngày nghỉ tuần
    # đi làm hiện y hệt ngày thường và người lao động tưởng bị trả thiếu.
    restday: bool = False          # ngày NGHỈ TUẦN (CN) có đi làm → premium Đ98.1.b
    # Lễ rơi ĐÚNG ngày nghỉ tuần có đi làm (khách chốt 15/09/2026): trả CẢ HAI chế độ ⇒ 500%.
    # Ngày này bật cả `holiday` lẫn `restday`; ô lịch phải đọc cờ NÀY trước, kẻo hứa 300%.
    le_nghi_tuan: bool = False
    plain: bool = False            # ngày `off1x` có đi làm → trả 1×, KHÔNG hệ số
    # Nghỉ luân phiên đã khai trên lưới phân ca — để phân biệt "nghỉ theo lịch" với
    # "vắng". Chỉ là dấu kế hoạch: không công, không tiền.
    planned_off: bool = False
    # Ngày làm việc ĐÃ QUA không có lượt bấm nào (quên chấm vào & ra / vắng) — dấu, không công.
    khong_cham: bool = False


class TimesheetRow(BaseModel):
    employee_id: int
    employee_code: str
    employee_name: str
    department_id: int | None = None
    department_name: str | None = None
    shift_id: int | None = None
    shift_name: str | None = None
    days: dict[str, TimesheetDay]  # keyed by day-of-month ("1".."31")
    total_days: int
    total_leave: int = 0             # số ngày nghỉ đã duyệt trong tháng
    paid_leave_days: float = 0       # trong đó: nghỉ CÓ lương (Lương trả theo lương vị trí)
    total_hours: float
    total_cong: float | None = None  # tổng công (theo ca + nghỉ có lương)
    # Công thiếu nhưng CÓ ĐƠN nghỉ theo giờ đã duyệt — KHÔNG cộng vào total_cong (tiền công vẫn
    # trừ), chỉ để Lương giữ nguyên phụ cấp chuyên cần.
    excused_cong: float = 0
    # Công ĐẶC BIỆT trong tháng (đã nằm TRONG `total_cong`, trừ `plain_cong`) — cột "Công đặc biệt"
    # của Bảng công tháng đọc thẳng ba số này, khỏi cộng tay từ 31 ô ngày.
    holiday_cong: float = 0    # công LÀM ngày lễ
    restday_cong: float = 0    # công LÀM ngày nghỉ tuần
    plain_cong: float = 0      # công LÀM ngày `off1x` (đã bị trừ khỏi `total_cong`)


class HolidayMark(BaseModel):
    day: int           # ngày trong tháng (1..31)
    date: date
    name: str


class HeSoNgay(BaseModel):
    """Hệ số công theo loại ngày — để màn hình khỏi viết cứng số. Xem `AttendanceService.he_so_ngay`."""

    le: float = 3.0            # holiday_work_multiplier (khách chốt 15/09/2026: lễ TỔNG 300%)
    nghi_tuan: float = 2.0     # restday_work_multiplier
    le_nghi_tuan: float = 5.0  # lễ rơi đúng ngày nghỉ tuần = cộng cả hai (200% + 300%)
    off1x: float = 1.0         # phẳng, không hệ số


class TimesheetOut(BaseModel):
    year: int
    month: int
    days_in_month: int
    # Công chuẩn động của tháng (số ngày làm việc theo lịch) — hiển thị; Lương Pha 1 vẫn dùng 26.
    standard_cong: int | None = None
    holidays: list[HolidayMark] = []   # ngày nghỉ lễ hưởng lương trong tháng (tô màu)
    # Hệ số hiển thị, đọc từ Cấu hình lương. `default_factory` chứ không phải một instance dùng
    # chung — model mặc định dùng chung là bẫy trạng thái chia sẻ kinh điển.
    he_so_ngay: HeSoNgay = Field(default_factory=HeSoNgay)
    rows: list[TimesheetRow]


# --- Lưới phân ca tháng (khai ca NV × ngày) ---------------------------------


class ShiftPlanCellOut(BaseModel):
    """Một ô lưới. `source` cho biết ca ĐẾN TỪ ĐÂU để UI phân biệt "đã khai tay"
    với "đang kế thừa": day = khai trên lưới · assign = mốc ca mặc định ·
    default = cache `default_shift_id` · none = chưa có ca."""

    shift_id: int | None = None
    source: str
    is_off: bool = False
    # --- Lớp phủ NGHỈ PHÉP đã duyệt — chỉ để XEM ---------------------------
    # ⚠️ KHÁC HẲN `is_off`: `is_off` là dấu KẾ HOẠCH do người dùng tự tô trên lưới (không trừ
    # phép, không ra tiền, không chặn chấm công), còn hai field này đọc thẳng từ phiếu nghỉ ĐÃ
    # DUYỆT và chính là thứ ra tiền qua Bảng công. Trùng tên "nghỉ" nhưng là hai chuyện.
    # `None` = ngày đó không có phép. Không ghi xuống DB ⇒ huỷ phiếu là dấu tự hết.
    leave_name: str | None = None
    leave_paid: bool | None = None


class ShiftPlanDayOut(BaseModel):
    day: int
    date: date
    weekday: int                      # Mon=0 … Sun=6
    is_working: bool
    special_kind: str | None = None   # off | work | off1x
    name: str | None = None


class ShiftPlanRowOut(BaseModel):
    employee_id: int
    employee_code: str | None = None
    employee_name: str
    department_id: int | None = None
    no_default: bool = False          # cả tháng không có ca nào → UI cảnh báo
    days: dict[str, ShiftPlanCellOut]


class ShiftPlanOut(BaseModel):
    year: int
    month: int
    days_in_month: int
    locked: bool = False              # kỳ công đã chốt → lưới read-only
    calendar: list[ShiftPlanDayOut] = []
    shifts: list[WorkShiftOut] = []
    rows: list[ShiftPlanRowOut] = []


class ShiftPlanCellIn(BaseModel):
    employee_id: int
    work_date: date
    # Tường minh 3 hành động thay vì suy diễn từ shift_id=null (null vừa có thể là
    # "nghỉ" vừa có thể là "xóa ô" — nhập nhằng đó là chỗ dễ mất dữ liệu).
    action: str = Field(default="set", pattern="^(set|off|inherit)$")
    shift_id: int | None = None       # bắt buộc khi action="set"


class ShiftPlanSaveIn(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    # Trần 2000: lưới lớn nhất thực tế 31 ngày × 60 NV = 1.860 ô.
    cells: list[ShiftPlanCellIn] = Field(min_length=1, max_length=2000)


class ShiftPlanRejectOut(BaseModel):
    employee_id: int | None = None
    date: str
    reason: str


class ShiftPlanSaveOut(BaseModel):
    saved: int = 0
    cleared: int = 0
    rejected: list[ShiftPlanRejectOut] = []
    # Số ô THỰC SỰ đổi (lưu lại y nguyên không tính) — nuôi banner sau khi Lưu.
    changed: int = 0
    notified: int = 0
    # NV không có tài khoản đăng nhập ⇒ không có chỗ nhận thông báo. Phơi ra để màn Khai ca nói
    # thẳng "N người chưa báo được" thay vì im lặng bỏ qua (chốt chủ 28/07/2026).
    not_notified: int = 0


# --- Lịch sử thay đổi ca (chủ 28/07/2026) -----------------------------------


class ShiftChangeOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str | None = None
    employee_code: str | None = None
    # `day` = ô một ngày trên lưới · `base` = ca nền theo mốc hiệu lực. FE dùng để hiện chip
    # "✎ Sửa tay" vs "🗓 Ca nền" — đúng yêu cầu phân biệt bằng màu/icon.
    kind: str
    origin: str
    action: str
    # kind=day → NGÀY CÔNG. kind=base → ngày BẮT ĐẦU HIỆU LỰC (áp từ đó trở về sau).
    apply_date: date
    shift_id_before: int | None = None
    shift_name_before: str | None = None
    shift_id_after: int | None = None
    shift_name_after: str | None = None
    is_off_before: bool = False
    is_off_after: bool = False
    inherited_before: bool = False
    actor_user_id: int | None = None
    actor_name: str | None = None
    created_at: datetime
    # False = NV không có tài khoản đăng nhập ⇒ chưa báo được cho ai.
    notified: bool = False
    seen: bool = False


class ShiftChangesOut(BaseModel):
    items: list[ShiftChangeOut]


class AttendanceNotifyOut(BaseModel):
    """Số nuôi badge real-time — mirror `quotations.notify_summary`."""

    unseen_shift_changes: int = 0
    chinh_cong_cho_toi: int = 0  # yêu cầu chỉnh công đang chờ chính người này duyệt
    may_cham_cho_duyet: int = 0  # máy chấm công chờ duyệt trong phạm vi (0 nếu không có ô duyệt)


# --- Chốt công tháng (kỳ công) ----------------------------------------------


class PeriodActionIn(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class OtThieuCapOut(BaseModel):
    """Một phiếu TC đã duyệt (ngày đã qua) mà không có cặp bấm tăng ca — cảnh báo trước khi chốt."""
    employee_id: int
    employee_name: str
    date: str                 # "YYYY-MM-DD"
    from_time: str            # "HH:MM"
    to_time: str
    #: MÃ tình trạng — băng cảnh báo tách "bù được 1 chạm" (`thieu_cap`) với "phải chấm bù ca chính
    #: trước" (`treo` / `khong_cham`), thay vì bắt giao diện dò chuỗi tiếng Việt (10/09/2026).
    ma: str = "thieu_cap"
    ly_do: str                # "thiếu cặp bấm tăng ca" | "không có lượt bấm nào trong ngày"


class AttendancePeriodOut(BaseModel):
    year: int
    month: int
    status: str                       # draft | locked
    locked_at: datetime | None = None
    locked_by: int | None = None
    line_count: int                   # số dòng snapshot đã đóng băng
    employee_count: int               # số NV trong bảng công tháng
    hanging_days: int                 # số ngày treo (thiếu chấm RA) — xử trước khi Chốt
    # L3 — lượt bấm ghi vào SAU khi kỳ đã chốt. Ảnh chụp không có chúng, Bảng lương cũng
    # không ⇒ >0 là dấu hiệu phải chốt lại kỳ. Mặc định 0 cho kỳ chưa chốt.
    phat_sinh_sau_chot: int = 0
    # B8 (08/09/2026) — đổi ca nền / ô lưới có hiệu lực trong tháng, ghi SAU khi kỳ đã chốt: ảnh
    # chụp tính theo ca cũ, Bảng công sống theo ca mới ⇒ phải mở lại kỳ, chốt lại, Tính lại.
    doi_ca_nen_sau_chot: int = 0
    pending_leaves: int               # đơn nghỉ phép chưa duyệt của tháng
    pending_late_early: int = 0       # phiếu đi muộn/về sớm chưa duyệt (chặn chốt công y như trên)
    pending_overtime: int = 0         # phiếu TĂNG CA chưa duyệt (chặn từ 15/08/2026 — xem repo)
    pending_adjusts: int              # yêu cầu chỉnh công chưa duyệt
    payroll_locked: bool              # kỳ lương tháng này đã chốt → không mở lại kỳ công
    # Phiếu TC đã duyệt mà không có cặp bấm (1.3 — 07/09/2026): CẢNH BÁO, không chặn chốt. Chốt
    # là đóng băng 0 phút TC cho những phiếu này.
    ot_thieu_cap: int = 0
    ot_thieu_cap_list: list[OtThieuCapOut] = []


# --- "ô biết nói": chi tiết 1 ngày + điều chỉnh punch ----------------------


class DayPunchOut(BaseModel):
    id: int
    time: str                 # "HH:MM" (giờ VN)
    check_type: str           # in | out
    is_manual: bool = False   # punch điều chỉnh tay
    adjust_reason: str | None = None
    fault_party: str | None = None
    distance_m: float | None = None
    # Lượt đã bị bỏ (08/12/2026): vẫn hiện ở chi tiết ngày kèm lý do, không cộng vào công.
    bo_luc: datetime | None = None
    bo_ly_do: str | None = None

    @field_serializer("bo_luc")
    def _utc_bo_luc(self, dt: datetime | None) -> str | None:
        return _utc_z(dt)


class OtSuggestionOut(BaseModel):
    """Gợi ý chấm bù cặp tăng ca theo khung phiếu đã duyệt (khi NV thiếu cặp chấm TC)."""
    from_time: str            # "HH:MM" — giờ bắt đầu phiếu (prefill lượt VÀO tăng ca)
    to_time: str              # "HH:MM" — giờ kết thúc phiếu (prefill lượt RA, HCNS sửa theo thực tế)
    from_next_day: bool = False   # mốc rơi sang hôm sau (phiếu vắt nửa đêm) — từ 07/09/2026
    to_next_day: bool = False
    # `bu_cap`: NV đã RA ca chính trước giờ phiếu ⇒ thêm cặp VÀO/RA tăng ca theo phiếu.
    # `tach_phien`: NV chỉ bấm 2 lượt, lượt RA đã phủ luôn tăng ca ⇒ thêm RA ca chính lúc hết ca +
    # VÀO tăng ca lúc đầu phiếu; lượt RA thật thành RA tăng ca (bấm ra = sự thật, phiếu = trần).
    kieu: str = "bu_cap"


class DayDetailOut(BaseModel):
    employee_id: int
    employee_name: str
    date: str
    shift_name: str | None = None
    cong: float | None = None
    reason: str | None = None
    # Có giá trị khi NV có phiếu TC đã duyệt (trong ngày) nhưng CHƯA có cặp chấm tăng ca → FE nhắc + nút.
    ot_suggestion: OtSuggestionOut | None = None
    punches: list[DayPunchOut]


class AdjustIn(BaseModel):
    employee_id: int
    date: str                                   # "YYYY-MM-DD"
    check_type: str                             # in | out
    time: str = Field(min_length=3, max_length=5)  # "HH:MM"
    # Giờ rơi SANG HÔM SAU (ca đêm quên RA 06:00; tăng ca vắt nửa đêm). 07/09/2026.
    next_day: bool = False
    reason: str = Field(min_length=1, max_length=500)
    fault_party: str | None = None              # nv_quen | may_hong | duyet | khac


# --- KPI giám sát hôm nay ---------------------------------------------------


class TodayKpiOut(BaseModel):
    present_now: int = 0        # đang trong ca (chấm VÀO chưa RA hôm nay)
    missing_out: int = 0        # quên chấm RA (VÀO từ ngày trước, chưa RA)
    late_today: int = 0         # đi muộn hôm nay
    pending_requests: int = 0   # yêu cầu chỉnh công chờ duyệt


# --- yêu cầu chỉnh công (NV gửi → HCNS duyệt) ------------------------------


class AdjustRequestOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str | None = None
    work_date: str
    check_type: str
    suggested_time: str | None = None
    suggested_next_day: bool = False   # giờ gợi ý rơi sang hôm sau (ca đêm)
    reason: str
    logged_time: str | None = None     # giờ của lượt chấm bù (chỉ trả khi đọc một yêu cầu)
    logged_next_day: bool = False
    fault_party: str | None = None
    status: str
    decided_at: datetime | None = None
    decision_note: str | None = None
    decided_by_name: str | None = None
    created_at: datetime | None = None


class AdjustQuotaOut(BaseModel):
    """Hạn mức chỉnh công của NV đăng nhập trong THÁNG HIỆN TẠI. `limit = 0` ⇒ không giới hạn
    (khi đó `remaining` là None). `days` = các ngày công đã tính lượt — để màn nói rõ "ngày này
    đã tính rồi, gửi thêm không tốn lượt"."""
    year: int
    month: int
    limit: int
    used: int
    remaining: int | None = None
    days: list[date] = []


class AdjustRequestsOut(BaseModel):
    items: list[AdjustRequestOut]
    # Chỉ điền ở đường TỰ PHỤC VỤ (`/me/adjust-requests`); danh sách của HCNS để None.
    quota: AdjustQuotaOut | None = None
    # Danh sách của HCNS (06/10/2026): phân trang + số theo trạng thái cho thanh tab.
    total: int | None = None
    page: int | None = None
    size: int | None = None
    dem_theo_tab: dict[str, int] | None = None


class RequestAdjustIn(BaseModel):
    date: str                                   # "YYYY-MM-DD"
    check_type: str                             # in | out (punch NV đề nghị bù)
    suggested_time: str | None = Field(default=None, max_length=5)  # "HH:MM"
    suggested_next_day: bool = False            # giờ gợi ý rơi sang hôm sau (ca đêm quên RA sáng)
    reason: str = Field(min_length=1, max_length=500)


class ApproveRequestIn(BaseModel):
    time: str | None = Field(default=None, max_length=5)  # ghi đè giờ (mặc định = suggested_time)
    next_day: bool | None = None                          # ghi đè cờ hôm sau (mặc định = của đơn)
    fault_party: str | None = None
    note: str | None = Field(default=None, max_length=500)


# --- Xác nhận tăng ca theo phiếu (tổ trưởng/HCNS, hàng loạt) — 07/09/2026 -------


class OtConfirmPunchOut(BaseModel):
    time: str                 # "HH:MM" (giờ VN)
    check_type: str           # in | out
    next_day: bool = False


class OtConfirmCandidateOut(BaseModel):
    """Một phiếu TC đã duyệt của ngày + tình trạng cặp bấm của NV đó."""
    ticket_id: int
    employee_id: int
    employee_code: str | None = None
    employee_name: str
    department_id: int | None = None
    date: str
    from_time: str
    to_time: str
    from_next_day: bool = False
    to_next_day: bool = False
    # thieu_cap (xác nhận được) | da_co | treo (thiếu RA ca chính) | khong_cham | chua_gan_ca
    tinh_trang: str
    #: bu_cap | tach_phien (khi `thieu_cap`, xem OtSuggestionOut) · chi_cap_tc (khi `khong_cham`:
    #: chỉ sinh cặp TĂNG CA theo phiếu, ngày đó không có công ca chính — phải xác nhận riêng).
    kieu: str | None = None
    punches: list[OtConfirmPunchOut] = []


class OtConfirmCandidatesOut(BaseModel):
    date: str
    items: list[OtConfirmCandidateOut]


class OtConfirmIn(BaseModel):
    date: str                                   # "YYYY-MM-DD"
    employee_ids: list[int] = Field(min_length=1)
    reason: str | None = Field(default=None, max_length=300)
    # Giờ RA tăng ca THỰC TẾ (chỉ có nghĩa khi xác nhận MỘT người, kiểu `bu_cap`): thợ về sớm hơn
    # phiếu thì trả theo thật. Bỏ trống = lấy giờ kết thúc phiếu.
    to_time: str | None = Field(default=None, max_length=5)
    to_next_day: bool = False
    #: HCNS đã xác nhận riêng cho người KHÔNG bấm lượt nào cả ngày: chỉ sinh cặp TĂNG CA theo phiếu,
    #: chấp nhận ngày đó không có công ca chính (10/09/2026). Thiếu cờ thì những người ấy bị bỏ qua.
    cho_phep_ngay_trang: bool = False


class OtConfirmSkippedOut(BaseModel):
    employee_id: int
    employee_name: str | None = None
    reason: str


class OtConfirmDoneOut(BaseModel):
    employee_id: int
    employee_name: str
    kieu: str
    punches: list[OtConfirmPunchOut] = []


class OtConfirmResultOut(BaseModel):
    done: list[OtConfirmDoneOut]
    skipped: list[OtConfirmSkippedOut]


class RejectRequestIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)


class AppInfoOut(BaseModel):
    """`GET /app-info` — CÔNG KHAI, chỉ những gì trang Tải app cần."""

    phien_ban_toi_thieu: str
    apk_phien_ban: str | None = None
    apk_kich_thuoc: int | None = None
    co_apk: bool = False
    link_ios: str | None = None


class AppConfigOut(BaseModel):
    phien_ban_toi_thieu: str
    link_ios: str | None = None
    co_apk: bool = False
    apk_phien_ban: str | None = None
    apk_ten_tep: str | None = None
    apk_kich_thuoc: int | None = None
    apk_luc: datetime | None = None  # lúc nạp bản APK hiện tại

    @field_serializer("apk_luc")
    def _utc(self, dt: datetime | None) -> str | None:
        return _utc_z(dt)


