"""Thực hiện sản xuất — SẢN LƯỢNG: ghi batch + lot đầu vào (Giai đoạn 3, §10.3 · §11.1).

Điều phối lệnh GHI batch sản lượng. Tuân §18 như lát phiên-chạy: kiểm quyền tại service (đúng
tổ trưởng) → transaction → ghi audit → (SSE do router phát sau commit). Truy vấn/ghi DB nằm ở
`repositories/san_xuat_san_luong_repo.py`; ở đây chỉ luật.

Luật cứng (§11.1): `tong = tot + hong` (dung sai làm tròn 3 số lẻ); hỏng ghi kèm mô tả tự do
(`mo_ta_loi`, tuỳ chọn) — danh mục lý do/lỗi ĐÃ GỠ. Chọn lot đầu vào (§10.3) dựng quan hệ truy vết
mẻ công đoạn trước → batch đầu ra.

Từ 18/09/2026 (mg `0318`) mẻ ghi theo CÔNG VIỆC KHOÁN của tổ, bắt buộc, kèm các VIỆC PHÁT SINH đã
làm — kiểm + chụp ảnh ở `viec_khoan.chuan_hoa_khi_ghi`. Việc phát sinh KHÔNG cộng vào `tong` /
`tot` / `hong`: nó là con số ĐỨNG CẠNH sản lượng (*"mẻ sản lượng 3.000 và thay kẽm 2"*), không đi
vào tiến độ, bàn giao, KCS hay nhập kho. Tầng CHIA sản lượng cho từng người GỠ HẲN cùng ngày —
chủ xưởng: *"ghi nhận thế thôi, đừng có chia bất cứ gì"*.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..nhat_ky_thao_tac import ghi_thao_tac
from ...phan_he import KCS, tat
from ...models.san_xuat import BUOC_THUE_NGOAI, CV_DANG_CHAY, CV_HOAN_THANH, CV_TAM_DUNG
from ...models.san_xuat_san_luong import (
    BG_DE_XUAT,
    BG_XAC_NHAN,
    SanXuatBanGiao,
    SanXuatBatch,
    SanXuatBatchLotVao,
    SanXuatKetQuaNhanh,
)
from ...repositories.don_vi_do_repo import DonViDoRepository, nhan_don_vi
from ...repositories.san_xuat_repo import SanXuatRepository
from ...repositories.san_xuat_san_luong_repo import SanXuatSanLuongRepository
from ..gio_xuong import moc_tu_client, ve_gio_xuong, ve_utc_that
from ..ky_luong_guard import ly_do_ky_luong_da_khoa
from .dau_vao import _so, bang_dv_viec, kiem_giam_buoc_sau, kiem_tran_ghi, tran_buoc_sau
from .nguoi_ghi import (
    chot_nguoi,
    chot_nguoi_xuong,
    chuan_so_luong_nguoi,
    dat_so_luong,
    ghi_nguoi,
    ghi_tung_nguoi_o_xuong,
    sua_nguoi,
    sua_nguoi_xuong,
)
from .nguoi_trong_me import ngay_cua_me
from . import quyen_xuong
from .thuc_thi import _gate, _kiem_version, _moc
from .viec_khoan import anh_chup_tuy_chon, chuan_hoa_khi_ghi, chup_lai_bac, quy_cach_cua_viec

# Dung sai làm tròn cho ràng buộc tong = tot + hong: cột Numeric(18,3) nên nửa bậc số lẻ cuối là
# 0.0005 — quá ngưỡng này coi như nhập lệch chứ không phải sai số làm tròn.
_EPS = 0.0005
# Chỉ ghi sản lượng cho công việc ĐÃ khởi động (đang chạy / tạm dừng / đã xong) — chưa bắt đầu thì
# chưa có gì để ghi.
_TRANG_THAI_GHI_DUOC = (CV_DANG_CHAY, CV_TAM_DUNG, CV_HOAN_THANH)
# Độ lệch đồng hồ chấp nhận giữa máy tổ gõ giờ và máy chủ khi chặn mẻ ở tương lai.
_LECH_DONG_HO = timedelta(minutes=5)
# Mẻ Y HỆT (cùng việc, người, cửa sổ giờ, số) ghi lại trong khoảng này = một lần bấm bị gửi lại.
_CHONG_GHI_LAI = timedelta(seconds=30)


def _so_khong_am(x, ten: str) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"{ten} không hợp lệ.")
    if v != v or v in (float("inf"), float("-inf")):  # NaN/inf
        raise ValueError(f"{ten} không hợp lệ.")
    if v < 0:
        raise ValueError(f"{ten} không được âm.")
    return v


def _ket_qua_batch(cv, batch: SanXuatBatch | None, ket_qua_lsx: list[dict] | None = None) -> dict:
    return {
        "cong_viec_id": cv.id,
        "department_id": cv.department_id,
        "trang_thai": cv.trang_thai,
        "version": cv.version,
        "batch_id": batch.id if batch is not None else None,
        "ket_qua_lsx": ket_qua_lsx or [],
    }


def he_so_nhanh_toa(canh) -> float:
    """Một đơn vị đầu RA của điểm toả thành bao nhiêu đơn vị ĐẦU VÀO của bước riêng nhận.

    Bước nhận ăn con/thành phẩm ⇒ × số con/tờ ghép (`ty_le_ghep`). Bước nhận ăn CÙNG đơn vị với
    điểm toả (tờ ghép vào Cắt thành phẩm) ⇒ × 1: tờ → con là việc của chính bước đó, hệ số của nó
    đã là số con/tờ ghép (`snapshot.dung_diem_toa`). Nhân ở đây nữa là nhân hai lần — E2E 27/09/2026
    ra "10.320 tờ" cho 2.580 tờ ghép và trần ghi mẻ 41.280 con."""
    if canh.he_so_chia is not None:
        return float(canh.he_so_chia)
    nguon = (canh.don_vi_nguon or "").strip()
    if nguon and nguon == (canh.don_vi_dich or "").strip():
        return 1.0
    return float(canh.ty_le_ghep or 0)


def chia_theo_nhanh(tot: float, canhs: list) -> dict[int, float]:
    """`{canh.id: phần của nhánh}` từ `tot` đơn vị RA của bước chung — hàm DUY NHẤT tính phần này.

    Hệ số ≥ 1 (hay gói cũ) nhân thẳng. Hệ số < 1 là tỷ lệ chia số ra cho các lệnh (spec 6.5): chia
    phần dư lớn nhất để cộng lại đúng `tot`, bằng nhau thì cạnh id nhỏ hơn được trước."""
    ra = {c.id: round(tot * he_so_nhanh_toa(c), 3) for c in canhs}
    w = {c.id: float(c.he_so_chia) for c in canhs
         if c.he_so_chia is not None and float(c.he_so_chia) < 1}
    if not w:
        return ra
    buoc = 1.0 if abs(tot - round(tot)) < _EPS else 0.001
    don = tot / buoc
    tong_w = sum(w.values())
    # Đủ mặt mọi lệnh thì chia trọn `tot`; thiếu nhánh (lệnh toả ở chỗ khác) thì chỉ chia phần của chúng.
    du_mat = tong_w > 1 - 1e-4
    tho = {i: don * x / (tong_w if du_mat else 1.0) for i, x in w.items()}
    phai = round(don) if du_mat else int(don * tong_w + 1e-6)
    nguyen = {i: int(v + 1e-6) for i, v in tho.items()}
    for i in sorted(w, key=lambda i: (-round(tho[i] - nguyen[i], 6), i))[:phai - sum(nguyen.values())]:
        nguyen[i] += 1
    ra.update({i: round(n * buoc, 3) for i, n in nguyen.items()})
    return ra


def _chia_lai(db: Session, repo: SanXuatSanLuongRepository, *, cv, batch, tot: float, actor) -> None:
    """Số của mẻ điểm toả đổi ⇒ chia lại TẠI CHỖ: giữ nguyên dòng kết quả và lần giao của từng nhánh
    (phiếu giao gia công trỏ vào lần giao), chỉ thêm / xoá khi phần của nhánh từ 0 lên hay về 0.
    KHÔNG commit."""
    from ...repositories.thue_gia_cong_repo import ThueGiaCongRepository

    canh = repo.canh_toa_di_tu(cv.id)
    phan = chia_theo_nhanh(tot, canh) if tot > 0 else {}
    moi_cua_dich = {c.dich_cong_viec_id: phan.get(c.id, 0.0) for c in canh}
    tgc = ThueGiaCongRepository(db)
    da_co: set[int] = set()
    for kq in repo.ket_qua_nhanh_cua_batch(batch.id):
        bg = db.get(SanXuatBanGiao, kq.ban_giao_id) if kq.ban_giao_id else None
        sl = moi_cua_dich.get(bg.dich_cong_viec_id, 0.0) if bg is not None else 0.0
        if repo.da_dung_nhanh(batch.id, kq.lsx_id) > sl + _EPS:
            raise ValueError("Bước sau đã lấy nhiều hơn phần chia mới của lệnh — không giảm xuống số này được.")
        if bg is not None:
            phieu = tgc.phieu_giao_song_cua_ban_giao(bg.id)
            da_giao = sum(so for _ma, so in phieu)
            if da_giao > sl + _EPS:
                raise ValueError(
                    f"Đã mang đi gia công ({', '.join(sorted({ma for ma, _so in phieu}))}) "
                    f"{da_giao:g}, phần chia mới chỉ còn {sl:g} — huỷ lần mang đi ở màn Thuê gia công trước.")
        if sl <= 0:
            repo.delete(kq)
            repo.flush()
            if bg is not None:
                repo.delete(bg)
            continue
        da_co.add(bg.dich_cong_viec_id)
        if abs(float(kq.so_luong) - sl) > _EPS:
            kq.so_luong = sl
            bg.so_luong = sl
            bg.version += 1
    repo.flush()
    _toa_san_luong(db, repo, cv=cv, batch=batch, tot=tot, actor=actor, bo_qua=da_co)


def _toa_san_luong(
    db: Session, repo: SanXuatSanLuongRepository, *, cv, batch: SanXuatBatch, tot: float, actor,
    bo_qua: set[int] = frozenset(),
) -> list[dict]:
    """Tự TOẢ sản lượng TỐT của một batch điểm-toả sang các nhánh LSX riêng (§ điểm toả bài ghép).

    Mỗi cạnh `SanXuatPhuThuoc` xuất phát từ `cv` (điểm toả, do `dung_diem_toa` sinh lúc phát hành)
    mang `ty_le_ghep` = số con/tờ của lệnh đích — quy `tot` ra đơn vị vào của nhánh qua
    `he_so_nhanh_toa` (bước nhận ăn tờ thì giữ nguyên số tờ ghép), rồi bàn
    giao THẲNG dạng đã xác nhận (không qua đề xuất/xác nhận hai bên): số này suy MỘT CHIỀU từ
    `tot`, không thể vượt, nên không cần vòng thương lượng như bàn giao người khai tay (§11.2)."""
    if tot <= 0:
        return []
    canh = repo.canh_toa_di_tu(cv.id)
    if not canh:
        return []
    ket_qua: list[dict] = []
    now = _moc()
    phan = chia_theo_nhanh(tot, canh)
    dich = {c.dich_cong_viec_id: repo.cong_viec(c.dich_cong_viec_id) for c in canh}
    ma = SanXuatRepository(db).lsx_nhan({d.lsx_id for d in dich.values() if d is not None and d.lsx_id})
    for c in canh:
        dich_cv = dich[c.dich_cong_viec_id]
        if dich_cv is None or dich_cv.lsx_id is None or not c.ty_le_ghep or dich_cv.id in bo_qua:
            continue
        sl_nhanh = phan[c.id]
        if sl_nhanh <= 0:
            continue
        don_vi_nhanh = c.don_vi_dich or dich_cv.don_vi_vao or batch.don_vi
        # Bước nhận thuê ngoài: bán thành phẩm CHỜ mang đi — phiếu giao gia công nhận và nối vào đúng lần này.
        cho_mang_di = dich_cv.tgc_viec_id is not None
        kq = SanXuatKetQuaNhanh(
            batch_id=batch.id, lsx_id=dich_cv.lsx_id, so_luong=sl_nhanh, don_vi=don_vi_nhanh,
        )
        repo.add(kq)
        bg = SanXuatBanGiao(
            nguon_cong_viec_id=cv.id,
            dich_cong_viec_id=dich_cv.id,
            cung_to=False,
            so_luong=sl_nhanh,
            don_vi=don_vi_nhanh,
            trang_thai=BG_DE_XUAT if cho_mang_di else BG_XAC_NHAN,
            de_xuat_by_id=getattr(actor, "id", None),
            de_xuat_luc=now,
            xac_nhan_by_id=None if cho_mang_di else getattr(actor, "id", None),
            xac_nhan_luc=None if cho_mang_di else now,
        )
        repo.add(bg)
        repo.flush()
        kq.ban_giao_id = bg.id
        ket_qua.append({
            "lsx_id": dich_cv.lsx_id, "lsx_ma": ma.get(dich_cv.lsx_id, ("",))[0], "so_luong": sl_nhanh, "don_vi": don_vi_nhanh,
            "ban_giao_id": bg.id,
        })
    return ket_qua


def _chuan_hoa_lot(
    repo: SanXuatSanLuongRepository, dich_cv, don_vi_mac_dinh: str, raw: dict,
    dv_ten: dict[str, str],
) -> SanXuatBatchLotVao:
    """Dựng một dòng lot đầu vào từ payload thô, kiểm §10.3. KHÔNG add vào session (caller làm).
    Nguồn duy nhất là mẻ đầu ra của công đoạn trước (lot BTP trong kho đã gỡ 17/09/2026)."""
    so_luong = _so_khong_am(raw.get("so_luong"), "Số lượng lot")
    if so_luong <= 0:
        raise ValueError("Số lượng lot phải lớn hơn 0.")
    don_vi = (raw.get("don_vi") or don_vi_mac_dinh or "").strip()
    if not don_vi:
        raise ValueError("Lot đầu vào chưa có đơn vị.")

    nguon_batch_id = raw.get("nguon_batch_id")
    if not nguon_batch_id:
        raise ValueError("Lot từ công đoạn trước phải chọn batch nguồn.")
    nguon = repo.batch(int(nguon_batch_id))
    if nguon is None:
        raise ValueError("Không tìm thấy batch nguồn của lot đầu vào.")
    if nguon.cong_viec_id == dich_cv.id:
        raise ValueError("Batch nguồn không được trùng chính công việc đang ghi.")
    # Batch nguồn là điểm toả bài ghép (đã tách theo LSX) — công việc đang ghi phải THUỘC một
    # LSX có phần trong đó, và không được dùng vượt phần đã toả cho LSX của chính nó.
    if dich_cv.lsx_id is not None and repo.co_ket_qua_nhanh(nguon.id):
        kq = repo.ket_qua_nhanh_cua(nguon.id, dich_cv.lsx_id)
        if kq is None:
            raise ValueError(
                "Batch nguồn đã toả theo từng lệnh sản xuất — lệnh này không có phần trong đó."
            )
        da_dung = repo.da_dung_nhanh(nguon.id, dich_cv.lsx_id)
        if da_dung + so_luong > float(kq.so_luong) + _EPS:
            raise ValueError(
                f"Vượt phần đã toả cho lệnh sản xuất này "
                f"({float(kq.so_luong):g} {nhan_don_vi(dv_ten, kq.don_vi)})."
            )

    return SanXuatBatchLotVao(
        nguon_batch_id=int(nguon_batch_id),
        so_luong=so_luong,
        don_vi=don_vi,
    )


def _aware(dt: datetime) -> datetime:
    """SQLite trả datetime NAIVE (vốn là UTC) — ép nhãn UTC trước khi so với `_moc()`."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _khoang_luc_bam(db: Session, repo: SanXuatSanLuongRepository, cv) -> tuple[datetime, datetime]:
    """Cửa sổ lần ghi khi tổ KHÔNG gõ giờ (10/10/2026, chủ xưởng: *"thời gian sẽ theo cái nút ghi
    sản lượng"*): kết thúc = lúc bấm; bắt đầu = kết thúc lần ghi gần nhất, chưa ghi lần nào thì đầu
    phiên chạy đầu tiên — đúng mốc hộp Ghi sản lượng vẫn gợi ý trước đây."""
    from ...repositories.san_xuat_thuc_thi_repo import SanXuatThucThiRepository

    bay_gio = _moc()
    tt = SanXuatThucThiRepository(db)
    cuoi_me = [_aware(b.ket_thuc) for b in repo.cac_batch(cv.id)
               if b.ket_thuc is not None and _aware(b.ket_thuc) <= bay_gio]
    if cuoi_me:
        bat_dau = max(cuoi_me)
        # Không lùi quá đầu phiên ĐANG MỞ (L-SX-43): tạm dừng từ tháng trước rồi chạy lại hôm nay thì
        # lần ghi mới bắt đầu từ phiên mới, không nối đuôi lần ghi tháng trước.
        mo = tt.phien_dang_mo(cv.id)
        if mo is not None and mo.bat_dau is not None and _aware(mo.bat_dau) <= bay_gio:
            bat_dau = max(bat_dau, _aware(mo.bat_dau))
    else:
        dau_phien = [_aware(p.bat_dau) for p in tt.cac_phien(cv.id)
                     if p.bat_dau is not None and _aware(p.bat_dau) <= bay_gio]
        bat_dau = min(dau_phien) if dau_phien else bay_gio
    return _keo_khoi_ky_khoa(db, bat_dau, bay_gio), bay_gio


def _keo_khoi_ky_khoa(db: Session, bat_dau: datetime, ket_thuc: datetime) -> datetime:
    """Kỳ khoán xếp lần ghi theo NGÀY của `bat_dau` (`ngay_cua_me`). Phiên chạy liền từ tháng đã chốt
    lương mà để `bat_dau` lùi vào đó là đổi số dưới chân bảng lương đã chốt (L-SX-43, chủ chốt
    26/10/2026: không lùi vào kỳ lương đã chốt / đã chi) ⇒ kẹp về 00:00 giờ xưởng đầu tháng mở kế
    tiếp, không vượt quá `ket_thuc`. Tháng của `ket_thuc` cũng đã khoá thì để nguyên — cửa
    `ly_do_ky_luong_da_khoa` ở `tao_batch` chặn."""
    ngay = ngay_cua_me(bat_dau)
    het = ngay_cua_me(ket_thuc)
    while ngay is not None and het is not None and ngay <= het             and ly_do_ky_luong_da_khoa(db, ngay, viec="ghi sản lượng"):
        nam, thang = (ngay.year + 1, 1) if ngay.month == 12 else (ngay.year, ngay.month + 1)
        dau = ve_utc_that(datetime(nam, thang, 1, tzinfo=timezone.utc))
        if dau > ket_thuc:
            break
        bat_dau, ngay = dau, ngay_cua_me(dau)
    return bat_dau


def tao_batch(
    db: Session,
    *,
    user,
    cong_viec_id: int,
    bat_dau: datetime | None = None,
    ket_thuc: datetime | None = None,
    tong,
    tot,
    hong=0,
    don_vi: str | None = None,
    mo_ta_loi: str | None = None,
    ghi_chu: str | None = None,
    lot_vao: list[dict] | None = None,
    phat_sinh: list[dict] | None = None,
    nguoi_ids: list[int] | None = None,
    tuy_chon: dict[str, float] | None = None,
    mat_in: str | None = None,
    tu_giao: bool = True,
    so_luong_nguoi: dict[int, float] | None = None,
    ngay_lam: date | None = None,
    hong_nguoi: dict[int, float] | None = None,
) -> dict:
    """Ghi MỘT batch sản lượng (§11.1) + lot đầu vào (§10.3) + việc khoán & phát sinh (§7.1).

    Ràng buộc: `tong = tot + hong`. Đơn vị bỏ trống ⇒ lấy `don_vi_ra` của công việc (đơn vị bản
    địa công đoạn). Khoán được tự lấy theo công đoạn nguồn. `phat_sinh` là
    `[{phat_sinh_id, so_luong}]`, cho phép rỗng. `nguoi_ids` = người làm lần này: người tổ mình tổ
    tick + người tổ khác tổ thêm thẳng (`nguoi_ghi.chot_nguoi`).

    Không truyền giờ (hộp Ghi sản lượng từ 10/10/2026) ⇒ giờ theo lúc bấm, xem `_khoang_luc_bam`.

    `tu_giao` = ghi xong tự đề xuất giao lần ghi này sang chặng sau (`_tu_de_xuat_giao`); test dựng
    sẵn mẻ để thử Đề xuất giao bằng tay thì tắt."""
    repo = SanXuatSanLuongRepository(db)
    cv = repo.cong_viec(cong_viec_id)
    if cv is None:
        raise ValueError("Không tìm thấy công việc.")
    if cv.tgc_viec_id is not None:
        from ..thue_gia_cong import cau_chan_xuong

        raise ValueError(cau_chan_xuong())
    _gate(db, user, cv, xuong=quyen_xuong.GHI_SAN_LUONG)
    # Sản xuất tại xưởng (In Hà Phương): kế toán nhập hộ từ tờ giấy ⇒ không chọn người, không việc khoán, giờ do
    # máy chủ ghi; thêm Ngày làm theo tờ giấy.
    xuong = quyen_xuong.dang_bat()
    # Bật thêm `san_luong_tung_nguoi`: tờ giấy ghi Tốt, Hỏng cạnh từng tên nên nhận đúng hai bộ số đó.
    tung_nguoi = ghi_tung_nguoi_o_xuong()
    if xuong:
        bat_dau = ket_thuc = None
        nguoi_ids = None
        if not tung_nguoi:
            so_luong_nguoi = hong_nguoi = None
        phat_sinh = None
        tuy_chon = None
        mat_in = None
        hom_nay = ve_gio_xuong(_moc()).date()
        ngay_lam = ngay_lam or hom_nay
        if ngay_lam > hom_nay:
            raise ValueError("Ngày làm không được sau hôm nay.")
    else:
        ngay_lam = None
    from .dong_lenh import chan_neu_da_dong

    chan_neu_da_dong(db, cv, cho_viec_dang_chay=True)
    if cv.trang_thai not in _TRANG_THAI_GHI_DUOC:
        raise ValueError("Chỉ ghi sản lượng cho công việc đã bắt đầu.")

    tong_f = _so_khong_am(tong, "Tổng số lượng")
    tot_f = _so_khong_am(tot, "Số lượng tốt")
    hong_f = _so_khong_am(hong, "Số lượng hỏng")
    # Mẻ 0 hợp lệ (19/09/2026): ca chỉ làm việc phát sinh (thay kẽm, lên khuôn…) vẫn phải có mẻ để
    # ghi nhận ai có mặt + việc phát sinh; số 0 không cộng gì vào tiến độ/bàn giao.
    if abs(tong_f - (tot_f + hong_f)) > _EPS:
        raise ValueError("Tổng số lượng phải bằng Tốt + Hỏng.")
    # In Hà Phương ghi số từng người: tốt = tổng các số, người làm = người có ô số.
    sl_nguoi = chuan_so_luong_nguoi(so_luong_nguoi, tot_f, hong_nguoi, hong_f, xuong=tung_nguoi)
    if sl_nguoi is not None:
        nguoi_ids = list(sl_nguoi)

    tu_lay_gio = bat_dau is None and ket_thuc is None
    if not tu_lay_gio and (bat_dau is None or ket_thuc is None):
        raise ValueError("Batch phải có khoảng thời gian bắt đầu và kết thúc.")
    # Ô `datetime-local` gửi chuỗi KHÔNG offset ⇒ naive = GIỜ TƯỜNG xưởng. Quy về UTC THẬT ngay ở
    # cửa vào để cửa sổ mẻ đo cùng thước với khoảng tham gia và chấm công (§7.3/§12.1), xem
    # `services/gio_xuong.moc_tu_client`.
    if not tu_lay_gio:
        bat_dau = moc_tu_client(bat_dau)
        ket_thuc = moc_tu_client(ket_thuc)
    if not tu_lay_gio and ket_thuc < bat_dau:
        raise ValueError("Kết thúc batch không được trước khi bắt đầu.")
    # Mẻ ghi SAU khi làm xong. Cửa sổ ở tương lai là gõ nhầm hoặc để nguyên giờ kế hoạch (16/09/2026:
    # ba mẻ Dán mang 17/09 20:00→22:50 khi bước mới chạy từ 16/09 15:24) — không dấu chấm công nào
    # rơi vào đó nên cổng §7.3 chặn chốt phân bổ mãi. Nới vài phút cho đồng hồ máy tổ lệch máy chủ.
    if not tu_lay_gio and ket_thuc > _moc() + _LECH_DONG_HO:
        raise ValueError("Giờ kết thúc đang ở sau thời điểm hiện tại — chỉ ghi phần đã làm xong.")

    # Chống ghi trùng: giờ cao điểm máy chủ chậm, tổ bấm "Ghi mẻ" lần nữa (hoặc mạng tự gửi lại) ⇒
    # trước đây ra HAI mẻ y hệt, sản lượng nhân đôi. Khoá việc rồi mới tìm, để hai lượt đồng thời
    # cũng xếp hàng. Mẻ y hệt trong `_CHONG_GHI_LAI` ⇒ trả lại mẻ đó, không ghi thêm. Phải đứng
    # TRƯỚC `kiem_tran_ghi`: lượt gửi lại của một mẻ vừa chạm trần sẽ bị trần chặn oan.
    repo.khoa_cong_viec(cv.id)
    da_co = repo.me_vua_ghi(
        cong_viec_id=cv.id, created_by=getattr(user, "id", None),
        bat_dau=None if tu_lay_gio else bat_dau, ket_thuc=None if tu_lay_gio else ket_thuc,
        tong=tong_f, tot=tot_f, hong=hong_f, ngay_lam=ngay_lam, so_nguoi=sl_nguoi,
        # Giờ THẬT, không phải `_moc()`: so với `created_at` — cột này luôn ghi giờ thật.
        tu_luc=datetime.now(timezone.utc) - _CHONG_GHI_LAI,
    )
    if da_co is not None:
        return _ket_qua_batch(cv, da_co)
    if tu_lay_gio:
        # Sau khoá việc: hai lượt ghi liền nhau nối đúng vào nhau, không chồng cửa sổ.
        bat_dau, ket_thuc = _khoang_luc_bam(db, repo, cv)
    # Lần ghi rơi vào kỳ lương đã chốt / đã chi (giờ gõ tay, hoặc tháng hiện tại đã khoá) ⇒ chặn.
    loi = ly_do_ky_luong_da_khoa(db, ngay_cua_me(bat_dau), viec="ghi sản lượng")
    if loi:
        raise ValueError(loi)

    don_vi_batch = (don_vi or cv.don_vi_ra or "").strip()
    if not don_vi_batch:
        raise ValueError("Công đoạn chưa có đơn vị sản lượng — báo kỹ thuật khai đơn vị ra cho công đoạn này.")
    # Sản lượng được CỘNG THẲNG rồi đem trừ `so_luong_ra` (mục tiêu bước) — không có tầng quy đổi ở
    # đây. Nhận đơn vị khác `don_vi_ra` là cộng táo với cam: 20 ram ghi vào bước khai 10.000 tờ ra
    # "còn thiếu 9.980" dù việc đã xong. Từ chối rõ ràng đúng hơn là cộng nhầm im lặng.
    don_vi_cv = (cv.don_vi_ra or "").strip()
    # Câu này TỔ đọc, nên nói tên đơn vị ("tờ") chứ đừng nói mã ("to") — cột giữ mã, xem
    # `DonViDoRepository.ten_theo_ma`.
    dv_ten = bang_dv_viec(db, cv)
    if don_vi_cv and don_vi_batch != don_vi_cv:
        raise ValueError(
            f"Đơn vị sản lượng phải là “{nhan_don_vi(dv_ten, don_vi_cv)}” — "
            f"đúng đơn vị đầu ra của bước này."
        )
    # Dựng lot + kiểm việc khoán TRƯỚC khi add batch để bắt lỗi sớm (chưa chạm session cho tới khi
    # hợp lệ hết) — add nửa mẻ rồi mới báo "việc phát sinh không thuộc việc này" là để lại rác
    # trong session của request.
    don_vi_lot_mac_dinh = (cv.don_vi_vao or don_vi_batch or "").strip()
    cac_lot = [
        _chuan_hoa_lot(repo, cv, don_vi_lot_mac_dinh, r, dv_ten)
        for r in (lot_vao or [])
    ]
    # Trần theo số đã nhận từ công đoạn trước × hệ số quy đổi (19/09/2026) — xem `dau_vao`. Đứng
    # SAU lot: lot trỏ đúng mẻ nguồn nên câu lỗi của lot (vượt phần đã toả…) cụ thể hơn.
    kiem_tran_ghi(db, repo, cv, tot_f)
    if xuong:
        # Không tính khoán: các cột ảnh chụp khoán để trống như công đoạn chưa cấu hình Khoán.
        o_khoan, cac_phat_sinh = chuan_hoa_khi_ghi(
            db, khoan=None, ten_cong_doan=None, phat_sinh=None, department_id=cv.department_id)
        nguoi = chot_nguoi_xuong(db, cv, nguoi_ids, ngay_lam) if sl_nguoi is not None else []
    else:
        khoan, ten_cong_doan = repo.khoan_cua_cong_viec(cv)
        o_khoan, cac_phat_sinh = chuan_hoa_khi_ghi(
            db, khoan=khoan, ten_cong_doan=ten_cong_doan, phat_sinh=phat_sinh,
            department_id=cv.department_id, tuy_chon=tuy_chon, mat_in=mat_in,
            # Bậc giá (Bài in) chọn từ quy cách in của lệnh — chỉ đọc khi công đoạn chia bậc.
            qc=quy_cach_cua_viec(db, cv) if khoan is not None and khoan.bac_gia else None,
        )
        nguoi = chot_nguoi(db, cv, nguoi_ids, ngay_cua_me(bat_dau))

    batch = SanXuatBatch(
        cong_viec_id=cv.id,
        bat_dau=bat_dau,
        ket_thuc=ket_thuc,
        tong=tong_f,
        tot=tot_f,
        hong=hong_f,
        don_vi=don_vi_batch,
        ngay_lam=ngay_lam,
        mo_ta_loi=(mo_ta_loi or "").strip() or None,
        ghi_chu=(ghi_chu or "").strip() or None,
        created_by=getattr(user, "id", None),
        **o_khoan,
    )
    repo.add(batch)
    repo.flush()  # cần batch.id để neo lot + việc phát sinh
    for lot in cac_lot:
        lot.batch_id = batch.id
        repo.add(lot)
    for ps in cac_phat_sinh:
        ps.batch_id = batch.id
        repo.add(ps)
    ghi_nguoi(db, batch.id, nguoi)
    dat_so_luong(db, batch.id, sl_nguoi)

    from ...repositories.audit_repo import AuditLogRepository
    AuditLogRepository(db).create(
        actor_user_id=getattr(user, "id", None),
        action="san_xuat_tao_batch",
        target=f"san_xuat_batch:{batch.id}",
        detail=(f"cong_viec={cv.id} tot={tot_f} hong={hong_f} "
                f"khoan_cong_doan={o_khoan['khoan_cong_doan_id']} "
                f"phat_sinh={len(cac_phat_sinh)} nguoi={len(nguoi)}"),
    )
    ket_qua_lsx = _toa_san_luong(db, repo, cv=cv, batch=batch, tot=tot_f, actor=user)
    giao = None if ket_qua_lsx or not tu_giao else _tu_de_xuat_giao(db, repo, cv=cv, batch=batch, user=user)
    db.commit()
    ra = _ket_qua_batch(cv, batch, ket_qua_lsx)
    ra["ban_giao"] = None
    if giao is not None:
        from .ban_giao import ket_qua_cho_ben_nhan

        bg, dich_cv = giao
        ra["ban_giao"] = ket_qua_cho_ben_nhan(db, user=user, bg=bg, nguon_cv=cv, dich_cv=dich_cv)
    return ra


def _tu_de_xuat_giao(db: Session, repo: SanXuatSanLuongRepository, *, cv, batch: SanXuatBatch, user):
    """Ghi sản lượng xong thì TỰ đề xuất giao chính lần ghi đó sang chặng sau (22/10/2026, chủ xưởng:
    *"lúc nhấn ghi sản lượng thì nó tự tạo đề xuất giao sang công đoạn tiếp theo"*).

    Như bấm Đề xuất giao với đúng một mẻ: cùng tổ + cùng lệnh thì tự xác nhận, khác thì chờ bên nhận.
    Không tự giao khi: lần ghi không có số tốt, bước cuối lệnh (thành phẩm qua KCS), NHIỀU chặng sau
    (bước sau tách lần chạy / routing rẽ nhánh — tổ phải chọn, vẫn bấm tay), hoặc lệnh đã đóng (ghi
    mẻ còn được cho việc đang chạy, giao thì không). Số không vượt phần còn chưa giao — bàn giao cũ
    trước khi giao theo mẻ không gắn mẻ nào."""
    from .ban_giao import lap_ban_giao
    from .dong_lenh import nhom_da_dong

    if float(batch.tot) <= _EPS:
        return None
    chang_sau = repo.cong_viec_chang_sau(cv)
    if len(chang_sau) != 1 or nhom_da_dong(db, cv):
        return None
    sl = min(float(batch.tot), repo.tong_tot(cv.id) - repo.tong_da_giao(cv.id))
    if sl <= _EPS:
        return None
    dich_cv = chang_sau[0]
    bg = lap_ban_giao(db, user=user, nguon_cv=cv, dich_cv=dich_cv, so_luong=round(sl, 3),
                      don_vi=batch.don_vi, batch_ids=[batch.id])
    return bg, dich_cv


def sua_so_me(
    db: Session,
    *,
    user,
    batch_id: int,
    tot,
    ly_do: str | None = None,
    expected_version: int | None = None,
    nguoi_ids: list[int] | None = None,
    tuy_chon: dict[str, float] | None = None,
    so_luong_nguoi: dict[int, float] | None = None,
    hong=None,
    hong_nguoi: dict[int, float] | None = None,
) -> dict:
    """Sửa SỐ LÀM ĐƯỢC của một mẻ đã ghi (10/10/2026) — thay "Điều chỉnh số" trên lần giao: chủ
    xưởng *"bỏ điều chỉnh số ở các lần giao, sửa số ở chỗ lần mẻ ấy"*.

    Quyền: Xác nhận sản lượng ở tổ của công đoạn (cùng quyền đề xuất bàn giao) — mẻ ghi bằng Thực
    hiện lệnh, sửa lại con số tổ đã chịu là việc của người xác nhận.

    - Tăng: không vượt trần ghi mẻ (số nhận trừ lỗi KCS), tính như mẻ khác đã ghi giữ nguyên.
    - Giảm: Σ mẻ không xuống dưới số KCS đã kiểm đạt ở bước; trần bước sau không tụt dưới số bước
      đó đã ghi mẻ (`dau_vao.kiem_giam_buoc_sau`).
    - Mẻ đã giao: số lần giao đổi theo phần chênh. Lần giao đã xác nhận mà khác tổ ⇒ xoá ai nhận,
      lúc nào — bên nhận xác nhận lại. Mẻ đã giao không sửa về 0 (lần giao còn gì mà nhận).
    - Mẻ điểm toả bài ghép: chia lại cho từng lệnh theo số mới (`_chia_lai`); sửa về 0 là huỷ lần ghi.

    Lịch sử: audit `san_xuat_sua_batch` trên mẻ; mẻ đã giao thì thêm `san_xuat_ban_giao_theo_me`
    trên lần giao để bước nhận cũng thấy trong Lịch sử của nó.

    Cùng hộp đổi được NGƯỜI làm lần đó, kể cả người tổ khác (`nguoi_ids`, None = không đụng) —
    audit `san_xuat_sua_nguoi_batch`.

    Cũng đổi được TUỲ CHỌN KHI GHI (Đợt 2, `tuy_chon`, None = không đụng): chụp lại theo khai hiện
    tại của công đoạn; chỉ đổi tuỳ chọn cũng là một lần sửa, ghi vào audit `san_xuat_sua_batch`.

    Màn xưởng ghi từng người (`ghi_tung_nguoi_o_xuong`): bắt buộc gửi số từng người, kiểm hai tổng như
    cửa ghi; `hong` None = hỏng của lần ghi không đổi."""
    from ...repositories.audit_repo import AuditLogRepository
    from ...repositories.san_xuat_kcs_repo import SanXuatKcsRepository
    from ..quyen_to import VIEC_XAC_NHAN

    repo = SanXuatSanLuongRepository(db)
    batch = repo.batch(batch_id)
    if batch is None:
        raise ValueError("Không tìm thấy lần ghi sản lượng.")
    cv = repo.cong_viec(batch.cong_viec_id)
    if cv is None:
        raise ValueError("Không tìm thấy công việc của lần ghi sản lượng.")
    if cv.tgc_viec_id is not None:
        from ..thue_gia_cong import cau_chan_xuong

        raise ValueError(cau_chan_xuong())
    _gate(db, user, cv, VIEC_XAC_NHAN)
    from .dong_lenh import chan_neu_da_dong

    chan_neu_da_dong(db, cv)
    # Khoán xếp kỳ theo ngày `bat_dau` — sửa số / người / tuỳ chọn lần ghi tháng đã chốt lương là đổi
    # tiền dưới chân bảng lương đã chốt (L-SX-47).
    loi = ly_do_ky_luong_da_khoa(db, ngay_cua_me(batch.bat_dau), viec="sửa lần ghi sản lượng")
    if loi:
        raise ValueError(loi)
    _kiem_version(batch, expected_version)

    moi = _so_khong_am(tot, "Số lượng làm được")
    cu = float(batch.tot)
    tung_nguoi = ghi_tung_nguoi_o_xuong()
    hong_cu = float(batch.hong or 0)
    hong_moi = hong_cu
    if tung_nguoi and hong is not None:
        hong_moi = _so_khong_am(hong, "Số lượng hỏng")
    sl_nguoi = chuan_so_luong_nguoi(so_luong_nguoi, moi, hong_nguoi, hong_moi, xuong=tung_nguoi)
    # Ngoài xưởng không có ô hỏng: gửi `hong` mà bản cài không ghi từng người thì chặn như `hong_nguoi`.
    if hong is not None and not tung_nguoi:
        chuan_so_luong_nguoi(None, moi, {}, 0.0)
    if sl_nguoi is not None:
        nguoi_ids = list(sl_nguoi)
    tc_moi = None
    if tuy_chon is not None:
        khoan, _ten = repo.khoan_cua_cong_viec(cv)
        tc_moi = anh_chup_tuy_chon(khoan, tuy_chon)
        if tc_moi == (batch.tuy_chon_khoan or None):
            tc_moi = None
    if abs(moi - cu) <= _EPS:
        if nguoi_ids is None and tc_moi is None:
            raise ValueError("Số mới trùng số đang ghi.")
        return _sua_nguoi_me(db, user, batch, cv, nguoi_ids, ly_do, tc_moi, sl_nguoi, hong_moi)
    # Công việc điểm toả: kể cả lần ghi đang không còn nhánh nào (đã sửa về 0) cũng chia lại được.
    da_toa = bool(repo.canh_toa_di_tu(cv.id))
    repo.khoa_cong_viec(cv.id)
    bg = repo.ban_giao_cua_me(batch.id)
    if bg is not None and moi <= _EPS:
        raise ValueError("Sản lượng lần này đã giao sang bước sau — không sửa về 0 được.")
    dv_ten = bang_dv_viec(db, cv)
    dv = nhan_don_vi(dv_ten, batch.don_vi) if batch.don_vi else ""

    truoc: dict = {}
    if moi > cu:
        kiem_tran_ghi(db, repo, cv, moi, bo_qua=cu)
    elif tat(KCS) and cv.la_kcs_cuoi:
        # Bỏ KCS (In Hà Phương): số đã gửi nhập kho thay cho số KCS đã kiểm đạt. Khoá việc ở trên rồi mới đọc,
        # nên bấm Gửi nhập kho cùng lúc cũng không lọt. Lỗi KCS cũ (nếu có) vẫn trừ khỏi tổng Tốt.
        from .kho import dong_nhap_kho_cua_cong_viec, so_da_de_nghi_kcs

        da_gui = so_da_de_nghi_kcs(dong_nhap_kho_cua_cong_viec(db, [cv.id]).get(cv.id, []))
        loi_cu = SanXuatKcsRepository(db).tong_kiem_nhieu([cv.id]).get(cv.id, (0, 0.0, 0.0))[2]
        con = repo.tong_tot(cv.id) - cu + moi - loi_cu
        if con < da_gui - _EPS:
            raise ValueError(
                f"Đã gửi nhập kho {_so(da_gui)} {dv} ở bước này — tổng sản lượng không xuống dưới số "
                f"đó được (sửa thế thì còn {_so(con)})."
            )
        truoc = tran_buoc_sau(db, repo, cv)
    else:
        da_dat = sum(float(k.so_luong_dat or 0) for k in SanXuatKcsRepository(db).cac_kcs_batch(cv.id))
        con = repo.tong_tot(cv.id) - cu + moi
        if con < da_dat - _EPS:
            raise ValueError(
                f"{'Đã' if tat(KCS) else 'KCS đã'} kiểm đạt {_so(da_dat)} {dv} ở bước này — tổng sản lượng không xuống dưới số "
                f"đó được (sửa thế thì còn {_so(con)})."
            )
        truoc = tran_buoc_sau(db, repo, cv)
    if da_toa and moi > cu:
        # Chia lại theo phần dư lớn nhất: tổng tăng mà một nhánh vẫn có thể bớt một đơn vị.
        truoc = tran_buoc_sau(db, repo, cv)

    tc_cu = batch.tuy_chon_khoan
    batch.tot = moi
    batch.hong = hong_moi
    batch.tong = moi + hong_moi
    if tc_moi is not None:
        batch.tuy_chon_khoan = tc_moi
        chup_lai_bac(db, batch, khoan, cv)
    batch.version += 1
    cho_nhan_lai = False
    dich_cv = None
    sl_bg_cu = None
    if bg is not None:
        dich_cv = repo.cong_viec(bg.dich_cong_viec_id) if bg.dich_cong_viec_id else None
        sl_bg_cu = float(bg.so_luong)
        bg.so_luong = round(max(0.0, sl_bg_cu + moi - cu), 3)
        bg.version += 1
        # Đã xác nhận ⇒ bên nhận xác nhận lại số mới; trừ cùng tổ, bước thuê gia công (không tổ nào nhận) và
        # xưởng (một người nhập hộ, bàn giao luôn tự xác nhận như lần ghi đầu).
        cho_nhan_lai = (bg.trang_thai == BG_XAC_NHAN and not bg.cung_to and dich_cv is not None
                        and dich_cv.tgc_viec_id is None and not quyen_xuong.dang_bat())
        if cho_nhan_lai:
            bg.xac_nhan_by_id = None
            bg.xac_nhan_luc = None
    doi_nguoi = _doi_nguoi(db, batch, cv, nguoi_ids)
    doi_sl = dat_so_luong(db, batch.id, sl_nguoi)
    repo.flush()
    if da_toa:
        try:
            _chia_lai(db, repo, cv=cv, batch=batch, tot=moi, actor=user)
        except ValueError:
            db.rollback()
            raise
    if moi < cu or da_toa:
        try:
            kiem_giam_buoc_sau(db, repo, cv, truoc)
        except ValueError:
            db.rollback()
            raise

    uid = getattr(user, "id", None)
    ly = (ly_do or "").strip()[:300]
    audit = AuditLogRepository(db)
    if doi_nguoi is not None:
        _audit_nguoi(audit, uid, batch, doi_nguoi, ly)
    audit.create(
        actor_user_id=uid, action="san_xuat_sua_batch", target=f"san_xuat_batch:{batch.id}",
        detail=(f"tot={cu:g}->{moi:g}{_doi_hong(hong_cu, hong_moi)} ban_giao={bg.id if bg else '-'}"
                f"{' cho_nhan_lai' if cho_nhan_lai else ''}" + _doi_tuy_chon(tc_cu, tc_moi)
                + _doi_so_nguoi(doi_sl) + (f" | {ly}" if ly else "")),
        commit=False,
    )
    if bg is not None:
        audit.create(
            actor_user_id=uid, action="san_xuat_ban_giao_theo_me", target=f"san_xuat_ban_giao:{bg.id}",
            detail=(f"sl={sl_bg_cu:g}->{float(bg.so_luong):g} me={batch.id}"
                    f"{' cho_nhan_lai' if cho_nhan_lai else ''}" + (f" | {ly}" if ly else "")),
            commit=False,
        )
    db.commit()

    ra = _ket_qua_batch(cv, batch)
    ra["ban_giao"] = None
    if bg is not None:
        from .ban_giao import _ket_qua, _nguoi_nhan

        nguon_cv = cv
        # Bên nhận cần biết khi phải xác nhận lại, hoặc khi đề xuất đang chờ họ vừa đổi số.
        bao = cho_nhan_lai or (bg.trang_thai != BG_XAC_NHAN and dich_cv is not None
                               and dich_cv.tgc_viec_id is None)
        ra["ban_giao"] = _ket_qua(
            bg, nguon_cv, dich_cv,
            su_kien="sua_me" if cho_nhan_lai else "sua",
            notify_user_ids=_nguoi_nhan(db, user, dich_cv.department_id) if bao and dich_cv else [],
        )
    return ra


def _doi_nguoi(db: Session, batch: SanXuatBatch, cv, nguoi_ids: list[int] | None):
    """Đổi người của lần ghi theo luật của màn đang dùng. None = không đổi."""
    if nguoi_ids is None:
        return None
    if not ghi_tung_nguoi_o_xuong():
        return sua_nguoi(db, batch, cv, nguoi_ids)
    return sua_nguoi_xuong(db, batch, cv, nguoi_ids, batch.ngay_lam or ngay_cua_me(batch.bat_dau))


def _doi_hong(cu: float, moi: float) -> str:
    return f" hong={cu:g}->{moi:g}" if abs(cu - moi) > _EPS else ""


def _audit_nguoi(audit, uid, batch: SanXuatBatch, doi: tuple[list[str], list[str]], ly: str) -> None:
    bot, them = doi
    audit.create(
        actor_user_id=uid, action="san_xuat_sua_nguoi_batch", target=f"san_xuat_batch:{batch.id}",
        detail=(f"bot={'/'.join(bot)};them={'/'.join(them)}" + (f" | {ly}" if ly else "")),
        commit=False,
    )


def _doi_tuy_chon(cu: list | None, moi: list | None) -> str:
    """Đoạn audit " tuy_chon=trung_khuon:1->0" — chỉ các tuỳ chọn đổi giá trị."""
    if moi is None:
        return ""
    truoc = {t["ma"]: t["gia_tri"] for t in (cu or [])}
    doi = [f"{t['ma']}:{truoc.get(t['ma'], 0):g}->{t['gia_tri']:g}" for t in moi
           if truoc.get(t["ma"], 0) != t["gia_tri"]]
    return f" tuy_chon={'/'.join(doi)}" if doi else ""


def _doi_so_nguoi(doi: list[str]) -> str:
    return f" so_tung_nguoi={'; '.join(doi)}" if doi else ""


def _sua_nguoi_me(db: Session, user, batch: SanXuatBatch, cv, nguoi_ids: list[int] | None,
                  ly_do: str | None, tc_moi: list | None = None,
                  sl_nguoi: dict | None = None, hong_moi: float | None = None) -> dict:
    """Nhánh của `sua_so_me` khi số tổng giữ nguyên: đổi người làm, số từng người (chia lại giữa
    người với nhau) và/hoặc tuỳ chọn khi ghi."""
    from ...repositories.audit_repo import AuditLogRepository

    hong_cu = float(batch.hong or 0)
    hong_moi = hong_cu if hong_moi is None else hong_moi
    if sl_nguoi is not None and ghi_tung_nguoi_o_xuong():
        SanXuatSanLuongRepository(db).khoa_cong_viec(cv.id)
    doi = _doi_nguoi(db, batch, cv, nguoi_ids)
    doi_sl = dat_so_luong(db, batch.id, sl_nguoi)
    doi_h = _doi_hong(hong_cu, hong_moi)
    if doi is None and tc_moi is None and not doi_sl and not doi_h:
        raise ValueError("Số và người làm đều chưa đổi gì.")
    if doi_h:
        batch.hong = hong_moi
        batch.tong = float(batch.tot) + hong_moi
    audit = AuditLogRepository(db)
    uid = getattr(user, "id", None)
    ly = (ly_do or "").strip()[:300]
    if doi is not None:
        _audit_nguoi(audit, uid, batch, doi, ly)
    if (doi_sl or doi_h) and tc_moi is None:
        f = float(batch.tot)
        audit.create(
            actor_user_id=uid, action="san_xuat_sua_batch", target=f"san_xuat_batch:{batch.id}",
            detail=f"tot={f:g}->{f:g}" + doi_h + _doi_so_nguoi(doi_sl) + (f" | {ly}" if ly else ""),
            commit=False,
        )
    if tc_moi is not None:
        f = float(batch.tot)
        audit.create(
            actor_user_id=uid, action="san_xuat_sua_batch", target=f"san_xuat_batch:{batch.id}",
            detail=f"tot={f:g}->{f:g}" + _doi_tuy_chon(batch.tuy_chon_khoan, tc_moi)
                   + _doi_so_nguoi(doi_sl) + (f" | {ly}" if ly else ""),
            commit=False,
        )
        batch.tuy_chon_khoan = tc_moi
        # Tuỳ chọn đổi (bỏ tick Mực UV) có thể đổi bậc giá ⇒ chụp lại bậc + giá của bậc mới.
        chup_lai_bac(db, batch, SanXuatSanLuongRepository(db).khoan_cua_cong_viec(cv)[0], cv)
    batch.version += 1
    db.commit()
    ra = _ket_qua_batch(cv, batch)
    ra["ban_giao"] = None
    return ra


def them_lot(
    db: Session,
    *,
    user,
    batch_id: int,
    nguon_batch_id: int | None = None,
    so_luong=0,
    don_vi: str | None = None,
) -> dict:
    """Bổ sung MỘT lot đầu vào cho batch đã tạo (§10.3) — khi tổ trưởng nhập truy vết sau."""
    repo = SanXuatSanLuongRepository(db)
    batch = repo.batch(batch_id)
    if batch is None:
        raise ValueError("Không tìm thấy batch.")
    cv = repo.cong_viec(batch.cong_viec_id)
    if cv is None:
        raise ValueError("Không tìm thấy công việc của batch.")
    _gate(db, user, cv, xuong=quyen_xuong.GHI_SAN_LUONG)

    don_vi_lot_mac_dinh = (cv.don_vi_vao or batch.don_vi or "").strip()
    lot = _chuan_hoa_lot(
        repo,
        cv,
        don_vi_lot_mac_dinh,
        {
            "nguon_batch_id": nguon_batch_id,
            "so_luong": so_luong,
            "don_vi": don_vi,
        },
        DonViDoRepository(db).ten_theo_ma(),
    )
    lot.batch_id = batch.id
    repo.add(lot)
    ghi_thao_tac(db, user, "san_xuat_them_lot_dau_vao", f"san_xuat_batch:{batch.id}",
                 f"Bổ sung lô đầu vào {float(so_luong):g} {don_vi or ''} cho một lần ghi sản lượng".replace("  ", " "))
    db.commit()
    return _ket_qua_batch(cv, batch)
