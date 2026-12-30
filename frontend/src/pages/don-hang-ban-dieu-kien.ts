// Điều kiện hiển thị của ngăn đơn hàng bán (tách 18/10/2026 để thử được riêng — lỗi #53, #54).

/** Nút "Hủy đơn": đơn nháp theo ô Sửa đơn; đơn đã chốt theo ô "Sửa, hủy đơn đã chốt" (24/12/2026, Kinh
 *  doanh chỉ thao tác lúc còn nháp). Cùng luật với máy chủ `require_quyen_huy_don`. */
export function duocHuyDon(status: string, canUpdate: boolean, suaDaChot: boolean): boolean {
  return status === "draft" ? canUpdate : status === "ordered" && suaDaChot;
}

/** Trạng thái chặng Sản xuất. Danh sách lệnh đọc riêng (`api.lsx.list`) đòi quyền xem lệnh; người
 *  không có quyền đó ăn 403 ⇒ danh sách rỗng ⇒ từng ghi "chờ lệnh" dù đơn đã có lệnh (#54). Tiến độ
 *  của đơn do máy chủ gộp (`co_lenh`) không đòi quyền lệnh nên lấy nó làm nguồn chính. */
export function trangThaiSanXuat(
  daChuyen: boolean,
  soLenhDocDuoc: number,
  mayChuCoLenh: boolean,
): "chua" | "cho_kh" | "chay" {
  if (!daChuyen) return "chua";
  return mayChuCoLenh || soLenhDocDuoc > 0 ? "chay" : "cho_kh";
}
