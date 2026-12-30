/** Câu nói rõ điều sẽ xảy ra khi rút đơn hay phiếu nhân sự đang chờ duyệt. */
export const cauRutLai = (chu: "đơn" | "phiếu") =>
  `${chu === "đơn" ? "Đơn" : "Phiếu"} chuyển sang Đã hủy và không lấy lại được. Cần thì gửi ${chu} mới.`;
