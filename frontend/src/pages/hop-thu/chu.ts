// Ngày giờ và chữ dùng chung trong Hộp thư.
import { chuDaTuChoi } from "../../components/duyet/duongDi";
import type { Dong, DongViec, TabHopThu } from "../../api/hopThu";

const hai = (n: number) => String(n).padStart(2, "0");

export const gio = (iso: string) => {
  const d = new Date(iso);
  return `${hai(d.getHours())}:${hai(d.getMinutes())}`;
};

/** "26/12" trong năm nay, khác năm thì "26/12/2027". */
export function ngayNgan(iso: string, bayGio: Date = new Date()): string {
  const d = new Date(iso);
  const chu = `${hai(d.getDate())}/${hai(d.getMonth() + 1)}`;
  return d.getFullYear() === bayGio.getFullYear() ? chu : `${chu}/${d.getFullYear()}`;
}

/** Hôm nay theo giờ Việt Nam, cùng dạng với `day` máy chủ trả. */
const ngayVN = (luc: number) => new Date(luc + 7 * 3_600_000).toISOString().slice(0, 10);

export function tenNgay(day: string, bayGio: number = Date.now()): string {
  if (day === ngayVN(bayGio)) return "Hôm nay";
  if (day === ngayVN(bayGio - 24 * 3_600_000)) return "Hôm qua";
  const [nam, thang, ngay] = day.split("-");
  return `${ngay}/${thang}/${nam}`;
}

export function chuHan(d: { dueAt: string | null; overdue: boolean }): string | null {
  if (!d.dueAt) return null;
  return `${d.overdue ? "Quá hạn" : "Hạn"} ${ngayNgan(d.dueAt)}`;
}

/** Việc còn chờ CHÍNH người này duyệt: tick được, có nút duyệt nhanh. */
export const duyetDuoc = (d: Dong): d is DongViec =>
  d.kind === "task" && d.status === "pending" && d.taskKind !== "consult";

/** Chỉ tin mới xóa được: việc duyệt là chứng từ đang chạy hoặc đã quyết, không phải tin. */
export const xoaDuoc = (d: Dong): boolean => d.kind === "notice";

/** Đảo được đọc và chưa đọc: dòng có tin đứng sau. Việc đã quyết thì không còn gì chờ để đọc lại. */
export const doiDocDuoc = (d: Dong): boolean =>
  d.noticeIds.length > 0 && (d.kind === "notice" || d.unread || d.status === "pending");

export const chuDoiDoc = (d: { unread: boolean }) => (d.unread ? "Đánh dấu đã đọc" : "Đánh dấu chưa đọc");

export const tenDong = (d: DongViec) => (d.number ? `${d.typeTitle} ${d.number}` : d.typeTitle);

export const CHU_TRANG_THAI_VIEC: Record<string, { chu: string; sac: string }> = {
  approved: { chu: "Đã duyệt", sac: "la" },
  rejected: { chu: "Đã từ chối", sac: "do" },
  transferred: { chu: "Đã chuyển", sac: "xam" },
  agreed: { chu: "Đã đồng ý", sac: "la" },
  disagreed: { chu: "Không đồng ý", sac: "cam" },
  notNeeded: { chu: "Không còn chờ bạn", sac: "xam" },
  cancelled: { chu: "Không còn chờ bạn", sac: "xam" },
};

/** Nhãn một việc đã quyết; "rejected" là từ chối hay trả lại tuỳ đích trả của bước. */
export function chuTrangThaiViec(status: string, loai: string, returnTo?: string) {
  const t = CHU_TRANG_THAI_VIEC[status];
  return t && status === "rejected" ? { ...t, chu: chuDaTuChoi(loai, returnTo) } : t;
}

export const CAC_TAB: { id: TabHopThu; chu: string }[] = [
  { id: "all", chu: "Tất cả" },
  { id: "todo", chu: "Cần duyệt" },
  { id: "unread", chu: "Chưa đọc" },
  { id: "done", chu: "Đã xử lý" },
];

export const TRONG: Record<TabHopThu, { title: string; sub: string }> = {
  todo: { title: "Hết việc chờ bạn xử lý", sub: "Chứng từ cần bạn duyệt sẽ hiện ở đây." },
  unread: { title: "Đã đọc hết", sub: "Tin mới mà bạn chưa mở sẽ hiện ở đây." },
  all: { title: "Chưa có gì", sub: "Thông báo và yêu cầu gửi cho bạn sẽ hiện ở đây." },
  done: { title: "Chưa xử lý việc nào", sub: "Việc bạn đã quyết sẽ hiện ở đây." },
};

/** Khoá chỗ ngắt dòng ở dấu gạch nối (U+2060): số chứng từ đứng liền một dòng trong lời nhắc nổi hẹp. */
export const lienSo = (chu: string) => chu.replace(/-/g, "\u2060-\u2060");

/** Lời nhắc nổi khi có việc duyệt mới: một chứng từ thì nói ai gửi cái gì, nhiều thì nói số. */
export function cauViecMoi(so: number, d: Dong | null): string {
  if (so > 1) return `Có ${so} chứng từ mới chờ bạn duyệt`;
  if (d?.kind !== "task") return "Có chứng từ mới chờ bạn duyệt";
  const ten = d.number ? `${d.typeTitle} ${lienSo(d.number)}` : d.typeTitle;
  return d.submitter ? `${d.submitter} gửi ${ten} chờ bạn duyệt` : `${ten} chờ bạn duyệt`;
}
