// Đường đi của một chứng từ thành những thứ màn vẽ được: các ô, các cột của sơ đồ ngang, bảng lịch sử.
// Theo `road-model.ts`, `road-branches.ts`, `road-diagram.tsx`, `road-view.tsx` của qt-mold. Chỉ tính, không vẽ.
import type {
  BuocTrenDuong, DuongDaDi, NguoiTen, NhiemVuTrenDuong, PhanDaSua, SoDoChungTu, TruongLoai, VongTrenDuong,
  XemTruocDuong,
} from "../../api/duyet";
import type { ConditionNode, FlowCondition, FlowNode } from "../../lib/so-do-duyet/index.ts";

/** Đã qua, đang chờ, chưa tới, bị trả hay bị từ chối. */
export type TrangThaiO = "xong" | "dang" | "sau" | "tra";

export interface ODuong {
  key: string;
  nut: string | null;
  nhan: string;
  chu: string;
  nguoi: NguoiTen | null;
  ten: string;
  /** Mỗi ý một dòng, không nối bằng dấu phẩy. */
  ghiChu: string[];
  trangThai: TrangThaiO;
}

export interface CacO {
  dau: ODuong;
  buoc: ODuong[];
  cuoi: ODuong | null;
}

export interface NhanhKhongDi { key: string; vi: string; lamGi: string }

export type Cot = { key: string; nhanVao?: string } & (
  | { kieu: "o"; o: ODuong[] }
  | { kieu: "re"; tieuDe: string; giaTri: string; nhanh: string; khongDi: NhanhKhongDi[] }
);

/** Việc làm sau khi duyệt xong (gói I mới trả). */
export interface SauDuyet { unit: { id: string; title: string } | null; title: string | null }

export interface SuKien {
  key: string;
  luc: string;
  ai: NguoiTen | null;
  viec: "Gửi duyệt" | "Gửi lại" | "Duyệt" | "Tự duyệt" | "Trả lại" | "Từ chối" | "Tự trả lại" | "Rút lại"
    | "Đồng ý hủy" | "Giữ nguyên đơn";
  noiDung: string | null;
  lan: number;
}

const hai = (n: number) => String(n).padStart(2, "0");

/** Tên trường đứng giữa câu: hạ chữ cái đầu. Từ đầu viết tắt ("VAT", "NV") thì giữ nguyên. */
export function haChuDau(ten: string): string {
  const dau = ten.split(" ")[0] ?? "";
  if (dau.length > 1 && dau === dau.toLocaleUpperCase("vi")) return ten;
  return ten.charAt(0).toLocaleLowerCase("vi") + ten.slice(1);
}

/** Hôm nay chỉ ghi giờ, ngày khác ghi ngày; `du` giữ cả hai (bảng lịch sử). */
export function lucChu(at: string | null, bayGio: Date = new Date(), du = false): string {
  if (!at) return "";
  const d = new Date(at);
  const gio = `${hai(d.getHours())}:${hai(d.getMinutes())}`;
  if (d.toDateString() === bayGio.toDateString()) return gio;
  const ngay = `${hai(d.getDate())}/${hai(d.getMonth() + 1)}`;
  return du ? `${ngay} ${gio}` : ngay;
}

// --- Ô của vòng mới nhất --------------------------------------------------------------------------

const daQuyet = (t: NhiemVuTrenDuong) => t.status === "approved" || t.status === "rejected";
/** Việc của lượt đang chạy ở bước: bị trả về bước trước thì việc lượt cũ không còn nói gì về bước này. */
const viecLuotNay = (b: BuocTrenDuong) => b.tasks.filter((t) => t.pass === b.pass && t.kind !== "consult");

const moiNhat = (ds: readonly NhiemVuTrenDuong[]) =>
  ds.filter(daQuyet).sort((a, b) => (a.decidedAt ?? "").localeCompare(b.decidedAt ?? "")).at(-1);

/** Bước giữ từ vòng trước không có việc ở vòng này: lấy người và giờ của vòng đã duyệt nó. */
function viecVongTruoc(cuHon: readonly VongTrenDuong[], nut: string): NhiemVuTrenDuong | undefined {
  for (const v of cuHon) {
    const t = moiNhat((v.levels.find((l) => l.node === nut)?.tasks ?? []).filter((x) => x.status === "approved"));
    if (t) return t;
  }
  return undefined;
}

const LY_DO_TU_QUA: Record<string, string> = {
  previousLevel: "Đã duyệt ở bước trước",
  onBehalf: "Lập hộ nên tính là đã duyệt",
  overdue: "Quá hạn duyệt",
};

/** Tên bước để trống lúc lưu thì máy lấy danh sách người duyệt làm tên: chỗ đã nói người rồi thì không nói lại. */
export function tenBuocRieng(title: string, thanhVien: readonly { name?: string | null }[]): string {
  const nguoi = new Set(thanhVien.map((n) => n.name));
  return title.split(", ").every((phan) => !phan.trim() || nguoi.has(phan)) ? "" : title;
}

function oBuoc(vong: VongTrenDuong, cuHon: readonly VongTrenDuong[], b: BuocTrenDuong, bayGio: Date,
  quyetChu: ReturnType<typeof chuQuyet>): ODuong {
  const viec = viecLuotNay(b);
  const thanhVien = b.groups[0]?.members ?? [];
  const cu = b.status === "carried" ? viecVongTruoc(cuHon, b.node) : undefined;
  const quyet = moiNhat(viec) ?? cu;
  const cho = viec.find((t) => t.status === "pending" || t.status === "waiting");
  const trangThai: TrangThaiO =
    b.status === "rejected" ? "tra"
      : b.status === "passed" || b.status === "carried" || b.status === "skipped" ? "xong"
        : vong.status === "running" && vong.active.includes(b.index) ? "dang" : "sau";
  // Đang chờ thì ô nói về người đang giữ, không phải người vừa duyệt trong cùng bước.
  const nguoi = (trangThai === "dang" ? cho : quyet)?.assignee
    ?? (trangThai === "tra" ? moiNhat(viec.filter((t) => t.status === "rejected"))?.assignee : undefined)
    ?? thanhVien[0] ?? null;
  const gio = lucChu(quyet?.decidedAt ?? null, bayGio);
  const boQua = b.status === "skipped";
  const chu =
    boQua ? "Bỏ qua"
      : trangThai === "xong" ? `${quyet?.auto ? "Tự duyệt" : quyetChu.duyet} ${gio}`.trim()
        : trangThai === "dang" ? "Đang chờ"
          : trangThai === "tra" ? (vong.status === "rejected" ? quyetChu.tuChoi ?? "Từ chối" : "Trả lại") : "";
  const ghiChu: string[] = [];
  if (quyet?.auto && LY_DO_TU_QUA[quyet.auto]) ghiChu.push(LY_DO_TU_QUA[quyet.auto]!);
  if (quyet?.delegatedFrom) ghiChu.push(`Duyệt thay ${quyet.delegatedFrom.name ?? ""}`.trim());
  else if (cho?.delegatedFrom) ghiChu.push(`Duyệt thay ${cho.delegatedFrom.name ?? ""}`.trim());
  if (trangThai === "tra") ghiChu.push(lucChu(quyet?.decidedAt ?? null, bayGio));
  if (trangThai === "xong") {
    // Bước cần nhiều người thì nói đủ ai đã duyệt, không chỉ người bấm sau cùng.
    const khac = viec.filter((t) => t.status === "approved" && t !== quyet && t.assignee?.id !== quyet?.assignee?.id)
      .map((t) => `${t.assignee?.name ?? ""}${t.delegatedFrom ? ` (thay ${t.delegatedFrom.name ?? ""})` : ""}`);
    if (khac.length) ghiChu.push(`Cùng ${khac.join(" và ")}`);
  }
  if (thanhVien.length > 1 && (trangThai === "dang" || trangThai === "sau")) {
    const mode = b.groups[0]!.mode;
    const xong = viec.filter((t) => t.status === "approved").length;
    if (mode === "one") ghiChu.push(`Hoặc ${thanhVien.length - 1} người khác`);
    else if (mode === "quorum") ghiChu.push(`Đã duyệt ${xong}/${b.groups[0]!.quorum ?? thanhVien.length}`);
    else ghiChu.push(`Đã duyệt ${xong}/${thanhVien.length}`);
  }
  return {
    key: `level:${b.index}`, nut: b.node, nhan: tenBuocRieng(b.title, thanhVien) || "Duyệt", chu,
    nguoi: boQua && !thanhVien.length ? null : nguoi,
    ten: boQua && !thanhVien.length ? "Không có người duyệt" : nguoi?.name ?? "",
    ghiChu: ghiChu.filter(Boolean),
    trangThai,
  };
}

/** Ô người lập, từng bước của vòng mới nhất, rồi nơi chứng từ đi tiếp khi ai cũng đồng ý. */
export function cacO(rounds: readonly VongTrenDuong[], bayGio: Date = new Date(), sauDuyet: readonly SauDuyet[] = [],
  loai = ""): CacO {
  const [vong, ...cuHon] = rounds;
  const gui = vong ? `Gửi ${lucChu(vong.submittedAt, bayGio)}` : "";
  const dau: ODuong = {
    key: "submitter", nut: null, nhan: "Người lập",
    chu: vong && vong.round > 1 ? `Lần ${vong.round}` : gui,
    nguoi: vong?.submitter ?? null, ten: vong?.submitter?.name ?? "",
    ghiChu: vong && vong.round > 1 && gui ? [gui] : [], trangThai: "xong",
  };
  const phong = [...new Set(sauDuyet.map((x) => x.unit?.title).filter((x): x is string => !!x))];
  return {
    dau,
    buoc: (vong?.levels ?? []).map((b) => oBuoc(vong!, cuHon, b, bayGio, chuQuyet(loai))),
    cuoi: phong.length
      ? {
          key: "after", nut: null, nhan: "Duyệt xong thì", chu: "", nguoi: null, ten: phong.join(" và "),
          ghiChu: [...new Set(sauDuyet.map((x) => x.title).filter((x): x is string => !!x))], trangThai: "sau",
        }
      : null,
  };
}

// --- Đầu ngăn chứng từ: chip trạng thái và câu "người khác đã quyết" ------------------------------

export interface Chip { chu: string; mau: "vang" | "la" | "do" | "slate" }

const tenNhieu = (ds: readonly string[]) =>
  ds.length > 2 ? `${ds[0]} và ${ds.length - 1} người nữa` : ds.join(" và ");

/** Chip cạnh số chứng từ. `viecToi` là việc người xem đang giữ; `vuaDuyet` là vừa bấm Duyệt, còn đang đếm. */
export function chipDuyet(vong: VongTrenDuong | undefined, viecToi: { kind: string } | null,
  vuaDuyet = false): Chip | null {
  if (!vong) return null;
  if (vong.status === "approved") return { chu: "Đã duyệt", mau: "la" };
  if (vong.status === "returned") return { chu: "Bị trả lại", mau: "do" };
  if (vong.status === "rejected") return { chu: "Bị từ chối", mau: "do" };
  if (vong.status !== "running") return { chu: "Đã rút lại", mau: "slate" };
  if (vuaDuyet) return { chu: "Bạn đã duyệt", mau: "la" };
  if (viecToi) return { chu: viecToi.kind === "consult" ? "Chờ bạn cho ý kiến" : "Chờ bạn duyệt", mau: "vang" };
  const giu = vong.levels.filter((b) => vong.active.includes(b.index))
    .flatMap((b) => b.tasks.filter((t) => t.status === "pending" && t.pass === b.pass && t.kind !== "consult"))
    .map((t) => t.assignee?.name).filter((x): x is string => !!x);
  const ten = [...new Set(giu)];
  return { chu: ten.length ? `Chờ ${tenNhieu(ten)} duyệt` : "Chờ duyệt", mau: "vang" };
}

/**
 * Việc mình đang giữ biến mất mà không phải do mình: câu nói ai đã làm gì. Rỗng khi chính mình quyết, hoặc đường
 * đi chưa đọc lại nên việc vẫn còn đang chờ.
 */
export function cauNguoiKhac(vong: VongTrenDuong | undefined, taskId: string): string {
  if (!vong) return "";
  const buoc = vong.levels.find((b) => b.tasks.some((t) => t.taskId === taskId));
  const toi = buoc?.tasks.find((t) => t.taskId === taskId);
  if (!buoc || !toi || ["pending", "approved", "rejected", "transferred"].includes(toi.status)) return "";
  if (vong.status === "withdrawn") return `${vong.submitter?.name ?? "Người gửi"} đã rút lại.`;
  const ho = moiNhat(buoc.tasks.filter((t) => daQuyet(t) && !t.auto && t.decidedAt));
  if (!ho) return "Việc này không còn ở bạn.";
  const lam = ho.status !== "rejected" ? "duyệt" : vong.status === "rejected" ? "từ chối" : "trả lại";
  return `${ho.assignee?.name ?? "Người khác"} đã ${lam} bước này.`;
}

// --- Phiếu nháp: "Gửi đi sẽ qua ai" ---------------------------------------------------------------

const TRA_VE: Record<string, string> = {
  submitter: "Trả lại thì về bạn", previous: "Trả lại thì về bước trước", step: "Trả lại thì về bước đã đặt",
  choose: "Trả về đâu do người duyệt chọn", end: "Từ chối thì kết thúc",
};

export type BuocXemTruoc = NonNullable<XemTruocDuong["approval"]>["steps"][number];

/** Người được hỏi ở một bước (người duyệt thay nếu có ủy quyền) và các dòng nói thêm. */
export function nguoiDuocHoi(b: BuocXemTruoc) {
  const ds = b.groups[0]?.members ?? [];
  const dau = ds[0];
  const thay = dau?.delegate;
  const them: string[] = [];
  if (thay) them.push(`Duyệt thay ${dau!.name ?? ""}`.trim());
  if (ds.length > 1) them.push(b.groups[0]!.mode === "one" ? `Hoặc ${ds.length - 1} người khác` : `Cùng ${ds.length - 1} người nữa`);
  const nguoi = thay ?? dau ?? null;
  return { nguoi, ten: nguoi?.name ?? "Chưa có người duyệt", them, thay: !!thay };
}

/** Các ô của sơ đồ cho phiếu chưa gửi: người lập là mình, bước đầu tiên tô đậm. */
export function cacOXemTruoc(xt: XemTruocDuong): CacO {
  const buoc = xt.approval?.steps ?? [];
  const dauTien = buoc.find((b) => b.status !== "skipped");
  return {
    dau: {
      key: "submitter", nut: null, nhan: "Người lập", chu: "", nguoi: xt.submitter,
      ten: xt.submitter.name ?? "", ghiChu: ["Bạn gửi"], trangThai: "xong",
    },
    buoc: buoc.map((b) => {
      const boQua = b.status === "skipped";
      const hoi = nguoiDuocHoi(b);
      return {
        key: `level:${b.index}`, nut: b.node, nhan: tenBuocRieng(b.title, b.groups[0]?.members ?? []) || "Duyệt",
        chu: boQua ? "Bỏ qua" : b === dauTien ? "Đầu tiên" : "",
        nguoi: hoi.nguoi,
        ten: boQua && !hoi.nguoi ? "Không có người duyệt" : hoi.ten,
        ghiChu: boQua ? [] : [
          ...hoi.them,
          ...(b.dueAfterHours ? [`Hạn duyệt ${b.dueAfterHours} giờ`] : []),
          ...(TRA_VE[b.returnTo] ? [TRA_VE[b.returnTo]!] : []),
        ],
        trangThai: b.status === "error" ? "tra" : b === dauTien ? "dang" : "sau",
      };
    }),
    cuoi: null,
  };
}

/** Chữ của nút gửi và lời báo sau khi gửi, theo đường chứng từ sẽ đi thật. */
export function chuNutGui(xt: XemTruocDuong | null | undefined): { nhan: string; daGui: string } {
  if (!xt) return { nhan: "Gửi duyệt", daGui: "Đã gửi duyệt." };
  const dau = xt.approval?.steps.find((b) => b.status !== "skipped");
  if (!dau && !xt.blocked) return { nhan: "Xác nhận", daGui: "Đã xác nhận." };
  const ten = dau ? nguoiDuocHoi(dau).nguoi?.name : null;
  return ten ? { nhan: `Gửi ${ten} duyệt`, daGui: `Đã gửi ${ten} duyệt.` } : { nhan: "Gửi duyệt", daGui: "Đã gửi duyệt." };
}

/** Nút của hộp khai hộ: còn bước duyệt thì là gửi duyệt, không còn bước nào mới xong ngay. Chưa hỏi được
 *  đường (chưa chọn người) thì không hứa gì. */
export function chuNutKhaiHo(xt: XemTruocDuong | null | undefined): string {
  if (!xt) return "Tạo phiếu";
  return xt.blocked || xt.approval?.steps.some((b) => b.status !== "skipped") ? "Gửi duyệt" : "Tạo & duyệt luôn";
}

// --- Điều kiện nói bằng lời ------------------------------------------------------------------------

const so = (n: number) => n.toLocaleString("vi-VN", { maximumFractionDigits: 6 });
export const tienChu = (n: number) => `${n.toLocaleString("vi-VN", { maximumFractionDigits: 0 })} đ`;

const ngayDu = (v: unknown) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v ?? ""));
  return m ? `${m[3]}/${m[2]}/${m[1]}` : String(v ?? "");
};

const laDanhBa = (t: TruongLoai | undefined) => Boolean(t?.ref) || t?.kind === "danh_muc";

/** Một giá trị đọc được; rỗng khi chỉ có mã mà không ai cho tên. */
function giaTriChu(t: TruongLoai | undefined, v: unknown, ten: Readonly<Record<string, string>>, gon: boolean): string {
  if (v === undefined || v === null || v === "") return "";
  const chu = String(v);
  const daDat = (t && ten[`${t.name}:${chu}`]) ?? (laDanhBa(t) || !t ? ten[chu] : undefined);
  if (daDat) return daDat;
  const chon = t?.options?.find((o) => o.value === chu);
  if (chon) return chon.title;
  if (laDanhBa(t)) return "";
  if (typeof v === "boolean" || t?.kind === "boolean") return chu === "true" ? "Có" : "Không";
  if (t?.kind === "date" || t?.kind === "datetime") return ngayDu(v);
  const n = Number(v);
  if (!Number.isFinite(n)) return chu;
  if (!t?.money) return so(n);
  if (!gon) return tienChu(n);
  return n >= 1e6 && n % 1e5 === 0 ? `${so(n / 1e6)} triệu` : so(n);
}

const PHEP: Record<string, string> = { eq: "", ne: "khác ", gt: "trên ", gte: "từ ", lt: "dưới ", lte: "đến " };
const PHU_DINH: Partial<Record<FlowCondition["op"], FlowCondition["op"]>> = {
  gte: "lt", lt: "gte", gt: "lte", lte: "gt", eq: "ne", ne: "eq",
};
const hoaDau = (s: string) => s.charAt(0).toLocaleUpperCase("vi") + s.slice(1);

function dieuKienChu(c: FlowCondition, truong: readonly TruongLoai[], ten: Readonly<Record<string, string>>): string {
  const t = truong.find((x) => x.name === c.field);
  const ds = Array.isArray(c.value) ? c.value : [c.value];
  const noi = ds.map((v) => giaTriChu(t, v, ten, true));
  const op = c.op === "in" || c.op === "within" ? "eq" : c.op;
  if (c.value === undefined || noi.some((x) => !x) || !(op in PHEP)) return "";
  const cau = `${PHEP[op]}${noi.join(op === "ne" ? " và " : " hoặc ")}`;
  // Tiền và tên phòng tự nói được; còn lại phải nói đang so ô nào.
  if (t?.money || t?.ref === "unit" || !t) return hoaDau(cau);
  return `${t.title} ${cau}`;
}

/** Tên nhánh đã nói đủ điều kiện: "Đến 5 ngày" đã gồm "Số ngày đến 5". */
function daNoi(tenNhanh: string, cau: string, tieuDeTruong: string): boolean {
  const gon = (s: string) => ` ${s.toLocaleLowerCase("vi").replace(/\s+/g, " ").trim()} `;
  const cot = cau.startsWith(`${tieuDeTruong} `) ? cau.slice(tieuDeTruong.length) : cau;
  return gon(tenNhanh).includes(gon(cot));
}

/** Số của trường này người xem không được thấy: máy chủ gửi về mốc rỗng. */
const biChe = (n: ConditionNode) => n.rule.kind === "ranges" && !n.rule.bounds.length;

export function tenNhanhDi(n: ConditionNode, key: string, truong: readonly TruongLoai[],
  ten: Readonly<Record<string, string>>): string {
  const i = n.branches.findIndex((b) => b.key === key);
  const b = n.branches[i];
  if (!b || biChe(n)) return "";
  let cau = "";
  if (n.rule.kind === "ranges") {
    const field = n.rule.field;
    const t = truong.find((x) => x.name === field);
    const moc = n.rule.bounds.map((v) => giaTriChu(t, v, ten, true));
    cau = i === 0 ? `Dưới ${moc[0]}`
      : i >= moc.length ? `Từ ${moc[i - 1]}` : `Từ ${moc[i - 1]} đến dưới ${moc[i]}`;
  } else if (b.when?.length) {
    const noi = b.when.map((c) => dieuKienChu(c, truong, ten));
    cau = noi.every(Boolean) ? noi.join(" và ") : "";
  } else {
    // "Còn lại" của đúng một phép so thì nói phép so ngược.
    const khac = n.branches.filter((x) => x !== b);
    const test = khac.length === 1 && khac[0]!.when?.length === 1 ? khac[0]!.when[0]! : undefined;
    const op = test && PHU_DINH[test.op];
    if (test && truong.find((x) => x.name === test.field)?.ref === "unit") cau = "Phòng khác";
    else if (test && op) cau = dieuKienChu({ ...test, op }, truong, ten);
  }
  if (b.label) {
    // Chỉ so khi một điều kiện: nhiều điều kiện thì tên nhánh khó gồm hết.
    const phep = b.when?.length === 1 ? b.when[0] : undefined;
    const truongPhep = truong.find((x) => x.name === (phep?.field ?? (n.rule.kind === "rules"
      ? n.branches.find((x) => x !== b)?.when?.[0]?.field : n.rule.field)));
    if (!cau || daNoi(b.label, cau, truongPhep?.title ?? "")) return b.label;
    return cau.startsWith(b.label) ? cau : `${b.label}: ${cau}`;
  }
  return cau || (i === n.branches.length - 1 ? "Còn lại" : `Nhánh ${i + 1}`);
}

function truongCuaO(n: ConditionNode): string | undefined {
  if (n.rule.kind === "ranges") return n.rule.field;
  const ds = new Set(n.branches.flatMap((b) => (b.when ?? []).map((c) => c.field)));
  return ds.size === 1 ? [...ds][0] : undefined;
}

// --- Cột của sơ đồ ngang --------------------------------------------------------------------------

/** "Giám đốc duyệt" đứng trong câu "… duyệt" thì bỏ chữ duyệt của nó. */
const boChuDuyet = (s: string) => s.replace(/\s+duyệt$/iu, "");

/**
 * Các cột từ người lập tới nơi đi tiếp: đi theo sơ đồ, chỗ rẽ nói đã xét gì và nhánh nào không đi, các bước song
 * song đứng chung một cột. Không có sơ đồ thì xếp các bước theo thứ tự.
 */
export function cacCot(soDo: SoDoChungTu | null | undefined, duong: DuongDaDi | null | undefined, o: CacO,
  truong: readonly TruongLoai[]): Cot[] {
  const nut = new Map<string, FlowNode>((soDo?.nodes ?? []).map((n) => [n.id, n]));
  const ten = soDo?.names ?? {};
  const theoNut = new Map(o.buoc.map((x) => [x.nut, x]));
  const cot: Cot[] = [{ kieu: "o", key: o.dau.key, o: [o.dau] }];
  let nhanVao: string | undefined;
  const them = (c: Cot) => {
    cot.push(nhanVao ? { ...c, nhanVao } : c);
    nhanVao = undefined;
  };

  /** Mọi bước từ một nút tới điểm gộp, kể cả trong các chỗ rẽ bên trong. */
  const cacBuocTu = (tu: string, dung: string | undefined): FlowNode[] => {
    const ra: FlowNode[] = [];
    let hien: string | undefined = tu;
    for (let i = 0; i < 100 && hien && hien !== dung; i += 1) {
      const n = nut.get(hien);
      if (!n || n.kind === "end") break;
      if (n.kind === "step") ra.push(n);
      if (n.kind === "condition" || n.kind === "parallel") {
        for (const b of n.branches) ra.push(...cacBuocTu(b.next, n.join));
        const gop = nut.get(n.join);
        hien = gop?.kind === "join" ? gop.next : undefined;
      } else hien = n.next;
    }
    return ra;
  };
  const tenBuocTu = (tu: string, dung: string) =>
    cacBuocTu(tu, dung).map((n) => (n.kind === "step" ? boChuDuyet(n.title) : ""));
  const sauGop = (join: string) => {
    const n = nut.get(join);
    return n?.kind === "join" ? n.next : undefined;
  };

  const di = (tu: string | undefined, dung: string | undefined) => {
    let hien = tu;
    for (let i = 0; i < 100 && hien && hien !== dung; i += 1) {
      const n = nut.get(hien);
      if (!n || n.kind === "end") return;
      if (n.kind === "step") {
        const x = theoNut.get(n.id);
        if (x) them({ kieu: "o", key: x.key, o: [x] });
        hien = n.next;
      } else if (n.kind === "condition") {
        const chon = n.branches.find((b) => b.key === duong?.choices[n.id]);
        if (chon) {
          const field = truongCuaO(n);
          const t = truong.find((x) => x.name === field);
          const daDi = tenBuocTu(chon.next, n.join);
          const tenChon = tenNhanhDi(n, chon.key, truong, ten);
          const thay = biChe(n) ? "Bạn không được xem số này"
            : giaTriChu(t, field ? duong?.values[field] : undefined, ten, false);
          them({
            kieu: "re", key: n.id,
            tieuDe: t ? `Xét ${haChuDau(t.title)}` : "Theo điều kiện",
            giaTri: thay || tenChon,
            nhanh: tenChon,
            khongDi: n.branches.filter((b) => b !== chon && b.active).map((b) => {
              const oDo = tenBuocTu(b.next, n.join);
              return {
                key: `${n.id}:${b.key}`,
                vi: tenNhanhDi(n, b.key, truong, ten),
                lamGi: oDo.length ? `Qua bước ${oDo.join(" và ")}`
                  : daDi.length ? `Không qua bước ${daDi.join(" và ")}` : "Không cần duyệt thêm",
              };
            }),
          });
          // Không đọc được giá trị thì tên nhánh đã đứng trong ô, không ghi lại trên mũi tên.
          nhanVao = thay ? tenChon || undefined : undefined;
          di(chon.next, n.join);
        }
        hien = sauGop(n.join);
      } else if (n.kind === "parallel") {
        const ds = n.branches.flatMap((b) => cacBuocTu(b.next, n.join))
          .map((x) => theoNut.get(x.id)).filter((x): x is ODuong => !!x);
        if (ds.length) them({ kieu: "o", key: n.id, o: ds });
        hien = sauGop(n.join);
      } else hien = n.next;
    }
  };

  // Đường không có bước nào vẫn đi theo sơ đồ: chỗ rẽ còn phải nói đã xét gì.
  if (nut.has("start") && (!o.buoc.length || o.buoc.some((x) => x.nut && nut.has(x.nut)))) di("start", undefined);
  else for (const x of o.buoc) them({ kieu: "o", key: x.key, o: [x] });
  if (o.cuoi) them({ kieu: "o", key: o.cuoi.key, o: [o.cuoi] });
  // Chỗ rẽ đứng cuối mà nhánh đi không còn bước nào: phải có ô kế, không thì mũi tên chỉ vào khoảng trống.
  else if (cot.at(-1)?.kieu === "re") them({ kieu: "o", key: "het", o: [{
    key: "het", nut: null, nhan: "Duyệt xong thì", chu: "", nguoi: null, ten: "Không cần duyệt thêm",
    ghiChu: [], trangThai: "sau",
  }] });
  return cot;
}

// --- Bảng Lúc, Ai, Làm gì, Nội dung, Lần gửi ------------------------------------------------------

/** Mọi lần gửi và mọi quyết định của mọi vòng, mới nhất trước. */
export function suKien(rounds: readonly VongTrenDuong[], loai = ""): SuKien[] {
  const quyetChu = chuQuyet(loai);
  const ra: (SuKien & { thu: number })[] = [];
  let thu = 0;
  const them = (e: SuKien) => ra.push({ ...e, thu: (thu += 1) });
  for (const v of [...rounds].reverse()) {
    them({
      key: `send:${v.runId}`, luc: v.submittedAt, ai: v.submitter, viec: v.round > 1 ? "Gửi lại" : "Gửi duyệt",
      noiDung: v.message, lan: v.round,
    });
    for (const b of v.levels) {
      // Bước đặt "từ chối thì kết thúc": một người từ chối lúc người khác còn quyết được vẫn là "Từ chối".
      const tuChoiLaHet = v.graph?.nodes.some((n) => n.id === b.node && n.kind === "step" && n.returnTo === "end");
      for (const t of b.tasks) {
        if (!t.decidedAt || !daQuyet(t)) continue;
        const quaHan = t.auto === "overdue";
        const tra = t.status === "rejected";
        const noi = [
          t.delegatedFrom ? `Duyệt thay ${t.delegatedFrom.name ?? ""}` : "",
          t.comment ?? (t.auto ? LY_DO_TU_QUA[t.auto] ?? "" : ""),
        ].filter(Boolean).join(". ");
        them({
          key: t.taskId, luc: t.decidedAt, ai: quaHan ? null : t.assignee,
          viec: tra ? (quaHan ? "Tự trả lại"
            : v.status === "rejected" || tuChoiLaHet ? (quyetChu.tuChoi ?? "Từ chối") as SuKien["viec"] : "Trả lại")
            : t.auto ? "Tự duyệt" : quyetChu.duyet as SuKien["viec"],
          noiDung: noi || null, lan: v.round,
        });
      }
    }
    if (v.status === "withdrawn" && v.endedAt)
      them({ key: `withdraw:${v.runId}`, luc: v.endedAt, ai: v.submitter, viec: "Rút lại", noiDung: null, lan: v.round });
  }
  // Cùng một giây thì việc ghi sau đứng trên.
  return ra.sort((a, b) => b.luc.localeCompare(a.luc) || b.thu - a.thu).map(({ thu: _thu, ...e }) => e);
}

// --- Phần người gửi đã sửa sau vòng bị trả --------------------------------------------------------

export function tenDaSua(doi: PhanDaSua | null | undefined, truong: readonly TruongLoai[],
  truongDong: readonly TruongLoai[] = []): string[] {
  if (!doi) return [];
  // Trường không có nhãn (máy chủ không khai hay đã che) thì không kể, không đưa mã ra màn.
  const noi = (ds: PhanDaSua["fields"], cua: readonly TruongLoai[]) => ds.flatMap((d) => {
    const t = cua.find((x) => x.name === d.field);
    if (!t) return [];
    const tu = giaTriChu(t, d.from, {}, false), den = giaTriChu(t, d.to, {}, false);
    // Trỏ tới danh mục thì chỉ nói đã đổi.
    return [laDanhBa(t) ? t.title : `${t.title} ${tu || "để trống"} → ${den || "để trống"}`];
  });
  const CAU = { added: "Thêm dòng", removed: "Bỏ dòng", changed: "Sửa dòng" } as const;
  return [...noi(doi.fields, truong), ...doi.lines.map((l) => {
    const chiTiet = l.kind === "changed" ? noi(l.fields, truongDong) : [];
    return `${CAU[l.kind]} ${l.position}${chiTiet.length ? `: ${chiTiet.join(" và ")}` : ""}`;
  })];
}

/**
 * Chữ cho một việc đã từ chối ("rejected"): trả về cuối là chứng từ bị từ chối; quay về người lập hay bước
 * trước là trả lại; đơn xin hủy thì đơn gốc được giữ nguyên. `returnTo` là đích trả của bước.
 */
export function chuDaTuChoi(loai: string, returnTo: string | undefined): string {
  if (loai.startsWith("huy_")) return "Đã giữ nguyên đơn";
  return returnTo === "end" ? "Đã từ chối" : "Đã trả lại";
}

/** Chữ trên nút quyết, ô sơ đồ và lịch sử theo loại đơn: xin hủy thì "Duyệt / Từ chối" đọc ngược nghĩa. */
export function chuQuyet(loai: string): { duyet: string; tuChoi: string | null } {
  return loai.startsWith("huy_")
    ? { duyet: "Đồng ý hủy", tuChoi: "Giữ nguyên đơn" }
    : { duyet: "Duyệt", tuChoi: null };
}

/** Bề rộng nhỏ nhất của một cột thẻ và của mũi tên nối khi vẽ ngang (khớp `duong-di.css`). */
export const RONG_THE = 144;
export const RONG_NOI = 24;

/** Khung đủ chỗ cho mọi cột thì vẽ ngang, không thì xếp dọc. Đo theo bề rộng thật của khung. */
export function veNgang(rong: number, soCot: number): boolean {
  return soCot > 0 && rong >= 360 && rong >= soCot * RONG_THE + (soCot - 1) * RONG_NOI;
}
