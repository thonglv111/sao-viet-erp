// Câu chữ cho từng thay đổi giữa hai bản luồng (`diffFlows`). Chuyển từ `flow/log-words.ts` của qt-mold.
import type { TruongLoai } from "../../../api/duyet";
import { indexNodes, rangeOf, type FlowChange, type FlowGraph } from "../../../lib/so-do-duyet/index.ts";
import { dichTuChoi, type KetTuChoi, laNgay, ngayChu, soVi, tenNhanh, tenTruong, type TenGoi } from "./chu";
import { nhanhTrong } from "./sua";

const TEN_CAI_DAT: Record<string, string> = {
  who: "người duyệt", decide: "cách quyết", due: "hạn duyệt", overdue: "cách xử lý khi quá hạn", reject: "nơi trả về",
  resubmit: "cách gửi lại", whenEmpty: "cách xử lý khi không có người duyệt", permissions: "quyền thêm và chuyển người",
  place: "vị trí", rule: "cách chia nhánh", whenAllEmpty: "cách xử lý khi mọi nhánh đều trống", when: "điều kiện",
};

const gio = (h: unknown): string =>
  typeof h !== "number" ? "" : h >= 24 && h % 24 === 0 ? `${h / 24} ngày` : `${h} giờ`;

const chu = (v: unknown): string => (typeof v === "string" || typeof v === "number" ? String(v) : "");

/** Tên nhánh của một chỗ rẽ chụp trong thay đổi: tên đặt sẵn, không thì khoảng mốc, không thì số thứ tự. */
function tenNhanhCu(re: FlowChange["in"], khoa: string | undefined, truong: readonly TruongLoai[], boTen = false): string {
  if (!re || khoa === undefined) return "";
  const i = re.branches.findIndex((b) => b.key === khoa);
  const b = re.branches[i];
  if (!b) return "";
  if (b.label && !boTen) return b.label;
  if (re.kind === "condition" && re.rule.kind === "ranges") {
    const t = truong.find((x) => x.name === (re.rule.kind === "ranges" ? re.rule.field : ""));
    const moc = re.rule.bounds.map((v) => (laNgay(t) ? ngayChu(v) : soVi(v)));
    if (i === 0) return `Dưới ${moc[0]}`;
    if (i >= moc.length) return `Từ ${moc[i - 1]} trở lên`;
    return `Từ ${moc[i - 1]} đến dưới ${moc[i]}`;
  }
  if (re.kind === "condition" && i === re.branches.length - 1) return "Còn lại";
  return `Nhánh ${i + 1}`;
}

const cacBuoc = (ds: readonly string[]) => ds.map((t) => t || "bước chưa đặt tên").join(" và ");

const laThemBoRe = (c: FlowChange) => c.op !== "change" && (c.what === "condition" || c.what === "parallel");
export const canSoDo = laThemBoRe;

/** Thêm hay bỏ cả một chỗ rẽ thì kể theo nhánh, mỗi nhánh một dòng. `graph` là bản còn chứa chỗ rẽ đó. */
export function keTheoNhanh(
  c: FlowChange, graph: FlowGraph | undefined, truong: readonly TruongLoai[], ten: TenGoi,
): { dau: string; nhanh: string[] } | null {
  if (!graph || !laThemBoRe(c)) return null;
  const byId = indexNodes(graph);
  const re = byId.get(c.node);
  if (re?.kind !== "condition" && re?.kind !== "parallel") return null;
  const dong = c.op === "add" ? "Thêm" : "Bỏ";
  const theo = re.kind === "parallel" ? "nhánh song song"
    : `chỗ rẽ theo ${re.rule.kind === "ranges" ? tenTruong(truong, re.rule.field) : "điều kiện"}`;
  const noi = tenNhanhCu(c.in, c.branch, truong);
  const nhanh = re.branches.map((b, i) => {
    const buoc = rangeOf(graph, b.next, re.join).flatMap((id) => {
      const n = byId.get(id);
      return n?.kind === "step" ? [n.title || "bước chưa đặt tên"] : [];
    });
    const dau = re.kind === "condition" ? tenNhanh(re, i, truong, ten) : b.label || `Nhánh ${i + 1}`;
    // Cùng chữ với sơ đồ: nhánh không có bước mà luồng còn bước khác thì đơn vẫn có người duyệt.
    const trong = (re.kind === "condition" ? nhanhTrong(graph, re, re.branches[i]) : null) ?? "Không thêm bước duyệt";
    return `${dau}: ${buoc.length ? buoc.join(", rồi ") : trong.toLowerCase()}`;
  });
  return { dau: `${dong} ${theo}${noi ? ` trong nhánh ${noi}` : ""}`, nhanh };
}

export function cauThayDoi(c: FlowChange, truong: readonly TruongLoai[], ket?: KetTuChoi): string {
  const ten = c.title || "bước chưa đặt tên";
  const noi = tenNhanhCu(c.in, c.branch, truong);
  const ai = noi ? `${ten} (nhánh ${noi})` : ten;
  const trongNhanh = noi && c.what !== "branch" && c.what !== "bound" ? ` trong nhánh ${noi}` : "";
  const trongRe = c.steps ?? [];
  if (c.what === "step") {
    if (c.op === "add") return `Thêm bước ${ten}${c.after ? ` sau ${c.after}` : ""}${trongNhanh}`;
    if (c.op === "remove") return `Bỏ bước ${ten}${trongNhanh}`;
    if (c.field === "title") return `Đổi tên bước ${chu(c.from)} thành ${chu(c.to)}`;
    return cauBuoc(c, ai, ket);
  }
  if (c.what === "parallel" || c.what === "condition") {
    if (c.op === "change") return `Đổi ${TEN_CAI_DAT[c.field ?? ""] ?? "cài đặt"} của chỗ rẽ nhánh`;
    const loai = c.what === "parallel" ? "nhánh song song" : "chỗ rẽ theo điều kiện";
    const dau = c.op === "add" ? "Thêm" : "Bỏ";
    return `${dau} ${loai}${trongRe.length ? ` có ${cacBuoc(trongRe)}` : ""}${trongNhanh}`;
  }
  if (c.what === "branch") {
    if (c.op === "change") {
      const nhanh = noi || ten;
      if (c.field === "label") {
        const cu = chu(c.from) || tenNhanhCu(c.in, c.branch, truong, true);
        const moi = chu(c.to) || tenNhanhCu(c.in, c.branch, truong, true);
        return `Đổi tên nhánh ${cu} thành ${moi}`;
      }
      if (c.field === "active") return `${c.to === false ? "Tắt" : "Bật"} nhánh ${nhanh}`;
      if (c.field === "end") {
        const den = c.to === "approve" ? "duyệt xong luôn" : c.to === "refuse" ? "không cho gửi duyệt" : "đi tiếp luồng";
        return `Nhánh ${nhanh}: đi hết nhánh thì ${den}`;
      }
      return `Đổi ${TEN_CAI_DAT[c.field ?? ""] ?? "cài đặt"} của nhánh ${nhanh}`;
    }
    const dau = c.op === "add" ? "Thêm" : "Bỏ";
    return `${dau} nhánh ${ten}${trongRe.length ? ` có ${cacBuoc(trongRe)}` : ""}`;
  }
  const rule = c.in?.kind === "condition" && c.in.rule.kind === "ranges" ? c.in.rule : undefined;
  const t = truong.find((x) => x.name === rule?.field);
  const moc = (v: unknown) => (laNgay(t) ? ngayChu(v) : soVi(v as number | string));
  const theo = rule ? ` theo ${tenTruong(truong, rule.field)}` : "";
  if (c.op === "add") return `Thêm mốc ${moc(c.to)}${theo}`;
  if (c.op === "remove") return `Bỏ mốc ${moc(c.from)}${theo}`;
  return `Đổi mốc ${moc(c.from)} thành ${moc(c.to)}`;
}

/** Một cài đặt của bước đã đổi, kèm giá trị cũ và mới khi nói được. */
function cauBuoc(c: FlowChange, ai: string, ket?: KetTuChoi): string {
  const cap = (v: unknown): readonly unknown[] => (Array.isArray(v) ? v : []);
  if (c.field === "due") {
    const [hanCu, nhacCu] = cap(c.from);
    const [han, nhac] = cap(c.to);
    const ra: string[] = [];
    if (hanCu !== han) {
      ra.push(han == null ? `${ai}: bỏ hạn duyệt` : hanCu == null ? `${ai}: đặt hạn ${gio(han)}` : `${ai}: đổi hạn ${gio(hanCu)} thành ${gio(han)}`);
    }
    if (nhacCu !== nhac) {
      ra.push(nhac == null ? `${ai}: bỏ nhắc trước hạn` : nhacCu == null ? `${ai}: nhắc trước hạn ${gio(nhac)}`
        : `${ai}: đổi nhắc trước hạn ${gio(nhacCu)} thành ${gio(nhac)}`);
    }
    if (ra.length) return ra.join(". ");
  }
  if (c.field === "reject") {
    const [dich] = cap(c.to);
    const den = dich === "step" ? c.toStep ?? "một bước đã chọn"
      : dich === "previous" ? c.previous ?? "Người lập"
        : dichTuChoi(ket)[String(dich) as keyof ReturnType<typeof dichTuChoi>] ?? String(dich);
    return `${ai}: từ chối thì về ${den}`;
  }
  return `${ai}: đổi ${TEN_CAI_DAT[c.field ?? ""] ?? "cài đặt"}`;
}
