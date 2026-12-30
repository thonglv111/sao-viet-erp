"""Dựng SNAPSHOT phát hành — chụp routing/tổ/máy/định mức/khoán/vật tư tại thời điểm phát hành.

Nguyên tắc (spec §4.2):

  · CHỤP MỘT LẦN. Sau phát hành, xưởng sửa danh mục (đổi tổ, đổi định mức khoán) KHÔNG được làm
    xê dịch việc đã thả xuống — mọi số của công việc nằm ở đây, không đọc-sống lên routing.
  · MỘT BÀI GHÉP = MỘT CÔNG VIỆC (spec §3.3). Bước đã gộp vào bài ghép chỉ đẻ ĐÚNG MỘT công việc
    chung; các bước LSX bị nó phủ (`bai_ghep_cong_doan_map.lsx_step_key`) KHÔNG đẻ công việc riêng.
  · Số dẫn xuất (tiền khoán, sản lượng thực) KHÔNG chụp — tính lúc đọc ở pha thực thi.

Hàm ở đây THUẦN dựng-bản-ghi: nhận gói + phiên bản đã tạo, ghi công việc/phụ thuộc vào session,
KHÔNG commit (người gọi — `release.py` — chủ giao dịch).
"""
from __future__ import annotations

from ...phan_he import SAN_XUAT_TAI_XUONG, tat as _phan_he_tat, chu_con, chu_he_thong
from ...models.san_xuat import (
    BUOC_MAY,
    BUOC_THUE_NGOAI,
    CV_PHAT_HANH,
    SanXuatCongViec,
    SanXuatGoiPhatHanh,
    SanXuatNhom,
    SanXuatPhuThuoc,
)
from ...repositories.san_xuat_repo import SanXuatRepository
from ...models.don_vi_do import TRAM_CAI, TRAM_CON, TRAM_TO
from ..dong_giay import ban_do_tram, tram_cua, tren_dong_giay


def _num(x) -> float | None:
    """Numeric (Decimal) → float cho JSON; None giữ None."""
    return None if x is None else float(x)


class _SoPhatHanh:
    """HỘP SỐ DẪN XUẤT của gói phát hành — dựng service TRỄ, cache quy cách theo lệnh / theo bài.

    Bốn thứ đi cùng thẻ việc phải TÍNH mới có (không đọc thẳng được từ cột nào của bước): đơn giá
    hiệu dụng · câu diễn giải sản lượng của bước ngoài dòng · dải thời lượng chạy máy · thẻ quy
    cách rút gọn. Cả bốn đều cần đúng MỘT thứ đắt tiền — bộ biến quy cách (`quy_cach_bien(lsx)`
    hoặc `quy_cach_bien_cua_bai(bai)`, mà bản của bài còn phải chạy `tinh_so_to`) — nên gom về một
    hộp, dựng trễ và cache: mỗi lệnh / mỗi bài chỉ dựng quy cách MỘT lần cho cả gói.

    Vì sao chốt Ở ĐÂY chứ không lúc lập kế hoạch: mọi số trên đều ăn `sl_vao`/`sl_ra` và quy cách
    của lệnh, mà những thứ ấy còn đổi suốt lúc lập kế hoạch. Phát hành là ĐÚNG khoảnh khắc kế
    hoạch đóng băng, cũng là lúc mọi ảnh chụp khác của công việc được chụp — chốt sớm hơn thì số
    ghim lệch với số đang hiện trên màn Kế hoạch.

    (Tên cũ `_DonGiaHieuDung` — 10/09/2026 lớp này nhận thêm ba vai ở trên nên đổi tên cho khớp.)
    """

    def __init__(self, db) -> None:
        self.db = db
        self._svc = None
        self._qc_lsx: dict[int, dict] = {}
        self._qc_bai: dict[int, dict] = {}
        self._the: dict[tuple, dict | None] = {}
        self._cay = None
        self._vt_bai: dict[int, dict[int, float]] = {}

    def vat_tu_theo_bang(self, lsx_id: int | None) -> dict[int, float]:
        """Lệnh trong bài: định mức vật tư bước riêng theo số của bài (`vat_tu_theo_bang`)."""
        if lsx_id is None:
            return {}
        if lsx_id not in self._vt_bai:
            from ...models.lsx import Lsx

            lsx = self.db.get(Lsx, lsx_id)
            theo_bang: dict[int, float] = {}
            if lsx is not None:
                self._lsx_svc()._bai_ghep_dict(lsx, vat_tu_theo_bang=theo_bang)
            self._vt_bai[lsx_id] = theo_bang
        return self._vt_bai[lsx_id]

    def bo_phan(self, dept_id: int | None) -> int | None:
        """Bộ phận nhận của bước (07/11/2026). Bước mới lưu thẳng bộ phận; bước cũ còn trỏ nhóm
        thì đi ngược lên bộ phận chứa nhóm. Cây đọc MỘT lần cho cả gói."""
        if dept_id is None:
            return None
        if self._cay is None:
            from ..quyen_to import doc_cay

            self._cay = doc_cay(self.db)
        from .bo_phan import bo_phan_cua

        return bo_phan_cua(self._cay, int(dept_id))

    def _lsx_svc(self):
        if self._svc is None:
            from ...repositories.lsx_repo import LsxRepository
            from ..lsx_service import LsxService

            # `audit`/`sequence` = None: hàm dùng ở đây chỉ ĐỌC và tính, không ghi vết nào —
            # cùng cách `ke_hoach_vat_tu_service` dựng service chỉ để hỏi số.
            self._svc = LsxService(self.db, LsxRepository(self.db), None, None)
        return self._svc

    def _quy_cach_lsx(self, lsx_id: int) -> dict:
        if lsx_id not in self._qc_lsx:
            from ...models.lsx import Lsx
            from ..bien_cong_thuc import quy_cach_bien

            lsx = self.db.get(Lsx, lsx_id)
            self._qc_lsx[lsx_id] = (
                {**quy_cach_bien(lsx), **self._giay_song_cac_buoc(lsx_id)} if lsx is not None else {})
        return self._qc_lsx[lsx_id]

    def _giay_song_cac_buoc(self, lsx_id: int) -> dict:
        from ...repositories.lsx_repo import LsxRepository

        giays, songs = LsxRepository(self.db).giay_song_cac_buoc(lsx_id)
        return {"giays": giays, "songs": songs}

    def _quy_cach_bai(self, bg_id: int) -> dict:
        if bg_id not in self._qc_bai:
            from ...models.bai_ghep import BaiGhep
            from ...repositories.bai_ghep_repo import BaiGhepRepository
            from ..bai_ghep_service import BaiGhepService

            bg = self.db.get(BaiGhep, bg_id)
            svc = BaiGhepService(self.db, BaiGhepRepository(self.db), None, None)
            self._qc_bai[bg_id] = svc.quy_cach_bien_cua_bai(bg) if bg is not None else {}
        return self._qc_bai[bg_id]

    def quy_cach(self, *, lsx_id: int | None = None, bai_ghep_id: int | None = None) -> dict:
        """Bộ biến quy cách của nguồn số đứng sau bước: bài ghép thắng lệnh (bước chạy chung đo ở
        CẤP BÀI — `so_kem`/`so_mau` đã gộp của mọi thành viên)."""
        if bai_ghep_id:
            return self._quy_cach_bai(bai_ghep_id)
        return self._quy_cach_lsx(lsx_id) if lsx_id else {}

    def the(self, *, lsx_id: int | None = None, bai_ghep_id: int | None = None) -> dict | None:
        """Thẻ quy cách của bước. Chỉ THẺ mang con / tờ đang dùng của lệnh (`so_con_cua_lenh`) và giấy của
        bài; bộ biến `quy_cach` giữ nguyên để giờ chạy máy vẫn khớp màn lệnh và Xếp lịch."""
        khoa = (lsx_id, bai_ghep_id)
        if khoa not in self._the:
            rieng = self._giay_cua_bai(bai_ghep_id) if bai_ghep_id else {}
            if lsx_id and not bai_ghep_id:
                from ...repositories.bai_ghep_repo import so_con_cua_lenh

                rieng = {"so_con": so_con_cua_lenh(self.db, lsx_id)}
            the = the_quy_cach(
                {**self.quy_cach(lsx_id=lsx_id, bai_ghep_id=bai_ghep_id), **rieng})
            if lsx_id and not bai_ghep_id:
                the = self._theo_giay_bai(the, lsx_id)
            self._the[khoa] = the
        return self._the[khoa]

    def _theo_giay_bai(self, the: dict | None, lsx_id: int) -> dict | None:
        """Lệnh trong bài ghép chạy trên TỜ của bài: bước riêng của nó ghi giấy và khổ của bài, không
        phải giấy khai ở lệnh. Bài chưa chọn giấy thì giữ của lệnh."""
        from ...repositories.bai_ghep_repo import BaiGhepRepository

        bg_id = BaiGhepRepository(self.db).id_cua_lenh(lsx_id)
        if bg_id is None or not self._giay_cua_bai(bg_id):
            return the
        cua_bai = self.the(bai_ghep_id=bg_id) or {}
        khoa_giay = ("giay", "dinh_luong", "kho_nguyen", "kho_in")
        ra = {k: v for k, v in (the or {}).items() if k not in khoa_giay}
        ra.update({k: cua_bai[k] for k in khoa_giay if k in cua_bai})
        return ra or None

    def _giay_cua_bai(self, bg_id: int) -> dict:
        from ...models.bai_ghep import BaiGhep
        from ...models.vat_lieu_kho import GiayNguyen

        bg = self.db.get(BaiGhep, bg_id)
        giay = self.db.get(GiayNguyen, bg.giay_id) if bg is not None and bg.giay_id else None
        if giay is None:
            return {}
        ra = {"giay_ten": giay.ten}
        if giay.gsm:
            ra["gsm"] = float(giay.gsm)
        if giay.kho_dai and giay.kho_rong:
            ra["kho_nguyen_dai"], ra["kho_nguyen_rong"] = giay.kho_dai, giay.kho_rong
        return ra

    # ⚠️ `khoan_json()` GỠ 18/09/2026 (mg `0321`): bước lệnh không chọn đầu việc nữa. Việc khoán
    #    nay chọn LÚC GHI MẺ ở bàn tổ (`san_xuat_batch.piece_rate_id`) — sản xuất biết mính vừa
    #    làm việc gì, kế hoạch thì không đoán trước.

    # ⚠️ `don_vi_san_luong()` + `sl_dien_giai()` GỠ 18/09/2026 (mg `0324`) cùng công thức + đơn vị
    #    sản lượng ra của công đoạn. Bước ngoài dòng giấy mang xuống tổ đúng đơn vị người lập lệnh
    #    tự khai ở bước; không khai thì trống.

    def thoi_luong(self, cd, qc: dict) -> dict:
        """`{chay_phut, chay_phut_min, chay_phut_max}` của CẢ bước (chưa chia theo phân đoạn).

        Ba số này KHÔNG có cột sẵn — phải chạy `thoi_luong_buoc`, đúng engine mà màn Kế hoạch và
        Gantt đang dùng, để bàn tổ không nói một giờ khác với hai màn kia. Máy chưa khai dải tốc độ
        thì cả ba bằng nhau (râu co về một điểm), KHÔNG phải khoảng 0.

        Máy lấy từ `cd.may_id` (máy bước đã chọn), không lấy máy của DÒNG LỊCH: hai chỗ gần như
        luôn trùng, mà `cd.may_id` là thứ màn Kế hoạch hiển thị giờ theo — lệch nguồn là lệch số
        giữa hai màn nói về cùng một bước.
        """
        from ...models.may_thiet_bi import MayThietBi
        from ..lsx_service import thoi_luong_buoc

        may = self.db.get(MayThietBi, cd.may_id) if getattr(cd, "may_id", None) else None
        svc = self._lsx_svc()
        t = thoi_luong_buoc(cd, may, svc.sl_tinh_cua_buoc(cd, may, qc))
        dg = t["dien_giai"]
        return {
            "chay_phut": t["chay_phut"],
            "chay_phut_min": dg["chay_phut_min"],
            "chay_phut_max": dg["chay_phut_max"],
        }


def the_da_chup(the: dict | None) -> dict | None:
    """Thẻ quy cách ĐÃ CHỤP ở thẻ việc (`SanXuatCongViec.quy_cach_json`) khi trả ra màn.

    Thẻ chụp lúc phát hành nên thẻ cũ của lệnh in 1 mặt còn `muc_b` sót và `so_mau` đếm cả mặt B.
    Luật `muc_hieu_luc`: 1 mặt thì không có mặt B — sửa lúc ĐỌC để thẻ cũ đúng ngay, không cần
    migration (dữ liệu chụp giữ nguyên). Chỉ đụng khi thẻ nói rõ `cach_in == "mot_mat"` và có mực B."""
    if not the or the.get("cach_in") != "mot_mat" or not the.get("muc_b"):
        return the
    from ..thanh_phan_engine import dem_mau_cong_thuc

    ra = {k: v for k, v in the.items() if k != "muc_b"}
    muc_a = the.get("muc_a")
    if muc_a:
        phu = dem_mau_cong_thuc(muc_a, [], "mot_mat")[2]
        if phu > 0:
            ra["so_mau"] = float(phu)
    return ra


def the_quy_cach(qc: dict | None) -> dict | None:
    """THẺ QUY CÁCH rút gọn — đủ để đứng máy, không bê cả `lsx.quy_cach_json`.

    Số đọc qua `ngu_canh_lenh` chứ không đọc thẳng khoá JSON: cùng một thứ có tới ba tên khoá
    tuỳ đời ảnh chụp (`dai_in` · `kho_in_dai` · `dai`), mà hàm ấy là nơi DUY NHẤT trong hệ biết
    đủ cả ba. Kích thước nó trả về ở MÉT nên nhân lại 1.000 cho ra mm — đơn vị xưởng nói.

    Hai khổ gộp thành MỘT chuỗi `"640 × 450"`: thẻ này là thứ để ĐỌC, và tách bốn khoá số thì
    mỗi màn đọc lại tự ghép chuỗi theo một kiểu. Khoá nào không có số thì BỎ HẲN — thẻ rỗng
    trả None (cột `none_as_null`), vì một dict toàn `null` đọc như "có quy cách mà mất dữ liệu".
    Khổ tờ in 0 × 0 cũng bỏ khoá: nghĩa "in thẳng khổ giấy nguyên" do UI nói ra, giống màn lệnh.

    18/09/2026 thêm `kho_nguyen` · `cach_in` · `muc_a`/`muc_b`: thợ in đứng máy phải biết mặt nào
    chạy mực nào, "Số màu: 4" không nói được 3 + 1 hay 4 + 0. Mực chuẩn hoá qua `tap_muc`; lệnh cũ
    chỉ có số màu thì dựng tập bằng ĐÚNG luật `tap_muc_tu_so` của engine tính giá. Bài ghép truyền
    sẵn HỢP tập mực các thành viên (`quy_cach_bien_cua_bai`).
    """
    from ..bien_cong_thuc import ngu_canh_lenh
    from ..thanh_phan_engine import muc_hieu_luc, tap_muc, tap_muc_tu_so

    qc = qc or {}
    ctx = ngu_canh_lenh(qc)

    def _kho(dai: float, rong: float, cao: float = 0.0) -> str | None:
        # `ngu_canh_lenh` coi 0 là CHƯA BIẾT (xem docstring của nó) — giữ nguyên luật đó ở đây.
        if not (dai > 0 and rong > 0):
            return None
        ra = f"{round(dai * 1000):g} × {round(rong * 1000):g}"
        return f"{ra} × {round(cao * 1000):g}" if cao > 0 else ra

    def _so(v) -> float | None:
        return float(v) if v and float(v) > 0 else None

    muc_a, muc_b = tap_muc(qc.get("muc_a")), tap_muc(qc.get("muc_b"))
    if not muc_a and not muc_b:
        muc_a, muc_b = tap_muc_tu_so(qc.get("so_mau_a"), qc.get("so_mau_b"), qc.get("so_mau_pha"))
    # In 1 mặt thì không có mặt B, dù `muc_b` còn sót từ phiếu mẫu.
    muc_a, muc_b = muc_hieu_luc(muc_a, muc_b, (qc.get("quy_cach_in") or "").strip())

    # Giấy và Sóng tách ô (mg 0426; `giays`/`songs` do `_SoPhatHanh` gắn). Bình thường mỗi loại một
    # mã; lệnh cũ (trước luật) hoặc mã bị đổi loại sau khi lập lệnh mà có nhiều mã cùng loại thì ô là
    # DANH SÁCH, và nhiều GIẤY thì bỏ định lượng — ảnh chụp chỉ có gsm của giấy chính.
    giays = [t for t in (qc.get("giays") or []) if t]
    songs = [t for t in (qc.get("songs") or []) if t]
    nhieu_giay = len(giays) > 1
    the = {
        "giay": (giays if nhieu_giay else
                 giays[0] if giays else (qc.get("giay_ten") or "").strip() or None),
        # gsm là số xưởng nói ("giấy 150"), `ngu_canh_lenh` thì trả kg/m² cho công thức.
        "dinh_luong": None if nhieu_giay else _so(ctx["dinh_luong"] * 1000.0),
        "song": songs if len(songs) > 1 else (songs[0] if songs else None),
        "kho_nguyen": _kho(ctx["dai_nguyen"], ctx["rong_nguyen"]),
        "kho_in": _kho(ctx["dai_in"], ctx["rong_in"]),
        "kho_tp": _kho(ctx["dai_tp"], ctx["rong_tp"], ctx["cao_tp"]),
        "cach_in": (qc.get("quy_cach_in") or "").strip() or None,
        "so_mat": _so(ctx["so_mat"]),
        # Thẻ cho thợ đọc: số màu PHỦ giấy (mặt A + mặt B) như trước — biến `so_mau` nay là số kẽm.
        "so_mau": _so(ctx["so_mau_phu"]),
        "so_kem": _so(ctx["so_kem"]),
        "muc_a": muc_a or None,
        "muc_b": muc_b or None,
        "so_con": _so(ctx["so_con"]),
        "so_luong": _so(ctx["so_luong"]),
        "ghi_chu_ky_thuat": (qc.get("ghi_chu_ky_thuat") or "").strip() or None,
    }
    the = {k: v for k, v in the.items() if v is not None}
    return the or None


def _dinh_muc(cd, hanh_ly: dict, ty_le: float) -> dict:
    """Ảnh định mức nhân lực + thời gian của một bước (LSX hoặc bài ghép — cùng hình dạng).

    Ba số phút nhân `ty_le` = phần sản lượng của phân đoạn này: bước tách làm hai mẻ 5.000 tờ thì
    MỖI thẻ chạy nửa thời gian, ghim nguyên giờ của cả bước lên cả hai thẻ là nói dối gấp đôi.
    Chỉ phần CHẠY co giãn theo số — chuẩn bị máy và thời gian khác thì mẻ nào cũng tốn đủ, nên
    chúng không nhân (cùng luật với `lsxBuoc.ts` bên frontend).

    `chay_phut` đổi nguồn 10/09/2026: trước đọc cột `cd.chay_phut` (ô NHẬP ĐÈ, dormant từ chốt
    2026-08-04 nên thực tế luôn NULL ⇒ bàn tổ không có lấy một con số giờ nào), nay lấy từ chính
    engine `thoi_luong_buoc` — cùng nguồn với `chay_phut_min`/`chay_phut_max` mới thêm, ba số cùng
    thang mới so được với nhau.
    """
    tl = hanh_ly["thoi_luong"]
    return {
        # ⚠️ `so_nhan_cong_tieu_chuan` (kíp) · `nang_suat` · `don_vi_nang_suat` GỠ 18/09/2026
        #    (mg `0321`): bước tổ lấy thời lượng từ `so_gio_ke_hoach` gõ tay, bước máy từ tốc độ máy.
        "setup_phut": _num(getattr(cd, "setup_phut", None)),
        "chay_phut": round(tl["chay_phut"] * ty_le, 2),
        "chay_phut_min": round(tl["chay_phut_min"] * ty_le, 2),
        "chay_phut_max": round(tl["chay_phut_max"] * ty_le, 2),
        "phat_sinh_phut": _num(getattr(cd, "phat_sinh_phut", None)),
        # Cờ bước NGOÀI dòng giấy. Chụp cờ chứ không để màn hạ nguồn tự suy từ mã đơn vị: bước
        # khai tay mang đơn vị riêng (`kem`), luật `tren_dong_giay` chỉ chấm được trên bản ghi KẾ
        # HOẠCH. `sl_dien_giai` GỠ 18/09/2026 (mg `0324`).
        "ngoai_dong": hanh_ly["ngoai_dong"],
    }


def _hanh_ly(so: _SoPhatHanh, cd, *, lsx_id: int | None, bai_ghep_id: int | None,
             tram: dict[str, str]) -> dict:
    """HÀNH LÝ của thẻ việc — thứ một bước phải mang theo xuống tổ, tính MỘT LẦN cho cả bước.

    Nguyên tắc (`docs/superpowers/specs/2026-09-10-ban-to-du-thong-tin-design.md` §2): thẻ việc
    thả xuống tổ phải TỰ ĐỦ ĐỂ LÀM. Tổ trưởng không có quyền `lsx` nên không mở nổi hồ sơ lệnh, và
    lệnh thì còn sửa được sau khi phát hành (§4.2) — nên mọi thứ ở đây là ẢNH CHỤP, không phải cửa
    tra ngược.

    Đơn vị: chụp thẳng `don_vi_vao`/`don_vi_ra` của bước. Bước NGOÀI dòng giấy chỉ có đơn vị khi
    người lập lệnh tự khai ở bước (`lsx_service.tu_khai_don_vi`); lối lấp bằng đơn vị sản lượng của
    công đoạn GỠ 18/09/2026 (mg `0324`). Trong module Thực hiện SX hai cột ấy chỉ đóng vai đơn vị
    BẢN ĐỊA của bước, không ai đọc chúng để hỏi "bước này ở chặng nào".
    """
    qc = so.quy_cach(lsx_id=lsx_id, bai_ghep_id=bai_ghep_id)
    return {
        "don_vi_vao": cd.don_vi_vao,
        "don_vi_ra": cd.don_vi_ra,
        "ngoai_dong": not tren_dong_giay(cd.don_vi_vao, cd.don_vi_ra, tram),
        "thoi_luong": so.thoi_luong(cd, qc),
        "vat_tu_theo_bang": so.vat_tu_theo_bang(lsx_id),
        # Dặn dò của người lập kế hoạch (ô "Ghi chú kỹ thuật cho thợ"). KHÔNG chụp
        # `yeu_cau_ky_thuat`: câu đó viết cho NHÀ GIA CÔNG, không phải cho tổ trong xưởng.
        "ghi_chu": (getattr(cd, "ghi_chu", None) or "").strip() or None,
        "quy_cach_json": so.the(lsx_id=lsx_id, bai_ghep_id=bai_ghep_id),
        # Bộ phận nhận (07/11/2026): bước Nội bộ tới khay Kế hoạch bộ phận, CHƯA có nhóm. Bước gia
        # công không qua bộ phận nào.
        # Cờ `san_xuat_tai_xuong` (In Hà Phương): không khay bộ phận, không bước Giao — việc đi
        # thẳng thành sẵn sàng, `department_id` giữ tổ khai ở routing (có thể để trống).
        "bo_phan_id": (None if ((cd.loai_buoc or BUOC_MAY) == BUOC_THUE_NGOAI
                                or not _phan_he_tat(SAN_XUAT_TAI_XUONG))
                       else so.bo_phan(getattr(cd, "department_id", None))),
    }


def _khuon(db, cd) -> list[dict] | None:
    """Ảnh chụp các khuôn của bước, theo thứ tự kế hoạch chọn. `None` khi bước không trỏ khuôn nào
    (kể cả bước không cần dụng cụ).

    Đọc ĐÍCH DANH cột thay vì trả cả object: ảnh chụp phải là dữ liệu chết, không phải một hàng ORM
    còn sống mà lần đọc sau lại ra giá trị khác. Cùng lý do với `_vat_tu` ngay dưới.
    """
    from ...models.khuon_be import KhuonBe

    ra: list[dict] = []
    for kid in getattr(cd, "khuon_ids", None) or []:
        k = db.get(KhuonBe, kid)
        if k is None:
            continue
        ra.append({
            "id": k.id, "ma": k.ma, "ten": k.ten, "loai": k.loai,
            "dai_cm": _num(k.dai_cm), "rong_cm": _num(k.rong_cm),
        })
    return ra or None


def _vat_tu(cd, theo_bang: dict[int, float] | None = None) -> list[dict]:
    """Ảnh danh sách vật tư của bước (đọc quan hệ `.vat_tus` — đã snapshot mã/tên/đơn vị từ trước)."""
    out: list[dict] = []
    for vt in getattr(cd, "vat_tus", []) or []:
        out.append({
            "vat_tu_id": vt.vat_tu_id,
            "ma": vt.vat_tu_ma_snapshot,
            "ten": vt.vat_tu_ten_snapshot,
            "don_vi": vt.don_vi_snapshot,
            "so_luong": _num((theo_bang or {}).get(vt.id, vt.so_luong)),
        })
    return out


def _chia(tong, ty_les: list[float]) -> list[float | None]:
    """Chia `tong` theo `ty_les`; phần CUỐI gánh phần lẻ làm tròn ⇒ Σ khép ĐÚNG `tong`.

    Cùng cách khép tổng với `phan_doan.tach`: cột là NUMERIC(18,3), làm tròn từng phần rồi cộng
    lại là tổng trôi một tờ — mà lệch một tờ là lệch cả bảng cân đối vật tư lẫn định mức khoán.
    """
    if tong is None:
        return [None] * len(ty_les)
    t = float(tong)
    ra = [round(t * r, 3) for r in ty_les]
    ra[-1] = round(t - sum(ra[:-1]), 3)
    return ra


def _chia_theo_phan_doan(lich: list[tuple], cd) -> list[tuple]:
    """Số `(vào, ra)` của TỪNG phân đoạn lịch, Σ khép đúng số của bước.

    Tỉ lệ lấy từ CHÍNH CỤM (Σ `so_luong` của các dòng) — cùng MỘT đường với
    `phan_doan.ty_le_trong_cum` mà engine thời lượng đang dùng, đừng đẻ đường thứ hai:

      · suy từ `phan_doan_tong` kiểu 1/N là sai ngay khi ai đó chia 6.000 + 4.000;
      · lấy `so_luong_vao` của bước làm mẫu số thì bước chưa khai số (0) sẽ cho MỖI phân đoạn ăn
        TRỌN số của bước — nhân bản sản lượng, im lặng.

    Chia CẢ hai cột theo cùng tỉ lệ, không gán thẳng `so_luong` của dòng vào `so_luong_vao`: bước
    có hệ số quy đổi (in: vào tờ, ra con) mà chỉ chia một cột là hai cột nói hai thang khác nhau.
    """
    if len(lich) == 1 and lich[0][4] is None:
        # Bước CHƯA tách — giữ NGUYÊN số của bước (Decimal), không đi vòng qua float. Đây là
        # đường của mọi lệnh đang chạy, đừng để nó lệch một phần nghìn so với trước.
        return [(cd.so_luong_vao, cd.so_luong_ra)]
    n = len(lich)
    tong_cum = sum(float(r[4] or 0) for r in lich)
    ty_les = (
        [float(r[4] or 0) / tong_cum for r in lich] if tong_cum > 0 else [1.0 / n] * n
    )
    return list(zip(_chia(cd.so_luong_vao, ty_les), _chia(cd.so_luong_ra, ty_les)))


def _ten_phan_doan(ten: str | None, phan_doan_so: int, phan_doan_tong: int) -> str:
    """Tên công việc của một phân đoạn — bước chưa tách giữ nguyên tên bước.

    Tổ nhìn hai thẻ cùng công đoạn mà không có hậu tố thì không biết thẻ nào là mẻ nào. Cột
    `ten_cong_doan` là String(255) nên cắt phần TÊN chứ đừng cắt hậu tố: mất "lần 2/2" là mất
    đúng thứ dùng để phân biệt.
    """
    goc = ten or ""
    if phan_doan_tong <= 1:
        return goc
    hau_to = f" (lần {phan_doan_so}/{phan_doan_tong})"
    return goc[: 255 - len(hau_to)] + hau_to


def _checklist(cd, tieu_chi_theo_cd: dict[int, list]) -> list[dict] | None:
    """Checklist KCS của bước — lấy từ danh mục theo `cong_doan_id`. KCS kiểm được MỌI công đoạn
    (KCS theo lệnh, mg 0306); checklist chỉ là các tiêu chí gợi ý khi kiểm công đoạn đó.

    TRẢ None (không phải `[]`) khi công đoạn không có tiêu chí nào — "không có tiêu chí" khác
    "tiêu chí rỗng".

    Nguồn DUY NHẤT là danh mục — ô "Tiêu chí KCS bổ sung" của bước lệnh đã gỡ ở mg `0283`.
    Một tiêu chí chỉ là MỘT câu chữ (mg `0381`): bỏ `huong_dan`, `bat_buoc`, `nguon` khỏi ảnh chụp.
    `thu_tu` chụp theo VỊ TRÍ 1..n, không theo cột — nó là nửa khoá kết quả kiểm, phải duy nhất
    trong một công việc kể cả khi danh mục lỡ có hai dòng cùng `thu_tu`.
    """
    ds = tieu_chi_theo_cd.get(cd.cong_doan_id) if cd.cong_doan_id else None
    if not ds:
        return None
    return [
        {"tieu_chi_id": tc.id, "ma": tc.ma, "ten": tc.ten, "thu_tu": i}
        for i, tc in enumerate(ds, start=1)
    ]


def _moc_xep_lich(db, cd) -> tuple | None:
    """`(bắt_đầu, kết_thúc)` của MỘT bước lệnh theo bàn Xếp lịch, hoặc `None` nếu lệnh chưa xếp ở đó.

    Bước chạy chung của bài ghép không đi đường này (`cd` khi đó là `BaiGhepCongDoan`, không có
    `lsx_id`) — bàn Xếp lịch làm việc ở cấp lệnh, bài ghép giữ nguyên đường cũ.
    """
    lsx_id = getattr(cd, "lsx_id", None)
    if not lsx_id:
        return None
    from ..xep_lich.moc import moc_theo_buoc

    return moc_theo_buoc(db, [lsx_id]).get(cd.id)


def _cong_viec_theo_phan_doan(
    repo: SanXuatRepository,
    *,
    lich: list[tuple],
    cd,
    tieu_chi_theo_cd: dict[int, list],
    chung: dict,
    hanh_ly: dict,
) -> list[SanXuatCongViec]:
    """Đẻ MỘT công việc cho MỖI phân đoạn lịch của một bước; trả danh sách theo `phan_doan_so`.

    Dùng chung cho cả hai nhánh (bước riêng của lệnh + bước chạy chung của bài ghép) vì hai bên
    chỉ khác ở mấy khoá neo — gom vào `chung`. `lich` là kết quả `repo.lich_lsx_step` /
    `lich_bg_step`: mỗi phần tử `(may_id, start, finish, phan_doan_so, so_luong)`.

    Bước CHƯA vào kế hoạch (không dòng lịch nào) vẫn phải ra đúng một công việc — trước đây
    `thoi_gian_*_step` trả `(None, None, None)` và snapshot vẫn ghi; giữ nguyên hành vi đó bằng
    một phần tử giả, không thì lệnh phát hành khi chưa xếp giờ sẽ RỖNG bàn tổ.
    """
    if not lich:
        # Lệnh xếp ở bàn Xếp lịch KHÔNG có dòng `xep_lich_cong_doan` — mốc từng bước là số dẫn xuất
        # từ một mốc duy nhất của cả lệnh. Không lấy ở đây thì thẻ việc dưới xưởng ra trống giờ,
        # bàn tổ không xếp được thứ tự làm. Máy vẫn lấy từ chính bước (`cd.may_id`) ở dưới.
        moc = _moc_xep_lich(repo.db, cd)
        lich = [(None, moc[0], moc[1], 1, None)] if moc else [(None, None, None, 1, None)]
    tong = len(lich)
    so_luongs = _chia_theo_phan_doan(lich, cd)
    vao_buoc = float(cd.so_luong_vao or 0)
    ra: list[SanXuatCongViec] = []
    for (may_id, start, finish, phan_doan_so, _sl), (sl_vao, sl_ra) in zip(lich, so_luongs):
        # Phần sản lượng của phân đoạn này — hệ số co giãn của ba số phút chạy. Bước chưa tách (và
        # bước chưa khai số vào) về 1,0: giữ nguyên giờ của cả bước, không chia cho 0.
        ty_le = (float(sl_vao or 0) / vao_buoc) if vao_buoc > 0 and tong > 1 else 1.0
        cv = SanXuatCongViec(
            **chung,
            step_key=cd.step_key,
            # Cặp số phân đoạn ghi THÀNH CỘT chứ không chỉ nằm trong tên: "Phát hành cập nhật"
            # phải khớp công việc ↔ dòng lịch bằng số, không bằng cách đọc lại nhãn tiếng Việt.
            phan_doan_so=phan_doan_so, phan_doan_tong=tong,
            ten_cong_doan=_ten_phan_doan(cd.ten, phan_doan_so, tong),
            nhom_cong_doan=cd.nhom, loai_buoc=cd.loai_buoc or BUOC_MAY,
            # Việc Nội bộ CHƯA GIAO: không tổ, nằm ở bộ phận (07/11/2026). Nhóm chọn ở Kế hoạch bộ
            # phận lúc Giao. Bước không tìm ra bộ phận (dữ liệu cũ ngoài khối) giữ đường cũ: tổ
            # của bước, coi như đã giao.
            department_id=(None if hanh_ly["bo_phan_id"] is not None else cd.department_id),
            bo_phan_id=hanh_ly["bo_phan_id"],
            # Máy của bước là máy GỢI Ý (máy in từ bài tính giá); bộ phận đổi được, có lý do.
            may_id=may_id or cd.may_id,
            du_kien_bat_dau=start, du_kien_ket_thuc=finish,
            so_luong_vao=sl_vao, so_luong_ra=sl_ra,
            don_vi_vao=hanh_ly["don_vi_vao"], don_vi_ra=hanh_ly["don_vi_ra"],
            he_so_quy_doi=cd.he_so_quy_doi,
            # Định mức/khoán/vật tư KHÔNG chia theo phân đoạn: chúng là ĐỊNH MỨC (trên một đơn vị
            # / trên một lượt), chia nữa là chia hai lần. Sản lượng đã mang phần của phân đoạn —
            # và ba số PHÚT CHẠY thì có, vì chúng là tổng chứ không phải định mức (xem `_dinh_muc`).
            dinh_muc_json=_dinh_muc(cd, hanh_ly, ty_le),
            vat_tu_json=_vat_tu(cd, hanh_ly["vat_tu_theo_bang"]),
            # Dặn dò + thẻ quy cách: chụp CÙNG LÚC với vật tư, cùng lý do — thẻ việc phải tự đủ.
            ghi_chu=hanh_ly["ghi_chu"], quy_cach_json=hanh_ly["quy_cach_json"],
            # Con dao: chụp CÙNG LÚC với vật tư, cùng một lý do — bàn tổ và các màn theo dõi phải tự
            # đứng được, không tra ngược lệnh (lệnh còn sửa được sau khi phát). Nhà gia công thì
            # đọc từ đơn gia công (`tom_tat.nha_theo_cong_viec`), không chụp ở đây.
            khuon_json=_khuon(repo.db, cd),
            # Gọi lại `_checklist` cho TỪNG phân đoạn: mỗi dòng phải giữ bản JSON riêng, dùng
            # chung một list Python là sửa checklist của mẻ này lan sang mẻ kia.
            kcs_tieu_chi_json=_checklist(cd, tieu_chi_theo_cd),
            trang_thai=CV_PHAT_HANH,
        )
        repo.add(cv)
        repo.flush()
        # Phát hành = giao cả tổ (10/10/2026) — import tại chỗ: `thuc_thi` kéo theo cả chuỗi
        # bài ghép, đặt đầu file là vòng import.
        from .thuc_thi import giao_ca_to

        giao_ca_to(repo.db, cv)
        ra.append(cv)
    return ra


def cong_viec_buoc_bai(
    repo: SanXuatRepository,
    *,
    so: _SoPhatHanh,
    tram: dict,
    goi_id: int,
    phien_ban_so: int,
    bg_id: int,
    cd,
    nhom_id: int | None,
    tieu_chi_theo_cd: dict,
) -> list[SanXuatCongViec]:
    """Công việc (theo phân đoạn) của MỘT bước chạy chung của bài ghép. Phát hành gọi cho mọi bước
    chung."""
    return _cong_viec_theo_phan_doan(
        repo, lich=repo.lich_bg_step(cd.id), cd=cd,
        tieu_chi_theo_cd=tieu_chi_theo_cd,
        hanh_ly=_hanh_ly(so, cd, lsx_id=None, bai_ghep_id=bg_id, tram=tram),
        chung=dict(
            goi_id=goi_id, phien_ban_so=phien_ban_so,
            nhom_id=nhom_id, lsx_id=None, bai_ghep_id=bg_id,
            bai_ghep_cong_doan_id=cd.id,
        ),
    )


def cong_viec_buoc_lsx(
    repo: SanXuatRepository,
    *,
    so: _SoPhatHanh,
    tram: dict,
    goi_id: int,
    phien_ban_so: int,
    lsx_id: int,
    cd,
    nhom_id: int | None,
    tieu_chi_theo_cd: dict,
) -> list[SanXuatCongViec]:
    """Công việc (theo phân đoạn) của MỘT bước riêng của lệnh — cùng vai như `cong_viec_buoc_bai`."""
    return _cong_viec_theo_phan_doan(
        repo, lich=repo.lich_lsx_step(cd.id), cd=cd,
        tieu_chi_theo_cd=tieu_chi_theo_cd,
        hanh_ly=_hanh_ly(so, cd, lsx_id=lsx_id, bai_ghep_id=None, tram=tram),
        chung=dict(
            goi_id=goi_id, phien_ban_so=phien_ban_so,
            nhom_id=nhom_id, lsx_id=lsx_id, bai_ghep_id=None,
            lsx_cong_doan_id=cd.id,
        ),
    )


def dung_cong_viec(
    repo: SanXuatRepository,
    *,
    goi: SanXuatGoiPhatHanh,
    phien_ban_so: int,
    lsx_ids: set[int],
    bai_ghep_ids: set[int],
    nhom_by_lsx: dict[int, SanXuatNhom],
    tieu_chi_theo_cd: dict[int, list] | None = None,
) -> dict[str, list[SanXuatCongViec]]:
    """Đẻ công việc cho gói phát hành; trả map `step_key` → DANH SÁCH công việc theo phân đoạn.

    Trước 31/08/2026 map này là `step_key` → MỘT công việc, vì một bước chỉ có một dòng lịch. Từ
    khi tách được LẦN CHẠY (spec-thuc-te-vs-ke-hoach §2.4), một bước có N dòng lịch ⇒ N công việc,
    xếp theo `phan_doan_so`. Bước chưa tách vẫn ra danh sách MỘT phần tử — bên gọi không cần phân
    biệt hai trường hợp.

    Với bước LSX bị bài ghép phủ, `step_key` của nó cũng trỏ về danh sách công việc CHUNG — cạnh
    phụ thuộc chéo neo vào đúng bản ghi thực hiện chung.
    """
    cv_by_step: dict[str, list[SanXuatCongViec]] = {}
    tieu_chi_theo_cd = tieu_chi_theo_cd or {}
    so = _SoPhatHanh(repo.db)
    tram = ban_do_tram(repo.db)

    steps_by_lsx = {lsx_id: repo.routing_steps(lsx_id) for lsx_id in lsx_ids}

    # (1) Bước dùng chung của bài ghép — MỘT công việc mỗi bước, phủ nhiều bước LSX.
    covered_step_keys: set[str] = set()
    for bg_id in sorted(bai_ghep_ids):
        for cd in repo.bai_ghep_cong_doans(bg_id):
            covered = repo.covered_step_keys_of_cd(cd.id)
            covered_step_keys |= covered
            covered_lsx_ids = repo.lsx_ids_covered_by_cd(cd.id)
            # Nhóm của công việc chung: nếu mọi LSX được phủ cùng một nhóm thì gán nhóm đó, khác
            # nhau (bài ghép nối nhiều nhóm) thì để trống — phân bổ sản lượng theo nhóm ở pha sau.
            nhom_ids = {
                nhom_by_lsx[lid].id
                for lid in covered_lsx_ids
                if lid in nhom_by_lsx
            }
            nhom_id = next(iter(nhom_ids)) if len(nhom_ids) == 1 else None
            cvs = cong_viec_buoc_bai(
                repo, so=so, tram=tram, goi_id=goi.id, phien_ban_so=phien_ban_so,
                bg_id=bg_id, cd=cd, nhom_id=nhom_id, tieu_chi_theo_cd=tieu_chi_theo_cd,
            )
            cv_by_step[cd.step_key] = cvs
            for sk in covered:
                cv_by_step[sk] = cvs

    # (2) Bước RIÊNG của từng LSX — bỏ bước đã bị bài ghép phủ.
    for lsx_id in sorted(lsx_ids):
        grp = nhom_by_lsx.get(lsx_id)
        for cd in steps_by_lsx.get(lsx_id) or []:
            if cd.step_key in covered_step_keys:
                continue
            cv_by_step[cd.step_key] = cong_viec_buoc_lsx(
                repo, so=so, tram=tram, goi_id=goi.id, phien_ban_so=phien_ban_so,
                lsx_id=lsx_id, cd=cd, nhom_id=grp.id if grp else None,
                tieu_chi_theo_cd=tieu_chi_theo_cd,
            )

    return cv_by_step


def cong_doan_cuoi_theo_nhom(
    repo: SanXuatRepository,
    *,
    nhom_cua_lsx: dict[int, object],
    dinh_danh,
) -> dict[object, dict[object, set[int]]]:
    """{khoá nhóm: {định danh công đoạn cuối: {lsx_id}}} — NGUỒN DUY NHẤT của luật "công đoạn cuối
    của nhóm thành phẩm" (KCS theo lệnh, mg 0306), dùng chung cho snapshot lúc phát hành lẫn cửa
    soi trước phát hành.

    Luật: mỗi LSX thành viên lấy bước CUỐI routing (theo `thu_tu`, rồi id), bỏ bước còn chảy tiếp
    sang lệnh khác (đầu `truoc` của một cạnh nối chéo — nó là bán thành phẩm, không ra thành
    phẩm). Không xét tổ: công đoạn cuối do tổ nào làm cũng là chỗ ra thành phẩm. Các ứng viên cùng
    `dinh_danh(lsx_id, bước)` gộp làm một — hai lệnh chạy chung bước cuối trên MỘT bài ghép là MỘT
    công đoạn. `dinh_danh` trả None thì bỏ ứng viên.

    `nhom_cua_lsx`: {lsx_id: khoá nhóm}, lệnh không có nhóm thì vắng mặt."""
    lsx_ids = set(nhom_cua_lsx)
    chay_tiep = {truoc.id for truoc, _sau in repo.cross_lsx_edges_chi_tiet(lsx_ids)}
    ket: dict[object, dict[object, set[int]]] = {}
    for lsx_id in sorted(lsx_ids):
        steps = repo.routing_steps(lsx_id)
        if not steps or steps[-1].id in chay_tiep:
            continue
        khoa = dinh_danh(lsx_id, steps[-1])
        if khoa is None:
            continue
        ket.setdefault(nhom_cua_lsx[lsx_id], {}).setdefault(khoa, set()).add(lsx_id)
    return ket


def danh_dau_kcs_cuoi(
    repo: SanXuatRepository,
    *,
    lsx_ids: set[int],
    nhom_by_lsx: dict[int, SanXuatNhom],
    cv_by_step: dict[str, list[SanXuatCongViec]],
) -> dict[int, int]:
    """Đánh `la_kcs_cuoi` cho công đoạn cuối của MỖI nhóm (luật ở `cong_doan_cuoi_theo_nhom`).
    Đúng một công đoạn/nhóm → đánh cờ + chốt LSX thân chính. Nhiều hơn một → để cửa soi phát hành
    báo (không tự đoán).

    Công đoạn cuối bị TÁCH lần chạy: đánh dấu MỌI phân đoạn, không riêng phân đoạn cuối —
    `la_kcs_cuoi` là tính chất của BƯỚC. Thiếu cờ ở lần chạy 1 ⇒ số đạt của lần đó không có đường
    vào kho, và điều kiện "KCS đã kiểm hết công đoạn cuối" của đóng nhóm hụt đúng phần đó.

    Trả map nhom_id → lsx_id thân chính (chỉ nhóm xác định được)."""
    nhom_cua_lsx = {lid: g.id for lid in lsx_ids if (g := nhom_by_lsx.get(lid)) is not None}
    buoc_cuoi: dict[int, str] = {}

    def dinh_danh(lsx_id, buoc):
        cvs = cv_by_step.get(buoc.step_key)
        if not cvs:
            return None
        buoc_cuoi[lsx_id] = buoc.step_key
        return cvs[0].id

    than_chinh: dict[int, int] = {}
    for nhom_id, ung_vien in cong_doan_cuoi_theo_nhom(
        repo, nhom_cua_lsx=nhom_cua_lsx, dinh_danh=dinh_danh
    ).items():
        if len(ung_vien) != 1:
            continue
        (cac_lsx,) = ung_vien.values()
        lsx_id = min(cac_lsx)
        for cv in cv_by_step[buoc_cuoi[lsx_id]]:
            cv.la_kcs_cuoi = True
        than_chinh[nhom_id] = lsx_id
    return than_chinh


def dung_phu_thuoc(
    repo: SanXuatRepository,
    *,
    goi: SanXuatGoiPhatHanh,
    phien_ban_so: int,
    lsx_ids: set[int],
    nhom_by_lsx: dict[int, SanXuatNhom],
    cv_by_step: dict[str, list[SanXuatCongViec]],
) -> int:
    """Chụp cạnh phụ thuộc CHÉO giữa các LSX trong gói thành `san_xuat_phu_thuoc` (bước ghép §3.2).

    Chỉ nối cạnh mà CẢ hai đầu đều có công việc trong gói này; neo về công việc chung nếu đầu đó đã
    bị bài ghép phủ (nhờ `cv_by_step` đã map cả step_key bị phủ). Nhóm lấy từ LSX ĐÍCH (luôn có
    trong gói) — `cong_viec.nhom_id` có thể trống nếu đầu đó là bước dùng chung nối nhiều nhóm, mà
    cột `san_xuat_phu_thuoc.nhom_id` NOT NULL. Tỷ lệ ghép để trống — kế hoạch tinh chỉnh ở pha sau.

    Bước đã TÁCH lần chạy: nguồn là phân đoạn CUỐI, đích là phân đoạn ĐẦU. Nối vào phân đoạn đầu
    của nguồn là cho bước sau chạy khi mới xong 60% — đúng thứ mà tách lần chạy sinh ra để tránh."""
    dem = 0
    for truoc, sau in repo.cross_lsx_edges_chi_tiet(lsx_ids):
        nguon_ds = cv_by_step.get(truoc.step_key) or []
        dich_ds = cv_by_step.get(sau.step_key) or []
        if not nguon_ds or not dich_ds:
            continue
        nguon, dich = nguon_ds[-1], dich_ds[0]
        if nguon.id == dich.id:
            continue
        grp = nhom_by_lsx.get(sau.lsx_id) or nhom_by_lsx.get(truoc.lsx_id)
        if grp is None:
            continue  # không truy được nhóm (dữ liệu cũ) — bỏ cạnh còn hơn vỡ NOT NULL
        repo.add(SanXuatPhuThuoc(
            goi_id=goi.id, phien_ban_so=phien_ban_so,
            nhom_id=grp.id,
            nguon_cong_viec_id=nguon.id, dich_cong_viec_id=dich.id,
            don_vi_nguon=truoc.don_vi_ra, don_vi_dich=sau.don_vi_vao,
        ))
        dem += 1
    repo.flush()
    return dem


def cv_nguon_theo_id(cv_by_step: dict[str, list[SanXuatCongViec]], ids) -> list[SanXuatCongViec]:
    # Một việc chung đứng dưới nhiều `step_key` (của bài và của từng lệnh) ⇒ gom theo id.
    can = set(ids)
    return list({cv.id: cv for cvs in cv_by_step.values() for cv in cvs if cv.id in can}.values())


def dung_diem_toa(
    repo: SanXuatRepository,
    *,
    goi: SanXuatGoiPhatHanh,
    phien_ban_so: int,
    lsx_ids: set[int],
    bai_ghep_ids: set[int],
    nhom_by_lsx: dict[int, SanXuatNhom],
    cv_by_step: dict[str, list[SanXuatCongViec]],
) -> int:
    """Chụp cạnh TOẢ từ điểm-toả bài ghép sang từng nhánh LSX riêng thành `san_xuat_phu_thuoc`.

    Điểm toả = bước dùng chung CUỐI CÙNG trên dòng giấy của một LSX thành viên (theo `thu_tu`
    routing); đích = bước RIÊNG đầu tiên ngay sau đó của chính LSX đó. Chỉ nhận bước dùng chung
    nằm TRÊN DÒNG GIẤY (`tren_dong_giay`) — bước như ghi kẽm/CTP không đếm, tránh lấy nhầm điểm
    toả. LSX không còn bước riêng nào sau bước chung cuối (mọi bước đều dùng chung, hoặc bài ghép
    chưa có bước chung nào trên dòng giấy) thì không có gì để toả — bỏ qua, không phải lỗi.

    Điểm toả bị TÁCH lần chạy: MỖI phân đoạn một cạnh. Cạnh này không phải cổng chặn mà là đường
    tự chia sản lượng (`san_luong._toa_san_luong` chạy theo từng batch của CÔNG VIỆC NGUỒN) — chỉ
    nối phân đoạn cuối thì số của mẻ đầu không bao giờ toả xuống nhánh, mất im lặng. Đích thì
    ngược lại, chỉ MỘT: phân đoạn đầu của bước riêng."""
    if not bai_ghep_ids:
        return 0
    so_con = repo.thanh_vien_so_con(bai_ghep_ids)
    tram = ban_do_tram(repo.db)
    dem = 0
    dem_con = (TRAM_CON, TRAM_CAI)     # đã rời tờ: con và thành phẩm chia như nhau
    tong_con: dict[int, int] = {}      # bài → Σ số con mọi lệnh
    nhanh_toa: dict[tuple, list] = {}  # các phân đoạn điểm toả → [(cạnh của phân đoạn đầu, việc cần chia kế hoạch)]
    for lsx_id in sorted(lsx_ids):
        con = so_con.get(lsx_id)
        if not con or con <= 0:
            continue
        steps = repo.routing_steps(lsx_id)
        diem_toa_idx = None
        for i, cd in enumerate(steps):
            cvs = cv_by_step.get(cd.step_key)
            if not cvs or cvs[0].bai_ghep_id is None:
                continue
            if not tren_dong_giay(cd.don_vi_vao, cd.don_vi_ra, tram):
                continue
            diem_toa_idx = i
        if diem_toa_idx is None:
            continue
        nguon_cvs = cv_by_step[steps[diem_toa_idx].step_key]
        dich_cd = next(
            (
                cd for cd in steps[diem_toa_idx + 1:]
                if (cv_by_step.get(cd.step_key)
                    and cv_by_step[cd.step_key][0].bai_ghep_id is None)
            ),
            None,
        )
        if dich_cd is None:
            continue
        dich_cv = cv_by_step[dich_cd.step_key][0]
        grp = nhom_by_lsx.get(lsx_id)
        if grp is None:
            continue
        don_vi_ra = steps[diem_toa_idx].don_vi_ra
        don_vi_vao = dich_cd.don_vi_vao
        tram_ra, tram_vao = tram_cua(don_vi_ra, tram), tram_cua(don_vi_vao, tram)
        # Nhận biết theo TRẠM dòng giấy (spec 6.5); ngoài dòng giấy mới so mã đơn vị.
        cung_dv = (tram_vao == tram_ra if tram_vao and tram_ra
                   else bool(don_vi_vao) and don_vi_vao == don_vi_ra)
        bai_id = nguon_cvs[0].bai_ghep_id
        if bai_id not in tong_con:
            tong_con[bai_id] = sum(repo.thanh_vien_so_con({bai_id}).values())
        # Bảng 6.5: tờ → con mỗi lệnh số tờ × con; tờ → tờ nguyên số tờ; con → con chia theo tỷ lệ con.
        theo_ty_le = tram_ra in dem_con and tram_vao in dem_con
        he_so_chia = con / tong_con[bai_id] if theo_ty_le else (1.0 if cung_dv else float(con))
        if theo_ty_le:
            quy_tac = (f"Điểm toả bài ghép: số ra chung chia theo tỷ lệ {chu_con()}, lệnh này {con}/"
                       f"{tong_con[bai_id]}")
        elif cung_dv:
            quy_tac = f"Điểm toả bài ghép: giao nguyên {chu_he_thong(don_vi_ra)} chung, mỗi {chu_he_thong(don_vi_ra)} cho {con} {chu_con()} của lệnh"
        else:
            quy_tac = (f"Điểm toả bài ghép: 1 {chu_he_thong(don_vi_ra or '?')} chung → {con} "
                       f"{chu_he_thong(don_vi_vao or '?')} riêng của lệnh")
        # Bước riêng nhận TỜ GHÉP chạy qua mấy bước tờ → tờ rồi mới đổi ra con: mỗi bước ấy nhận đủ số
        # tờ của bài, còn bước đổi (Cắt / Bế) phải theo số con CỦA LỆNH TRONG BÀI, dù đứng sau mấy bước.
        viec_to = [cv_by_step[dich_cd.step_key]]
        if cung_dv and tram_ra == TRAM_TO:
            viec_to = []
            for cd in steps[diem_toa_idx + 1:]:
                cvs = cv_by_step.get(cd.step_key)
                if not cvs or cvs[0].bai_ghep_id is not None:
                    continue
                if tram_cua(cd.don_vi_vao, tram) != TRAM_TO:
                    break
                viec_to.append(cvs)
                if cd.don_vi_ra and tram_cua(cd.don_vi_ra, tram) != TRAM_TO:
                    # Trần ghi mẻ + "còn thiếu" (`dau_vao.tran_ghi`, `board._con_thieu`) đọc hệ số này.
                    for dcv in cvs:
                        dcv.he_so_quy_doi = float(con)
                    break
        canh_dau = None
        for nguon_cv in nguon_cvs:
            canh = SanXuatPhuThuoc(
                goi_id=goi.id, phien_ban_so=phien_ban_so,
                nhom_id=grp.id,
                nguon_cong_viec_id=nguon_cv.id, dich_cong_viec_id=dich_cv.id,
                ty_le_ghep=float(con), he_so_chia=he_so_chia,
                don_vi_nguon=don_vi_ra, don_vi_dich=don_vi_vao,
                quy_tac_quy_doi=quy_tac,
            )
            repo.add(canh)
            canh_dau = canh_dau or canh
            dem += 1
        if cung_dv or theo_ty_le or (tram_ra == TRAM_TO and tram_vao in dem_con):
            nhanh_toa.setdefault(tuple(c.id for c in nguon_cvs), []).append((canh_dau, viec_to))
    repo.flush()
    # Kế hoạch vào của bước riêng chia ĐÚNG như số toả sẽ chia (E2E 27/09/2026: Cắt nhận 2.583 tờ ghép mà
    # khối kế hoạch in "1.330 tờ in" theo bình bài riêng). Bước tách lần chạy thì giữ tỷ lệ cũ.
    from .san_luong import chia_theo_nhanh

    for nguon_ids, muc in nhanh_toa.items():
        tong_ra = sum(float(n.so_luong_ra or 0) for n in cv_nguon_theo_id(cv_by_step, nguon_ids))
        if tong_ra <= 0:
            continue
        phan_chia = chia_theo_nhanh(tong_ra, [c for c, _v in muc])
        for canh, viec_to in muc:
            for dcvs in viec_to:
                cu = sum(float(d.so_luong_vao or 0) for d in dcvs)
                for dcv in dcvs:
                    phan = float(dcv.so_luong_vao or 0) / cu if cu > 0 else 1.0 / len(dcvs)
                    dcv.so_luong_vao = round(phan_chia[canh.id] * phan, 2)
    repo.flush()
    return dem
