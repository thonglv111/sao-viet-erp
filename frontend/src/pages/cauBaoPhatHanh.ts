import type { XlVatTuTuLap } from "../api/client";

/** Câu toast sau khi đẩy: số lệnh xuống xưởng, số yêu cầu xuất vừa tự gửi kho, và món nào
 *  chưa tự lập được (tổ xin tay). `giai` là chữ rê chuột: mỗi món một dòng kèm lý do. */
export function cauBaoPhatHanh(soLenh: number, vatTu?: XlVatTuTuLap | null): { chu: string; giai?: string } {
  const cau = [soLenh > 1 ? `Đã đẩy ${soLenh} lệnh xuống xưởng.` : "Đã đẩy lệnh xuống xưởng."];
  if (vatTu && vatTu.so_yeu_cau > 0) cau.push(`Đã gửi kho ${vatTu.so_yeu_cau} yêu cầu xuất.`);
  const bo = vatTu?.bo_qua ?? [];
  if (bo.length === 0) return { chu: cau.join(" ") };
  cau.push(`${bo.length} món chưa tự lập được, tổ xin tay.`);
  return {
    chu: cau.join(" "),
    giai: bo.map((b) => `${b.ten_cong_doan}: ${b.ten_hang} — ${b.ly_do}`).join("\n"),
  };
}

/** Lệnh nằm lại sau khi đẩy: các lệnh cùng một lý do (thường là cùng cụm) gộp một dòng. Lý do đã nhắc đủ
 *  mã các lệnh đó thì không ghi mã lần nữa. */
export function gopLyDo(loi: { ma: string; ly_do: string }[]): string[] {
  const nhom = new Map<string, string[]>();
  for (const x of loi) nhom.set(x.ly_do, [...(nhom.get(x.ly_do) ?? []), x.ma]);
  return [...nhom].map(([lyDo, ma]) => {
    if (ma.every((m) => lyDo.includes(m))) return lyDo;
    const cuoi = ma[ma.length - 1];
    return `${ma.length > 1 ? `${ma.slice(0, -1).join(", ")} và ${cuoi}` : cuoi}: ${lyDo}`;
  });
}
