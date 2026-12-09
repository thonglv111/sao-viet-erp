/** Điều kiện lọc của ba danh sách HCNS trong màn Chấm công (06/10/2026): Nhật ký chấm công,
 *  Đi muộn / về sớm (hàng duyệt), Yêu cầu chỉnh công. Lọc, đếm tab, phân trang ở máy chủ. */
import { useMemo } from "react";
import { Clock, MapPin, ScanFace } from "lucide-react";

import { api, type ThamSoLoc } from "../../../api/client";
import { useTat } from "../../../auth/permissions";
import type { GiaTriUrl } from "../../ke-toan/shared/urlMan";
import { soLenUrl, soTuUrl } from "../../thanh-loc/ky-danh-sach";
import { chuThanhId, idThanhChu, useLuaChonLoc } from "../../thanh-loc/lua-chon";
import type { DieuKien, GiaTriDK } from "../../thanh-loc/thanh-loc";
import {
  dkNhanVien,
  dkPhong,
  nguoiLenUrl,
  nguoiTuUrl,
  thamSoNguoi,
  type LocNguoi,
} from "../dieu-kien-don";

/** Mã màn trên URL = mục thanh bên. */
export const MAN_CHAM_CONG = "cham-cong";

// --- Nhật ký chấm công --------------------------------------------------------

/** Nhãn ảnh khuôn mặt — chỉ người có ô "Xem ảnh chấm công" mới thấy điều kiện này. */
export type NhanLoc = "khong_dung" | "nghi_gia" | "khong_ro" | "khong_anh" | "da_bo";
export const NHAN_LOC: { value: NhanLoc; nhan: string }[] = [
  { value: "khong_dung", nhan: "Không đúng mặt" },
  { value: "nghi_gia", nhan: "Nghi mặt giả" },
  { value: "khong_ro", nhan: "Không rõ mặt" },
  { value: "khong_anh", nhan: "Không có ảnh" },
  { value: "da_bo", nhan: "Đã thu hồi" },
];
const laNhan = (v: string): v is NhanLoc => NHAN_LOC.some((n) => n.value === v);

/** Nhãn bày ra để chọn: "Nghi mặt giả" chỉ có khi phân hệ `nhan_mat_gia` bật. */
export function useNhanLoc(): typeof NHAN_LOC {
  const coNghiGia = !useTat()("nhan_mat_gia");
  return useMemo(() => NHAN_LOC.filter((n) => coNghiGia || n.value !== "nghi_gia"), [coNghiGia]);
}

export type LocNhatKy = LocNguoi & { diem?: number; nhan?: NhanLoc[] };
export const LOC_NK_TRONG: LocNhatKy = {};
export const MOC_NK: [string, string][] = [["cham", "Giờ chấm"], ["tao", "Ngày tạo"]];

export const thamSoLocNhatKy = (l: LocNhatKy): ThamSoLoc => ({
  ...thamSoNguoi(l),
  diem: l.diem,
  nhan: l.nhan?.length ? l.nhan : undefined,
});
export const locNhatKyTuUrl = (p: URLSearchParams): LocNhatKy => {
  const nhan = (p.get("nhan") ?? "").split(",").filter(laNhan);
  return { ...nguoiTuUrl(p), diem: soTuUrl(p.get("diem")), nhan: nhan.length ? nhan : undefined };
};
export const locNhatKyLenUrl = (l: LocNhatKy): GiaTriUrl => ({
  ...nguoiLenUrl(l),
  diem: soLenUrl(l.diem),
  nhan: l.nhan?.length ? l.nhan.join(",") : undefined,
});

/** `xemAnh` = có quyền xem ảnh và cờ khuôn mặt bật. */
export function useDieuKienNhatKy(xemAnh = false): DieuKien<LocNhatKy>[] {
  const nhanLoc = useNhanLoc();
  const nv = useLuaChonLoc((t) => api.attendance.locLogs(t, "nhan_vien"));
  const phong = useLuaChonLoc((t) => api.attendance.locLogs(t, "phong"));
  const diem = useLuaChonLoc((t) => api.attendance.locLogs(t, "diem"));
  return [
    dkNhanVien<LocNhatKy>(nv),
    dkPhong<LocNhatKy>(phong),
    {
      khoa: "diem", nhan: "Điểm chấm công", icon: MapPin, kieu: "mot", tim: true, giaTri: diem,
      doc: (l) => idThanhChu(l.diem),
      ghi: (l, v) => ({ ...l, diem: chuThanhId(v) }),
    },
    ...(xemAnh
      ? [{
          khoa: "nhan", nhan: "Nhãn", icon: ScanFace, kieu: "nhieu" as const, giaTri: nhanLoc,
          doc: (l: LocNhatKy) => l.nhan ?? [],
          ghi: (l: LocNhatKy, v: string[]) => ({ ...l, nhan: v.filter(laNhan) }),
        }]
      : []),
  ];
}

// --- Đi muộn / về sớm ----------------------------------------------------------

export type KieuVang = "late" | "early" | "half" | "mid";
export type LocDiMuon = LocNguoi & { kieu: KieuVang[] };
export const LOC_DM_TRONG: LocDiMuon = { kieu: [] };
export const MOC_DM: [string, string][] = [["tao", "Ngày tạo"], ["ngay_cong", "Ngày công"]];

const KIEU: GiaTriDK[] = [
  { value: "late", nhan: "Đi muộn" },
  { value: "early", nhan: "Về sớm" },
  { value: "half", nhan: "Nghỉ nửa buổi" },
  { value: "mid", nhan: "Vắng giữa ca" },
];
const laKieu = (v: string): v is KieuVang => KIEU.some((k) => k.value === v);

export const thamSoLocDiMuon = (l: LocDiMuon): ThamSoLoc => ({ ...thamSoNguoi(l), kieu: l.kieu });
export const locDiMuonTuUrl = (p: URLSearchParams): LocDiMuon => ({
  ...nguoiTuUrl(p),
  kieu: (p.get("kieu") ?? "").split(",").filter(laKieu),
});
export const locDiMuonLenUrl = (l: LocDiMuon): GiaTriUrl => ({
  ...nguoiLenUrl(l),
  kieu: l.kieu.length ? l.kieu.join(",") : undefined,
});

/** `coQuyen` = có ô Duyệt đi muộn — không có thì khỏi hỏi máy chủ (sẽ 403). */
export function useDieuKienDiMuon(coQuyen: boolean): DieuKien<LocDiMuon>[] {
  const nv = useLuaChonLoc((t) => (coQuyen ? api.lateEarly.loc(t, "nhan_vien") : Promise.resolve([])));
  const phong = useLuaChonLoc((t) => (coQuyen ? api.lateEarly.loc(t, "phong") : Promise.resolve([])));
  return [
    {
      // Kiểu vắng suy theo ca mặc định của từng người — máy chủ suy và lọc (06/10/2026).
      khoa: "kieu", nhan: "Kiểu vắng", icon: Clock, kieu: "nhieu", giaTri: KIEU,
      doc: (l) => l.kieu,
      ghi: (l, v) => ({ ...l, kieu: v.filter(laKieu) }),
    },
    dkNhanVien<LocDiMuon>(nv),
    dkPhong<LocDiMuon>(phong),
  ];
}

// --- Yêu cầu chỉnh công ---------------------------------------------------------

export type LocChinhCong = LocNguoi;
export const LOC_CC_TRONG: LocChinhCong = {};
export const MOC_CC: [string, string][] = [["tao", "Ngày tạo"], ["ngay_cong", "Ngày công"]];

export function useDieuKienChinhCong(): DieuKien<LocChinhCong>[] {
  const nv = useLuaChonLoc((t) => api.attendance.locAdjustRequests(t, "nhan_vien"));
  const phong = useLuaChonLoc((t) => api.attendance.locAdjustRequests(t, "phong"));
  return [dkNhanVien<LocChinhCong>(nv), dkPhong<LocChinhCong>(phong)];
}
