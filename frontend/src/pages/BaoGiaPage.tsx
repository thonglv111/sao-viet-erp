// Báo giá (Quotation / Quote) — spec-09, Phase 2B/2C/2D.
// Danh sách phiếu (mã+version, khách, tổng giá bán, trạng thái, hạn hiệu lực) + Tạo/Sửa
// (H-V-I structure, multi-quantity spreadsheet pricing table, version timeline, PDF preview & Order handoff).
import {
  Fragment,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  ApiError,
  api,
  anhNho, assetUrl,
  type EnumOption,
  type LoaiBaoGia,
  type QuotationActivity,
  type QuotationDetail,
  type QuotationEnumsOut,
  type QuotationRow,
  type QuotationStats,
  type QuoteItemDetail,
} from "../api/client";
import { gopTheoNhom, gopTrungTen, nhomLechSoLuong } from "../utils/gop-nhom";
import { useAuth } from "../auth/useAuth";
import { useCan, useTat } from "../auth/permissions";
import { Button } from "../components/Button";
import { ChonNgay } from "../components/ChonNgay";
import { EmptyRow, EmptyState } from "../components/EmptyState";
import {
  CuonLuoi,
  ChipTT,
  ChonCot,
  LocNhanhTrangThai,
  OTim,
  rongLuoi,
  TieuDeSapXep,
  ngayVN,
  soVN,
  tenKhachGon,
  useCauHinhLuoi,
  type CotLuoi,
  type MauTT,
  OXuong,
} from "../components/LuoiDs";
import { LocNguoiPhuTrach } from "../components/LocNguoiPhuTrach";
import { PhanTrangDayDu } from "../components/PhanTrangDayDu";
import { DaiKhachHang } from "../components/DaiKhachHang";
import { ONhapSo } from "../components/ONhapSo";
import { OHaiTab, type Kieu } from "../components/OHaiTab";
import { LOC_BG_TRONG, locBGLenUrl, locBGTuUrl, thamSoLocBG, useDieuKienBaoGia, type LocBaoGia } from "./loc-kinh-doanh/dieu-kien-bao-gia";
import { ThanhLoc } from "./thanh-loc/ThanhLoc";
import { dkTheoTab } from "./thanh-loc/thanh-loc";
import "./loc-kinh-doanh/loc-kinh-doanh.css";
import { kyLenUrl, kyTuUrl, thamSoKy, type KyDS } from "./thanh-loc/ky-danh-sach";
import { useLocMan } from "./thanh-loc/useLocMan";
// Đầu trang bản in = ĐÚNG tấm letterhead giấy của công ty (tên + logo + thông tin liên hệ + 4
// huy hiệu chứng nhận + viền kép, đã nằm sẵn trong ảnh) — chủ xưởng đưa file, chốt 10/09/2026.
// Trước đây khối này dựng bằng HTML từ 5 ảnh rời + SVN_COMPANY: mỗi lần letterhead giấy đổi là
// phải sửa code, mà chữ dựng lại vẫn không khớp bản in thật.
import letterheadUrl from "../assets/letterhead-sao-viet-nhat.jpg";
import { useInTuDong } from "./bao-gia-in-tu-dong";
import { congTongBaoGia, dongDuocCong } from "./bao-gia-tong";
import { useKhiTickDoi } from "../hooks/useKhiTickDoi";
import {
  Activity,
  AlertCircle,
  ArrowLeftRight,
  ArrowRight,
  ArrowUpFromLine,
  Ban,
  Calendar,
  Check,
  ChevronLeft,
  CornerDownLeft,
  DollarSign,
  ExternalLink,
  FileText,
  GitBranch,
  History,
  ImagePlus,
  Lock,
  Paperclip,
  Pencil,
  Plus,
  Printer,
  RefreshCw,
  Save,
  Send,
  Table,
  TriangleAlert,
  Undo2,
  X,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { fmtDateTimePhut } from "../utils/format";
import { StatusTabs } from "../components/StatusTabs";
import { DaiGuiDuyet, useXemTruoc } from "../components/duyet/DaiGuiDuyet";
import { DaiDaSua, DaiTraLai } from "../components/duyet/DaiTraLai";
import { ChipDuyet, NutDuyetChungTu, useDuyetChungTu } from "../components/duyet/NutDuyetChungTu";
import { TabQuyTrinh } from "../components/duyet/TabQuyTrinh";
import { homNayVN, soNgay } from "../utils/ky";
import "./bao-gia.css";
import { TrangBaoGiaThuongMai } from "./thuong-mai/BaoGiaThuongMai";
import { BangInBaoGiaTM } from "./thuong-mai/BangInBaoGiaTM";
import { taoLuot } from "../lib/luotMoiNhat";

// Điều khoản MẶC ĐỊNH điền sẵn khi tạo báo giá (khớp DEFAULT_TERMS backend). Mỗi dòng = 1 điều
// khoản; bản in tự đánh số 1..N theo dòng. Sale sửa thoải mái trước khi gửi khách.
const DEFAULT_TERMS = [
  "Bản báo giá có hiệu lực trong vòng 30 ngày kể từ ngày báo giá.",
  "Thời gian giao mẫu 5 ngày kể từ khi duyệt file.",
  "Thời gian giao hàng từ 7 - 10 ngày kể từ ngày duyệt mẫu in.",
  "Đơn giá trên đã bao gồm phí vận chuyển tận nơi đến khách hàng.",
  "Thời hạn thanh toán: 60 ngày kể từ ngày giao hàng và xuất hóa đơn tài chính.",
  "Để biết thêm chi tiết về sản phẩm vui lòng liên hệ: Mr Sơn – Mobile: 093.313.4668"
].join("\n");

// Thông tin công ty in trên báo giá — Sao Việt Nhật. Số liệu lấy từ letterhead thật của công ty.
const SVN_COMPANY = {
  name: "CÔNG TY CỔ PHẦN IN SAO VIỆT NHẬT",
  nameEn: "Sao Viet Nhat",
  address: "1/473, Khu phố Hòa Lân 2, Phường Thuận Giao, TP. Hồ Chí Minh, VN",
  taxCode: "0312514000",
  phone: "0274 2460 048",
  email: "inansaovietnhat@gmail.com",
  website: "www.saovietnhat.com",
  // Địa danh ban hành ghi trên dòng ngày tháng — theo đúng letterhead công ty đang dùng.
  placeOfIssue: "Bình Dương",
  sender: "—",
  senderEmail: "—",
};

const PAGE_SIZE = 25;

// Dải kỳ của danh sách tính theo một trong ba mốc; cột ngày cuối bảng hiện đúng mốc đang chọn.
const MOC_BG: [string, string][] = [["tao", "Ngày tạo"], ["gui", "Ngày gửi khách"], ["hieu_luc", "Hạn hiệu lực"]];
const COT_SAP_THEO_MOC: Record<string, string> = { tao: "created_at", gui: "sent_at", hieu_luc: "valid_until" };
type LocMan = { ky: KyDS; loc: LocBaoGia };

/** Số đang gõ dở của một dòng báo giá (chưa lưu): chiết khấu `ck`, lợi nhuận `ln` (% hoặc số tiền), giá bán gõ tay `gia`. */
type NhapDong = { ck?: { k: Kieu; v: number }; ln?: { k: Kieu; v: number }; gia?: number; ke?: { k: Kieu; v: number } };
const LOC_MAN_TRONG: LocMan = { ky: { loai: "tat_ca", moc: "tao" }, loc: LOC_BG_TRONG };
const docLocMan = (p: URLSearchParams): LocMan => ({
  ky: kyTuUrl(p, MOC_BG.map(([m]) => m), "tao"),
  loc: locBGTuUrl(p),
});
const ghiLocMan = (t: LocMan) => ({ ...kyLenUrl(t.ky, "tao"), ...locBGLenUrl(t.loc) });

function labelOf(options: EnumOption[], value: string | null): string {
  if (!value) return "—";
  return options.find((o) => o.value === value)?.label ?? value;
}

function fmtDate(v: string | null): string {
  if (!v) return "—";
  try {
    return new Date(v).toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
  } catch {
    return v;
  }
}

export function BaoGiaPage({
  openQuoteId = null,
  moQuyTrinh = false,
  navSeq,
  navigate,
  eventTick = 0,
  loai,
}: {
  openQuoteId?: number | null;
  /** Tới từ "Xem quy trình": báo giá `openQuoteId` mở thẳng tab Quy trình. */
  moQuyTrinh?: boolean;
  /** Đổi theo mỗi lượt điều hướng: bấm lại cùng một báo giá vẫn mở. */
  navSeq?: number;
  navigate?: (id: string, params?: any) => void;
  /** Màn Báo giá thương mại (In Hà Phương, docs/design-ha-phuong-30-11-2026.md phần 3) dùng lại danh
   *  sách này với `loai="thuong_mai"`; vắng = báo giá in ấn. Bản cài tắt phân hệ thương mại thì bỏ qua. */
  loai?: LoaiBaoGia;
  /** Tăng 1 mỗi lần kênh SSE báo luồng duyệt đổi (AppShell giữ kênh DUY NHẤT, đẩy tick xuống đây).
   *  Vào deps của `load()` → danh sách + số đếm tab tự tươi, không phải F5. */
  eventTick?: number;
} = {}) {
  const { token } = useAuth();
  const tatPhanHe = useTat();
  const loaiMan: LoaiBaoGia | undefined = tatPhanHe("thuong_mai") ? undefined : (loai ?? "in_an");
  const laTM = loaiMan === "thuong_mai";
  const khoaMan = laTM ? "bao-gia-thuong-mai" : "bao-gia";
  const [taoMoi, setTaoMoi] = useState(false);

  const [rows, setRows] = useState<QuotationRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(PAGE_SIZE);
  // Hộp lọc NV phụ trách — null = tất cả người trong tầm nhìn.
  const [nguoi, setNguoi] = useState<number | null>(null);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [enums, setEnums] = useState<QuotationEnumsOut | null>(null);
  // Dải kỳ + bộ lọc nâng cao — ghi lên URL, nhớ theo màn khi mở chi tiết rồi quay lại.
  const [locMan, setLocManGoc] = useLocMan(khoaMan, LOC_MAN_TRONG, docLocMan, ghiLocMan);
  const setLocMan = (t: LocMan) => {
    setLocManGoc(t);
    setPage(1);
  };
  const dkRieng = useDieuKienBaoGia(loaiMan);
  const khoaLoc = JSON.stringify({ ...thamSoKy(locMan.ky), ...thamSoLocBG(locMan.loc) });
  // Mặc định xếp mới nhất theo đúng mốc của cột ngày (mở từ link "theo hạn hiệu lực" thì xếp theo hạn).
  const [sort, setSort] = useState(() => `-${COT_SAP_THEO_MOC[locMan.ky.moc]}`);

  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  // Báo giá đang mở. Chỉ giữ ID — khung chi tiết tự tải; trước đây trang này GET chi tiết một lần
  // chỉ để lấy lại đúng cái id rồi khung chi tiết GET thêm lần nữa.
  const [openId, setOpenId] = useState<number | null>(openQuoteId);

  const [stats, setStats] = useState<QuotationStats | null>(null);
  const [tongGiaBan, setTongGiaBan] = useState(0);
  const luoi = useCauHinhLuoi(khoaMan);
  const xemDon = useCan()(laTM ? "don_ban_thuong_mai" : "don_hang_ban", "read");
  const taoDuoc = useCan()("bao_gia_thuong_mai", "create");

  // Đi từ màn khác tới (phiếu tính giá, CRM, nhật ký): mở thẳng chi tiết.
  useEffect(() => {
    if (openQuoteId != null) setOpenId(openQuoteId);
  }, [openQuoteId, navSeq]);

  const load = useCallback(() => {
    // Đang mở chi tiết thì danh sách không hiện — khỏi tải; đóng chi tiết là tải lại.
    if (!token || openId != null) return;
    setLoading(true);
    setListError(null);
    api.quotations
      .list(token, {
        q: q.trim() || undefined,
        status: statusFilter || null,
        nguoi,
        sort,
        page,
        size,
        loc: { ...JSON.parse(khoaLoc), loai: loaiMan },
      })
      .then((res) => {
        setRows(res.items);
        setTotal(res.total);
        setTongGiaBan(res.tong_gia_ban ?? 0);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.isForbidden) setForbidden(true);
        else setListError("Không tải được danh sách báo giá.");
      })
      .finally(() => setLoading(false));

    // Số đếm cho thanh tab — theo ĐÚNG ô tìm, kỳ, bộ lọc đang áp: bấm tab nào bảng ra đúng số đó.
    api.quotations
      .stats(token, nguoi, { q: q.trim() || undefined, ...JSON.parse(khoaLoc), loai: loaiMan })
      .then(setStats)
      .catch(() => setStats(null));
    // eventTick: SSE báo có trình duyệt / có quyết định → chạy lại cả list lẫn stats.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, q, statusFilter, sort, page, size, eventTick, nguoi, openId, khoaLoc, loaiMan]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!token) return;
    api.quotations
      .enums(token)
      .then(setEnums)
      .catch(() => setEnums(null));
  }, [token]);

  function openDetail(row: QuotationRow) {
    setOpenId(row.id);
  }

  const statuses = enums?.statuses ?? [];
  // Tab trạng thái đếm số — "Cần xử lý" = nháp + đã gửi chờ khách. Dùng chung cho thanh tab và
  // điều kiện "Trạng thái" trong nút Lọc (đọc/ghi thẳng tab, không đẻ state lọc thứ hai).
  const tabTrangThai: { key: string; label: string; count?: number; tone?: "alert"; mau?: MauTT }[] = [
    { key: "", label: "Tất cả", count: stats?.total },
    { key: "need_action", label: "Cần xử lý", count: stats?.need_action, tone: "alert" },
    { key: "draft", label: "Soạn", count: stats?.draft },
    // "Chờ duyệt" = báo giá đặc thù đã Gửi duyệt (list đã lọc theo phạm vi → người duyệt
    // thấy đúng "chờ TÔI duyệt"). Tone alert để nổi bật việc cần quyết định.
    ...(laTM ? [] : [{ key: "pending_approval", label: "Chờ duyệt", count: stats?.pending_approval, tone: "alert" as const }]),
    // "Đã duyệt" cũng tô đỏ: GĐ duyệt xong thì bóng sang chân sale — còn nằm đây là còn
    // việc (phải gửi khách), không phải trạng thái nghỉ.
    ...(laTM ? [] : [{ key: "approved", label: "Đã duyệt", count: stats?.approved, tone: "alert" as const }]),
    { key: "sent", label: "Đã gửi khách", count: stats?.sent },
    { key: "accepted", label: "Khách đồng ý", count: stats?.accepted },
    { key: "converted_to_order", label: "Đã lên đơn", count: stats?.converted_to_order },
    { key: "rejected", label: "Từ chối", count: stats?.rejected },
    { key: "expired", label: "Hết hiệu lực", count: stats?.expired },
  ];
  const datTrangThai = (k: string) => {
    setStatusFilter(k);
    setPage(1);
  };
  const dieuKien = [
    dkTheoTab<LocBaoGia>({
      tabs: tabTrangThai.map((t) => ({ id: t.key, nhan: t.label, so: t.count })),
      tatCa: "",
      dang: statusFilter,
      dat: datTrangThai,
    }),
    ...dkRieng,
  ];

  if (forbidden) {
    return (
      <main className="rdx-quote">
        <div className="banner banner--error" role="alert">
          Bạn không có quyền truy cập Báo giá (403).
        </div>
      </main>
    );
  }

  // Báo giá thương mại: MỘT trang cho tạo mới, sửa nháp và xem, cùng khuôn trang chi tiết báo giá in ấn
  // (không phiếu tính giá, không bước duyệt). Lưu báo giá mới xong ở lại đúng trang đó với mã vừa cấp.
  if (laTM && (taoMoi || openId != null)) {
    return (
      <TrangBaoGiaThuongMai key={openId ?? "moi"} quotationId={taoMoi ? null : openId} statuses={statuses}
        navigate={navigate} eventTick={eventTick} onChanged={() => load()}
        onClose={() => { setTaoMoi(false); setOpenId(null); }}
        onCreated={(id) => { setTaoMoi(false); setOpenId(id); }} />
    );
  }

  // Detail = trang 2 cột in-page (thay danh sách), giống prototype inan5 (viewList ⇄ viewEditor).
  if (openId != null) {
    return (
      <QuotationDetailView
        quotationId={openId}
        tabDau={moQuyTrinh && openId === openQuoteId ? "qt" : undefined}
        statuses={statuses}
        navigate={navigate}
        onClose={() => setOpenId(null)}
        onChanged={() => load()}
        eventTick={eventTick}
      />
    );
  }

  // Cột ngày thứ hai chạy theo mốc kỳ (Ngày tạo / Ngày gửi khách); mốc "Hạn hiệu lực" đã có cột
  // Hiệu lực riêng nên cột này về Ngày tạo.
  const mocNgay = locMan.ky.moc === "gui" ? "gui" : "tao";
  const nhanNgay = mocNgay === "gui" ? "Ngày gửi khách" : "Ngày tạo";
  const hien = (k: string) => !luoi.an.has(k);
  const cotHien = luoi.rongHien(luoi.xep(COT_BG).filter((c) => hien(c.key)).map((c) => (c.key === "ngay" ? { ...c, label: nhanNgay }
    // Báo giá thương mại: ô Lãi có thể là chữ "Thiếu giá vốn", 60px thì bị cắt.
    : c.key === "lai" && laTM ? { ...c, w: 112 } : c)));
  const viTriGia = cotHien.findIndex((c) => c.key === "gia");
  const muc = tabTrangThai.map((t) => ({ ...t, mau: t.key ? MAU_TRANG_THAI[t.key] : undefined }));
  // Sao Việt Nhật (mọi báo giá phải duyệt): thanh chip chỉ còn "Chờ duyệt", bấm lần nữa thì bỏ lọc. Các
  // trạng thái khác vẫn chọn được trong ô Trạng thái của nút Lọc (dùng nguyên `tabTrangThai`).
  const chiChoDuyet = tatPhanHe("thuong_mai");
  const mucChip = chiChoDuyet ? muc.filter((m) => m.key === "pending_approval") : muc;

  return (
    <main className="rdx-quote lds">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">{laTM ? "Báo giá thương mại" : "Báo giá in ấn"}</h1>
        {/* Báo giá in ấn LUÔN khởi từ 1 Phiếu tính giá (1 PTG → 1 BG): nút này sang màn Tính giá, ở đó
            bấm "Báo giá →" để tạo/mở báo giá. Báo giá thương mại soạn thẳng ở trang Soạn báo giá. */}
        <div className="lds-dau__nut">
          {laTM ? (
            taoDuoc && (
              <Button variant="accent" onClick={() => setTaoMoi(true)}>
                <Plus size={15} /> Báo giá mới
              </Button>
            )
          ) : (
            <Button variant="accent" onClick={() => navigate?.("tinh-gia")}>
              <Plus size={15} /> Báo giá mới
            </Button>
          )}
        </div>
      </header>

      <section className="lds-loc">
        {mucChip.length > 0 && (
          <LocNhanhTrangThai muc={mucChip} dang={statusFilter}
            onChon={(k) => datTrangThai(chiChoDuyet && k === statusFilter ? "" : k)} />
        )}
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim
            value={q}
            onChange={(v) => {
              setQ(v);
              setPage(1);
            }}
            placeholder="Tìm mã báo giá, khách hàng, sản phẩm"
            ariaLabel="Tìm báo giá"
          />
          <ThanhLoc
            ky={locMan.ky}
            moc={MOC_BG}
            onKy={(ky) => {
              // Đổi mốc thì cột ngày cũng đổi — đang xếp theo cột ngày thì xếp theo mốc mới luôn.
              if (ky.moc !== locMan.ky.moc && Object.values(COT_SAP_THEO_MOC).includes(sort.replace("-", ""))) {
                setSort(`${sort.startsWith("-") ? "-" : ""}${COT_SAP_THEO_MOC[ky.moc]}`);
              }
              setLocMan({ ...locMan, ky });
            }}
            dieuKien={dieuKien}
            loc={locMan.loc}
            onLoc={(loc) => setLocMan({ ...locMan, loc })}
          />
          <LocNguoiPhuTrach
            nap={(t) => api.quotations.nguoiPhuTrach(t, loaiMan)}
            value={nguoi}
            onChange={(v) => {
              setNguoi(v);
              setPage(1);
            }}
            donVi="BG"
          />
          <ChonCot cot={COT_BG} {...luoi.chonCot} />
        </div>
      </section>

      <div className="lds-sheet">
        <CuonLuoi ghim={luoi.soGhim(cotHien)}>
          <table className="lds-g" style={{ minWidth: rongLuoi(cotHien) }}>
            <colgroup>
              {cotHien.map((c) => (
                <col key={c.key} style={c.w ? { width: c.w } : undefined} />
              ))}
            </colgroup>
            <thead>
              <tr>
                {cotHien.map((c) => (
                  <th key={c.key} className={c.n ? "n" : undefined}>
                    {c.sx ? (
                      <TieuDeSapXep label={c.label} cot={c.key === "ngay" ? COT_SAP_THEO_MOC[mocNgay] : c.sx} sort={sort} onSort={setSort} />
                    ) : (
                      c.label
                    )}
                    {luoi.keo(c.key)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && rows.length === 0 ? (
                <EmptyRow colSpan={cotHien.length} trangThai="dang-tai" />
              ) : listError ? (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    <span className="lds-do">{listError}</span>{" "}
                    <button type="button" className="lds-lk" onClick={() => load()}>
                      Thử lại
                    </button>
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    {!q.trim() && khoaLoc === "{}" && !statusFilter && nguoi == null
                      ? "Chưa có báo giá thương mại nào được tạo."
                      : "Không có báo giá nào khớp điều kiện đang lọc."}
                  </td>
                </tr>
              ) : (
                rows.map((r) => (
                  <tr
                    key={r.id}
                    className="lds-dong"
                    tabIndex={0}
                    onClick={() => openDetail(r)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        openDetail(r);
                      }
                    }}
                  >
                    {cotHien.map((c) => (
                      <OBaoGia
                        key={c.key}
                        cot={c.key}
                        r={r}
                        statuses={statuses}
                        mocNgay={mocNgay}
                        onMoDon={xemDon && navigate
                          ? (id) => navigate(laTM ? "don-hang-thuong-mai" : "don-hang-ban", { openOrderId: id })
                          : undefined}
                      />
                    ))}
                  </tr>
                ))
              )}
              {/* Dòng Cộng: Σ giá bán của MỌI báo giá khớp bộ lọc (máy chủ cộng), không chỉ trang đang xem. */}
              {rows.length > 0 && viTriGia > 0 ? (
                <tr className="lds-cong lds-nhom">
                  <td className="lead" colSpan={viTriGia}>
                    <span className="lds-dinh-trai">Cộng {total.toLocaleString("vi-VN")} báo giá</span>
                  </td>
                  <td className="n">{soVN(tongGiaBan)}</td>
                  {cotHien.length - viTriGia - 1 > 0 ? <td colSpan={cotHien.length - viTriGia - 1} /> : null}
                </tr>
              ) : null}
            </tbody>
          </table>
        </CuonLuoi>
        {!listError && total > 0 && (
          <PhanTrangDayDu
            trang={page}
            size={size}
            tong={total}
            soDong={rows.length}
            onTrang={setPage}
            onSize={(n) => {
              setSize(n);
              setPage(1);
            }}
            loading={loading}
            donVi="báo giá"
            ariaLabel="Phân trang báo giá"
          />
        )}
      </div>
    </main>
  );
}

// --- Lưới danh sách (phương án A, 07/10/2026) --------------------------------------------------
// Thứ tự: Mã, Ngày, Khách, Sản phẩm, Giá bán, Lãi, Trạng thái, Người duyệt, Hiệu lực,
// Đơn hàng (chứng từ kế tiếp), NV phụ trách. Cột Số lượng ĐÃ GỠ (13/10/2026): báo giá nhiều sản phẩm
// khác loại thì một con số SL của dòng đầu không nói lên gì — SL từng dòng xem trong báo giá.
const COT_BG: (CotLuoi & { w?: number; n?: boolean; sx?: string })[] = [
  { key: "ma", label: "Mã báo giá", coDinh: true, w: 140, sx: "code" },
  { key: "ngay", label: "Ngày tạo", w: 110, sx: "created_at" },
  { key: "khach", label: "Khách hàng", w: 200 },
  { key: "sp", label: "Sản phẩm", w: 195 },
  { key: "gia", label: "Giá bán gồm VAT", w: 130, n: true, sx: "total" },
  { key: "lai", label: "Lãi", w: 60, n: true },
  { key: "tt", label: "Trạng thái", w: 150, sx: "status" },
  { key: "duyet", label: "Người duyệt", w: 120 },
  { key: "han", label: "Hiệu lực", w: 108, sx: "valid_until" },
  { key: "don", label: "Đơn hàng", w: 90 },
  { key: "nguoi", label: "NV phụ trách" },
];

// Chấm màu hàng lọc nhanh — cùng sắc với chip trạng thái của dòng (BADGE_TRANG_THAI).
const MAU_TRANG_THAI: Record<string, MauTT | undefined> = {
  need_action: "do",
  draft: "slate",
  pending_approval: "vang",
  approved: "xanh",
  sent: "cyan",
  accepted: "la",
  converted_to_order: "tim",
  rejected: "do",
  expired: "cam",
  cancelled: "xam",
};

/** Chip trạng thái báo giá dùng ngoài vỏ `.rdx-quote` (chi tiết báo giá thương mại): cùng sắc với
 *  chip ở dòng danh sách. `StatusPill` chỉ có kiểu bên trong `.rdx-quote`. */
export function ChipTrangThaiBaoGia({ status, statuses }: { status: string; statuses: EnumOption[] }) {
  return <ChipTT mau={MAU_TRANG_THAI[status] ?? "slate"}>{labelOf(statuses, status)}</ChipTT>;
}

const NHAN_DON: Record<string, string> = {
  draft: "Nháp",
  ordered: "Đã chốt",
  cancelled: "Hủy",
};

function OBaoGia({
  cot,
  r,
  statuses,
  mocNgay,
  onMoDon,
}: {
  cot: string;
  r: QuotationRow;
  statuses: EnumOption[];
  mocNgay: "tao" | "gui";
  onMoDon?: (orderId: number) => void;
}) {
  switch (cot) {
    case "ma":
      return (
        <td title={(r.version_count ?? 1) > 1 ? `${r.version_count} phiên bản` : undefined}>
          {r.code}
          <span className="lds-u">v{r.version}</span>
        </td>
      );
    case "ngay":
      return <td>{ngayVN(mocNgay === "gui" ? r.sent_at ?? null : r.created_at ?? null)}</td>;
    case "khach":
      return r.customer_name ? (
        <OXuong title={r.customer_name}>{tenKhachGon(r.customer_name)}</OXuong>
      ) : (
        <td className="lds-mu3">{r.customer_id != null ? `KH #${r.customer_id}` : "Chưa chọn khách"}</td>
      );
    case "sp": {
      const ten = r.san_pham ?? r.product_summary ?? null;
      return (
        <OXuong
          title={r.product_summary ?? ten ?? undefined}
          kem={(r.so_sp_khac ?? 0) > 0 ? <span className="lds-tag">+{r.so_sp_khac}</span> : null}
        >
          {ten ?? <span className="lds-mu3">—</span>}
        </OXuong>
      );
    }
    case "gia":
      return <td className="n">{r.total != null ? soVN(r.total) : <span className="lds-mu3">—</span>}</td>;
    case "lai":
      return (
        <td className="n">
          {r.margin_percent != null ? `${Math.round(r.margin_percent)}%`
            : <span className="lds-mu3" title={r.thieu_gia_von ? "Thiếu giá vốn" : undefined}>{r.thieu_gia_von ? "Thiếu giá vốn" : "—"}</span>}
        </td>
      );
    case "tt": {
      // Tuổi phiếu: đã gửi N ngày chưa phản hồi → nhắc gọi lại khách (≥ 7 ngày tô đỏ).
      const sentDays =
        r.status === "sent" && r.sent_at ? Math.floor((Date.now() - new Date(r.sent_at).getTime()) / 86_400_000) : null;
      return (
        <td title={sentDays != null && sentDays >= 0 ? `Đã gửi ${sentDays} ngày chưa có phản hồi` : undefined}>
          <ChipTT mau={r.bi_tra_lai ? "do" : MAU_TRANG_THAI[r.status] ?? "slate"}>{r.bi_tra_lai ? "Bị trả lại" : r.bi_tu_choi ? "Bị từ chối" : labelOf(statuses, r.status)}</ChipTT>
          {sentDays != null && sentDays > 0 ? (
            <span className={`lds-u${sentDays >= 7 ? " lds-do" : ""}`}>{sentDays} ngày</span>
          ) : null}
        </td>
      );
    }
    case "duyet":
      return <ODuyetGon duyet={r.duyet} />;
    case "han":
      return <td>{ngayVN(r.valid_until)}</td>;
    case "don":
      return (
        <td title={r.don_hang_ma ? `${r.don_hang_ma}: ${NHAN_DON[r.don_hang_trang_thai ?? ""] ?? r.don_hang_trang_thai ?? ""}` : undefined}>
          {r.don_hang_ma ? (
            onMoDon && r.don_hang_id ? (
              <button
                type="button"
                className="lds-lk"
                onClick={(e) => {
                  e.stopPropagation();
                  onMoDon(r.don_hang_id!);
                }}
              >
                {r.don_hang_ma}
              </button>
            ) : (
              r.don_hang_ma
            )
          ) : (
            <span className="lds-mu3">—</span>
          )}
        </td>
      );
    case "nguoi":
      return <OXuong title={r.salesperson_name ?? undefined}>{r.salesperson_name ?? <span className="lds-mu3">—</span>}</OXuong>;
    default:
      return <td />;
  }
}

// Ô "Người duyệt" một dòng. Chỉ báo giá ĐẶC THÙ phải qua duyệt — báo giá thường để gạch mờ (dòng nào
// cũng "Không cần duyệt" là nhiễu). Chờ duyệt: ai duyệt được; đã duyệt / từ chối: người quyết.
// Lúc quyết, ý kiến, danh sách người duyệt được nằm ở chú thích khi rê chuột.
function ODuyetGon({ duyet }: { duyet: QuotationRow["duyet"] }) {
  if (!duyet || duyet.trang_thai === "khong_can") {
    return <td className="lds-mu3" title={duyet ? "Không cần duyệt" : undefined}>—</td>;
  }
  const [dau, ...con] = duyet.nguoi;
  const luc =
    duyet.trang_thai === "cho"
      ? `Đang chờ từ ${fmtDate(duyet.luc)}`
      : duyet.trang_thai === "da_duyet"
        ? `Đã duyệt ${fmtDate(duyet.luc)}`
        : `Từ chối ${fmtDate(duyet.luc)}`;
  const chuThich = [
    luc,
    duyet.trang_thai === "cho" && duyet.nguoi.length > 1 ? `Ai trong số này duyệt cũng được:\n${duyet.nguoi.join("\n")}` : "",
    duyet.trang_thai !== "cho" ? duyet.y_kien ?? "" : "",
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <OXuong title={chuThich} className={duyet.trang_thai === "tu_choi" ? "lds-do" : duyet.trang_thai === "cho" ? "lds-vang" : undefined}>
      {duyet.trang_thai === "cho" ? "Chờ " : ""}
      {dau ?? "chưa có người duyệt"}
      {con.length > 0 ? <span className="lds-u">và {con.length} người</span> : null}
    </OXuong>
  );
}

// Badge trạng thái — mỗi trạng thái MỘT sắc tươi (bộ chip chung --tt-*, 07/10/2026) để liếc là phân
// biệt; trước đó Chờ duyệt = Đã duyệt và Từ chối = Hết hạn = Đã huỷ cùng màu.
const BADGE_TRANG_THAI: Record<string, string> = {
  draft: "tt-slate",
  pending_approval: "tt-vang",
  approved: "tt-xanh",
  sent: "tt-cyan",
  accepted: "tt-la",
  converted_to_order: "tt-tim",
  rejected: "tt-do",
  expired: "tt-cam",
  cancelled: "tt-xam",
};
function statusBadgeVariant(status: string): string {
  return BADGE_TRANG_THAI[status] ?? "tt-slate";
}
export function StatusPill({ status, statuses, biTra, tuChoi }: { status: string; statuses: EnumOption[]; biTra?: boolean; tuChoi?: boolean }) {
  // Bị trả lại: trạng thái vẫn là nháp, chỉ nhãn đổi cho tới khi trình lại.
  return (
    <span className={`badge ${biTra ? "tt-do" : statusBadgeVariant(status)}`}>
      <span className="d" />
      {biTra ? "Bị trả lại" : tuChoi ? "Bị từ chối" : labelOf(statuses, status)}
    </span>
  );
}

// --- Detail 2-cột in-page (port "ý hệt" prototype inan5 02-bao-gia.html) ------------------------------------------------

// Feed Hoạt động: action (audit backend) → [icon, lớp màu chấm, nhãn tiếng Việt].
// Nhãn chỉ tả VIỆC, KHÔNG ghim vai ("Giám đốc KD duyệt") — vai thật đi kèm tên người thao tác,
// backend ghi theo hồ sơ ("Ban giám đốc · Giám đốc · Nguyễn Văn Giám", xem actor_display.py).
const ACT_META: Record<string, [LucideIcon, string, string]> = {
  create_quote: [Plus, "rust", "Tạo báo giá"],
  update_quote: [Pencil, "steel", "Cập nhật báo giá"],
  change_order: [GitBranch, "rust", "Tạo phiên bản mới"],
  transition_pending_approval: [ArrowUpFromLine, "amber", "Gửi duyệt"],
  transition_draft: [Undo2, "ash", "Rút về nháp"],
  quote_exception_approved: [Check, "moss", "Duyệt báo giá"],
  quote_exception_rejected: [X, "signal", "Từ chối duyệt"],
  transition_sent: [Send, "steel", "Gửi khách"],
  transition_accepted: [Check, "moss", "Khách hàng đồng ý"],
  transition_rejected: [X, "signal", "Khách hàng từ chối"],
  transition_expired: [AlertCircle, "ash", "Hết hiệu lực"],
  transition_cancelled: [Ban, "ash", "Hủy báo giá"],
  transition_converted_to_order: [ArrowRight, "moss", "Lên đơn hàng"],
  quote_attach_add: [Paperclip, "steel", "Đính kèm tài liệu"],
  quote_attach_delete: [X, "ash", "Xóa tài liệu đính kèm"],
  quote_item_image_set: [ImagePlus, "steel", "Đặt ảnh minh họa bản in"],
  quote_item_image_clear: [X, "ash", "Gỡ ảnh minh họa bản in"],
};

/** Node bảng báo giá: 1 nhóm gộp (in ra khách 1 dòng) hoặc 1 dòng lẻ. */
type NodeBaoGia =
  | { kind: "don"; key: string; it: QuoteItemDetail }
  | { kind: "nhom"; key: string; ten: string; members: QuoteItemDetail[] };

/** Gom dòng cùng nhãn `nhom`, giữ vị trí dòng ĐẦU của mỗi nhóm. Không nhãn = đứng riêng. */
function gomDongTheoNhom(items: QuoteItemDetail[]): NodeBaoGia[] {
  const out: NodeBaoGia[] = [];
  const viTri = new Map<string, number>();
  for (const it of items) {
    const nh = (it.nhom ?? "").trim();
    if (!nh) {
      out.push({ kind: "don", key: `d${it.id}`, it });
      continue;
    }
    const k = nh.toLowerCase();
    const at = viTri.get(k);
    if (at === undefined) {
      viTri.set(k, out.length);
      out.push({ kind: "nhom", key: k, ten: nh, members: [it] });
    } else {
      (out[at] as { members: QuoteItemDetail[] }).members.push(it);
    }
  }
  return out;
}



/** Điều người xem cần biết ở đầu trang mà bộ duyệt theo luồng không nói: vì sao báo giá đặc thù, báo giá kẹt
 *  Chờ duyệt, ai từ chối. Nút Duyệt, Trả lại và đường đi nằm ở đầu trang và tab Quy trình. */
function ThongBaoBaoGia({ d, coLuot, coTheTaoBanMoi, busy, onTaoBanMoi, onRutVeNhap }: {
  d: QuotationDetail;
  /** Báo giá đã có lượt duyệt theo luồng: ai duyệt, lúc nào đã nằm ở tab Quy trình. */
  coLuot: boolean;
  coTheTaoBanMoi: boolean;
  busy: boolean;
  onTaoBanMoi: () => void;
  /** Có khi người này được sửa báo giá: đường ra cho báo giá kẹt Chờ duyệt. */
  onRutVeNhap?: () => void;
}) {
  const ten = (v: string | null | undefined) => (v ?? "").replace(/\s*\([^)]*\)$/, "");
  const quyet = d.exception_decided_by_name
    ? `${ten(d.exception_decided_by_name)}${d.exception_decided_at ? ` lúc ${fmtDateTimePhut(d.exception_decided_at)}` : ""}`
    : "";
  const lyDo = (
    <div className="duyet-khoi__chips">
      {d.exceptions.map((e) => <span key={e.key} className="duyet-chip duyet-chip--vang">{e.label}</span>)}
      {d.markup_pct != null && <span className="duyet-chip duyet-chip--xam">Lợi nhuận {d.markup_pct}%</span>}
      <span className="duyet-chip duyet-chip--xam">Tổng {numf(d.total)} đ</span>
    </div>
  );

  if (d.status === "draft" && d.exception_required) {
    return (
      <div className="duyet-khoi" role="region" aria-label="Báo giá đặc thù">
        <div className="duyet-khoi__dong">Báo giá đặc thù, phải gửi duyệt trước khi gửi khách.</div>
        {lyDo}
      </div>
    );
  }
  // Chờ duyệt mà không có lượt duyệt nào chạy (máy chủ mở đường "draft"): không ai duyệt được.
  if (d.status === "pending_approval" && d.allowed_transitions.includes("draft")) {
    return (
      <div className="duyet-khoi" role="region" aria-label="Duyệt báo giá">
        <div className="duyet-khoi__dong">Báo giá này không nằm trong lượt duyệt nào nên chưa ai duyệt được. Rút về nháp rồi gửi lại.</div>
        {onRutVeNhap && (
          <div className="duyet-khoi__nut">
            <Button variant="secondary" disabled={busy} onClick={onRutVeNhap}><Undo2 size={15} /> Rút về nháp</Button>
          </div>
        )}
      </div>
    );
  }
  if (d.status === "pending_approval" && d.exception_required && d.exceptions.length > 0) {
    return <div className="duyet-khoi" role="region" aria-label="Báo giá đặc thù">{lyDo}</div>;
  }
  if (d.status === "approved" && !coLuot) {
    return (
      <div className="duyet-khoi" role="region" aria-label="Duyệt báo giá">
        <div className="duyet-khoi__dong">
          {quyet ? `Duyệt bởi ${quyet}.` : "Đã duyệt."}{d.exception_note ? ` Ý kiến: “${d.exception_note}”` : ""}
        </div>
      </div>
    );
  }
  if (d.status === "rejected") {
    const giamDoc = d.exception_decision === "rejected";
    return (
      <div className="duyet-khoi" role="alert">
        <div className="duyet-khoi__dong">
          {giamDoc
            ? `${quyet ? `Từ chối bởi ${quyet}.` : "Bị từ chối."}${d.exception_note ? ` Lý do: “${d.exception_note}”` : ""}`
            : `Khách hàng từ chối${d.cancel_reason ? `: ${d.cancel_reason}` : ""}.`}
        </div>
        {coTheTaoBanMoi && (
          <div className="duyet-khoi__nut">
            <Button variant="primary" disabled={busy} onClick={onTaoBanMoi}><GitBranch size={15} /> Tạo phiên bản mới</Button>
          </div>
        )}
      </div>
    );
  }
  return null;
}


// Báo giá còn đang chạy mới cần đếm hạn; đã đồng ý, lên đơn, từ chối, huỷ, hết hiệu lực thì chỉ hiện ngày.
const TT_CON_CHAY = new Set(["draft", "pending_approval", "approved", "sent"]);

/** Đếm từ hôm nay (ngày ở Việt Nam) tới ngày hạn đang chọn. */
function NhanConHan({ han }: { han: string }) {
  const con = soNgay(homNayVN(), han.slice(0, 10));
  return (
    <span className={`validity-tag${con < 0 ? " validity-tag--qua" : ""}`}>
      {con > 0 ? `Còn ${con} ngày` : con === 0 ? "Hết hạn hôm nay" : "Đã hết hạn"}
    </span>
  );
}

export function QuotationDetailView({
  quotationId,
  tabDau,
  statuses,
  navigate,
  onClose,
  onChanged,
  eventTick = 0,
}: {
  quotationId: number;
  tabDau?: "qt";
  statuses: EnumOption[];
  navigate?: (id: string, params?: any) => void;
  onClose: () => void;
  onChanged: () => void;
  /** Tick nhóm bán hàng (SSE) — bên kia duyệt/từ chối/trình duyệt thì màn đang mở tự đổi (#12). */
  eventTick?: number;
}) {
  const { token } = useAuth();
  // Xuất PDF đối ngoại = ô THAO TÁC của Báo giá (05/10/2026) — khớp `quotations.py` /pdf.
  const canExport = useCan()("bao_gia", "update");
  // Tạo phiên bản mới (requote) + toàn bộ thao tác vòng đời THƯỜNG (gửi khách / từ chối / trình
  // duyệt) = ai SỬA được báo giá thì làm được (gộp vào `update` ở P8; quyền `requote` cũ đã bỏ).
  // Backend (`quotations.py` transition_quotation) cũng chỉ đòi `update`, KHÔNG đòi `manage_status`
  // — cột đó không có ô tick trên ma trận phân quyền nên chỉ 4 vai seed cứng có được, khiến nút
  // "Gửi khách" biến mất với mọi vai khác dù đã bật đủ quyền Kinh doanh (bug 26/08/2026).
  // State machine (`change_order`) vẫn chặn đúng trạng thái.
  const canRequote = useCan()("bao_gia", "update");
  const suaTM = useCan()("bao_gia_thuong_mai", "update");
  // Người chỉ giữ việc duyệt mở được báo giá mà không có ô Xem: nhật ký và phiếu tính giá không phải của họ.
  const xemIn = useCan()("bao_gia", "read");
  const xemTMai = useCan()("bao_gia_thuong_mai", "read");
  const xemPhieuGia = useCan()("tinh_gia_thanh", "read");
  // Lưu ý: layout 2 cột (main) không còn nút Hủy báo giá — quyền `cancel` vẫn chặn ở backend.
  // Lên đơn từ báo giá đã chốt → cần quyền TẠO ở module Đơn hàng bán (nút chỉ hiện khi có).
  const canCreateOrder = useCan()("don_hang_ban", "create");
  // Bản cài tắt kê (In Hà Phương): bỏ hai cột Kê + Giá bán sau kê, giá bán là giá cuối.
  const coKe = !useTat()("ke_gia");
  const [d, setD] = useState<QuotationDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [tabBg, setTabBg] = useState<"bg" | "qt">(tabDau ?? "bg");

  // Số đang gõ dở (nháp, chưa lưu) theo từng dòng — bảng tính lại ngay. `ck` = chiết khấu, `ln` = lợi nhuận
  // (kiểu "pct" = % hoặc "so" = số tiền), `gia` = giá bán gõ tay. Dòng thuộc nhóm (ruột + bìa) gõ chiết
  // khấu ở dải nhóm: nháp đặt cho mọi dòng của nhóm.
  const [nhap, setNhap] = useState<Record<number, NhapDong>>({});
  // Diễn giải quy cách đang sửa: id dòng đang mở ô + nội dung gõ dở (lưu khi rời ô).
  const [dgOpen, setDgOpen] = useState<number | null>(null);
  const [dgDraft, setDgDraft] = useState<string>("");
  // Ảnh minh họa in cho khách: id dòng đang tải ảnh lên (khóa nút, hiện "Đang tải…") + ô xem lớn.
  const [anhBusy, setAnhBusy] = useState<number | null>(null);
  const [anhXem, setAnhXem] = useState<{ url: string; ten: string } | null>(null);

  const [compareOn, setCompareOn] = useState(false);
  const [showPrint, setShowPrint] = useState(false);

  // Điều khoản chỉnh tại chỗ (nháp) — 1 khối text, mỗi dòng = 1 điều khoản.
  const [termsText, setTermsText] = useState(DEFAULT_TERMS);
  const [validUntilEdit, setValidUntilEdit] = useState<string>("");   // ngày hết hạn (editable)
  const [verNote, setVerNote] = useState("");

  // Feed Hoạt động — nhật ký tương tác THẬT (ai làm gì) đọc từ backend.
  // null = không được xem nhật ký: ẩn cả khối, đừng nói "Chưa có hoạt động".
  const [acts, setActs] = useState<QuotationActivity[] | null>([]);
  // Tạo phiên bản mới: BẮT BUỘC ghi chú → modal nhập lý do trước khi tạo.
  const [requoteOpen, setRequoteOpen] = useState(false);
  const [requoteNote, setRequoteNote] = useState("");
  // Khách chốt MỘT PHẦN: picker chọn dòng khách ưng trước khi ghi "Khách chốt". Mặc định tick hết
  // (case phổ biến = ưng cả) → 1 lần bấm là xong; bỏ tick dòng khách không lấy.
  const [acceptOpen, setAcceptOpen] = useState(false);
  const [acceptPicks, setAcceptPicks] = useState<Record<number, boolean>>({});

  // Lượt nạp về muộn không đè lượt mới hơn (rà cuối 19/10): sự kiện SSE tới dồn, hoặc vừa đổi phiên
  // bản, thì các lượt gọi về không theo thứ tự gửi. `canDatLai`: một lượt THƯỜNG (sau thao tác, đổi
  // phiên bản) đòi xoá ô gõ dở; lượt SSE mới hơn thắng nó vẫn phải làm việc đó thay.
  const luot = useRef(taoLuot()).current;
  const canDatLai = useRef(false);
  const reload = useCallback(
    // `giuNhap`: lượt nạp do sự kiện SSE — chỉ thay số của báo giá, KHÔNG xoá ô người dùng đang gõ dở
    // (số dòng, điều khoản, hạn hiệu lực). Sự kiện nhóm bán hàng tới cả khi người khác đụng báo giá khác.
    async (id: number, giuNhap = false) => {
      if (!token) return;
      const conMoi = luot.bat();
      if (!giuNhap) canDatLai.current = true;
      // Nhật ký Hoạt động tải SONG SONG với chi tiết, không đợi chi tiết xong mới gọi.
      if (!xemIn && !xemTMai) setActs(null);
      else api.quotations.activity(token, id)
        .then((r) => { if (conMoi()) setActs(r.items); })
        .catch((e) => { if (conMoi()) setActs(e instanceof ApiError && (e.status === 403 || e.status === 404) ? null : []); });
      try {
        const det = await api.quotations.get(token, id);
        if (!conMoi()) return;
        setD(det);
        if (!canDatLai.current) return;
        canDatLai.current = false;
        setNhap({});
        setTermsText(det.terms_text ?? DEFAULT_TERMS);
        setVerNote((det as any).change_reason ?? "");
        setValidUntilEdit(det.valid_until ?? "");
      } catch {
        if (conMoi()) setErr("Không tải được chi tiết báo giá.");
      }
    },
    [token, luot, xemIn, xemTMai],
  );

  useEffect(() => {
    reload(quotationId);
  }, [reload, quotationId]);
  // #12: trước đó chi tiết chỉ nạp khi đổi `quotationId` — người duyệt từ chối xong, màn bên này vẫn
  // "Chờ duyệt" kèm nút cũ tới khi về danh sách mở lại.
  useKhiTickDoi(eventTick, () => reload(quotationId, true));

  // Bộ duyệt theo luồng: nút Trả lại, Duyệt, Rút lại, chip và tab Quy trình.
  const duyet = useDuyetChungTu(token ?? "", "bao_gia", d?.id ?? null, {
    onThayDoi: () => { if (d) { void reload(d.id, true); onChanged(); } },
  });
  // "Gửi đi sẽ qua ai": chỉ hỏi khi còn trình duyệt được.
  const sapTrinh = !!d && d.status === "draft" && !!(d.exception_required || d.phai_duyet)
    && d.allowed_transitions.includes("pending_approval") && canRequote;
  const xemTruoc = useXemTruoc(token ?? "", "bao_gia", { id: d?.id, nhip: d?.total, bat: sapTrinh });

  if (!d) {
    return (
      <main className="rdx-quote bgv">
        <div className="panel">
          <EmptyState trangThai="dang-tai" inline nhanTai="Đang tải dữ liệu báo giá…" />
        </div>
      </main>
    );
  }

  const latestVer = Math.max(...d.versions.map((v) => v.version));
  const viewingLatest = d.version === latestVer;
  // Người chỉ giữ việc duyệt (không ô Sửa) thì bản nháp bị trả lại cũng chỉ xem.
  const editable = d.status === "draft" && viewingLatest && (canRequote || suaTM);
  const multi = d.items.length > 1;

  // ---- Tính toán sống (áp số đang gõ nếu có) -------------------------------
  // Giá bán = giá vốn + tiền chiết khấu + tiền lợi nhuận. Chiết khấu % tính trên GIÁ BÁN TRƯỚC KÊ
  // (chủ chốt 23/10/2026, đúng sổ DS BÁN RA cột T); lợi nhuận % tính trên (giá vốn + chiết khấu). Giá bán
  // lại gồm CK ⇒ giải kín vốn × (1 + m) ÷ (1 − p × (1 + m)). Khớp backend `calculate_pricing`.
  const anVon = d.items.some((it) => it.total_cost_snapshot == null);
  function calcItem(it: QuoteItemDetail) {
    const cost = it.total_cost_snapshot;
    const n = nhap[it.id];
    const lam = Math.round;
    // CK theo %: đang gõ %, hoặc dòng đã LƯU % (gõ tay giá / sửa markup thì CK chạy theo % đó).
    const pctLuu = it.discount_percent && it.discount_percent > 0 ? it.discount_percent / 100 : null;
    const ckPct = n?.ck?.k === "pct" ? Math.max(0, n.ck.v) / 100 : n && !n.ck ? pctLuu : null;
    const ckSo = n?.ck && n.ck.k !== "pct" ? lam(Math.max(0, n.ck.v)) : null;
    const ckLuu = ckPct == null && ckSo == null ? it.discount_amount : null;  // không gõ: tiền đã lưu
    const lnPct = n?.ln ? (n.ln.k === "pct" ? Math.max(0, n.ln.v) / 100 : null) : it.margin_percent / 100;
    const lnSo = n?.ln && n.ln.k !== "pct" ? Math.max(0, n.ln.v) : null;
    let selling: number;
    if (n?.gia != null) selling = n.gia;                                   // giá gõ tay: lợi nhuận là phần còn lại
    else if (anVon) selling = it.selling_price;
    else if (ckPct != null && !(it.gia_go_tay && !n?.ln)) {
      // CK theo %: giải kín; mẫu số ≤ 0 thì giữ giá đang có (máy chủ sẽ báo lỗi lúc lưu)
      const mau = lnSo != null ? 1 - ckPct : 1 - ckPct * (1 + (lnPct ?? 0));
      const tu = lnSo != null ? cost + lnSo : cost * (1 + (lnPct ?? 0));
      selling = mau > 0 ? lam(tu / mau) : it.selling_price;
    } else if (ckPct == null && (n?.ln || (ckSo != null && !it.gia_go_tay))) {
      const g = cost + (ckSo ?? ckLuu ?? 0);
      selling = g + lam(lnSo ?? g * (lnPct ?? 0));                         // CK số tiền: lợi nhuận trên (vốn + CK)
    } else selling = it.selling_price;                                     // số đã lưu (dòng gõ tay giữ giá)
    const ck = ckPct != null ? lam(selling * ckPct) : (ckSo ?? ckLuu ?? 0);
    const goc = cost + ck;
    const ln = selling - goc;
    // Kê giá (20/10/2026) cộng SAU giá bán: % tính trên giá bán; không gõ thì giữ số tiền đã lưu.
    const ke = n?.ke
      ? lam(n.ke.k === "pct" ? (selling * Math.max(0, n.ke.v)) / 100 : Math.max(0, n.ke.v))
      : (it.ke_gia ?? 0);
    const sauKe = selling + ke;
    const vat = (sauKe * (it.vat_percent || 0)) / 100;
    return {
      m: goc > 0 ? (ln / goc) * 100 : 0, cost, ck, disc: ck, goc, ln, selling, ke, sauKe, net: sauKe, vat,
      final: sauKe + vat, profit: ln, qty: it.quantity, vatPct: it.vat_percent || 0,
    };
  }
  // #10 cộng số đã làm tròn từng dòng; #13 khách chốt một phần thì chỉ cộng dòng khách lấy.
  const daChot = d.status === "accepted" || d.status === "converted_to_order";
  const dongCong = dongDuocCong(d.items, daChot);
  const tong = congTongBaoGia(dongCong.map(calcItem));
  const costT = tong.cost, netT = tong.selling, vatT = tong.vat, keT = tong.ke, sauKeT = tong.sauKe;
  const grandT = tong.grand, discountT = tong.ck, profitT = tong.profit;
  const pctf = (v: number) => (Math.round(v * 10) / 10).toLocaleString("vi-VN");
  const singleVat = d.items[0]?.vat_percent ?? 10;
  // Markup hiển thị = tổng lợi nhuận / (giá vốn + chiết khấu) — cùng gốc với ô Markup từng dòng.
  const markupPctDisp = costT + discountT > 0 ? Math.round((profitT / (costT + discountT)) * 100) : 0;

  // Tên tóm tắt: dòng đầu thuộc nhóm thì lấy TÊN NHÓM (khách mua "quyển sách", không mua "ruột").
  const productSummary = d.items[0]?.nhom?.trim() || d.items[0]?.product_name || "—";

  // ---- Persist margin/VAT --------------------------------------------------
  // Patch theo dòng: bỏ trống field nào thì GIỮ giá trị hiện tại của dòng đó (dùng ?? để 0 vẫn áp).
  // Header lấy từ edit-state (không clobber ghi chú/điều khoản đang sửa chưa lưu).
  async function persistItems(
    items: { id: number; margin_percent?: number; manual_selling_price?: number | null; vat_percent?: number; discount_amount?: number; discount_percent?: number; profit_amount?: number; rounding?: string; note?: string | null; dien_giai?: string | null; ke_gia?: number; ke_percent?: number }[],
  ) {
    if (!token || !d) return;
    setBusy(true);
    setErr(null);
    try {
      // Khách / điểm giao / người nhận / ghi chú nội bộ KẾ THỪA từ phiếu tính giá — không gửi.
      await api.quotations.update(token, d.id, {
        valid_until: validUntilEdit || null,
        terms_text: termsText,
        items: d.items.map((it) => {
          const patch = items.find((x) => x.id === it.id);
          return {
            id: it.id,
            margin_percent: patch?.margin_percent ?? it.margin_percent,
            // Giá gõ tay: dòng đang gõ thì gửi số mới; sửa Markup (patch có % hoặc số tiền, không kèm
            // giá) là về theo markup; dòng KHÔNG đụng tới mà đang gõ tay thì giữ nguyên giá đã gõ (để
            // đổi VAT/chiết khấu không làm rơi giá gõ tay của nó).
            manual_selling_price:
              patch?.manual_selling_price !== undefined
                ? patch.manual_selling_price
                : patch?.margin_percent !== undefined || patch?.profit_amount !== undefined
                  ? undefined
                  : it.gia_go_tay
                    ? it.selling_price
                    : undefined,
            // Chiết khấu gõ theo % thì gửi % (tiền = 0 để % thắng); gõ số tiền thì gửi tiền. Không đụng tới
            // thì gửi lại đúng cách đã lưu: dòng lưu % gửi % — gửi tiền cũ là % thành số tiền cứng.
            ...(patch?.discount_percent !== undefined
              ? { discount_amount: 0, discount_percent: patch.discount_percent }
              : patch?.discount_amount !== undefined
                ? { discount_amount: patch.discount_amount, discount_percent: 0 }
                : it.discount_percent && it.discount_percent > 0
                  ? { discount_amount: 0, discount_percent: it.discount_percent }
                  : { discount_amount: it.discount_amount, discount_percent: 0 }),
            profit_amount: patch?.profit_amount,
            vat_percent: patch?.vat_percent ?? it.vat_percent,
            rounding: patch?.rounding ?? "no_rounding",
            note: patch?.note !== undefined ? patch.note : it.note,
            // Payload dump đủ field ở BE → phải echo giá trị cũ, không gửi = XOÁ diễn giải.
            dien_giai: patch?.dien_giai !== undefined ? patch.dien_giai : it.dien_giai,
            // Kê: không gửi = máy chủ GIỮ số tiền kê đang có (sửa markup không làm mất kê).
            ke_gia: patch?.ke_gia,
            ke_percent: patch?.ke_percent,
          };
        }),
      });
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Không lưu được giá bán.");
    } finally {
      setBusy(false);
    }
  }
  /** Chia số tiền gõ cho CẢ NHÓM (ruột + bìa) về từng dòng theo tỷ lệ `trong` — dòng cuối nhận phần dư
   *  để tổng đúng từng đồng. */
  function chiaTheoTyLe(dong: QuoteItemDetail[], tong: number, trong: (it: QuoteItemDetail) => number): number[] {
    const tat = dong.reduce((s, it) => s + trong(it), 0);
    let con = Math.round(tong);
    return dong.map((it, i) => {
      const phan = i === dong.length - 1 ? con : Math.min(con, Math.round(tat > 0 ? (tong * trong(it)) / tat : tong / dong.length));
      con -= phan;
      return phan;
    });
  }
  /** Chốt chiết khấu của MỘT sản phẩm khách thấy (dòng riêng hoặc cả nhóm): % áp cho từng dòng trên giá
   *  vốn của nó; số tiền chia cho các dòng theo giá vốn. */
  function commitChietKhau(dong: QuoteItemDetail[], kieu: Kieu, v: number) {
    if (!editable || !d) return;
    if (kieu === "pct") {
      const p = Math.max(0, Math.min(100, v));
      persistItems(dong.map((it) => ({ id: it.id, discount_percent: p })));
    } else {
      const phan = chiaTheoTyLe(dong, Math.max(0, v), (it) => calcItem(it).selling);
      persistItems(dong.map((it, i) => ({ id: it.id, discount_amount: phan[i] })));
    }
  }
  /** Chốt KÊ của MỘT sản phẩm khách thấy (dòng riêng hoặc cả nhóm): % áp cho từng dòng trên giá bán của
   *  nó; số tiền chia cho các dòng theo giá bán, dòng cuối nhận phần dư. */
  function commitKe(dong: QuoteItemDetail[], kieu: Kieu, v: number) {
    if (!editable || !d) return;
    if (kieu === "pct") {
      const p = Math.max(0, Math.min(1000, v));
      persistItems(dong.map((it) => ({ id: it.id, ke_percent: p })));
    } else {
      const phan = chiaTheoTyLe(dong, Math.max(0, v), (it) => calcItem(it).selling);
      persistItems(dong.map((it, i) => ({ id: it.id, ke_gia: phan[i] })));
    }
  }
  /** Chốt lợi nhuận (Markup) của một dòng: % trên (vốn + chiết khấu) hoặc số tiền. Sửa Markup bỏ giá gõ tay. */
  function commitLoiNhuan(it: QuoteItemDetail, kieu: Kieu, v: number) {
    if (!editable || !d) return;
    persistItems([kieu === "pct"
      ? { id: it.id, margin_percent: Math.max(0, Math.min(1000, v)) }
      : { id: it.id, margin_percent: it.margin_percent, profit_amount: Math.max(0, Math.round(v)) }]);
  }
  /** Giá bán GÕ TAY — làm gốc; chiết khấu theo % đã lưu (hoặc giữ số tiền), lợi nhuận là phần còn lại. */
  function commitGia(it: QuoteItemDetail, val: number) {
    if (!editable || !d) return;
    persistItems([{ id: it.id, manual_selling_price: Math.max(0, val) }]);
  }
  /** Bỏ giá gõ tay của dòng, về tính theo markup (làm tròn markup đang suy ra từ giá gõ tay). */
  function veTheoMarkup(it: QuoteItemDetail) {
    if (!editable) return;
    const c = calcItem(it);
    setNhap((p) => { const n = { ...p }; delete n[it.id]; return n; });
    persistItems([{ id: it.id, margin_percent: Math.max(0, Math.round(c.m)) }]);
  }
  /** Đặt ảnh minh họa (in ở cột "Hình ảnh minh họa" bản gửi khách) cho CỤM chứa dòng này.
   *  Backend ghi cho mọi dòng cùng tên — sản phẩm cùng tên chỉ cần upload MỘT lần. */
  async function datAnhMinhHoa(itemId: number, file: File) {
    if (!token || !d) return;
    setAnhBusy(itemId);
    setErr(null);
    try {
      await api.quotations.uploadItemImage(token, d.id, itemId, file);
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Không tải được ảnh minh họa.");
    } finally {
      setAnhBusy(null);
    }
  }
  async function xoaAnhMinhHoa(itemId: number) {
    if (!token || !d) return;
    setAnhBusy(itemId);
    setErr(null);
    try {
      await api.quotations.deleteItemImage(token, d.id, itemId);
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Không xóa được ảnh minh họa.");
    } finally {
      setAnhBusy(null);
    }
  }

  /** Ô ảnh minh họa của MỘT cụm in. Đặt ở dải nhóm (cụm ruột+bìa) hoặc ở dòng đứng riêng — đúng
   *  một chỗ cho mỗi dòng sẽ in ra khách, vì cả cụm chỉ có MỘT ảnh. */
  function oAnhCum(it: QuoteItemDetail, ten: string) {
    const url = assetUrl(it.anh_minh_hoa);
    const dangTai = anhBusy === it.id;
    return (
      <div className="qanh">
        {url ? (
          <>
            <button
              type="button"
              className="qanh__thumb"
              onClick={() => setAnhXem({ url, ten })}
              title="Xem ảnh lớn"
            >
              <img src={anhNho(it.anh_minh_hoa) ?? url} alt={`Ảnh minh họa ${ten}`} />
            </button>
            {canRequote && (
              <button
                type="button"
                className="qanh__go"
                disabled={dangTai}
                onClick={() => xoaAnhMinhHoa(it.id)}
              >
                {dangTai ? "Đang xóa…" : "Xóa ảnh"}
              </button>
            )}
          </>
        ) : canRequote ? (
          <label className={`qanh__them${dangTai ? " is-busy" : ""}`}>
            <ImagePlus size={13} />
            {dangTai ? "Đang tải…" : "Thêm ảnh minh họa"}
            <input
              type="file"
              accept="image/*"
              disabled={dangTai}
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";     // chọn lại đúng file vừa lỗi vẫn kích hoạt onChange
                if (f) datAnhMinhHoa(it.id, f);
              }}
            />
          </label>
        ) : null}
      </div>
    );
  }

  /** Lưu diễn giải quy cách của 1 dòng (rời ô mới lưu). Không đổi thì bỏ qua — khỏi ghi nhật ký thừa. */
  function commitDienGiai(itemId: number) {
    setDgOpen(null);
    if (!editable || !d) return;
    const cur = d.items.find((it) => it.id === itemId)?.dien_giai ?? "";
    const next = dgDraft.trim();
    if (next === cur.trim()) return;
    persistItems([{ id: itemId, dien_giai: next || null }]);
  }
  // VAT áp CHUNG mọi dòng, kể cả báo giá nhiều dòng (VN chuẩn 0/5/8/10%).
  function commitVat(val: number) {
    if (!editable || !d) return;
    const v = Math.max(0, Math.min(100, val));
    persistItems(d.items.map((it) => ({ id: it.id, vat_percent: v })));
  }
  /** Nháp của một ô (đang gõ) cho mọi dòng `ids`; `v == null` = bỏ nháp. */
  function datNhap(ids: number[], khoa: "ck" | "ln" | "gia" | "ke", v: { k: Kieu; v: number } | number | null) {
    setNhap((p) => {
      const n = { ...p };
      ids.forEach((id) => {
        const cu = { ...(n[id] ?? {}) } as NhapDong;
        if (v == null) delete cu[khoa]; else (cu as Record<string, unknown>)[khoa] = v;
        if (Object.keys(cu).length) n[id] = cu; else delete n[id];
      });
      return n;
    });
  }
  /** Ô số CHỈ XEM của Chiết khấu / Markup / Kê: % ở trên, số tiền nhỏ ở dưới, không xuống dòng
   *  (21/10/2026 — viết liền "200.000 đ (5,1 %)" trong cột hẹp bị gãy giữa số). */
  const haiTang = (pct: number, tien: number) => (
    <span className="so2"><span>{pctf(pct)} %</span><span className="so2__phu">{numf(tien)}</span></span>
  );
  /** Ô CHIẾT KHẤU của MỘT sản phẩm khách thấy (dòng đứng riêng hoặc cả nhóm): hai tab "%" và "Số". */
  function oChietKhau(dong: QuoteItemDetail[], ten: string) {
    const ban = dong.reduce((s, it) => s + calcItem(it).selling, 0);     // % trên giá bán trước kê
    const ck = dong.reduce((s, it) => s + calcItem(it).ck, 0);
    const pct = ban > 0 ? (ck / ban) * 100 : 0;
    const ids = dong.map((it) => it.id);
    if (!editable) return ck > 0 ? haiTang(pct, ck) : "—";
    return (
      <OHaiTab
        pct={Math.round(pct * 10) / 10}
        so={ck}
        disabled={busy}
        ariaLabel={`Chiết khấu ${ten}`}
        titlePct="Chiết khấu (%) trên giá bán trước kê — nằm trong giá bán, chi lại cho khách khi hóa đơn thu đủ"
        titleSo="Tiền chiết khấu — nằm trong giá bán, chi lại cho khách khi hóa đơn thu đủ"
        onNhap={(k, v) => datNhap(ids, "ck", { k, v: k === "pct" ? Math.min(100, Math.max(0, v)) : v })}
        onHuy={() => datNhap(ids, "ck", null)}
        onChot={(k, v) => commitChietKhau(dong, k, v)}
      />
    );
  }
  /** Ô KÊ GIÁ của MỘT sản phẩm khách thấy: hai tab "%" (trên giá bán) và "Số". */
  function oKe(dong: QuoteItemDetail[], ten: string) {
    const ban = dong.reduce((s, it) => s + calcItem(it).selling, 0);
    const ke = dong.reduce((s, it) => s + calcItem(it).ke, 0);
    const pct = ban > 0 ? (ke / ban) * 100 : 0;
    const ids = dong.map((it) => it.id);
    if (!editable) return ke > 0 ? haiTang(pct, ke) : "—";
    return (
      <OHaiTab
        pct={Math.round(pct * 10) / 10}
        so={ke}
        disabled={busy}
        ariaLabel={`Kê ${ten}`}
        titlePct="Kê (%) trên giá bán — cộng thêm vào giá khách trả, chi lại cho người bên khách (đã trừ thuế TNDN) khi hóa đơn thu đủ"
        titleSo="Tiền kê — cộng thêm vào giá khách trả, chi lại cho người bên khách (đã trừ thuế TNDN) khi hóa đơn thu đủ"
        onNhap={(k, v) => datNhap(ids, "ke", { k, v: k === "pct" ? Math.min(1000, Math.max(0, v)) : v })}
        onHuy={() => datNhap(ids, "ke", null)}
        onChot={(k, v) => commitKe(dong, k, v)}
      />
    );
  }


  async function saveTerms() {
    if (!token || !d) return;
    setBusy(true);
    setErr(null);
    try {
      await api.quotations.update(token, d.id, {
        valid_until: validUntilEdit || null,
        terms_text: termsText,
        items: null,
      });
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Lưu nháp thất bại.");
    } finally {
      setBusy(false);
    }
  }

  async function doTransition(to: string) {
    if (!token || !d) return;
    setBusy(true);
    setErr(null);
    try {
      await api.quotations.transition(token, d.id, { to_status: to, cancel_reason: null });
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Thao tác không thành công.");
    } finally {
      setBusy(false);
    }
  }

  // Khách chốt: mở picker chọn dòng khách ưng (mặc định tick hết). 1 dòng thì khỏi hỏi — chốt luôn.
  function openAcceptPicker() {
    if (!d) return;
    if (d.items.length <= 1) { void doAccept(d.items.map((it) => it.id)); return; }
    setAcceptPicks(Object.fromEntries(d.items.map((it) => [it.id, true])));
    setErr(null);
    setAcceptOpen(true);
  }

  // Ghi "Khách chốt" kèm danh sách dòng khách ƯNG (khách chốt một phần). Đơn hàng sau chỉ kéo dòng này.
  async function doAccept(ids: number[]) {
    if (!token || !d) return;
    if (ids.length === 0) { setErr("Chọn ít nhất 1 sản phẩm khách chốt."); return; }
    setBusy(true);
    setErr(null);
    try {
      await api.quotations.transition(token, d.id, { to_status: "accepted", accepted_item_ids: ids });
      setAcceptOpen(false);
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Thao tác không thành công.");
    } finally {
      setBusy(false);
    }
  }

  // Khách đã chốt (accepted) → lên đơn hàng bán từ CHÍNH báo giá này (BE kéo dòng/giá/cọc; guard
  // 1 báo giá → 1 đơn). Xong điều hướng sang màn Đơn hàng bán, mở luôn đơn vừa tạo.
  /** Phiếu tính giá đã đổi SL / giá vốn / sản phẩm: nháp thì cập nhật tại chỗ, đã gửi thì máy chủ
   * tạo phiên bản mới — cả hai giữ markup, giá gõ tay, chiết khấu, diễn giải từng dòng. */
  async function capNhatTheoPhieu() {
    if (!token || !d?.phieu_tinh_gia_id) return;
    setBusy(true);
    setErr(null);
    try {
      await api.quotations.resyncFromPhieu(token, d.phieu_tinh_gia_id);
      await reload(d.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Không cập nhật được theo phiếu tính giá.");
    } finally {
      setBusy(false);
    }
  }

  async function createOrderFromQuote() {
    if (!token || !d) return;
    setBusy(true);
    setErr(null);
    try {
      const order = await api.orders.create(token, { quotation_id: d.id });
      navigate?.("don-hang-ban", { openOrderId: order.id });
    } catch (e) {
      // BE trả 409 khi báo giá đã có đơn (message rõ) → hiện nguyên văn.
      setErr(e instanceof ApiError ? e.message : "Không tạo được đơn hàng từ báo giá này.");
    } finally {
      setBusy(false);
    }
  }

  function openRequote() {
    setRequoteNote("");
    setErr(null);
    setRequoteOpen(true);
  }
  async function doRequote() {
    if (!token || !d) return;
    const note = requoteNote.trim();
    if (!note) { setErr("Nhập lý do/ghi chú cho phiên bản mới — bắt buộc."); return; }
    setBusy(true);
    setErr(null);
    try {
      const nv = await api.quotations.requote(token, d.id, note);
      setRequoteOpen(false);
      setRequoteNote("");
      setD(null);
      await reload(nv.id);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Tạo phiên bản mới không thành công.");
    } finally {
      setBusy(false);
    }
  }



  const marginPctDisp = markupPctDisp;
  const meterW = Math.max(0, Math.min(100, marginPctDisp));

  // Khách chốt một phần: chỉ đánh dấu "khách không lấy" khi báo giá ĐÃ chốt VÀ có ít nhất 1 dòng được
  // ưng (phân biệt với báo giá cũ chốt-toàn-phần: accepted toàn false → coi như lấy hết, không gạch).
  const quoteClosed = d.status === "accepted" || d.status === "converted_to_order";
  const acceptedDecided = d.items.some((it) => it.accepted);
  // Cây hiển thị của bảng: dòng cùng nhãn `nhom` kéo về cạnh nhau dưới 1 dải, tại vị trí dòng đầu.
  // KHÔNG bọc useMemo: chỗ này nằm sau một `return` sớm của component → thêm hook ở đây là đổi
  // thứ tự hook giữa các lần render (React văng). Danh sách vài dòng, tính thẳng rẻ hơn nhiều.
  const nhomTrongBaoGia = gomDongTheoNhom(d.items);
  // Nhóm gộp có các dòng lệch SL → bản in TÁCH chúng ra, phải nhắc người soạn biết trước.
  const nhomLech = nhomLechSoLuong(d.items, (it) => ({
    nhom: it.nhom, ten: it.product_name, soLuong: it.quantity, donViTinh: it.unit,
    thanhTien: 0, tienVat: 0, vatPct: it.vat_percent,
  }));

  return (
    <main className="rdx-quote bgv">
      {/* ---------- Header ---------- */}
      <div className="dhead">
        <div>
          <button type="button" className="back" onClick={onClose}><ChevronLeft size={15} /> Danh sách</button>
          <div className="titleline">
            <h1>{d.code}</h1>
            <span className="ver">v{d.version}</span>
            {d.status === "pending_approval" && duyet.chip
              ? <ChipDuyet duyet={duyet} />
              : <StatusPill status={d.status} statuses={statuses} biTra={d.bi_tra_lai} tuChoi={d.bi_tu_choi} />}
          </div>
          {/* Khách đã có ở dải ngay dưới — dòng phụ chỉ còn tên hàng + NV phụ trách. */}
          <div className="subline">
            <span>{productSummary}</span>
            {d.salesperson_name ? <span className="tag">NV phụ trách {d.salesperson_name}</span> : null}
          </div>
        </div>
        <div className="acts">
          {/* Tin lượt duyệt về trước lượt nạp báo giá: còn Nháp thì chưa vẽ, kẻo "Rút lại" đứng cạnh "Gửi duyệt". */}
          {duyet.coNut && viewingLatest && d.status !== "draft" && <NutDuyetChungTu duyet={duyet} />}
          {/* Bản Sao Việt Nhật: chỉ báo giá đã qua bước duyệt mới in được (máy chủ cũng chặn /pdf). */}
          {d.duoc_in !== false && (
            <Button variant="secondary" onClick={() => setShowPrint(true)}><Printer size={15} /> Xem bản in</Button>
          )}
          {/* Gating quyền: từ chối/trình duyệt/gửi là thao tác THƯỜNG, backend chỉ đòi `update`
              (quotations.py transition_quotation) — dùng `canRequote` (= can_update) cho khớp,
              KHÔNG dùng `manage_status` (cột đó không có ô tick nào trên ma trận phân quyền nên
              không vai nào ngoài 4 vai seed cứng bật được, khiến nút biến mất — bug 26/08/2026).
              Khách chốt cũng vậy: trước 05/10/2026 nút này gác bằng cờ `approve` — cột không có ô
              nào trên ma trận Báo giá, nên chỉ vai Giám đốc seed cứng thấy nút dù máy chủ chỉ đòi
              `update`. Bài học 26/08 lặp lại; giờ cả hai nút cùng một cờ. */}
          {viewingLatest && d.status === "sent" && canRequote && (
            <>
              <Button variant="secondary" disabled={busy} onClick={() => doTransition("rejected")}><X size={15} /> Khách từ chối</Button>
              <Button variant="primary" disabled={busy || !d.allowed_transitions.includes("accepted")} onClick={openAcceptPicker}><Check size={15} /> Khách chốt</Button>
            </>
          )}
          {/* Nháp: báo giá mà Quy trình duyệt bắt duyệt thì gửi duyệt trước (→ Chờ duyệt), ai duyệt do
              luồng quyết; còn lại gửi khách thẳng. Backend chặn cứng 2 đường (redesign-bao-gia §3). */}
          {canRequote && viewingLatest && d.status === "draft" && (d.exception_required || d.phai_duyet) &&
            d.allowed_transitions.includes("pending_approval") && (
            <Button
              variant="accent"
              disabled={busy || !d.customer_id}
              title={!d.customer_id ? "Vui lòng chọn khách hàng trước" : (d.exception_required ? "Báo giá đặc thù — gửi duyệt trước khi gửi khách" : "Gửi duyệt — duyệt xong mới in và gửi khách")}
              onClick={() => doTransition("pending_approval")}
            ><ArrowUpFromLine size={15} /> Gửi duyệt</Button>
          )}
          {/* Gửi khách (người lập tự gửi): từ Nháp khi không phải duyệt, hoặc khi đã duyệt (approved). */}
          {canRequote && viewingLatest && d.allowed_transitions.includes("sent") &&
            ((d.status === "draft" && !d.exception_required && !d.phai_duyet) || d.status === "approved") && (
            <Button
              variant="accent"
              disabled={busy || !d.customer_id}
              title={!d.customer_id ? "Vui lòng chọn khách hàng trước" : (d.status === "approved" ? "Đã duyệt — gửi báo giá cho khách" : undefined)}
              onClick={() => doTransition("sent")}
            ><Send size={15} /> Gửi khách</Button>
          )}
          {/* Báo giá ĐÃ có đơn (1 báo giá → 1 đơn) → liên kết sang đơn, KHÔNG cho tạo nữa. */}
          {d.order_id != null && (
            <Button variant="secondary" onClick={() => navigate?.("don-hang-ban", { openOrderId: d.order_id })}>
              <ArrowRight size={15} /> Xem đơn hàng{d.order_no ? ` ${d.order_no}` : ""}
            </Button>
          )}
          {/* Khách đã chốt & CHƯA có đơn → lên đơn hàng bán từ báo giá này. */}
          {canCreateOrder && d.status === "accepted" && d.order_id == null && (
            <Button variant="primary" disabled={busy} onClick={createOrderFromQuote}><ArrowRight size={15} /> Tạo đơn hàng</Button>
          )}
        </div>
      </div>

      {err && (
        <div className="banner banner--error" role="alert" style={{ marginBottom: "14px" }}>{err}</div>
      )}
      {/* Phiếu tính giá nguồn đã đổi số so với bản đang xem. Nháp tự theo khi lưu phiếu, nên băng
          này chủ yếu hiện ở báo giá đã gửi (khách đang cầm số cũ) và nháp lập trước 05/10/2026. */}
      {d.phieu_doi && viewingLatest && (
        <div className="banner banner--warn" role="status" style={{ marginBottom: "14px", alignItems: "center" }}>
          <span>
            Phiếu tính giá {d.phieu_tinh_gia_ma ?? ""} đã đổi số lượng hoặc giá vốn so với báo giá này.
            {d.status === "draft" ? "" : " Khách đang cầm bản cũ — cập nhật sẽ tạo phiên bản mới, bản cũ giữ nguyên trong lịch sử."}
          </span>
          {canRequote && (
            <Button variant="secondary" disabled={busy} onClick={capNhatTheoPhieu}>
              <RefreshCw size={14} /> {d.status === "draft" ? "Cập nhật theo phiếu" : "Tạo phiên bản mới theo phiếu"}
            </Button>
          )}
        </div>
      )}
      <div style={{ margin: "12px 0" }}>
        <StatusTabs
          tabs={[{ key: "bg", label: "Báo giá" }, { key: "qt", label: "Quy trình" }]}
          active={tabBg}
          onChange={(k) => setTabBg(k as "bg" | "qt")}
        />
      </div>
      {/* Khoảng cách giữa các dải duyệt; dải nào không hiện thì không chiếm chỗ. */}
      <div className="bg-dai-duyet">
        <DaiTraLai duong={duyet.duong} />
        <DaiDaSua duong={duyet.duong} />
        {tabBg === "bg" && sapTrinh && viewingLatest && <DaiGuiDuyet xemTruoc={xemTruoc} />}
      </div>
      {tabBg === "qt" && <TabQuyTrinh {...duyet.tab} />}
      {tabBg === "bg" && (<>
      <ThongBaoBaoGia
        d={d}
        coLuot={!!duyet.duong?.rounds.length}
        coTheTaoBanMoi={canRequote && viewingLatest && d.allowed_transitions.includes("change_order")}
        busy={busy}
        onRutVeNhap={canRequote && viewingLatest ? () => doTransition("draft") : undefined}
        onTaoBanMoi={openRequote}
      />

      <DaiKhachHang
        giaTri={{
          customer_id: d.customer_id,
          customer_name: d.customer?.name ?? null,
          delivery_address: d.delivery_address,
          contact_name_snapshot: d.contact_name_snapshot,
          contact_phone_snapshot: d.contact_phone_snapshot,
          contact_title_snapshot: d.contact_title_snapshot,
          contact_email_snapshot: d.contact_email_snapshot,
        }}
        ghiChu={d.internal_note}
        phuKhach={d.customer?.tax_code ? `MST ${d.customer.tax_code}` : null}
        chan={
          <>
            <Lock size={13} aria-hidden="true" />
            <span>Lấy từ phiếu tính giá</span>
            {d.phieu_tinh_gia_id && !xemPhieuGia ? (
              <span>{d.phieu_tinh_gia_ma ?? `#${d.phieu_tinh_gia_id}`}</span>
            ) : d.phieu_tinh_gia_id ? (
              <button
                type="button"
                className="dkh__chip"
                onClick={() => navigate?.("tinh-gia", { focusPhieuId: d.phieu_tinh_gia_id ?? undefined })}
                title="Mở phiếu tính giá nguồn"
              >
                <CornerDownLeft size={13} /> {d.phieu_tinh_gia_ma ?? `#${d.phieu_tinh_gia_id}`}
              </button>
            ) : null}
            <span className="dkh__sp" />
            {d.customer?.credit_status_display ? (
              <span className="dkh__tag">Tín dụng: {d.customer.credit_status_display}</span>
            ) : null}
            {/* Link "Sửa ở phiếu tính giá" đã gỡ (05/10/2026) — chip mã phiếu bên trái mở cùng chỗ. */}
          </>
        }
      />

      <div className="g2">
          {/* Báo giá nhiều dòng — giá vốn khóa, markup + chiết khấu chỉnh tại chỗ. Trải HẾT bề ngang
              hai cột (21/10/2026): 8 cột cần ~900px, nhét vào cột trái ~650px là luôn phải cuộn ngang,
              mất cột Sản phẩm hoặc Giá bán sau kê. */}
          <div className="panel bg-dong-panel">
            <div className="panel__hd">
              <h3><Table size={16} /> {multi ? "Báo giá nhiều dòng" : anVon ? "Sản phẩm" : "Giá vốn"}</h3>
              {/* Đếm DÒNG, không phải phiếu — 1 phiếu tính giá đẻ nhiều dòng là chuyện thường. */}
              <span className="tag">{multi ? `${d.items.length} dòng` : "Khóa từ PTG"}</span>
            </div>
            {/* Bản in gộp các phần cùng SL thành một cụm, rồi xếp các cụm cùng tên thành nhiều
                MỨC trong một dòng (`utils/gop-nhom`). Lệch SL thường là khai nhầm (bìa 1.000 /
                ruột 500) → nêu THẲNG phần nào bao nhiêu + sẽ in ra mấy mức. */}
            {nhomLech.length > 0 && (
              <div className="hint hint--warn hint--lechnhom" role="status">
                <TriangleAlert size={15} />
                <div className="lechnhom">
                  {nhomLech.map((n) => (
                    <div key={n.ten} className="lechnhom__item">
                      <div className="lechnhom__ten">«{n.ten}» — các phần lệch số lượng:</div>
                      <ul className="lechnhom__ds">
                        {n.phan.map((p, i) => (
                          <li key={i}>
                            {p.ten}: <b>{p.soLuong.toLocaleString("vi-VN")}</b>
                            {p.donViTinh ? ` ${p.donViTinh}` : ""}
                          </li>
                        ))}
                      </ul>
                      <div className="lechnhom__ket">
                        Chỉ các phần cùng số lượng mới gộp chung, nên bản gửi khách sẽ in nhãn này
                        thành <b>1</b> dòng với <b>{n.soDongSeIn}</b> mức số lượng. Kiểm lại trước
                        khi gửi.
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {/* `bg-dong`: thẻ điện thoại (components/luoiThe.ts) nhận diện bảng dòng hàng của báo giá. */}
            {/* Khung cuộn ngang dự phòng: có chiết khấu thì bảng 7 cột, màn hẹp vẫn xem đủ cột cuối. */}
            <div className="bg-dong-cuon">
            <table className="bg-dong">
              <thead>
                <tr>
                  {/* Giá bán = giá vốn + chiết khấu + lợi nhuận: các cột đi đúng thứ tự công thức. */}
                  <th>Sản phẩm</th><th className="num">SL</th>{!anVon && <th className="num">Giá vốn</th>}
                  <th className="num">Chiết khấu</th>
                  {!anVon && <th className="num">Lợi nhuận</th>}
                  {/* Đơn giá = giá bán ÷ SL (08/11/2026). Gõ được, quy về giá bán gõ tay. */}
                  <th className="num">Đơn giá</th>
                  <th className="num">Giá bán</th>
                  {coKe && <th className="num">Kê</th>}
                  {coKe && <th className="num">Giá bán sau kê</th>}
                </tr>
              </thead>
              <tbody>
                {/* Dải NHÓM: các dòng cùng nhãn in ra khách thành 1 dòng, nên bày chúng dưới một
                    dải mang đúng con số khách thấy. Markup vẫn nằm ở TỪNG dòng con. */}
                {nhomTrongBaoGia.flatMap((node) => {
                  const dongIt = (it: QuoteItemDetail, con: boolean, cuoi = false, slDauNhom?: number) => {
                  const c = calcItem(it);
                  const priceVal = nhap[it.id]?.gia ?? c.selling;
                  const priceOverridden = nhap[it.id]?.gia != null || it.gia_go_tay;
                  // Đơn giá giữ 2 số lẻ (giá bán chia SL hiếm khi tròn); gõ đơn giá thì giá bán = đơn
                  // giá × SL làm tròn tới đồng rồi đi đúng đường gõ tay giá bán.
                  const donGia = it.quantity > 0 ? Math.round((priceVal / it.quantity) * 100) / 100 : 0;
                  const giaTuDonGia = (v: number) => Math.max(0, Math.round(v * it.quantity));
                  const declined = quoteClosed && acceptedDecided && !it.accepted;
                  // Dòng con có SL khác PHẦN ĐẦU nhóm → bản in in số phần đầu, không in số này. Đánh dấu.
                  const lechNhom = slDauNhom !== undefined && it.quantity !== slDauNhom;
                  return (
                    <tr
                      key={it.id}
                      className={
                        `${declined ? "declined" : ""}${con ? " qrow--con" : ""}${cuoi ? " qrow--conCuoi" : ""}${lechNhom ? " qrow--lech" : ""}`
                          .trim() || undefined
                      }
                    >
                      <td>
                        <span className="pname">{it.product_name}</span>
                        {declined && <span className="declined-badge">Khách không lấy</span>}
                        {/* Diễn giải quy cách IN cho khách — máy bung từ bài tính giá, sửa tại chỗ. */}
                        {dgOpen === it.id ? (
                          <textarea
                            className="dg-ta"
                            autoFocus
                            rows={4}
                            value={dgDraft}
                            placeholder={"Mỗi dòng 1 ý, ví dụ:\nKT: 350×215mm\nGiấy kraft 200g\nIn 1 màu"}
                            onChange={(e) => setDgDraft(e.target.value)}
                            onBlur={() => commitDienGiai(it.id)}
                            onKeyDown={(e) => { if (e.key === "Escape") setDgOpen(null); }}
                          />
                        ) : it.dien_giai ? (
                          <ul className="dg-list">
                            {/* Phần nối bằng "·" tách mỗi ý một dòng; chữ lưu trong phiếu và bản in không đổi. */}
                            {it.dien_giai.split(/\n| · /).filter(Boolean).map((ln, k) => <li key={k}>{ln}</li>)}
                            {editable && (
                              <li className="dg-edit">
                                <button type="button" onClick={() => { setDgDraft(it.dien_giai ?? ""); setDgOpen(it.id); }}>
                                  Sửa diễn giải
                                </button>
                              </li>
                            )}
                          </ul>
                        ) : editable ? (
                          <button
                            type="button"
                            className="dg-add"
                            onClick={() => { setDgDraft(""); setDgOpen(it.id); }}
                          >
                            + Thêm diễn giải
                          </button>
                        ) : null}
                        {/* Dòng thuộc cụm thì ảnh đã treo ở dải nhóm phía trên — không lặp lại. */}
                        {!con && oAnhCum(it, it.product_name)}
                      </td>
                      <td className="num">
                        {it.quantity.toLocaleString("vi-VN")}
                        {lechNhom && (
                          <span className="ql-lech" title={`Phần đầu nhóm là ${slDauNhom!.toLocaleString("vi-VN")} — bản in gửi khách lấy số này`}>
                            ⚠ lệch phần đầu ({slDauNhom!.toLocaleString("vi-VN")})
                          </span>
                        )}
                      </td>
                      {!anVon && <td className="num muted">{numf(c.cost)}</td>}
                      {/* Phần con của nhóm: chiết khấu gõ ở dải nhóm phía trên, ở đây chỉ hiện số tiền của phần này. */}
                      <td className={con ? "num muted" : "num"}>
                        {con ? (c.ck > 0 ? numf(c.ck) : "—") : oChietKhau([it], it.product_name)}
                      </td>
                      {!anVon && <td className="num">
                        <div className="markcell">
                          {editable ? (
                            <OHaiTab
                              pct={Math.round(c.m * 10) / 10}
                              so={c.ln}
                              disabled={busy}
                              ariaLabel={`Lợi nhuận ${it.product_name}`}
                              titlePct="Lợi nhuận (%) trên (giá vốn + chiết khấu) của dòng này"
                              titleSo="Tiền lợi nhuận của dòng này"
                              onNhap={(k, v) => datNhap([it.id], "ln", { k, v })}
                              onHuy={() => datNhap([it.id], "ln", null)}
                              onChot={(k, v) => { datNhap([it.id], "gia", null); commitLoiNhuan(it, k, v); }}
                            />
                          ) : (
                            haiTang(c.m, c.ln)
                          )}
                          {priceOverridden && <span className="meta">suy ra từ giá gõ tay</span>}
                        </div>
                      </td>}
                      <td className="num">
                        <div className="pricecell pricecell--dg">
                          {!editable || it.quantity <= 0 ? (it.quantity > 0 ? donGiaf(donGia) : "—") : <ONhapSo
                            className={`money ${priceOverridden ? "manual" : "auto"}`}
                            giaTri={donGia}
                            soLe={2}
                            donVi="đ"
                            disabled={busy}
                            ariaLabel={`Đơn giá ${it.product_name}`}
                            title="Đơn giá = giá bán ÷ số lượng. Gõ đơn giá thì giá bán = đơn giá × số lượng, làm tròn tới đồng; lợi nhuận là phần còn lại, như gõ tay giá bán."
                            onNhap={(v) => datNhap([it.id], "gia", giaTuDonGia(v))}
                            onChot={(v) => commitGia(it, giaTuDonGia(v))}
                            onHuy={() => datNhap([it.id], "gia", null)}
                          />}
                        </div>
                      </td>
                      <td className="num">
                        <div className="pricecell">
                          {/* Chỉ xem thì in số trơn — ô nhập bị khoá trông như còn sửa được. */}
                          {!editable ? numf(priceVal) : <ONhapSo
                            className={`money ${priceOverridden ? "manual" : "auto"}`}
                            giaTri={Math.round(priceVal)}
                            donVi="đ"
                            disabled={busy}
                            ariaLabel={`Giá bán ${it.product_name}`}
                            title="Gõ tay giá bán dòng này — chiết khấu theo % đã đặt (gõ số tiền thì giữ số tiền), lợi nhuận là phần còn lại. Sửa lại Lợi nhuận sẽ bỏ giá gõ tay."
                            onNhap={(v) => datNhap([it.id], "gia", v)}
                            onChot={(v) => commitGia(it, v)}
                            onHuy={() => datNhap([it.id], "gia", null)}
                          />}
                          {priceOverridden && (
                            <span className="meta">
                              <span className="tag">Gõ tay</span>
                              {editable && it.gia_go_tay && (
                                <button type="button" className="reset" disabled={busy} onClick={() => veTheoMarkup(it)}>
                                  <Undo2 size={12} /> Về theo lợi nhuận
                                </button>
                              )}
                            </span>
                          )}
                        </div>
                      </td>
                      {/* Phần con của nhóm: kê gõ ở dải nhóm phía trên, ở đây chỉ hiện số tiền của phần này. */}
                      {coKe && (
                        <td className={con ? "num muted" : "num"}>
                          {con ? (c.ke > 0 ? numf(c.ke) : "—") : oKe([it], it.product_name)}
                        </td>
                      )}
                      {coKe && <td className="num strong">{numf(c.sauKe)}</td>}
                    </tr>
                  );
                  };

                  if (node.kind === "don") return [dongIt(node.it, false)];
                  // Ảnh của cụm đặt ở DẢI NHÓM: dải này chính là dòng sẽ in ra khách, mà cả cụm
                  // dùng chung một ảnh — treo ở từng phần con là mời người dùng upload 2 lần.
                  const tongVon = node.members.reduce((s, m) => s + calcItem(m).cost, 0);
                  const tongGoc = node.members.reduce((s, m) => s + calcItem(m).goc, 0);
                  const tongBan = node.members.reduce((s, m) => s + calcItem(m).selling, 0);
                  const tongSauKe = node.members.reduce((s, m) => s + calcItem(m).sauKe, 0);
                  return [
                    <tr key={`nh-${node.key}`} className="qgrouphd">
                      <td>
                        <span className="qgrouphd__ten">{node.ten}</span>
                        <span className="qgrouphd__sub">
                          <span className="tag">{node.members.length} phần</span>
                          <span className="tag">in ra khách 1 dòng</span>
                        </span>
                        {oAnhCum(node.members[0], node.ten)}
                      </td>
                      <td className="num">{node.members[0].quantity.toLocaleString("vi-VN")}</td>
                      {!anVon && <td className="num muted">{numf(tongVon)}</td>}
                      <td className="num">{oChietKhau(node.members, node.ten)}</td>
                      {!anVon && <td className="num muted">{tongGoc > 0 ? `${pctf(((tongBan / tongGoc) - 1) * 100)} %` : "—"}</td>}
                      {/* Đơn giá cụm = giá bán cả cụm ÷ SL phần đầu — đúng con số khách thấy trên bản in. */}
                      <td className="num muted">
                        {node.members[0].quantity > 0 ? donGiaf(tongBan / node.members[0].quantity) : "—"}
                      </td>
                      <td className="num strong">{vnd(tongBan)}</td>
                      {coKe && <td className="num">{oKe(node.members, node.ten)}</td>}
                      {coKe && <td className="num strong">{vnd(tongSauKe)}</td>}
                    </tr>,
                    ...node.members.map((m, k) => dongIt(m, true, k === node.members.length - 1, node.members[0].quantity)),
                  ];
                })}
              </tbody>
            </table>
            </div>
          </div>

        {/* ================= LEFT: điều khoản ================= */}
        <div className="stack">
          {/* Điều khoản & hiệu lực (Redesigned Modern WOW UI) */}
          <div className="panel terms-redesign-panel">
            <div className="panel__hd">
              <div className="terms-hd-title">
                <h3><FileText size={18} className="terms-hd-icon" /> Điều khoản &amp; Hiệu lực báo giá</h3>
                <span className="terms-badge-pill">
                  {editable ? "Đang mở chỉnh sửa" : "Bản đã khóa"}
                </span>
              </div>
            </div>

            <div className="terms">
              {/* Section 1: Điều khoản in cho khách */}
              <div className="terms-section">
                <div className="terms-section__title">
                  <span className="terms-section__lbl">Điều khoản áp dụng (Gửi khách hàng)</span>
                  <span className="terms-section__hint">Hiển thị trên bản in báo giá PDF</span>
                </div>

                {editable ? (
                  <textarea
                    className="terms-textarea"
                    rows={6}
                    value={termsText}
                    onChange={(e) => setTermsText(e.target.value)}
                    placeholder="Mỗi dòng là một điều khoản — bản in tự đánh số 1, 2, 3…"
                  />
                ) : (
                  <div className="terms-read-list">
                    {termsText
                      .split("\n")
                      .filter((line) => line.trim().length > 0)
                      .map((line, idx) => (
                        <div key={idx} className="terms-read-item">
                          <span className="terms-item-num">{idx + 1}</span>
                          <span className="terms-item-text">{line}</span>
                        </div>
                      ))}
                  </div>
                )}
              </div>

              {/* Section 2: Hạn hiệu lực & Thời gian */}
              <div className="terms-validity-bar">
                <div className="validity-pill-box">
                  <div className="validity-icon"><Calendar size={15} /></div>
                  <div className="validity-info">
                    <span className="validity-lbl">Hạn hiệu lực báo giá</span>
                    <div className="validity-val-row">
                      {editable ? (
                        <ChonNgay
                          className="datepill-edit"
                          aria-label="Hạn hiệu lực báo giá"
                          value={validUntilEdit ?? ""}
                          onChange={(v) => setValidUntilEdit(v)}
                        />
                      ) : (
                        <span className="validity-date-str">
                          {validUntilEdit ? fmtDate(validUntilEdit) : "Cho đến khi có thông báo mới"}
                        </span>
                      )}
                      {validUntilEdit && d && TT_CON_CHAY.has(d.status) && <NhanConHan han={validUntilEdit} />}
                    </div>
                  </div>
                </div>
              </div>

              {verNote && (
                <div className="verline-box">
                  <span className="verline-lbl">Lý do điều chỉnh phiên bản này:</span>
                  <span className="verline-val">{verNote}</span>
                </div>
              )}

              <div className="tactions-redesign">
                {editable && (
                  <Button variant="secondary" disabled={busy} onClick={saveTerms}>
                    <Save size={15} /> Lưu nháp điều khoản
                  </Button>
                )}
                {canRequote && viewingLatest && d.allowed_transitions.includes("change_order") && (
                  <Button
                    variant="primary"
                    disabled={busy}
                    onClick={openRequote}
                    title="Giữ bản hiện tại + tạo phiên bản mới (bắt buộc ghi chú)"
                  >
                    <GitBranch size={15} /> Tạo phiên bản mới (v{d.version + 1})
                  </Button>
                )}
              </div>
            </div>
          </div>


          {d.status === "rejected" && d.cancel_reason && (
            <div className="panel">
              <div className="panel__hd"><h3><Ban size={16} /> Lý do từ chối</h3></div>
              <div className="hint" style={{ margin: "14px 16px", color: "var(--signal)" }}><span>{d.cancel_reason}</span></div>
            </div>
          )}
          {/* Lịch sử phiên bản */}
          <div className="panel">
            <div className="panel__hd">
              <h3><History size={16} /> Lịch sử phiên bản</h3>
              <button type="button" className="viewall" onClick={() => setCompareOn((v) => !v)}><ArrowLeftRight size={14} /> So sánh</button>
            </div>
            <div className="vh scrollbox">
              {d.versions.slice().sort((a, b) => b.version - a.version).map((v) => {
                const isCur = v.version === latestVer;
                const active = v.version === d.version;
                return (
                  <div
                    key={v.id}
                    className={`vrow${active ? " cur" : ""}${!isCur ? " old" : ""}`}
                  >
                    <span className="vtag">v{v.version}</span>
                    {active && <span className="vnow">Đang xem</span>}
                    <div className="vmid">
                      <div className="a">{v.change_reason || "—"}</div>
                      <div className="m">{fmtDate(v.created_at)}{isCur && <span className="vhien">hiện tại</span>}</div>
                    </div>
                    <div className="vright">
                      <div className="p rust-num">{vnd(v.total ?? 0)}</div>
                      <StatusPill status={v.status} statuses={statuses} />
                    </div>
                  </div>
                );
              })}
            </div>
            {compareOn && (
              <div style={{ padding: "0 14px 14px" }}>
                <div style={{ borderTop: "1px solid var(--rule-soft)", paddingTop: "12px", overflowX: "auto" }}>
                  <table className="cmp-tbl">
                    <thead>
                      <tr><th>Chỉ tiêu</th>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <th key={v.id}>v{v.version}</th>)}</tr>
                    </thead>
                    <tbody>
                      {!anVon && <tr><td>Giá vốn (khóa)</td>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <td key={v.id}>{v.total_cost != null ? vnd(v.total_cost) : "—"}</td>)}</tr>}
                      <tr><td>Giá bán (đã VAT)</td>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <td key={v.id}>{vnd(v.total ?? 0)}</td>)}</tr>
                      <tr>
                        <td>Chênh lệch</td>
                        {d.versions.slice().sort((a, b) => a.version - b.version).map((v, i, arr) => {
                          if (i === 0) return <td key={v.id}>—</td>;
                          const diff = (v.total ?? 0) - (arr[i - 1].total ?? 0);
                          if (diff === 0) return <td key={v.id}>0</td>;
                          return <td key={v.id}><span className={diff > 0 ? "up" : "down"}>{diff > 0 ? "+" : ""}{vnd(diff)}</span></td>;
                        })}
                      </tr>
                      <tr><td>Chiết khấu</td>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <td key={v.id}>{v.discount ? vnd(v.discount) : "—"}</td>)}</tr>
                      <tr><td>Lý do</td>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <td key={v.id} style={{ textAlign: "left", fontWeight: 400, whiteSpace: "normal" }}>{v.change_reason || "—"}</td>)}</tr>
                      <tr><td>Trạng thái</td>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <td key={v.id}>{labelOf(statuses, v.status)}</td>)}</tr>
                      <tr><td>Ngày</td>{d.versions.slice().sort((a, b) => a.version - b.version).map((v) => <td key={v.id}>{fmtDate(v.created_at)}</td>)}</tr>
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>


        </div>

        {/* ================= RIGHT: giá bán + khách hàng ================= */}
        <div className="stack">
          {/* Giá bán đề xuất (dark card) */}
          <div className="dk">
            <div className="dk__hd"><div className="dk__eyebrow"><DollarSign size={13} /> Giá bán đề xuất <span className="dk__ver">v{d.version}</span></div></div>
            <div className="dk__big">{numf(grandT)}<span className="u">đ</span></div>
            {!anVon && <div className="dk__meter">
              <div className="lbl"><span>Lợi nhuận bình quân</span><b>{marginPctDisp}%</b></div>
              <div className="mbar"><span className="p" style={{ width: `${meterW}%` }} /></div>
            </div>}
            <div className="dk__rows">
              {!anVon && <div className="drow"><span className="k">Giá vốn (khóa)</span><span className="v">{numf(costT)} đ</span></div>}
              <div className="drow">
                {/* Chỉ cộng tổng — gõ riêng từng sản phẩm ở cột Chiết khấu trong bảng. Khoản này nằm TRONG
                    giá bán và sẽ hoàn lại khách. */}
                <span className="k">Chiết khấu (chi lại khách)</span>
                <span className="v">{discountT > 0 ? `+${numf(discountT)} đ` : "0 đ"}</span>
              </div>
              {!anVon && <div className="drow profit"><span className="k">Lợi nhuận</span><span className="v">{profitT >= 0 ? "+" : ""}{numf(profitT)} đ</span></div>}
              <div className="drow"><span className="k">Giá bán (chưa VAT)</span><span className="v">{numf(netT)} đ</span></div>
              {/* Kê giá (20/10/2026): cộng sau giá bán, VAT tính trên cả kê. Gõ ở cột Kê trong bảng. */}
              {keT > 0 && (
                <>
                  <div className="drow"><span className="k">Kê (chi lại người bên khách)</span><span className="v">+{numf(keT)} đ</span></div>
                  <div className="drow"><span className="k">Giá bán sau kê (chưa VAT)</span><span className="v">{numf(sauKeT)} đ</span></div>
                </>
              )}
              <div className="drow">
                <span className="k">
                  VAT
                  {editable ? (
                    <span className="vat-seg" role="group" aria-label="Chọn % VAT">
                      {[0, 5, 8, 10].map((p) => (
                        <button
                          key={p}
                          type="button"
                          className={`vat-opt${Math.round(singleVat) === p ? " on" : ""}`}
                          disabled={busy}
                          onClick={() => commitVat(p)}
                          title={`Áp VAT ${p}% cho báo giá`}
                        >
                          {p}%
                        </button>
                      ))}
                    </span>
                  ) : (
                    ` ${Math.round(singleVat)}%`
                  )}
                </span>
                <span className="v">{numf(vatT)} đ</span>
              </div>
              {/* Bỏ "Tổng cộng" — trùng số lớn "Giá bán đề xuất" ở đầu card. */}
              {dongCong.length < d.items.length && (
                <div className="drow"><span className="k">Chỉ cộng {dongCong.length} trên {d.items.length} sản phẩm khách lấy</span></div>
              )}
            </div>

          </div>

          {/* Hoạt động — nhật ký tương tác THẬT: ai làm gì · khi nào (mọi vai trò đụng cùng phiếu).
              Ở cột phụ nên xếp 2 dòng: hành động ở trên, người + thời điểm ở dưới — nhồi cả ba vào
              một dòng thì tên dài ("Giám đốc · Giám đốc · Nguyễn Văn Giám") tự bẻ 3 dòng, rối. */}
          {acts && <div className="panel">
            <div className="panel__hd"><h3><Activity size={16} /> Hoạt động</h3><span className="tag">{acts.length} sự kiện</span></div>
            <div className="tl scrollbox">
              {acts.length === 0 ? (
                <div className="tl-empty">Chưa có hoạt động.</div>
              ) : acts.map((a, i) => {
                const m = ACT_META[a.action] ?? [Zap, "ash", a.action];
                const ActIcon = m[0];
                const tone = a.action === "quote_exception_rejected" || a.action === "transition_rejected" || a.action === "transition_cancelled" || a.action === "transition_expired"
                  ? "sig"
                  : i > 0 ? "mut" : "";
                return (
                  <div className={`tlrow ${tone}`} key={i}>
                    <span className="tlic"><ActIcon size={14} /></span>
                    <div className="tlb">
                      <div className="a">{m[2]}</div>
                      <div className="m">
                        {/* actor_name là "Tên (Phòng ban)" — cột phụ chỉ đủ chỗ cho TÊN, phòng ban
                            nằm ở tooltip. Tên và giờ là hai mẩu riêng, không nối bằng "·" (#68). */}
                        {a.actor_name ? (
                          <><span className="who" title={a.actor_name}>{a.actor_name.replace(/\s*\([^)]*\)$/, "")}</span>{" "}</>
                        ) : null}
                        <span>{fmtDateTimePhut(a.at)}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>}
        </div>
      </div>
      </>)}

      {requoteOpen && (
        <div className="bg__overlay" onClick={() => setRequoteOpen(false)}>
          <div className="card bg__dialog" style={{ maxWidth: "480px" }} onClick={(e) => e.stopPropagation()}>
            <div className="bg__dialog-head">
              <h2>Tạo phiên bản mới</h2>
              <button type="button" className="bg__close" onClick={() => setRequoteOpen(false)} aria-label="Đóng"><X size={18} /></button>
            </div>
            <div style={{ padding: "16px" }}>
              <p style={{ margin: "0 0 10px", color: "var(--ash)", fontSize: "13px" }}>
                Ghi rõ lý do/thay đổi cho phiên bản này — <b>bắt buộc</b> (lưu vào Hoạt động &amp; Lịch sử phiên bản).
              </p>
              <textarea
                className="field-in"
                rows={3}
                autoFocus
                value={requoteNote}
                onChange={(e) => setRequoteNote(e.target.value)}
                placeholder="Ví dụ: KH yêu cầu giảm 5% · cập nhật số lượng · đổi quy cách giấy…"
              />
              {err && <div className="ro-note" style={{ marginTop: "8px", color: "var(--signal)" }}>{err}</div>}
              <div style={{ marginTop: "14px", display: "flex", gap: "8px", justifyContent: "flex-end" }}>
                <Button variant="ghost" disabled={busy} onClick={() => setRequoteOpen(false)}>Hủy</Button>
                <Button variant="primary" disabled={busy || !requoteNote.trim()} onClick={doRequote}><GitBranch size={15} /> Tạo phiên bản</Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {acceptOpen && (() => {
        const picked = d.items.filter((it) => acceptPicks[it.id]);
        const pickedIds = picked.map((it) => it.id);
        const pickedTotal = picked.reduce((s, it) => s + calcItem(it).final, 0);
        // Đếm theo SẢN PHẨM THƯƠNG MẠI (nhóm = 1), không đếm dòng — khách mua 2 thứ chứ không
        // phải 3: quyển catalogue (ruột + bìa) và sản phẩm 3.
        const soNhomDaChon = nhomTrongBaoGia.filter((n) =>
          n.kind === "don" ? !!acceptPicks[n.it.id] : n.members.every((m) => acceptPicks[m.id]),
        ).length;
        return (
          <div className="bg__overlay" onClick={() => setAcceptOpen(false)}>
            <div className="card bg__dialog" style={{ maxWidth: "560px" }} onClick={(e) => e.stopPropagation()}>
              <div className="bg__dialog-head">
                <h2>Khách chốt — chọn sản phẩm</h2>
                <button type="button" className="bg__close" onClick={() => setAcceptOpen(false)} aria-label="Đóng"><X size={18} /></button>
              </div>
              <div style={{ padding: "16px" }}>
                <div className="accept-pick-head">
                  <label className="accept-pick-all">
                    <input
                      type="checkbox"
                      checked={pickedIds.length === d.items.length}
                      ref={(el) => { if (el) el.indeterminate = pickedIds.length > 0 && pickedIds.length < d.items.length; }}
                      onChange={(e) => setAcceptPicks(Object.fromEntries(d.items.map((it) => [it.id, e.target.checked])))}
                    />
                    <span>Chọn tất cả</span>
                  </label>
                  <span className="accept-pick-head-count">{soNhomDaChon}/{nhomTrongBaoGia.length} khách lấy</span>
                </div>
                {/* Khách chốt theo SẢN PHẨM THƯƠNG MẠI: 1 ô tick cho cả nhóm. Cho tick lẻ ruột
                    mà bỏ bìa là ra đơn không làm được cuốn sách — nên nhóm đi liền một khối. */}
                <div className="accept-pick-list">
                  {nhomTrongBaoGia.map((node) => {
                    if (node.kind === "don") {
                      const it = node.it;
                      const on = !!acceptPicks[it.id];
                      return (
                        <label key={it.id} className={`accept-pick-row${on ? "" : " off"}`}>
                          <input
                            type="checkbox"
                            checked={on}
                            onChange={(e) => setAcceptPicks((p) => ({ ...p, [it.id]: e.target.checked }))}
                          />
                          <span className="accept-pick-name">
                            {it.product_name}
                            <span className="accept-pick-qty">{it.quantity.toLocaleString("vi-VN")} {it.unit}</span>
                          </span>
                          <span className="accept-pick-amt">{vnd(calcItem(it).final)}</span>
                        </label>
                      );
                    }
                    const on = node.members.every((m) => acceptPicks[m.id]);
                    const dau = node.members[0];
                    const tien = node.members.reduce((s, m) => s + calcItem(m).final, 0);
                    return (
                      <label key={node.key} className={`accept-pick-row${on ? "" : " off"}`}>
                        <input
                          type="checkbox"
                          checked={on}
                          onChange={(e) =>
                            setAcceptPicks((p) => ({
                              ...p,
                              ...Object.fromEntries(node.members.map((m) => [m.id, e.target.checked])),
                            }))
                          }
                        />
                        <span className="accept-pick-name">
                          {node.ten}
                          <span className="accept-pick-qty">
                            {dau.quantity.toLocaleString("vi-VN")} {dau.unit} ·{" "}
                            {node.members.map((m) => m.product_name).join(" + ")}
                          </span>
                        </span>
                        <span className="accept-pick-amt">{vnd(tien)}</span>
                      </label>
                    );
                  })}
                </div>
                <div className="accept-pick-sum">
                  <span>Khách chốt <b>{soNhomDaChon}</b>/{nhomTrongBaoGia.length} sản phẩm</span>
                  <span className="accept-pick-sum-amt">{vnd(pickedTotal)}</span>
                </div>
                {err && <div className="ro-note" style={{ marginTop: "8px", color: "var(--signal)" }}>{err}</div>}
                <div style={{ marginTop: "14px", display: "flex", gap: "8px", justifyContent: "flex-end" }}>
                  <Button variant="ghost" disabled={busy} onClick={() => setAcceptOpen(false)}>Hủy</Button>
                  <Button variant="primary" disabled={busy || pickedIds.length === 0} onClick={() => doAccept(pickedIds)}><Check size={15} /> Xác nhận khách chốt</Button>
                </div>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Xem lớn ảnh minh họa — thumbnail trong bảng bé, phải soi được trước khi gửi khách. */}
      {anhXem && (
        <div
          className="att-lightbox"
          role="presentation"
          onMouseDown={(e) => { if (e.target === e.currentTarget) setAnhXem(null); }}
        >
          <div className="att-lightbox__box" role="dialog" aria-modal="true" aria-label={anhXem.ten}>
            <header className="att-lightbox__head">
              <span className="att-lightbox__name">Ảnh minh họa — {anhXem.ten}</span>
              <div className="att-lightbox__acts">
                <a href={anhXem.url} target="_blank" rel="noreferrer" title="Mở tab mới"><ExternalLink size={17} /></a>
                <button type="button" onClick={() => setAnhXem(null)} aria-label="Đóng"><X size={18} /></button>
              </div>
            </header>
            <div className="att-lightbox__body">
              <img src={anhXem.url} alt={`Ảnh minh họa ${anhXem.ten}`} />
            </div>
          </div>
        </div>
      )}

      {showPrint && <QuotationPrintModal d={d} canDownload={canExport} onClose={() => setShowPrint(false)} />}
    </main>
  );
}

// ---- Bản in báo giá (một ngôn ngữ — tiếng Việt) ----------------------------
export function QuotationPrintModal({
  d,
  canDownload,
  onClose,
  thuongMai = false,
}: {
  d: QuotationDetail;
  /** Quyền chi tiết `export`: thiếu thì chỉ xem trước, ẩn nút In. */
  canDownload: boolean;
  onClose: () => void;
  /** Báo giá thương mại: bảng riêng `BangInBaoGiaTM` (đủ tiền, thuế, tổng, bằng chữ, không cột ảnh),
   *  tờ A4 ngang. Đầu trang, Kính gửi, điều khoản và chữ ký dùng chung với báo giá in ấn. */
  thuongMai?: boolean;
}) {
  // Tự in + tự đóng khung xem trước (chỉ khi có quyền export). Xem `bao-gia-in-tu-dong.ts`:
  // listener `afterprint` PHẢI nằm ở effect riêng, không thì StrictMode gỡ mất và nút
  // "Xem bản in" chết câm từ lần bấm thứ hai.
  useInTuDong(canDownload, onClose);

  const now = new Date();
  const p2 = (n: number) => (n < 10 ? "0" : "") + n;
  // Đơn giá KHÔNG làm tròn: dòng gộp (ruột + bìa) hay ra số lẻ .5, làm tròn xong khách nhân
  // Số lượng × Đơn giá ra khác Thành tiền. Giữ tối đa 2 số lẻ để phép nhân trên giấy luôn khớp.
  const donGia = (v: number) => v.toLocaleString("vi-VN", { maximumFractionDigits: 2 });

  // Bảng CHỈ chào ĐƠN GIÁ chưa VAT — tờ gửi khách không còn dòng cộng/VAT/tổng thanh toán.
  // GỘP NHÓM: ruột + bìa cùng nhãn `nhom` in ra 1 dòng "quyển sách" (khách mua 1 cuốn, không phải
  // 1 ruột + 1 bìa). Chỉ gộp ở bản in — dữ liệu vẫn từng dòng để markup riêng + xuống SX tách lệnh.
  const lines = gopTheoNhom(d.items, (it) => ({
    nhom: it.nhom,
    ten: it.product_name,
    soLuong: it.quantity,
    donViTinh: it.unit,
    dvtNhom: it.dvt_nhom,
    // chưa VAT — giá bán SAU KÊ (đã gồm chiết khấu); bản in không có dòng kê riêng.
    thanhTien: Math.max(0, it.selling_price + (it.ke_gia ?? 0)),
    tienVat: it.vat_amount,
    vatPct: it.vat_percent,
    dienGiai: it.dien_giai,
  }));
  // Tầng gộp thứ HAI: các cụm CÙNG TÊN về một dòng, mỗi SL là một mức trong ba cột số. Ba mức
  // của cùng một món trước đây in ra ba dòng lặp y hệt phần mô tả (chốt 05/09/2026).
  const dongIn = gopTrungTen(lines);

  // Điều khoản in ra phiếu: mỗi dòng của terms_text = 1 mục (bản in tự đánh số). Bỏ trống → mặc định.
  const termLines = (d.terms_text || DEFAULT_TERMS)
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);

  return (
    <div className={`bg__overlay${canDownload ? " q-print-silent" : ""}`} onClick={onClose}>
      {/* Rộng đủ ôm tờ A4 (210mm ≈ 794px). Việc CUỘN nằm ở khung này, không nằm ở tờ — tờ luôn
          giữ đúng khổ A4 để xem trước ra sao thì in ra vậy. */}
      <div
        className="card bg__dialog"
        style={{ maxWidth: thuongMai ? "1160px" : "820px", padding: 0, maxHeight: "88vh", overflow: "auto" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="bg__dialog-head">
          <h2>Xem trước báo giá in</h2>
          <button type="button" className="bg__close" onClick={onClose} aria-label="Đóng"><X size={18} /></button>
        </div>
        <div className={thuongMai ? "qpdf qpdf--ngang" : "qpdf"}>
          {/* LETTERHEAD: nguyên tấm ảnh letterhead của công ty (tên + logo + liên hệ + chứng nhận
              + viền kép đã có sẵn trong ảnh) — không dựng lại bằng chữ nữa. */}
          <header className="q-mh">
            <img className="q-mh-img" src={letterheadUrl} alt={SVN_COMPANY.name} />
          </header>

          <div className="q-date-line">{SVN_COMPANY.placeOfIssue}, ngày {p2(now.getDate())} tháng {p2(now.getMonth() + 1)} năm {now.getFullYear()}</div>

          {/* KÍNH GỬI — tên + MST + địa chỉ giao hàng + người liên hệ của báo giá (Sale đã chọn tay
              khi lập phiếu). Tên + địa chỉ dài nên chiếm cả dòng; MST và người liên hệ ngắn nên đứng
              chung một dòng hai cột. Trống thì bỏ hẳn ô, không in "—". */}
          <div className="q-salut">
            <span className="q-salut-lbl">Kính gửi:</span>
            <b className="q-salut-full">{d.customer?.name ?? "—"}</b>
            <span>Địa chỉ:</span>
            <span className="q-salut-full">{d.delivery_address || "—"}</span>
            {d.customer?.tax_code && <><span>Mã số thuế:</span><span>{d.customer.tax_code}</span></>}
            {d.contact_name_snapshot && <><span>Người liên hệ:</span><span>{d.contact_name_snapshot}</span></>}
          </div>

          <div className="q-th"><h1>{thuongMai ? "BẢNG BÁO GIÁ CHI TIẾT" : "BẢN BÁO GIÁ"}</h1></div>

          <div className="q-intro">Cảm ơn Quý khách đã quan tâm sản phẩm của {SVN_COMPANY.name}. Chúng tôi xin gửi bảng báo giá chi tiết như sau:</div>

          {/* CHI TIẾT: đã có "BẢN BÁO GIÁ" ở trên nên bỏ tiêu đề mục lặp nghĩa; vào bảng luôn.
              Header xám, viền mảnh, cột tiền căn phải + tfoot Cộng/VAT */}
          {thuongMai ? <BangInBaoGiaTM d={d} /> : (
          <table className="q-tbl">
            {/* Bỏ 2 cột không mang tin: "Kích thước" (khổ đã nằm ở dòng đầu phần diễn giải) và
                "Mã hàng" (dòng gộp ruột+bìa có 2 mã khác nhau nên luôn để trống — mà báo giá kiểu
                quyển sách thì hầu hết dòng đều gộp). Chỗ trống dồn cho mô tả và 3 cột số. */}
            <colgroup>
              <col style={{ width: "5%" }} /><col style={{ width: "35%" }} />
              <col style={{ width: "9%" }} /><col style={{ width: "12%" }} />
              <col style={{ width: "15%" }} /><col style={{ width: "24%" }} />
            </colgroup>
            <thead>
              <tr>
                <th>STT</th>
                <th>Mô tả sản phẩm</th>
                <th>ĐVT</th>
                <th>Số lượng</th>
                <th>Đơn giá<span className="q-sub">chưa VAT</span></th>
                <th>Hình ảnh minh họa</th>
              </tr>
            </thead>
            <tbody>
              {/* Báo giá chưa có dòng nào: in ra khung bảng rỗng trông như lỗi in. Nói thẳng ra
                  giấy là chưa có sản phẩm, để người cầm tờ biết đây không phải trang bị mất chữ. */}
              {dongIn.length === 0 && (
                <tr>
                  <td className="c q-empty" colSpan={6}>Báo giá chưa có sản phẩm nào.</td>
                </tr>
              )}
              {dongIn.map((g, i) => {
                // Nhóm 1 dòng → mã hàng + ghi chú của chính dòng đó; nhóm gộp → để trống vì mã
                // của ruột và bìa khác nhau, in một cái ra là sai. Nhiều MỨC cũng vậy: mỗi mức có
                // ghi chú riêng, in ghi chú của mức đầu lên cả cụm là gán nhầm cho hai mức kia.
                const don = g.goc.length === 1 ? g.goc[0] : null;
                // Ảnh minh họa thuộc CẢ CỤM (mọi dòng trong cụm mang cùng URL — backend ghi cả
                // cụm). Lấy cái đầu tiên có giá trị để báo giá cũ / dòng vừa thêm tay không làm
                // mất ảnh của cụm.
                const anhCum = g.goc.map((it) => it.anh_minh_hoa).find(Boolean) ?? null;
                return (
                  <Fragment key={g.key}>
                    {g.muc.map((m, j) => (
                      // STT · mô tả · ĐVT kéo suốt các mức (rowSpan); chỉ 3 cột số tách theo mức.
                      <tr key={j} className={j > 0 ? "q-muc-tiep" : undefined}>
                        {j === 0 && (
                          <>
                            <td className="c" rowSpan={g.muc.length}>{i + 1}</td>
                            <td className="q-desc" rowSpan={g.muc.length}>
                              <span className="q-prod">{g.ten}</span>{don?.note ? `, ${don.note}` : ""}
                              {/* Diễn giải quy cách: gạch đầu dòng dưới tên SP (nhóm gộp → mỗi phần 1 mục). */}
                              {g.dienGiai.length > 0 && (
                                <ul className="q-dg">
                                  {g.dienGiai.map((ln, k) => <li key={k}>{ln}</li>)}
                                </ul>
                              )}
                            </td>
                            <td className="c q-dvt" rowSpan={g.muc.length}>{g.donViTinh}</td>
                          </>
                        )}
                        <td className="r">{m.soLuong.toLocaleString("vi-VN")}</td>
                        <td className="r">{donGia(m.soLuong > 0 ? m.thanhTien / m.soLuong : m.thanhTien)}</td>
                        {/* Ảnh của cụm — kéo suốt các mức như STT/ĐVT: các mức chỉ khác SỐ LƯỢNG,
                            vẫn là một món nên in một ảnh, không lặp ba lần. */}
                        {j === 0 && (
                          <td className="c q-anh" rowSpan={g.muc.length}>
                            {anhCum
                              ? <img src={assetUrl(anhCum) ?? ""} alt={`Ảnh minh họa ${g.ten}`} />
                              : null}
                          </td>
                        )}
                      </tr>
                    ))}
                  </Fragment>
                );
              })}
            </tbody>
            {/* KHÔNG có dòng Cộng tiền hàng / VAT / Tổng thanh toán: chủ xưởng chốt 10/09/2026 —
                tờ gửi khách chỉ chào ĐƠN GIÁ từng món, khách chọn món và số lượng rồi mới ra
                tổng ở đơn hàng. Số tổng vẫn tính đủ và hiện ở màn soạn nội bộ. */}
          </table>
          )}

          {/* ĐIỀU KHOẢN — bám dữ liệu thật (terms_text), tự đánh số theo dòng */}
          <div className="q-sec">Điều khoản</div>
          <ol className="q-notes">
            {termLines.map((t, i) => <li key={i}>{t}</li>)}
          </ol>

          {/* CHỮ KÝ — chỉ bên bán; khách xác nhận trên đơn hàng, không ký tay ở bản báo giá này */}
          <div className="q-signs">
            <div>
              <div className="q-role">{SVN_COMPANY.name}</div>
              <div className="q-role-title">T. GIÁM ĐỐC</div>
              <div className="q-sp" />
            </div>
          </div>
        </div>
        <div className="bg__dialog-actions" style={{ padding: "16px 20px" }}>
          <Button variant="ghost" onClick={onClose}>Đóng</Button>
          {canDownload && (
            <Button variant="primary" onClick={() => window.print()}>In / Lưu PDF</Button>
          )}
        </div>
      </div>
    </div>
  );
}

// ---- helpers cho detail view -----------------------------------------------
function vnd(v: number): string {
  return Math.round(v).toLocaleString("vi-VN") + " đ";   // cùng ký hiệu với thẻ Giá bán đề xuất
}
function numf(v: number): string {
  return Math.round(v).toLocaleString("vi-VN");
}
/** Đơn giá: tối đa 2 số lẻ — giá bán ÷ SL hiếm khi tròn đồng. */
function donGiaf(v: number): string {
  return v.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
}

