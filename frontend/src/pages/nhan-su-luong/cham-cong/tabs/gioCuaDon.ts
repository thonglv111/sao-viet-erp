import type { AdjustRequest } from "../../../../api/client";

/** Cột giờ của bảng yêu cầu chỉnh công: đã duyệt thì là giờ người duyệt ĐÃ GHI (có thể khác giờ
 *  đề xuất, hoặc người gửi để trống); chưa duyệt thì là giờ người gửi đề xuất. */
export function gioCuaDon(r: Pick<AdjustRequest, "status" | "suggested_time" | "suggested_next_day" | "logged_time" | "logged_next_day">) {
  if (r.status === "approved" && r.logged_time) return { gio: r.logged_time, homSau: !!r.logged_next_day };
  return { gio: r.suggested_time ?? "Chưa ghi", homSau: !!r.suggested_next_day };
}
