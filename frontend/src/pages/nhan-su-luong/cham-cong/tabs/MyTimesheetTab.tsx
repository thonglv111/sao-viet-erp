// Tab Công của tôi (tách từ pages/ChamCongPage.tsx).
import { useCallback, useEffect, useState } from "react";
import {
  api,
  type AdjustQuota,
  type AdjustRequest,
  type Timesheet,
  type ShiftChange,
} from "../../../../api/client";
import { ChevronLeft, ChevronRight, Info } from "lucide-react";
import { EmptyState } from "../../../../components/EmptyState";
import { MonthPicker } from "../../../../components/MonthPicker";
import { statusBadge } from "../components/badges";
import { RequestAdjustModal } from "../modals/RequestAdjustModal";
import { HE_SO_NGAY_MAC_DINH } from "../shared/constants";
import { docONgay, fmtDateTime, fmtDateVN, soCong } from "../shared/helpers";
import { useLaDienThoai } from "../../../../utils/dienThoai";
import { useKhiTickDoi } from "../../../../hooks/useKhiTickDoi";
import { fmtDateISO } from "../../../../utils/format";
import { gioCuaDon } from "./gioCuaDon";

// --- Tab: Công của tôi (self-service timesheet) -----------------------------

type NgayCong = Timesheet["rows"][number]["days"][string];

/** Ký hiệu một-hai chữ trên ô lịch điện thoại: số công nếu có đi làm, không thì loại ngày nghỉ. */
function kyHieuNgan(day: NgayCong | undefined): string {
  if (!day) return "";
  if (day.first_in || day.last_out) return day.cong != null ? String(soCong(day.cong)) : "✓";
  if (day.holiday) return "Lễ";
  if (day.leave) return day.leave_paid ? "P" : "KL";
  if (day.planned_off) return "Nghỉ";
  if (day.khong_cham) return "✕";
  return "";
}

const THU = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];

/** Thẻ chi tiết NGÀY ĐANG CHỌN dưới lịch — chỉ điện thoại. Cùng dữ liệu `docONgay` với ô lịch máy lớn. */
function ChiTietNgay({
  ngay, thang, nam, day, o, chuaToi, onXinChinh,
}: {
  ngay: number;
  thang: number;
  nam: number;
  day: NgayCong | undefined;
  o: ReturnType<typeof docONgay>;
  chuaToi: boolean;
  onXinChinh: () => void;
}) {
  const thu = THU[new Date(nam, thang - 1, ngay).getDay()];
  return (
    <div className="cc-ngay-the">
      <div className="cc-ngay-the__dau">
        <strong>
          {thu}, {String(ngay).padStart(2, "0")}/{String(thang).padStart(2, "0")}/{nam}
        </strong>
        <span className="cc-month-cell__pills">
          {o.pills.map((p) => (
            <span key={p.text} className={`cc-badge-pill cc-badge-pill--cell cc-badge-pill--${p.tone}`}>
              {p.text}
            </span>
          ))}
        </span>
      </div>
      <dl className="cc-ngay-the__ds">
        <div><dt>Ca</dt><dd>{o.caLabel || "—"}</dd></div>
        <div><dt>Giờ vào – ra</dt><dd>{o.timeRange || "—"}</dd></div>
        <div>
          <dt>Công</dt>
          <dd>
            {o.statusLabel || (chuaToi ? "Chưa tới" : "Không có lượt chấm")}
            {o.gain && <span className={o.gainClass}> {o.gain}</span>}
          </dd>
        </div>
        {(day?.late || day?.early) && (
          <div>
            <dt>Ghi chú</dt>
            <dd className="cc-ngay-the__canh">
              {[day?.late && "Đi muộn", day?.early && "Về sớm"].filter(Boolean).join(" · ")}
            </dd>
          </div>
        )}
        {day?.ot_minutes ? (
          <div><dt>Tăng ca</dt><dd>{day.ot_minutes} phút</dd></div>
        ) : null}
      </dl>
      {!chuaToi && (
        <button type="button" className="btn btn--ghost cc-ngay-the__nut" onClick={onXinChinh}>
          Xin chỉnh công ngày này
        </button>
      )}
    </div>
  );
}

export function MyTimesheetTab({ token, eventTick = 0, onMoDon, thangMo, navSeq }: {
  token: string;
  /** Mở từ một tin (ngày công bị thu hồi…): tháng "YYYY-MM" cần xem. */
  thangMo?: string;
  navSeq?: number;
  eventTick?: number;
  onMoDon: (id: number) => void;
}) {
  const [ym, setYm] = useState(() => {
    if (thangMo) return thangMo;
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  });
  const [data, setData] = useState<Timesheet | null>(null);
  const [loading, setLoading] = useState(true);
  const [reqs, setReqs] = useState<AdjustRequest[]>([]);
  const [quota, setQuota] = useState<AdjustQuota | null>(null);
  const [reqDate, setReqDate] = useState<string | null>(null); // ngày đang xin chỉnh (mở modal)
  const [year, month] = ym.split("-").map(Number);
  useEffect(() => {
    if (thangMo) setYm(thangMo);
  }, [thangMo, navSeq]);
  // Điện thoại: lịch 7 cột chỉ đủ chỗ cho số ngày + số công ⇒ chạm ô là CHỌN ngày, chi tiết ngày
  // hiện ở thẻ dưới lịch (kèm nút xin chỉnh công). Máy lớn giữ nếp cũ: chạm ô là mở form xin chỉnh.
  const laDT = useLaDienThoai();
  const [chonNgay, setChonNgay] = useState<number | null>(null);
  useEffect(() => setChonNgay(null), [ym]);

  const taiBieuCong = useCallback((im = false) => {
    if (!im) setLoading(true);
    api.attendance
      .myTimesheet(token, year, month)
      .then(setData)
      .catch(() => { if (!im) setData(null); })
      .finally(() => setLoading(false));
  }, [token, year, month]);

  useEffect(() => {
    taiBieuCong();
  }, [taiBieuCong]);

  const loadReqs = useCallback(() => {
    api.attendance
      .myAdjustRequests(token)
      .then((r) => {
        setReqs(r.items);
        setQuota(r.quota ?? null);
      })
      .catch(() => {
        setReqs([]);
        setQuota(null);
      });
  }, [token]);
  useEffect(() => {
    loadReqs();
  }, [loadReqs]);
  // Đơn được duyệt, từ chối hay rút thì danh sách và lịch công tự nạp lại.
  useKhiTickDoi(eventTick, () => {
    loadReqs();
    taiBieuCong(true);
  });

  // Hộp thư "ca của tôi vừa bị đổi" — CHỈ tin CHƯA ĐỌC.
  //
  // Mở màn = đánh dấu đã đọc (badge về 0) nhưng khối vẫn HIỆN hết lượt này, để người ta kịp
  // đọc; lần vào sau mới hết. Lấy cả tin đã đọc thì khối bám đầu màn vĩnh viễn — lỗi đã gặp.
  // Dài thì gập lại: 50 thông báo mà đổ hết ra là đẩy bảng công xuống dưới màn hình.
  const [shiftMsgs, setShiftMsgs] = useState<ShiftChange[]>([]);
  const [msgsOpen, setMsgsOpen] = useState(false);   // mở rộng xem hết
  const [msgsHidden, setMsgsHidden] = useState(false);
  useEffect(() => {
    let alive = true;
    api.attendance
      .myShiftChanges(token, { unseen: true })
      .then((r) => {
        if (!alive) return;
        setShiftMsgs(r.items);
        if (r.items.length > 0) {
          void api.attendance.markShiftChangesSeen(token).catch(() => {});
        }
      })
      .catch(() => alive && setShiftMsgs([]));
    return () => {
      alive = false;
    };
  }, [token]);
  const MSG_PREVIEW = 3;
  const msgsShown = msgsOpen ? shiftMsgs : shiftMsgs.slice(0, MSG_PREVIEW);

  // Ngày CHƯA TỚI không xin chỉnh công được — đơn này nghĩa là "tôi quên chấm hôm đó", không ai
  // quên một ngày chưa xảy ra. Backend đã chặn (`_require_not_future`); ở đây chặn trước để khỏi
  // mời người ta bấm rồi mới báo đỏ.
  const homNay = new Date();
  homNay.setHours(0, 0, 0, 0);
  function laTuongLai(dayNum: number) {
    return new Date(year, month - 1, dayNum) > homNay;
  }

  function openReq(dayNum: number) {
    if (laTuongLai(dayNum)) return;
    setReqDate(
      `${year}-${String(month).padStart(2, "0")}-${String(dayNum).padStart(2, "0")}`,
    );
  }

  function shiftMonth(offset: number) {
    const [curY, curM] = ym.split("-").map(Number);
    const d = new Date(curY, curM - 1 + offset, 1);
    setYm(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
  }

  const row = data?.rows[0] ?? null;
  const laThangNay = homNay.getFullYear() === year && homNay.getMonth() + 1 === month;
  const ngayXem = chonNgay ?? (laThangNay ? homNay.getDate() : null);
  // Hệ số quy đổi công lễ / nghỉ tuần — LẤY TỪ MÁY CHỦ (khai ở Cấu hình lương), không viết cứng.
  const heSoNgay = data?.he_so_ngay ?? HE_SO_NGAY_MAC_DINH;

  // Build calendar matrix cells
  const startOffset = (new Date(year, month - 1, 1).getDay() + 6) % 7; // Mon=0..Sun=6
  const calendarCells: (number | null)[] = [];
  for (let i = 0; i < startOffset; i++) {
    calendarCells.push(null);
  }
  if (data) {
    for (let d = 1; d <= data.days_in_month; d++) {
      calendarCells.push(d);
    }
  }

  return (
    <div>
      {/* Ca bị quản lý đổi — người lao động phải biết, không phải tự phát hiện lúc tới xưởng. */}
      {shiftMsgs.length > 0 && !msgsHidden && (
        <div className="cc-myshift">
          <div className="cc-myshift__bar">
            <span className="cc-myshift__head">
              🔔 Ca làm việc của bạn vừa được thay đổi
              {shiftMsgs.length > 1 && ` (${shiftMsgs.length})`}
            </span>
            <button
              type="button"
              className="cc-myshift__x"
              onClick={() => setMsgsHidden(true)}
              aria-label="Ẩn thông báo"
              title="Đã đọc, ẩn đi"
            >
              ×
            </button>
          </div>
          <ul className={`cc-myshift__list${msgsOpen ? " is-open" : ""}`}>
            {msgsShown.map((m) => (
              <li key={m.id}>
                Ca làm việc ngày <b>{fmtDateVN(m.apply_date)}</b>
                {m.kind === "base" && " (và các ngày sau)"} của bạn đã được thay đổi từ{" "}
                <b>{m.is_off_before ? "Nghỉ theo lịch" : (m.shift_name_before ?? "không có ca")}</b>{" "}
                sang{" "}
                <b>{m.is_off_after ? "Nghỉ theo lịch" : (m.shift_name_after ?? "không có ca")}</b>
                {m.actor_name && <> bởi <b>{m.actor_name}</b></>}.
                <em>{fmtDateTime(m.created_at)}</em>
              </li>
            ))}
          </ul>
          {shiftMsgs.length > MSG_PREVIEW && (
            <button
              type="button"
              className="cc-myshift__more"
              onClick={() => setMsgsOpen((o) => !o)}
            >
              {msgsOpen
                ? "Thu gọn"
                : `Xem thêm ${shiftMsgs.length - MSG_PREVIEW} thay đổi nữa`}
            </button>
          )}
        </div>
      )}
      <div className="cc-ts-toolbar-container">
        <div className="cc-month-navigator">
          <button
            className="cc-month-nav-btn"
            onClick={() => shiftMonth(-1)}
            title="Tháng trước"
          >
            <ChevronLeft size={16} />
          </button>
          <span className="cc-month-nav-label">
            Tháng {month} / {year}
          </span>
          <button
            className="cc-month-nav-btn"
            onClick={() => shiftMonth(1)}
            title="Tháng sau"
          >
            <ChevronRight size={16} />
          </button>
          <div className="cc-month-picker-wrapper" title="Chọn tháng nhanh">
            <MonthPicker
              className="cc-month-picker-trigger"
              value={ym}
              onChange={(v) => { if (v) setYm(v); }}
              ariaLabel="Chọn tháng nhanh"
            />
          </div>
        </div>

        <div className="cc-ts-info-group">
          <div className="cc-ts-legend">
            <span className="cc-ts-legend-title">Chú giải:</span>
            <span className="cc-badge-pill cc-badge-pill--primary">
              ✓ Đi làm
            </span>
            <span className="cc-badge-pill cc-badge-pill--orange">
              +OT Làm thêm
            </span>
            <span className="cc-badge-pill cc-badge-pill--purple">
              Nghỉ lễ/Phép
            </span>
            <span className="cc-badge-pill cc-badge-pill--red">
              ✕ Không chấm công
            </span>
          </div>

          <div className="cc-ts-tip">
            <Info size={13} style={{ color: "var(--rust)" }} />
            <span>Bấm vào ô ngày trên lịch để gửi yêu cầu chỉnh công.</span>
          </div>
        </div>
      </div>
      {loading && <EmptyState trangThai="dang-tai" inline />}
      {!loading && !data && (
        <EmptyState
          trangThai="loi"
          loi="Không tải được biểu công tháng này."
          onThuLai={() => taiBieuCong()}
          inline
        />
      )}
      {/* Có `data` mà không có hàng: từ 31/07/2026 backend luôn trả hàng của chính người đăng nhập
          (kể cả chưa chấm buổi nào) nên nhánh này gần như không còn xảy ra. Giữ làm lưới an toàn —
          màn trắng trơn không một lời nào là thứ tệ nhất. */}
      {!loading && data && !row && (
        <EmptyState
          icon="calendar"
          title="Tháng này bạn chưa có dữ liệu chấm công"
          sub="Bấm vào ô ngày trên lịch để gửi yêu cầu chỉnh công."
          inline
        />
      )}
      {!loading && row && data && (
        <div
          style={{
            background: "var(--canvas)",
            padding: "20px",
            borderRadius: "10px",
            border: "1px solid var(--rule-soft)",
            boxShadow: "var(--shadow-1)",
          }}
        >
          <h4 className="ns-section__title" style={{ marginTop: 0 }}>
            Lịch công của tôi ({month}/{year})
          </h4>
          {/* Lịch vẫn hiện đủ tháng — dòng này chỉ nói thêm cho khỏi hiểu nhầm là mất dữ liệu.
              Trước đây cả lịch bị thay bằng một câu "chưa có dữ liệu", nên người quên chấm không
              còn ô ngày nào để bấm xin chỉnh công. */}
          {row.total_days === 0 && (
            <p className="cc-note" style={{ marginBottom: 12 }}>
              Tháng này bạn chưa có lượt chấm công nào. Bấm vào ô ngày để gửi yêu cầu chỉnh công.
            </p>
          )}

          <div className="cc-month-grid">
            {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((w) => (
              <div
                key={w}
                style={{
                  textAlign: "center",
                  fontWeight: "bold",
                  fontSize: "12px",
                  paddingBottom: "8px",
                  color: "var(--ash)",
                }}
              >
                {w}
              </div>
            ))}
            {calendarCells.map((dayNum, idx) => {
              if (dayNum === null)
                return (
                  <div
                    key={`empty-${idx}`}
                    className="cc-month-cell cc-month-cell--empty"
                  />
                );
              const day = row.days[String(dayNum)];
              // Đọc ô qua `docONgay` — CHUNG với lịch NV bên màn HCNS, xem chú thích ở hàm đó.
              const o = docONgay(day, heSoNgay);
              let cellClass = "cc-month-cell" + o.variant;

              const currentDayOfWeek = new Date(
                year,
                month - 1,
                dayNum,
              ).getDay();
              const isWeekend =
                currentDayOfWeek === 0 || currentDayOfWeek === 6;
              if (!day && isWeekend) {
                cellClass += " cc-month-cell--weekend";
              }

              const chuaToi = laTuongLai(dayNum);
              return (
                <div
                  key={dayNum}
                  className={cellClass}
                  style={{
                    cursor: chuaToi ? "default" : "pointer",
                    opacity: chuaToi ? 0.5 : undefined,
                  }}
                  title={
                    chuaToi
                      ? "Ngày chưa tới — chỉ xin chỉnh công cho ngày đã qua hoặc hôm nay."
                      : "Bấm để gửi yêu cầu chỉnh công"
                  }
                  onClick={() => (laDT ? setChonNgay(dayNum) : openReq(dayNum))}
                  data-chon={laDT && ngayXem === dayNum ? "1" : undefined}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                    }}
                  >
                    <span className="cc-month-cell-num">{dayNum}</span>
                    {laDT && <span className="cc-month-cell__mini">{kyHieuNgan(day)}</span>}
                    <span className="cc-month-cell__pills">
                      {o.pills.map((p) => (
                        <span
                          key={p.text}
                          className={`cc-badge-pill cc-badge-pill--cell cc-badge-pill--${p.tone}`}
                          title={p.title}
                        >
                          {p.text}
                        </span>
                      ))}
                    </span>
                  </div>
                  {/* Tên CA của ngày (Phân ca tháng) — hiện DÙ có bấm hay không. Chủ hỏi
                      "điền ca từng ngày vào ô công". Bấm ô để đổi ca ở tab Khai ca. */}
                  {o.caLabel && (
                    <div className="cc-month-cell__ca" title={`Ca làm: ${o.caLabel}`}>
                      {o.caLabel}
                    </div>
                  )}
                  <div
                    style={{
                      fontSize: "12px",
                      fontWeight: 600,
                      color: "var(--ink)",
                      marginTop: "4px",
                    }}
                  >
                    {o.timeRange || "—"}
                  </div>
                  <div
                    style={{
                      fontSize: "12px",
                      color: "var(--ash)",
                      marginTop: "2px",
                      display: "flex",
                      // Dòng này dài hẳn ra từ 18/08/2026 ("Công: 1 → tính 4 công"), mà ô lịch
                      // chỉ rộng ~150px ở laptop ⇒ phải cho xuống dòng, không thì tràn ra ngoài.
                      flexWrap: "wrap",
                      gap: "2px",
                      justifyContent: "space-between",
                      width: "100%",
                    }}
                  >
                    <span>
                      {o.statusLabel}
                      {/* Chữ nằm THẲNG trên ô, không nhét vào tooltip: `title` của ô đã bị câu
                          "Bấm để gửi yêu cầu chỉnh công" chiếm, mà đây mới là thứ người ta cần
                          thấy ngay — "làm ngày lễ mà chỉ thấy Công: 1" chính là chỗ mất niềm tin. */}
                      {o.gain && <span className={o.gainClass}> {o.gain}</span>}
                    </span>
                    {day?.late && (
                      <span
                        style={{ color: "var(--signal)", fontWeight: "bold" }}
                      >
                        Muộn
                      </span>
                    )}
                    {day?.early && (
                      <span
                        style={{
                          color: "var(--amber-deep)",
                          fontWeight: "bold",
                        }}
                      >
                        Sớm
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
          {laDT && ngayXem != null && (
            <ChiTietNgay
              ngay={ngayXem}
              thang={month}
              nam={year}
              day={row.days[String(ngayXem)]}
              o={docONgay(row.days[String(ngayXem)], heSoNgay)}
              chuaToi={laTuongLai(ngayXem)}
              onXinChinh={() => openReq(ngayXem)}
            />
          )}
        </div>
      )}

      {reqs.length > 0 && (
        <div style={{ marginTop: 24 }}>
          <h4 className="ns-section__title" style={{ display: "flex", flexWrap: "wrap", columnGap: 20, rowGap: 4 }}>
            Yêu cầu chỉnh công đã gửi
            {quota && quota.limit > 0 && (
              <span
                className="cc-note"
                style={{ fontWeight: 400 }}
              >
                Tháng {quota.month}: {quota.used}/{quota.limit} ngày, còn{" "}
                {quota.remaining} lần
              </span>
            )}
          </h4>
          <div className="ns__tablewrap">
            <table className="ns__table">
              <thead>
                <tr>
                  <th>Ngày</th>
                  <th>Chấm</th>
                  <th>Giờ</th>
                  <th>Lý do</th>
                  <th>Trạng thái</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {reqs.map((r) => (
                  <tr key={r.id} className="cc-dong-mo" tabIndex={0} aria-label={`Mở yêu cầu ngày ${fmtDateISO(r.work_date)}`}
                    onClick={() => onMoDon(r.id)}
                    onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) onMoDon(r.id); }}>
                    <td>{fmtDateISO(r.work_date)}</td>
                    <td>{r.check_type === "in" ? "VÀO" : "RA"}</td>
                    <td>
                      {gioCuaDon(r).gio}
                      {gioCuaDon(r).homSau ? " (+1)" : ""}
                    </td>
                    <td>
                      {r.reason}
                      {r.decision_note && <div className="cc-decision-note-sub">{r.decision_note}</div>}
                    </td>
                    <td>{statusBadge(r.status)}</td>
                    <td>
                      {r.status === "pending" && (
                        <button
                          className="btn btn--ghost ns-danger"
                          style={{ padding: "2px 8px" }}
                          onClick={(e) => {
                            e.stopPropagation();
                            void api.attendance.cancelAdjustRequest(token, r.id).then(loadReqs);
                          }}
                        >
                          Hủy
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {reqDate && (
        <RequestAdjustModal
          token={token}
          date={reqDate}
          day={row?.days[String(Number(reqDate.slice(8)))]}
          quota={quota}
          onClose={() => setReqDate(null)}
          onSaved={() => {
            setReqDate(null);
            loadReqs();
          }}
        />
      )}
    </div>
  );
}
