/** Câu báo sau khi gửi phiếu đi muộn/về sớm. Nói theo trạng thái máy chủ trả về: luồng duyệt đang tắt
 *  (hoặc không có bước duyệt) thì phiếu duyệt ngay. `hoCho` là tên người được khai hộ. */
export function cauSauGuiPhieu(status: string, { sua, hoCho }: { sua: boolean; hoCho?: string }): string {
  const xong = status === "approved";
  if (hoCho) return xong ? `Đã tạo và duyệt phiếu cho ${hoCho}.` : `Đã gửi phiếu của ${hoCho} đi duyệt.`;
  return `Đã ${sua ? "lưu" : "gửi"} phiếu, ${xong ? "phiếu được duyệt ngay" : "đang chờ duyệt"}.`;
}
