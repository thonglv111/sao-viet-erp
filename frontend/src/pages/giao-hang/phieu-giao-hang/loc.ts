/** Bộ lọc màn PHIẾU GIAO HÀNG: kỳ theo Ngày giao + điều kiện → tham số máy chủ + URL. Hàm thuần;
 *  lọc, đếm, phân trang chạy ở MÁY CHỦ. */
import { Flag, User, Users, Warehouse } from "lucide-react";

import type { PhieuGiaoBoLoc, PhieuGiaoThamSo, TabPhieu, TrangThaiPhieu } from "../../../api/phieuGiaoHang";
import type { MauTT } from "../../../components/LuoiDs";
import { khoangKy, type KyDS } from "../../thanh-loc/ky-danh-sach";
import { chuThanhId, idThanhChu } from "../../thanh-loc/lua-chon";
import { soLenUrl, soTuUrl } from "../../thanh-loc/ky-danh-sach";
import type { DieuKien } from "../../thanh-loc/thanh-loc";
import type { GiaTriUrl } from "../../ke-toan/shared/urlMan";

export const MAN = "phieu-giao-hang";
export const MOC: [string, string][] = [["giao", "Ngày giao"]];

export const NHAN_TT: Record<TrangThaiPhieu, string> = {
  nhap: "Nháp",
  cho_duyet: "Chờ duyệt",
  bi_tra_lai: "Bị trả lại",
  cho_kho: "Chờ kho xuất",
  xuat_mot_phan: "Kho xuất một phần",
  cho_hoa_don: "Chờ lập hóa đơn",
  hoa_don_mot_phan: "Đã lập hóa đơn một phần",
  hoan_thanh: "Hoàn thành",
  da_tra_hang: "Đã trả hàng",
  da_huy: "Đã hủy",
};

/** Mỗi trạng thái một sắc (bộ `--tt-*`). */
export const MAU_TT: Record<TrangThaiPhieu, MauTT> = {
  nhap: "slate",
  cho_duyet: "vang",
  bi_tra_lai: "do",
  cho_kho: "cyan",
  xuat_mot_phan: "xanh",
  cho_hoa_don: "cam",
  hoa_don_mot_phan: "tim",
  hoan_thanh: "la",
  da_tra_hang: "cham",
  da_huy: "xam",
};

export const NHAN_TAB: [TabPhieu, string][] = [
  ["tat_ca", "Tất cả"],
  ["hom_nay", "Giao hôm nay"],
  ["cho_hoa_don", "Chờ lập hóa đơn"],
  ["nhap", "Nháp"],
];

export interface LocPhieuGiao {
  tab: TabPhieu;
  da_huy: boolean;
  khach?: number;
  kho?: number;
  lap?: number;
  tt?: TrangThaiPhieu;
  /** "cot" (tăng) hoặc "-cot" (giảm); vắng = phiếu trong ngày và phiếu chờ hóa đơn ở trên. */
  sx?: string;
}

const COT_SAP = ["ma", "tam_tinh", "trang_thai", "ngay_giao"] as const;

function sapXep(sx: string | undefined): Pick<PhieuGiaoThamSo, "sap_xep" | "chieu"> {
  const cot = COT_SAP.find((c) => c === sx?.replace("-", ""));
  return cot ? { sap_xep: cot, chieu: sx!.startsWith("-") ? "desc" : "asc" } : {};
}

export const LOC_TRONG: LocPhieuGiao = { tab: "tat_ca", da_huy: false };

export function soDieuKien(l: LocPhieuGiao): number {
  return [l.khach, l.kho, l.lap, l.tt].filter((v) => v != null).length;
}

export function thamSoLoc(l: LocPhieuGiao, tim: string, ky: KyDS): PhieuGiaoThamSo {
  const k = khoangKy(ky);
  return {
    tab: l.tab === "tat_ca" ? undefined : l.tab,
    q: tim.trim() || undefined,
    khach_id: l.khach,
    kho_id: l.kho,
    nguoi_lap_id: l.lap,
    trang_thai: l.tt,
    tu: k?.tu,
    den: k?.den,
    da_huy: l.da_huy || undefined,
    ...sapXep(l.sx),
  };
}

export function locTuUrl(p: URLSearchParams | null): { tim: string; loc: LocPhieuGiao } {
  if (!p) return { tim: "", loc: LOC_TRONG };
  const tab = NHAN_TAB.find(([k]) => k === p.get("tab"))?.[0] ?? "tat_ca";
  const tt = p.get("tt");
  return {
    tim: p.get("q") ?? "",
    loc: {
      tab,
      da_huy: p.get("huy") === "1",
      khach: soTuUrl(p.get("khach")),
      kho: soTuUrl(p.get("kho")),
      lap: soTuUrl(p.get("lap")),
      tt: tt && tt in NHAN_TT ? (tt as TrangThaiPhieu) : undefined,
      sx: sapXep(p.get("sx") ?? undefined).sap_xep ? p.get("sx")! : undefined,
    },
  };
}

export function locLenUrl(l: LocPhieuGiao, tim: string): GiaTriUrl {
  return {
    q: tim.trim() || undefined,
    tab: l.tab === "tat_ca" ? undefined : l.tab,
    huy: l.da_huy ? "1" : undefined,
    khach: soLenUrl(l.khach),
    kho: soLenUrl(l.kho),
    lap: soLenUrl(l.lap),
    tt: l.tt,
    sx: l.sx,
  };
}

const giaTri = (ds: { id: number; ten: string }[] = []) => ds.map((x) => ({ value: String(x.id), nhan: x.ten }));

export function dieuKienPhieu(b: PhieuGiaoBoLoc | null): DieuKien<LocPhieuGiao>[] {
  return [
    {
      khoa: "khach", nhan: "Khách hàng", icon: Users, kieu: "mot", tim: true,
      giaTri: giaTri(b?.khach),
      doc: (l) => idThanhChu(l.khach),
      ghi: (l, v) => ({ ...l, khach: chuThanhId(v) }),
    },
    {
      khoa: "kho", nhan: "Kho xuất", icon: Warehouse, kieu: "mot",
      giaTri: giaTri(b?.kho),
      doc: (l) => idThanhChu(l.kho),
      ghi: (l, v) => ({ ...l, kho: chuThanhId(v) }),
    },
    {
      khoa: "lap", nhan: "Người lập", icon: User, kieu: "mot", tim: true,
      giaTri: giaTri(b?.nguoi_lap),
      doc: (l) => idThanhChu(l.lap),
      ghi: (l, v) => ({ ...l, lap: chuThanhId(v) }),
    },
    {
      khoa: "tt", nhan: "Trạng thái", icon: Flag, kieu: "mot",
      giaTri: Object.entries(NHAN_TT).map(([value, nhan]) => ({ value, nhan })),
      doc: (l) => l.tt,
      ghi: (l, v) => ({ ...l, tt: v as TrangThaiPhieu | undefined }),
    },
  ];
}
