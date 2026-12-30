// Danh mục cho bảng công đoạn và ngăn bước: trang lệnh và trang bài ghép dùng chung một lượt nạp.
import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { useCan } from "../../auth/permissions";
import { crud } from "../../api/rebuildCatalog";
import type { RefRow } from "../LsxRoutingTable";

export interface DanhMucBuoc {
  congDoanRefs: RefRow[] | null;
  toRefs: RefRow[] | null;
  mayRefs: RefRow[] | null;
  vatTuRefs: RefRow[] | null;
  /** Đi riêng với `vatTuRefs`: hai danh mục đánh số độc lập, gộp phẳng là Giấy #7 đè Vật tư #7. */
  giayRefs: RefRow[] | null;
}

export function useDanhMucBuoc(token: string | null): DanhMucBuoc {
  const [congDoanRefs, setCongDoanRefs] = useState<RefRow[] | null>(null);
  const [toRefs, setToRefs] = useState<RefRow[] | null>(null);
  const [mayRefs, setMayRefs] = useState<RefRow[] | null>(null);
  const [vatTuRefs, setVatTuRefs] = useState<RefRow[] | null>(null);
  const [giayRefs, setGiayRefs] = useState<RefRow[] | null>(null);
  // Đúng cặp quyền máy chủ đòi ở hai danh mục này; không có thì khỏi gọi cho nhận 403.
  const can = useCan();
  const docCongDoan = can("dm_cong_doan", "read") || can("tinh_gia_thanh", "read");
  const docMay = can("dm_thiet_bi", "read") || can("tinh_gia_thanh", "read");

  useEffect(() => {
    if (!token) return;
    // Không có quyền đọc danh mục → để null, ô hiện read-only thay vì select rỗng (select rỗng
    // + lưu = xoá trắng dữ liệu).
    // `may_lam_duoc` = bảng "Máy chạy được công đoạn này" ở danh mục Công đoạn. Giữ lại id để
    // drawer bước lọc dropdown MÁY đúng như bài ghép và engine xếp lịch đang chặn (`RefRow`).
    if (docCongDoan) api.congDoan.list(token).then((r) => setCongDoanRefs(r.items.map((c) => ({
      // `ma` chỉ để GÕ TÌM trong drawer bước (không hiện ra) — người khai quen gõ "CD-0003".
      id: c.id, ten: c.ten, ma: c.ma,
      mayChoPhep: (c.may_lam_duoc ?? []).map((m) => m.may_id),
      toChoPhep: c.department_ids ?? [],
      coRangBuocTo: (c.department_ids ?? []).length > 0,
    })))).catch(() => setCongDoanRefs(null));
    if (docCongDoan) crud("/api/cong-doan/phong-ban").list(token).then((r) => setToRefs(r.items.map((t) => ({ id: t.id, ten: t.ten })))).catch(() => setToRefs(null));
    // Tốc độ và chuẩn bị của máy KHÔNG nạp nữa (08/11/2026): bước máy thôi tính giờ theo máy.
    if (docMay) crud("/api/may-thiet-bi").list(token).then((r) => setMayRefs(r.items.map((m) => ({
      id: m.id, ten: m.ten, nhom: m.loai_may ? String(m.loai_may) : null,
      active: m.active !== false,
      toIds: Array.isArray(m.to_ids) ? (m.to_ids as unknown[]).map(Number) : [],
    })))).catch(() => setMayRefs(null));
    crud("/api/vat-lieu-kho/vat-tu-in-an").list(token, { active: true }).then((r) =>
      setVatTuRefs(r.items.map((v) => ({ id: v.id, ten: v.ten, ma: String(v.ma), donVi: String(v.don_vi_gia ?? "") })))
    ).catch(() => setVatTuRefs(null));
    crud("/api/vat-lieu-kho/giay").list(token, { active: true }).then((r) =>
      setGiayRefs(r.items.map((v) => ({ id: v.id, ten: v.ten, ma: String(v.ma), donVi: String(v.don_vi_gia ?? "") })))
    ).catch(() => setGiayRefs(null));
  }, [token, docCongDoan, docMay]);

  return { congDoanRefs, toRefs, mayRefs, vatTuRefs, giayRefs };
}
