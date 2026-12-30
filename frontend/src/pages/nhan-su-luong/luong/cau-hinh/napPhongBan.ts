// Dải chip cần cây phòng ban; người chỉ có quyền Nhân sự thì lùi về danh mục phẳng, không có cả hai
// thì vẫn mở được màn (khối toàn công ty), chỉ mất dải chip. Gọi đúng đường mình có quyền.
import { api, type Department } from "../../../../api/client";

/** Truyền hai giá trị đúng/sai, không truyền `can`: `can` đổi tham chiếu mỗi lần vẽ lại. */
export async function napPhongBan(token: string, doc: { phongBan: boolean; nhanSu: boolean }): Promise<Department[]> {
  try {
    if (doc.phongBan) return await api.rbac.departments(token);
    if (doc.nhanSu) {
      return (await api.employees.meta(token)).departments.map(
        (d) => ({ id: d.id, name: d.name, code: "" }) as Department,
      );
    }
  } catch {
    return [];
  }
  return [];
}
