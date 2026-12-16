// Màn "Sản xuất tại xưởng" (In Hà Phương, cờ `san_xuat_tai_xuong`): một người nhập hộ cả xưởng.
// Nhìn theo LỆNH, không theo tổ. Danh sách → mở một lệnh ra chuỗi công đoạn; mọi thao tác ghi dùng
// lại endpoint `/api/san-xuat/...` sẵn có, quyền đọc từ module `san_xuat_xuong` (4 ô trên ma trận).
import { useNapTenDonVi } from "../tenDonVi";
import { useCallback, useMemo } from "react";
import type { LocLenhXuong, TrangThaiLenhXuong } from "../../api/sanXuatXuong";
import { useLocMan } from "../thanh-loc/useLocMan";
import { khoangKy, kyLenUrl, kyTuUrl, soLenUrl, soTuUrl, type KyDS } from "../thanh-loc/ky-danh-sach";
import { ChiTietLenhXuong } from "./ChiTietLenhXuong";
import { DanhSachLenhXuong, MOC_XUONG } from "./DanhSachLenhXuong";
import "../rebuild-catalog.css";
import "../ke-toan/ke-toan.css";
import "./san-xuat-xuong.css";

/** Trạng thái màn, đi cả lên URL: gửi link là người nhận thấy đúng lệnh và đúng bộ lọc. */
export interface ManXuong {
  lsx: number | null;
  q: string;
  tt: TrangThaiLenhXuong[];
  /** Điều kiện "Cần lo" của nút Lọc: có việc cần ghi / chờ vật tư / lỗi KCS chờ xem (một lúc một cái). */
  lo?: CanLo;
  /** Khách hàng của đơn gốc. */
  khach?: number;
  /** Tên công đoạn đang làm (bước hiện tại của lệnh). */
  buoc?: string;
  /** Kỳ lọc theo ngày tạo lệnh (hoặc hạn giao khách). */
  ky: KyDS;
}

export type CanLo = "ghi" | "vt" | "kcs";
const CAN_LO: CanLo[] = ["ghi", "vt", "kcs"];

const MOC_MAC_DINH = "tao";
export const MAN_TRONG: ManXuong = { lsx: null, q: "", tt: [], ky: { loai: "tat_ca", moc: MOC_MAC_DINH } };
const TRANG_THAI_HOP_LE: TrangThaiLenhXuong[] = ["chua_bat_dau", "dang_lam", "tam_dung", "hoan_thanh"];

const docMan = (p: URLSearchParams): ManXuong => {
  const lsx = Number(p.get("lsx"));
  return {
    lsx: Number.isFinite(lsx) && lsx > 0 ? lsx : null,
    q: p.get("q") ?? "",
    tt: (p.get("tt") ?? "").split(",").filter((t): t is TrangThaiLenhXuong =>
      (TRANG_THAI_HOP_LE as string[]).includes(t)),
    lo: (CAN_LO as string[]).includes(p.get("lo") ?? "") ? (p.get("lo") as CanLo) : undefined,
    khach: soTuUrl(p.get("khach")),
    buoc: p.get("buoc") || undefined,
    ky: kyTuUrl(p, MOC_XUONG.map(([m]) => m), MOC_MAC_DINH),
  };
};
const ghiMan = (m: ManXuong) => ({
  lsx: m.lsx != null ? String(m.lsx) : undefined,
  q: m.q || undefined,
  tt: m.tt.length ? m.tt.join(",") : undefined,
  lo: m.lo,
  khach: soLenUrl(m.khach),
  buoc: m.buoc || undefined,
  ...kyLenUrl(m.ky, MOC_MAC_DINH),
});

/** Bộ lọc gửi lên máy chủ — cùng một bộ cho danh sách và cho "lệnh trước / lệnh sau". */
export function locTuMan(m: ManXuong): LocLenhXuong {
  const k = khoangKy(m.ky);
  return {
    ...(k ? { tu_ngay: k.tu, den_ngay: k.den, moc: m.ky.moc as "tao" | "han_giao" } : {}),
    q: m.q || undefined,
    trang_thai: m.tt.length ? m.tt : undefined,
    co_viec_can_ghi: m.lo === "ghi" || undefined,
    cho_vat_tu: m.lo === "vt" || undefined,
    loi_kcs_cho_xem: m.lo === "kcs" || undefined,
    khach_hang_id: m.khach,
    buoc: m.buoc,
  };
}

const boLenhDangMo = (m: ManXuong): ManXuong => ({ ...m, lsx: null });

export function SanXuatXuongPage({ eventTick, onXemCongViec }: { eventTick?: number; onXemCongViec?: (id: number | null) => void }) {
  useNapTenDonVi();   // nhãn đơn vị/chặng ("tờ in", "thành phẩm") — không nạp thì hiện mã thô "to", "cai"
  // Bộ nhớ theo màn chỉ giữ bộ lọc, không giữ lệnh đang mở: vào từ thanh bên luôn ra danh sách. Chỉ URL có
  // sẵn `lsx` (dán link, F5, Lệnh trước / sau) mới mở thẳng một lệnh.
  const [man, setMan] = useLocMan("san-xuat-xuong", MAN_TRONG, docMan, ghiMan, "san-xuat-xuong", boLenhDangMo);
  const loc = useMemo(() => locTuMan(man), [man]);
  const moLenh = useCallback((id: number | null) => setMan({ ...man, lsx: id }), [man, setMan]);

  return (
    <div className="sxx">
      {man.lsx == null ? (
        <DanhSachLenhXuong man={man} onMan={setMan} loc={loc} eventTick={eventTick} onMo={moLenh} />
      ) : (
        <ChiTietLenhXuong lsxId={man.lsx} loc={loc} eventTick={eventTick} onMo={moLenh} onXemCongViec={onXemCongViec} />
      )}
    </div>
  );
}
