/** Thanh lọc của màn Lệnh sản xuất: hai tab "Hàng chờ tiếp nhận" và "Lệnh sản xuất", mỗi tab một bộ lọc.
 *  Lọc và đếm ở máy chủ; thanh lọc chung lo giao diện.
 *
 *  Một màn chỉ có MỘT dấu `?man=` trên URL, nên hai tab chung một trạng thái: khoá của hàng chờ mang tiền
 *  tố `c_` (`c_ky`, `c_khach`…) để không đè khoá của bảng lệnh. */
import { useEffect, useMemo, useState } from "react";
import { Factory, FileText, UserCheck, Users } from "lucide-react";

import type { LuaChonLoc, ThamSoLoc } from "../../api/client";
import { lsxGhepApi } from "../../api/lsxGhep";
import { useAuth } from "../../auth/useAuth";
import type { GiaTriUrl } from "../ke-toan/shared/urlMan";
import { kyLenUrl, kyTuUrl, soLenUrl, soTuUrl, type KyDS } from "../thanh-loc/ky-danh-sach";
import { chuThanhId, idThanhChu } from "../thanh-loc/lua-chon";
import type { DieuKien, GiaTriDK } from "../thanh-loc/thanh-loc";

export const MOC_LENH_KHSX: [string, string][] = [
  ["tao", "Ngày tạo"],
  ["han_giao", "Hạn giao khách"],
];

export type LocLenhKhsx = {
  khach?: number;
  nguoi?: number;
  don?: number;
  /** Mã đơn đang lọc (DH012), ghi kèm `don`: đơn vừa hết lệnh không còn trong danh sách chọn, thiếu nhãn
   *  này thì thẻ lọc chỉ biết id nội bộ ("Đơn hàng là 40"). Chọn đơn khác từ menu thì nhãn tự bỏ. */
  nhan?: string;
  gia_cong?: "chua_dat" | "da_dat" | "tron_goi";
};

const GIA_CONG: GiaTriDK[] = [
  { value: "chua_dat", nhan: "Chưa đặt" },
  { value: "da_dat", nhan: "Đã đặt" },
  { value: "tron_goi", nhan: "Trọn gói" },
];

export function thamSoLocLenhKhsx(loc: LocLenhKhsx): ThamSoLoc {
  return {
    customer_id: loc.khach, nguoi_phu_trach_id: loc.nguoi, order_id: loc.don, gia_cong: loc.gia_cong,
  };
}

function giaCongTuUrl(v: string | null): LocLenhKhsx["gia_cong"] {
  return GIA_CONG.some((g) => g.value === v) ? (v as LocLenhKhsx["gia_cong"]) : undefined;
}

// --- Trạng thái chung của màn + URL ---------------------------------------------------------
export type LocTab = { ky: KyDS; loc: LocLenhKhsx };
export type LocKhsx = { cho: LocTab; lenh: LocTab };

export const LOC_KHSX_TRONG: LocKhsx = {
  cho: { ky: { loai: "tat_ca", moc: "tao" }, loc: {} },
  lenh: { ky: { loai: "tat_ca", moc: "tao" }, loc: {} },
};

function boTienTo(p: URLSearchParams, tienTo: string): URLSearchParams {
  const ra = new URLSearchParams();
  p.forEach((v, k) => {
    if (k.startsWith(tienTo)) ra.set(k.slice(tienTo.length), v);
  });
  return ra;
}

function tabTuUrl(p: URLSearchParams): LocTab {
  const don = soTuUrl(p.get("don"));
  return {
    ky: kyTuUrl(p, MOC_LENH_KHSX.map(([m]) => m), "tao"),
    loc: {
      khach: soTuUrl(p.get("khach")),
      nguoi: soTuUrl(p.get("nguoi")),
      don,
      nhan: don != null ? p.get("dn") || undefined : undefined,
      gia_cong: giaCongTuUrl(p.get("gc")),
    },
  };
}

function tabLenUrl({ ky, loc }: LocTab): GiaTriUrl {
  return {
    ...kyLenUrl(ky, "tao"),
    khach: soLenUrl(loc.khach),
    nguoi: soLenUrl(loc.nguoi),
    don: soLenUrl(loc.don),
    dn: loc.don != null ? loc.nhan : undefined,
    gc: loc.gia_cong,
  };
}

export function locKhsxTuUrl(p: URLSearchParams): LocKhsx {
  return { cho: tabTuUrl(boTienTo(p, "c_")), lenh: tabTuUrl(p) };
}

export function locKhsxLenUrl(t: LocKhsx): GiaTriUrl {
  return {
    ...tabLenUrl(t.lenh),
    ...Object.fromEntries(Object.entries(tabLenUrl(t.cho)).map(([k, v]) => [`c_${k}`, v])),
  };
}

/** Nạp lại khi `tick` đổi: đơn mới xuống là có khách, đơn mới để chọn. */
function useLuaChonTick(nap: (token: string) => Promise<LuaChonLoc[]>, tick: number): GiaTriDK[] {
  const { token } = useAuth();
  const [ds, setDs] = useState<GiaTriDK[]>([]);
  useEffect(() => {
    if (!token) return;
    let song = true;
    nap(token)
      .then((r) => {
        if (song) setDs(r.map((o) => ({ value: String(o.id), nhan: o.ten, so: o.so })));
      })
      .catch(() => {
        if (song) setDs([]);
      });
    return () => {
      song = false;
    };
    // `nap` đổi theo từng lượt vẽ nhưng luôn gọi cùng một đường.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, tick]);
  return ds;
}

/** Giá trị đang lọc mà danh sách máy chủ không còn (hoặc chưa) liệt kê thì bổ sung, để thẻ lọc có tên. */
function themNeuThieu(ds: GiaTriDK[], id: number | undefined, nhan: string | null | undefined): GiaTriDK[] {
  if (id == null || !nhan || ds.some((g) => g.value === String(id))) return ds;
  return [...ds, { value: String(id), nhan }];
}

const dkKhach = (giaTri: GiaTriDK[]): DieuKien<LocLenhKhsx> => ({
  khoa: "khach", nhan: "Khách hàng", icon: Users, kieu: "mot", tim: true, giaTri,
  doc: (l) => idThanhChu(l.khach),
  ghi: (l, v) => ({ ...l, khach: chuThanhId(v) }),
});
const dkNguoi = (giaTri: GiaTriDK[]): DieuKien<LocLenhKhsx> => ({
  khoa: "nguoi", nhan: "Người phụ trách", icon: UserCheck, kieu: "mot", tim: true, giaTri,
  doc: (l) => idThanhChu(l.nguoi),
  ghi: (l, v) => ({ ...l, nguoi: chuThanhId(v) }),
});

const RONG: Promise<LuaChonLoc[]> = Promise.resolve([]);

/** Ô lọc của tab Hàng chờ tiếp nhận. `tat` = người xem không có tab này, gọi máy chủ chỉ ăn 403. */
export function useDieuKienCho(tick: number, tat = false): DieuKien<LocLenhKhsx>[] {
  const khach = useLuaChonTick((t) => (tat ? RONG : lsxGhepApi.oLoc(t, "khach", "cho")), tick);
  const nguoi = useLuaChonTick((t) => (tat ? RONG : lsxGhepApi.oLoc(t, "phu-trach", "cho")), tick);
  return [dkKhach(khach), dkNguoi(nguoi)];
}

/** Ô lọc khi đang xem chip Chưa có lệnh: dòng đơn chưa có người phụ trách nên chỉ còn khách. */
export function useDieuKienChuaCoLenh(tick: number, tat = false): DieuKien<LocLenhKhsx>[] {
  return [dkKhach(useLuaChonTick((t) => (tat ? RONG : lsxGhepApi.chuaCoLenhKhach(t)), tick))];
}

export function useDieuKienLenhKhsx(tick: number, locDangAp?: LocLenhKhsx): DieuKien<LocLenhKhsx>[] {
  const { user } = useAuth();
  const khach = useLuaChonTick((t) => lsxGhepApi.oLoc(t, "khach", "lenh"), tick);
  const nguoiMayChu = useLuaChonTick((t) => lsxGhepApi.oLoc(t, "phu-trach", "lenh"), tick);
  const donMayChu = useLuaChonTick((t) => lsxGhepApi.oLoc(t, "don", "lenh"), tick);
  const don = useMemo(
    () => themNeuThieu(donMayChu, locDangAp?.don, locDangAp?.nhan),
    [donMayChu, locDangAp?.don, locDangAp?.nhan],
  );
  // Nút "Của tôi" lọc theo chính mình kể cả khi mình chưa có lệnh nào.
  const nguoi = useMemo(
    () => (locDangAp?.nguoi === user?.id ? themNeuThieu(nguoiMayChu, user?.id, user?.name) : nguoiMayChu),
    [nguoiMayChu, locDangAp?.nguoi, user?.id, user?.name],
  );
  return [
    dkKhach(khach),
    {
      khoa: "don", nhan: "Đơn hàng", icon: FileText, kieu: "mot", tim: true, giaTri: don,
      doc: (l) => idThanhChu(l.don),
      ghi: (l, v) => ({ ...l, don: chuThanhId(v), nhan: undefined }),
    },
    dkNguoi(nguoi),
    {
      khoa: "gia_cong", nhan: "Thuê gia công", icon: Factory, kieu: "mot", giaTri: GIA_CONG,
      doc: (l) => l.gia_cong,
      ghi: (l, v) => ({ ...l, gia_cong: giaCongTuUrl(v ?? null) }),
    },
  ];
}
