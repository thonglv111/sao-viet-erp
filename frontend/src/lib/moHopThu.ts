// "Mở đúng việc trong Hộp thư": chuông, thông báo nổi và đường dẫn `?man=hop-thu&viec=…` cùng đi qua đây.
// Đích nằm ngoài cây React nên bấm lúc đang ở màn khác hay đang ở Hộp thư đều tới.
import { ghiThamSoMan, docThamSoMan } from "../pages/ke-toan/shared/urlMan";

export interface DichHopThu {
  /** Mã việc duyệt. */
  viec?: string;
  /** Mã tin, dạng "moi:12". */
  tin?: string;
  /** Mở thẳng chứng từ của dòng đó (liên kết mở ở thẻ mới). */
  mo?: boolean;
}

export const SU_KIEN_MO_HOP_THU = "svn:mo-hop-thu";

let cho: DichHopThu | null = null;

export function moHopThu(dich: DichHopThu): void {
  cho = dich;
  window.dispatchEvent(new Event(SU_KIEN_MO_HOP_THU));
}

/** Đích đang chờ mở: lời gọi trong app trước, không có thì theo đường dẫn. */
export function dichDangCho(): DichHopThu | null {
  if (cho) return cho;
  const p = docThamSoMan("hop-thu");
  const viec = p?.get("viec") ?? undefined;
  const tin = p?.get("tin") ?? undefined;
  return viec || tin ? { viec, tin, ...(p?.get("mo") === "1" ? { mo: true } : {}) } : null;
}

/** Đã mở (hoặc máy chủ báo không có): bỏ đích, tải lại trang không mở lại. */
export function xongDich(): void {
  cho = null;
  const moi = ghiThamSoMan(window.location.search, "hop-thu", { viec: null, tin: null, mo: null });
  if (docThamSoMan("hop-thu") && moi !== window.location.search) {
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${moi}${window.location.hash}`);
  }
}
