// Nhãn khuôn mặt của một lượt chấm và vài hàm giờ Việt Nam dùng chung cho Nhật ký, khung xem lớn, lưới theo người.
import type { AttendanceLog } from "../../../../api/client";

export type SacNhan = "do" | "cam" | "vang" | "tim" | "xam";
export type NhanMat = { chu: string; sac: SacNhan };

export const CHU_KHONG_ANH = "Không có ảnh";
/** Mặt giống ảnh mẫu nhưng máy nghi là ảnh in hoặc màn hình giơ trước camera. */
export const CHU_NGHI_GIA = "Nghi mặt giả";

/** Chỉ `khong_dung`, `nghi_gia`, `khong_ro`, `khong_anh` ra nhãn; `cho`, `dung`, `khong_chac`, `loi` thì im. */
export function cacNhan(l: AttendanceLog): NhanMat[] {
  const ds: NhanMat[] = [];
  if (l.mat_ket_qua === "khong_dung") {
    ds.push(
      l.mat_giong_ten
        ? { chu: `Không đúng mặt, giống ${l.mat_giong_ten}`, sac: "do" }
        : { chu: "Không đúng mặt", sac: "cam" },
    );
  } else if (l.mat_ket_qua === "nghi_gia") {
    ds.push({ chu: CHU_NGHI_GIA, sac: "do" });
    if (l.mat_khong_giong) {
      ds.push(
        l.mat_giong_ten
          ? { chu: `Không đúng mặt, giống ${l.mat_giong_ten}`, sac: "do" }
          : { chu: "Không giống ảnh đăng ký", sac: "cam" },
      );
    }
  } else if (l.mat_ket_qua === "khong_ro") {
    ds.push({ chu: "Không rõ mặt", sac: "vang" });
  } else if (l.mat_ket_qua === "khong_anh") {
    ds.push({ chu: CHU_KHONG_ANH, sac: "tim" });
  }
  if (l.bo_luc) ds.push({ chu: "Đã thu hồi", sac: "xam" });
  return ds;
}

/** Ô ảnh của lượt này phải ghi "Không có ảnh" (chưa từng có ảnh). Ảnh đã xoá theo hạn thì còn kết quả so mặt
 *  nhưng mất đường dẫn: ô để trống. */
export const chuaTungCoAnh = (l: AttendanceLog) =>
  !l.anh_url && (!l.mat_ket_qua || l.mat_ket_qua === "khong_anh");

function docGio(iso: string): Date {
  const coMui = /[zZ]|[+-]\d{2}:?\d{2}$/.test(iso);
  return new Date(coMui ? iso : `${iso}Z`);
}

export function gioNgayVN(iso: string | null | undefined): { time: string; date: string } {
  if (!iso) return { time: "—", date: "" };
  const d = docGio(iso);
  if (Number.isNaN(d.getTime())) return { time: iso, date: "" };
  return {
    time: d.toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour12: false }),
    date: d.toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" }),
  };
}

/** "YYYY-MM" theo giờ Việt Nam (UTC+7, không đổi giờ mùa). */
export function thangVN(iso: string): string {
  const d = docGio(iso);
  const luc = Number.isNaN(d.getTime()) ? new Date() : d;
  return new Date(luc.getTime() + 7 * 3600_000).toISOString().slice(0, 7);
}

export function khoangThang(thang: string): { tu_ngay: string; den_ngay: string } {
  const [y, m] = thang.split("-").map(Number);
  const cuoi = new Date(y, m, 0).getDate();
  return { tu_ngay: `${thang}-01`, den_ngay: `${thang}-${String(cuoi).padStart(2, "0")}` };
}

const THU = ["Chủ nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];

/** "Thứ Ba 08/12/2026" theo giờ Việt Nam. */
export function ngayCoThu(iso: string): string {
  // Cộng 7 giờ rồi đọc bằng các hàm UTC = lịch Việt Nam, không phụ thuộc múi giờ máy.
  const d = new Date(docGio(iso).getTime() + 7 * 3_600_000);
  if (Number.isNaN(d.getTime())) return iso;
  const hai = (n: number) => String(n).padStart(2, "0");
  return `${THU[d.getUTCDay()]} ${hai(d.getUTCDate())}/${hai(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`;
}
