// API — Phân việc (`/api/phan-viec`): khai khâu (bật, hạn) và vai nhận từng loại chứng từ phải lập.
import { authed } from "./client";

const P = "/api/phan-viec";

export type CachNhan = "dispatch" | "pool" | "direct";
export type CanhBaoNhan = "noHolder" | "noHead" | "assigneeGone" | "cannotCreate" | "cannotDoOrder" | "cannotBuy" | "cannotReceive" | "cannotInvoice" | "cannotIssue" | "cannotSeeOrder" | "cannotDeliver";

export interface Khau {
  id: string;
  title: string;
  target: string;
  /** Việc sinh ra lúc nào. */
  when: string;
  enabled: boolean;
  dispatchDueHours: number | null;
  workDueHours: number | null;
  version: number;
}

export interface NguoiNhanLoai {
  type: string;
  title: string;
  version: number;
  receiver: { roleId: number; roleTitle: string; mode: CachNhan; assignee: { id: number; name: string } | null } | null;
  warnings: CanhBaoNhan[];
}

export interface VaiNhan {
  id: number;
  title: string;
  department: string | null;
  people: { id: number; name: string }[];
  mayCreate: string[];
}

export interface NguoiNhanVe {
  modules: NguoiNhanLoai[];
  roles: VaiNhan[];
}

export interface ThayDoiNhan {
  type: string;
  roleId: number | null;
  mode: CachNhan;
  assigneeId: number | null;
  version: number;
}

const ghi = (body: unknown) => ({ method: "PUT", body: JSON.stringify(body) });

export const phanViecApi = {
  steps: (token: string) => authed<{ steps: Khau[] }>(`${P}/steps`, token),
  receivers: (token: string) => authed<NguoiNhanVe>(`${P}/receivers`, token),
  saveStep: (token: string, id: string, body: {
    enabled: boolean; dispatchDueHours: number | null; workDueHours: number | null; expectedVersion: number;
  }) => authed<{ version: number; truncated: boolean }>(`${P}/steps/${encodeURIComponent(id)}`, token, ghi(body)),
  saveReceivers: (token: string, changes: ThayDoiNhan[]) =>
    authed<{ saved: string[]; truncated: boolean }>(`${P}/receivers`, token, ghi({ changes })),
};

// --- Bảng "Việc của tôi" và "Việc phòng" ---------------------------------------------------------

export interface NguoiGon {
  id: number;
  name: string;
}

export interface TheViec {
  id: number;
  step: string;
  title: string;
  status: "queued" | "assigned" | "done" | "cancelled";
  queue: "dispatch" | "pool" | null;
  assignee: NguoiGon | null;
  assignedBy: NguoiGon | null;
  /** `direction` chỉ có ở yêu cầu kho. */
  source: { type: string; id: number; number: string; direction?: "nhap" | "xuat" | null };
  target: { type: string; module: string };
  downstream: { type: string; id: number } | null;
  lineIds: number[] | null;
  splitLines: boolean;
  arrivedAt: string | null;
  assignedAt: string | null;
  updatedAt: string;
  doneAt: string | null;
  missing?: string[];
  note: string | null;
  /** Hạn sớm hơn giữa hạn của khâu và ngày ghi trên chứng từ nguồn. */
  due: string | null;
  late: boolean;
  returnedBy: NguoiGon | null;
  canMake: boolean;
  summary: {
    party: string | null;
    goods: string[];
    goodsCount: number;
    done: number | null;
    left: number | null;
    uom: string | null;
    drafts: { type: string; id: number; number: string }[];
    /** Phiếu đã lập đủ, chỉ còn chưa gửi duyệt. */
    toSubmit?: boolean;
    toOrder?: boolean;
    amount: number | null;
    /** Phiếu thu: chỉ còn phần cọc. */
    depositOnly?: boolean;
  };
}

export interface NguoiBang extends NguoiGon {
  open: number;
  role: "head" | "dispatcher" | "member";
}

export interface DongViecBang {
  key: string;
  item: TheViec;
  pieces: TheViec[];
}

export interface BangViec {
  rows: DongViecBang[];
  total: number;
  page: number;
  pageSize: number;
  kinds: { step: string; title: string }[];
  people: NguoiBang[] | null;
}

export interface TabViec {
  mine: number;
  units: { id: number; title: string; role: "dispatch" | "pool"; open: number; queued: number }[];
}

export interface MonViec {
  lineId: number;
  name: string;
  left: number;
  uom: string | null;
  pieceId: number;
  alone: boolean;
  status: TheViec["status"];
  assignee: NguoiGon | null;
}

export type CachXemViec = "mine" | "done" | "unit" | "unitDone";

export interface LocViecBang {
  view: CachXemViec;
  unitId?: number;
  q?: string;
  steps?: string[];
  overdue?: boolean;
  person?: number | null;
  sort?: string;
  dir?: "asc" | "desc";
  page: number;
  pageSize: number;
}

const gui = (token: string, duong: string, than: unknown = {}) =>
  authed<unknown>(`${P}${duong}`, token, { method: "POST", body: JSON.stringify(than) });

export const viecBangApi = {
  tabs: (token: string) => authed<TabViec>(`${P}/tabs`, token),
  bang: (token: string, loc: LocViecBang) => {
    const t = new URLSearchParams({ view: loc.view, page: String(loc.page), pageSize: String(loc.pageSize) });
    if (loc.unitId !== undefined) t.set("unitId", String(loc.unitId));
    if (loc.q) t.set("q", loc.q);
    if (loc.steps?.length) t.set("steps", loc.steps.join(","));
    if (loc.overdue) t.set("overdue", "true");
    if (loc.person) t.set("person", String(loc.person));
    if (loc.sort) {
      t.set("sort", loc.sort);
      t.set("dir", loc.dir ?? "asc");
    }
    return authed<BangViec>(`${P}/table?${t}`, token);
  },
  cacMon: (token: string, id: number) => authed<{ lines: MonViec[] }>(`${P}/items/${id}/lines`, token),
  giaoMon: (token: string, id: number, lineId: number, userId: number) =>
    gui(token, `/items/${id}/giveLine`, { lineId, userId }),
  chiaNhieu: (token: string, itemIds: number[], userId: number) => gui(token, "/items/dispatch", { itemIds, userId }),
  tuLamNhieu: (token: string, itemIds: number[]) => gui(token, "/items/selfAssign", { itemIds }),
  nhan: (token: string, id: number) => gui(token, `/items/${id}/claim`),
  traLai: (token: string, id: number, reason: string) => gui(token, `/items/${id}/return`, { reason }),
  thuLai: (token: string, id: number) => gui(token, `/items/${id}/takeBack`),
};
