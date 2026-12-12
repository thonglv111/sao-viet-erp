// Khuôn của một bước trong phiếu tính giá (12/12/2026): bước dùng được nhiều khuôn, vừa khuôn có
// sẵn (chọn khuôn của khách, không tính tiền) vừa khuôn làm mới (gõ tiền từng cái). Thuần dữ liệu.
import type { KhuonCuaKhach, KhuonDongIn } from "../api/client";

export type NguonKhuon = "co_san" | "lam_moi";

export interface KhuonDong {
  uid: string;
  nguon: NguonKhuon;
  khuon_be_id: number | null;
  loai: string | null;
  dai_cm: number; // 0 = để trống
  rong_cm: number;
  chi_phi: number;
}

export interface BuocKhuon {
  khuons: KhuonDong[];
  /** Hai ô tick trên màn. "Có sẵn" bật được cả khi chưa chọn khuôn nào (khách chưa khai khuôn). */
  tick_co_san: boolean;
  tick_lam_moi: boolean;
  /** Tổng tiền các dòng làm mới; máy chủ tự chốt lại từ `khuons`. */
  phi_khuon: number;
  khuon_nguon: NguonKhuon | null;
}

let dem = 0;
const uidMoi = () => `kh${++dem}`;

function dung(khuons: KhuonDong[], tickCo: boolean, tickMoi: boolean): BuocKhuon {
  const moi = khuons.filter((k) => k.nguon === "lam_moi");
  return {
    khuons,
    tick_co_san: tickCo,
    tick_lam_moi: tickMoi,
    phi_khuon: moi.reduce((s, k) => s + (k.chi_phi || 0), 0),
    khuon_nguon: moi.length ? "lam_moi" : tickCo ? "co_san" : tickMoi ? "lam_moi" : null,
  };
}

const dongMoi = (loai: string | null, chi_phi = 0): KhuonDong => ({
  uid: uidMoi(), nguon: "lam_moi", khuon_be_id: null, loai, dai_cm: 0, rong_cm: 0, chi_phi,
});

export function khuonTuMayChu(r: {
  khuons?: KhuonDongIn[] | null;
  phi_khuon?: number | null;
  khuon_nguon?: NguonKhuon | null;
}): BuocKhuon {
  let khuons: KhuonDong[] = (r.khuons ?? []).map((k) => ({
    uid: uidMoi(),
    nguon: k.nguon,
    khuon_be_id: k.khuon_be_id ?? null,
    loai: k.loai ?? null,
    dai_cm: Number(k.dai_cm) || 0,
    rong_cm: Number(k.rong_cm) || 0,
    chi_phi: Number(k.chi_phi) || 0,
  }));
  // Phiếu chỉ có số tiền (chưa có dòng nào): thành một dòng làm mới để lưu lại không mất tiền.
  if (!khuons.length && Number(r.phi_khuon) > 0) khuons = [dongMoi(null, Number(r.phi_khuon))];
  return dung(
    khuons,
    khuons.some((k) => k.nguon === "co_san") || r.khuon_nguon === "co_san",
    khuons.some((k) => k.nguon === "lam_moi") || r.khuon_nguon === "lam_moi",
  );
}

export function goiKhuon(b: BuocKhuon): {
  khuons: KhuonDongIn[];
  phi_khuon: number;
  khuon_nguon: NguonKhuon | null;
} {
  return {
    khuons: b.khuons.map((k) => ({
      nguon: k.nguon,
      khuon_be_id: k.khuon_be_id,
      loai: k.loai,
      dai_cm: k.dai_cm || null,
      rong_cm: k.rong_cm || null,
      chi_phi: k.chi_phi,
    })),
    phi_khuon: b.phi_khuon,
    khuon_nguon: b.khuon_nguon,
  };
}

export function tickCoSan(b: BuocKhuon, bat: boolean): BuocKhuon {
  return dung(bat ? b.khuons : b.khuons.filter((k) => k.nguon !== "co_san"), bat, b.tick_lam_moi);
}

export function tickLamMoi(b: BuocKhuon, bat: boolean, loai: string | null): BuocKhuon {
  if (!bat) return dung(b.khuons.filter((k) => k.nguon !== "lam_moi"), b.tick_co_san, false);
  const coDong = b.khuons.some((k) => k.nguon === "lam_moi");
  return dung(coDong ? b.khuons : [...b.khuons, dongMoi(loai)], b.tick_co_san, true);
}

export function themDong(b: BuocKhuon, loai: string | null): BuocKhuon {
  return dung([...b.khuons, dongMoi(loai)], b.tick_co_san, true);
}

export function suaDong(b: BuocKhuon, uid: string, sua: Partial<KhuonDong>): BuocKhuon {
  return dung(
    b.khuons.map((k) => (k.uid === uid ? { ...k, ...sua } : k)), b.tick_co_san, b.tick_lam_moi,
  );
}

export function xoaDong(b: BuocKhuon, uid: string): BuocKhuon {
  return dung(b.khuons.filter((k) => k.uid !== uid), b.tick_co_san, b.tick_lam_moi);
}

export function chonKhuon(b: BuocKhuon, khuon: KhuonCuaKhach, bat: boolean): BuocKhuon {
  const bo = b.khuons.filter((k) => !(k.nguon === "co_san" && k.khuon_be_id === khuon.id));
  if (!bat) return dung(bo, b.tick_co_san, b.tick_lam_moi);
  const them: KhuonDong = {
    uid: uidMoi(), nguon: "co_san", khuon_be_id: khuon.id, loai: khuon.loai,
    dai_cm: Number(khuon.dai_cm) || 0, rong_cm: Number(khuon.rong_cm) || 0, chi_phi: 0,
  };
  return dung([...bo, them], true, b.tick_lam_moi);
}

/** Đổi khách: khuôn có sẵn là của khách cũ nên bỏ hết, khuôn làm mới giữ nguyên. */
export function boKhuonCoSan(b: BuocKhuon): BuocKhuon {
  return dung(b.khuons.filter((k) => k.nguon !== "co_san"), false, b.tick_lam_moi);
}
