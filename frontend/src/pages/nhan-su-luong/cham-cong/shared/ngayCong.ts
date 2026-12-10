// Một người một ngày công: chọn lượt nào đứng cột Vào, cột Ra, và các chữ ngày dùng chung.
import type { AttendanceLog, NgayChamCong } from "../../../../api/client";
import { homNayVN } from "../../../../utils/ky";
import { gioNgayVN, ngayCoThu } from "./nhanMat";

export const khoaNgay = (n: NgayChamCong) => `${n.employee_id}|${n.ngay}`;

export const tenNguoiCua = (n: NgayChamCong) => n.employee_name ?? `NV#${n.employee_id}`;

/** Giờ "07:58" theo giờ Việt Nam. */
export const gioPhut = (iso: string) => gioNgayVN(iso).time.slice(0, 5);

/** Vào = lượt VÀO đầu tiên còn hiệu lực, Ra = lượt RA cuối cùng còn hiệu lực. Ngày thu hồi hết thì lấy
 *  trong các lượt đã thu hồi. `them` = mọi lượt còn lại, kể cả lượt đã thu hồi trước khi chấm lại. */
export function xepNgay(n: NgayChamCong): {
  vao: AttendanceLog | null;
  ra: AttendanceLog | null;
  them: AttendanceLog[];
  thuHoiHet: boolean;
} {
  const hieuLuc = n.luot.filter((l) => !l.bo_luc);
  const thuHoiHet = hieuLuc.length === 0 && n.luot.length > 0;
  const chinh = thuHoiHet ? n.luot : hieuLuc;
  const vao = chinh.find((l) => l.check_type === "in") ?? null;
  const ra = [...chinh].reverse().find((l) => l.check_type === "out") ?? null;
  return { vao, ra, them: n.luot.filter((l) => l !== vao && l !== ra), thuHoiHet };
}

export type CapLuot = { vao: AttendanceLog | null; ra: AttendanceLog | null };

/** Ghép các lượt (cũ trước mới sau) thành cặp Vào rồi Ra. Lượt lẻ đứng cặp riêng, thiếu một bên. */
export function ghepCap(ds: AttendanceLog[]): CapLuot[] {
  const cap: CapLuot[] = [];
  for (const l of ds) {
    const cuoi = cap[cap.length - 1];
    if (l.check_type !== "out") cap.push({ vao: l, ra: null });
    else if (cuoi?.vao && !cuoi.ra) cuoi.ra = l;
    else cap.push({ vao: null, ra: l });
  }
  return cap;
}

/** "Thứ Ba 08/12/2026" cho chuỗi "YYYY-MM-DD". */
export const thuNgay = (ngay: string) => ngayCoThu(`${ngay}T05:00:00Z`);

/** "08/12/2026". */
export const ngaySo = (ngay: string) => ngay.split("-").reverse().join("/");

/** Tiêu đề nhóm ngày ở bảng Nhật ký. */
export function tieuDeNgay(ngay: string, bayGio = Date.now()): string {
  if (ngay === homNayVN(bayGio)) return `Hôm nay, ${thuNgay(ngay)}`;
  if (ngay === homNayVN(bayGio - 86_400_000)) return `Hôm qua, ${thuNgay(ngay)}`;
  return thuNgay(ngay);
}

/** Lượt rạng sáng của ca đêm: ngày bấm khác ngày công thì trả "09/12", còn lại rỗng. */
export function khacNgay(l: AttendanceLog, ngay: string): string | null {
  const bam = homNayVN(new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(l.checked_at) ? l.checked_at : `${l.checked_at}Z`).getTime());
  return bam === ngay ? null : ngaySo(bam).slice(0, 5);
}
