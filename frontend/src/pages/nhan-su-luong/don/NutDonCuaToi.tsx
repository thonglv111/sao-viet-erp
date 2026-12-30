// Nút của người đứng tên trên đơn của mình. Đầu ngăn đã có "Rút lại" thì không nhắc thêm nút hủy.
import { dangXinHuy } from "../xin-huy/XinHuy";
import type { YeuCauHuy } from "../../../api/client";

export function NutDonCuaToi<T extends { status: string; yeu_cau_huy?: YeuCauHuy | null }>({
  don, rutDuoc, xinDuoc, chuDon = "đơn", onHuy, onXinHuy, onRutLai,
}: {
  don: T;
  rutDuoc: boolean;
  /** Đơn đã duyệt còn ở phía trước thì mới xin hủy được. */
  xinDuoc: boolean;
  /** "đơn" hay "phiếu". */
  chuDon?: string;
  onHuy: (r: T) => void;
  onXinHuy: (r: T) => void;
  onRutLai: (r: T) => void;
}) {
  const nut = (chu: string, lam: () => void) => (
    <button type="button" className="btn btn--secondary" onClick={lam}>{chu}</button>
  );
  if (don.status === "pending") return rutDuoc ? null : nut(`Rút lại ${chuDon}`, () => onHuy(don));
  if (don.status !== "approved") return null;
  if (dangXinHuy(don.yeu_cau_huy)) return rutDuoc ? null : nut("Rút lại yêu cầu hủy", () => onRutLai(don));
  return xinDuoc ? nut(`Xin hủy ${chuDon}`, () => onXinHuy(don)) : null;
}
