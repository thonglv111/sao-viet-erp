// Đơn hàng bán — redesign-don-hang-ban.md (P1: list + chi tiết + sửa thông tin đặt-hàng).
// Cọc/chốt/hủy = P2–P5. Icon dùng bộ Icon nhà (không emoji).
// Màn này KHÔNG tạo đơn: đơn sinh từ màn Báo giá khi khách chốt. Luồng duyệt đơn đặc thù đã gỡ.
import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { Plus } from "lucide-react";
import { OGoDinhDang } from "../components/OGoDinhDang";

import { Button } from "../components/Button";
import { ChonNgay } from "../components/ChonNgay";
import { Icon, type IconName } from "../components/Icons";
import { DinhKemTep } from "../components/DinhKemTep";
import { EmptyRow } from "../components/EmptyState";
import { LocNguoiPhuTrach } from "../components/LocNguoiPhuTrach";
import { PhanTrangDayDu } from "../components/PhanTrangDayDu";
import {
  CuonLuoi,
  ChipTT, ChonCot, LocNhanhTrangThai, OTim, rongLuoi, TieuDeSapXep, ngayVN, soVN, tenKhachGon, useCauHinhLuoi, type CotLuoi, type MauTT,
  OXuong,
} from "../components/LuoiDs";
import { useAuth } from "../auth/useAuth";
import { tenManDon } from "../components/Sidebar";
import { useCan, useTat } from "../auth/permissions";
import {
  BangSanXuatMon, BuocGiaoHang, ChanKhung, TomTat, coHangCum, napTruocTienDo, nhanDangMo, tomTatTienDo, useTienDoDon,
  viecTiepTheo,
} from "./giao-hang/tien-do-don";
import { duocHuyDon, trangThaiSanXuat } from "./don-hang-ban-dieu-kien";
import {
  api,
  type DonTienDoYeuCau,
  type LsxListItem,
  type OrderDetail,
  type OrderRow,
  type OrderStatsOut,
  type LoaiDon,
} from "../api/client";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { PhieuXuatBanHangPrint } from "./giao-hang/phieu-giao-hang";
import { NganPhai } from "./ke-toan/shared/NganPhai";
import "./ke-toan/ke-toan.css";
import { DepositReceiptDialog } from "./ke-toan/phieu-thu/modals/DepositReceiptDialog";
import { TraLaiTienKhachModal } from "./ke-toan/phieu-chi/modals/TraLaiTienKhachModal";
import { DaiViec, NutTraViec, useViecTrenPhieu } from "../components/phan-viec/DaiViec";
import { donCuaViec } from "../components/phan-viec/donCuaViec";
import { nhacHopThu } from "../lib/demHopThu";
import { LOC_DH_TRONG, locDHLenUrl, locDHTuUrl, thamSoLocDH, useDieuKienDonHang, type LocDonHang } from "./loc-kinh-doanh/dieu-kien-don-hang";
import { ThanhLoc } from "./thanh-loc/ThanhLoc";
import { dkTheoTab } from "./thanh-loc/thanh-loc";
import { kyLenUrl, kyTuUrl, thamSoKy, type KyDS } from "./thanh-loc/ky-danh-sach";
import { useLocMan } from "./thanh-loc/useLocMan";
import { gopTheoNhom } from "../utils/gop-nhom";
import { layLenhNapTruoc, layNhatKyNapTruoc, napTruocNganDon } from "./napTruocNganDon";
import "./don-hang-ban.css";
import { FormDonThuongMai, TheXuatHang, useXuatHangTM } from "./thuong-mai/DonThuongMai";
import { TaoDonThuongMai } from "./thuong-mai/TaoDonThuongMai";
import { napTruocThuongMai } from "./thuong-mai/DonThuongMai";
import { giaoHangHpApi, NHAN_CACH_GIAO, type CachGiaoRow } from "../api/giaoHangHp";
import { duKienCua } from "../api/thuongMai";
import { nhanCachGiao } from "./giao-hang-hp/BangCachGiao";
import { fmtDateTime } from "../utils/format";
import { ngayCuaMoc } from "../utils/ky";

function vnd(v: number | null | undefined): string {
  if (v == null) return "—";
  return v.toLocaleString("vi-VN") + "₫";
}
function fmtDate(s: string | null): string {
  if (!s) return "—";
  const d = new Date(s);
  return d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
}
/** Tên gọi của người Việt là chữ cuối ("Nguyễn Thị Huyên" → "Huyên"); họ tên đủ để ở `title`. */
const tenGoi = (ten: string) => ten.trim().split(/\s+/).pop() ?? ten;

// V5: hình thức thu của Phiếu thu Kế toán (PAYMENT_VOUCHER_TYPES).
const RECEIPT_METHOD_LABELS: Record<string, string> = {
  cash: "Tiền mặt",
  bank_transfer: "Chuyển khoản",
};

const STATUS_META: Record<string, { label: string; bg: string; fg: string }> = {
  draft: { label: "Nháp", bg: "#eef1f6", fg: "#48566a" },
  ordered: { label: "Đã chốt", bg: "#e4f5ec", fg: "#1f8a52" },
  cancelled: { label: "Hủy", bg: "#fdecea", fg: "#b4432b" },
  hoan_tat: { label: "Hoàn tất", bg: "#e4f5ec", fg: "#1f8a52" },
  // dormant (thiết kế đã bỏ) — map để dữ liệu cũ không phun enum thô ra UI
  on_hold: { label: "Tạm giữ", bg: "#fdf2e0", fg: "#a9631a" },
  change_order: { label: "Đổi đơn", bg: "#fdf2e0", fg: "#a9631a" },
};

type TabDef = {
  id: string;
  label: string;
  status?: string;
  countKey: keyof OrderStatsOut;
};
// Tab "Chờ duyệt" đã bỏ cùng luồng duyệt đơn đặc thù — nó chỉ đếm đơn nhập tay, mà đường tạo
// đơn tay đã gỡ nên tab đó vĩnh viễn rỗng.
// "Sẵn sàng chốt" và "Chờ cọc" lọc + đếm ở MÁY CHỦ (06/10/2026). Trước đó hai tab này lọc trong
// trình duyệt trên 200 đơn nháp theo "đủ cọc" — sai từ khi cọc thành bước SAU chốt:
// - Sẵn sàng chốt = đơn nháp đã qua cổng chốt (báo giá khách đồng ý còn hạn, có PO, có ngày giao,
//   mọi dòng đã định giá).
// - Chờ cọc = đã chốt mà chưa xuống sản xuất (đủ cọc là tự chuyển) — đúng ô "Chờ đủ cọc" của bảng.
// - Hoàn tất = đã chốt, khách nhận đủ mọi dòng, hoá đơn đã ghi đủ (06/10/2026). Vẫn nằm trong
//   "Đã chốt" vì trạng thái lưu của đơn không đổi; thẻ trên dòng đổi thành "Hoàn tất".
const TABS: TabDef[] = [
  { id: "all", label: "Tất cả", countKey: "all" },
  { id: "draft", label: "Nháp", status: "draft", countKey: "draft" },
  { id: "san_sang", label: "Sẵn sàng chốt", status: "san_sang", countKey: "san_sang" },
  { id: "cho_coc", label: "Chờ cọc", status: "cho_coc", countKey: "cho_coc" },
  { id: "ordered", label: "Đã chốt", status: "ordered", countKey: "ordered" },
  { id: "hoan_tat", label: "Hoàn tất", status: "hoan_tat", countKey: "hoan_tat" },
  { id: "cancelled", label: "Hủy", status: "cancelled", countKey: "cancelled" },
];

const PAGE_SIZE = 25;

// Dải kỳ tính theo ngày tạo / ngày chốt / ngày giao hẹn.
const MOC_DH: [string, string][] = [["tao", "Ngày tạo"], ["chot", "Ngày chốt"], ["giao", "Ngày giao hẹn"]];
type LocMan = { ky: KyDS; loc: LocDonHang };
const LOC_MAN_TRONG: LocMan = { ky: { loai: "tat_ca", moc: "tao" }, loc: LOC_DH_TRONG };
const docLocMan = (p: URLSearchParams): LocMan => ({
  ky: kyTuUrl(p, MOC_DH.map(([m]) => m), "tao"),
  loc: locDHTuUrl(p),
});
const ghiLocMan = (t: LocMan) => ({ ...kyLenUrl(t.ky, "tao"), ...locDHLenUrl(t.loc) });

function Chip({ icon, label, tone }: { icon: IconName; label: string; tone: "warn" | "muted" | "info" | "rush" }) {
  return (
    <span className={`dhb__chip tone--${tone}`}>
      <Icon name={icon} size={12} /> {label}
    </span>
  );
}

function StatusBadge({ status }: { status: string }) {
  const m = STATUS_META[status] ?? { label: status };
  return (
    <span className={`dhb__status-badge status--${status}`}>
      {m.label}
    </span>
  );
}

function RowFlags({ o }: { o: OrderRow }) {
  return (
    <span className="dhb__flags">
      {o.is_rush && <Chip icon="bell" label="GẤP" tone="rush" />}
      {/* "Chờ duyệt" + "Gia công" đã bỏ cùng luồng duyệt và trường Bản chất đơn; chip "Không giá
          vốn" (đơn nhập tay cũ, cost_basis='none') ẩn 04/10/2026 — gần như dòng nào cũng có, nhiễu. */}
    </span>
  );
}

interface Props {
  navigate?: (id: string, params?: Record<string, unknown>) => void;
  openOrderId?: number | null;   // deep-link từ Báo giá ("Xem đơn") → mở drawer đơn vừa tạo
  /** Đổi theo mỗi lượt điều hướng: bấm lại cùng một đơn vẫn mở. */
  navSeq?: number;
  /** Tick nhóm bán hàng + sản xuất + kho + giao hàng (kênh SSE chung của AppShell) — drawer đơn nạp
   *  lại tiến độ. Trước 28/09/2026 drawer tự mở kênh SSE riêng. */
  eventTick?: number;
  /** Màn của loại đơn nào khi bản cài tách thương mại khỏi sản xuất (In Hà Phương, 30/11/2026,
   *  docs/design-ha-phuong-30-11-2026.md phần 4). Vắng = đơn sản xuất. Bản cài không tách thì bỏ qua. */
  loai?: LoaiDon;
  /** Mở thẳng trang Tạo đơn thương mại điền sẵn từ báo giá thương mại khách đã đồng ý (id báo giá). */
  taoTuBaoGia?: number | null;
  /** Mở từ một việc "Lập đơn hàng bán": mở thẳng đơn nháp của báo giá ấy, kèm dải việc. */
  viecId?: number | null;
}

export function DonHangBanPage({ navigate, openOrderId, navSeq, eventTick, loai, taoTuBaoGia, viecId }: Props) {
  const { token, user } = useAuth();
  const can = useCan();
  const tat = useTat();
  // Bản cài tách hai loại: mỗi màn chỉ một loại đơn, đi ô quyền riêng của loại đó.
  const loaiMan: LoaiDon | undefined = tat("thuong_mai") ? undefined : (loai ?? "san_xuat");
  const moduleMan = loaiMan === "thuong_mai" ? "don_ban_thuong_mai" : "don_hang_ban";
  // `create` KHÔNG còn được dùng ở màn này (đơn sinh từ Báo giá) — quyền vẫn tồn tại, gác ở đó.
  const canUpdate = can(moduleMan, "update");
  // Đơn thương mại (chỉ In Hà Phương): bán hàng có sẵn, lập ngay ở màn Đơn hàng thương mại — không
  // qua báo giá. Màn đơn sản xuất không có nút này.
  const coThuongMai = loaiMan === "thuong_mai" && can("don_ban_thuong_mai", "create");
  const [taoTM, setTaoTM] = useState(false);
  const [tuBaoGia, setTuBaoGia] = useState<number | null>(null);
  useEffect(() => {
    if (taoTuBaoGia != null && coThuongMai) { setTuBaoGia(taoTuBaoGia); setTaoTM(true); }
  }, [taoTuBaoGia, coThuongMai]);
  // "Sửa" của đơn thương mại nháp mở lại đúng trang Tạo đơn thương mại, sửa được mọi ô (14/11/2026).
  const [suaTM, setSuaTM] = useState<OrderDetail | null>(null);
  // Gọi trước kho, hàng, tồn, tên ĐVT để bấm Tạo đơn thương mại là trang có đủ số ngay.
  useEffect(() => { if (coThuongMai && token) napTruocThuongMai(token); }, [coThuongMai, token]);
  // Giao hàng kiểu Hà Phương: cột Cách giao + Người giao theo lần xuất gần nhất.
  const coCachGiao = !tat("giao_hang_hp");
  // Người liên hệ của đơn + tìm theo tên / số điện thoại (chỉ In Hà Phương, cờ `loc_theo_lien_he`).
  const coLienHe = !tat("loc_theo_lien_he");
  const cotLoc = COT_DH.filter((c) => ((c.key !== "cach_giao" && c.key !== "nguoi_giao") || coCachGiao)
    && (c.key !== "lien_he" || coLienHe));
  // Đơn thương mại: chia lại độ rộng để ngày, tiền, cọc và cách giao hiện trọn.
  // Bản Hà Phương (có Cách giao) vốn đã cuộn ngang nên cột Mã đơn rộng hẳn để mã và nhãn Gấp chung một dòng.
  const cotDs = loaiMan === "thuong_mai" ? cotLoc.map((c) => ({ ...c, w: W_TM[c.key] ?? c.w }))
    : coCachGiao ? cotLoc.map((c) => (c.key === "ma" ? { ...c, w: 156 } : c)) : cotLoc;
  // Thu cọc = lập phiếu thu ⇒ hỏi Phiếu thu → Tạo (13/10/2026, trước đó là ô riêng của Đơn hàng bán).
  const canRecordDeposit = can("phieu_thu", "create");

  const [tab, setTab] = useState("all");
  const [q, setQ] = useState("");
  // Hộp lọc NV phụ trách — null = tất cả người trong tầm nhìn.
  const [nguoi, setNguoi] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(PAGE_SIZE);
  const [rows, setRows] = useState<OrderRow[]>([]);
  const [total, setTotal] = useState(0);
  const [tong, setTong] = useState({ giaTri: 0, coc: 0 });
  const [sort, setSort] = useState("-created_at");
  // Bản giao hàng kiểu Hà Phương có thêm Cách giao + Người giao: ẩn sẵn PO khách để bảng vừa màn 1600px
  // (chỉ áp cho người chưa tự chỉnh cột lần nào; bật lại ở nút Cột).
  const khoaMan = loaiMan === "thuong_mai" ? "don-hang-thuong-mai" : "don-hang-ban";
  // Đơn thương mại không có ngày hẹn và không xuống xưởng nên Hẹn giao, Giao khách luôn trống: ẩn sẵn.
  const anSan = [...(coCachGiao ? ["po"] : []), ...(coLienHe ? ["lien_he"] : []),
    ...(loaiMan === "thuong_mai" ? ["hen", "giao"] : [])];
  const luoi = useCauHinhLuoi(khoaMan, anSan.length ? anSan : undefined);
  const viec = useViecTrenPhieu(token, khoaMan, viecId);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // `/enums` không còn được nạp ở đây: nó chỉ phục vụ hộp thoại tạo đơn (đã xoá). Nhãn trạng thái
  // dùng bảng STATUS_META tĩnh phía trên.

  const [selected, setSelected] = useState<OrderDetail | null>(null);
  const [stats, setStats] = useState<OrderStatsOut | null>(null);
  // Dải kỳ + bộ lọc nâng cao — ghi lên URL, nhớ theo màn khi sang màn khác rồi quay lại.
  const [locMan, setLocMan] = useLocMan(khoaMan, LOC_MAN_TRONG, docLocMan, ghiLocMan);
  const dkRieng = useDieuKienDonHang(loaiMan);
  // "Trạng thái" trong nút Lọc đọc/ghi thẳng tab — không đẻ state lọc thứ hai.
  const dieuKien = [
    dkTheoTab<LocDonHang>({
      tabs: TABS.map((t) => ({ id: t.id, nhan: t.label, so: stats?.[t.countKey] })),
      tatCa: "all",
      dang: tab,
      dat: setTab,
    }),
    ...dkRieng,
  ];
  const khoaLoc = JSON.stringify({ ...thamSoKy(locMan.ky), ...thamSoLocDH(locMan.loc) });
  const tabDangMo = TABS.find((x) => x.id === tab) ?? TABS[0];

  const load = useCallback(() => {
    if (!token) return;
    setLoading(true);
    setErr(null);
    api.orders
      .list(token, {
        q: q || undefined, status: tabDangMo.status, nguoi,
        sort, page, size, loc: { ...JSON.parse(khoaLoc), loai: loaiMan },
      })
      .then((r) => {
        setRows(r.items);
        setTotal(r.total);
        setTong({ giaTri: r.tong_gia_tri ?? 0, coc: r.tong_coc ?? 0 });
      })
      .catch((e) => setErr(String(e?.message ?? e)))
      .finally(() => setLoading(false));
    // Số trên tab theo ĐÚNG ô tìm, kỳ, bộ lọc đang áp: bấm tab nào bảng ra đúng số đó.
    api.orders
      .stats(token, undefined, nguoi, { q: q || undefined, ...JSON.parse(khoaLoc), loai: loaiMan })
      .then(setStats)
      .catch(() => {});
  }, [token, q, tabDangMo.status, sort, page, size, nguoi, khoaLoc, loaiMan]);

  useEffect(() => {
    load();
  }, [load]);

  const [cachGiao, setCachGiao] = useState<Record<string, CachGiaoRow>>({});
  // Xuất hàng lập trong ngăn đơn không nạp lại danh sách ⇒ đóng ngăn thì đọc lại cột Giao hàng.
  const [lanCachGiao, setLanCachGiao] = useState(0);
  useEffect(() => {
    if (!token || !coCachGiao || rows.length === 0) { setCachGiao({}); return; }
    let bo = false;
    giaoHangHpApi.moiNhat(token, rows.map((o) => o.id))
      .then((r) => { if (!bo) setCachGiao(r.items); })
      .catch(() => { if (!bo) setCachGiao({}); });
    return () => { bo = true; };
  }, [token, coCachGiao, rows, lanCachGiao]);

  useEffect(() => {
    setPage(1);
  }, [tab, q, nguoi, khoaLoc]);

  const donKe = (buoc: number) => {
    const i = rows.findIndex((o) => o.id === selected?.id);
    const ke = i < 0 ? undefined : rows[i + buoc];
    return ke && (() => openDetail(ke.id, ke));
  };

  const coLoc = !!q.trim() || khoaLoc !== "{}" || nguoi != null || tab !== "all";

  // `trangThai` biết từ dòng danh sách: đơn nháp không có tiến độ nên khỏi bắn trước. Mở qua liên
  // kết (không biết trạng thái) thì để ngăn tự hỏi như cũ.
  function openDetail(id: number, dong?: OrderRow) {
    if (!token) return;
    napTruocTienDo(token, id, !!dong && dong.status !== "draft");
    napTruocNganDon(token, id, dong, can("san_xuat", "read"));
    api.orders.get(token, id).then(setSelected).catch((e) => setErr(String(e?.message ?? e)));
  }

  // Deep-link từ Báo giá (nút "Xem đơn" sau khi tạo đơn) → mở drawer đơn ngay khi vào màn.
  useEffect(() => {
    if (token && openOrderId) openDetail(openOrderId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, openOrderId, navSeq]);

  // Làm việc được giao: đơn đang dở của báo giá thì mở lại, chưa có thì lập (đơn nháp điền sẵn từ báo giá).
  // Ref chặn lập hai lần; tải lại trang thì đơn nháp đã có nên chỉ mở.
  const daLapViec = useRef<number | null>(null);
  const duViec = viec.du;
  useEffect(() => {
    if (!token || !duViec || daLapViec.current === duViec.item.id) return;
    const { item, actions } = duViec;
    if (item.source.type !== "bao_gia" || !actions.create || item.status !== "assigned") return;
    daLapViec.current = item.id;
    donCuaViec(token, duViec)
      .then(({ id, moi }) => { openDetail(id); if (moi) { load(); nhacHopThu(); } })
      .catch((e) => { setErr(String(e?.message ?? e)); nhacHopThu(); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, duViec]);
  // Đơn đang mở là đơn của việc: dải việc nằm trong ngăn, không thì nằm trên danh sách.
  const viecTrongNgan = !!duViec && !!selected && selected.quotation_id === duViec.item.source.id;
  const roiViec = () => { setSelected(null); viec.bo(); navigate?.("cong-viec"); };
  const daiViec = <DaiViec viec={viec} toiId={user?.id ?? null} onMo={navigate} />;
  const nutTra = token && duViec?.actions.giveBack
    ? <div className="dv-chan"><NutTraViec token={token} viec={viec} onXong={roiViec} /></div>
    : null;

  // Cột ngày thứ hai theo mốc kỳ: Ngày tạo / Ngày chốt (mốc "Ngày giao hẹn" đã có cột Hẹn giao).
  const mocNgay = locMan.ky.moc === "chot" ? "chot" : "tao";
  const cotHien = luoi.rongHien(luoi.xep(cotDs).filter((c) => !luoi.an.has(c.key)).map((c) =>
    c.key === "ngay" && mocNgay === "chot" ? { ...c, label: "Ngày chốt", sx: "ordered_at" } : c));
  const viTriGia = cotHien.findIndex((c) => c.key === "gia");
  const muc = TABS.map((t) => ({ key: t.id, label: t.label, count: stats?.[t.countKey], mau: MAU_TAB[t.id] }));

  // Tạo đơn thương mại mở TRANG riêng thay cho danh sách (phương án C, 09/11/2026).
  if (taoTM || suaTM) {
    const dong = () => { setTaoTM(false); setSuaTM(null); setTuBaoGia(null); };
    return (
      <TaoDonThuongMai order={suaTM ?? undefined} tuBaoGia={suaTM ? undefined : tuBaoGia ?? undefined}
        onClose={dong} onDoDang={load} navigate={navigate}
        onSaved={(d) => { dong(); setSelected(d); load(); }} />
    );
  }

  return (
    <main className="dhb-container lds">
      {/* Đơn sản xuất chỉ sinh từ Báo giá khi khách đồng ý. Nút duy nhất ở đầu trang là Tạo đơn thương mại,
          và chỉ bản cài bật phân hệ thương mại (In Hà Phương) mới có. */}
      <header className="lds-dau">
        <h1 className="lds-dau__ten">
          {loaiMan === "thuong_mai" ? "Đơn hàng thương mại" : loaiMan ? "Đơn hàng sản xuất" : "Đơn hàng bán"}
        </h1>
        {coThuongMai && (
          <div className="lds-dau__nut">
            <Button variant="accent" onClick={() => setTaoTM(true)}>
              <Plus size={15} /> Tạo đơn thương mại
            </Button>
          </div>
        )}
      </header>

      {err && <div className="banner banner--error" role="alert">{err}</div>}

      {!viecTrongNgan && (viec.du || viec.loi) && <>{daiViec}{nutTra}</>}

      <section className="lds-loc">
        <LocNhanhTrangThai muc={muc} dang={tab} onChon={setTab} />
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={q} onChange={setQ} placeholder={coLienHe ? "Tìm mã đơn, khách, PO, hàng, người liên hệ, SĐT" : "Tìm mã đơn, khách, PO, hàng"} ariaLabel="Tìm đơn hàng" />
          <ThanhLoc
            ky={locMan.ky}
            moc={MOC_DH}
            onKy={(ky) => setLocMan({ ...locMan, ky })}
            dieuKien={dieuKien}
            loc={locMan.loc}
            onLoc={(loc) => setLocMan({ ...locMan, loc })}
          />
          <LocNguoiPhuTrach nap={(t) => api.orders.nguoiPhuTrach(t, loaiMan)} value={nguoi} onChange={setNguoi} donVi="đơn" />
          <ChonCot cot={cotDs} {...luoi.chonCot} />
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
                    {c.sx ? <TieuDeSapXep label={c.label} cot={c.sx} sort={sort} onSort={setSort} /> : c.label}
                    {luoi.keo(c.key)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && rows.length === 0 && <EmptyRow colSpan={cotHien.length} trangThai="dang-tai" />}
              {!loading && rows.length === 0 && (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    {coLoc ? "Không có đơn nào khớp điều kiện đang lọc." : "Chưa có đơn hàng."}
                  </td>
                </tr>
              )}
              {rows.map((o) => (
                <tr
                  key={o.id}
                  className="lds-dong"
                  tabIndex={0}
                  onClick={() => openDetail(o.id, o)}
                  onKeyDown={(e) => {
                    if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      openDetail(o.id, o);
                    }
                  }}
                >
                  {cotHien.map((c) => (
                    <ODon key={c.key} cot={c.key} o={o} mocNgay={mocNgay} cg={cachGiao[String(o.id)]} />
                  ))}
                </tr>
              ))}
              {/* Dòng Cộng: Σ giá trị và Σ cọc đã thu của MỌI đơn khớp bộ lọc (máy chủ cộng). */}
              {rows.length > 0 && viTriGia > 0 ? (
                <tr className="lds-cong lds-nhom">
                  <td className="lead" colSpan={viTriGia}>
                    <span className="lds-dinh-trai">Cộng {total.toLocaleString("vi-VN")} đơn</span>
                  </td>
                  {cotHien.slice(viTriGia).map((c) =>
                    c.key === "gia" ? (
                      <td key={c.key} className="n">{soVN(tong.giaTri)}</td>
                    ) : c.key === "coc" ? (
                      <td key={c.key} title="Tổng cọc đã thu">{soVN(tong.coc)}</td>
                    ) : (
                      <td key={c.key} />
                    ),
                  )}
                </tr>
              ) : null}
            </tbody>
          </table>
        </CuonLuoi>
        {!err && total > 0 && (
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
            donVi="đơn"
            ariaLabel="Phân trang đơn hàng bán"
          />
        )}
      </div>

      {selected && (
        <OrderDrawer
          order={selected}
          onSuaHangTM={setSuaTM}
          canUpdate={canUpdate}
          canRecordDeposit={canRecordDeposit}
          onClose={() => {
            setSelected(null);
            setLanCachGiao((x) => x + 1);
            viec.bo();
          }}
          onSaved={(d) => {
            setSelected(d);
            load();
            if (viec.viecId) nhacHopThu();
          }}
          dauPhieu={viecTrongNgan ? daiViec : null}
          chanPhieu={viecTrongNgan ? nutTra : null}
          navigate={navigate}
          eventTick={eventTick}
          len={donKe(-1)}
          xuong={donKe(1)}
        />
      )}
    </main>
  );
}

// --- Lưới danh sách (phương án A, 07/10/2026) --------------------------------------------------
// Thứ tự: Mã, Ngày tạo, Khách, Hàng, PO khách, Giá trị, Trạng thái, rồi các khâu theo luồng (Hẹn giao,
// Cọc, Sản xuất, Giao khách), cuối là Phụ trách.
// Độ rộng mặc định: ngày, tiền, cọc, trạng thái hiện trọn. Tên khách và tên hàng rộng 180px, tối đa hai
// dòng rồi mới cắt ba chấm (rê chuột xem đủ); thiếu chỗ thì lưới cuộn ngang. Hẹn giao và Cọc xếp chữ
// phụ xuống dòng dưới để không phải nới cột.
const COT_DH: (CotLuoi & { w?: number; n?: boolean; sx?: string })[] = [
  { key: "ma", label: "Mã đơn", coDinh: true, w: 108, sx: "order_no" },
  { key: "ngay", label: "Ngày tạo", w: 104, sx: "created_at" },
  { key: "khach", label: "Khách hàng", w: 180 },
  { key: "hang", label: "Hàng", w: 180 },
  // Chỉ bản cài bật `loc_theo_lien_he` (In Hà Phương), ẩn sẵn — bật ở nút Cột.
  { key: "lien_he", label: "Người liên hệ", w: 130 },
  { key: "po", label: "PO khách", w: 118 },
  { key: "gia", label: "Giá trị", w: 110, n: true },
  { key: "tt", label: "Trạng thái", w: 96, sx: "status" },
  { key: "hen", label: "Hẹn giao", w: 100, sx: "delivery_committed_date" },
  { key: "coc", label: "Cọc", w: 110 },
  { key: "giao", label: "Giao khách", w: 132 },
  // Chỉ bản cài bật giao hàng kiểu Hà Phương (`giao_hang_hp`) — bản khác lọc cột này đi.
  { key: "cach_giao", label: "Cách giao", w: 130 },
  { key: "nguoi_giao", label: "Người giao", w: 130 },
  { key: "nv", label: "Phụ trách", w: 80 },
];

/** Độ rộng riêng của danh sách Đơn hàng thương mại; tên khách và hàng giữ 180px, thiếu chỗ thì cuộn ngang. */
const W_TM: Record<string, number> = {
  ma: 75, ngay: 105, khach: 180, hang: 180, gia: 124, tt: 95, coc: 150, cach_giao: 135, nguoi_giao: 105, nv: 85,
};

// Chấm màu hàng lọc nhanh = sắc chip trạng thái trên dòng.
const MAU_TAB: Record<string, MauTT | undefined> = {
  draft: "slate",
  san_sang: "cham",
  cho_coc: "vang",
  ordered: "xanh",
  hoan_tat: "la",
  cancelled: "xam",
};

/** Trạng thái trên dòng: đơn đã chốt tách thêm "Chờ cọc" (chưa xuống sản xuất) và "Hoàn tất". */
function trangThaiDong(o: OrderRow): { nhan: string; mau: MauTT } {
  if (o.status === "ordered") {
    if (o.dang_cho.length === 1 && o.dang_cho[0] === "xong") return { nhan: "Hoàn tất", mau: "la" };
    // Đơn thương mại không xuống sản xuất: chưa phát hành không có nghĩa là chờ cọc.
    if (!o.san_xuat_released_at && o.source_type !== "thuong_mai") return { nhan: "Chờ cọc", mau: "vang" };
    return { nhan: "Đã chốt", mau: "xanh" };
  }
  if (o.status === "draft") return { nhan: "Nháp", mau: "slate" };
  if (o.status === "cancelled") return { nhan: "Hủy", mau: "xam" };
  return { nhan: STATUS_META[o.status]?.label ?? o.status, mau: "cam" };
}

/** Còn bao nhiêu ngày tới hẹn giao — chỉ đơn đã chốt, chưa giao đủ. Không kết luận "trễ". */
function conNgayGiao(o: OrderRow): number | null {
  if (o.status !== "ordered" || !o.delivery_committed_date) return null;
  if (o.san_xuat_mon.length > 0 && o.san_xuat_mon.every((m) => m.khach_nhan_du ?? m.da_giao >= m.dat)) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const d = new Date(`${o.delivery_committed_date}T00:00:00`);
  const days = Math.round((d.getTime() - today.getTime()) / 86_400_000);
  return days < 0 ? null : days;
}

function ODon({ cot, o, mocNgay, cg }: { cot: string; o: OrderRow; mocNgay: "tao" | "chot"; cg?: CachGiaoRow }) {
  const mu = <span className="lds-mu3">—</span>;
  switch (cot) {
    case "ma":
      return (
        <td className="dhb-ma" title={o.quotation_code ? `Từ báo giá ${o.quotation_code}` : undefined}>
          {o.order_no}
          {o.is_rush ? <span className="lds-tag lds-do">Gấp</span> : null}
        </td>
      );
    case "ngay":
      return <td>{ngayVN(mocNgay === "chot" ? o.ordered_at : o.created_at)}</td>;
    case "khach":
      return o.customer_name ? <OXuong title={o.customer_name}>{tenKhachGon(o.customer_name)}</OXuong> : <td>{mu}</td>;
    case "hang":
      return (
        <OXuong
          title={o.first_line_desc ?? undefined}
          kem={o.line_count > 1 ? <span className="lds-tag">+{o.line_count - 1}</span> : null}
        >
          {o.first_line_desc ?? mu}
        </OXuong>
      );
    case "lien_he":
      return o.lien_he_ten || o.lien_he_sdt ? (
        <td className="lds-xuong" title={[o.lien_he_ten, o.lien_he_sdt].filter(Boolean).join(" - ")}>
          <span className={o.lien_he_sdt ? "lds-1d" : "lds-2d"}>{o.lien_he_ten ?? mu}</span>
          {o.lien_he_sdt ? <span className="lds-u2">{o.lien_he_sdt}</span> : null}
        </td>
      ) : <td>{mu}</td>;
    case "po":
      return <OXuong className="dhb-po" title={o.customer_po_no ?? undefined}>{o.customer_po_no ?? mu}</OXuong>;
    case "gia":
      return <td className="n">{soVN(o.total_with_vat)}</td>;
    case "tt": {
      const t = trangThaiDong(o);
      return <td><ChipTT mau={t.mau}>{t.nhan}</ChipTT></td>;
    }
    case "hen": {
      const con = conNgayGiao(o);
      return (
        <td>
          {con != null ? (
            <span className="dhb-hai">
              <span>{ngayVN(o.delivery_committed_date)}</span>
              <span className={`dhb-hai__phu${con <= 3 ? " lds-cam" : ""}`}>{con === 0 ? "hôm nay" : `còn ${con} ngày`}</span>
            </span>
          ) : o.delivery_committed_date ? ngayVN(o.delivery_committed_date) : mu}
        </td>
      );
    }
    case "coc": {
      // Đơn huỷ: tiền khách còn giữ (cọc + tiền hoá đơn đã huỷ, 17/10/2026) là việc kế toán phải trả —
      // nói thẳng ra, không "Đủ cọc".
      if (o.status === "cancelled") {
        const daNhan = o.tien_khach_da_nhan ?? o.deposit_received;
        const conGiu = o.tien_khach_con_giu ?? 0;
        if (conGiu > 0) {
          return <td title={`Đã nhận ${vnd(daNhan)}`}>
              <span className="dhb-hai"><ChipTT mau="cam" vuong>Còn giữ</ChipTT><span className="dhb-hai__phu">{soVN(conGiu)}</span></span>
            </td>;
        }
        return <td>{daNhan > 0 ? <span className="lds-mu3">Đã trả lại</span> : <span className="lds-mu3">Không cọc</span>}</td>;
      }
      if (!o.deposit_required) return <td>{o.status === "draft" ? mu : <span className="lds-mu3">Không cọc</span>}</td>;
      return o.deposit_ok ? (
        <td title={`Đã thu ${vnd(o.deposit_received)}`}><ChipTT mau="la" vuong>Đủ cọc</ChipTT></td>
      ) : (
        <td title={`Cần cọc ${vnd(o.deposit_required)}`}>
          <span className="dhb-hai">
            <span className="lds-vang">{soVN(o.deposit_received)}</span>
            <span className="dhb-hai__phu">/ {soVN(o.deposit_required)}</span>
          </span>
        </td>
      );
    }
    case "giao": {
      // Giao khách: suy từ số đã giao của từng mặt hàng (cùng nguồn với tiến độ đơn).
      if (o.status !== "ordered" || !o.san_xuat_released_at || o.san_xuat_mon.length === 0) return <td>{mu}</td>;
      const du = o.san_xuat_mon.every((m) => m.khach_nhan_du ?? m.da_giao >= m.dat);
      const mot = o.san_xuat_mon.some((m) => m.da_giao > 0);
      return (
        <td>
          <ChipTT vuong mau={du ? "la" : mot ? "cyan" : "slate"}>{du ? "Khách đã nhận" : mot ? "Giao một phần" : "Chưa giao"}</ChipTT>
        </td>
      );
    }
    case "cach_giao": {
      if (!cg) return <td>{mu}</td>;
      return <td title={cg.ma_lan_xuat ? `Lần xuất ${cg.ma_lan_xuat}` : undefined}>{nhanCachGiao(cg).chinh}</td>;
    }
    case "nguoi_giao": {
      // Nhân viên giao (giao nội bộ) hoặc đơn vị vận chuyển (thuê ngoài) của lần xuất gần nhất.
      const phu = cg ? nhanCachGiao(cg).phu : null;
      return phu ? <OXuong title={phu}>{phu}</OXuong> : <td>{mu}</td>;
    }
    case "nv":
      return <OXuong title={o.sale_name ?? undefined}>{o.sale_name ? tenGoi(o.sale_name) : mu}</OXuong>;
    default:
      return <td />;
  }
}

export function OrderDrawer({
  order, canUpdate, canRecordDeposit, onClose, onSaved, navigate,
  eventTick, onSuaHangTM, dauPhieu, chanPhieu, len, xuong,
}: {
  /** Mở đơn đứng trước / sau trên lưới (nút ↑ ↓ của vỏ ngăn). */
  len?: () => void;
  xuong?: () => void;
  order: OrderDetail;
  /** Dải việc và nút trả lại khi đơn mở từ một việc được giao. */
  dauPhieu?: React.ReactNode;
  chanPhieu?: React.ReactNode;
  /** Đơn thương mại: "Sửa" mở trang Tạo đơn thương mại thay cho hộp nhỏ. */
  onSuaHangTM?: (d: OrderDetail) => void;
  canUpdate: boolean;
  canRecordDeposit: boolean;
  onClose: () => void;
  onSaved: (d: OrderDetail) => void;
  navigate?: (id: string, params?: Record<string, unknown>) => void;
  eventTick?: number;
}) {
  const { token } = useAuth();
  const can = useCan();
  const tatGiao = useTat()("giao_hang");
  const coPhieu = tatGiao;
  const boKcs = useTat()("kcs");
  const coCachGiao = !useTat()("giao_hang_hp");
  // Đơn thương mại (chỉ In Hà Phương): không sản xuất, không giao hàng — chặng Xuất hàng đọc lượt xuất.
  const laTM = order.source_type === "thuong_mai";
  const tenMan = tenManDon(order.source_type, !useTat()("thuong_mai"));
  const xh = useXuatHangTM(order, eventTick);
  const [editing, setEditing] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  // In phiếu xuất kho bán hàng / 02-VT theo MỘT yêu cầu, sau khi kho ghi sổ (13/10/2026). Nút "Xem
  // bản in" cả đơn ở đầu ngăn đã gỡ (13/10/2026) — giấy tờ in theo từng lần xuất.
  const [inYc, setInYc] = useState<DonTienDoYeuCau | null>(null);
  // Đơn đã huỷ còn tiền khách: nút trả lại = lập phiếu chi trả lại tiền cho khách (12/10/2026). Từ
  // 17/10/2026 tiền còn giữ gồm cả tiền đã thu của hoá đơn đã huỷ — số do máy chủ tính, cùng hàng
  // "Chờ trả lại khách" của Phiếu chi.
  const [traCoc, setTraCoc] = useState(false);
  const cocConGiu = order.tien_khach_con_giu ?? 0;
  const tienDaNhan = order.tien_khach_da_nhan ?? order.deposit_received;
  const coTienHd = tienDaNhan > order.deposit_received;
  // Đơn đã chốt: Kinh doanh thôi thao tác. Lưu ý sản xuất và Hủy đơn đi ô riêng, Xuất hàng đi ô Xuất hàng
  // (24/12/2026). Đơn thương mại theo đúng luật đó, ở dòng quyền của nó (26/12/2026).
  const suaDaChot = can(laTM ? "don_ban_thuong_mai" : "don_hang_ban", "approve_exception");
  const canCancel = duocHuyDon(order.status, canUpdate, suaDaChot);

  async function upConsent(f: File) { if (token) onSaved(await api.orders.uploadConsent(token, order.id, f)); }
  async function delConsent(aid: number) { if (token) onSaved(await api.orders.deleteConsent(token, order.id, aid)); }
  const [acts, setActs] = useState<{ at: string; actor_name: string | null; action: string; detail: string }[]>([]);
  const isDraft = order.status === "draft";
  const [drawerTab, setDrawerTab] = useState<"overview" | "commercial" | "files" | "history">("overview");
  // Tiền chiết khấu (hoàn lại khách) và kê (cộng sau giá bán, chi lại sau khi khách trả đủ) đều nằm
  // trong thành tiền: tổng đơn, và ô từng dòng / cụm ("—" khi không có).
  const tongCk = order.lines.reduce((t, l) => t + (l.chiet_khau ?? 0), 0);
  const tongKe = order.lines.reduce((t, l) => t + (l.ke_gia ?? 0), 0);
  const ckDong = (ds: { chiet_khau?: number | null }[]) => {
    const t = ds.reduce((x, l) => x + (l.chiet_khau ?? 0), 0);
    return t > 0 ? soVN(t) : "—";
  };
  // Đơn thương mại (chỉ In Hà Phương, 18/11/2026): cột CK là CK % trừ thẳng vào thành tiền dòng, khác chiết
  // khấu hoàn lại khách của đơn sản xuất. Tiền đã trừ = SL × đơn giá − thành tiền.
  // CK gõ theo số tiền (19/11/2026) thì cột hiện số tiền, gõ theo % thì hiện %.
  const ckPct = (ds: { ck_pct?: number | null; ck_tien?: number | null }[]) =>
    ds.length !== 1 ? "—" : ds[0].ck_tien ? soVN(ds[0].ck_tien)
      : ds[0].ck_pct ? `${Number(ds[0].ck_pct).toLocaleString("vi-VN")}%` : "—";
  const tienCkTM = laTM ? order.lines.reduce((t, l) => t + ((l.ck_pct || l.ck_tien) && l.unit_price_snapshot != null && l.line_total != null
    ? l.unit_price_snapshot * l.qty - l.line_total : 0), 0) : 0;
  const keDong = (ds: { ke_gia?: number | null }[]) => {
    const t = ds.reduce((x, l) => x + (l.ke_gia ?? 0), 0);
    return t > 0 ? soVN(t) : "—";
  };

  const isChotDone = order.status === "ordered" || order.ordered_at != null;
  // Vòng đời: CHỐT (thông tin) → CỌC (kế toán thu, SAU chốt) → SẢN XUẤT. Cọc 'xong' = đã chốt VÀ
  // (không cần cọc HOẶC thu đủ). Trước chốt → cọc chưa tới lượt.
  const noDeposit = order.deposit_required <= 0;
  const isCocDone = isChotDone && order.deposit_ok;
  const remaining = Math.max(0, order.deposit_required - order.deposit_received);

  // Bước Sản xuất — đọc LỆNH THẬT của bàn Kế hoạch SX (`/api/lsx`). Chưa chuyển → chờ kế hoạch lên
  // lệnh → đang chạy. "Xong" thuộc pha THỰC THI (nhập kho thành phẩm) — chưa dựng nên luôn false,
  // đừng suy ra từ trạng thái lệnh ở lát này.
  const [lenhs, setLenhs] = useState<LsxListItem[]>([]);
  const xemLenh = can("san_xuat", "read");
  useEffect(() => {
    if (!token || !xemLenh || order.status !== "ordered" || !order.san_xuat_released_at) {
      setLenhs([]);
      return;
    }
    (layLenhNapTruoc(order.id) || api.lsx.list(token, { order_id: order.id }))
      .then((r) => setLenhs(r.items)).catch(() => setLenhs([]));
  }, [token, xemLenh, order.id, order.status, order.san_xuat_released_at]);
  const sxReleased = !!order.san_xuat_released_at;
  // Tiến độ SX (gồm cả nhập kho) → Giao do máy chủ gộp theo sản phẩm (`/orders/{id}/tien-do`), tự tươi qua SSE.
  const { td, taiLai: taiTienDo } = useTienDoDon(order.id, order.status !== "draft" && !laTM, eventTick);
  const tt = tomTatTienDo(td);
  // Lệnh xong hết = MỌI lệnh của đơn xong VÀ không còn món nào thiếu nguồn (không lệnh mà tồn kho
  // không đủ) — thiếu một món là chưa thể xong, dù các lệnh đã chạy hết.
  const thieuNguon = tt.thieuNguon.length;
  const lenhXongHet = td != null && td.cum.length > 0 && thieuNguon === 0 && (tt.coLenh ? tt.sxXong : sxReleased);
  // Bước "Nhập kho" riêng ĐÃ GỘP vào Sản xuất (05/10/2026): Sản xuất chỉ XONG khi mọi sản phẩm đã
  // đủ hàng trong kho (kho nhận đủ thành phẩm KCS gửi sang, hoặc tồn kho gánh đủ).
  const khoDone = td != null && tt.khoXong;
  const sxDone = laTM || (lenhXongHet && khoDone);
  const giaoDone = laTM ? xh.xong : td != null && tt.giaoXong;
  // #54: không xem được lệnh thì `lenhs` rỗng — lấy "có lệnh" theo tiến độ máy chủ gộp.
  const sxState = trangThaiSanXuat(sxReleased, lenhs.length, tt.coLenh);
  // Món có lệnh đã đóng hết mà hàng chưa đủ (máy chủ chốt `o = dong_thieu`) — không còn "đang chạy".
  const soMonDongThieu = (td?.cum ?? []).filter((c) => c.o === "dong_thieu").length;
  // Chỉ BÁO thiếu nguồn khi Kế hoạch đã bắt đầu lên lệnh: trước đó mọi món đều chưa có lệnh, báo
  // "4 món chưa có nguồn" lúc vừa chuyển xuống chỉ là báo động giả.
  const baoThieuNguon = sxState === "chay" && thieuNguon > 0;
  // Chữ phụ dưới tên chặng Sản xuất: thiếu nguồn được ưu tiên báo; còn lại nói kho đã đủ mấy món —
  // nhập kho là khâu cuối của sản xuất nên "kho đủ" chính là thước đo sản xuất xong.
  const sxText = order.status === "cancelled" ? "đơn đã hủy"
    : !isChotDone ? "—"
    : !sxReleased ? "chưa chuyển"
    : sxDone ? "xong"
    : baoThieuNguon ? `${thieuNguon} món chưa có nguồn`
    : sxState === "cho_kh" ? "chờ lệnh"
    : soMonDongThieu > 0 ? `${boKcs ? "làm thiếu" : "đóng thiếu"} ${soMonDongThieu} món`
    : td ? `kho đủ ${tt.soMonDuHang}/${tt.soMon} món` : "…";
  const soMonGiaoDu = (td?.cum ?? []).filter((c) => c.khach_nhan_du ?? c.da_giao >= c.dat).length;
  const ngayNgan = (v: string | null | undefined) => fmtDate(v ?? null).replace(/\/\d{4}$/, "");
  const giaoSub = !isChotDone ? "—"
    : laTM ? (giaoDone ? "đã xuất đủ" : xh.conTong == null ? "…"
      // Đã gửi hết sang kho nhưng kho chưa xuất thì không còn số "chưa xuất" để nói.
      : xh.conTong > 0 ? `còn ${soVN(xh.conTong)} chưa xuất` : "chờ kho xuất")
    : giaoDone ? "đã giao đủ"
    : td && tt.giaoPct > 0 ? `đủ ${soMonGiaoDu}/${tt.soMon} món`
    // Chỉ toàn phiếu giao hàng thì nói "chờ kho"; còn lần kiểu cũ thì giữ chữ "mở".
    : tt.soYeuCauMo > 0 ? `${nhanDangMo(tt.yeuCauMo, coPhieu, tatGiao ? "lần xuất" : "yêu cầu")} ${
      coPhieu && tt.yeuCauMo.every((y) => y.phieu_giao_hang_id != null) ? "chờ kho" : "mở"}`
    : order.delivery_committed_date ? `hạn ${ngayNgan(order.delivery_committed_date)}` : "—";

  const chotSub = order.status === "cancelled" ? "đã hủy"
    : isChotDone ? ngayNgan(order.ordered_at ?? order.created_at) : "chưa chốt";
  // Đơn thương mại: chặng Cọc thành "Thu tiền", đối chiếu cả đơn (docs/design-hang-thuong-mai-ha-phuong.md §6).
  const tmTong = order.total_with_vat ?? 0;
  const tmDaThu = order.tm_da_thu ?? 0;
  const tmThieu = Math.max(0, tmTong - tmDaThu);
  const cocText = !isChotDone ? "chưa tới"
    : laTM ? (tmThieu === 0 ? "đã thu đủ" : tmDaThu > 0 ? `thiếu ${soVN(tmThieu)}` : "chưa thu")
    : noDeposit ? "không cần" : order.deposit_ok ? "đủ" : "chờ cọc";
  // Dải tiến độ còn bốn chặng (Chốt, Cọc, Sản xuất, Giao): hóa đơn ghi và xem ở module Hóa đơn bán
  // (04/12/2026), ngăn đơn không còn chặng Hóa đơn.
  const [activeStep, setActiveStep] = useState<"coc" | "chot" | "sanxuat" | "giao">("coc");
  const buocDang: typeof activeStep | null = order.status === "cancelled" ? null
    : !isChotDone ? "chot" : !isCocDone ? "coc" : !sxDone ? "sanxuat"
    : !giaoDone ? "giao" : null;
  const viec = laTM ? null : viecTiepTheo({
    trangThai: order.status,
    canCoc: !noDeposit,
    duCoc: order.deposit_ok,
    thieuCoc: remaining,
    chuyenSxLuc: order.san_xuat_released_at,
    gap: order.is_rush,
    hanGiao: order.delivery_committed_date,
    td,
    xuat: tatGiao,
    phieu: coPhieu,
    boKcs,
  });
  const khungO = (k: typeof activeStep) => `dhb__chang-o${activeStep === k ? " is-mo" : ""}`;
  const CHANG: { k: typeof activeStep; nhan: string; sub: string; xong: boolean; canhBao?: boolean }[] = [
    { k: "chot", nhan: "Chốt", sub: chotSub, xong: isChotDone },
    { k: "coc", nhan: laTM ? "Thu tiền" : "Cọc", sub: cocText, xong: laTM ? isChotDone && tmThieu === 0 : isCocDone },
    ...(laTM ? [] : [{ k: "sanxuat" as const, nhan: "Sản xuất", sub: sxText, xong: sxDone, canhBao: baoThieuNguon && order.status !== "cancelled" }]),
    { k: "giao", nhan: laTM ? "Xuất hàng" : "Giao", sub: giaoSub, xong: giaoDone },
  ];

  // Nạp lại mỗi khi đơn đổi (Lưu, chốt, cọc… trả về đơn mới — lỗi #64). Chỉ lần đầu lấy lời gọi bắn
  // sẵn lúc bấm mở đơn; các lần sau phải hỏi lại, bản bắn sẵn là nhật ký TRƯỚC thao tác.
  const nkLan = useRef(0);
  useEffect(() => {
    if (!token) return;
    const dau = nkLan.current++ === 0;
    ((dau && layNhatKyNapTruoc(order.id)) || api.orders.activity(token, order.id))
      .then((r) => setActs(r.items)).catch(() => {});
  }, [token, order]);

  useEffect(() => {
    // Đơn hủy → dừng chuỗi tại "Chốt" (đã có khối lý-do-hủy riêng), đừng để mặc định trôi
    // xuống bước sau như thể lệnh còn đang chờ xử lý.
    const defaultStep = order.status === "cancelled"
      ? "chot"
      : !isChotDone ? "chot" : !isCocDone ? "coc" : !sxDone ? "sanxuat"
      : "giao";
    setActiveStep(defaultStep);
    // Chỉ chọn bước mặc định khi MỞ đơn / đổi trạng thái / tiến độ vừa tải xong — SSE tự tươi
    // không được giật bước người dùng đang xem.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order.id, order.status, isChotDone, isCocDone, td != null]);

  // Ngăn đơn làm lại theo khuôn Shopify (12/10/2026, mockup docs/mockups/ngan-don-hang-ban-3-phuong-an.html,
  // nút "A bản 3"): tab Tổng quan hai cột — trái thẻ Tiến độ + thẻ chặng đang chọn, phải ba thẻ thuộc
  // tính đơn. Mỗi thẻ chặng CHỈ nói chuyện của chặng đó; mỗi thông tin nằm đúng một chỗ: hạn giao ở
  // dòng việc tiếp theo, ngày chốt ở thẻ Chốt, người phụ trách ở đầu ngăn, báo giá nguồn ở thẻ Đơn hàng.
  const soNgayHen = order.delivery_committed_date && order.ordered_at
    ? Math.round((Date.parse(order.delivery_committed_date.slice(0, 10)) - Date.parse(ngayCuaMoc(order.ordered_at))) / 86_400_000)
    : null;
  const phieuCuoi = order.deposits.length > 0
    ? order.deposits.reduce((a, d) => (d.created_at > a.created_at ? d : a))
    : null;
  // Hộp đang mở giữ phím Esc: chưa gõ gì thì đóng hộp, đã gõ thì hỏi. Bắt ở pha capture để vỏ ngăn bỏ qua.
  const [daGo, setDaGo] = useState(false);
  const [hoiBo, setHoiBo] = useState(false);
  const dongHop = () => {
    setEditing(false);
    setCancelling(false);
    setTraCoc(false);
    setInYc(null);
    setDaGo(false);
    setHoiBo(false);
  };
  useEffect(() => {
    if (!(editing || cancelling || traCoc || inYc != null)) {
      setDaGo(false);
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || document.querySelector(".cdlg-overlay")) return;
      e.preventDefault();
      if (daGo) setHoiBo(true);
      else dongHop();
    };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  });
  const moBaoGia = () => navigate?.(laTM ? "bao-gia-thuong-mai" : "bao-gia", { openQuoteId: order.quotation_id });

  return (
    <>
      <NganPhai
        duongDan={tenMan}
        tieuDe={order.order_no}
        the={<><StatusBadge status={order.status} /><RowFlags o={order} /></>}
        hanhDong={<>
          {isDraft && canUpdate && (
            <button className="btn btn--secondary" style={{ height: 32 }} onClick={() => (laTM && onSuaHangTM ? onSuaHangTM(order) : setEditing(true))}>Sửa</button>
          )}
          {canCancel && (
            <button className="btn btn--secondary" style={{ height: 32 }} onClick={() => setCancelling(true)}>Hủy đơn</button>
          )}
        </>}
        phuDe={<div className="dhb__drawer-cust">
          <span className="dhb__drawer-khach">{order.customer_name ?? "—"}</span>
          {order.sale_name && <span>{order.sale_name} phụ trách</span>}
        </div>}
        tabs={([
          ["overview", "Tổng quan", null],
          ["commercial", "Hàng hoá", order.lines.length],
          ["files", "Tệp đính kèm", order.consent_attachments.length],
          ["history", "Nhật ký", acts.length],
        ] as const).map(([id, nhan, dem]) => ({ id, nhan, dem: dem ?? undefined }))}
        tab={drawerTab}
        onTab={(k) => setDrawerTab(k as typeof drawerTab)}
        len={len}
        xuong={xuong}
        chan={chanPhieu || undefined}
        onDong={onClose}
        lop="dhb__ngan"
      >
        {dauPhieu}

        <div className="dhb__drawer-body">
          {drawerTab === "overview" && (
            <div className="dhb__tq">
              <div className="dhb__tq-trai">
                <section className="dhb__the">
                  <div className="dhb__the-than dhb__the-than--tien-do">
                    {/* Thanh chặng (khuôn Atlassian progress tracker): mỗi chặng một chấm, đoạn nối hai chấm
                        xanh khi chặng bên trái đã xong. Số cột theo số chặng thật. Bấm chặng để xem thẻ. */}
                    <div className="dhb__path" role="tablist" aria-label="Các chặng của đơn"
                      style={{ "--so-chang": CHANG.length } as CSSProperties}>
                      <span className="dhb__path-truc" aria-hidden="true">
                        {CHANG.slice(0, -1).map((c) => (
                          <i key={c.k} className={c.xong && order.status !== "cancelled" ? "is-xong" : undefined} />
                        ))}
                      </span>
                      {CHANG.map((c) => {
                        const dang = c.k === buocDang;
                        // Giao đã có phần trong lúc Sản xuất chưa xong ⇒ "dở dang song song".
                        const doDang = !c.xong && !dang && c.k === "giao" && td != null && tt.giaoPct > 0;
                        return (
                          <button key={c.k} type="button" role="tab" aria-selected={activeStep === c.k}
                            aria-label={`${c.nhan}: ${c.sub}`}
                            className={`dhb__path-buoc${c.xong ? " is-done" : dang ? " is-dang" : doDang ? " is-do" : ""}${activeStep === c.k ? " is-selected" : ""}`}
                            onClick={() => setActiveStep(c.k)}>
                            <span className="dhb__path-cham">
                              {c.xong && <Icon name="check" size={10} />}
                            </span>
                            <span className="dhb__path-o">
                              <b>{c.nhan}</b>
                              <small className={c.canhBao ? "is-warn" : undefined}>{c.sub}</small>
                            </span>
                          </button>
                        );
                      })}
                    </div>

                    {/* Dòng việc tiếp theo: trái là đơn đang chờ ai làm gì, phải là hạn giao + số ngày còn
                        lại — hạn giao chỉ nói ở đây. */}
                    {viec && (() => {
                      const theHan = viec.the.find((t) => t.loai === "han");
                      const theKhac = viec.the.filter((t) => t.loai !== "han");
                      const coHan = order.delivery_committed_date && order.status !== "cancelled";
                      return (
                        <div className="dhb__viec">
                          <div className="dhb__viec-chu">
                            {viec.cau && <span className="dhb__viec-cau">{viec.cau}</span>}
                            {theKhac.length > 0 && (
                              <span className="dhb__viec-the">
                                {theKhac.map((t) => (
                                  <span key={t.nhan} className={`dhb__sx-tag${t.tone ? ` dhb__sx-tag--${t.tone}` : ""}`}>{t.nhan}</span>
                                ))}
                              </span>
                            )}
                            {viec.nut && viec.nut.toi !== "hoadon" && viec.nut.toi !== activeStep && (
                              <Button variant="secondary" className="dhb__viec-nut"
                                onClick={() => setActiveStep(viec.nut!.toi as typeof activeStep)}>
                                {viec.nut.nhan}
                              </Button>
                            )}
                            {/* Hóa đơn của đơn xem ở module Hóa đơn bán, lọc sẵn theo đơn này. */}
                            {viec.nut?.toi === "hoadon" && navigate && can("hoa_don_ban", "read") && (
                              <Button variant="secondary" className="dhb__viec-nut"
                                onClick={() => navigate("ke-toan-hoa-don-ban", {
                                  locHoaDonBanDon: { id: order.id, ma: order.order_no },
                                })}>
                                {viec.nut.nhan}
                              </Button>
                            )}
                          </div>
                          {coHan && (
                            <div className="dhb__viec-han">
                              <small>Hạn giao cam kết</small>
                              <span className="dhb__mono">{fmtDate(order.delivery_committed_date)}</span>
                              {theHan
                                ? <em className={theHan.tone ? `is-${theHan.tone}` : undefined}>{theHan.nhan.replace(" tới hạn giao", "")}</em>
                                : giaoDone ? <em>đã giao đủ</em> : null}
                            </div>
                          )}
                        </div>
                      );
                    })()}
                  </div>
                </section>

                {/* Thẻ chặng: chỉ thẻ đang chọn hiện (ẩn bằng CSS để form đang gõ dở không mất khi đổi chặng). */}
                <div className={khungO("chot")}>
                  <TheChang tieuDe="Chốt đơn">
                    {isDraft ? (
                      // Chốt đơn đi theo quyền SỬA đơn (05/10/2026) — không có ô quyền riêng, khớp máy chủ.
                      <div className="dhb__the-than">
                        <ConfirmPanel order={order} canManage={canUpdate} canExtend={canUpdate} onSaved={onSaved} />
                      </div>
                    ) : order.status === "ordered" ? (
                      <>
                        <TomTat d={[
                          { nhan: "Chốt lúc", so: fmtDateTime(order.ordered_at) },
                          ...(order.ordered_by_name ? [{ nhan: "Người chốt", so: order.ordered_by_name }] : []),
                          { nhan: "Giá trị chốt", dien: "gồm VAT", so: soVN(order.total_with_vat) },
                          ...(soNgayHen != null ? [{ nhan: "Thời gian giao đã hẹn", dien: "tính từ lúc chốt", so: `${soNgayHen} ngày` }] : []),
                        ]} />
                        <ChanKhung chu="Đã chốt nên hàng hoá và giá không sửa được nữa." />
                      </>
                    ) : order.status === "cancelled" ? (
                      <>
                        <TomTat d={[
                          { nhan: "Lý do hủy", so: order.cancel_reason ?? "—" },
                          ...(order.cancel_fault ? [{ nhan: "Lỗi tại", so: order.cancel_fault === "khach" ? "Khách hàng" : "Xưởng in" }] : []),
                          ...(tienDaNhan > 0 ? [
                            { nhan: coTienHd ? "Tiền khách đã đưa" : "Cọc đã nhận", dien: coTienHd ? "cọc và hóa đơn đã hủy" : undefined, so: soVN(tienDaNhan) },
                            ...(order.deposit_refunded > 0 ? [{ nhan: "Đã trả lại", so: soVN(order.deposit_refunded) }] : []),
                            { nhan: "Còn giữ", so: soVN(cocConGiu), tong: true, tone: cocConGiu > 0 ? "chu" as const : undefined },
                          ] : []),
                        ]} />
                        {cocConGiu > 0 && order.customer_id != null && can("phieu_chi", "create") && (
                          <ChanKhung chu={coTienHd ? "Đơn đã hủy nhưng còn giữ tiền của khách." : "Đơn đã hủy nhưng còn giữ cọc của khách."}>
                            <button type="button" className="btn" onClick={() => setTraCoc(true)}>{coTienHd ? "Trả lại tiền khách" : "Trả lại cọc"}</button>
                          </ChanKhung>
                        )}
                      </>
                    ) : null}
                  </TheChang>
                </div>

                <div className={khungO("coc")}>
                  <TheChang tieuDe={laTM ? "Thu tiền" : "Cọc"}>
                    {laTM && isChotDone ? (
                      <>
                        <TomTat d={[
                          { nhan: "Tổng đơn gồm VAT", so: soVN(tmTong) },
                          ...(order.deposit_required > 0 ? [{ nhan: "Cọc quy định", so: soVN(order.deposit_required) }] : []),
                          ...order.deposits.map((d) => ({
                            khoa: `pt-${d.id}`,
                            nhan: can("phieu_thu", "read") ? (
                              <button type="button" className="dhb__td-link" title="Mở phiếu thu này bên Kế toán"
                                onClick={() => navigate?.("ke-toan-phieu-thu", { focusReceiptQuery: d.code })}>
                                {d.doc_no ?? d.code}
                              </button>
                            ) : (d.doc_no ?? d.code),
                            dien: `${RECEIPT_METHOD_LABELS[d.receipt_method] ?? d.receipt_method} lúc ${fmtDateTime(d.created_at)}`
                              + (d.gop && d.tong_phieu ? ` phiếu gộp ${soVN(d.tong_phieu)}` : ""),
                            so: soVN(d.amount),
                          })),
                          ...(tmDaThu > order.deposit_received
                            ? [{ nhan: "Thu theo hóa đơn", dien: "xem ở Hóa đơn bán", so: soVN(tmDaThu - order.deposit_received) }] : []),
                          { nhan: "Đã thu", so: soVN(tmDaThu), tong: true },
                          { nhan: "Còn thiếu", so: soVN(tmThieu), tone: tmThieu > 0 ? "chu" : undefined },
                        ]} />
                        <ChanKhung chu={order.status === "cancelled" ? "Đơn đã hủy."
                          : tmThieu === 0 ? "Khách đã trả đủ tiền của đơn."
                          : canRecordDeposit ? "Khách trả thêm thì lập phiếu thu ở đây." : "Chờ kế toán thu tiền."}>
                          {order.status === "ordered" && tmThieu > 0 && canRecordDeposit && (
                            <DepositForm order={order} onSaved={onSaved} thuTien={{ tong: tmTong, daThu: tmDaThu }} />
                          )}
                        </ChanKhung>
                      </>
                    ) : !isChotDone ? (
                      <ChanKhung chu="Đơn phải chốt trước, sau chốt kế toán thu cọc ở đây." />
                    ) : noDeposit && order.deposits.length === 0 ? (
                      <ChanKhung chu={laTM ? "Khách này không phải đặt cọc." : "Khách này không phải đặt cọc. Đơn đã xuống Kế hoạch sản xuất ngay lúc chốt."} />
                    ) : (
                      <>
                        <TomTat d={[
                          { nhan: "Cần thu", dien: order.deposit_pct != null ? `${order.deposit_pct}% giá trị đơn` : undefined,
                            so: soVN(order.deposit_required) },
                          ...order.deposits.map((d) => ({
                            khoa: `pt-${d.id}`,
                            nhan: can("phieu_thu", "read") ? (
                              <button type="button" className="dhb__td-link" title="Mở phiếu thu này bên Kế toán"
                                onClick={() => navigate?.("ke-toan-phieu-thu", { focusReceiptQuery: d.code })}>
                                {d.doc_no ?? d.code}
                              </button>
                            ) : (d.doc_no ?? d.code),
                            dien: `${RECEIPT_METHOD_LABELS[d.receipt_method] ?? d.receipt_method} lúc ${fmtDateTime(d.created_at)}`
                              + (d.gop && d.tong_phieu ? ` phiếu gộp ${soVN(d.tong_phieu)}` : ""),
                            so: soVN(d.amount),
                          })),
                          { nhan: "Đã thu", dien: order.deposits.length > 0 ? `${order.deposits.length} phiếu thu` : undefined,
                            so: soVN(order.deposit_received), tong: true },
                          { nhan: "Còn thiếu", so: soVN(remaining), tone: remaining > 0 ? "chu" : undefined },
                        ]} />
                        <ChanKhung chu={isCocDone
                          ? (phieuCuoi ? `Đủ cọc lúc ${fmtDateTime(phieuCuoi.created_at)}.` : "Đủ cọc.")
                          : canRecordDeposit && !laTM ? "Thiếu cọc thì đơn chưa xuống sản xuất." : "Chờ kế toán thu cọc."}>
                          {!isCocDone && canRecordDeposit && <DepositForm order={order} onSaved={onSaved} />}
                        </ChanKhung>
                      </>
                    )}
                  </TheChang>
                </div>

                {!laTM && <div className={khungO("sanxuat")}>
                  <TheChang tieuDe="Sản xuất">
                    {order.status === "cancelled" ? (
                      <ChanKhung chu={sxReleased
                        ? "Đơn đã hủy. Trước đó đã chuyển xuống sản xuất nhưng chưa lên lệnh nào."
                        : "Đơn đã hủy, chưa từng chuyển xuống sản xuất."} />
                    ) : order.status !== "ordered" ? (
                      <ChanKhung chu="Đơn phải chốt trước mới chuyển xuống sản xuất được." />
                    ) : !sxReleased ? (
                      <ChanKhung chu="Chờ kế toán thu đủ cọc. Đủ cọc là đơn tự xuống hàng chờ Kế hoạch sản xuất." />
                    ) : (
                      <>
                        {td && td.cum.length > 0 && (() => {
                          const mot = td.cum.length === 1 ? td.cum[0] : null;
                          const dangLam = td.cum.reduce((a, c) => a + Math.max(0, c.dat - Math.min(c.dat, coHangCum(c))), 0);
                          const dv = mot?.don_vi ? ` ${mot.don_vi}` : "";
                          return (
                            <TomTat d={[
                              mot
                                ? mot.o === "dong_thieu"
                                  // Lệnh đã đóng: không ai "còn phải làm" nữa — đó là phần THIẾU.
                                  ? { nhan: "Thiếu", dien: boKcs ? "xưởng làm xong" : "lệnh đã đóng", so: `${soVN(dangLam)}${dv}`, tone: "chu" }
                                  : { nhan: "Còn phải làm", so: `${soVN(dangLam)}${dv}` }
                                : { nhan: "Món đủ hàng", so: `${tt.soMonDuHang} / ${tt.soMon}`, tone: tt.khoXong ? "ok" : undefined },
                            ]} />
                          );
                        })()}
                        <div className="dhb__the-bang">
                          <BangSanXuatMon td={td}
                            onMoLenh={navigate && can("san_xuat", "read") ? (id) => navigate("ke-hoach-sx", { openLsxId: id }) : undefined} />
                        </div>
                      </>
                    )}
                  </TheChang>
                </div>}

                <div className={khungO("giao")}>
                  <TheChang tieuDe={laTM || (tatGiao && !coPhieu) ? "Xuất hàng" : "Giao hàng"}>
                    {laTM
                      ? <TheXuatHang order={order} canUpdate={canUpdate} xh={xh} tick={eventTick} navigate={navigate} />
                      : <BuocGiaoHang order={order} td={td} taiLai={taiTienDo} onIn={setInYc} navigate={navigate}
                          tick={eventTick} />}
                  </TheChang>
                </div>

              </div>

              <div className="dhb__tq-phai">
                <TheBen tieuDe="Đơn hàng">
                  <DongBen k="Nguồn" v={laTM ? (order.quotation_code ? (
                    // Đơn thương mại lập từ báo giá thương mại (In Hà Phương, phần 3): link về báo giá nguồn.
                    can("bao_gia_thuong_mai", "read")
                      ? <button type="button" className="dhb__td-link" onClick={moBaoGia}>{order.quotation_code} ↗</button>
                      : order.quotation_code
                  ) : "Đơn thương mại") : order.source_type === "bao_gia" && order.quotation_code ? (
                    <>
                      {can("bao_gia", "read")
                        ? <button type="button" className="dhb__td-link" onClick={moBaoGia}>{order.quotation_code} ↗</button>
                        : order.quotation_code}
                      {order.quotation_version != null && <span className="dhb__muted dhb__ben-phu">bản {order.quotation_version}</span>}
                    </>
                  ) : "Nhập giá tay"} />
                  {!laTM && <DongBen k="Loại đơn" v={order.order_kind === "bo_sung" ? "Đơn bổ sung" : "Đơn mới"} />}
                  {order.parent_order_no && <DongBen k="Đơn gốc" v={order.parent_order_no} />}
                  {!laTM && <DongBen k="Số PO khách" v={order.customer_po_no || "—"} />}
                  <DongBen k="Ngày tạo" v={<span className="dhb__mono">{fmtDate(order.created_at)}</span>} />
                  <DongBen k="Cọc quy định" v={order.deposit_amount != null ? `${soVN(order.deposit_amount)} đ` : order.deposit_pct != null ? `${order.deposit_pct}%` : "—"} />
                </TheBen>

                {/* Đơn thương mại còn nháp: Xuất hàng + Thanh toán đã chọn lúc Lưu nháp (14/11/2026). */}
                {laTM && !isDraft && (order.delivery_contact_name || order.delivery_contact_phone || order.delivery_address) && (
                  <TheBen tieuDe="Giao tới"><NguoiNhanTM order={order} /></TheBen>
                )}
                {laTM && isDraft && (() => {
                  const dk = duKienCua(order);
                  const pt = dk?.phuong_thuc;
                  return (
                    <TheBen tieuDe="Xuất hàng và thanh toán">
                      {!dk ? <div className="dhb__muted">Chưa chọn. Bấm Sửa để chọn kho, cách giao, cách thanh toán.</div> : (
                        <>
                          <DongBen k="Xuất hàng" v={dk.xuat_ngay ? "Xuất ngay khi chốt" : "Xuất sau"} />
                          {dk.xuat_ngay && <DongBen k="Kho xuất" v={dk.kho_ten ?? "—"} />}
                          {dk.xuat_ngay && coCachGiao && <DongBen k="Cách giao" v={pt?.loai ? NHAN_CACH_GIAO[pt.loai] : "—"} />}
                          {pt?.loai === "noi_bo" && <DongBen k="Người giao" v={dk.nguoi_giao_ten ?? "—"} />}
                          {pt?.loai === "noi_bo" && dk.xe_ten && <DongBen k="Xe" v={dk.xe_ten} />}
                          {pt?.loai === "dich_vu" && <DongBen k="Đơn vị vận chuyển" v={dk.don_vi_vc_ten ?? "—"} />}
                          {pt?.loai === "dich_vu" && (
                            <DongBen k="Tiền cước" v={<span className="dhb__mono">{pt.tien_cuoc != null ? soVN(pt.tien_cuoc) : "—"}</span>} />
                          )}
                          {pt?.loai === "dich_vu" && pt.ma_van_don && <DongBen k="Mã vận đơn" v={pt.ma_van_don} />}
                          <DongBen k="Thanh toán" v={!dk.tra_ngay ? "Thanh toán sau"
                            : dk.cach_nhan === "bank_transfer" ? "Khách trả ngay, chuyển khoản" : "Khách trả ngay, tiền mặt"} />
                          {dk.tra_ngay && dk.cach_nhan === "bank_transfer" && dk.tai_khoan_ten && (
                            <DongBen k="Tài khoản nhận" v={dk.tai_khoan_ten} />
                          )}
                        </>
                      )}
                      <NguoiNhanTM order={order} />
                    </TheBen>
                  );
                })()}

                {/* Lưu ý sản xuất — đơn đã chốt vẫn sửa được nếu có ô Sửa, hủy đơn đã chốt (realtime bàn Kế hoạch). */}
                {!laTM && <ProductionHintEditor order={order} canEdit={order.status === "ordered" && suaDaChot} onSaved={onSaved} />}

                {!laTM && <TheBen tieuDe="Giao tới">
                  <div className="dhb__ben-ic"><Icon name="users" size={14} /><span>{order.delivery_contact_name || "—"}</span></div>
                  {order.delivery_contact_phone && (
                    <div className="dhb__ben-ic"><Icon name="phone" size={14} /><span className="dhb__mono">{order.delivery_contact_phone}</span></div>
                  )}
                  <div className="dhb__ben-ic is-dau"><Icon name="mapPin" size={14} /><span className="dhb__muted">{order.delivery_address || "—"}</span></div>
                  {order.delivery_note && (
                    <div className="dhb__ben-nhom">
                      <small>Lưu ý giao hàng</small>
                      <div>{order.delivery_note}</div>
                    </div>
                  )}
                </TheBen>}
                {laTM && order.delivery_note && (
                  <TheBen tieuDe="Ghi chú">
                    <div>{order.delivery_note}</div>
                  </TheBen>
                )}
              </div>
            </div>
          )}

          {drawerTab === "commercial" && (
            <div className="dhb__hh">
              <section className="dhb__the">
                {order.source_type === "bao_gia" && order.quotation_code && (
                  <div className="dhb__the-dau dhb__hh-dau">
                    <span className="dhb__muted">Theo báo giá</span>
                    <button type="button" className="dhb__td-link" onClick={moBaoGia}>{order.quotation_code} ↗</button>
                    {order.quotation_version != null && <span className="dhb__muted">bản {order.quotation_version}</span>}
                  </div>
                )}
                <div className="dhb__the-bang">
                  <table className="dhb__g">
                    <thead>
                      <tr>
                        <th>Mặt hàng</th>
                        <th className="dhb__text-right">Số lượng</th>
                        <th>Đơn vị</th>
                        <th className="dhb__text-right">Đơn giá</th>
                        <th className="dhb__text-right">VAT</th>
                        {laTM ? (
                          <th className="dhb__text-right" title="Chiết khấu theo % hoặc số tiền cả dòng, trừ thẳng vào thành tiền, VAT tính sau chiết khấu">CK</th>
                        ) : (
                          <th className="dhb__text-right" title="Đã nằm trong đơn giá — chi lại cho khách khi hóa đơn thu đủ">Chiết khấu</th>
                        )}
                        {tongKe > 0 && (
                          <th className="dhb__text-right" title="Đã cộng vào đơn giá — chi lại cho người bên khách, trừ thuế TNDN, khi hóa đơn thu đủ">Kê</th>
                        )}
                        <th className="dhb__text-right">Thành tiền</th>
                      </tr>
                    </thead>
                    <tbody>
                      {/* Mặt đối ngoại của đơn → gộp theo nhãn nhóm y như báo giá khách đã nhận (ruột + bìa
                          = 1 quyển). Nhóm thì SỔ ra từng phần cho người trong nhà xem đủ. */}
                      {gopTheoNhom(order.lines, (l) => ({
                        nhom: l.nhom,
                        ten: l.description,
                        soLuong: l.qty,
                        donViTinh: l.don_vi_tinh || "",
                        dvtNhom: l.dvt_nhom,
                        thanhTien: l.line_total ?? 0,
                        tienVat: 0,
                        vatPct: l.vat_pct_estimate,
                      })).flatMap((g) => {
                        const dongLe = g.goc.length === 1;
                        return [
                          <tr key={g.key} className={dongLe ? undefined : "dhb__comm-nhom"}>
                            <td>
                              {g.ten}
                              {!dongLe && <span className="dhb__comm-nhomSub">{g.goc.length} phần</span>}
                              {dongLe && g.goc[0].ma_thanh_pham && <div className="dhb__hh-ma">{g.goc[0].ma_thanh_pham}</div>}
                            </td>
                            <td className="dhb__mono dhb__text-right">{soVN(g.soLuong)}</td>
                            <td>{g.donViTinh || "—"}</td>
                            {/* Đơn thương mại có CK: thành tiền ÷ số lượng là giá SAU CK — bày giá bán lúc lập. */}
                            <td className="dhb__mono dhb__text-right">
                              {laTM && dongLe && g.goc[0].unit_price_snapshot != null ? soVN(g.goc[0].unit_price_snapshot)
                                : g.donGia == null ? "—" : soVN(g.donGia)}
                            </td>
                            <td className="dhb__mono dhb__text-right">{g.vatPct === null ? "—" : `${g.vatPct}%`}</td>
                            <td className="dhb__mono dhb__text-right">{laTM ? ckPct(g.goc) : ckDong(g.goc)}</td>
                            {tongKe > 0 && <td className="dhb__mono dhb__text-right">{keDong(g.goc)}</td>}
                            <td className="dhb__mono dhb__text-right">{soVN(g.thanhTien)}</td>
                          </tr>,
                          ...(dongLe ? [] : g.goc.map((l, k) => (
                            <tr key={`${g.key}-${l.id}`}
                              className={`dhb__comm-con${k === g.goc.length - 1 ? " dhb__comm-conCuoi" : ""}`}>
                              <td>{l.description}{l.ma_thanh_pham && <div className="dhb__hh-ma">{l.ma_thanh_pham}</div>}</td>
                              <td className="dhb__mono dhb__text-right">{soVN(l.qty)}</td>
                              <td>{l.don_vi_tinh || "—"}</td>
                              <td className="dhb__mono dhb__text-right">{l.unit_price_snapshot == null ? "—" : soVN(l.unit_price_snapshot)}</td>
                              <td className="dhb__mono dhb__text-right">{l.vat_pct_estimate}%</td>
                              <td className="dhb__mono dhb__text-right">{laTM ? ckPct([l]) : ckDong([l])}</td>
                              {tongKe > 0 && <td className="dhb__mono dhb__text-right">{keDong([l])}</td>}
                              <td className="dhb__mono dhb__text-right">{l.line_total == null ? "—" : soVN(l.line_total)}</td>
                            </tr>
                          ))),
                        ];
                      })}
                    </tbody>
                  </table>
                </div>
                <div className="dhb__hh-tong">
                  {/* Khoảng trống bên trái khối tổng: nói một lần chiết khấu / kê là gì, ai nhận, bao giờ chi. */}
                  {(tongCk > 0 || tongKe > 0) && (
                    <p className="dhb__hh-ghi">
                      {tongCk > 0 && tongKe > 0 ? "Chiết khấu và kê đã nằm trong đơn giá" : tongCk > 0 ? "Chiết khấu đã nằm trong đơn giá" : "Kê đã nằm trong đơn giá"}
                      . Khách trả đủ hóa đơn nào thì kế toán chi lại phần của hóa đơn đó
                      {tongCk > 0 ? ": chiết khấu trả lại cho khách" : ""}
                      {tongCk > 0 && tongKe > 0 ? "; " : tongKe > 0 ? ": " : ""}
                      {tongKe > 0 ? "kê trả cho người bên khách sau khi trừ thuế TNDN" : ""}.
                    </p>
                  )}
                  <TomTat d={[
                    ...(tienCkTM > 0 ? [{ nhan: "Chiết khấu đã trừ", so: soVN(tienCkTM) }] : []),
                    { nhan: "Cộng trước VAT", so: order.total == null ? "—" : soVN(order.total) },
                    ...(tongCk > 0 ? [{ nhan: "Trong đó chiết khấu", so: soVN(tongCk) }] : []),
                    ...(tongKe > 0 ? [{ nhan: "Trong đó kê", so: soVN(tongKe) }] : []),
                    { nhan: "Thuế VAT", so: order.total == null ? "—" : soVN(order.total_with_vat - order.total) },
                    { nhan: "Tổng gồm VAT", so: soVN(order.total_with_vat), tong: true },
                  ]} />
                </div>
              </section>
              {/* Khối Lợi nhuận (giá vốn, lãi gộp, biên) đã gỡ 13/10/2026 theo yêu cầu người dùng. */}
            </div>
          )}

          {drawerTab === "files" && (
            <section className="dhb__the">
              <div className="dhb__the-than">
                {order.consent_attachments.length === 0 && !(isDraft && canUpdate) && (
                  <p className="dhb__muted" style={{ fontSize: 13, margin: 0 }}>Chưa có tệp đính kèm.</p>
                )}
                <DinhKemTep
                  items={order.consent_attachments.map((a) => ({
                    id: a.id,
                    ten_tep: a.file_name ?? "tệp",
                    file_url: a.url,
                    content_type: a.content_type,
                    kich_thuoc: a.size_bytes ?? 0,
                    nguoi_tai_ten: a.uploaded_by_name ?? null,
                    tai_luc: a.uploaded_at,
                  }))}
                  canEdit={isDraft && canUpdate}
                  maxBytes={10 * 1024 * 1024}
                  moTa="Ảnh hoặc tệp PDF liên quan tới đơn hàng."
                  dinhDang={["PDF", "PNG, JPG"]}
                  accept="image/*,application/pdf"
                  taiLen={upConsent}
                  xoa={(t) => delConsent(t.id)}
                />
              </div>
            </section>
          )}

          {drawerTab === "history" && (
            <section className="dhb__the">
              <div className="dhb__the-than">
                {acts.length === 0 && <p className="dhb__muted" style={{ fontSize: 13, margin: 0 }}>Chưa có.</p>}
                {acts.map((a, i) => (
                  <div key={i} className="dhb__nk">
                    <span className="dhb__mono dhb__muted">{fmtDateTime(a.at)}</span>
                    <span>{a.actor_name ?? "—"}</span>
                    <span>{a.detail || a.action}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      </NganPhai>
      {/* Hộp thoại đứng ngoài vỏ ngăn: bấm trong hộp không tính là bấm vào ngăn. */}
      <div onChange={() => setDaGo(true)}>
        {editing && laTM && (
          <FormDonThuongMai order={order} onClose={() => setEditing(false)}
            onSaved={(d) => { setEditing(false); onSaved(d); }} />
        )}
        {editing && !laTM && (
          <EditDialog
            order={order}
            onCancel={() => setEditing(false)}
            onSaved={(d) => { setEditing(false); onSaved(d); }}
          />
        )}
        {cancelling && (
          <CancelDialog
            order={order}
            onClose={() => setCancelling(false)}
            onSaved={(d) => { setCancelling(false); onSaved(d); }}
          />
        )}
        {traCoc && order.customer_id != null && (
          <TraLaiTienKhachModal
            khachId={order.customer_id}
            khachTen={order.customer_name ?? "Khách hàng"}
            don={{ id: order.id, ma: order.order_no, daNhan: tienDaNhan, conLai: cocConGiu,
              ...(coTienHd ? { daTraLai: order.deposit_refunded } : {}) }}
            onClose={() => setTraCoc(false)}
            onDone={() => {
              setTraCoc(false);
              if (token) void api.orders.get(token, order.id).then(onSaved).catch(() => undefined);
            }}
          />
        )}
        {inYc && <PhieuXuatBanHangPrint d={order} yc={inYc} onClose={() => setInYc(null)} />}
      </div>
      <ConfirmDialog open={hoiBo} title="Bỏ nội dung đang nhập?" message="Những gì đã gõ sẽ mất."
        cancelLabel="Nhập tiếp" confirmLabel="Bỏ" danger onCancel={() => setHoiBo(false)} onConfirm={dongHop} />
    </>
  );
}

/** Thẻ chặng / thẻ nội dung bên trái: tiêu đề rồi thân (dòng tóm tắt, bảng, dải chân). */
function TheChang({ tieuDe, children }: { tieuDe: string; children: React.ReactNode }) {
  return (
    <section className="dhb__the">
      <div className="dhb__the-dau"><h4>{tieuDe}</h4></div>
      {children}
    </section>
  );
}

/** Thẻ thuộc tính đơn ở cột phải. */
function TheBen({ tieuDe, nut, children }: { tieuDe: string; nut?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="dhb__ben">
      <div className="dhb__ben-dau"><h4>{tieuDe}</h4>{nut}</div>
      {children}
    </section>
  );
}

function DongBen({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="dhb__ben-kv"><span>{k}</span><span>{v}</span></div>;
}

/** Người nhận của đơn thương mại (thẻ "Giao tới" là của đơn sản xuất). Chưa ghi thì không có dòng. */
function NguoiNhanTM({ order }: { order: OrderDetail }) {
  return (
    <>
      {order.delivery_contact_name && <DongBen k="Người nhận" v={order.delivery_contact_name} />}
      {order.delivery_contact_phone && <DongBen k="Điện thoại" v={<span className="dhb__mono">{order.delivery_contact_phone}</span>} />}
      {order.delivery_address && <DongBen k="Địa chỉ giao" v={order.delivery_address} />}
    </>
  );
}

function CancelDialog({ order, onClose, onSaved }: { order: OrderDetail; onClose: () => void; onSaved: (d: OrderDetail) => void }) {
  const { token } = useAuth();
  const isOrdered = order.status === "ordered";
  const [reason, setReason] = useState("");
  const [fault, setFault] = useState("khach");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // Đơn đã huỷ xong nhưng còn lệnh nằm lại xưởng: giữ hộp để người huỷ đọc rồi mới đóng.
  const [daHuy, setDaHuy] = useState<OrderDetail | null>(null);

  async function submit() {
    if (!token) return;
    setBusy(true);
    setErr(null);
    try {
      const d = await api.orders.cancel(token, order.id, reason, isOrdered ? fault : null);
      if (d.canh_bao_huy?.length) setDaHuy(d);
      else onSaved(d);
    } catch (e: unknown) {
      setErr(String((e as Error)?.message ?? e));
    } finally {
      setBusy(false);
    }
  }

  if (daHuy) {
    return (
      <div onClick={() => onSaved(daHuy)} className="dhb__modal-overlay" style={{ zIndex: 70 }}>
        <div onClick={(e) => e.stopPropagation()} className="dhb__modal-content" style={{ width: 440 }} role="alertdialog" aria-label={`Đã hủy đơn ${order.order_no}`}>
          <h3 className="dhb__modal-title" style={{ fontSize: 18 }}>Đã hủy đơn {order.order_no}</h3>
          <p style={{ fontSize: 13, margin: "0 0 8px" }}>Còn lệnh nằm lại xưởng, cần xử lý tiếp:</p>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
            {daHuy.canh_bao_huy?.map((c) => <li key={c}>{c}</li>)}
          </ul>
          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 12 }}>
            <button className="btn btn--primary" onClick={() => onSaved(daHuy)} autoFocus>Đã hiểu</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div onClick={onClose} className="dhb__modal-overlay" style={{ zIndex: 70 }}>
      <div onClick={(e) => e.stopPropagation()} className="dhb__modal-content" style={{ width: 440 }}>
        <h3 className="dhb__modal-title" style={{ fontSize: 18 }}>Hủy đơn {order.order_no}</h3>
        {(isOrdered || order.quotation_id != null) && (
          <p style={{ color: "var(--ash)", fontSize: 13, marginTop: 0, marginBottom: 12 }}>
            {isOrdered
              ? `Đơn đã chốt.${order.quotation_id != null ? " Báo giá không mở lại." : ""} Cọc giữ nguyên, trả lại khách bằng nút Trả lại cọc trên đơn đã huỷ.`
              : "Đơn nháp. Hủy xong báo giá vẫn dùng lại được."}
          </p>
        )}
        {isOrdered && (
          <Field label="Lỗi tại ai">
            <select value={fault} onChange={(e) => setFault(e.target.value)} className="dhb__select" style={{ width: "100%" }}>
              <option value="khach">Khách hàng</option>
              <option value="xuong">Xưởng in</option>
            </select>
          </Field>
        )}
        <Field label="Lý do hủy">
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Nêu lý do; nếu đã chốt, kể luôn tình trạng lúc hủy (vd: đã ra kẽm, khách đổi ý)." className="dhb__input" style={{ minHeight: 60, resize: "vertical" }} />
        </Field>
        {err && <div className="banner banner--error">{err}</div>}
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 12 }}>
          <button className="btn btn--ghost" onClick={onClose} disabled={busy}>Đóng</button>
          <button className="btn btn--primary" onClick={submit} disabled={busy || !reason.trim()}>{busy ? "Đang hủy…" : "Xác nhận hủy"}</button>
        </div>
      </div>
    </div>
  );
}

// D3: Sale đổi GẤP / lưu ý SX SAU khi đơn đã CHỐT (đơn khóa sửa) → đường hẹp production-hint →
// backend broadcast → bàn Kế hoạch "ting" (badge nhảy). Chỉ 2 field, không đụng phần còn lại của đơn.
function ProductionHintEditor({ order, canEdit, onSaved }: { order: OrderDetail; canEdit: boolean; onSaved: (d: OrderDetail) => void }) {
  const { token } = useAuth();
  const [open, setOpen] = useState(false);
  const [isRush, setIsRush] = useState(order.is_rush);
  const [note, setNote] = useState(order.production_note ?? "");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const dirty = isRush !== order.is_rush || note.trim() !== (order.production_note ?? "");

  async function save() {
    if (!token) return;
    setSaving(true);
    setErr(null);
    try {
      const d = await api.orders.updateProductionHint(token, order.id, {
        is_rush: isRush,
        production_note: note.trim(),
      });
      onSaved(d);
      setSaved(true);
      setOpen(false);
    } catch (e: unknown) {
      setErr(String((e as Error)?.message ?? e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <TheBen tieuDe="Lưu ý sản xuất" nut={canEdit && !open ? (
      <button type="button" className="dhb__ben-sua" title="Sửa lưu ý sản xuất" aria-label="Sửa lưu ý sản xuất"
        onClick={() => { setIsRush(order.is_rush); setNote(order.production_note ?? ""); setSaved(false); setOpen(true); }}>
        <Icon name="pencil" size={14} />
      </button>
    ) : undefined}>
      {!open ? (
        <>
          {order.is_rush && <div style={{ marginBottom: 4 }}><ChipTT mau="do">Gấp, ưu tiên xưởng</ChipTT></div>}
          <div className={order.production_note ? undefined : "dhb__muted"}>{order.production_note || "Chưa có lưu ý gửi xưởng"}</div>
          {saved && <small className="dhb__ben-xong">Đã cập nhật, bàn Kế hoạch nhận ngay.</small>}
        </>
      ) : (
        <div style={{ display: "grid", gap: 8 }}>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, cursor: "pointer" }}>
            <input type="checkbox" checked={isRush} onChange={(e) => setIsRush(e.target.checked)} />
            <span>Hàng gấp, ưu tiên ở xưởng</span>
          </label>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Lưu ý cho xưởng in (vd: in test màu trước, giấy khách ứng…)"
            className="dhb__input"
            style={{ minHeight: 60, resize: "vertical" }}
          />
          {err && <div className="banner banner--error">{err}</div>}
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <button className="btn btn--ghost" onClick={() => setOpen(false)} disabled={saving}>Đóng</button>
            <button className="btn btn--primary" onClick={save} disabled={saving || !dirty}>
              {saving ? "Đang lưu…" : "Lưu và báo xưởng"}
            </button>
          </div>
        </div>
      )}
    </TheBen>
  );
}

// --- Form sửa đặt-hàng --------------------------------------------------------
// Popup sửa đơn nháp — bấm "Sửa" ở đầu drawer là mở ngay, không phải cuộn tìm form dưới thân.
function EditDialog({ order, onCancel, onSaved }: { order: OrderDetail; onCancel: () => void; onSaved: (d: OrderDetail) => void }) {
  const { token } = useAuth();
  const [po, setPo] = useState(order.customer_po_no ?? "");
  const [date, setDate] = useState(order.delivery_committed_date ?? "");
  const [productionNote, setProductionNote] = useState(order.production_note ?? "");
  const [isRush, setIsRush] = useState(order.is_rush);
  const [depositPct, setDepositPct] = useState(order.deposit_pct != null ? String(order.deposit_pct).replace(".", ",") : "");
  // Cọc hai tab (20/10/2026): "%" trên tổng đơn gồm VAT hoặc "Số" tiền gõ thẳng. Lưu tab nào thì máy
  // chủ xoá cách kia. Số tiền không vượt tổng đơn gồm VAT.
  const [cocKieu, setCocKieu] = useState<"pct" | "so">(order.deposit_amount != null ? "so" : "pct");
  const [depositAmount, setDepositAmount] = useState(order.deposit_amount != null ? String(order.deposit_amount) : "");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function save() {
    if (!token) return;
    const tienCoc = depositAmount === "" ? null : Number(depositAmount);
    if (cocKieu === "so" && tienCoc != null && tienCoc > order.total_with_vat) {
      setErr(`Tiền cọc không được vượt giá trị đơn hàng (${soVN(order.total_with_vat)} đ).`);
      return;
    }
    setSaving(true);
    setErr(null);
    try {
      const d = await api.orders.update(token, order.id, {
        customer_po_no: po || null,
        delivery_committed_date: date || null,
        production_note: productionNote.trim() || null,
        is_rush: isRush,
        ...(cocKieu === "so"
          ? { deposit_amount: tienCoc, ...(tienCoc == null ? { deposit_pct: null } : {}) }
          : { deposit_pct: depositPct.trim() === "" ? null : Math.min(100, Number(depositPct.replace(",", ".")) || 0),
              ...(depositPct.trim() === "" ? { deposit_amount: null } : {}) }),
      });
      onSaved(d);
    } catch (e: unknown) {
      setErr(String((e as Error)?.message ?? e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div onClick={onCancel} className="dhb__modal-overlay" style={{ zIndex: 70 }}>
      <div onClick={(e) => e.stopPropagation()} className="dhb__modal-content" style={{ width: 480, display: "grid", gap: 8 }}>
      <h3 className="dhb__modal-title" style={{ fontSize: 18, margin: 0 }}>Sửa đơn {order.order_no}</h3>
      <Field label="Số PO khách"><input value={po} onChange={(e) => setPo(e.target.value)} className="dhb__input" /></Field>
      <Field label="Cọc phải thu">
        <div className="dhb__coc">
          <div className="dhb__coc-tab" role="tablist" aria-label="Cọc phải thu — cách nhập">
            {(["pct", "so"] as const).map((k) => (
              <button key={k} type="button" role="tab" aria-selected={cocKieu === k}
                className={cocKieu === k ? "is-on" : undefined} onClick={() => { setCocKieu(k); setErr(null); }}>
                {k === "pct" ? "%" : "Số"}
              </button>
            ))}
          </div>
          {cocKieu === "pct" ? (
            <OGoDinhDang
              type="text"
              inputMode="decimal"
              aria-label="% cọc"
              value={depositPct}
              onChange={(e) => {
                // Nhận số thập phân "12,5" (L-VAI-33): giữ chữ số và MỘT dấu phẩy/chấm; kẹp 100 lúc gửi.
                const v = e.target.value.replace(/[^0-9.,]/g, "");
                const i = v.search(/[.,]/);
                setDepositPct(i < 0 ? v : v.slice(0, i) + "," + v.slice(i + 1).replace(/[.,]/g, ""));
              }}
              placeholder="vd 30"
              className="dhb__input"
            />
          ) : (
            <span className="dhb__invoice-money-wrap">
              <OGoDinhDang className="dhb__input dhb__invoice-money" inputMode="numeric" aria-label="Tiền cọc"
                value={depositAmount ? Number(depositAmount).toLocaleString("vi-VN") : ""}
                onChange={(e) => { setDepositAmount(e.target.value.replace(/\D/g, "").replace(/^0+(?=\d)/, "")); setErr(null); }}
                placeholder={`tối đa ${soVN(order.total_with_vat)}`} />
              <i>đ</i>
            </span>
          )}
        </div>
      </Field>
      <Field label="Ngày giao cam kết"><ChonNgay aria-label="Ngày giao cam kết" value={date} onChange={(v) => setDate(v)} className="dhb__input" /></Field>
      {/* Địa chỉ giao + người nhận: KẾ THỪA từ báo giá gốc (Sale chọn ở màn Báo giá) — chỉ đọc ở
          đây, không sửa lại được trên đơn. */}
      <Field label="Địa chỉ giao">
        <div className="dhb__pick-echo">{order.delivery_address || "—"}</div>
      </Field>
      <Field label="Người nhận">
        <div className="dhb__pick-echo">
          <div>{order.delivery_contact_name || (order.delivery_contact_phone ? null : "—")}</div>
          {order.delivery_contact_phone && <div>{order.delivery_contact_phone}</div>}
        </div>
      </Field>
      <Field label="Lưu ý sản xuất"><textarea value={productionNote} onChange={(e) => setProductionNote(e.target.value)} placeholder="Dặn tổ in / xưởng (canh màu, cấn bế, gia công…)" className="dhb__input" style={{ minHeight: 56, resize: "vertical" }} /></Field>
      <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 13, cursor: "pointer", userSelect: "none" }}>
        <input type="checkbox" checked={isRush} onChange={(e) => setIsRush(e.target.checked)} /> Hàng gấp (ưu tiên sản xuất)
      </label>
      {/* 3 ô "Bản chất đơn" · "Pháp nhân xuất HĐ" · "MST xuất HĐ" đã gỡ (2026-08-04). */}
      {err && <div className="banner banner--error">{err}</div>}
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 4 }}>
        <button className="btn btn--ghost" onClick={onCancel} disabled={saving}>Hủy</button>
        <button className="btn btn--primary" onClick={save} disabled={saving}>{saving ? "Đang lưu…" : "Lưu"}</button>
      </div>
      </div>
    </div>
  );
}

// Modal "Tạo đơn hàng" đã XOÁ: đơn chỉ sinh từ màn Báo giá khi khách chốt.

function ConfirmPanel({ order, canManage, canExtend, onSaved }: { order: OrderDetail; canManage: boolean; canExtend: boolean; onSaved: (d: OrderDetail) => void }) {
  const { token } = useAuth();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function doConfirm() {
    if (!token) return;
    setBusy(true);
    setErr(null);
    try {
      onSaved(await api.orders.confirm(token, order.id));
    } catch (e: unknown) {
      setErr(String((e as Error)?.message ?? e));
    } finally {
      setBusy(false);
    }
  }
  async function doExtend() {
    if (!token) return;
    setBusy(true);
    setErr(null);
    try {
      onSaved(await api.orders.extendQuote(token, order.id));
    } catch (e: unknown) {
      setErr(String((e as Error)?.message ?? e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div style={{ display: "grid", gap: 8 }}>
      {order.can_confirm ? (
        <div style={{ color: "#1f8a52", display: "flex", gap: 6, alignItems: "center", fontSize: 13 }}>
          <Icon name="check" size={15} /> Đủ điều kiện chốt
        </div>
      ) : (
        <div style={{ display: "grid", gap: 4 }}>
          {order.confirm_blockers.map((b, i) => (
            <div key={i} style={{ color: "#b4432b", display: "flex", gap: 6, alignItems: "center", fontSize: 13 }}>
              <Icon name="x" size={13} /> {b}
            </div>
          ))}
        </div>
      )}
      {order.quote_expired && canExtend && (
        <button className="btn btn--ghost" style={{ justifySelf: "start" }} disabled={busy} onClick={doExtend} title="Đặt lại hạn hiệu lực báo giá nguồn = hôm nay + 30 ngày">
          <Icon name="clock" size={14} /> Gia hạn báo giá (+30 ngày)
        </button>
      )}
      {err && <div className="banner banner--error">{err}</div>}
      {canManage && (
        <button className="btn btn--primary" style={{ justifySelf: "start" }} disabled={busy || !order.can_confirm} onClick={doConfirm}>
          <Icon name="check" size={15} /> Chốt đơn
        </button>
      )}
    </div>
  );
}

// `ApprovalPanel` + `APPROVAL_STATE_META` đã XOÁ cùng luồng duyệt đơn đặc thù.

// Form thu cọc = form Lập phiếu thu của Kế toán (`DepositReceiptDialog`), chỉ khác phần riêng của cọc.
function DepositForm({ order, onSaved, thuTien }: {
  order: OrderDetail;
  onSaved: (d: OrderDetail) => void;
  /** Đơn thương mại: thu theo cả đơn (chặng Thu tiền). */
  thuTien?: { tong: number; daThu: number };
}) {
  const can = useCan();
  const [open, setOpen] = useState(false);
  const [canhBao, setCanhBao] = useState<string | null>(null);
  return (
    <>
      <Button variant="accent" onClick={() => { setCanhBao(null); setOpen(true); }}>{thuTien ? "Lập phiếu thu" : "Lập phiếu thu cọc"}</Button>
      {canhBao && <div className="banner banner--error" style={{ margin: "8px 0 0" }}>{canhBao}</div>}
      {open && (
        <DepositReceiptDialog
          order={order}
          coTheTaiTep={can("phieu_thu", "create")}
          thuTien={thuTien}
          onClose={() => setOpen(false)}
          onSaved={(d, cb) => {
            setOpen(false);
            setCanhBao(cb ?? null);
            onSaved(d);
          }}
        />
      )}
    </>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label style={{ display: "block", marginBottom: 8 }}>
      <span style={{ display: "block", fontSize: 12, color: "var(--ash)", marginBottom: 3 }}>{label}</span>
      {children}
    </label>
  );
}
