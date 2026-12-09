// Nạp bộ dò mặt MỘT lần, bằng import động: mô hình, wasm và Web Worker chỉ tải khi cần.
import type { BoDoMat } from "./doMat/boDoMat";

export type { BoDoMat };
export type { TrangThaiMat } from "./doMat/docMat";
export { taoChongNhay } from "./doMat/docMat";

let hua: Promise<BoDoMat | null> | null = null;

/** `null` = máy này không dò được (không có Worker, tải lỗi, đã chậm quá mức): màn chụp chạy như không có. */
export function napDoMat(): Promise<BoDoMat | null> {
  if (typeof Worker === "undefined") return Promise.resolve(null);
  hua ??= import("./doMat/boDoMat").then((m) => m.taoBoDoMat()).catch(() => null);
  return hua.then((bo) => (bo?.daTat ? null : bo));
}
