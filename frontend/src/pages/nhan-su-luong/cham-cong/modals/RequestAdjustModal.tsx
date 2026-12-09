// Hộp Xin chỉnh công: nhân viên xin bù lượt chấm còn thiếu của một ngày.
import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { api, type AdjustQuota, type TimesheetDay } from "../../../../api/client";
import { ChonGio } from "../../../../components/ChonNgay";
import { ngayCoThu } from "../shared/nhanMat";
import "./xin-chinh-cong.css";

type Chieu = "in" | "out";
type Thieu = Chieu | "ca_hai";

const THIEU: { value: Thieu; chu: string }[] = [
  { value: "in", chu: "Chấm vào" },
  { value: "out", chu: "Chấm ra" },
  { value: "ca_hai", chu: "Cả hai" },
];
const LY_DO_NHANH = ["Quên chấm", "Điện thoại hết pin", "Không có mạng"];

const thuNgay = (ymd: string) => ngayCoThu(`${ymd}T00:00:00+07:00`);
function homSau(ymd: string): string {
  const [y, m, d] = ymd.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

/** Giờ có thể là sáng hôm sau (ca đêm, tăng ca qua nửa đêm) thì mới hỏi. */
const coTheHomSau = (chieu: Chieu, gio: string) => !!gio && gio < (chieu === "out" ? "12:00" : "06:00");

function daCham(day: TimesheetDay | undefined): string {
  const vao = day?.first_in;
  const ra = day?.last_out;
  if (vao && ra) return `Bạn đã chấm vào ${vao}, ra ${ra}.`;
  if (vao) return `Bạn đã chấm vào ${vao}, chưa chấm ra.`;
  if (ra) return `Bạn đã chấm ra ${ra}, chưa chấm vào.`;
  return "Ngày này bạn chưa có lượt chấm nào.";
}

export function RequestAdjustModal({
  token,
  date,
  day,
  quota,
  onClose,
  onSaved,
}: {
  token: string;
  /** "YYYY-MM-DD". */
  date: string;
  /** Ô công của ngày đó, để nói đã chấm gì và chọn sẵn lượt còn thiếu. */
  day?: TimesheetDay;
  quota: AdjustQuota | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [thieu, setThieu] = useState<Thieu>(() =>
    !day?.first_in && !day?.last_out ? "ca_hai" : day.first_in ? "out" : "in",
  );
  const [gio, setGio] = useState<Record<Chieu, string>>({ in: "", out: "" });
  // Ca đêm quên chấm ra 06:00 sáng: giờ thuộc NGÀY HÔM SAU của ngày công.
  const [sangHomSau, setSangHomSau] = useState(false);
  const [lyDo, setLyDo] = useState("");
  const [thieuLyDo, setThieuLyDo] = useState(false);
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  /** Xin cả hai mà lượt ra gửi lỗi: lượt vào đã gửi rồi, đóng hộp phải tải lại danh sách. */
  const daGuiMotNua = useRef(false);
  const oLyDo = useRef<HTMLTextAreaElement>(null);

  // Hạn mức đếm theo NGÀY CÔNG và là của THÁNG HIỆN TẠI; hộp mở được cho ngày thuộc tháng khác. Lệch tháng
  // thì im để máy chủ quyết, đừng khoá nhầm nút Gửi bằng số của tháng khác.
  const cungThang = !!quota && date.startsWith(`${quota.year}-${String(quota.month).padStart(2, "0")}-`);
  const daTinhLuot = cungThang && quota.days.includes(date);
  const hetLuot = cungThang && quota.limit > 0 && !daTinhLuot && quota.used >= quota.limit;
  const hanMuc =
    !cungThang || quota.limit === 0
      ? null
      : hetLuot
        ? `Tháng ${quota.month} bạn đã dùng hết ${quota.limit} ngày xin chỉnh công. Hủy một yêu cầu đang chờ, hoặc nhờ nhân sự chấm bù.`
        : daTinhLuot
          ? "Ngày này đã xin rồi, gửi thêm không mất lượt."
          : `Tháng ${quota.month} bạn còn xin được ${quota.remaining} ngày.`;

  const cacChieu: Chieu[] = thieu === "ca_hai" ? ["in", "out"] : [thieu];
  // Chỉ lượt cuối của ngày mới có thể rơi sang hôm sau.
  const chieuCuoi = cacChieu[cacChieu.length - 1];
  const hoiHomSau = coTheHomSau(chieuCuoi, gio[chieuCuoi]);

  const dong = () => (daGuiMotNua.current ? onSaved() : onClose());
  useEffect(() => {
    const phim = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented && !dangGui) dong();
    };
    document.addEventListener("keydown", phim);
    return () => document.removeEventListener("keydown", phim);
  });

  async function gui() {
    const chu = lyDo.trim();
    if (!chu) {
      setThieuLyDo(true);
      oLyDo.current?.focus();
      return;
    }
    setDangGui(true);
    setLoi(null);
    for (const chieu of cacChieu) {
      try {
        await api.attendance.createAdjustRequest(token, {
          date,
          check_type: chieu,
          suggested_time: gio[chieu] || null,
          suggested_next_day: chieu === chieuCuoi && hoiHomSau && sangHomSau,
          reason: chu,
        });
      } catch (e) {
        const vi = e instanceof Error ? e.message : "Không gửi được yêu cầu. Thử lại.";
        if (thieu === "ca_hai" && chieu === "out") {
          daGuiMotNua.current = true;
          setThieu("out");
          setLoi(`Đã gửi yêu cầu chấm vào. Yêu cầu chấm ra chưa gửi được: ${vi}`);
        } else setLoi(vi);
        setDangGui(false);
        return;
      }
    }
    onSaved();
  }

  return (
    <div className="ns-modal" role="dialog" aria-modal="true" aria-label="Xin chỉnh công">
      <div className="ns-modal__box xcc">
        <header className="ns-modal__head">
          <div className="xcc__dau">
            <h2>Xin chỉnh công</h2>
            <span>{thuNgay(date)}</span>
          </div>
          <button type="button" className="ns-modal__x" onClick={dong} disabled={dangGui} aria-label="Đóng">
            <X size={16} />
          </button>
        </header>

        <div className="ns-modal__body xcc__than">
          {loi && (
            <div className="banner banner--error" role="alert">
              {loi}
            </div>
          )}
          <p className="xcc__da-cham">{daCham(day)}</p>

          <fieldset className="xcc__o">
            <legend>Bạn thiếu lượt nào?</legend>
            <div className="xcc__chon">
              {THIEU.map((t) => (
                <button key={t.value} type="button" aria-pressed={thieu === t.value} onClick={() => setThieu(t.value)}>
                  {t.chu}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="xcc__o">
            <div className="xcc__gio">
              {cacChieu.map((c) => (
                <label key={c} className="ns-field">
                  <span>{c === "in" ? "Giờ vào" : "Giờ ra"}</span>
                  <ChonGio
                    value={gio[c]}
                    onChange={(v) => setGio((cu) => ({ ...cu, [c]: v }))}
                    aria-label={c === "in" ? "Giờ vào" : "Giờ ra"}
                  />
                </label>
              ))}
            </div>
            {hoiHomSau ? (
              <label className="xcc__hom-sau">
                <input type="checkbox" checked={sangHomSau} onChange={(e) => setSangHomSau(e.target.checked)} />
                <span>
                  {gio[chieuCuoi]} là sáng hôm sau, {thuNgay(homSau(date))}
                </span>
              </label>
            ) : (
              <p className="xcc__nho">Không nhớ giờ thì để trống.</p>
            )}
          </div>

          <div className="xcc__o">
            <label className="xcc__ly-do">
              <span>Lý do</span>
              <textarea
                ref={oLyDo}
                rows={2}
                maxLength={500}
                value={lyDo}
                aria-invalid={thieuLyDo}
                onChange={(e) => {
                  setLyDo(e.target.value);
                  setThieuLyDo(false);
                }}
              />
            </label>
            {thieuLyDo && (
              <p className="xcc__loi" role="alert">
                Bạn chưa ghi lý do.
              </p>
            )}
            <div className="xcc__nhanh">
              {LY_DO_NHANH.map((l) => (
                <button
                  key={l}
                  type="button"
                  onClick={() => {
                    setLyDo(l);
                    setThieuLyDo(false);
                  }}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>

          {hanMuc && <p className={hetLuot ? "xcc__het" : "xcc__nho"}>{hanMuc}</p>}
        </div>

        <footer className="ns-modal__foot xcc__chan">
          <button type="button" className="btn btn--ghost" onClick={dong} disabled={dangGui}>
            Đóng
          </button>
          <button type="button" className="btn btn--primary" onClick={() => void gui()} disabled={dangGui || hetLuot}>
            {dangGui ? "Đang gửi…" : "Gửi nhân sự duyệt"}
          </button>
        </footer>
      </div>
    </div>
  );
}
