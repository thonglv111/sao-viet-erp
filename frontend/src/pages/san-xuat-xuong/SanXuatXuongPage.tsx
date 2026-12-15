// Màn "Sản xuất tại xưởng" (In Hà Phương, cờ `san_xuat_tai_xuong`): một người nhập hộ cả xưởng.
// Nhìn theo LỆNH, không theo tổ. Danh sách → mở một lệnh ra chuỗi công đoạn; mọi thao tác ghi dùng
// lại endpoint `/api/san-xuat/...` sẵn có, quyền đọc từ module `san_xuat_xuong` (4 ô trên ma trận).
import { useNapTenDonVi } from "../tenDonVi";
import { useCallback, useMemo } from "react";
import type { LocLenhXuong, TrangThaiLenhXuong } from "../../api/sanXuatXuong";
import { useLocMan } from "../thanh-loc/useLocMan";
import { khoangKy, kyLenUrl, kyTuUrl, type KyDS } from "../thanh-loc/ky-danh-sach";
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
  ghi: boolean;
  vt: boolean;
  kcs: boolean;
  /** Kỳ lọc theo hạn giao khách (hoặc ngày tạo lệnh). */
  ky: KyDS;
}

const MOC_MAC_DINH = "han_giao";
const MAN_TRONG: ManXuong = {
  lsx: null, q: "", tt: [], ghi: false, vt: false, kcs: false, ky: { loai: "tat_ca", moc: MOC_MAC_DINH },
};
const TRANG_THAI_HOP_LE: TrangThaiLenhXuong[] = ["chua_bat_dau", "dang_lam", "tam_dung", "hoan_thanh"];

const docMan = (p: URLSearchParams): ManXuong => {
  const lsx = Number(p.get("lsx"));
  return {
    lsx: Number.isFinite(lsx) && lsx > 0 ? lsx : null,
    q: p.get("q") ?? "",
    tt: (p.get("tt") ?? "").split(",").filter((t): t is TrangThaiLenhXuong =>
      (TRANG_THAI_HOP_LE as string[]).includes(t)),
    ghi: p.get("ghi") === "1",
    vt: p.get("vt") === "1",
    kcs: p.get("kcs") === "1",
    ky: kyTuUrl(p, MOC_XUONG.map(([m]) => m), MOC_MAC_DINH),
  };
};
const ghiMan = (m: ManXuong) => ({
  lsx: m.lsx != null ? String(m.lsx) : undefined,
  q: m.q || undefined,
  tt: m.tt.length ? m.tt.join(",") : undefined,
  ghi: m.ghi ? "1" : undefined,
  vt: m.vt ? "1" : undefined,
  kcs: m.kcs ? "1" : undefined,
  ...kyLenUrl(m.ky, MOC_MAC_DINH),
});

/** Bộ lọc gửi lên máy chủ — cùng một bộ cho danh sách và cho "lệnh trước / lệnh sau". */
export function locTuMan(m: ManXuong): LocLenhXuong {
  const k = khoangKy(m.ky);
  return {
    ...(k ? { tu_ngay: k.tu, den_ngay: k.den, moc: m.ky.moc as "tao" | "han_giao" } : {}),
    q: m.q || undefined,
    trang_thai: m.tt.length ? m.tt : undefined,
    co_viec_can_ghi: m.ghi || undefined,
    cho_vat_tu: m.vt || undefined,
    loi_kcs_cho_xem: m.kcs || undefined,
  };
}

export function SanXuatXuongPage({ eventTick, onXemCongViec }: { eventTick?: number; onXemCongViec?: (id: number | null) => void }) {
  useNapTenDonVi();   // nhãn đơn vị/chặng ("tờ in", "thành phẩm") — không nạp thì hiện mã thô "to", "cai"
  const [man, setMan] = useLocMan("san-xuat-xuong", MAN_TRONG, docMan, ghiMan);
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
