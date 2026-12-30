import type { SacChip } from "../chung";
// Cách sơ đồ nói bằng lời: chữ trên thẻ, tên nhánh, câu của từng lỗi. Không để lộ mã hay tên trường.
import { haChuDau } from "../../../components/duyet/duongDi";
import type { RoleHolders, TruongLoai } from "../../../api/duyet";
import type {
  ApproverSource, ConditionNode, DecisionMode, FlowCondition, FlowGraph, FlowIssue, ParallelNode, ReturnTarget, StepNode,
} from "../../../lib/so-do-duyet/index.ts";
import { soBuoc } from "./sua";

export interface TenGoi {
  nguoi: (id: string) => string;
  vai: (id: string) => string;
  phong: (id: string) => string;
  danhMuc: (field: string, id: string) => string;
}

/** Dòng dưới ô "Cách duyệt": khi nào bước này dừng (đúng `_ket_cua_nhom` ở máy chủ). */
export function giaiThichCachDuyet(cach: DecisionMode, can?: number): string {
  if (cach === "one") return "Ai quyết trước thì theo người đó";
  if (cach !== "quorum") return "Một người từ chối là đơn dừng";
  if (!can) return "Nhập số người cần đồng ý";
  return `Cần ${can} người đồng ý. Không còn đủ ${can} người để đồng ý thì đơn dừng`;
}

export const soVi = (v: unknown): string =>
  typeof v === "number" ? v.toLocaleString("vi-VN") : String(v ?? "");

export const laSo = (t: TruongLoai | undefined) => t?.kind === "integer" || t?.kind === "decimal";
export const laNgay = (t: TruongLoai | undefined) => t?.kind === "date" || t?.kind === "datetime";
export const laDanhMuc = (t: TruongLoai | undefined) => t?.kind === "danh_muc" || t?.ref === "danh_muc";

/** Ngày theo giờ máy (không dùng `toISOString`: từ 0h đến 7h sáng ra hôm trước). */
export function homNay(themThang = 0, goc = new Date()): string {
  const d = new Date(goc.getFullYear(), goc.getMonth() + themThang, goc.getDate());
  const hai = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${hai(d.getMonth() + 1)}-${hai(d.getDate())}`;
}

/** 2026-12-24 → 24/12/2026. */
export const ngayChu = (v: unknown): string => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v ?? ""));
  return m ? `${m[3]}/${m[2]}/${m[1]}` : String(v ?? "");
};

export const tenTruong = (truong: readonly TruongLoai[], name: string): string =>
  truong.find((t) => t.name === name)?.title ?? "trường không còn dùng";

/** Người duyệt nói gọn: "Trưởng đơn vị của người đứng tên", "Người giữ vai trò Giám đốc". */
export function nguonNgan(s: ApproverSource, truong: readonly TruongLoai[], ten: TenGoi): string {
  let cau: string;
  switch (s.kind) {
    case "head":
      cau = s.level === 1 ? "Trưởng đơn vị" : s.level === 2 ? "Cấp trên" : s.level === 3 ? "Cấp trên nữa" : `Cấp trên bậc ${s.level}`;
      break;
    case "headChain": cau = "Lần lượt các trưởng đơn vị"; break;
    case "unitHead": cau = s.unitId ? `Trưởng ${ten.phong(s.unitId)}` : "Trưởng một đơn vị"; break;
    case "role": cau = s.role ? ten.vai(s.role) : "Chưa chọn vai trò"; break;
    case "user": cau = s.userIds.length ? s.userIds.map(ten.nguoi).join(", ") : "Chưa chọn người"; break;
    case "field": cau = s.field ? tenTruong(truong, s.field) : "Chưa chọn ô trên chứng từ"; break;
  }
  if (s.alsoRole) cau += ` kiêm ${ten.vai(s.alsoRole)}`;
  return cau;
}

/** Người giữ vai được duyệt đơn của phòng nào. `null` là giá trị màn chưa biết: không được coi là Mọi phòng. */
export function phamVi(scope: unknown): "all" | "unit" | "ownUnit" | null {
  if (scope === undefined) return "all";
  return scope === "all" || scope === "unit" || scope === "ownUnit" ? scope : null;
}

/** Dòng hai của thẻ: đúng tên nếu ra một người, không thì phạm vi của nguồn. Nguồn là vai mà tên bước không
 *  nhắc tên vai thì dòng này nói vai nào, để nhìn sơ đồ là biết ai duyệt. */
export function ketQua(s: ApproverSource, truong: readonly TruongLoai[], ten: TenGoi, giu: RoleHolders,
  tenBuocHien = ""): string {
  switch (s.kind) {
    case "user": return s.userIds.length ? s.userIds.map(ten.nguoi).join(", ") : "Chưa chọn người duyệt";
    case "role": {
      if (!s.role) return "Chưa chọn vai trò";
      const pv = phamVi(s.scope);
      if (!pv) return "Phạm vi duyệt chưa nhận ra";
      const vai = ten.vai(s.role);
      const daNeu = tenBuocHien.toLocaleLowerCase("vi").includes(vai.toLocaleLowerCase("vi"));
      if (pv === "unit") return daNeu ? "Chỉ duyệt đơn phòng họ quản lý" : `${vai} duyệt đơn phòng họ quản lý`;
      if (pv === "ownUnit") return daNeu ? "Chỉ người ở đúng phòng của đơn" : `${vai} duyệt đơn đúng phòng mình`;
      const v = giu[s.role];
      if (v?.total === 1 && v.people[0]) return daNeu ? v.people[0].name : `${v.people[0].name} giữ vai ${vai}`;
      if (v && v.total > 1) return daNeu ? `${v.total} người giữ vai trò này` : `${v.total} người giữ vai ${vai}`;
      return daNeu ? "Theo vai trò" : `Theo vai ${vai}`;
    }
    case "head": {
      const cuoi = "người đứng tên chứng từ";
      if (s.level === 1) return `Trưởng đơn vị của ${cuoi}`;
      if (s.level === 2) return `Cấp trên của trưởng đơn vị ${cuoi}`;
      if (s.level === 3) return `Cấp trên nữa của trưởng đơn vị ${cuoi}`;
      return `Cấp trên bậc ${s.level} của ${cuoi}`;
    }
    case "headChain": return "Chuỗi trưởng đơn vị của người đứng tên chứng từ";
    case "unitHead": return "Trưởng đơn vị đã chọn";
    case "field": return s.field ? `Theo ô ${tenTruong(truong, s.field)}` : "Chưa chọn ô";
  }
}

/** Từ chối tới hết thì chứng từ ra sao. Mỗi loại chứng từ tự khai ở máy chủ. */
export interface KetTuChoi { short: string; sentence: string }
export const KET_MAC_DINH: KetTuChoi = { short: "Chứng từ bị từ chối", sentence: "chứng từ bị từ chối" };

export const dichTuChoi = (ket: KetTuChoi = KET_MAC_DINH): Record<ReturnTarget, string> => ({
  submitter: "Người lập",
  previous: "Bước ngay trước",
  step: "Một bước ở trên",
  choose: "Để người từ chối chọn",
  end: `Kết thúc, ${ket.short.toLocaleLowerCase("vi")}`,
});
const DICH_NGAN: Record<Exclude<ReturnTarget, "end">, string> = {
  submitter: "Người lập", previous: "Bước trước", step: "Bước trên", choose: "Người từ chối chọn",
};

const TOAN_TU: Record<string, string> = {
  eq: "là", ne: "khác", in: "là một trong", gt: "lớn hơn", gte: "từ", lt: "nhỏ hơn", lte: "đến", between: "trong khoảng",
  within: "thuộc phòng", empty: "để trống", notEmpty: "có giá trị",
};

export const tenPhep = (op: string, t: TruongLoai | undefined): string =>
  op === "eq" && (laSo(t) || laNgay(t)) ? "bằng" : TOAN_TU[op] ?? op;

export function giaTriChu(c: FlowCondition, truong: TruongLoai | undefined, ten: TenGoi): string {
  const mot = (v: unknown): string => {
    if (truong?.ref === "user") return ten.nguoi(String(v));
    if (truong?.ref === "unit") return ten.phong(String(v));
    if (truong && laDanhMuc(truong)) return ten.danhMuc(truong.name, String(v));
    const o = truong?.options?.find((x) => x.value === v);
    if (o) return o.title;
    if (truong?.kind === "boolean") return String(v) === "true" ? "Có" : "Không";
    if (v === "" || v === undefined) return "(chưa nhập)";
    return laNgay(truong) ? ngayChu(v) : soVi(v);
  };
  if (c.op === "empty" || c.op === "notEmpty") return "";
  return Array.isArray(c.value) ? c.value.map(mot).join(" hoặc ") : mot(c.value);
}

export function cauDieuKien(c: FlowCondition, truong: readonly TruongLoai[], ten: TenGoi): string {
  const t = truong.find((x) => x.name === c.field);
  const ten_ = tenTruong(truong, c.field);
  if (t?.kind === "boolean" && c.op === "eq") return String(c.value) === "true" ? ten_ : `Không ${ten_.toLocaleLowerCase("vi")}`;
  return `${ten_} ${tenPhep(c.op, t)} ${giaTriChu(c, t, ten)}`.trim();
}

export function tenNhanh(
  node: ConditionNode | ParallelNode, index: number, truong: readonly TruongLoai[], ten: TenGoi,
): string {
  const nhanh = node.branches[index];
  if (!nhanh) return "";
  if (nhanh.label) return nhanh.label;
  if (node.kind === "parallel") return `Nhánh ${index + 1}`;
  if (node.rule.kind === "ranges") {
    const t = truong.find((x) => x.name === (node.rule.kind === "ranges" ? node.rule.field : ""));
    const moc = node.rule.bounds.map((b) => (b === "" ? "(chưa nhập)" : laNgay(t) ? ngayChu(b) : soVi(b)));
    if (index === 0) return `Dưới ${moc[0]}`;
    if (index >= moc.length) return `Từ ${moc[index - 1]} trở lên`;
    return `Từ ${moc[index - 1]} đến dưới ${moc[index]}`;
  }
  if (index === node.branches.length - 1) return "Còn lại";
  const when = node.branches[index]!.when ?? [];
  if (!when.length) return `Nhánh ${index + 1}`;
  const cau: string[] = [];
  for (let i = 0; i < when.length; i += 1) {
    const c = when[i]!, sau = when[i + 1];
    if (c.op === "gte" && sau?.op === "lte" && sau.field === c.field) {
      const t = truong.find((x) => x.name === c.field);
      cau.push(`${tenTruong(truong, c.field)} trong khoảng ${giaTriChu(c, t, ten)} đến ${giaTriChu(sau, t, ten)}`);
      i += 1;
    } else cau.push(cauDieuKien(c, truong, ten));
  }
  // Nhãn trên sơ đồ chỉ có chỗ cho chừng hai dòng: dài quá thì nói điều kiện đầu và số còn lại.
  const du = cau.join(" và ");
  return du.length <= 70 || cau.length === 1 ? du : `${cau[0]} và ${cau.length - 1} điều kiện khác`;
}

export interface ChuThe {
  title: string;
  who: string;
  reject: string;
}

export interface MoTa {
  buoc: (node: StepNode, so: number) => ChuThe;
  re: (node: ConditionNode | ParallelNode) => { title: string; sub: string };
  nhanh: (node: ConditionNode | ParallelNode, index: number) => string;
  tenBuoc: (id: string | undefined) => string;
  ket: KetTuChoi;
  cauLoi: (issue: FlowIssue) => string;
}

const GIOI_HAN: Record<string, string> = {
  nodes: "số khối", steps: "số bước", nesting: "số tầng lồng nhau", branches: "số nhánh",
};

/** Máy chủ bắt bước phải có tên: để trống thì gửi đúng tên đang hiện trên thẻ. Lưu và thử dùng chung. */
export function dienTenBuoc(graph: FlowGraph, moTa: MoTa): FlowGraph {
  const so = soBuoc(graph);
  return {
    ...graph,
    nodes: graph.nodes.map((n) => (n.kind === "step" && !n.title.trim()
      ? { ...n, title: moTa.buoc(n, so.get(n.id) ?? 0).title.slice(0, 200) } : n)),
  };
}

/** Câu lý do khi nguồn không còn ra được ai vì vai, người hay đơn vị không còn; rỗng nếu chỉ là chưa ai giữ vai. */
function lyDoChet(p: Readonly<Record<string, unknown>> | undefined, ten: TenGoi): string {
  const ds = (k: string) => (Array.isArray(p?.[k]) ? (p[k] as string[]) : []);
  const phan: string[] = [];
  if (ds("goneRoles").length) {
    phan.push("Vai này không còn");
    const trong = ds("roles").filter((r) => !ds("goneRoles").includes(r));
    if (trong.length) phan.push(`chưa ai giữ vai ${trong.map(ten.vai).join(", ")}`);
  }
  if (ds("goneUsers").length) phan.push(`${ds("goneUsers").map(ten.nguoi).join(", ")} đã nghỉ hoặc bị khóa`);
  if (ds("goneUnits").length) phan.push("Đơn vị được chọn không còn");
  return phan.join("; ");
}

export function taoMoTa(
  graph: FlowGraph, truong: readonly TruongLoai[], ten: TenGoi, giu: RoleHolders, ket: KetTuChoi = KET_MAC_DINH,
): MoTa {
  const so = soBuoc(graph);
  const tenBuoc = (id: string | undefined): string => {
    const node = graph.nodes.find((n) => n.id === id);
    if (node?.kind !== "step") return "";
    return node.title || `Bước ${so.get(node.id) ?? ""}`;
  };
  return {
    tenBuoc,
    ket,
    buoc: (node, thu) => {
      const dau = node.who[0];
      const them = node.who.length > 1 ? ` và ${node.who.length - 1} nguồn khác` : "";
      const title = node.title || (dau ? nguonNgan(dau, truong, ten) + them : thu ? `Bước ${thu}` : "Bước mới");
      const who = dau ? ketQua(dau, truong, ten, giu, title) + them : "Chưa chọn người duyệt";
      const dich = node.returnTo === "end" ? ket.short
        : node.returnTo === "step" ? `Bước ${tenBuoc(node.returnStep)}` : DICH_NGAN[node.returnTo];
      const lai = node.returnTo === "end" ? "" : node.resubmit === "resume" ? ", gửi lại: tiếp từ bước này" : ", gửi lại: từ đầu";
      // Dòng phụ trùng tên bước (bước chưa đặt tên, người duyệt đích danh) thì bỏ.
      return { title, who: who === title ? "" : who, reject: `Từ chối → ${dich}${lai}` };
    },
    re: (node) => ({
      title: node.kind === "parallel" ? "Song song"
        : node.rule.kind === "ranges" && node.rule.field ? `Xét ${haChuDau(tenTruong(truong, node.rule.field))}`
          : "Theo điều kiện",
      sub: `${node.branches.length} nhánh`,
    }),
    nhanh: (node, index) => tenNhanh(node, index, truong, ten),
    cauLoi: (i) => {
      if (i.params?.empty) return "Chưa nhập giá trị.";
      const buoc = tenBuoc(i.node) || "Bước này";
      const vai = Array.isArray(i.params?.roles)
        ? (i.params.roles as string[]).map(ten.vai).join(", ")
        : ten.vai(String(i.params?.role ?? ""));
      switch (i.code) {
        case "cycle": return "Luồng quay vòng, không bao giờ kết thúc.";
        case "unreachable": return "Có khối không đi tới được từ điểm bắt đầu.";
        case "deadEnd": return "Có đường không dẫn tới điểm kết thúc.";
        case "badNesting": return "Các nhánh lồng nhau sai cách.";
        case "noOtherwise": return "Nhánh cuối phải là \"Còn lại\".";
        case "neverTaken": return "Có nhánh không bao giờ được chọn vì nhánh trên đã nhận hết.";
        case "boundsOrder": return "Các mốc phải tăng dần.";
        case "rangeField": return "Chưa chọn trường để chia nhánh.";
        case "refuseWithSteps": return "Nhánh không cho gửi duyệt thì không cần có bước.";
        case "noApprover": return `${buoc} chưa có người duyệt.`;
        case "deadline": return "Hạn duyệt chưa hợp lý: nhắc phải sớm hơn hạn, và quá hạn cần có hạn.";
        case "limit": return `Vượt giới hạn ${GIOI_HAN[String(i.params?.what)] ?? ""} (${String(i.params?.limit ?? "")}).`;
        case "field": return "Có chỗ dùng trường không còn trong loại chứng từ này.";
        case "roleNobody": return lyDoChet(i.params, ten) ? `${lyDoChet(i.params, ten)}, chứng từ sẽ không gửi được.` : `Chưa ai giữ vai trò ${vai}.`;
        case "earlyInParallel": return "Duyệt xong luôn trong nhánh song song làm các nhánh khác bị bỏ.";
        case "returnTarget": return `${buoc} quay về một bước không nằm trên mọi đường tới nó.`;
        case "roleEmpty": {
          const chet = lyDoChet(i.params, ten);
          if (chet) return i.params?.partial ? `${chet}, bước chỉ còn người duyệt từ nguồn khác.` : `${chet}, bước này sẽ bị bỏ qua.`;
          const thieu = Array.isArray(i.params?.units) ? (i.params.units as string[]).join(" và ") : "";
          return thieu ? `Chưa ai giữ vai ${vai} ở phòng ${thieu}.` : `Chưa ai giữ vai ${vai}, bước này sẽ bị bỏ qua.`;
        }
        case "selfApprove": return `Người lập có thể tự duyệt ${buoc}.`;
        case "twiceInRow": return "Hai bước liền nhau do cùng một người duyệt.";
        case "quorumHigh": return `Số người cần duyệt (${String(i.params?.quorum)}) gần bằng số người có (${String(i.params?.people)}).`;
        case "emptyBranch": return "Có nhánh còn trống, chứng từ đi qua mà không ai duyệt.";
        case "sameBranches": return "Hai nhánh giống hệt nhau.";
        default: return "Luồng có chỗ chưa đúng.";
      }
    },
  };
}

/** Máy chủ gọi tông theo nghĩa (success, warning, danger), chip của màn gọi theo màu. */
const SAC_TONG: Record<string, SacChip> = { success: "la", warning: "vang", danger: "do" };
export const sacTrangThai = (tone: string): SacChip => SAC_TONG[tone] ?? "xam";
