import type { CanhBaoNhan } from "../../api/phanViec";

/** Câu cảnh báo ở tab Phân việc. Tên ô phải đúng chữ trên ma trận phân quyền. */
export const CANH_BAO: Record<CanhBaoNhan, string> = {
  noHolder: "Chưa ai giữ vai này. Gán vai cho người làm ở Phòng ban, tab Nhân viên.",
  noHead: "Phòng của vai này chưa có trưởng phòng nên người quản lý quy trình đang chia việc. Đặt trưởng phòng ở Phòng ban.",
  assigneeGone: "Người luôn nhận không còn giữ vai này. Chọn lại người nhận.",
  cannotCreate: "Vai này chưa có quyền lập chứng từ. Bật ô Thao tác ở Phòng ban, tab Vai trò & Quyền.",
  cannotIssue: "Vai này chưa đủ quyền lập phiếu kho. Bật ô Xem và Tiếp nhận yêu cầu, lập phiếu của Yêu cầu nhập xuất ở Phòng ban, tab Vai trò & Quyền.",
  cannotInvoice: "Vai này chưa đủ quyền ghi hóa đơn mua. Bật ô Xem và Thao tác của Hóa đơn mua ở Phòng ban, tab Vai trò & Quyền.",
  cannotSeeOrder: "Vai này chưa xem được Đơn hàng bán nên không lập được phiếu thu cọc. Bật ô Xem của Đơn hàng bán ở Phòng ban, tab Vai trò & Quyền.",
  cannotBuy: "Vai này chưa đủ quyền đặt mua. Bật ô Xem và Thao tác của Mua hàng ở Phòng ban, tab Vai trò & Quyền.",
  cannotReceive: "Vai này chưa đủ quyền nhận hàng. Bật ô Xem, Thao tác và Ghi đợt giao của Mua hàng ở Phòng ban, tab Vai trò & Quyền.",
  cannotDeliver: "Vai này chưa đủ quyền lập phiếu giao hàng. Bật ô Xem và Thao tác của Phiếu giao hàng ở Phòng ban, tab Vai trò & Quyền.",
  cannotDoOrder: "Vai này chưa đủ quyền làm lệnh. Bật ô Xem, Thao tác và Giao lệnh của Lệnh sản xuất ở Phòng ban, tab Vai trò & Quyền.",
};
