// API — một việc được giao (`/api/phan-viec/items/{id}`): xem và thao tác ngay trên việc.
import { authed } from "./client";

const P = "/api/phan-viec";

export interface NguoiViec {
  id: number;
  name: string;
}

export interface ViecDuocGiao {
  item: {
    id: number;
    step: string;
    title: string;
    status: "queued" | "assigned" | "done" | "cancelled";
    queue: "dispatch" | "pool" | null;
    unit: { id: number; title: string } | null;
    assignee: NguoiViec | null;
    assignedBy: NguoiViec | null;
    source: { type: string; id: number; number: string; direction?: "nhap" | "xuat" | null };
    target: { type: string; module: string };
    arrivedAt: string | null;
    assignedAt: string | null;
    doneAt: string | null;
    doneBy?: { id: number; name: string } | null;
    /** Ô quyền còn thiếu để làm việc này; rỗng = làm được. */
    missing?: string[];
    /** Dòng của chứng từ nguồn mà việc này gồm; null = cả chứng từ. */
    lineIds?: number[] | null;
    dueAt: string | null;
    overdue: boolean;
    summary: { party: string | null; goods: string[]; goodsCount: number; left: number | null; uom: string | null; amount: number | null; done?: number | null;
      drafts?: { id: number; number: string }[]; toSubmit?: boolean; toOrder?: boolean };
  };
  lines: { id: number; position: number; name: string; left: number }[];
  history: { at: string; code: string; action: string; by: NguoiViec | null; detail: string | null }[];
  actions: Record<"create" | "giveBack" | "dispatch" | "selfAssign" | "split" | "claim" | "takeBack", boolean>;
}

export type CachNhanViec = "dispatch" | "pool" | "direct";

/** Đường đi quanh một việc (`/items/{id}/road`). */
export interface DuongViec {
  source: {
    submitter: NguoiViec | null; approvers: string[]; approvedAt: string | null;
    /** Người lập chứng từ nguồn: gửi duyệt, tạo, hoặc (đơn bán không qua duyệt) chốt. */
    made?: (NguoiViec & { kind: "submit" | "create" | "confirm" | "receive"; at: string | null }) | null;
    approvals?: (NguoiViec & { at: string | null })[];
  };
  mode: CachNhanViec | null;
  returned: { by: NguoiViec; reason: string; at: string } | null;
  next: { title: string; unit: string | null; mode: CachNhanViec | null }[];
}

const gui = (token: string, duong: string, than: unknown = {}) =>
  authed<unknown>(`${P}${duong}`, token, { method: "POST", body: JSON.stringify(than) });

export const viecDuocGiaoApi = {
  xem: (token: string, id: number) => authed<ViecDuocGiao>(`${P}/items/${id}`, token),
  duong: (token: string, id: number) => authed<DuongViec>(`${P}/items/${id}/road`, token),
  nguoiDeChia: (token: string, vaiId: number) =>
    authed<{ people: (NguoiViec & { open: number })[] }>(`${P}/units/${vaiId}/candidates`, token),
  chia: (token: string, id: number, userId: number) => gui(token, "/items/dispatch", { itemIds: [id], userId }),
  tuLam: (token: string, id: number) => gui(token, "/items/selfAssign", { itemIds: [id] }),
  nhan: (token: string, id: number) => gui(token, `/items/${id}/claim`),
  traLai: (token: string, id: number, reason: string) => gui(token, `/items/${id}/return`, { reason }),
  thuLai: (token: string, id: number) => gui(token, `/items/${id}/takeBack`),
  tachDong: (token: string, id: number, lineIds: number[]) => gui(token, `/items/${id}/split`, { lineIds }),
};
