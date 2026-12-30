// API Hộp thư (`/api/hop-thu`) và phần "Ủy quyền của tôi" (`/api/duyet/delegations`).
import { authed } from "./client";
import type { BuocNguoi } from "../components/duyet/ChuoiNguoi";
import type { DuongChungTu, Delegation, VongDuyet } from "./duyet";

const P = "/api/hop-thu";

export type TabHopThu = "all" | "todo" | "unread" | "done";

export interface DemHopThu {
  /** Số cạnh Hộp thư và trên chuông, bằng `unread`. Việc chờ đã đọc chỉ còn ở `pending` (số của Công việc). */
  total: number;
  pending: number;
  overdue: number;
  unread: number;
  /** Mã các việc chờ còn tin chưa đọc, nằm trong `unread`. */
  unreadTasks: string[];
  /** Việc đang giao cho tôi và việc chờ trong hàng tôi làm: hai phần còn lại của số "Công việc". */
  mine: number;
  unclaimed: number;
  /** Có đơn chờ tôi duyệt, tôi đã quyết hay tôi đã gửi. Không có thì mục Công việc ẩn. */
  coDuyet: boolean;
}

interface DongChung {
  key: string;
  at: string;
  /** Ngày giờ Việt Nam, `YYYY-MM-DD`. */
  day: string;
  title: string;
  sub: string | null;
  unread: boolean;
  noticeIds: string[];
  count: number;
  amount: number | null;
  dueAt: string | null;
  overdue: boolean;
}

export interface DongViec extends DongChung {
  kind: "task";
  taskId: string;
  taskKind: string;
  status: string;
  /** Đích trả của bước: "end" là từ chối hẳn. */
  returnTo?: string;
  type: string;
  typeTitle: string;
  recordId: string;
  number: string | null;
  party: string | null;
  submitter: string | null;
  /** Câu loại chứng từ tự khai để phân biệt hai đơn cùng người (vd "Chấm ra ngày 02/03/2027"). */
  note?: string | null;
}

export interface DongTin extends DongChung {
  kind: "notice";
  channel: string | null;
  event: string | null;
  target: { kenh: string | null; params: Record<string, unknown> };
}

export type Dong = DongViec | DongTin;

export interface TrangHopThu {
  items: Dong[];
  nextCursor: string | null;
  types: { type: string; title: string }[];
}

export interface LocHopThu {
  tab: TabHopThu;
  loai?: string;
  overdue?: boolean;
  q?: string;
}

/** Duyệt được một lượt, nhưng sẽ ghi một điều người bấm phải thấy trước (vd lỗi "NV quên chấm"). */
export interface CanhBaoDuyet {
  taskId: string;
  /** Ghi cạnh đơn đó. */
  note: string;
  /** Câu chung của loại; hộp đặt số đơn lên trước. */
  message: string;
}

export interface VuongDuyet {
  taskId: string;
  number: string | null;
  typeTitle: string;
  reason: string;
  /** Vướng vì còn phải gõ (ý kiến, ô điền): mở hộp cho gõ. Không thì máy chủ sẽ từ chối. */
  input?: boolean;
}

const goi = <T>(token: string, path: string, body?: unknown) =>
  authed<T>(path, token, body === undefined ? undefined : { method: "POST", body: JSON.stringify(body) });

function chuoi(tham: Record<string, string | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(tham)) if (v) p.set(k, v);
  return p.size ? `?${p}` : "";
}

export interface ChungTuCuaTin {
  type: string;
  typeTitle: string;
  recordId: string;
  runId: string;
  number: string | null;
  open: { nav: string; params: Record<string, unknown> } | null;
  lines: { id: string; ten: string }[];
  /** Các dòng chi tiết như ở ngăn người duyệt; trống khi không còn được xem chứng từ. */
  facts?: { label: string; value: string; tone?: string | null }[];
}

/** Việc của mình đã đi tới đâu: ai quyết bước đó, duyệt hay trả, lúc nào. */
export interface KetQuaViec {
  status: string;
  action: "approved" | "rejected" | null;
  by: string | null;
  byMe: boolean;
  at: string | null;
}

export type CheDoDuyet = "waiting" | "sent" | "handled";

/** Một dòng của bảng Công việc › Duyệt. Chế độ "Tôi đã gửi" có `runId`, hai chế độ kia có `taskId`. */
export interface DongBang {
  taskId?: string;
  runId?: string;
  kind?: string;
  status: string;
  type: string;
  typeTitle: string;
  recordId: string;
  number: string | null;
  party: string | null;
  note?: string | null;
  amount: number | null;
  level?: { index: number; title: string; returnTo: string } | number | null;
  submitter?: { id: string; name: string | null } | null;
  dueAt?: string | null;
  overdue?: boolean;
  createdAt?: string;
  decidedAt?: string | null;
  submittedAt?: string;
  steps: readonly BuocNguoi[];
}

export interface TrangBang {
  items: DongBang[];
  total: number;
  page: number;
  size: number;
  counts: { waiting: number; sent: number };
  types: { type: string; title: string }[];
}

export interface LocBang {
  view: CheDoDuyet;
  q?: string;
  loai?: string;
  overdue?: boolean;
  status?: string;
  sort?: string;
  dir?: "asc" | "desc";
  page: number;
  size: number;
}

function thamSo(loc: object): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(loc)) if (v !== undefined && v !== "" && v !== false) p.set(k, String(v));
  return `?${p}`;
}

export const hopThuApi = {
  ds: (token: string, loc: LocHopThu, cursor?: string | null) =>
    goi<TrangHopThu>(token, `${P}${chuoi({
      tab: loc.tab,
      loai: loc.loai,
      overdue: loc.overdue ? "true" : undefined,
      q: loc.q?.trim(),
      cursor: cursor ?? undefined,
    })}`),
  dem: (token: string) => goi<DemHopThu>(token, `${P}/dem`),
  daDoc: (token: string, ids: string[]) => goi<void>(token, `${P}/da-doc`, { ids }),
  chuaDoc: (token: string, ids: string[]) => goi<void>(token, `${P}/chua-doc`, { ids }),
  daDocNgay: (token: string, day: string) => goi<void>(token, `${P}/da-doc-ngay`, { day }),
  /** Ẩn tin với riêng người bấm. */
  xoa: (token: string, ids: string[]) => goi<void>(token, `${P}/xoa`, { ids }),
  daDocHet: (token: string) => goi<void>(token, `${P}/da-doc-het`, {}),
  dongHang: (token: string, taskId: string) =>
    goi<{ items: { id: string; ten: string }[] }>(token, `${P}/viec/${encodeURIComponent(taskId)}/dong`),
  xemTruocDuyet: (token: string, taskIds: string[]) =>
    goi<{ blocked: VuongDuyet[]; warnings?: CanhBaoDuyet[] }>(token, `${P}/xem-truoc-duyet`, { taskIds }),

  /** Chứng từ mà một tin kết quả duyệt nói tới. */
  chungTu: (token: string, tinId: string) => goi<ChungTuCuaTin>(token, `${P}/tin/${encodeURIComponent(tinId)}/chung-tu`),
  /** Đúng một dòng, để mở thẳng từ chuông hay đường dẫn. */
  motDong: (token: string, dich: { viec?: string; tin?: string }) => goi<Dong>(token, `${P}/dong${thamSo(dich)}`),
  ketQuaViec: (token: string, taskId: string) =>
    goi<KetQuaViec>(token, `${P}/viec/${encodeURIComponent(taskId)}/ket-qua`),
  bang: (token: string, loc: LocBang) =>
    goi<TrangBang>(token, `${P}/duyet${thamSo(loc)}`),
  rutLai: (token: string, type: string, id: string) =>
    goi<unknown>(token, `/api/duyet/documents/${encodeURIComponent(type)}/${encodeURIComponent(id)}/withdraw`, {}),
  chungTuDaGui: (token: string, runId: string) =>
    goi<ChungTuCuaTin>(token, `${P}/duyet/luot/${encodeURIComponent(runId)}`),
  /** Đường đi đầy đủ: có ai trả, vì sao, dòng nào cần sửa. */
  duongDi: (token: string, type: string, id: string) =>
    goi<DuongChungTu>(token, `/api/duyet/documents/${encodeURIComponent(type)}/${encodeURIComponent(id)}/road`),

  /** Các vòng gửi duyệt của chứng từ, mới nhất trước. */
  tienTrinh: (token: string, type: string, id: string) =>
    goi<VongDuyet[]>(token, `/api/duyet/documents/${encodeURIComponent(type)}/${encodeURIComponent(id)}/progress`),

  uyQuyen: (token: string) => goi<Delegation[]>(token, "/api/duyet/delegations?all=true"),
  themUyQuyen: (
    token: string,
    body: { toUserId: string; startsAt: string; endsAt: string; types: string[] | null; moveExisting: boolean },
  ) => goi<unknown>(token, "/api/duyet/delegations", body),
  huyUyQuyen: (token: string, id: string) =>
    goi<unknown>(token, `/api/duyet/delegations/${encodeURIComponent(id)}/cancel`, {}),
};
