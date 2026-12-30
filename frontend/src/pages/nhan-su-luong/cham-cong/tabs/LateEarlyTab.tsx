// Tab Đi muộn / về sớm / nghỉ nửa buổi (tách từ pages/ChamCongPage.tsx).
import { NutChoDuyet } from "../../don/NutChoDuyet";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  api,
  type LateEarlyRequest,
  type LateEarlyRoster,
  type LeaveQuota,
  type LeaveType,
  type MyShift,
} from "../../../../api/client";
import {
  Clock,
  AlertTriangle,
  Coffee,
  Plus,
  LogIn,
  LogOut,
} from "lucide-react";
import { statusText } from "../components/badges";
import { fmtDateTime, isoToday, elErr } from "../shared/helpers";
import { useDonMo } from "../../don/donMo";
import { hoiRutLai, useHoiTruoc } from "../../don/hoiHuy";
import { DaiGuiDuyet, useXemTruoc } from "../../../../components/duyet/DaiGuiDuyet";
import { chuNutKhaiHo } from "../../../../components/duyet/duongDi";
import { NganDonDiMuon } from "../../don/NganDonDiMuon";
import { ChonGio, ChonNgay } from "../../../../components/ChonNgay";
import { EmptyState } from "../../../../components/EmptyState";
import { PhanTrangDayDu } from "../../../../components/PhanTrangDayDu";
import { Button } from "../../../../components/Button";
import { RowActionButton } from "../../../../components/RowActionButton";
import { ChipTT, ChonCot, CuonLuoi, LocNhanhTrangThai, rongLuoi, useCauHinhLuoi, type CauHinhLuoi, type CotLuoi, type MauTT } from "../../../../components/LuoiDs";
import "../../don/don.css";
import { fmtDateISO, fmtNgayVN } from "../../../../utils/format";
import { ThanhLoc } from "../../../thanh-loc/ThanhLoc";
import { thamSoKy } from "../../../thanh-loc/ky-danh-sach";
import { dkTabDon, mucLocNhanh, tabTrangThai, useLocTab } from "../../dieu-kien-don";
import {
  LOC_DM_TRONG,
  MAN_CHAM_CONG,
  MOC_DM,
  locDiMuonLenUrl,
  locDiMuonTuUrl,
  thamSoLocDiMuon,
  useDieuKienDiMuon,
  type LocDiMuon,
} from "../dieu-kien-cham-cong";
import { cauSauGuiPhieu } from "./cauSauGuiPhieu";

// --- Tab: Đi muộn / về sớm / nghỉ nửa buổi (module `di_muon`) ----------------
// Phiếu CHẤM CÔNG ngoại lệ — KHÔNG phải đơn nghỉ phép. 1 phiếu/ngày, khai khoảng VẮNG MẶT,
// tổ trưởng duyệt. NV tự xin; tổ trưởng khai hộ thì duyệt luôn.
// Nghỉ nửa buổi có thể tick "Trừ vào phép năm": tick → tiêu ngày phép (tròn lên 0,5) và phần
// vắng VẪN được trả lương; không tick → quỹ phép nguyên, MẤT CÔNG phần vắng nhưng KHÔNG bị phạt.
//
// Backend KHÔNG lưu "kiểu" (đi muộn / về sớm / nửa buổi) — FE suy ra từ KHUNG CA để hiển thị.
// Không biết ca ⇒ chỉ hiện chip trung tính, ẨN mini-bar: nhãn đoán sai tệ hơn không nhãn.

type ElKind = "late" | "early" | "half" | "mid";
type ElFormKind = "late" | "early" | "half";
/** Một dòng thợ trong roster của module `di_muon` (backend đã lọc scope + bỏ NV đã nghỉ). */
type ElRosterEmp = LateEarlyRoster["employees"][number];

/** Khung ca đã quy về PHÚT trên trục ngày công (ca qua đêm: `endMin` đã cộng 1440). */
interface ElShift {
  name: string;
  startMin: number;
  endMin: number;
  overnight: boolean;
}

const EL_TOLERANCE = 10; // dung sai mép ca (phút) khi suy ra kiểu vắng
const EL_FALLBACK_WINDOW = 480; // ca 8h — mẫu số dự phòng khi chưa gán ca (khớp backend)

const EL_KIND_META: Record<
  ElKind,
  { label: string; Icon: typeof Clock; cls: string }
> = {
  late: { label: "Đi muộn", Icon: LogIn, cls: "el-kind--late" },
  early: { label: "Về sớm", Icon: LogOut, cls: "el-kind--early" },
  half: { label: "Nghỉ nửa buổi", Icon: Coffee, cls: "el-kind--half" },
  mid: { label: "Vắng giữa ca", Icon: Clock, cls: "el-kind--mid" },
};

const EL_FORM_KINDS: {
  value: ElFormKind;
  label: string;
  Icon: typeof Clock;
}[] = [
  { value: "late", label: "Đi muộn", Icon: LogIn },
  { value: "early", label: "Về sớm", Icon: LogOut },
  { value: "half", label: "Nghỉ nửa buổi", Icon: Coffee },
];

const EL_WEEKDAYS = [
  "Chủ nhật",
  "Thứ 2",
  "Thứ 3",
  "Thứ 4",
  "Thứ 5",
  "Thứ 6",
  "Thứ 7",
];



function elHhmmToMin(v: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(v.trim());
  if (!m) return null;
  const h = Number(m[1]);
  const mi = Number(m[2]);
  if (h > 23 || mi > 59) return null;
  return h * 60 + mi;
}

/** Phút trên trục ngày công → "HH:MM" (lấy phần trong ngày; ca đêm vẫn ra giờ đồng hồ đúng). */
function elMinToHhmm(m: number): string {
  const rem = ((m % 1440) + 1440) % 1440;
  return `${String(Math.floor(rem / 60)).padStart(2, "0")}:${String(rem % 60).padStart(2, "0")}`;
}

/** Ca ở dạng "HH:MM" (nguồn `myStatus().shift` — self-service, ai cũng gọi được). */
function elMakeShift(
  s:
    | {
        name: string;
        start_time: string;
        end_time: string;
        is_overnight: boolean;
      }
    | null
    | undefined,
): ElShift | null {
  if (!s) return null;
  const st = elHhmmToMin(s.start_time);
  const en = elHhmmToMin(s.end_time);
  if (st == null || en == null) return null;
  return elShiftFrom(s.name, st, en, s.is_overnight);
}

/** Ca ở dạng PHÚT (nguồn `lateEarly.roster()` — gác bằng `di_muon:approve`). */
function elShiftFromMinutes(s: {
  name: string;
  start_minute: number;
  end_minute: number;
  is_overnight: boolean;
}): ElShift | null {
  return elShiftFrom(s.name, s.start_minute, s.end_minute, s.is_overnight);
}

function elShiftFrom(
  name: string,
  st: number,
  en: number,
  overnight: boolean,
): ElShift | null {
  const endMin = en + (overnight || en <= st ? 1440 : 0);
  if (endMin <= st) return null;
  return { name, startMin: st, endMin, overnight: endMin > 1440 };
}

/** Ca qua đêm: giờ ĐỒNG HỒ rơi vào phần "sang hôm sau" → đẩy +1440 cho cùng trục với khung ca. */
function elOnAxis(minute: number, sh: ElShift | null): number {
  if (!sh || !sh.overnight) return minute;
  return minute < sh.startMin ? minute + 1440 : minute;
}

/** Suy ra kiểu vắng theo khung ca (dung sai 10'). Không biết ca ⇒ null (chip trung tính). */
function elKindOf(
  fromMinute: number,
  toMinute: number,
  sh: ElShift | null,
): ElKind | null {
  if (!sh) return null;
  const from = elOnAxis(fromMinute, sh);
  const to = elOnAxis(toMinute, sh);
  const span = sh.endMin - sh.startMin;
  const minutes = to - from;
  if (span <= 0 || minutes <= 0) return null;
  const half = span / 2;
  if (from <= sh.startMin + EL_TOLERANCE && minutes < half) return "late";
  if (to >= sh.endMin - EL_TOLERANCE && minutes < half) return "early";
  if (minutes >= half) return "half";
  return "mid";
}

/** "1 giờ 30 phút" — dòng phụ + hint (đọc thành tiếng được). */
function elDurLong(m: number): string {
  const h = Math.floor(m / 60);
  const mi = m % 60;
  if (h && mi) return `${h} giờ ${mi} phút`;
  if (h) return `${h} giờ`;
  return `${mi} phút`;
}

/** 0.5 → "0,5" (dấu phẩy thập phân kiểu Việt). */
function elNum(n: number): string {
  return n.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
}

/** Quy phút vắng ra ngày phép — LÀM TRÒN LÊN 0,5, trần 1,0 (đúng công thức backend). */
function elLeaveCong(minutes: number, windowMin: number): number {
  if (minutes <= 0 || windowMin <= 0) return 0;
  return Math.min(1, Math.ceil((minutes / windowMin) * 2) / 2);
}

function elWeekday(ymd: string): string {
  const [y, m, d] = ymd.split("-").map(Number);
  if (!y || !m || !d) return "";
  return EL_WEEKDAYS[new Date(y, m - 1, d).getDay()] ?? "";
}

/** "2026-07-27" → "27/07" (dòng chính ô Ngày công). */
function elDayMonth(ymd: string): string {
  const [, m, d] = ymd.split("-");
  return d && m ? `${d}/${m}` : ymd;
}

const EL_TT: Record<string, [string, MauTT]> = {
  pending: ["Chờ duyệt", "vang"], approved: ["Đã duyệt", "la"],
  rejected: ["Từ chối", "do"], cancelled: ["Đã hủy", "xam"],
};

function cotDiMuon(showEmployee: boolean, coNut = false): (CotLuoi & { w?: number })[] {
  return [
    ...(showEmployee ? [{ key: "nv", label: "Nhân viên", coDinh: true, w: 148 }] : []),
    { key: "ngay", label: "Ngày công", w: 116 },
    { key: "kieu", label: "Kiểu vắng", w: 120 },
    { key: "vang", label: "Vắng mặt", w: 132 },
    { key: "phut", label: "Thời lượng", w: 132 },
    { key: "phep", label: "Phép năm", w: 100 },
    { key: "tt", label: "Trạng thái", w: 112 },
    { key: "duyet", label: "Người duyệt", w: 114 },
    { key: "ly_do", label: "Lý do" },
    { key: "tao", label: "Ngày tạo", w: 116 },
    ...(coNut ? [{ key: "nut", label: "Thao tác", coDinh: true, w: 96 }] : []),
  ];
}

/** Bảng phiếu dùng chung cho cả 2 tab con — cùng khuôn lưới với bảng đơn nghỉ. */
function ElTable({
  rows,
  shiftFor,
  showEmployee,
  onRowClick,
  actions,
  chan,
  luoi,
}: {
  rows: LateEarlyRequest[];
  luoi?: CauHinhLuoi;
  /** Chân phân trang, nằm trong cùng khung với bảng. */
  chan?: ReactNode;
  shiftFor: (r: LateEarlyRequest) => ElShift | null;
  showEmployee: boolean;
  onRowClick: (r: LateEarlyRequest) => void;
  actions?: (r: LateEarlyRequest) => ReactNode;
}) {
  const goc = cotDiMuon(showEmployee, !!actions);
  const cot = luoi ? luoi.rongHien(luoi.xep(goc).filter((c) => !luoi.an.has(c.key))) : goc;
  const o = (key: string, r: LateEarlyRequest) => {
    const kind = elKindOf(r.from_minute, r.to_minute, shiftFor(r));
    const [nhan, mau] = EL_TT[r.status] ?? [r.status, "xam" as MauTT];
    switch (key) {
      case "nv":
        return <td key={key} title={r.employee_name ?? undefined}>{r.employee_name ?? `NV#${r.employee_id}`}</td>;
      case "ngay":
        return <td key={key} title={elWeekday(r.work_date)}>{fmtDateISO(r.work_date)}</td>;
      case "kieu":
        return <td key={key}>{kind ? EL_KIND_META[kind].label : "Vắng"}</td>;
      case "vang":
        return <td key={key}>{elMinToHhmm(r.from_minute)} – {elMinToHhmm(r.to_minute)}</td>;
      case "phut":
        return <td key={key}>{elDurLong(r.minutes)}</td>;
      case "phep":
        return (
          <td key={key} title={r.leave_type_id != null ? r.leave_type_name ?? "Trừ vào phép năm"
            : "Không đụng quỹ phép, mất công phần vắng nhưng không bị phạt."}>
            {r.leave_type_id != null ? `−${elNum(r.leave_cong)} ngày` : "Không lương"}
          </td>
        );
      case "tt":
        return <td key={key} className="dm-g__tt"><ChipTT mau={mau}>{nhan}</ChipTT></td>;
      case "duyet":
        return (
          <td key={key} title={r.decided_at ? `${r.status === "rejected" ? "Từ chối" : "Duyệt"} lúc ${fmtDateTime(r.decided_at)}` : undefined}>
            {r.decided_by_name ?? <span className="lds-mu3">—</span>}
          </td>
        );
      case "ly_do":
        return (
          <td key={key} title={[r.reason, r.decision_note && `Ghi chú duyệt: ${r.decision_note}`].filter(Boolean).join("\n") || undefined}>
            {r.reason || <span className="lds-mu3">—</span>}
            {r.decision_note && <span className="dm-g__ghi-chu">{r.decision_note}</span>}
          </td>
        );
      case "tao":
        return <td key={key} className="lds-mu" title={fmtDateTime(r.created_at)}>{fmtNgayVN(r.created_at)}</td>;
      default:
        return (
          <td key={key} className="lds-nut" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
            <div className="dm-g__nut">{actions?.(r)}</div>
          </td>
        );
    }
  };
  return (
    <div className="lds-sheet">
      <CuonLuoi ghim={luoi?.soGhim(cot)}>
        <table className="lds-g dm-g" style={{ minWidth: rongLuoi(cot, 100) }}>
          <colgroup>
            {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
          </colgroup>
          <thead>
            <tr>
              {cot.map((c) => (
                <th key={c.key} aria-label={c.key === "nut" ? "Thao tác" : undefined}>{c.key === "nut" ? null : c.label}{luoi?.keo(c.key)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="lds-dong" tabIndex={0} onClick={() => onRowClick(r)}
                onKeyDown={(e) => {
                  if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) {
                    e.preventDefault();
                    onRowClick(r);
                  }
                }}>
                {cot.map((c) => o(c.key, r))}
              </tr>
            ))}
          </tbody>
        </table>
      </CuonLuoi>
      {chan}
    </div>
  );
}

/** Form tạo / sửa phiếu. `forEmployee` = tổ trưởng khai hộ (tạo & duyệt luôn). */
function ElFormModal({
  token,
  forEmployee,
  editing,
  myShift,
  shiftById,
  roster,
  mine,
  onClose,
  onSaved,
  onOpenExisting,
}: {
  token: string;
  forEmployee: boolean;
  editing?: LateEarlyRequest | null;
  /** Ca của CHÍNH TÔI (nguồn `myStatus` — self-service, ai cũng gọi được). */
  myShift: ElShift | null;
  shiftById: Map<number, ElShift>;
  roster: ElRosterEmp[];
  /** Danh sách phiếu của tôi — dò trùng ngày TRƯỚC khi bấm Gửi. */
  mine: LateEarlyRequest[];
  onClose: () => void;
  onSaved: (msg: string) => void;
  onOpenExisting: (r: LateEarlyRequest) => void;
}) {
  const [employeeId, setEmployeeId] = useState<number | null>(null);
  const [empQuery, setEmpQuery] = useState("");
  const [workDate, setWorkDate] = useState(editing?.work_date ?? isoToday());
  const [from, setFrom] = useState(
    editing ? elMinToHhmm(editing.from_minute) : "",
  );
  const [to, setTo] = useState(editing ? elMinToHhmm(editing.to_minute) : "");
  const [kind, setKind] = useState<ElFormKind | null>(null);
  const [deduct, setDeduct] = useState(
    editing ? editing.leave_type_id != null : false,
  );
  const [leaveTypeId, setLeaveTypeId] = useState<number | null>(
    editing?.leave_type_id ?? null,
  );
  const [reason, setReason] = useState(editing?.reason ?? "");
  const [types, setTypes] = useState<LeaveType[]>([]);
  const [quotas, setQuotas] = useState<LeaveQuota[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Loại nghỉ có hạn mức năm (backend nhận `leave_type_id`, không nhận boolean) + số dư phép
  // của CHÍNH TÔI. Cả 2 endpoint đều là self-service của module `nghi_phep`.
  useEffect(() => {
    api.leaves
      .types(token)
      .then((r) => {
        const list = r.items.filter((t) => t.is_active && t.annual_quota > 0);
        setTypes(list);
        setLeaveTypeId((cur) => cur ?? (list.length ? list[0].id : null));
      })
      .catch(() => setTypes([]));
    if (!forEmployee) {
      api.leaves
        .me(token)
        .then((r) => setQuotas(r.quotas ?? []))
        .catch(() => setQuotas([]));
    }
  }, [token, forEmployee]);

  const pickedEmp =
    employeeId != null
      ? (roster.find((e) => e.id === employeeId) ?? null)
      : null;
  const activeShift = forEmployee
    ? pickedEmp?.default_shift_id != null
      ? (shiftById.get(pickedEmp.default_shift_id) ?? null)
      : null
    : myShift;

  // SỬA phiếu: suy lại kiểu từ khung ca (ca nạp async) để nút segmented sáng đúng ô. Chỉ chạy
  // MỘT LẦN — sau đó người dùng bấm gì là quyền của họ, đừng ghi đè lựa chọn đang gõ dở.
  const kindInferred = useRef(false);
  useEffect(() => {
    if (!editing || kindInferred.current || !activeShift) return;
    const k = elKindOf(editing.from_minute, editing.to_minute, activeShift);
    if (k === null) return;
    kindInferred.current = true;
    if (k !== "mid") setKind(k);
  }, [editing, activeShift]);

  // Checkbox trừ phép CHỈ mở cho nghỉ nửa buổi (đi muộn 20' mà tick trừ sẽ tròn thành 0,5 ngày
  // → lỗ hổng quỹ phép). Ngoại lệ: đang SỬA phiếu vốn có trừ phép mà chưa suy được kiểu ⇒ vẫn
  // phơi ra, nếu không lưu lại sẽ ÂM THẦM mất phần trừ phép cũ.
  const canDeduct =
    kind === "half" || (kind === null && editing?.leave_type_id != null);

  // Chọn kiểu vắng → TỰ ĐIỀN GIỜ theo mép ca: vừa ít thao tác, vừa khoá giờ đúng mép nên
  // chip suy ra kiểu đúng y như người dùng vừa chọn.
  function pickKind(k: ElFormKind) {
    setKind(k);
    if (k !== "half") setDeduct(false);
    const sh = activeShift;
    if (!sh) return;
    const span = sh.endMin - sh.startMin;
    if (k === "late") {
      setFrom(elMinToHhmm(sh.startMin));
      setTo(elMinToHhmm(Math.min(sh.startMin + 60, sh.endMin)));
    } else if (k === "early") {
      setTo(elMinToHhmm(sh.endMin));
      setFrom(elMinToHhmm(Math.max(sh.endMin - 60, sh.startMin)));
    } else {
      setFrom(elMinToHhmm(sh.startMin + Math.round(span / 2)));
      setTo(elMinToHhmm(sh.endMin));
    }
  }

  const fromRaw = elHhmmToMin(from);
  const toRaw = elHhmmToMin(to);
  // Ca qua đêm: đẩy giờ "sang hôm sau" về cùng trục ngày công với khung ca — nhờ vậy KHÔNG cần
  // checkbox "sang hôm sau" mà `from_minute`/`to_minute` gửi lên vẫn đúng trục backend.
  const fromAbs = fromRaw == null ? null : elOnAxis(fromRaw, activeShift);
  const toAbs = toRaw == null ? null : elOnAxis(toRaw, activeShift);
  const minutes = fromAbs != null && toAbs != null ? toAbs - fromAbs : null;
  const timeErr =
    minutes != null && minutes <= 0 ? "Đến lúc phải sau Vắng từ lúc." : null;

  const windowMin = activeShift
    ? activeShift.endMin - activeShift.startMin
    : EL_FALLBACK_WINDOW;
  const leaveCong = elLeaveCong(minutes ?? 0, windowMin);
  const quota =
    quotas.find((q) => q.leave_type_id === leaveTypeId) ??
    quotas.find((q) => q.annual_quota > 0) ??
    null;
  const remaining = quota?.remaining ?? 0;
  const shortOfLeave = !forEmployee && quotas.length > 0 && remaining < 0.5;

  // Băng số dư phép + khối "trừ vào phép năm" của form này ĐANG TẮT (JSX bị comment ở ~7965 và
  // ~8099). Phần tính ở trên giữ nguyên để bật lại chỉ cần bỏ comment khối JSX, không phải dựng
  // lại cả dây chuyền `quotas → quota → remaining`. Ba dòng `void` dưới đây chỉ để TypeScript
  // thôi báo "khai mà không dùng" — không chạy gì, không đổi hành vi.
  void types;
  void leaveCong;
  void shortOfLeave;

  // 1 phiếu/ngày: dò trong danh sách `mine` NGAY khi đổi ngày, đừng để bấm Gửi rồi mới báo.
  const clash = useMemo(() => {
    if (forEmployee || !workDate) return null;
    return (
      mine.find(
        (r) =>
          r.work_date === workDate &&
          (r.status === "pending" || r.status === "approved") &&
          r.id !== editing?.id,
      ) ?? null
    );
  }, [mine, workDate, forEmployee, editing]);

  const empOptions = useMemo(() => {
    const q = empQuery.trim().toLowerCase();
    const list = q
      ? roster.filter(
          (e) =>
            e.full_name.toLowerCase().includes(q) ||
            (e.code ?? "").toLowerCase().includes(q),
        )
      : roster;
    return list.slice(0, 300);
  }, [roster, empQuery]);

  async function save() {
    setErr(null);
    if (forEmployee && employeeId == null) return setErr("Cần chọn nhân viên.");
    if (!workDate) return setErr("Cần chọn ngày công.");
    if (fromAbs == null || toAbs == null)
      return setErr("Cần khai giờ bắt đầu và giờ kết thúc.");
    if (minutes == null || minutes <= 0)
      return setErr("Đến lúc phải sau Vắng từ lúc.");
    const input = {
      work_date: workDate,
      from_minute: fromAbs,
      to_minute: toAbs,
      reason: reason.trim() || null,
      leave_type_id: canDeduct && deduct ? leaveTypeId : null,
    };
    setBusy(true);
    try {
      if (editing) {
        const r = await api.lateEarly.updateMine(token, editing.id, input);
        onSaved(cauSauGuiPhieu(r.status, { sua: true }));
      } else if (forEmployee) {
        const r = await api.lateEarly.createFor(token, {
          ...input,
          employee_id: employeeId as number,
        });
        const ten = pickedEmp?.full_name ?? "thợ";
        onSaved(cauSauGuiPhieu(r.status, { sua: false, hoCho: ten }));
      } else {
        const r = await api.lateEarly.createMine(token, input);
        onSaved(cauSauGuiPhieu(r.status, { sua: false }));
      }
    } catch (e) {
      setErr(elErr(e)); // NGUYÊN VĂN `detail` của backend — đã tiếng Việt và khớp nhãn UI.
    } finally {
      setBusy(false);
    }
  }

  // Cho thấy trước phiếu sẽ đi qua ai. Khai hộ thì hỏi theo người được khai.
  const xemTruoc = useXemTruoc(token, "di_muon", {
    id: editing?.id,
    bat: !forEmployee || employeeId != null,
    ho: forEmployee ? employeeId : null,
    giaTri: { so_phut: minutes, tru_phep: canDeduct && deduct && leaveTypeId != null },
  });

  return (
    <div className="ns-modal" role="dialog" aria-modal="true">
      <div className="ns-modal__box cc-day-detail-modal-box">
        <header className="ns-modal__head">
          <h2>
            {editing
              ? "Sửa phiếu đi muộn / về sớm"
              : forEmployee
                ? "Khai hộ — đi muộn / về sớm"
                : "Xin đi muộn / về sớm"}
          </h2>
          <button className="ns-modal__x" onClick={onClose}>
            ×
          </button>
        </header>
        <div className="ns-modal__body">
          {err && <div className="banner banner--error">{err}</div>}

          {/* {forEmployee ? (
            <div className="el-balance el-balance--muted">
              <span>Số dư phép của thợ sẽ được hệ thống kiểm khi lưu.</span>
            </div>
          ) : quota ? (
            <div className="el-balance">
              <span>Phép năm · {quota.name}</span>
              <span className="el-balance__val">
                còn {elNum(remaining)} / {elNum(quota.annual_quota)} ngày
              </span>
            </div>
          ) : null} */}

          {forEmployee && (
            <label className="ns-field">
              <span className="ns-field__label">Nhân viên *</span>
              <input
                value={empQuery}
                onChange={(e) => setEmpQuery(e.target.value)}
                placeholder="Gõ tên hoặc mã NV để tìm…"
              />
              <select
                value={employeeId ?? ""}
                onChange={(e) =>
                  setEmployeeId(e.target.value ? Number(e.target.value) : null)
                }
              >
                <option value="">— chọn thợ trong tổ của bạn —</option>
                {empOptions.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.full_name}
                    {e.code ? ` · ${e.code}` : ""}
                    {e.department ? ` · ${e.department}` : ""}
                  </option>
                ))}
              </select>
            </label>
          )}

          <label className={`ns-field ${forEmployee ? "el-field" : ""}`}>
            <span className="ns-field__label">Ngày công *</span>
            <ChonNgay
              value={workDate ?? ""}
              onChange={(v) => setWorkDate(v)}
              aria-label="Ngày công"
              xoaDuoc={false}
            />
          </label>

          {clash && (
            <div className="banner banner--warn el-stack">
              <span>
                Ngày {elDayMonth(clash.work_date)} đã có phiếu{" "}
                {statusText(clash.status)}. Mỗi ngày chỉ được một phiếu —
                sửa hoặc hủy phiếu cũ trước.
              </span>
              <button
                className="btn btn--ghost"
                onClick={() => onOpenExisting(clash)}
              >
                Mở phiếu ngày đó
              </button>
            </div>
          )}

          <div className="el-stack">
            <span className="ns-field__label">Kiểu vắng *</span>
            <div className="np-seg el-stack-sm">
              {EL_FORM_KINDS.map((k) => (
                <button
                  key={k.value}
                  type="button"
                  className={`np-seg__btn ${kind === k.value ? "is-active" : ""}`}
                  onClick={() => pickKind(k.value)}
                >
                  <k.Icon size={13} /> {k.label}
                </button>
              ))}
            </div>
          </div>

          {activeShift ? (
            <div className="el-shiftline">
              <Clock size={13} />
              <span>
                Ca của {forEmployee ? "thợ" : "bạn"}: {activeShift.name},{" "}
                <span className="el-shiftline__time">
                  {elMinToHhmm(activeShift.startMin)}–
                  {elMinToHhmm(activeShift.endMin)}
                </span>
              </span>
            </div>
          ) : (
            <div className="el-shiftline">
              <AlertTriangle size={13} />
              <span>
                Chưa rõ khung ca{forEmployee ? " của thợ" : ""} — hãy tự khai
                giờ vắng bên dưới.
              </span>
            </div>
          )}

          <div className="el-timegrid">
            <label className="ns-field">
              <span className="ns-field__label">Vắng từ lúc *</span>
              <ChonGio
                value={from ?? ""}
                onChange={(v) => setFrom(v)}
                aria-label="Vắng từ lúc"
                xoaDuoc={false}
              />
            </label>
            <label className="ns-field">
              <span className="ns-field__label">Đến lúc *</span>
              <ChonGio
                value={to ?? ""}
                onChange={(v) => setTo(v)}
                aria-label="Đến lúc"
                xoaDuoc={false}
              />
            </label>
          </div>

          <p className="np-hint">
            Khai đúng khoảng không có mặt ở xưởng, ví dụ ca 07:30–16:30: {kind === "late"
              ? "đến muộn 1 tiếng thì vắng từ 07:30 đến 08:30."
              : kind === "early"
                ? "về sớm 2 tiếng thì vắng từ 14:30 đến 16:30."
                : "nghỉ buổi chiều thì vắng từ 12:30 đến 16:30."}
          </p>
          {timeErr ? (
            <p className="np-hint np-hint--warn">{timeErr}</p>
          ) : minutes != null && minutes > 0 ? (
            <p className="np-hint np-hint--ok">Nghỉ {elDurLong(minutes)}</p>
          ) : null}

          {/* {canDeduct && types.length > 0 && (
            <div className="el-stack">
              <label className="ns-check">
                <input
                  type="checkbox"
                  checked={deduct}
                  onChange={(e) => setDeduct(e.target.checked)}
                />
                Trừ vào phép năm — vẫn được trả lương phần vắng
              </label>
              {deduct ? (
                <>
                  <p className="np-hint np-hint--ok">
                    {leaveCong > 0
                      ? `Tiêu ${elNum(leaveCong)} ngày phép năm`
                      : "Khai giờ vắng để biết tiêu bao nhiêu ngày phép"}
                    {forEmployee
                      ? " · số dư của thợ được hệ thống kiểm khi lưu."
                      : leaveCong > 0
                        ? ` · Phép còn lại: ${elNum(remaining)} → ${elNum(Math.max(0, remaining - leaveCong))} ngày`
                        : ""}
                  </p>
                  <label className="ns-field el-field">
                    <span className="ns-field__label">Loại nghỉ</span>
                    <select
                      value={leaveTypeId ?? ""}
                      onChange={(e) =>
                        setLeaveTypeId(
                          e.target.value ? Number(e.target.value) : null,
                        )
                      }
                    >
                      {types.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  {shortOfLeave && (
                    <div className="banner banner--warn el-stack">
                      <span>
                        Phép năm chỉ còn {elNum(remaining)} ngày — phiếu này cần{" "}
                        {elNum(leaveCong)} ngày. Bỏ tick để xin không lương (vẫn
                        không bị phạt).
                      </span>
                      <button
                        className="btn btn--ghost"
                        onClick={() => setDeduct(false)}
                      >
                        Bỏ tick, gửi không lương
                      </button>
                    </div>
                  )}
                </>
              ) : (
                <p className="np-hint">
                  Không đụng quỹ phép · mất công phần vắng
                  {minutes != null && minutes > 0
                    ? ` (${elDurLong(minutes)})`
                    : ""}{" "}
                  · không bị phạt đi muộn.
                </p>
              )}
            </div>
          )} */}

          <label className="ns-field el-field">
            <span className="ns-field__label">Lý do</span>
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="vd: con ốm, đưa đi khám"
            />
          </label>
          <DaiGuiDuyet xemTruoc={xemTruoc} />
        </div>
        <footer className="ns-modal__foot">
          <button className="btn btn--ghost" onClick={onClose} disabled={busy}>
            Hủy
          </button>
          <Button variant="accent" onClick={save} disabled={busy}>
            {busy
              ? "Đang lưu…"
              : forEmployee
                ? chuNutKhaiHo(xemTruoc)
                : "Gửi phiếu"}
          </Button>
        </footer>
      </div>
    </div>
  );
}

const LOAI_CHO = ["di_muon"];

export function LateEarlyTab({
  token,
  canApprove,
  coQuyenGhi = true,
  onChanged,
  openDonId,
  navSeq,
  onMoCongViec,
  eventTick,
}: {
  token: string;
  canApprove: boolean;
  /** Được tự gửi phiếu (máy chủ gác ở POST /me). */
  coQuyenGhi?: boolean;
  onChanged?: () => void;
  /** Mở sẵn ngăn của phiếu này (từ Hộp thư, Công việc). */
  openDonId?: number;
  navSeq?: number;
  onMoCongViec?: () => void;
  eventTick?: number;
}) {
  const [sub, setSub] = useState<"mine" | "queue">(
    canApprove ? "queue" : "mine",
  );
  // KHỞI TẠO `null` chứ KHÔNG phải `[]`: `[]` làm lúc đang fetch hiện "chưa có phiếu nào" — báo SAI.
  const [mine, setMine] = useState<LateEarlyRequest[] | null>(null);
  const [queue, setQueue] = useState<LateEarlyRequest[] | null>(null);
  const [hasEmployee, setHasEmployee] = useState(true);
  // Tra cứu mọi phiếu: kỳ (Ngày tạo / Ngày công) + trạng thái (thanh tab có số) + Kiểu vắng, Nhân viên,
  // Phòng ban — lọc, đếm, phân trang ở MÁY CHỦ (06/10/2026). Kiểu vắng trước đây lọc trên trình
  // duyệt trong 200 phiếu đã tải và chỉ khi suy được ca; nay máy chủ suy theo ca mặc định.
  const [locTab, setLocTabGoc] = useLocTab<LocDiMuon>({
    man: MAN_CHAM_CONG, tienToUrl: "dm", moc: MOC_DM, mocMacDinh: "tao", ttMacDinh: "",
    locTrong: LOC_DM_TRONG, locTuUrl: locDiMuonTuUrl, locLenUrl: locDiMuonLenUrl,
  });
  const [qPage, setQPage] = useState(1);
  const [qSize, setQSize] = useState(25);
  const luoi = useCauHinhLuoi("di-muon-duyet");
  const [qTotal, setQTotal] = useState(0);
  const [qDem, setQDem] = useState<Record<string, number> | null>(null);
  const [qDangTai, setQDangTai] = useState(true);
  const setLocTab = (t: typeof locTab) => {
    setLocTabGoc(t);
    setQPage(1);
  };
  const dieuKien = useDieuKienDiMuon(canApprove);
  const statusFilter = locTab.tt;
  const khoaLoc = JSON.stringify({
    ...thamSoKy(locTab.ky),
    ...thamSoLocDiMuon(locTab.loc),
    status_filter: statusFilter || undefined,
  });
  const luotTai = useRef(0);
  const [creating, setCreating] = useState<null | "mine" | "for">(null);
  const [editing, setEditing] = useState<LateEarlyRequest | null>(null);
  // 2 state lỗi RIÊNG — dùng chung một `err` thì lỗi tab này hiện ở tab kia.
  const [errMine, setErrMine] = useState<string | null>(null);
  const [errQueue, setErrQueue] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [myShift, setMyShift] = useState<ElShift | null>(null);
  const [shiftById, setShiftById] = useState<Map<number, ElShift>>(new Map());
  const [roster, setRoster] = useState<ElRosterEmp[]>([]);

  useEffect(() => {
    // Ca của TÔI: `myStatus` là self-service (ai cũng gọi được) → nguồn ca cho tab "của tôi",
    // và là nguồn DUY NHẤT với người KHÔNG có quyền duyệt (họ không gọi được /roster).
    api.attendance
      .myStatus(token)
      .then((s) => setMyShift(elMakeShift(s.shift as MyShift | null)))
      .catch(() => setMyShift(null));
  }, [token]);

  // Roster của chính module `di_muon` (gác bằng `di_muon:approve`, backend đã lọc theo scope,
  // bỏ NV đã nghỉ và sắp theo tên). MỘT lời gọi nuôi cả dropdown "Khai hộ" LẪN khung ca dùng
  // để suy kiểu vắng / vẽ mini-bar / tự điền giờ — khỏi phải mượn quyền `nhan_su:read`.
  useEffect(() => {
    if (!canApprove) return;
    api.lateEarly
      .roster(token)
      .then((r) => {
        setRoster(r.employees);
        const m = new Map<number, ElShift>();
        for (const s of r.shifts) {
          const sh = elShiftFromMinutes(s);
          if (sh) m.set(s.id, sh);
        }
        setShiftById(m);
      })
      .catch(() => {
        setRoster([]);
        setShiftById(new Map());
      });
  }, [token, canApprove]);

  const load = useCallback(() => {
    api.lateEarly
      .mine(token)
      .then((r) => {
        setHasEmployee(r.has_employee);
        setMine(r.items ?? []);
        setErrMine(null);
      })
      .catch((e) => {
        setMine([]);
        setErrMine(elErr(e));
      });
    if (canApprove) {
      const luot = ++luotTai.current;
      setQDangTai(true);
      api.lateEarly
        .list(token, { ...JSON.parse(khoaLoc), page: qPage, size: qSize })
        .then((r) => {
          if (luot !== luotTai.current) return;
          setQueue(r.items);
          setQTotal(r.total);
          setQDem(r.dem_theo_tab ?? null);
          setErrQueue(null);
        })
        .catch((e) => {
          if (luot !== luotTai.current) return;
          setQueue([]);
          setQTotal(0);
          setErrQueue(elErr(e));
        })
        .finally(() => {
          if (luot === luotTai.current) setQDangTai(false);
        });
    }
    // Hạ badge sidebar + chuông NGAY sau mỗi lần load (không bắt người dùng đổi màn).
    api.lateEarly.markSeen(token).catch(() => undefined);
    onChanged?.();
  }, [token, canApprove, khoaLoc, qPage, qSize, onChanged]);

  // `eventTick` đổi = có sự kiện real-time (SSE) → tải lại bảng, khỏi bắt người dùng F5.
  useEffect(() => {
    load();
  }, [load, eventTick]);

  const shiftFor = useCallback(
    (r: LateEarlyRequest): ElShift | null => {
      const emp = roster.find((e) => e.id === r.employee_id);
      if (emp?.default_shift_id != null)
        return shiftById.get(emp.default_shift_id) ?? null;
      return null;
    },
    [roster, shiftById],
  );
  const shiftForMine = useCallback(
    (r: LateEarlyRequest): ElShift | null => myShift ?? shiftFor(r),
    [myShift, shiftFor],
  );

  // Máy chủ đã lọc sẵn (kể cả Kiểu vắng) — bảng hiện đúng trang máy chủ trả.
  const queueRows = queue;

  const { hoi, hop: hopHoi } = useHoiTruoc();
  const { don, mo, dong, taiLai } = useDonMo<LateEarlyRequest>(token, "late-early", openDonId, navSeq);
  useEffect(() => { taiLai(); }, [eventTick, taiLai]);
  useEffect(() => {
    if (openDonId) setSub(canApprove ? "queue" : "mine");
  }, [openDonId, navSeq, canApprove]);

  function hoiHuyPhieu(r: LateEarlyRequest) {
    const lam = () => run(() => api.lateEarly.cancel(token, r.id), "mine");
    hoi(r.status === "pending" ? hoiRutLai("phiếu", lam) : {
      tieuDe: "Hủy phiếu đã duyệt?",
      cau: "Phiếu chuyển sang Đã hủy, phần vắng không còn được chấp nhận. Không lấy lại được.",
      nut: "Hủy phiếu đã duyệt",
      lam,
    });
  }

  async function run(fn: () => Promise<unknown>, scope: "mine" | "queue") {
    const setErr = scope === "mine" ? setErrMine : setErrQueue;
    setErr(null);
    setOkMsg(null);
    try {
      await fn();
      load();
      taiLai();
    } catch (e) {
      setErr(elErr(e));
    }
  }

  return (
    <div>
      {canApprove && <div className="dm-tren">
      <div className="np-seg np-seg--tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={sub === "mine"}
          className={`np-seg__btn ${sub === "mine" ? "is-active" : ""}`}
          onClick={() => setSub("mine")}
        >
          Phiếu của tôi
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={sub === "queue"}
          className={`np-seg__btn ${sub === "queue" ? "is-active" : ""}`}
          onClick={() => setSub("queue")}
        >
          Tất cả phiếu
        </button>
      </div>
        {sub === "queue" && (
          <div className="dm-tren__nut">
            {onMoCongViec && (
              <NutChoDuyet token={token} loai={LOAI_CHO} onMo={onMoCongViec} tick={qDem} />
            )}
            <Button variant="accent" onClick={() => setCreating("for")}>
              <Plus size={14} /> Khai hộ
            </Button>
          </div>
        )}
      </div>}

      {okMsg && <div className="banner banner--success el-stack">{okMsg}</div>}

      {sub === "mine" && (
        <>
          <div className="dm-dau">
            <p className="dm-dau__chu">
              Khai đúng khoảng không có mặt ở xưởng. Phiếu được duyệt thì không bị phạt đi muộn, về sớm đúng số phút đã xin.
            </p>
            {/* Chưa có phiếu thì nút nằm ở khối trống bên dưới, không lặp. */}
            {coQuyenGhi && hasEmployee && !!mine?.length && (
              <Button variant="accent" onClick={() => setCreating("mine")}>
                <Plus size={14} /> Xin đi muộn, về sớm
              </Button>
            )}
          </div>

          {!hasEmployee && (
            <div className="banner banner--warn el-stack">
              <span>Tài khoản của bạn chưa gắn hồ sơ nhân viên nên chưa gửi phiếu được. Liên hệ HCNS.</span>
            </div>
          )}
          {errMine && (
            <div className="banner banner--error el-stack">{errMine}</div>
          )}

          {mine === null ? (
            <EmptyState trangThai="dang-tai" inline nhanTai="Đang tải phiếu…" />
          ) : mine.length === 0 ? (
            <div className="el-empty">
              <p className="el-empty__title">
                Bạn chưa có phiếu đi muộn / về sớm nào.
              </p>
              {coQuyenGhi && hasEmployee && (
                <div className="el-empty__cta">
                  <Button variant="accent" onClick={() => setCreating("mine")}>
                    <Plus size={14} /> Xin đi muộn, về sớm
                  </Button>
                </div>
              )}
            </div>
          ) : (
            <ElTable
              rows={mine}
              shiftFor={shiftForMine}
              showEmployee={false}
              onRowClick={mo}
              actions={(r) =>
                r.status === "pending" || r.status === "approved" ? (
                  <>
                    {r.status === "pending" && (
                      <RowActionButton dense label="Sửa phiếu" icon="pencil" onClick={() => setEditing(r)} />
                    )}
                    <RowActionButton dense danger label={r.status === "pending" ? "Rút lại phiếu" : "Hủy phiếu đã duyệt"} icon="x"
                      onClick={() => hoiHuyPhieu(r)} />
                  </>
                ) : null
              }
            />
          )}
        </>
      )}

      {sub === "queue" && canApprove && (
        <>
          <section className="lds-loc">
            <LocNhanhTrangThai dang={locTab.tt} onChon={(tt) => setLocTab({ ...locTab, tt })} muc={mucLocNhanh(qDem)} />
            <div className="lds-loc__thanh tl-thanh">
              <ThanhLoc
                ky={locTab.ky}
                moc={MOC_DM}
                onKy={(ky) => setLocTab({ ...locTab, ky })}
                dieuKien={dkTabDon(dieuKien, tabTrangThai(qDem))}
                loc={locTab}
                onLoc={setLocTab}
              />
              <ChonCot cot={cotDiMuon(true)} {...luoi.chonCot} />
            </div>
          </section>

          {errQueue && (
            <div className="banner banner--error el-stack">{errQueue}</div>
          )}

          {queueRows === null ? (
            <EmptyState trangThai="dang-tai" inline nhanTai="Đang tải phiếu…" />
          ) : queueRows.length === 0 ? (
            <div className="el-empty">
              <p className="el-empty__title">
                {statusFilter ? "Không có phiếu nào khớp bộ lọc." : "Chưa có phiếu nào trong phạm vi của bạn."}
              </p>
            </div>
          ) : (
            <ElTable
              rows={queueRows}
              shiftFor={shiftFor}
              showEmployee
              luoi={luoi}
              onRowClick={mo}
              chan={!errQueue && qTotal > 0 && (
                <PhanTrangDayDu
                trang={qPage}
                size={qSize}
                tong={qTotal}
                soDong={queueRows?.length ?? 0}
                loading={qDangTai}
                donVi="phiếu"
                onTrang={setQPage}
                onSize={(n) => {
                  setQSize(n);
                  setQPage(1);
                }}
                ariaLabel="Phân trang phiếu đi muộn về sớm"
              />
              )}
            />
          )}
        </>
      )}

      {(creating || editing) && (
        <ElFormModal
          token={token}
          forEmployee={creating === "for"}
          editing={editing}
          myShift={myShift}
          shiftById={shiftById}
          roster={roster}
          mine={mine ?? []}
          onClose={() => {
            setCreating(null);
            setEditing(null);
          }}
          onSaved={(msg) => {
            setCreating(null);
            setEditing(null);
            setOkMsg(msg);
            load();
            taiLai();
          }}
          onOpenExisting={(r) => {
            setCreating(null);
            setEditing(r);
            setSub("mine");
          }}
        />
      )}

      {hopHoi}
      {don && (
        <NganDonDiMuon
          token={token}
          don={don}
          onDong={dong}
          onThayDoi={() => { load(); taiLai(); }}
          nut={(rutDuoc) => sub === "mine" && don.cua_toi !== false ? (
            <>
              {don.status === "pending" && (
                <button type="button" className="btn btn--secondary" onClick={() => setEditing(don)}>Sửa phiếu</button>
              )}
              {/* Đầu ngăn đã có Rút lại thì không nhắc thêm nút hủy. */}
              {(don.status === "approved" || (don.status === "pending" && !rutDuoc)) && (
                <button type="button" className="btn btn--secondary"
                  onClick={() => hoiHuyPhieu(don)}>
                  {don.status === "pending" ? "Rút lại phiếu" : "Hủy phiếu đã duyệt"}
                </button>
              )}
            </>
          ) : null}
        />
      )}
    </div>
  );
}
