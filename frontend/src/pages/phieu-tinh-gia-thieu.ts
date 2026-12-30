/** Câu máy tính giá ghi (đoạn nhận ra) thành chữ ngắn trên chip. */
const CHIP_TU_CANH_BAO: [string, string][] = [
  ["lỗi công thức giấy", "Lỗi công thức giấy"],
  ["giấy chưa khai định lượng", "Giấy chưa khai định lượng"],
  ["giấy chưa khai đơn giá", "Giấy chưa khai đơn giá"],
  ["tiền giấy tính ra 0đ", "Tiền giấy ra 0đ, xem lại công thức giấy"],
];

/** Vì sao một sản phẩm của phiếu tính giá còn thiếu khổ hoặc tiền giấy, mỗi lý do một chip. Rỗng = không thiếu. */
export function lyDoThieu(
  c: {
    ten: string;
    giay_id: number | null;
    dai_thanh_pham: number;
    rong_thanh_pham: number;
    kho_nguyen_dai: number;
    kho_nguyen_rong: number;
  },
  /** `co_giay` của kết quả tính gần nhất: false = tiền giấy ra 0đ. */
  coTienGiay: boolean | undefined,
  canhBao: string[],
): string[] {
  const thieu: string[] = [];
  if (c.giay_id == null) thieu.push("Chưa chọn giấy");
  if (c.dai_thanh_pham <= 0 || c.rong_thanh_pham <= 0) thieu.push("Chưa đủ khổ thành phẩm");
  // Giấy tính theo tờ không cần khổ nguyên: tiền giấy đã ra thì khổ trống không phải là thiếu.
  if (coTienGiay !== true && (c.kho_nguyen_dai <= 0 || c.kho_nguyen_rong <= 0)) {
    thieu.push("Chưa nhập Dài nguyên, Rộng nguyên");
  }
  if (thieu.length || coTienGiay !== false) return thieu;
  const dau = `Thành phần '${c.ten}': `;
  const noi = canhBao.filter((w) => w.startsWith(dau));
  const chip = CHIP_TU_CANH_BAO.filter(([doan]) => noi.some((w) => w.includes(doan))).map(([, ngan]) => ngan);
  return chip.length ? chip : ["Tiền giấy ra 0đ"];
}
