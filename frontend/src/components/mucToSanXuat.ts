import type { NavItem } from "./Sidebar";

/**
 * Mục động dưới khối "Tổ sản xuất" (Việc của tổ + Kế hoạch từng bộ phận).
 * Bản cài bật phân hệ `san_xuat_tai_xuong` (In Hà Phương) thay cả hai bằng MỘT màn "Sản xuất tại
 * xưởng" nên khối này trống; `phanHeTat` là tập phân hệ đang TẮT, như `useTat()` đọc.
 */
export function mucToSanXuat(
  items: NavItem[],
  phanHeTat: ReadonlySet<string>,
): NavItem[] {
  return phanHeTat.has("san_xuat_tai_xuong") ? items : [];
}
