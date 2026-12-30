// Chữ chung cho đề nghị cập nhật hồ sơ: hàng đợi và ngăn chi tiết.
import type { UpdateRequest } from "../../../api/client";
import { reqValue } from "../nhan-su/shared/helpers";

/** Máy chủ gửi chuỗi này thay số khi người xem thiếu ô Xem lương. */
const CHE = "••••";
export const CAU_CHE = "Bạn chưa có ô Xem lương ở Hồ sơ nhân sự.";

export const giaTriDeNghi = (truong: string, v: unknown, khiRong: string): string =>
  v === CHE ? CHE : reqValue(truong, v, khiRong);

export const coSoChe = (r: UpdateRequest): boolean => Object.values(r.changes).includes(CHE);
