/** Màn PHIẾU CHI (đặc tả PC-1 … PC-6, A.16 – A.18) — khuôn lưới danh sách chung `lds-*`, giống các
 *  danh sách Kinh doanh (08/10/2026).
 *
 *  Khuôn trang: đầu trang (tiêu đề + nút "Lập phiếu chi") → thẻ lọc (hàng lọc nhanh trạng thái có số;
 *  ô tìm, thanh lọc chung `ThanhLoc`: kỳ theo Ngày tạo / Ngày chi + điều kiện; nút Cột) → lưới kiểu
 *  bảng tính + dòng Cộng + chân phân trang. Bấm dòng mở ngăn chi tiết kiểu 3 bên phải. Mục "Gia công
 *  chờ chi" và "Chờ trả lại khách" thay cả bảng (chỉ hiện khi có việc). Mục "Mua hàng chờ chi"
 *  (17/10/2026) cũng thay cả bảng: đơn mua đã duyệt còn cọc / đợt giao chưa chi — chỗ DUY NHẤT lập
 *  phiếu chi theo đơn mua (màn Đơn mua hàng chỉ còn duyệt; Công nợ phải trả vẫn chi gộp nhiều đợt).
 *  Mọi lọc chạy ở MÁY CHỦ; số trên hàng lọc nhanh (`the_loc`) tính theo kỳ + bộ lọc, KHÔNG theo mục đang chọn.
 *
 *  ⚠️ TIỀN THẬT: lập phiếu chi = tiền đã rời két, không sửa được — sai thì hủy (có lý do) rồi lập lại.
 */
import { Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  ApiError, api, type CkKeChoChi, type DichVuChoChi, type MuaHangChoChi, type PaymentVoucherRow, type TraLaiKhachChoChi,
} from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { useCan, useTat } from "../../../auth/permissions";
import type { NavigateFn } from "../../../components/AppShell";
import { DaiViec, NutTraViec, useViecTrenPhieu } from "../../../components/phan-viec/DaiViec";
import { nhacHopThu } from "../../../lib/demHopThu";
import { Button } from "../../../components/Button";
import {
  ChonCot, LocNhanhTrangThai, OTim, useCauHinhLuoi, type MucLocNhanh,
} from "../../../components/LuoiDs";
import { VOUCHER_PAGE_LABEL } from "../../../constants/features";
import { GoiYPhim } from "../shared/BangPhieu";
import { soPhieuCong } from "../shared/PhieuGon";
import { useTrangPhieu, type CauHinhTrangPhieu } from "../shared/trangPhieu";
import { ViecTrongForm } from "../shared/KhungFormPhieu";
import { COT_GIA_CONG, HangChoGiaCong } from "./components/HangChoGiaCong";
import { tgcApi, type TgcChoTraTien } from "../../../api/thueGiaCong";
import { COT_MUA_HANG, dongMuaHang, HangChoMuaHang, khoanCua, khoanGop, type KhoanChi } from "./components/HangChoMuaHang";
import { COT_TRA_LAI, HangChoTraLai } from "./components/HangChoTraLai";
import { cotCkKe, HangChoCkKe } from "./components/HangChoCkKe";
import { COT_CUOC_GIAO, HangChoCuocGiao } from "./components/HangChoCuocGiao";
import { LapPhieuChiCuocModal } from "./modals/LapPhieuChiCuocModal";
import { giaoHangHpApi, type CuocChoChi } from "../../../api/giaoHangHp";
import { VouchersDrawer } from "./components/VouchersDrawer";
import { COT_PHIEU_CHI, VouchersTable } from "./components/VouchersTable";
import { LapPhieuChiGop, type KhoanGop } from "./components/LapPhieuChiGop";
import { LapPhieuChiGiaCongModal } from "./modals/LapPhieuChiGiaCongModal";
import { StandaloneVoucherDialog } from "./modals/StandaloneVoucherDialog";
import { TraLaiTienKhachModal } from "./modals/TraLaiTienKhachModal";
import { LapPhieuChiCkKeModal } from "./modals/LapPhieuChiCkKeModal";
import { PaymentVoucherDialog } from "./PaymentVoucherDialog";
import { PAGE_SIZE } from "./shared/list-constants";
import {
  CAU_HINH_LOC_PC,
  LOC_TRONG,
  MOC_PC,
  dangLoc,
  locLenUrl,
  locTuUrl,
  thamSoLoc,
  thamSoTai,
  type LocPC,
  type TheLocPC,
} from "./shared/loc";
import { dieuKienPhieu, dkTrangThaiPhieu } from "../shared/locPhieu";
import { useMucThuChi } from "../shared/OChonMuc";
import { ThanhLoc } from "../../thanh-loc/ThanhLoc";
import { XemDonMuaTheoMa } from "../../mua-hang/don-mua-chung/XemDonMuaTheoMa";
import "../ke-toan.css";

/** Mã màn — khoá nhớ kỳ và dấu `man` trên URL (đặc tả A.18). */
const MAN = "ke-toan-phieu-chi";

export function PaymentVouchersPage({
  navigate,
  eventTick = 0,
  focusQuery = null,
  focusChoChi = null,
  viecId = null,
}: {
  navigate: NavigateFn;
  eventTick?: number;
  /** Liên thông từ Phiếu thu / Tạm ứng: điền sẵn ô tìm (mã phiếu chi). */
  focusQuery?: string | null;
  /** Liên thông từ ngăn Đơn mua hàng: mở tab "Mua hàng chờ chi", bung sẵn đơn mã này. */
  focusChoChi?: string | null;
  /** Mở từ việc được giao "Lập phiếu chi": bung sẵn form của đúng đơn mua. */
  viecId?: number | null;
}) {
  const { token, user } = useAuth();
  const can = useCan();
  const coKe = !useTat()("ke_gia");
  // Cước chờ chi: chỉ bản cài bật giao hàng kiểu Hà Phương (`giao_hang_hp`).
  const coCuoc = !useTat()("giao_hang_hp");
  // Gia công chờ chi: bản cài tắt Thuê gia công (In Hà Phương) thì không nạp, không có mục.
  const coGc = !useTat()("thue_gia_cong");
  // Khoá RIÊNG của màn Phiếu chi. `create` = LẬP phiếu + gán chứng từ.
  const coLap = can("phieu_chi", "create");
  const coHuy = can("phieu_chi", "cancel");
  const coIn = can("phieu_chi", "export");
  // Mở đơn mua / đọc số đợt giao cần ô Xem của màn Đơn mua hàng (Kế toán) — không mượn khoá khác.
  const coXemDonMua = can("phieu_chi", "read");
  const [donXem, setDonXem] = useState<string | null>(null);
  const coXemHoaDon = can("hoa_don_mua", "read");
  const coXemTaiKhoan = can("tk_ngan_hang", "read");
  // Link mã yêu cầu mua nguồn trong ngăn — theo ô Xem của CHÍNH màn Yêu cầu mua hàng.
  const coXemYeuCau = can("yeu_cau_mua_hang", "read");
  // Link nguồn của hai hàng chờ — theo ô Xem của chính màn đích.
  const coXemDonBan = can("don_hang_ban", "read");
  const coXemSx = can("san_xuat", "read");

  const [gc, setGc] = useState<TgcChoTraTien[] | null>(null);
  const [gcLoi, setGcLoi] = useState<string | null>(null);
  const [lapRoi, setLapRoi] = useState(false);
  const [lapGc, setLapGc] = useState<TgcChoTraTien[] | null>(null);
  const [lanGc, setLanGc] = useState(0);
  const [tl, setTl] = useState<TraLaiKhachChoChi[] | null>(null);
  const [tlLoi, setTlLoi] = useState<string | null>(null);
  const [lapTl, setLapTl] = useState<TraLaiKhachChoChi | null>(null);
  // Hàng "Chờ chi CK / kê" (20/10/2026). `lanCk` đổi sau khi lập để hàng chờ bỏ hết dấu tick.
  const [ck, setCk] = useState<CkKeChoChi[] | null>(null);
  const [ckLoi, setCkLoi] = useState<string | null>(null);
  const [lapCk, setLapCk] = useState<CkKeChoChi[] | null>(null);
  const [lanCk, setLanCk] = useState(0);
  // Hàng "Cước chờ chi" (giao hàng Hà Phương). `lanCuoc` đổi sau khi lập để hàng chờ bỏ hết dấu tick.
  const [cuoc, setCuoc] = useState<CuocChoChi[] | null>(null);
  const [cuocLoi, setCuocLoi] = useState<string | null>(null);
  const [lapCuoc, setLapCuoc] = useState<CuocChoChi[] | null>(null);
  const [lanCuoc, setLanCuoc] = useState(0);

  const taiGc = useCallback(() => {
    if (!token || !coGc) return;
    tgcApi
      .choTraTien(token)
      .then((r) => {
        setGc(r);
        setGcLoi(null);
      })
      .catch((e: unknown) => setGcLoi(e instanceof ApiError ? e.message : "Không tải được hàng gia công chờ chi."));
  }, [token, coGc]);
  useEffect(() => {
    taiGc();
  }, [taiGc]);
  const taiTl = useCallback(() => {
    if (!token) return;
    api.accounting
      .traLaiKhachChoChi(token)
      .then((r) => {
        setTl(r);
        setTlLoi(null);
      })
      .catch((e: unknown) => setTlLoi(e instanceof ApiError ? e.message : "Không tải được danh sách chờ trả lại khách."));
  }, [token]);
  useEffect(() => {
    taiTl();
  }, [taiTl]);
  const taiCk = useCallback(() => {
    if (!token) return;
    api.accounting
      .ckKeChoChi(token)
      .then((r) => {
        setCk(r);
        setCkLoi(null);
      })
      .catch((e: unknown) => setCkLoi(e instanceof ApiError ? e.message : "Không tải được hàng chờ chi chiết khấu / kê."));
  }, [token]);
  useEffect(() => {
    taiCk();
  }, [taiCk]);
  const taiCuoc = useCallback(() => {
    if (!token || !coCuoc) return;
    giaoHangHpApi
      .cuocChoChi(token)
      .then((r) => {
        setCuoc(r.items);
        setCuocLoi(null);
      })
      .catch((e: unknown) => setCuocLoi(e instanceof ApiError ? e.message : "Không tải được hàng cước chờ chi."));
  }, [token, coCuoc]);
  useEffect(() => {
    taiCuoc();
  }, [taiCuoc]);
  const taiHangCho = useCallback(() => {
    taiGc();
    taiTl();
    taiCk();
    taiCuoc();
  }, [taiGc, taiTl, taiCk, taiCuoc]);

  // Hàng "Mua hàng chờ chi": nạp cả hàng (không phân trang), ô tìm lọc ngay trên máy.
  const [mh, setMh] = useState<MuaHangChoChi[] | null>(null);
  const [mhLoi, setMhLoi] = useState<string | null>(null);
  const [timMh, setTimMh] = useState("");
  const [lapMh, setLapMh] = useState<{ row: MuaHangChoChi; khoan: KhoanChi } | null>(null);
  // Phiếu chi gộp: các khoản đã tick cùng NCC. `lanGop` đổi sau khi lập để hàng chờ bỏ hết dấu tick.
  const [lapGop, setLapGop] = useState<{ ncc: { id: number | null; ten: string }; khoan: KhoanGop[] } | null>(null);
  const [lanGop, setLanGop] = useState(0);
  // Hóa đơn dịch vụ còn nợ (04/12/2026) nằm chung hàng này: nạp song song, lỗi nào cũng hiện lỗi chung.
  const [dv, setDv] = useState<DichVuChoChi[]>([]);
  const taiMh = useCallback(() => {
    if (!token) return;
    api.accounting
      .muaHangChoChi(token)
      .then((r) => {
        setMh(r);
        setMhLoi(null);
      })
      .catch((e: unknown) => setMhLoi(e instanceof ApiError ? e.message : "Không tải được hàng mua hàng chờ chi."));
    api.accounting
      .dichVuChoChi(token)
      .then((r) => setDv(r))
      .catch((e: unknown) => setMhLoi(e instanceof ApiError ? e.message : "Không tải được hóa đơn dịch vụ chờ chi."));
  }, [token]);
  useEffect(() => {
    taiMh();
  }, [taiMh]);

  const viec = useViecTrenPhieu(token, MAN, viecId);
  const [lapViec, setLapViec] = useState(false); // form đang mở là của việc
  const daLapViec = useRef<number | null>(null);
  const duViec = viec.du;
  useEffect(() => {
    if (!duViec || mh == null || daLapViec.current === duViec.item.id) return;
    const { item, actions } = duViec;
    if (item.source.type !== "don_mua_hang" || item.status !== "assigned" || !actions.create) return;
    const row = mh.find((r) => r.don.id === item.source.id);
    if (!row) return;
    daLapViec.current = item.id;
    setLapViec(true);
    const dong = dongMuaHang([row], []).filter((x) => x.loai !== "dv");
    if (dong.length === 1) setLapMh({ row, khoan: khoanCua(dong[0]!) });
    else setLapGop({ ncc: { id: row.don.supplier_id, ten: row.don.supplier_name ?? "" }, khoan: dong.map(khoanGop) });
  }, [duViec, mh]);
  const daiViec = <DaiViec viec={viec} toiId={user?.id ?? null} onMo={navigate} />;
  const roiViec = () => {
    setLapMh(null);
    setLapGop(null);
    setLapViec(false);
    viec.bo();
    navigate("cong-viec");
  };
  const trongForm = lapViec && token
    ? { dau: daiViec, nut: <NutTraViec token={token} viec={viec} onXong={roiViec} /> }
    : null;
  /** Đóng form chưa lập = rời việc; lập rồi thì giữ dải để thấy việc đã xong chưa. */
  const hetForm = (daLap = false) => {
    if (!lapViec) return;
    setLapViec(false);
    if (daLap) nhacHopThu();
    else viec.bo();
  };

  // Nối dây trang sổ (kỳ, thẻ, lọc, URL, tải + cùng kỳ, SSE, liên thông, ngăn): khuôn chung. Sự kiện
  // đẩy nạp lại thêm hàng gia công chờ chi.
  const cauHinh: CauHinhTrangPhieu<PaymentVoucherRow, TheLocPC, LocPC> = {
    man: MAN,
    moc: MOC_PC,
    locTuUrl,
    locLenUrl,
    locTrong: LOC_TRONG,
    thamSoLoc,
    thamSoTai,
    goiDanhSach: (t, p) => api.accounting.vouchers(t, p),
    theKhongBang: (t) => t === "gc" || t === "tl" || t === "ck" || t === "cuoc" || t === "mh",
    chuLoi: "Không tải được danh sách phiếu chi.",
    coTrang: PAGE_SIZE,
    coXemTaiKhoan,
    mucDichTaiKhoan: "pay",
    // Đơn được duyệt / đợt giao ghi mới / phiếu chi lập hay huỷ (ở đây, Công nợ, máy khác) đều đẩy
    // về nhóm `mua_ke_toan` ⇒ hàng "Mua hàng chờ chi" tự nhảy, không bắt tải lại.
    onSuKien: () => {
      taiHangCho();
      taiMh();
    },
  };
  const sp = useTrangPhieu(cauHinh, token, eventTick, focusQuery);
  const moDonMua = coXemDonMua ? setDonXem : undefined;
  const moHoaDon = coXemHoaDon ? (ma: string) => navigate("ke-toan-hoa-don-mua", { moHoaDonMuaMa: ma }) : undefined;
  const { the, setThe, loc, rows, mo, setMo, load } = sp;
  // Link "Chi tiền ở Phiếu chi" từ ngăn Đơn mua hàng ⇒ đứng ngay ở tab Mua hàng chờ chi, ô tìm điền sẵn
  // mã đơn ⇒ chỉ còn các khoản của đơn đó (xoá ô tìm là thấy lại cả hàng).
  useEffect(() => {
    if (!focusChoChi) return;
    setThe("mh");
    setTimMh(focusChoChi);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusChoChi]);
  const { soThe } = sp;
  const mucLoc = useMucThuChi("chi", false).ds;
  const muc = useMemo<MucLocNhanh[]>(() => [
    { key: "tat_ca", label: "Tất cả", count: soThe?.tat_ca },
    { key: "xong", label: "Đã chi", mau: "la", count: soThe?.xong },
    // Gia công không có đơn giá (chủ chốt 07/10/2026) ⇒ mục đếm việc, không cộng tiền. Không có việc
    // (hoặc đang tải) thì ẩn — trừ khi đang đứng ở mục đó (vd mở từ link) hoặc tải LỖI: lỗi thì mục vẫn
    // hiện (không số) để bấm vào thấy câu lỗi, việc chờ chi không lặng lẽ biến mất.
    ...(!coGc || (the !== "gc" && !gcLoi && (gc?.length ?? 0) === 0)
      ? []
      : [{ key: "gc", label: "Gia công chờ chi", mau: "cam" as const, count: gc?.length }]),
    ...(the !== "tl" && !tlLoi && (tl?.length ?? 0) === 0
      ? []
      : [{ key: "tl", label: "Chờ trả lại khách", mau: "cam" as const, count: tl?.length }]),
    ...(the !== "ck" && !ckLoi && (ck?.length ?? 0) === 0
      ? []
      : [{ key: "ck", label: coKe ? "Chờ chi CK / kê" : "Chờ chi chiết khấu", mau: "cam" as const, count: ck?.length }]),
    ...(!coCuoc || (the !== "cuoc" && !cuocLoi && (cuoc?.length ?? 0) === 0)
      ? []
      : [{ key: "cuoc", label: "Cước chờ chi", mau: "cam" as const, count: cuoc?.length }]),
    // Đơn mua chờ chi: luôn hiện (đây là chỗ duy nhất lập phiếu theo đơn mua) — đếm ĐƠN, không cộng tiền.
    // Đếm KHOẢN (cọc, từng đợt) như dòng của hàng — cùng cách đếm "Đơn hàng chờ thu".
    { key: "mh", label: "Mua hàng chờ chi", mau: "cam", count: mh ? dongMuaHang(mh, dv).length : undefined },
    { key: "da_huy", label: "Đã hủy", mau: "xam", count: soThe?.da_huy },
  ], [soThe, gc, gcLoi, coGc, tl, tlLoi, ck, ckLoi, cuoc, cuocLoi, coCuoc, the, mh, dv]);
  // Trạng thái trong nút Lọc = các tab có bảng (các hàng chờ thay cả bảng nên không vào).
  const dieuKien = useMemo(
    () => [
      dkTrangThaiPhieu({
        muc: muc.filter((m) => m.key !== "gc" && m.key !== "tl" && m.key !== "ck" && m.key !== "cuoc" && m.key !== "mh").map((m) => ({ id: m.key, nhan: m.label })),
        n: soThe, dang: the, dat: (id) => setThe(id as TheLocPC),
      }),
      ...dieuKienPhieu(CAU_HINH_LOC_PC, sp.taiKhoan, mucLoc),
    ],
    [muc, soThe, the, setThe, sp.taiKhoan, mucLoc],
  );
  // Dòng Cộng: số phiếu khớp với tổng tiền máy chủ cộng (có tính tab).
  const soXong = soPhieuCong({ the, n: soThe, tong: sp.tong });
  const luoi = useCauHinhLuoi(MAN);
  const luoiGc = useCauHinhLuoi(`${MAN}:gia-cong`);
  const luoiTl = useCauHinhLuoi(`${MAN}:tra-lai`);
  const luoiCk = useCauHinhLuoi(`${MAN}:ck-ke`);
  const luoiCuoc = useCauHinhLuoi(`${MAN}:cuoc-giao`);
  const luoiMh = useCauHinhLuoi(`${MAN}:mua-hang`);
  const moDon = coXemDonBan ? (id: number) => navigate("don-hang-ban", { openOrderId: id }) : undefined;
  const moLenhGc = coXemSx ? (lsxId: number) => navigate("ke-hoach-sx", { openLsxId: lsxId }) : undefined;
  const cotHien = luoi.rongHien(luoi.xep(COT_PHIEU_CHI).filter((c) => !luoi.an.has(c.key)));

  return (
    <main className="kt-trang lds">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">{VOUCHER_PAGE_LABEL}</h1>
        <div className="lds-dau__nut">
          {coLap && (
            <Button variant="accent" onClick={() => setLapRoi(true)}>
              <Plus size={15} aria-hidden="true" /> Lập phiếu chi
            </Button>
          )}
        </div>
      </header>
      {!lapViec && (viec.du || viec.loi) && daiViec}

      <section className="lds-loc">
        <LocNhanhTrangThai muc={muc} dang={the} onChon={(k) => setThe(k as TheLocPC)} />
        {/* Mục "Gia công chờ chi" không có bảng phiếu ⇒ ô tìm, bộ lọc không áp vào, ẩn đi; còn nút Cột
            của chính hàng gia công. */}
        {the === "gc" ? (
          <div className="lds-loc__thanh tl-thanh">
            <ChonCot cot={COT_GIA_CONG} {...luoiGc.chonCot} />
          </div>
        ) : the === "tl" ? (
          <div className="lds-loc__thanh tl-thanh">
            <ChonCot cot={COT_TRA_LAI} {...luoiTl.chonCot} />
          </div>
        ) : the === "ck" ? (
          <div className="lds-loc__thanh tl-thanh">
            <ChonCot cot={cotCkKe(coKe)} {...luoiCk.chonCot} />
          </div>
        ) : the === "cuoc" ? (
          <div className="lds-loc__thanh tl-thanh">
            <ChonCot cot={COT_CUOC_GIAO} {...luoiCuoc.chonCot} />
          </div>
        ) : the === "mh" ? (
          <div className="lds-loc__thanh tl-thanh" role="search">
            <OTim value={timMh} onChange={setTimMh} placeholder="Tìm mã đơn, nhà cung cấp" ariaLabel="Tìm đơn mua chờ chi" />
            <ChonCot cot={COT_MUA_HANG} {...luoiMh.chonCot} />
          </div>
        ) : (
          <div className="lds-loc__thanh tl-thanh" role="search">
            <OTim value={sp.tim} onChange={sp.setTim} placeholder="Tìm số phiếu, người nhận, lý do, mã đơn"
              ariaLabel="Tìm phiếu chi" />
            <ThanhLoc ky={sp.ky} moc={MOC_PC} onKy={sp.setKy} dieuKien={dieuKien} loc={loc} onLoc={sp.setLoc} />
            <ChonCot cot={COT_PHIEU_CHI} {...luoi.chonCot} />
          </div>
        )}
      </section>

      {the === "gc" ? (
        <HangChoGiaCong key={lanGc} rows={gc} loi={gcLoi} onLap={coLap ? setLapGc : undefined} luoi={luoiGc}
          onMoLenh={moLenhGc} />
      ) : the === "tl" ? (
        <HangChoTraLai rows={tl} loi={tlLoi} onLap={coLap ? setLapTl : undefined} onMoDon={moDon} luoi={luoiTl} />
      ) : the === "ck" ? (
        <HangChoCkKe key={lanCk} rows={ck} loi={ckLoi} onLap={coLap ? setLapCk : undefined} onMoDon={moDon} luoi={luoiCk} />
      ) : the === "cuoc" ? (
        <HangChoCuocGiao key={lanCuoc} rows={cuoc} loi={cuocLoi} onLap={coLap ? setLapCuoc : undefined}
          onMoDon={moDon} luoi={luoiCuoc}
          onMoPhieu={can("phieu_giao_hang", "read")
            ? (id) => navigate("phieu-giao-hang", { openPhieuGiaoId: id }) : undefined} />
      ) : the === "mh" ? (
        <HangChoMuaHang
          key={lanGop}
          rows={mh}
          dichVu={dv}
          loi={mhLoi}
          tim={timMh}
          onLap={coLap ? (row, khoan) => setLapMh({ row, khoan }) : undefined}
          onLapDichVu={coLap ? (d) => setLapGop({
            ncc: { id: d.supplier_id, ten: d.supplier_name },
            khoan: [{
              purchase_request_id: null, purchase_invoice_id: d.purchase_invoice_id, ma_don: d.hoa_don_ma ?? d.so_hoa_don,
              delivery_id: null, nhan: "Dịch vụ", dien_giai: d.dien_giai, han: d.han, con: d.con_no,
            }],
          }) : undefined}
          onLapGop={coLap ? (ncc, khoan) => setLapGop({ ncc, khoan }) : undefined}
          onMoDon={moDonMua}
          luoi={luoiMh}
        />
      ) : (
        <>
          <VouchersTable
            cot={cotHien}
            luoi={luoi}
            rows={rows}
            loading={sp.loading}
            loi={sp.loi}
            onTaiLai={load}
            dangXem={mo?.id ?? null}
            onMo={(id) => setMo(rows.find((r) => r.id === id) ?? null)}
            coLoc={dangLoc(the, loc, sp.timTre)}
            onBoLoc={sp.boLoc}
            onLap={coLap ? () => setLapRoi(true) : undefined}
            onMoDonMua={moDonMua}
            onMoHoaDon={moHoaDon}
            trang={sp.page}
            size={sp.size}
            tong={sp.tong}
            onTrang={sp.datTrang}
            onSize={sp.setSize}
            tongTien={sp.tongTien}
            soXong={soXong}
          />
          <GoiYPhim />
        </>
      )}

      {mo && (
        <VouchersDrawer
          dau={mo}
          eventTick={eventTick}
          quyen={{ lap: coLap, huy: coHuy, in: coIn, xemDonMua: coXemDonMua }}
          len={sp.len}
          xuong={sp.xuong}
          onDong={() => setMo(null)}
          onDoi={load}
          onMoDonMua={moDonMua}
          onMoHoaDon={moHoaDon}
          onMoPhieuThu={(code) => navigate("ke-toan-phieu-thu", { focusReceiptQuery: code })}
          onMoYeuCau={coXemYeuCau ? (code) => navigate("yeu-cau-mua-hang", { focusRequestCode: code }) : undefined}
        />
      )}
      {donXem && (
        <XemDonMuaTheoMa code={donXem} navigate={navigate} tang={1} onDong={() => setDonXem(null)}
          onMoChoChi={(code) => {
            setMo(null);
            setThe("mh");
            setTimMh(code);
          }} />
      )}
      {lapRoi && (
        <StandaloneVoucherDialog
          onClose={() => setLapRoi(false)}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onSaved={(saved) => {
            setLapRoi(false);
            setMo(saved);
            load();
          }}
        />
      )}
      <ViecTrongForm.Provider value={trongForm}>
      {lapMh && (
        <PaymentVoucherDialog
          purchase={lapMh.row.don}
          coc={lapMh.khoan.coc}
          dotId={lapMh.khoan.coc ? null : lapMh.khoan.dotId}
          onClose={() => {
            setLapMh(null);
            hetForm();
          }}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onSaved={(saved) => {
            setLapMh(null);
            hetForm(true);
            setMo(saved);
            load();
            taiMh();
          }}
        />
      )}
      {lapGop && (
        <LapPhieuChiGop
          supplierId={lapGop.ncc.id ?? undefined}
          supplierName={lapGop.ncc.ten}
          khoan={lapGop.khoan}
          onClose={() => {
            setLapGop(null);
            hetForm();
          }}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onSaved={(saved) => {
            setLapGop(null);
            hetForm(true);
            setLanGop((n) => n + 1);
            setMo(saved);
            load();
            taiMh();
          }}
        />
      )}
      </ViecTrongForm.Provider>
      {lapGc && lapGc.length > 0 && (
        <LapPhieuChiGiaCongModal
          rows={lapGc}
          onClose={() => setLapGc(null)}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onDone={(saved) => {
            setLapGc(null);
            setLanGc((n) => n + 1);
            setMo(saved);
            load();
            taiGc();
          }}
        />
      )}
      {lapCk && lapCk.length > 0 && (
        <LapPhieuChiCkKeModal
          dong={lapCk}
          onClose={() => setLapCk(null)}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onSaved={(saved) => {
            setLapCk(null);
            setLanCk((x) => x + 1);
            setMo(saved);
            load();
            taiCk();
          }}
        />
      )}
      {lapCuoc && lapCuoc.length > 0 && (
        <LapPhieuChiCuocModal
          dong={lapCuoc}
          onClose={() => setLapCuoc(null)}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onSaved={(saved) => {
            setLapCuoc(null);
            setLanCuoc((x) => x + 1);
            setMo(saved);
            load();
            taiCuoc();
          }}
        />
      )}
      {lapTl && lapTl.customer_id != null && (
        <TraLaiTienKhachModal
          khachId={lapTl.customer_id}
          khachTen={lapTl.customer_name ?? ""}
          don={{ id: lapTl.order_id, ma: lapTl.order_code, daNhan: 0, conLai: lapTl.con_lai, daTraLai: lapTl.da_tra_lai }}
          duongDan={<>Phiếu chi &gt; Chờ trả lại khách &gt; {lapTl.order_code}</>}
          onClose={() => setLapTl(null)}
          onMoTaiKhoan={() => navigate("ke-toan-tai-khoan-ngan-hang")}
          onDone={(saved) => {
            setLapTl(null);
            setMo(saved);
            load();
            taiTl();
          }}
        />
      )}
    </main>
  );
}
