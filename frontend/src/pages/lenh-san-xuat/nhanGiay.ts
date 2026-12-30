/** Chữ của khối giấy ở tab Quy cách. Lệnh chưa khai đơn vị tờ thì không tự điền chữ "tờ". */
export function nhanGiay(dvTo: string): { tieuDe: string; kho: string } {
  return dvTo ? { tieuDe: `Giấy & ${dvTo}`, kho: `Khổ ${dvTo}` } : { tieuDe: "Giấy", kho: "Khổ in" };
}
