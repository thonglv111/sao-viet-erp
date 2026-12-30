// Tab Chấm công của tôi (tách từ pages/ChamCongPage.tsx).
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  api,
  type AttendanceLog,
  type AttendancePreview,
  type AttendanceStatus,
  type CheckResult,
} from "../../../../api/client";
import {
  UserCheck,
  MapPin,
  Clock,
  Clock3,
  ClipboardList,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RefreshCw,
  Coffee,
  Lock,
  Info,
  LogIn,
  LogOut,
} from "lucide-react";
import type { NavigateFn } from "../../../../components/AppShell";
import { EmptyState } from "../../../../components/EmptyState";
import { homNayVN } from "../../../../utils/ky";
import { phatToast } from "../../../../lib/toastNoi";
import { vanTayMay } from "../../../../lib/vanTayMay";
import { appDangBat, trongApp, viTriApp } from "../../../../lib/appVo";
import { useTat } from "../../../../auth/permissions";
import { useKhiTickDoi } from "../../../../hooks/useKhiTickDoi";
import { DongMayCham } from "../components/DongMayCham";
import { chanVayMay, gioPhut, loiCanTaiApp } from "../shared/mayCham";
import { GpsRadarMap2D } from "../components/GpsRadarMap2D";
import { MyHistoryModal } from "../modals/MyHistoryModal";
import { ChupMatModal, type ChamXong, type ViTriTrenMan } from "../modals/ChupMatModal";
import { moCamera } from "../shared/chupMat";
import { napDoMat } from "../shared/napDoMat";
import {
  fmtDateTime,
  fmtElapsed,
  geoErrText,
  kiemSaiSoDatDiem,
} from "../shared/helpers";
import { layMauTrinhDuyet, taoBoDoViTri, type LayMau } from "../shared/doViTri";

// --- Tab: Chấm công của tôi -------------------------------------------------

/** Tên ca đã mở đầu bằng "Ca" (vd "Ca Hành Chính") thì không ghép thêm chữ "Ca" — tránh "Ca Ca Hành Chính". */
function tenCa(ten: string): string {
  return /^ca(\s|$)/i.test(ten.trim()) ? ten : `Ca ${ten}`;
}

/** "35 m", "1,2 km". */
function khoangCach(m: number): string {
  return m > 1000 ? `${(m / 1000).toFixed(1).replace(".", ",")} km` : `${Math.round(m)} m`;
}

/** Lượt gần nhất đã nằm ở ô Vào đầu / Ra cuối của hôm nay thì khỏi ghi lại lần nữa. */
function daCoTrongHomNay(st: AttendanceStatus): boolean {
  const l = st.last_check;
  if (!l) return false;
  const luc = /[zZ]|[+-]\d{2}:?\d{2}$/.test(l.checked_at) ? l.checked_at : `${l.checked_at}Z`;
  const o = l.check_type === "in" ? st.today?.first_in : st.today?.last_out;
  return gioPhut(l.checked_at) === o && Date.now() - new Date(luc).getTime() < 24 * 3_600_000;
}

const dungPlugin = () => trongApp() && appDangBat();

/** Trong app vị trí PHẢI lấy bằng plugin native (có cờ vị trí giả), không dùng
 *  `navigator.geolocation`; ngoài app giữ cách cũ. */
const layViTriCham: LayMau = async (tuyChon) => {
  if (!dungPlugin()) return layMauTrinhDuyet(tuyChon);
  const v = await viTriApp();
  const pos = {
    coords: { latitude: v.latitude, longitude: v.longitude, accuracy: v.accuracy },
    timestamp: Date.now(),
  } as unknown as GeolocationPosition;
  return { pos, gpsGia: v.gpsGia };
};

// Đặt ngoài component: rời màn rồi vào lại lúc plugin còn đang lấy vị trí thì chờ đúng lượt đó.
const boDo = taoBoDoViTri(layViTriCham, () => !dungPlugin());

/** Link nhỏ "Tải app" dưới lời báo luật M: mở trang công khai ở tab mới để khỏi mất màn đang xem. */
function NutTaiApp() {
  const tat = useTat();
  if (tat("app_dien_thoai")) return null;
  return (
    <a className="cc-tai-app-link" href="#tai-app" target="_blank" rel="noopener">
      Tải app
    </a>
  );
}

const LOI_GPS_GIA = "Điện thoại đang dùng vị trí giả. Tắt ứng dụng giả vị trí rồi chấm lại.";

export function MyCheckIn({
  token,
  canDatDiem,
  coQuyenGhi,
  navigate,
  eventTick = 0,
  onMoMay,
}: {
  token: string;
  /** Tăng theo sự kiện SSE nhóm nhân sự (vd `device_decision`) → nạp lại trạng thái, dòng Máy chấm công tự đổi. */
  eventTick?: number;
  /** Ô Điểm chấm công (`manage_locations`) — nút "Đặt điểm chấm công tại đây" tạo điểm mới, máy chủ
   *  đòi đúng ô này (#37, 18/10/2026: trước gác bằng ô Thao tác chung, có Thao tác bấm ra 403). */
  canDatDiem: boolean;
  /** Ô THAO TÁC của Tự phục vụ — bấm chấm công là GHI dữ liệu (tách 11/08/2026). */
  coQuyenGhi: boolean;
  navigate?: NavigateFn;
  /** Bấm dòng Máy chấm công: mở ngăn của máy đó (có tab Quy trình). */
  onMoMay?: (id: number) => void;
}) {
  const [status, setStatus] = useState<AttendanceStatus | null>(null);
  const [logs, setLogs] = useState<AttendanceLog[]>([]);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<CheckResult | null>(null);
  const [geoErr, setGeoErr] = useState<string | null>(null);
  const [preview, setPreview] = useState<AttendancePreview | null>(null);
  const [locating, setLocating] = useState(false);
  const [nowTick, setNowTick] = useState(() => Date.now());
  const [clockTime, setClockTime] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const [showConfirmOut, setShowConfirmOut] = useState(false);
  // Cờ `khuon_mat` bật: chấm công kèm một ảnh người dùng tự chụp.
  const coAnh = !useTat()("khuon_mat");
  // Màn chụp đang mở. `luot` chốt lúc mở: gửi lại sau lỗi mạng vẫn đúng chiều người ta đã bấm.
  const [manChup, setManChup] = useState<{
    camera: Promise<MediaStream>;
    luot: "in" | "out";
    tieuDe: string;
  } | null>(null);
  const mounted = useRef(true);
  // Lỗi đọc trạng thái (mạng / máy chủ). Trước đây lỗi gán `status = null` ⇒ màn đứng "Đang tải…"
  // VĨNH VIỄN đúng lúc đầu ca, không nút thử lại — công nhân chỉ biết tắt app mở lại.
  const [loiTrangThai, setLoiTrangThai] = useState<string | null>(null);
  // Chặn bấm đúp NGAY trong cùng nhịp (state `checking` chỉ có hiệu lực từ lần vẽ sau).
  const dangCham = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(() => {
    // Ngoài app: gửi vân tay trình duyệt để máy chủ áp luật K ngay ở trạng thái nút (null thì bỏ qua).
    (trongApp() || !appDangBat() ? Promise.resolve(null) : vanTayMay())
      .catch(() => null)
      .then((vt) => api.attendance.myStatus(token, vt))
      .then((st) => {
        if (!mounted.current) return;
        setStatus(st);
        setLoiTrangThai(null);
      })
      .catch((e: unknown) => {
        if (!mounted.current) return;
        // GIỮ trạng thái cũ (nếu có) — chỉ báo lỗi kèm nút Thử lại.
        setLoiTrangThai(e instanceof ApiError ? e.message : "Không đọc được trạng thái chấm công.");
      });
    api.attendance
      .myLogs(token)
      .then((r) => setLogs(r.items))
      .catch(() => setLogs([]));
  }, [token]);
  useEffect(() => {
    load();
  }, [load]);
  useKhiTickDoi(eventTick, load);

  // Clock live update
  useEffect(() => {
    const updateTime = () => {
      const d = new Date();
      setClockTime(
        d.toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" }),
      );
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  // Vòng geofence "sống": lấy GPS + dry-run tới server (không ghi log) để biết trong/ngoài vùng.
  const xemTruoc = useCallback(
    (pos: GeolocationPosition) =>
      api.attendance.preview(token, pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy),
    [token],
  );
  const refreshPreview = useCallback(async () => {
    setLocating(true);
    setGeoErr(null);
    try {
      const mau = await boDo.lay(xemTruoc);
      if (mau.gpsGia) throw new Error(LOI_GPS_GIA);
      const p = mau.preview ?? (await xemTruoc(mau.pos));
      if (mounted.current) setPreview(p);
    } catch (e) {
      // Lượt dò bị tắt do rời màn / ẩn trang không phải lỗi định vị.
      const daDung = (e as { code?: string } | null)?.code === "DA_DUNG";
      if (mounted.current && !daDung) setGeoErr(geoErrText(e));
    } finally {
      if (mounted.current) setLocating(false);
    }
  }, [xemTruoc]);
  // Người dùng tự bấm cập nhật / thử lại: bỏ mẫu nhớ, dò mới.
  const doLai = useCallback(() => {
    boDo.quen();
    void refreshPreview();
  }, [refreshPreview]);
  const chanBoiMay = !!status && !status.can_check && !!status.may_cham && chanVayMay(status.may_cham);
  // Dò lại cả khi lượt kế tiếp đổi (vừa chấm xong). Lượt kế tiếp bị chặn (vd đã ra ca, không phiếu
  // tăng ca) thì KHÔNG dò: máy chủ từ chối preview ⇒ hộp lỗi đỏ lặp lại đúng lý do ở băng vàng.
  const canDo = !!(status?.has_employee && (status.can_check || chanBoiMay) && status.locations_configured);
  useEffect(() => {
    // Chặn chỉ vì máy chưa duyệt: máy chủ vẫn trả preview, nên vẫn dò để radar nói đúng trong/ngoài vùng.
    // Vừa chấm xong thì mẫu còn mới ⇒ chỉ hỏi lại máy chủ, không bật GPS lần nữa.
    if (canDo) refreshPreview();
  }, [
    status?.has_employee,
    status?.can_check,
    chanBoiMay,
    status?.locations_configured,
    status?.next_action,
    refreshPreview,
  ]);

  // Rời màn hay ẩn trang thì tắt GPS; mở lại thì dò mới. Đang chờ vị trí để chấm thì để nó chạy nốt
  // (tự dừng sau tối đa 20 giây) — người ta đã bấm rồi.
  useEffect(() => {
    let daAn = false;
    const doiHien = () => {
      if (dangCham.current) return;
      if (document.visibilityState === "hidden") {
        daAn = true;
        boDo.dung();
      } else if (daAn) {
        daAn = false;
        boDo.quen();
        if (canDo) void refreshPreview();
      }
    };
    document.addEventListener("visibilitychange", doiHien);
    return () => document.removeEventListener("visibilitychange", doiHien);
  }, [canDo, refreshPreview]);
  useEffect(
    () => () => {
      if (!dangCham.current) boDo.dung();
    },
    [],
  );

  // Màn đã yên mới nạp bộ dò mặt (wasm vài MB), để lúc bấm chấm là có sẵn.
  const canDoMat = coAnh && coQuyenGhi && !!status?.has_employee;
  useEffect(() => {
    if (!canDoMat) return;
    const hen = setTimeout(() => void napDoMat(), 1500);
    return () => clearTimeout(hen);
  }, [canDoMat]);

  // Đồng hồ LIVE khi đang trong ca (lần chấm gần nhất là VÀO → next_action = "out").
  useEffect(() => {
    if (status?.next_action !== "out") return;
    const t = setInterval(() => setNowTick(Date.now()), 1000);
    return () => clearInterval(t);
  }, [status?.next_action]);

  async function doCheck(bypassConfirm = false) {
    if (!status?.can_check) {
      setGeoErr(status?.check_block_reason ?? "Hiện chưa thể chấm công.");
      return;
    }
    const isOut = status?.next_action === "out";
    if (coAnh) {
      // Bước xem ảnh đã là bước xác nhận ⇒ không hỏi "kết thúc ca" nữa.
      if (dangCham.current) return;
      setResult(null);
      setGeoErr(null);
      const chieu = isOut ? "ra" : "vào";
      setManChup({
        camera: moCamera(), // phải gọi ngay trong lần bấm này (iPhone)
        luot: isOut ? "out" : "in",
        tieuDe: status.ot_mode ? `Chấm ${chieu} tăng ca` : `Chấm ${chieu}`,
      });
      // Mẫu đã cũ thì dò ngay trong lúc người ta chụp.
      if (!boDo.conMoi()) void refreshPreview();
      return;
    }
    if (isOut && !bypassConfirm) {
      setShowConfirmOut(true);
      // Mẫu đã cũ thì dò ngay lúc hộp mở, bấm đồng ý là có sẵn vị trí.
      if (!boDo.conMoi()) void refreshPreview();
      return;
    }
    setShowConfirmOut(false);
    await guiLuot(isOut ? "out" : "in");
  }

  /** Gửi một lượt chấm. Đang mở màn chụp (`coMan`): ghi được thì trả `ChamXong` để chính màn đó hiện
   *  tick và giờ; không tới được máy chủ thì NÉM lỗi để màn giữ ảnh; còn lại đóng màn và báo ngay trên
   *  màn chấm công. */
  async function guiLuot(luot: "in" | "out", coMan = false, anh: string | null = null): Promise<ChamXong | void> {
    if (dangCham.current) return;
    dangCham.current = true;
    setChecking(true);
    setResult(null);
    setGeoErr(null);
    try {
      // Mẫu còn mới (30 giây) thì dùng lại, đứng ở màn chụp lâu hơn thì dò mới.
      const { pos, gpsGia } = await boDo.lay(xemTruoc);
      const res = await api.attendance.check(
        token,
        pos.coords.latitude,
        pos.coords.longitude,
        pos.coords.accuracy,
        await vanTayMay(),
        luot,
        anh ? { gpsGia, anh } : { gpsGia },
      );
      if (res.may_cho_duyet) {
        // Máy này vừa tự gửi yêu cầu duyệt (lượt chấm bị giữ): toast cảnh báo đúng lời máy chủ, dòng máy sang "chờ duyệt".
        setManChup(null);
        phatToast(res.message, "warn");
        load();
        return;
      }
      if (coMan && res.success && res.log) {
        load();
        return {
          chu: `Đã chấm ${res.check_type === "in" ? "vào" : "ra"}${res.ot_mode ? " tăng ca" : ""}`,
          gio: gioPhut(res.log.checked_at),
          noi: res.nearest_location?.name ?? null,
        };
      }
      setManChup(null);
      setResult(res);
      load();
      if (!res.success) doLai(); // chấm hụt (ngoài vùng) → dò mới, vẽ lại vòng geofence
    } catch (e) {
      boDo.quen(); // lượt hỏng (vd vị trí giả) thì lần bấm sau lấy mẫu mới
      // Lỗi từ MÁY CHỦ / mạng (không phải lỗi GPS): lượt chấm có thể ĐÃ GHI mà phản hồi rớt. Nạp
      // lại trạng thái để nút đổi đúng VÀO/RA — không thì người ta bấm lại "CHẤM VÀO" trong khi
      // máy chủ đã ghi VÀO (máy chủ chống trùng 90 giây, nhưng nút vẫn phải nói thật).
      if (e instanceof ApiError) load();
      if (coMan && e instanceof ApiError && (e.isNetwork || e.status >= 500)) throw e;
      setManChup(null);
      setGeoErr(geoErrText(e));
    } finally {
      dangCham.current = false;
      setChecking(false);
    }
  }

  async function setPointHere() {
    if (dangCham.current) return;
    dangCham.current = true;
    setChecking(true);
    setResult(null);
    setGeoErr(null);
    try {
      const vt = await boDo.doMoi(); // đặt tâm: luôn dò mới, không dùng mẫu nhớ
      const gpsGia = vt.gpsGia;
      const pos = kiemSaiSoDatDiem(
        vt.pos,
        "Bật Vị trí chính xác cho trình duyệt, ra chỗ thoáng rồi thử lại, hoặc nhờ HCNS đặt điểm trên bản đồ.",
      );
      await api.attendance.createLocation(token, {
        name: "Điểm chấm công của tôi",
        latitude: Number(pos.coords.latitude.toFixed(7)),
        longitude: Number(pos.coords.longitude.toFixed(7)),
        radius_m: 150,
        is_active: true,
      });
      boDo.quen(); // vùng vừa đổi, bỏ kết quả trong/ngoài của mẫu cũ
      const res = await api.attendance.check(
        token,
        pos.coords.latitude,
        pos.coords.longitude,
        pos.coords.accuracy,
        await vanTayMay(),
        null,
        { gpsGia },
      );
      if (res.may_cho_duyet) {
        phatToast(res.message, "warn");
        load();
        return;
      }
      setResult(res);
      load();
    } catch (e) {
      setGeoErr(geoErrText(e));
      if (e instanceof ApiError) load();
    } finally {
      dangCham.current = false;
      setChecking(false);
    }
  }

  if (!status && loiTrangThai) {
    return <EmptyState trangThai="loi" loi={loiTrangThai} onThuLai={load} />;
  }
  if (!status) return <EmptyState trangThai="dang-tai" />;

  if (!status.has_employee) {
    return (
      <div className="banner banner--warn" style={{ marginTop: 12 }}>
        <span>Tài khoản của bạn chưa gắn hồ sơ nhân viên nên không thể tự chấm công. Liên hệ HCNS để nối tài khoản với hồ sơ.</span>
      </div>
    );
  }

  const isIn = status.next_action !== "out";
  // Lượt kế tiếp thuộc phiên TĂNG CA (đã ra ca chính + có phiếu duyệt) → đổi nhãn nút cho rõ.
  const otMode = !!status.ot_mode;
  const actionLabel = isIn
    ? otMode
      ? "CHẤM VÀO TĂNG CA"
      : "CHẤM VÀO"
    : otMode
      ? "CHẤM RA TĂNG CA"
      : "CHẤM RA";
  const outside = preview != null && !preview.within_range;
  const showTimer =
    status.next_action === "out" && status.last_check?.check_type === "in";
  // KHÔNG khoá vì đang dò: bấm lúc đó thì chờ chính lượt dò rồi chấm luôn.
  const btnDisabled =
    // Chưa được cấp ô Thao tác thì nút khoá luôn — máy chủ cũng chặn, đừng để bấm rồi ăn 403.
    !coQuyenGhi ||
    checking ||
    !status.can_check ||
    !status.locations_configured ||
    outside;

  // Dòng vị trí trên màn chụp: lấy từ lượt dò đang có, không dò thêm.
  const viTriMan: ViTriTrenMan = locating
    ? { chu: "Đang tìm vị trí…", sac: "cho" }
    : geoErr
      ? { chu: "Chưa lấy được vị trí", sac: "ngoai" }
      : !preview
        ? { chu: "Đang tìm vị trí…", sac: "cho" }
        : preview.within_range
          ? { chu: preview.nearest_name ? `Trong vùng ${preview.nearest_name}` : "Trong vùng chấm công", sac: "trong" }
          : preview.vi_tri_gan_dung
            ? { chu: "Vị trí chưa đủ chính xác", sac: "ngoai" }
            : {
                chu: preview.meters_out != null ? `Ngoài vùng, còn cách ${khoangCach(preview.meters_out)}` : "Ngoài vùng",
                sac: "ngoai",
              };
  const lanGanNhat = status.last_check && !daCoTrongHomNay(status) ? status.last_check : null;

  function getShiftProgress(start: string, end: string, now: number): number {
    try {
      const todayStr = homNayVN();
      const startMs = new Date(`${todayStr}T${start}:00`).getTime();
      let endMs = new Date(`${todayStr}T${end}:00`).getTime();
      if (endMs < startMs) {
        endMs += 24 * 60 * 60 * 1000;
      }
      const total = endMs - startMs;
      if (total <= 0) return 0;
      const elapsed = now - startMs;
      return Math.min(100, Math.max(0, Math.round((elapsed / total) * 100)));
    } catch {
      return 0;
    }
  }

  const clockParts = clockTime.split(":");
  const clockH = clockParts[0] || "00";
  const clockM = clockParts[1] || "00";
  const clockS = clockParts[2] || "00";

  return (
    <div className="cc-checkin-hero-wrapper">
      {loiTrangThai && (
        <div className="banner banner--error" role="alert">
          <span>Trạng thái chấm công có thể chưa mới nhất: {loiTrangThai}</span>
          <button type="button" className="btn btn--ghost" onClick={load}>
            Thử lại
          </button>
        </div>
      )}
      {/* 1. Executive Hero Header Banner */}
      <div className="cc-checkin-hero-header">
        <div className="cc-checkin-user-profile">
          {status.employee_name && (
            <div className={`cc-employee-avatar ${status.next_action === "out" ? "is-working" : "is-off"}`}>
              {status.employee_name
                .split(" ")
                .filter(Boolean)
                .map((n) => n[0])
                .slice(-2)
                .join("")
                .toUpperCase()}
            </div>
          )}
          <div className="cc-checkin-user-info">
            <div className="cc-checkin-user-name">
              <h3>{status.employee_name}</h3>
              <span className={`cc-status-dot-pill ${status.next_action === "out" ? "is-working" : "is-off"}`}>
                <span className={`cc-status-indicator-dot ${status.next_action === "out" ? "is-working" : "is-off"}`} />
                {status.next_action === "out" ? "Đang trong ca" : "Chưa vào ca"}
              </span>
            </div>
            {lanGanNhat && (
              <div className="cc-employee-sub-chip">
                <Clock size={12} style={{ flexShrink: 0 }} />
                <span>
                  {`Lần gần nhất: Chấm ${lanGanNhat.check_type === "in" ? "VÀO" : "RA"} lúc ${fmtDateTime(lanGanNhat.checked_at)}`}
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Live OLED Digital Clock & Shift Status Widget */}
        <div className="cc-checkin-clock-banner">
          <div className="cc-live-clock cc-live-clock-compact">
            <span>{clockH}</span>
            <span className="cc-clock-colon">:</span>
            <span>{clockM}</span>
            <span className="cc-clock-colon">:</span>
            <span className="cc-clock-sec">{clockS}</span>
          </div>

          {status.shift && (
            <div className="cc-shift-tracker-compact">
              <div className="cc-shift-title">
                <Clock3 size={13} style={{ color: "var(--rust)" }} />
                <span>{tenCa(status.shift.name)} ({status.shift.start_time} - {status.shift.end_time})</span>
              </div>
              {showTimer && (
                <div className="cc-shift-elapsed-time">
                  <span>Thời gian làm:</span>
                  <span className="cc-shift-elapsed-so">{fmtElapsed(status.last_check?.checked_at, nowTick)}</span>
                </div>
              )}
              {showTimer && (
                <div className="cc-shift-progress-bg">
                  <div
                    className="cc-shift-progress-fill"
                    style={{
                      width: `${getShiftProgress(status.shift.start_time, status.shift.end_time, nowTick)}%`,
                    }}
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* 2. Dual-Column Grid Layout (60% Left / 40% Right) */}
      <div className="cc-checkin-grid-layout">
        {/* Left Column: 2D Radar Map Workspace */}
        <div className="cc-checkin-left-col">
          {status.locations_configured ? (
            <GpsRadarMap2D
              nearestName={preview?.nearest_name ?? null}
              radiusM={preview?.radius_m ?? 150}
              distanceM={preview?.distance_m ?? null}
              metersOut={preview?.meters_out ?? null}
              withinRange={!!preview?.within_range}
              locating={locating}
              onRefresh={doLai}
            />
          ) : (
            <div className="cc-radar-map-2d-card cc-radar-map-2d-card--trong" style={{ padding: 40, textAlign: "center" }}>
              <p className="cc-note">Bản đồ hiện khi đã có điểm chấm công.</p>
            </div>
          )}
        </div>

        {/* Right Column: Punch Action Center */}
        <div className="cc-checkin-right-col">
          <div className="cc-punch-card">
            <div className="cc-punch-card-header">
              <span className="cc-punch-card-title">Trung tâm Chấm công</span>
              <span className={`cc-type-badge ${!preview ? "cc-type-badge--chua-ro" : preview.within_range ? "cc-type-badge--paid" : "cc-type-badge--unpaid"}`}>
                {!preview ? (
                  "Chưa rõ vị trí"
                ) : preview.within_range ? (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <CheckCircle2 size={13} /> Trong vùng
                  </span>
                ) : (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <XCircle size={13} /> Ngoài vùng
                  </span>
                )}
              </span>
            </div>

            {/* Lỗi định vị và kết quả lượt chấm đứng NGAY TRÊN nút chấm: người dùng đang nhìn nút, không phải
                cuộn xuống đáy thẻ mới thấy (chủ dự án góp ý 06/12/2026 trên điện thoại). */}
            {geoErr && (
              <div className="banner banner--error cc-tb-cham" role="alert">
                <span className="cc-tb-cham__chu">{geoErr}</span>
                <span className="cc-tb-cham__nut">
                  {loiCanTaiApp(geoErr) && <NutTaiApp />}
                  <button type="button" className="btn btn--ghost" onClick={doLai} disabled={locating}>
                    <RefreshCw size={12} className={locating ? "cc-animate-spin" : ""} /> Thử lại
                  </button>
                </span>
              </div>
            )}
            {result && (
              <div className={`banner ${result.success ? "banner--success" : "banner--warn"} cc-tb-cham`} role="status">
                <span className="cc-tb-cham__chu">{result.message}</span>
              </div>
            )}

            {/* Glow Pulsing Radar Button */}
            <div className="cc-radar-container">
              {!btnDisabled && (
                <div className={`cc-radar-wave ${isIn ? "cc-radar-wave--in" : "cc-radar-wave--out"}`} />
              )}
              {!btnDisabled && (
                <div className={`cc-radar-wave ${isIn ? "cc-radar-wave--in" : "cc-radar-wave--out"}`} />
              )}
              <button
                className={`cc-radar-btn ${outside ? "cc-radar-btn--locked" : isIn ? "cc-radar-btn--in" : "cc-radar-btn--out"}`}
                onClick={() => doCheck()}
                disabled={btnDisabled}
              >
                <span className="cc-radar-btn-icon">
                  {checking || locating ? (
                    <RefreshCw className="cc-animate-spin" size={24} />
                  ) : !status.can_check || outside ? (
                    <Lock size={24} />
                  ) : (
                    <UserCheck size={24} />
                  )}
                </span>
                <span className="cc-radar-btn-chu">
                  {checking
                    ? "Đang chấm…"
                    : !status.can_check
                    ? chanBoiMay
                      ? "MÁY CHƯA ĐƯỢC DUYỆT"
                      : otMode
                      ? "ĐÃ RA CA" // đã ra ca chính, chưa/không được vào tăng ca — lý do ở băng vàng
                      : "CHƯA ĐẾN GIỜ CHẤM"
                    : actionLabel}
                </span>
              </button>
            </div>

            {/* Vì sao nút đang khoá: đứng sát ngay dưới nút. */}
            <div className="cc-duoi-nut">
              {status.check_block_reason && (
                <div className="banner banner--warn cc-duoi-nut__chan">
                  <div className="cc-loi-cot">
                    <span>{status.check_block_reason}</span>
                    {loiCanTaiApp(status.check_block_reason) && <NutTaiApp />}
                  </div>
                </div>
              )}
              {!coQuyenGhi && (
                <div className="banner banner--warn cc-duoi-nut__chan">Tài khoản của bạn chưa được cấp quyền chấm công.</div>
              )}
              {!status.locations_configured && (
                <div className="banner banner--warn cc-duoi-nut__chan">Chưa có điểm chấm công, hãy liên hệ HCNS.</div>
              )}
              {outside && preview?.vi_tri_gan_dung && (
                <div className="cc-outside-hint-box">
                  <AlertTriangle size={14} style={{ color: "var(--signal)", flexShrink: 0 }} />
                  <span>{preview.message}</span>
                </div>
              )}
              {outside && preview?.meters_out != null && (
                <div className="cc-outside-hint-box">
                  <AlertTriangle size={14} style={{ color: "var(--signal)", flexShrink: 0 }} />
                  <span>Hãy di chuyển lại gần xưởng thêm {khoangCach(preview.meters_out)} để mở khóa nút chấm công.</span>
                </div>
              )}
              {status.may_cham && <DongMayCham token={token} may={status.may_cham} onDoi={load} onMo={onMoMay} />}
            </div>

            {/* Tóm tắt Công & Giờ làm Hôm nay */}
            <div className="cc-today-summary-card">
              <div className="cc-today-summary-header">
                <span className="cc-today-summary-title">Tóm tắt công hôm nay</span>
              </div>
              <div className="cc-today-metrics-grid">
                <div className="cc-today-metric-item">
                  <span className="cc-today-metric-label">VÀO ĐẦU</span>
                  <span className="cc-today-metric-val">
                    {status.today?.first_in ? (
                      <span style={{ color: "var(--moss)", display: "inline-flex", alignItems: "center", gap: 4 }}>
                        <LogIn size={13} /> {status.today.first_in}
                      </span>
                    ) : (
                      <span style={{ color: "var(--ash-2)" }}>—</span>
                    )}
                  </span>
                </div>
                <div className="cc-today-metric-item">
                  <span className="cc-today-metric-label">RA CUỐI</span>
                  <span className="cc-today-metric-val">
                    {status.today?.last_out ? (
                      <span style={{ color: "var(--rust)", display: "inline-flex", alignItems: "center", gap: 4 }}>
                        <LogOut size={13} /> {status.today.last_out}
                      </span>
                    ) : (
                      <span style={{ color: "var(--ash-2)" }}>—</span>
                    )}
                  </span>
                </div>
                <div className="cc-today-metric-item">
                  {/* Số công máy chủ đã TÍNH từ các lượt chấm hôm nay theo ca — không phải con số "dự kiến".
                      Chưa chấm RA ca chính thì máy chủ trả 0 ⇒ hiện "chưa tính", đừng in "0 công" như thể
                      cả ngày làm không được công nào (dòng lý do bên dưới đã nói vì sao). */}
                  <span className="cc-today-metric-label">CÔNG ĐÃ TÍNH</span>
                  <span className="cc-today-metric-val" style={{ color: "var(--ink)" }}>
                    {status.today?.cong == null ? (
                      "—"
                    ) : !status.today.last_out ? (
                      <span style={{ color: "var(--ash-2)" }}>chưa tính</span>
                    ) : (
                      `${status.today.cong} công`
                    )}
                  </span>
                </div>
              </div>
              {status.today?.reason && (
                <div className="cc-today-reason-note">
                  <Info size={13} style={{ flexShrink: 0, color: "var(--ash)" }} />
                  <span>{status.today.reason}</span>
                </div>
              )}
            </div>

            {/* Quick Action Shortcuts Strip */}
            <div className="cc-shortcuts-strip">
              <button className="cc-shortcut-btn" onClick={() => setShowHistory(true)}>
                <ClipboardList size={14} />
                <span>Lịch sử chấm công</span>
              </button>

              {navigate && (
                <button className="cc-shortcut-btn" onClick={() => navigate("nghi-phep")}>
                  <Coffee size={14} />
                  <span>Đăng ký nghỉ phép</span>
                </button>
              )}
            </div>

            {canDatDiem &&
              (!status.locations_configured ||
                (result != null && !result.within_range && !result.vi_tri_gan_dung)) && (
                <div className="cc-setup" style={{ width: "100%", marginTop: 12 }}>
                  <button
                    className="btn btn--ghost cc-setup__btn"
                    onClick={setPointHere}
                    disabled={checking}
                    style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
                  >
                    <MapPin size={14} /> Đặt điểm chấm công tại đây
                  </button>
                  <p className="cc-note">
                    Tạo điểm chấm công mới tại tọa độ hiện tại (bán kính 150m) để
                    chấm ngay.
                  </p>
                </div>
              )}
          </div>
        </div>
      </div>

      {manChup && (
        <ChupMatModal
          tieuDe={manChup.tieuDe}
          viTri={viTriMan}
          camera={manChup.camera}
          onChamCong={(anh) => guiLuot(manChup.luot, true, anh)}
          onSoMat={(anh, tinHieu) => api.attendance.soMat(token, anh, tinHieu).then((r) => r.ket_qua)}
          onDong={() => setManChup(null)}
        />
      )}

      {showHistory && (
        <MyHistoryModal logs={logs} onClose={() => setShowHistory(false)} />
      )}

      {showConfirmOut && (
        <div className="ns-modal" role="dialog" aria-modal="true">
          <div
            className="ns-modal__box cc-confirm-box"
            style={{ maxWidth: "420px" }}
          >
            <header className="ns-modal__head">
              <h2
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                  margin: 0,
                }}
              >
                {otMode ? "Xác nhận kết thúc tăng ca" : "Xác nhận kết thúc ca"}
              </h2>
              <button
                className="ns-modal__x"
                onClick={() => setShowConfirmOut(false)}
              >
                ×
              </button>
            </header>
            <div
              className="ns-modal__body"
              style={{ textAlign: "center", padding: "28px 20px" }}
            >
              <div className="cc-confirm-icon-wrap">
                <LogOut size={32} />
              </div>
              <p
                style={{
                  fontSize: "16px",
                  fontWeight: "var(--fw-bold)",
                  color: "var(--ink)",
                  margin: "20px 0 8px 0",
                }}
              >
                {otMode ? "Bạn sắp chấm RA TĂNG CA" : "Bạn sắp chấm RA"}
              </p>
              <p
                style={{
                  fontSize: "13px",
                  color: "var(--ash)",
                  lineHeight: "1.5",
                  margin: 0,
                }}
              >
                {otMode
                  ? "Hành động này sẽ ghi nhận giờ kết thúc phiên tăng ca của bạn. Giờ tăng ca được trả theo thực tế bạn chấm ra (trong khung phiếu đã duyệt)."
                  : "Hành động này sẽ ghi nhận giờ kết thúc ca làm việc của bạn. Bạn chắc chắn muốn kết thúc ca chứ?"}
              </p>
            </div>
            <footer
              className="ns-modal__foot"
              style={{
                display: "flex",
                gap: "12px",
                justifyContent: "flex-end",
              }}
            >
              <button
                className="btn btn--ghost"
                style={{ flex: 1 }}
                onClick={() => setShowConfirmOut(false)}
              >
                Hủy
              </button>
              <button
                className="btn btn--primary"
                style={{
                  flex: 1,
                  background: "var(--signal)",
                  borderColor: "var(--signal)",
                  color: "#fff",
                }}
                onClick={() => doCheck(true)}
              >
                {otMode ? "Đồng ý (RA TĂNG CA)" : "Đồng ý (RA)"}
              </button>
            </footer>
          </div>
        </div>
      )}
    </div>
  );
}
