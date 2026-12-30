// Cột và ô của lưới Lệnh sản xuất (spec 2026-12-23 mục 5.3). Hai tab chung một bộ cột; Hàng chờ tiếp nhận
// thêm "Có sẵn trong kho". Thiếu dữ liệu thì ô để trống, các lệnh trong bài khác nhau thì ghi "Nhiều".
import type { ReactNode } from "react";

import type { LsxTrangThai } from "../../api/client";
import type { DonViLsx, DongChuaCoLenh, TabLenh } from "../../api/lsxGhep";
import { ChipTT, ngayVN, tenKhachGon, type CotLuoi, type MauTT } from "../../components/LuoiDs";
import { classHan, nhanTrangThaiLsx, num } from "../keHoachSxShared";
import { ngayDayDu, ngayGioDayDu } from "../loc-san-xuat/ngay";
import { nhanDonVi } from "../lsxBuoc";

export interface CotLenh extends CotLuoi {
  w?: number;
  n?: boolean;
}

const COT: CotLenh[] = [
  { key: "ma", label: "Mã lệnh", coDinh: true, w: 156 },
  { key: "sp", label: "Sản phẩm", w: 156 },
  { key: "giay", label: "Giấy", w: 126 },
  { key: "gsm", label: "Định lượng", w: 84 },
  { key: "khogiay", label: "Khổ giấy", w: 100 },
  { key: "mau", label: "Màu in", w: 112 },
  { key: "khoin", label: "Khổ in", w: 96 },
  { key: "sl", label: "Số lượng đặt", w: 98, n: true },
  { key: "han", label: "Hạn giao", w: 100 },
  { key: "don", label: "Đơn", w: 78 },
  { key: "khach", label: "Khách hàng", w: 170 },
  { key: "tt", label: "Trạng thái", w: 110 },
  { key: "nguoi", label: "Người phụ trách", w: 150 },
  { key: "tao", label: "Ngày tạo", w: 100 },
];
const COT_TON: CotLenh = { key: "ton", label: "Có sẵn trong kho", w: 132, n: true };

export const COT_THEO_TAB: Record<TabLenh, CotLenh[]> = { cho: [...COT, COT_TON], lenh: COT };

export const COT_CHUA_CO_LENH: CotLenh[] = [
  { key: "don", label: "Đơn", coDinh: true, w: 130 },
  { key: "sp", label: "Sản phẩm", w: 280 },
  { key: "khach", label: "Khách hàng", w: 220 },
  { key: "sl", label: "Số lượng đặt", w: 130, n: true },
  { key: "han", label: "Hạn giao", w: 110 },
  { key: "ton", label: "Có sẵn trong kho", w: 140, n: true },
  { key: "tao", label: "Ngày tạo đơn", w: 120 },
];

export const MAU_TT_LENH: Record<LsxTrangThai, MauTT> = {
  nhap: "slate",
  cho_bo_sung: "slate",
  san_sang: "cyan",
  da_lap_ke_hoach: "xanh",
  da_phat_hanh: "la",
  da_dong: "xam",
};

export const conNhap = (tt: LsxTrangThai | null) => tt === "nhap" || tt === "cho_bo_sung";
/** Trước khi phát hành thì còn ghép, rút được (máy chủ vẫn là cửa kiểm cuối). */
export const chuaPhatHanh = (tt: LsxTrangThai | null) => conNhap(tt) || tt === "san_sang";
export const khoaDonVi = (d: { loai: string; id: number }) => `${d.loai}:${d.id}`;
/** Một bài tính bằng số lệnh trong bài. */
export const soLenhCua = (ds: Iterable<DonViLsx>) =>
  [...ds].reduce((s, d) => s + (d.loai === "bai" ? d.con.length : 1), 0);

export function mauIn(a: number | null, b: number | null, cach: string | null): string {
  if (!a && !b) return "";
  if (!b) return cach === "tu_tro" ? `${a} màu tự trở` : cach === "tro_nhip" ? `${a} màu trở nhíp` : `${a} màu 1 mặt`;
  return a === b ? `${a} màu 2 mặt` : `${a ?? 0} màu và ${b} màu`;
}

/** Khổ in ấn luôn tính bằng mm nên ô không nhắc lại đơn vị. */
export function kho(dai: number | null, rong: number | null): string {
  if (dai && rong) return `${num(Math.min(dai, rong))} × ${num(Math.max(dai, rong))}`;
  const mot = dai || rong;
  return mot ? num(mot) : "";
}

const so = (v: number | null, dvt: string | null): ReactNode =>
  v == null ? null : <>{num(v)}<span className="lds-u">{nhanDonVi(dvt)}</span></>;

export function ChipGap() {
  return <span className="khsx-cach"><ChipTT mau="do" vuong title="Đơn hoặc lệnh gấp">Gấp</ChipTT></span>;
}

/** Trong kho không có thì để trống. */
const tonKho = (d: { ton_san: number | null; ton_dvt: string | null }) => (d.ton_san ? so(d.ton_san, d.ton_dvt) : null);

function han(v: string | null): ReactNode {
  if (!v) return null;
  const cls = classHan(v);
  return (
    <span className={cls === "khsx-date--late" ? "lds-do" : cls === "khsx-date--soon" ? "lds-vang" : undefined}>
      {ngayVN(v)}
    </span>
  );
}

/** Cột chữ dài: xuống dòng thay vì cắt. */
const DAI = new Set(["sp", "giay", "mau", "khach", "nguoi"]);

const Nhieu = () => <span className="lds-mu">Nhiều</span>;

/** Mọi ô trừ ô mã (ô mã có mũi tên, nút Rút nên lưới tự vẽ). */
export function OLuoi({ cot, d, tab }: { cot: CotLenh; d: DonViLsx; tab: TabLenh }) {
  const khac = (...k: string[]) => k.some((x) => d.nhieu.includes(x));
  let noi: ReactNode = null;
  let title: string | undefined;
  switch (cot.key) {
    case "sp":
      noi = khac("ten") ? <Nhieu /> : d.ten;
      title = d.ten ?? undefined;
      if (d.loai === "bai") noi = <>{noi}<span className="lds-tag">{d.con.length} lệnh</span></>;
      break;
    case "giay":
      noi = khac("giay_ten") ? <Nhieu /> : d.giay_ten;
      title = d.giay_ten ?? undefined;
      break;
    case "gsm":
      noi = khac("dinh_luong") ? <Nhieu /> : d.dinh_luong ? <>{num(d.dinh_luong)}<span className="lds-u">g/m²</span></> : null;
      break;
    case "khogiay":
      noi = khac("kho_giay_dai", "kho_giay_rong") ? <Nhieu /> : kho(d.kho_giay_dai, d.kho_giay_rong);
      break;
    case "khoin":
      noi = khac("kho_in_dai", "kho_in_rong") ? <Nhieu /> : kho(d.kho_in_dai, d.kho_in_rong);
      break;
    case "mau":
      noi = khac("so_mau_a", "so_mau_b", "quy_cach_in") ? <Nhieu /> : mauIn(d.so_mau_a, d.so_mau_b, d.quy_cach_in);
      break;
    case "sl":
      noi = khac("so_luong_dat", "don_vi_tinh") ? <Nhieu /> : so(d.so_luong_dat, d.don_vi_tinh);
      break;
    case "han":
      noi = khac("han_giao_khach") ? <Nhieu /> : han(d.han_giao_khach);
      break;
    case "don":
      noi = khac("order_id", "order_no") ? <Nhieu /> : d.order_no;
      break;
    case "khach":
      noi = khac("customer_name") ? <Nhieu /> : tenKhachGon(d.customer_name);
      title = d.customer_name ?? undefined;
      break;
    case "nguoi":
      noi = d.nguoi_phu_trach_ten;
      title = d.nguoi_phu_trach_ten ?? undefined;
      break;
    case "tao":
      noi = ngayDayDu(d.created_at);
      title = ngayGioDayDu(d.created_at);
      break;
    case "ton":
      noi = tonKho(d);
      break;
    case "tt":
      noi = tab === "cho"
        ? (d.nguoi_phu_trach_id ? <ChipTT mau="xanh">Đã giao</ChipTT> : <ChipTT mau="cam">Chưa giao</ChipTT>)
        : d.trang_thai && <ChipTT mau={MAU_TT_LENH[d.trang_thai] ?? "slate"}>{nhanTrangThaiLsx(d.trang_thai)}</ChipTT>;
      break;
  }
  return <td className={cot.n ? "n" : DAI.has(cot.key) ? "gb-hai-dong" : undefined} title={title}>{noi}</td>;
}

export function OChuaCoLenh({ cot, d }: { cot: CotLenh; d: DongChuaCoLenh }) {
  let noi: ReactNode = null;
  let title: string | undefined;
  switch (cot.key) {
    case "don": noi = <>{d.order_no}{d.is_rush && <ChipGap />}</>; break;
    case "sp": noi = title = d.ten; break;
    case "khach": noi = tenKhachGon(d.customer_name); title = d.customer_name ?? undefined; break;
    case "sl": noi = so(d.so_luong_dat, d.don_vi_tinh); break;
    case "han": noi = han(d.han_giao_khach); break;
    case "ton": noi = tonKho(d); break;
    case "tao": noi = d.created_at ? ngayDayDu(d.created_at) : null; break;
  }
  return <td className={cot.n ? "n" : DAI.has(cot.key) ? "gb-hai-dong" : undefined} title={title}>{noi}</td>;
}
