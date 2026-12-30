// Phần tính của dải ghi sản lượng từng người (không có React): chấm nghìn, cộng tổng, xếp dòng, trùng tên.
import type { NguoiGhiXuong } from "../../api/sanXuatXuong";
import { docSo } from "./HopGhiSanLuongXuong";

export interface SoGo { tot: string; hong: string }
export type SoNguoiGo = Record<number, SoGo>;

/** Cộng số thập phân làm tròn 3 số lẻ (cột số của máy chủ), 0,1 + 0,2 không thành 0,30000000000000004. */
export const tron3 = (n: number) => Math.round(n * 1000) / 1000;

/** Chữ đang gõ thành chữ có chấm nghìn: chỉ giữ chữ số và MỘT dấu phẩy, phần lẻ tối đa 3 số. */
export function dinhDangSo(chu: string): string {
  const sach = chu.replace(/[^\d,]/g, "");
  const phay = sach.indexOf(",");
  let nguyen = (phay < 0 ? sach : sach.slice(0, phay)).replace(/^0+(?=\d)/, "");
  if (phay >= 0 && !nguyen) nguyen = "0";
  const cham = nguyen.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return phay < 0 ? cham : `${cham},${sach.slice(phay + 1).replace(/,/g, "").slice(0, 3)}`;
}

/** Vị trí con trỏ trong `moi` sao cho đứng sau đúng số ký tự có nghĩa (chữ số, dấu phẩy) như trước. */
export function viTriConTro(cu: string, viTri: number, moi: string): number {
  let con = cu.slice(0, viTri).replace(/[^\d,]/g, "").length;
  let i = 0;
  while (i < moi.length && con > 0) {
    if (moi[i] !== ".") con -= 1;
    i += 1;
  }
  return i;
}

/** Số vượt trần: 0 khi chưa vượt hoặc không có trần (`tran` null thì không chặn). */
export const soVuot = (tran: number | null, tot: number) => (tran != null && tot > tran + 1e-9 ? tron3(tot - tran) : 0);

export const soThanhChu = (n: number) => dinhDangSo(String(tron3(n)).replace(".", ","));

export const daGo = (s: SoGo | undefined) => !!s && (s.tot !== "" || s.hong !== "");

/** Ô trống là 0; chữ không đọc được thì NaN để khoá nút. */
const doc = (chu: string) => (chu === "" ? 0 : docSo(chu));
export const soCua = (s: SoGo | undefined) => ({ tot: doc(s?.tot ?? ""), hong: doc(s?.hong ?? "") });

/** Tổng của các người đang bày + hai bộ số gửi máy chủ (chỉ người có số). */
export function gopSo(ids: number[], so: SoNguoiGo) {
  let tot = 0, hong = 0, sai = false;
  const soLuong: Record<number, number> = {};
  const soHong: Record<number, number> = {};
  for (const id of ids) {
    const s = soCua(so[id]);
    if (!Number.isFinite(s.tot) || !Number.isFinite(s.hong)) { sai = true; continue; }
    tot += s.tot;
    hong += s.hong;
    if (s.tot + s.hong > 0) { soLuong[id] = tron3(s.tot); soHong[id] = tron3(s.hong); }
  }
  return { tot: tron3(tot), hong: tron3(hong), sai, soLuong, soHong, coNguoi: Object.keys(soLuong).length > 0 };
}

/** Id của những người trùng họ tên trong một danh sách đang bày. */
export function trungTen(ds: { employee_id: number; ho_ten: string }[]): Set<number> {
  const dem = new Map<string, Set<number>>();
  for (const n of ds) {
    const k = n.ho_ten.trim().toLocaleLowerCase("vi");
    dem.set(k, (dem.get(k) ?? new Set()).add(n.employee_id));
  }
  return new Set([...dem.values()].filter((v) => v.size > 1).flatMap((v) => [...v]));
}

export interface Dong {
  nguoi: NguoiGhiXuong;
  /** Có ô nhập: người đi làm, hoặc người đã gõ số rồi mới thành nghỉ (để số không rơi im lặng). */
  coO: boolean;
  /** Người bấm Thêm người, còn nút bỏ. */
  them: boolean;
}

/** Người đã gõ / đã thêm, kèm những ai đứng trước họ lúc đó: đổi sang ngày máy chủ không trả họ về thì
 *  dòng vẫn ở đúng chỗ. */
export type NguoiNho = NguoiGhiXuong & { truoc?: number[] };

/** Dòng của lưới: người bày sẵn đúng thứ tự máy chủ trả (người nghỉ đứng nguyên chỗ, vì kế toán chép từ
 *  trên xuống theo phiếu), rồi người vừa thêm theo thứ tự thêm. */
export function xepDong(
  ds: NguoiGhiXuong[], them: number[], so: SoNguoiGo, nho: Record<number, NguoiNho>,
): Dong[] {
  const theoId = new Map(ds.map((n) => [n.employee_id, n]));
  const daThem = new Set(them);
  const san = ds.filter((n) => n.san && !daThem.has(n.employee_id)).map((n) => n.employee_id);
  // Đã gõ số mà ngày này không còn bày sẵn: chen lại sau người đứng trước gần nhất còn trong lưới.
  Object.keys(so).map(Number)
    .filter((id) => daGo(so[id]) && !daThem.has(id) && !san.includes(id))
    .sort((x, y) => (nho[x]?.truoc?.length ?? 0) - (nho[y]?.truoc?.length ?? 0))
    .forEach((id) => {
      const sau = [...(nho[id]?.truoc ?? [])].reverse().find((t) => san.includes(t));
      san.splice(sau === undefined ? 0 : san.indexOf(sau) + 1, 0, id);
    });
  const dong: Dong[] = [];
  for (const id of [...san, ...them]) {
    const nguoi = theoId.get(id) ?? (nho[id] ? { ...nho[id], nghi: "Không có ở ngày này" } : undefined);
    if (!nguoi) continue;
    dong.push({ nguoi, coO: !nguoi.nghi || daGo(so[id]), them: daThem.has(id) && !nguoi.san });
  }
  return dong;
}
