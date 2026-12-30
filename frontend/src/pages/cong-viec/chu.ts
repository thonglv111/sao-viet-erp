// Chữ và phép tính của bảng Công việc › Duyệt.
import type { CheDoDuyet, DongBang } from "../../api/hopThu";
import type { MauTT } from "../../components/LuoiDs";
import { gio, ngayNgan } from "../hop-thu/chu";

export const tenDong = (d: DongBang) => (d.number ? `${d.typeTitle} ${d.number}` : d.typeTitle);

export const maDong = (d: DongBang) => d.taskId ?? d.runId ?? "";

/** Việc còn chờ chính mình DUYỆT (hỏi ý kiến thì phải mở ra trả lời, không duyệt nhanh). */
export const duyetDuoc = (d: DongBang) => !!d.taskId && d.status === "pending" && d.kind !== "consult";

export const TINH_TRANG_GUI: Record<string, { chu: string; mau: MauTT }> = {
  running: { chu: "Đang duyệt", mau: "xanh" },
  approved: { chu: "Đã duyệt", mau: "la" },
  returned: { chu: "Bị trả lại", mau: "do" },
  rejected: { chu: "Bị từ chối", mau: "do" },
  withdrawn: { chu: "Đã rút", mau: "xam" },
  cancelled: { chu: "Đã huỷ", mau: "xam" },
};

export const TINH_TRANG_XONG: Record<string, { chu: string; mau: MauTT }> = {
  approved: { chu: "Đã duyệt", mau: "la" },
  rejected: { chu: "Từ chối hoặc trả lại", mau: "do" },
  transferred: { chu: "Đã chuyển", mau: "xam" },
  agreed: { chu: "Đã đồng ý", mau: "la" },
  disagreed: { chu: "Không đồng ý", mau: "cam" },
};

/** "Vừa tới", "12 phút", "3 giờ", "2 ngày". */
export function tuoi(iso: string, bayGio: number): string {
  const phut = Math.floor((bayGio - new Date(iso).getTime()) / 60_000);
  if (phut < 1) return "Vừa tới";
  if (phut < 60) return `${phut} phút`;
  if (phut < 24 * 60) return `${Math.floor(phut / 60)} giờ`;
  return `${Math.floor(phut / 1440)} ngày`;
}

export function treBaoLau(hanIso: string, bayGio: number): string {
  const gioTre = Math.max(1, Math.floor((bayGio - new Date(hanIso).getTime()) / 3_600_000));
  return gioTre < 24 ? `Trễ ${gioTre} giờ` : `Trễ ${Math.floor(gioTre / 24)} ngày`;
}

export const luc = (iso: string) => `${gio(iso)} ${ngayNgan(iso)}`;

/** Hai từ cuối của họ tên: "Lê Thị Thanh" → "Thị Thanh". */
const tenGon = (ten: string) => ten.trim().split(/\s+/).slice(-2).join(" ");

/** Chữ nhỏ cạnh dải người: sau mình còn ai, hay đơn đang đợi ai. */
export function ghiDuongDi(d: DongBang, che: CheDoDuyet): string {
  // Đã gửi hay đã xử lý: đơn còn đang đợi ai thì nói đang ở đâu.
  if (che !== "waiting") {
    const dang = d.steps.find((b) => b.status === "current");
    return dang?.who?.name ? `đang chờ ${tenGon(dang.who.name)}` : "";
  }
  const sau = d.steps.find((b) => b.status === "later");
  return sau?.who?.name ? `rồi tới ${tenGon(sau.who.name)}` : "bạn là cuối";
}
