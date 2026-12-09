// Hàm dùng chung của màn Chấm công (tách từ pages/ChamCongPage.tsx).
import type {
  HeSoNgay,
  TimesheetDay,
  TimesheetRow,
  WorkShift,
} from "../../../../api/client";
import { SHIFT_TONES, WEEKDAY_NAMES_SHORT } from "./constants";
import type { PillO, ONgay, DongDacBiet, ShiftMeta } from "./types";

/** Đọc một ô ngày thành thứ hiển thị được: màu ô · giờ · dòng công · pill loại ngày.
 *
 *  ⚠️ MỘT HÀM cho CẢ HAI lịch (tự phục vụ + lịch NV trong màn HCNS). Trước 18/08/2026 hai chỗ
 *  vẽ ô bằng hai đoạn `if` chép tay và ĐÃ trôi khác nhau: bên HCNS hỏi `day.leave` trước nên
 *  ngày lễ hiện thành "Nghỉ phép (P)". Thêm nhãn mới cho từng bên là chép lỗi lần thứ ba.
 *
 *  TRẬT TỰ HỎI — GIỮ NGUYÊN, đừng "dọn":
 *   1. LƯỢT BẤM trước tiên. Ngày lễ / Chủ nhật ĐI LÀM vừa có giờ vào-ra vừa mang cờ ngày;
 *      hỏi cờ trước là nuốt mất giờ công thật (lỗi cũ của cả hai lịch).
 *   2. Trong nhánh có bấm: `plain > holiday > restday` — ĐÚNG thứ tự nhánh tính tiền bên Lương.
 *      Ngày `off1x` rơi vào Chủ nhật mà đọc thành `restday` là hứa 2× trong khi phiếu trả 1×.
 *
 *  Số công quy đổi = `cong × hệ số` chứ không phải hệ số trần: làm nửa ngày lễ thì được 2 công,
 *  đúng như engine tính (`holiday_cong × m_hol`). Viết cứng "4" là nói dối người làm nửa buổi.
 */
export function docONgay(day: TimesheetDay | undefined, heSo: HeSoNgay): ONgay {
  const o: ONgay = {
    variant: "",
    timeRange: "",
    statusLabel: "",
    gain: "",
    gainClass: "cc-month-cell__gain",
    pills: [],
    caLabel: "",
  };
  if (!day) return o;
  // Tên ca hiện DÙ NGÀY CÓ ĐI LÀM HAY KHÔNG: nó là ca ĐƯỢC PHÂN, không phải ca suy từ giờ bấm.
  // Ngày chưa tới / nghỉ vẫn cho thấy "hôm đó xếp ca gì" — đó chính là câu chủ hỏi.
  o.caLabel = day.shift_name ?? "";

  const quyDoi = (hs: number) =>
    day.cong != null ? `→ tính ${Number((day.cong * hs).toFixed(2))} công` : "";

  if (day.first_in || day.last_out) {
    o.variant = " cc-month-cell--work";
    if (day.late || day.early) o.variant += " cc-month-cell--makeup";
    o.timeRange = `${day.first_in ?? "?"} - ${day.last_out ?? "?"}`;
    o.statusLabel =
      day.cong != null
        ? `Công: ${day.cong}`
        : day.hours != null
          ? `${day.hours}h`
          : "Đã chấm";
    if (day.plain) {
      // Ngày công ty cho nghỉ mà vẫn đi làm: trả 1× phẳng, KHÔNG hệ số. Cố ý KHÔNG có dòng
      // "→ tính…" — thêm vào là gợi ý có tiền nhân, mà không hề có.
      o.pills.push({
        text: "NGHỈ",
        tone: "gray",
        title: "Ngày nghỉ của công ty — đi làm tính 1 công, không hệ số",
      });
    } else if (day.le_nghi_tuan) {
      // Lễ rơi đúng ngày nghỉ tuần: trả CẢ HAI chế độ (khách chốt 15/09/2026) — ô phải nói 5 công,
      // đừng đọc thành ngày lễ thường rồi hứa 3.
      o.pills.push({ text: "LỄ+CN", tone: "red", title: `${day.leave ?? "Ngày lễ"} — rơi vào ngày nghỉ tuần` });
      o.gain = quyDoi(heSo.le_nghi_tuan);
    } else if (day.holiday) {
      o.pills.push({ text: "LỄ", tone: "red", title: day.leave ?? "Ngày lễ" });
      o.gain = quyDoi(heSo.le);
    } else if (day.restday) {
      o.pills.push({ text: "CN", tone: "purple", title: "Ngày nghỉ tuần — đi làm hưởng thêm" });
      o.gain = quyDoi(heSo.nghi_tuan);
      o.gainClass += " cc-month-cell__gain--restday";
    }
  } else if (day.holiday) {
    // Lễ KHÔNG tiêu ngày phép năm — gọi nó là "Nghỉ Phép (P)" là nói sai bản chất.
    o.variant = " cc-month-cell--holiday";
    o.statusLabel = "Nghỉ lễ — vẫn hưởng lương";
    o.pills.push({ text: "LỄ", tone: "red-soft", title: day.leave ?? "Ngày lễ" });
  } else if (day.leave) {
    o.variant = " cc-month-cell--holiday";
    o.statusLabel = day.leave_paid ? "Nghỉ Phép (P)" : "Nghỉ KL";
  } else if (day.planned_off) {
    // Nghỉ theo lịch xoay ca: dấu KẾ HOẠCH, không ra tiền, không tiêu phép — nên
    // để màu lặng như cuối tuần, đừng mượn màu lễ/phép.
    o.variant = " cc-month-cell--weekend";
    o.statusLabel = "Nghỉ theo lịch";
  } else if (day.khong_cham) {
    // Ngày làm việc đã qua, có ca, KHÔNG một lượt bấm nào (chủ 14/10/2026: "quên cả vào lẫn ra mà
    // không thể hiện gì") — trước đây ô chỉ có tên ca, y hệt ngày chưa tới.
    o.variant = " cc-month-cell--khong-cham";
    o.statusLabel = "Không chấm công";
    o.pills.push({
      text: "✕",
      tone: "red",
      title: "Ngày làm việc đã qua mà không có lượt chấm nào (quên chấm vào và ra / vắng)",
    });
  }
  if (day.ot_minutes) {
    o.pills.push({ text: "+OT", tone: "orange", title: `Tăng ca: ${day.ot_minutes}′` });
  }
  return o;
}

/** Số công gọn: 1 chứ không phải 1.00, nhưng 0,5 công vẫn phải thấy. */
export const soCong = (v?: number | null) => Number((v ?? 0).toFixed(2));

/** Cột "CN/Lễ" trên bảng công: MỘT con số = tổng công của ngày nghỉ tuần + ngày lễ + ngày công ty
 *  cho nghỉ (chủ chốt 09/09/2026: *"1 công lễ và 1 công chủ nhật thì phải thể hiện là 1.94, bấm vào
 *  nó mới phân biệt ra"*). Đây là công THẬT đã chấm, chưa nhân hệ số — phần quy đổi nằm trong ngăn
 *  chi tiết, vì hệ số lễ khác hệ số Chủ nhật, cộng gộp sau quy đổi là ra một số không ai đối chiếu
 *  được với bảng chấm công. */
export function tongCongDacBiet(row: TimesheetRow): number {
  return soCong(
    soCong(row.restday_cong) + soCong(row.holiday_cong) + soCong(row.plain_cong),
  );
}

/** Công NGÀY THƯỜNG = tổng công − công CN/lễ − công phép có lương (chủ 09/09/2026: *"nhìn cái
 *  công đó tưởng là công ngày thường, họ không biết chỗ nào công thường chỗ nào công lễ"*).
 *
 *  `total_cong` của máy chủ ĐÃ GỒM công ngày lễ / nghỉ tuần và ngày phép có lương, nên để cạnh
 *  cột CN/Lễ nó bị đọc thành hai rổ rời nhau cộng lại — sai. Ba cột giờ CỘNG ĐÚNG ra tổng:
 *  công thường + CN/Lễ + phép = tổng công. */
export function congThuong(row: TimesheetRow): number {
  const tong = row.total_cong ?? row.total_days ?? 0;
  return soCong(tong - tongCongDacBiet(row) - soCong(row.paid_leave_days));
}

/** Tổng GIỜ tăng ca cả tháng của một hàng — cột riêng trên bảng công (chủ 09/09/2026: *"cho thêm 1
 *  cột tổng giờ tăng ca để người ta còn biết"*). Cùng con số với cột "Tăng ca (giờ)" của file .xlsx. */
export function gioTangCa(row: TimesheetRow): number {
  const phut = Object.values(row.days).reduce((s, d) => s + (d.ot_minutes ?? 0), 0);
  return Number((phut / 60).toFixed(2));
}

/** Chip tóm tắt từng loại — giờ chỉ dùng trong ngăn chi tiết / lịch, cột bảng đã gộp thành một số.
 *  Không bày chip rỗng: tháng không lễ thì ~90% hàng chẳng có gì, chip rỗng chỉ tổ làm bẩn cột. */
export function congDacBiet(row: TimesheetRow): PillO[] {
  const chips: PillO[] = [];
  if (soCong(row.restday_cong) > 0)
    chips.push({
      text: `${soCong(row.restday_cong)} CN`,
      tone: "purple",
      title: "Công làm ngày nghỉ tuần",
    });
  if (soCong(row.holiday_cong) > 0)
    chips.push({
      text: `${soCong(row.holiday_cong)} lễ`,
      tone: "red",
      title: "Công làm ngày lễ",
    });
  if (soCong(row.plain_cong) > 0)
    chips.push({
      text: `${soCong(row.plain_cong)} nghỉ`,
      tone: "gray",
      title: "Công làm ngày công ty cho nghỉ (1×, không hệ số)",
    });
  return chips;
}

/** Bung cột "Công đặc biệt" thành TỪNG NGÀY cho drawer — cột chỉ nói tổng, mà câu hỏi thật của
 *  kế toán là "ngày nào, mấy công, quy đổi ra bao nhiêu". */
export function ngayDacBiet(
  row: TimesheetRow,
  heSo: HeSoNgay,
  tenLe: Map<number, string>,
  year: number,
  month: number,
): DongDacBiet[] {
  const ds: DongDacBiet[] = [];
  for (const [k, day] of Object.entries(row.days)) {
    if (!day.first_in && !day.last_out) continue; // chỉ ngày CÓ ĐI LÀM mới sinh công đặc biệt
    const ngay = Number(k);
    const cong = soCong(day.cong);
    if (cong <= 0) continue;
    if (day.plain) {
      ds.push({ ngay, loai: "Ngày nghỉ công ty", ten: "trả 1× — không hệ số",
                cong, quyDoi: soCong(cong * heSo.off1x), tone: "gray" });
    } else if (day.le_nghi_tuan) {
      ds.push({ ngay, loai: "Lễ trùng ngày nghỉ tuần", ten: tenLe.get(ngay) ?? "nghỉ lễ hưởng lương",
                cong, quyDoi: soCong(cong * heSo.le_nghi_tuan), tone: "red" });
    } else if (day.holiday) {
      ds.push({ ngay, loai: "Ngày lễ", ten: tenLe.get(ngay) ?? "nghỉ lễ hưởng lương",
                cong, quyDoi: soCong(cong * heSo.le), tone: "red" });
    } else if (day.restday) {
      ds.push({ ngay, loai: "Nghỉ tuần", ten: WEEKDAY_NAMES_SHORT[getWeekdayIndex(year, month, ngay)],
                cong, quyDoi: soCong(cong * heSo.nghi_tuan), tone: "purple" });
    }
  }
  return ds.sort((a, b) => a.ngay - b.ngay);
}

export function fmtDateTime(s: string | null | undefined): string {
  if (!s) return "—";
  // Server gửi UTC. Nếu chuỗi thiếu nhãn múi giờ (SQLite trả naive) thì coi là UTC,
  // rồi luôn hiển thị theo giờ Việt Nam — không lệ thuộc múi giờ máy người xem.
  const hasTz = /[zZ]|[+-]\d{2}:?\d{2}$/.test(s);
  const d = new Date(hasTz ? s : `${s}Z`);
  return Number.isNaN(d.getTime())
    ? s
    : d.toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });
}

/** Hôm nay dạng YYYY-MM-DD (giờ máy) — so chuỗi ISO là đủ để biết mốc ở tương lai. */
export function isoToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function fmtYmd(value: string | null | undefined): string {
  if (!value) return "Đến nay";
  const [y, m, d] = value.split("-");
  return y && m && d ? `${d}/${m}/${y}` : value;
}

export function normalizeTime24(value: string): string | null {
  const raw = value.trim();
  let hour: number;
  let minute: number;

  if (/^\d{1,2}$/.test(raw)) {
    hour = Number(raw);
    minute = 0;
  } else if (/^\d{3}$/.test(raw)) {
    hour = Number(raw.slice(0, 1));
    minute = Number(raw.slice(1));
  } else if (/^\d{4}$/.test(raw)) {
    hour = Number(raw.slice(0, 2));
    minute = Number(raw.slice(2));
  } else {
    const match = raw.match(/^(\d{1,2}):(\d{1,2})$/);
    if (!match) return null;
    hour = Number(match[1]);
    minute = Number(match[2]);
  }

  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) return null;
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

/** "HH:MM:SS" đã trôi kể từ mốc `fromIso` (coi chuỗi thiếu nhãn là UTC như fmtDateTime). */
export function fmtElapsed(fromIso: string | null | undefined, now: number): string {
  if (!fromIso) return "00:00:00";
  const hasTz = /[zZ]|[+-]\d{2}:?\d{2}$/.test(fromIso);
  const start = new Date(hasTz ? fromIso : `${fromIso}Z`).getTime();
  let s = Math.max(0, Math.floor((now - start) / 1000));
  const h = Math.floor(s / 3600);
  s -= h * 3600;
  const m = Math.floor(s / 60);
  s -= m * 60;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(h)}:${p(m)}:${p(s)}`;
}

/** Xét một mẫu chưa đạt `GPS_DU_TOT_M`; gọi `dung()` nếu nó đủ dùng để chấm. */
export type KiemMau = (pos: GeolocationPosition, dung: () => void) => void;

// Mẫu có sai số tới mức này là đủ tốt: dừng dò ngay.
export const GPS_DU_TOT_M = 50;
// Sai số tối đa để ĐẶT TÂM điểm chấm công bằng GPS. Máy bàn Wi-Fi ~76 m vẫn đặt được (quyết định
// 23/09/2026); vị trí gần đúng / theo IP lệch cả km thì không.
export const SAI_SO_DAT_DIEM_M = 100;
// Chưa có mẫu đủ tốt thì dò tối đa chừng này rồi dùng mẫu tốt nhất đã có.
const GPS_DO_TOI_DA_MS = 8_000;
// Không có mẫu nào sau chừng này thì báo quá lâu: máy bàn tắt Location service có thể treo im.
const GPS_HET_GIO_MS = 20_000;

/**
 * Lấy vị trí hiện tại: dò nhiều mẫu, dừng ngay khi sai số ≤ `GPS_DU_TOT_M`, quá
 * `GPS_DO_TOI_DA_MS` thì lấy mẫu sai số nhỏ nhất đã có.
 *
 * Không nhận mẫu đầu tiên (23/09–14/10/2026 từng làm vậy): ở trong nhà mẫu đầu thường là ước lượng
 * theo Wi-Fi/trạm phát sóng, lệch hàng trăm mét tới cả km, trong khi vài giây sau chip GPS mới cho
 * mẫu tốt; `enableHighAccuracy` chỉ là gợi ý. Không xin mẫu cũ của trình duyệt (`maximumAge: 0`). Không từ chối
 * theo sai số ở đây — máy bàn chỉ có Wi-Fi, sai số vài trăm mét vẫn phải chấm được; máy chủ nhận
 * `coords.accuracy` và tự chặn mức "vị trí gần đúng".
 * `hetGioMs`: chờ bao lâu mà chưa có mẫu nào thì báo quá lâu.
 * `tuyChon.kiemMau`: hỏi "mẫu này dùng được chưa" (xem `doViTri.ts`) để dừng sớm trước mốc dò tối đa.
 * `tuyChon.signal`: tắt GPS giữa chừng (rời màn, ẩn trang).
 */
export function getPosition(
  hetGioMs = GPS_HET_GIO_MS,
  tuyChon: { signal?: AbortSignal; kiemMau?: KiemMau } = {},
): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    const geo = navigator.geolocation;
    if (!geo) {
      reject(new Error("Trình duyệt không hỗ trợ định vị GPS."));
      return;
    }
    let tot: GeolocationPosition | null = null;
    let xong = false;
    let watchId: number | null = null;
    const batDau = Date.now();
    const { signal, kiemMau } = tuyChon;
    const huy = () => ket(() => reject(loiDaDung()));
    const ket = (fn: () => void) => {
      if (xong) return;
      xong = true;
      clearTimeout(henDo);
      clearTimeout(henHet);
      if (watchId != null) geo.clearWatch(watchId);
      signal?.removeEventListener("abort", huy);
      fn();
    };
    const henDo = setTimeout(() => {
      const t = tot;
      if (t) ket(() => resolve(t));
    }, GPS_DO_TOI_DA_MS);
    const henHet = setTimeout(() => {
      const t = tot;
      ket(() => (t ? resolve(t) : reject(Object.assign(new Error("Lấy vị trí quá lâu."), { code: 3 }))));
    }, hetGioMs);
    if (signal?.aborted) {
      huy();
      return;
    }
    signal?.addEventListener("abort", huy);
    watchId = geo.watchPosition(
      (pos) => {
        if (!tot || pos.coords.accuracy < tot.coords.accuracy) tot = pos;
        const t = tot;
        if (pos.coords.accuracy <= GPS_DU_TOT_M) ket(() => resolve(pos));
        // Mẫu đầu tới sau mốc dò tối đa (hẹn giờ đã nổ lúc chưa có mẫu nào) ⇒ dùng luôn.
        else if (Date.now() - batDau >= GPS_DO_TOI_DA_MS) ket(() => resolve(t));
        else kiemMau?.(pos, () => ket(() => resolve(pos)));
      },
      (err) => {
        const t = tot;
        ket(() => (t ? resolve(t) : reject(err)));
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: hetGioMs },
    );
    // Trình duyệt gọi lại ĐỒNG BỘ (có mẫu sẵn) thì `ket` chạy trước khi có `watchId`.
    if (xong) geo.clearWatch(watchId);
  });
}

/** Lỗi khi lượt dò bị tắt giữa chừng; người gọi bỏ qua, không báo lỗi định vị. */
export function loiDaDung(): Error & { code: string } {
  return Object.assign(new Error("Đã dừng lấy vị trí."), { code: "DA_DUNG" });
}

/** Chặn vị trí quá kém trước khi ĐẶT TÂM điểm chấm công (sai số > `SAI_SO_DAT_DIEM_M`). Tâm lệch
 *  thì mọi lượt chấm sau đều lệch theo — một điểm từng bị đặt lệch 1,3 km (14/10/2026). */
export function kiemSaiSoDatDiem(pos: GeolocationPosition, goiY: string): GeolocationPosition {
  if (pos.coords.accuracy > SAI_SO_DAT_DIEM_M) {
    throw new Error(
      `Sai số định vị hiện khoảng ${Math.round(pos.coords.accuracy)} m, chưa đủ để đặt tâm điểm chấm công. ${goiY}`,
    );
  }
  return pos;
}

export function geoErrText(e: unknown): string {
  const code = (e as { code?: number | string } | null)?.code;
  // Mã lỗi chữ của plugin vị trí trong app (mobile/src/plugins.d.ts).
  if (code === "TU_CHOI_QUYEN")
    return "Hãy cho phép app dùng vị trí trong Cài đặt của điện thoại.";
  if (code === "HET_GIO")
    return "Lấy vị trí quá lâu. Ra chỗ thoáng, bật Định vị của điện thoại rồi thử lại.";
  if (code === "DANG_BAN") return "Điện thoại đang lấy vị trí, chờ một chút rồi bấm lại.";
  if (code === 1)
    return "Bạn đã từ chối quyền vị trí. Hãy cho phép định vị rồi thử lại.";
  if (code === 2)
    return "Không lấy được vị trí. Kiểm tra Dịch vụ định vị (Location) của Windows đã bật chưa.";
  if (code === 3)
    return "Lấy vị trí quá lâu. Kiểm tra mạng và Dịch vụ định vị của Windows rồi thử lại.";
  if (e instanceof Error) return e.message;
  return "Không lấy được vị trí.";
}

export function fmtDateVN(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

export function stripTones(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D");
}

/** Luật deterministic: "ca <n>" → C<n> · "hành chính" → HC · qua đêm → K · còn lại viết tắt ≤3 ký tự. */
export function shiftShortCode(s: WorkShift): string {
  const plain = stripTones(s.name).trim();
  const numbered = plain.match(/ca\s*(\d+)/i);
  if (numbered) return `C${numbered[1]}`;
  if (/hanh\s*chinh/i.test(plain)) return "HC";
  if (s.is_overnight) return "K";
  const words = plain.split(/\s+/).filter(Boolean);
  if (words.length >= 2)
    return words
      .slice(0, 3)
      .map((w) => w[0])
      .join("")
      .toUpperCase();
  return (words[0] ?? "?").slice(0, 3).toUpperCase();
}

export function buildShiftMeta(shifts: WorkShift[]): Map<number, ShiftMeta> {
  const ordered = [...shifts].sort((a, b) => a.id - b.id); // màu bám thứ tự id tăng dần
  const used = new Map<string, number>();
  const out = new Map<number, ShiftMeta>();
  ordered.forEach((s, i) => {
    const base = shiftShortCode(s);
    const seen = used.get(base) ?? 0;
    used.set(base, seen + 1);
    out.set(s.id, {
      id: s.id,
      code: seen > 0 ? `${base}${seen + 1}` : base, // trùng thì nối chỉ số
      tone: SHIFT_TONES[i % SHIFT_TONES.length],
      name: s.name,
      title: `${s.name} · ${s.start_time}–${s.end_time}${s.is_overnight ? " (qua đêm)" : ""}`,
    });
  });
  return out;
}

export function getWeekdayIndex(year: number, month: number, day: number): number {
  return new Date(year, month - 1, day).getDay();
}

export function getWeekdayLabel(year: number, month: number, day: number): string {
  return WEEKDAY_NAMES_SHORT[getWeekdayIndex(year, month, day)];
}

export function isWeekend(year: number, month: number, day: number): boolean {
  const w = getWeekdayIndex(year, month, day);
  return w === 0 || w === 6; // 0 = CN, 6 = T7
}

export function getInitials(name?: string | null) {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase();
  return (
    parts[parts.length - 2][0] + parts[parts.length - 1][0]
  ).toUpperCase();
}

export function elErr(e: unknown): string {
  // Lỗi 400 của backend đã là tiếng Việt và khớp nhãn UI → hiện NGUYÊN VĂN, đừng viết lại.
  return e instanceof Error ? e.message : "Có lỗi xảy ra.";
}
