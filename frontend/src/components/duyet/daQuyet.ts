// Câu nói "ai đã quyết trước, lúc nào" cho người bấm sau.
import type { KetQuaViec } from "../../api/hopThu";

export function cauDaQuyet(ket: KetQuaViec): string | null {
  if (!ket.by || !ket.action) return null;
  const viec = ket.action === "approved" ? "đã duyệt" : "đã trả lại";
  const t = ket.at ? new Date(ket.at) : null;
  const hai = (n: number) => String(n).padStart(2, "0");
  const luc = t
    ? ` lúc ${hai(t.getHours())}:${hai(t.getMinutes())} ngày ${hai(t.getDate())}/${hai(t.getMonth() + 1)}`
    : "";
  return `${ket.byMe ? "Bạn" : ket.by} ${viec} việc này${luc}.`;
}
