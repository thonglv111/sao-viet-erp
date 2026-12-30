// API — Quy trình duyệt (`/api/duyet`). Hình dạng theo hợp đồng ở
// docs/superpowers/plans/2026-12-24-quy-trinh-duyet.md, giống qt-mold từng trường.
import { authed } from "./client";
import type { ApproverSource, FlowGraph, FlowIssue } from "../lib/so-do-duyet/index.ts";

const P = "/api/duyet";

export interface TomTatLuong {
  kind: "none" | "chain" | "branched";
  /** Các bước khi luồng không chia nhánh: tên bước và nguồn người duyệt. */
  chain: readonly { title: string; who: readonly ApproverSource[] }[];
  /** Tên mà nguồn người duyệt nhắc tới. Mã không có ở đây là thứ không còn. */
  names: {
    roles: Record<string, { name: string; total: number }>;
    users: Record<string, string>;
    units: Record<string, string>;
    fields: readonly TruongLoai[];
  };
  field: string | null;
  fieldTitle?: string | null;
  branches: number;
}

/** Một dòng của bảng Luồng duyệt. */
export interface FlowRow {
  type: string;
  title: string;
  subsystem: string;
  /** Luồng từ chối tới hết thì chứng từ ra sao, theo khai báo của loại. */
  onEnd?: { short: string; sentence: string };
  processVersion?: number;
  flow: {
    active: boolean;
    version: number;
    steps: number;
    summary: TomTatLuong;
    issues: { errors: number; warnings: number };
    savedAt: string | null;
  } | null;
}

export interface TypeFlow {
  flowId: string | null;
  version: number;
  active: boolean;
  graph: FlowGraph;
  issues: readonly FlowIssue[];
  refs: {
    users: Record<string, string>; units: Record<string, string>;
    /** Người chỉ đích danh trong sơ đồ đã nghỉ hoặc bị khóa. */
    goneUsers?: string[];
  };
}

export interface TruongLoai {
  name: string;
  title: string;
  kind: string;
  ref?: "user" | "unit" | "danh_muc";
  /** Số tiền: ô nhập có đọc bằng chữ và mốc bấm nhanh. */
  money?: boolean;
  options?: readonly { value: string; title: string }[];
}

export interface VaiGiu {
  name: string;
  unit?: string | null;
  total: number;
  /** Tên các phòng chưa ai giữ vai này. */
  emptyUnits?: readonly string[];
  people: readonly {
    id: string;
    name: string;
    delegate?: { id: string; name: string; until: string };
  }[];
}
export type RoleHolders = Record<string, VaiGiu>;

export interface MucDanhMuc { id: string; name: string }
export interface NguoiChon { id: string; name: string; unit?: string | null }
export interface PhongChon { id: string; name: string; depth: number; headName?: string | null }

export interface Suggestion {
  id: "one" | "two" | "ranges" | "copy";
  field?: string | null;
  bound?: number;
  types?: readonly { type: string; title: string }[];
}

export interface FlowVersionRow {
  version: number;
  savedAt: string | null;
  savedByName: string | null;
  steps: number;
}

export interface VersionDetail {
  version: number;
  graph?: FlowGraph;
  savedByName: string | null;
  savedAt: string;
  usedFrom: string | null;
  usedTo: string | null;
  refs: { users: Record<string, string>; units: Record<string, string> };
}

export interface TrialStep {
  index: number;
  node: string;
  title: string;
  after: readonly number[];
  status: "waiting" | "skipped" | "error";
  members: readonly { id: string; name: string | null; delegate?: { id: string; name: string | null } }[];
}

export interface Trial {
  submitter: { id: string; name: string | null };
  route: { nodes: readonly string[]; choices: Record<string, string>; values: Record<string, unknown> };
  refused: { node: string; message: string } | null;
  steps: readonly TrialStep[];
  rejected: {
    target: string;
    resubmit: "restart" | "resume";
    reset: readonly string[];
    candidates?: readonly string[];
  } | null;
}

export interface SampleDoc {
  id: string;
  number: string | null;
  createdAt: string | null;
  createdByName: string | null;
  values?: Record<string, string | number | boolean>;
}

export interface TrangThaiLoai {
  states: readonly { key: string; label: string; tone: string }[];
  moves: readonly { from: string; to: string; label: string }[];
  /** Khoá của trạng thái đang chờ duyệt, mỗi loại chứng từ một khác. */
  cho_duyet?: string;
}

export interface LogLine {
  id: string;
  kind: "flowVersion" | "flowActive" | "parameters";
  at: string;
  actor: { id: string; name: string } | null;
  version?: number;
  current?: boolean;
  steps?: number;
  first?: boolean;
  changes?: readonly import("../lib/so-do-duyet/index.ts").FlowChange[];
  more?: number;
  active?: boolean;
}
export interface LogPage { data: readonly LogLine[]; meta: { nextCursor: string | null } }

export type RunView = "waiting" | "stuck" | "done" | "all";
export type StuckCode = "overdue" | "nobody" | "locked" | "noUnit" | "longWait";

export interface RunRow {
  id: string;
  type: string;
  typeTitle?: string;
  recordId: string;
  number: string | null;
  status: string;
  submitter: { id: string; name: string | null };
  submittedAt: string;
  endedAt: string | null;
  active: readonly {
    index: number;
    title: string;
    /** Tên mọi người của bước, kể cả người đã quyết. */
    members?: readonly (string | null)[];
    people: readonly { id: string; name: string | null; delegatedFrom: string | null }[];
  }[];
  waitingSince: string | null;
  overdueSince: string | null;
  stuck: { code: StuckCode; level: number; title: string; since: string | null } | null;
}
export interface RunsPage { items: readonly RunRow[]; nextCursor: string | null }
/** Lý do kẹt gặp nhiều nhất (từ 2 lượt); `node` là bước trên sơ đồ để nút "Sửa bước này" mở đúng chỗ. */
export interface RunHint { type: string; code: StuckCode; node: string; title: string; count: number; of: number }

/** Chứng từ đang chờ duyệt mà chưa mở được lượt. */
export interface UnopenedDoc {
  type: string;
  typeTitle: string;
  id: number;
  number: string | null;
  submitterName: string | null;
  sentAt: string | null;
  reason: string;
}

export interface RunCounts {
  waiting: number;
  stuck: number;
  waitingCapped?: boolean;
  stuckCapped?: boolean;
  hint?: RunHint | null;
}

export type LogKind = "flow" | "active" | "parameters";

/** Lọc nhật ký ở máy chủ; `from`, `to` là ngày giờ Việt Nam `YYYY-MM-DD`, tính cả hai đầu. */
export interface LocNhatKy { cursor?: string; actorId?: string; from?: string; to?: string; kinds?: string }

export interface RunDetail {
  run: RunRow;
  /** Đích mở chứng từ của người đang xem; máy chủ trả null khi họ không mở được. */
  open: { nav: string; params?: Record<string, unknown> } | null;
  flow: { id: string | null; title: string | null; version: number | null };
  graph: SoDoChungTu | null;
  route: { nodes: readonly string[]; choices: Record<string, string>; values: Record<string, unknown> } | null;
  levels: readonly {
    index: number;
    node: string | null;
    after: readonly number[];
    title: string;
    status: string;
    skipReason: string | null;
    people: readonly {
      id: string;
      name: string | null;
      status: string;
      decidedAt: string | null;
      dueAt: string | null;
      createdAt: string;
      delegatedFrom: string | null;
    }[];
  }[];
  amount: { field: string; title: string; value: number | string } | null;
}

export interface Delegation {
  id: string;
  fromUserId: string;
  fromName: string | null;
  toUserId: string;
  toName: string | null;
  startsAt: string;
  endsAt: string;
  types: readonly string[] | null;
  moveExisting: boolean;
  state: "scheduled" | "active" | "ended" | "cancelled";
}

export interface ThayNguoiXemTruoc {
  steps: readonly { type: string; node: string; title: string }[];
  tasks: number;
  taskTypes: readonly string[];
  /** Người đang duyệt cùng loại, nhiều việc chờ xếp trước: gợi ý người thay. */
  peers: readonly { id: string; name: string | null }[];
}
export interface NguoiKhoa { userId: string; name: string }

export interface LocLuotChay {
  view: RunView;
  type?: string;
  q?: string;
  cursor?: string;
  limit?: number;
  /** Khoảng ngày gửi (yyyy-mm-dd). */
  from?: string;
  to?: string;
}

async function goi<T>(path: string, token: string, init?: { method?: string; body?: unknown }): Promise<T> {
  return authed<T>(P + path, token, {
    ...(init?.method ? { method: init.method } : {}),
    ...(init?.body !== undefined ? { body: JSON.stringify(init.body) } : {}),
  });
}

/** Bước đang không ra người duyệt: thiếu gì, khai ở đâu (máy chủ viết sẵn câu). */
export interface ThieuNguoiDuyet { node: string; title: string; skip: boolean; message: string }

/** Mảng trả thẳng hay bọc `{data}` đều đọc được. */
function boc<T>(x: unknown): T {
  if (x && typeof x === "object" && !Array.isArray(x) && "data" in x && !("meta" in x)) {
    return (x as { data: T }).data;
  }
  return x as T;
}

const enc = encodeURIComponent;
const loai = (type: string) => `/types/${enc(type)}`;
function query(obj: Record<string, string | number | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(obj)) if (v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
const lay = async <T,>(path: string, token: string) => boc<T>(await goi<unknown>(path, token));

export const duyetApi = {
  types: (t: string) => lay<FlowRow[]>("/types", t),
  /** Người gửi rút lại chứng từ chưa ai quyết. */
  rut: (t: string, type: string, id: number) =>
    goi<unknown>(`/documents/${enc(type)}/${id}/withdraw`, t, { method: "POST", body: {} }),
  flow: (t: string, type: string) => lay<TypeFlow>(`${loai(type)}/flow`, t),
  saveFlow: (t: string, type: string, body: { definition?: FlowGraph; active?: boolean; expectedVersion: number }) =>
    goi<{ version?: number }>(`${loai(type)}/flow`, t, { method: "PUT", body }),
  fields: (t: string, type: string) => lay<TruongLoai[]>(`${loai(type)}/fields`, t),
  options: (t: string, type: string, field: string, loc: { search?: string; ids?: string }) =>
    lay<MucDanhMuc[]>(`${loai(type)}/options/${enc(field)}${query(loc)}`, t),
  roleHolders: (t: string, type: string) => lay<RoleHolders>(`${loai(type)}/roleHolders`, t),
  users: (t: string, search: string) => lay<NguoiChon[]>(`/userOptions${query({ search })}`, t),
  units: (t: string) => lay<PhongChon[]>("/unitOptions", t),
  vacancies: async (t: string, type: string, definition: unknown) =>
    boc<ThieuNguoiDuyet[]>(await goi<unknown>(`${loai(type)}/vacancies`, t, { method: "POST", body: { definition } })),
  suggestions: (t: string, type: string) => lay<Suggestion[]>(`/suggestions${query({ type })}`, t),
  versions: (t: string, type: string) => lay<FlowVersionRow[]>(`${loai(type)}/flowVersions`, t),
  version: (t: string, type: string, v: number) => lay<VersionDetail>(`${loai(type)}/flowVersions/${v}`, t),
  samples: (t: string, type: string) => lay<SampleDoc[]>(`${loai(type)}/sampleDocuments?limit=5`, t),
  states: (t: string, type: string) => lay<TrangThaiLoai>(`${loai(type)}/states`, t),
  log: (t: string, type: string, cursor?: string, loc: Omit<LocNhatKy, "cursor"> = {}) =>
    goi<LogPage>(`${loai(type)}/log${query({ limit: 30, cursor, ...loc })}`, t),
  trial: async (
    t: string,
    type: string,
    body: { definition: FlowGraph; values?: Record<string, unknown>; documentId?: string; rejectAt?: string },
  ) => boc<Trial>(await goi<unknown>(`${loai(type)}/resolve`, t, { method: "POST", body })),
  runs: (t: string, loc: LocLuotChay) => goi<RunsPage>(`/runs${query({ ...loc })}`, t),
  runCounts: (t: string) => lay<RunCounts>("/runs/counts", t),
  unopened: (t: string) => lay<UnopenedDoc[]>("/unopened", t),
  openUnopened: (t: string, body: { type?: string; id?: number }) =>
    goi<{ opened: number }>("/unopened/open", t, { method: "POST", body }),
  run: (t: string, id: string) => lay<RunDetail>(`/runs/${enc(id)}`, t),
  delegations: (t: string, ca: boolean) => lay<Delegation[]>(`/admin/delegations${ca ? "?all=true" : ""}`, t),
  addDelegation: (
    t: string,
    body: {
      fromUserId: string;
      toUserId: string;
      startsAt: string;
      endsAt: string;
      types: string[] | null;
      moveExisting: boolean;
    },
  ) => goi<unknown>("/admin/delegations", t, { method: "POST", body }),
  cancelDelegation: (t: string, id: string) =>
    goi<unknown>(`/admin/delegations/${enc(id)}/cancel`, t, { method: "POST", body: {} }),
  replacePreview: (t: string, fromUserId: string) =>
    lay<ThayNguoiXemTruoc>(`/admin/replaceApprover/preview${query({ fromUserId })}`, t),
  replaceApprover: async (t: string, body: { fromUserId: string; toUserId: string; moveOpen: boolean }) =>
    boc<{ flows: number; steps: number; moved: number; kept: number }>(
      await goi<unknown>("/admin/replaceApprover", t, { method: "POST", body }),
    ),
  lockedApprovers: (t: string) => lay<NguoiKhoa[]>("/admin/lockedApprovers", t),
};

/** Mã lỗi máy chủ kèm (`FLOW_CONFLICT`, `FLOW_INVALID`…), nếu có. */
export function maLoiDuyet(e: unknown): string | null {
  const d = (e as { detail?: { code?: unknown } } | null)?.detail;
  return d && typeof d.code === "string" ? d.code : null;
}

// --- Đường đi của chứng từ (gói C và K dựng màn trên các câu trả lời này) ------------------------

export interface NguoiTen { id: string; name: string | null }

/** Sơ đồ gửi kèm chứng từ: trường bị che thì mốc rỗng, nhánh không có tên. `names`: tên của giá trị mà điều kiện so
 *  với và giá trị thật trong `route.values`; phòng khóa theo id, người và mục danh mục khóa `"<trường>:<id>"`. */
export type SoDoChungTu = import("../lib/so-do-duyet/index.ts").FlowGraph & { names: Record<string, string> };

export interface DuongDaDi {
  nodes: readonly string[];
  choices: Record<string, string>;
  values: Record<string, unknown>;
  restartReason?: "pathChanged";
}

/** Một cột của dòng hàng, để kể phần đã sửa. Cột tiền người xem không được thấy thì không có. */
export interface CotDong { name: string; title: string; kind: string; money?: boolean }

export interface DoiTruong { field: string; from: unknown; to: unknown }

/** Người gửi đã sửa gì sau vòng bị trả. */
export interface PhanDaSua {
  fields: readonly DoiTruong[];
  lines: readonly {
    table: "lines";
    lineId: string;
    previousLineId?: string;
    position: number;
    kind: "added" | "removed" | "changed";
    fields: readonly DoiTruong[];
  }[];
  /** Mã dòng ở vòng bị trả → mã dòng mới, để dấu "cần sửa" đi theo dòng. */
  matched: Record<string, string>;
}

export interface NhiemVuTrenDuong {
  taskId: string;
  pass: number;
  assignee: NguoiTen | null;
  kind: string;
  parentId: string | null;
  addedBy: NguoiTen | null;
  delegatedFrom: NguoiTen | null;
  status: string;
  auto: string | null;
  comment: string | null;
  dueAt: string | null;
  decidedAt: string | null;
  createdAt: string;
}

export interface BuocTrenDuong {
  index: number;
  key: string;
  node: string;
  after: readonly number[];
  title: string;
  status: "waiting" | "active" | "passed" | "rejected" | "skipped" | "carried";
  skipReason: "condition" | "empty" | null;
  pass: number;
  groups: readonly {
    index: number;
    title: null;
    mode: string;
    quorum: number | null;
    status: "open" | "passed" | "rejected" | "skipped";
    members: readonly NguoiTen[];
  }[];
  tasks: readonly NhiemVuTrenDuong[];
}

export interface VongDuyet {
  runId: string;
  round: number;
  flowTitle: string | null;
  flowVersion: number;
  status: string;
  submitter: NguoiTen | null;
  submittedAt: string;
  endedAt: string | null;
  currentLevel: number | null;
  active: readonly number[];
  levels: readonly BuocTrenDuong[];
}

export interface VongTrenDuong extends VongDuyet {
  message: string | null;
  returned: { reason: string; lineIds: readonly string[]; at: string; by: NguoiTen } | null;
  changes: PhanDaSua | null;
  graph: SoDoChungTu | null;
  route: DuongDaDi | null;
}

/** `GET /documents/{type}/{id}/road`, vòng mới nhất trước. `work`, `pending`, `next` rỗng tới khi có việc sau duyệt. */
export interface DuongChungTu {
  rounds: readonly VongTrenDuong[];
  work: readonly never[];
  pending: readonly never[];
  next: readonly never[];
  /** Trường người này được thấy, để gọi tên trường và giá trị. */
  fieldInfo?: readonly TruongLoai[];
  lineFieldInfo?: readonly CotDong[];
}

export interface NguoiTrenDuong extends NguoiTen {
  unit: { id: string; title: string; head: boolean } | null;
}

/** `POST /route/preview` thân `{type, id?, values?}`. */
export interface XemTruocDuong {
  submitter: NguoiTrenDuong;
  /** Null khi loại này không có luồng đang bật: gửi là xong. */
  approval: {
    flow: { id: string; title: string; version: number; versionId: string };
    target: "review" | "approved";
    steps: readonly {
      index: number;
      node: string;
      title: string;
      after: readonly number[];
      status: "waiting" | "skipped" | "error";
      reason: "condition" | "empty" | null;
      error: { code: string; message: string; unit: { id: string; title: string } | null } | null;
      groups: readonly {
        mode: string;
        quorum: number | null;
        members: readonly (NguoiTrenDuong & { delegate: (NguoiTrenDuong & { until: string }) | null })[];
      }[];
      dueAfterHours: number | null;
      returnTo: string;
      resubmit: "restart" | "resume";
    }[];
    graph: SoDoChungTu;
    route: DuongDaDi;
  } | null;
  /** Gửi duyệt lúc này sẽ bị từ chối. */
  blocked: boolean;
  problems: readonly { code: string; message: string; node: string | null }[];
  downstream: readonly never[];
  /** Đổi một trường trong số này thì hỏi lại đường. */
  fields: readonly string[];
  fieldInfo: readonly TruongLoai[];
}
