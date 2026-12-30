// API việc duyệt của một người (`/api/duyet/tasks`). Cấu hình luồng ở `duyet.ts`.
import { authed, assetUrl } from "./client";
import type { NguoiTen } from "./duyet";

const P = "/api/duyet";

export interface HanhDongViec {
  approve: boolean;
  reject: boolean;
  answer: boolean;
  consult: boolean;
  addAfter: boolean;
  addWith: boolean;
  transfer: boolean;
}

/** Ô người duyệt phải điền lúc bấm Duyệt (vd giờ chỉnh công). */
export interface ONhap {
  key: string;
  label: string;
  kind: "time" | "boolean" | "choice" | "text";
  required: boolean;
  options?: readonly { value: string; label: string }[];
  value?: unknown;
}

export interface TomTat {
  title: string;
  number: string | null;
  party: string | null;
  amount: number | null;
  columns: readonly { key: string; label: string; kind: "text" | "number" | "money"; note?: string }[];
  rows: readonly Record<string, string | number | null>[];
  moreRows: number;
  facts: readonly { label: string; value: string; tone?: "warning" | "danger" | "success" }[];
  open: { nav: string; params: Record<string, unknown> } | null;
}

/** `GET /tasks/{id}`. */
export interface ChiTietViec {
  taskId: string;
  runId: string;
  type: string;
  typeTitle: string;
  round: number;
  submitter: NguoiTen | null;
  submittedAt: string;
  delegatedFrom: NguoiTen | null;
  addedBy: NguoiTen | null;
  decidedAt: string | null;
  recordId: string;
  number: string | null;
  kind: string;
  status: string;
  comment: string | null;
  dueAt: string | null;
  level: {
    index: number;
    title: string;
    returnTo: string;
    allowAdd: boolean;
    allowTransfer: boolean;
    requireComment: boolean;
    /** Số người phải đồng ý ở bước "cần N người". */
    quorum?: number | null;
    /** Từ chối lúc này thì đơn dừng hay trả về ngay. `false`: còn đủ người khác quyết được. */
    rejectEnds?: boolean;
  } | null;
  actions: HanhDongViec;
  returnTargets: readonly { index: number; title: string }[];
  /** Từ chối ở bước kết thúc mà người gửi còn sửa rồi gửi duyệt lại được. */
  canResubmit?: boolean;
  summary: TomTat;
  /** Câu nói trước khi bấm: lần duyệt này sẽ bị máy chủ chặn. */
  approveWarning?: string | null;
  inputs: readonly ONhap[];
}

export type HanhDong = "approve" | "reject" | "consult" | "answer" | "addAfter" | "addWith" | "transfer";

export interface ThanLamViec {
  comment?: string;
  reason?: string;
  returnTo?: number;
  userIds?: string[];
  agree?: boolean;
  inputs?: Record<string, unknown>;
  lineIds?: string[];
}

export interface KetQuaNhieu {
  done: string[];
  failed: { taskId: string; message: string }[];
}

export const duyetViecApi = {
  chiTiet: (token: string, taskId: string) => authed<ChiTietViec>(`${P}/tasks/${encodeURIComponent(taskId)}`, token),
  lam: (token: string, taskId: string, hanhDong: HanhDong, than: ThanLamViec) =>
    authed<{ status: string }>(`${P}/tasks/${encodeURIComponent(taskId)}/${hanhDong}`, token, {
      method: "POST",
      body: JSON.stringify(than),
    }),
  nhieu: (token: string, taskIds: readonly string[], comment?: string) =>
    authed<KetQuaNhieu>(`${P}/tasks/bulk`, token, {
      method: "POST",
      body: JSON.stringify({ taskIds, decision: "approve", comment }),
    }),
  /** Gửi lúc trang đang đóng: chỉ `fetch(keepalive)` sống qua được, không đọc được câu trả lời. */
  guiKhiRoi: (token: string, duong: "bulk" | string, than: unknown) => {
    void fetch(assetUrl(`${P}/tasks/${duong === "bulk" ? "bulk" : `${encodeURIComponent(duong)}/approve`}`)!, {
      method: "POST",
      keepalive: true,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify(than),
    }).catch(() => {});
  },
};
