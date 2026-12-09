// Khung xem lớn một người một ngày công: ảnh đăng ký cạnh từng lượt, thu hồi / khôi phục cả ngày,
// đổi ảnh đăng ký, sang dòng trước/sau. Danh sách và việc "sang dòng" do nơi mở quyết.
import { useEffect, useLayoutEffect, useRef, useState, type TouchEvent } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { api, assetUrl, type AnhMauKhuonMat, type AttendanceLog, type NgayChamCong } from "../../../../api/client";
import { AnhCham, ChipNhan } from "../components/AnhChamCong";
import { homNayVN } from "../../../../utils/ky";
import { CHU_KHONG_ANH, cacNhan, chuaTungCoAnh } from "../shared/nhanMat";
import { gioPhut, khacNgay, khoaNgay, ngaySo, tenNguoiCua, thuNgay } from "../shared/ngayCong";

type Mo = { viec: "thu-hoi" } | { viec: "khoi-phuc" } | { viec: "mau"; luot: AttendanceLog } | null;

const LY_DO_GOI_Y = ["Người khác chấm hộ", "Ảnh không phải nhân viên"];

/** Tải ảnh vào bộ nhớ trình duyệt trước khi cần bày. */
function napTruoc(url: string | null | undefined) {
  if (url) new Image().src = url;
}

const tenLuot = (l: AttendanceLog) => `${l.check_type === "in" ? "Vào" : "Ra"} ${gioPhut(l.checked_at)}`;

export function XemNgayModal({
  token,
  ngay: n,
  thuTu,
  tong,
  keBen,
  coTruoc,
  coSau,
  dangChuyen,
  onTruoc,
  onSau,
  onDong,
  onDoiNgay,
  onDoiMau,
  onXemCaThang,
}: {
  token: string;
  ngay: NgayChamCong;
  /** Vị trí của dòng này trong cả danh sách đang lọc, đếm từ 1. */
  thuTu: number;
  tong: number;
  /** Dòng trước và dòng sau: nạp sẵn ảnh để bấm là hiện. */
  keBen: NgayChamCong[];
  coTruoc: boolean;
  coSau: boolean;
  /** Đang nạp trang kế: khoá hai mũi tên. */
  dangChuyen?: boolean;
  onTruoc: () => void;
  onSau: () => void;
  onDong: () => void;
  /** Ngày vừa thu hồi / khôi phục: nơi mở thay đúng dòng đó. */
  onDoiNgay: (moi: NgayChamCong) => void;
  /** Vừa đổi ảnh đăng ký: các lượt còn ảnh của người này đang được so lại. */
  onDoiMau: (employeeId: number) => void;
  /** Vắng = đang đứng trong lưới cả tháng rồi. */
  onXemCaThang?: (n: NgayChamCong) => void;
}) {
  const nv = n.employee_id;
  const ten = tenNguoiCua(n);
  const khoa = khoaNgay(n);
  // Ảnh đăng ký theo người, giữ lại trong lúc khung còn mở. Chưa có khoá = đang hỏi hoặc hỏi lỗi.
  const mauDaCo = useRef(new Map<number, AnhMauKhuonMat>());
  const dangHoi = useRef(new Set<number>());
  const [, setVe] = useState(0);
  const [mo, setMo] = useState<Mo>(null);
  const [lyDo, setLyDo] = useState("");
  const [gui, setGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [canhBao, setCanhBao] = useState<string | null>(null);

  const canNguoi = [...new Set([nv, ...keBen.map((k) => k.employee_id)])].join(",");
  useEffect(() => {
    for (const id of canNguoi.split(",").map(Number)) {
      if (mauDaCo.current.has(id) || dangHoi.current.has(id)) continue;
      dangHoi.current.add(id);
      api.attendance
        .anhMau(token, id)
        .then((anh) => {
          mauDaCo.current.set(id, anh);
          napTruoc(assetUrl(anh.anh_url));
          setVe((v) => v + 1);
        })
        .catch(() => {})
        .finally(() => dangHoi.current.delete(id));
    }
  }, [token, canNguoi]);

  const anhKe = keBen.flatMap((k) => k.luot.map((l) => l.anh_url ?? "")).join("|");
  useEffect(() => {
    for (const u of anhKe.split("|")) napTruoc(assetUrl(u || null));
  }, [anhKe]);

  // Sang dòng khác thì bỏ ô đang mở, chữ đang gõ và lời báo của dòng cũ.
  useEffect(() => {
    setMo(null);
    setLyDo("");
    setLoi(null);
    setCanhBao(null);
  }, [khoa]);

  const khoaTruoc = !coTruoc || dangChuyen || gui;
  const khoaSau = !coSau || dangChuyen || gui;

  // Gắn ngay lúc vẽ xong (không đợi effect thường) để phím luôn theo đúng dòng đang hiện.
  useLayoutEffect(() => {
    function phim(e: KeyboardEvent) {
      if (e.key === "Escape") {
        if (gui) return;
        if (mo) setMo(null);
        else onDong();
        return;
      }
      const o = e.target as HTMLElement | null;
      if (o && /^(INPUT|TEXTAREA|SELECT)$/.test(o.tagName)) return;
      if (e.key === "ArrowLeft" && !khoaTruoc) {
        e.preventDefault();
        onTruoc();
      }
      if (e.key === "ArrowRight" && !khoaSau) {
        e.preventDefault();
        onSau();
      }
    }
    window.addEventListener("keydown", phim);
    return () => window.removeEventListener("keydown", phim);
  });

  async function chay(viec: () => Promise<void>, loiMacDinh: string) {
    setGui(true);
    setLoi(null);
    try {
      await viec();
      setMo(null);
    } catch (e) {
      setLoi(e instanceof Error ? e.message : loiMacDinh);
    } finally {
      setGui(false);
    }
  }
  const thuHoi = () => {
    const chu = lyDo.trim();
    if (!chu) return;
    void chay(async () => {
      onDoiNgay(await api.attendance.thuHoiNgay(token, nv, n.ngay, chu));
      setLyDo("");
    }, "Không thu hồi được.");
  };
  const khoiPhuc = () =>
    void chay(async () => {
      onDoiNgay(await api.attendance.khoiPhucNgay(token, nv, n.ngay));
    }, "Không khôi phục được.");
  const lamMau = (l: AttendanceLog) =>
    void chay(async () => {
      const r = await api.attendance.lamAnhMau(token, l.id);
      mauDaCo.current.set(nv, { anh_url: r.anh_url, updated_at: r.updated_at });
      setCanhBao(r.canh_bao);
      onDoiMau(nv);
    }, "Không đổi được ảnh đăng ký.");

  const chamTay = useRef<{ x: number; y: number } | null>(null);
  const oLyDo = useRef<HTMLTextAreaElement>(null);
  const batDauVuot = (e: TouchEvent) => {
    chamTay.current = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
  };
  // Vuốt ngang rõ ràng mới chuyển; vuốt dọc là đang cuộn.
  const hetVuot = (e: TouchEvent) => {
    const dau = chamTay.current;
    chamTay.current = null;
    if (!dau || mo) return;
    const dx = e.changedTouches[0].clientX - dau.x;
    const dy = e.changedTouches[0].clientY - dau.y;
    if (Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
    if (dx < 0 && !khoaSau) onSau();
    if (dx > 0 && !khoaTruoc) onTruoc();
  };

  const mauNay = mauDaCo.current.get(nv);
  const conHieuLuc = n.luot.some((l) => !l.bo_luc);
  const coThuHoi = n.luot.some((l) => !!l.bo_luc);

  const oAnh = (l: AttendanceLog) => {
    const khongAnh = chuaTungCoAnh(l);
    // Ô ảnh đã ghi "Không có ảnh" thì không nhắc lại bằng chip; "Đã thu hồi" nói một lần ở đầu thân khung.
    const nhan = cacNhan({ ...l, bo_luc: null }).filter((x) => !(khongAnh && x.chu === CHU_KHONG_ANH));
    return (
      <figure key={l.id} className="cc-xn__o">
        <figcaption>
          <span className={l.bo_luc ? "is-thu-hoi" : undefined}>{tenLuot(l)}</span>
          {khacNgay(l, n.ngay) && <span className="cc-xn__phu">ngày {khacNgay(l, n.ngay)}</span>}
        </figcaption>
        <div className="cc-xn__khung">
          {khongAnh && <span>{CHU_KHONG_ANH}</span>}
          <AnhCham key={l.id} src={assetUrl(l.anh_url)} alt={`Ảnh ${tenLuot(l)}`} canh={320} />
        </div>
        <div className="cc-xn__nhan">
          {l.is_manual && <span className="cc-nhan cc-nhan--xanh">Chấm bù</span>}
          <ChipNhan ds={l.is_manual ? nhan.filter((x) => x.chu !== CHU_KHONG_ANH) : nhan} />
        </div>
        <button type="button" className="cc-xn__mau" disabled={!l.anh_url || gui}
          aria-label={`Dùng làm ảnh đăng ký, lượt ${tenLuot(l)}`}
          onClick={() => setMo({ viec: "mau", luot: l })}>
          Dùng làm ảnh đăng ký
        </button>
      </figure>
    );
  };

  return (
    <div className="ns-modal" role="dialog" aria-modal="true" aria-label="Ảnh chấm công">
      <div className="ns-modal__box cc-xn">
        <header className="cc-xn__dau">
          <div className="cc-xn__ai">
            <h2>{ten}</h2>
            <span className="cc-xn__the">{thuNgay(n.ngay)}</span>
          </div>
          <span className="cc-xn__thutu">{thuTu} trên {tong}</span>
          <button type="button" className="ns-modal__x" onClick={onDong} aria-label="Đóng" title="Đóng (Esc)">
            <X size={16} />
          </button>
        </header>

        <button type="button" className="cc-xn__mui cc-xn__mui--truoc" onClick={onTruoc} disabled={khoaTruoc}
          aria-label="Dòng trước" title="Dòng trước (phím ←)">
          <ChevronLeft size={20} />
        </button>
        <div className="cc-xn__than" onTouchStart={batDauVuot} onTouchEnd={hetVuot}>
          {canhBao && (
            <div className="cc-xn__canhbao" role="status">
              {canhBao}
            </div>
          )}
          {n.thu_hoi && (
            <div className="cc-xn__thuhoi">
              <span className="cc-nhan cc-nhan--xam">Đã thu hồi</span>
              <span className="cc-xn__lydo">{n.thu_hoi.ly_do}</span>
              <span className="cc-xn__phu">
                {n.thu_hoi.nguoi && `${n.thu_hoi.nguoi} thu hồi `}lúc {gioPhut(n.thu_hoi.luc)} ngày {ngaySo(homNayVN(new Date(n.thu_hoi.luc).getTime()))}
              </span>
            </div>
          )}
          <div className="cc-xn__luoi">
            <figure className="cc-xn__o cc-xn__o--mau">
              <figcaption>Ảnh đăng ký</figcaption>
              <div className="cc-xn__khung">
                {mauNay && !mauNay.anh_url && <span>Chưa có ảnh đăng ký</span>}
                <AnhCham src={assetUrl(mauNay?.anh_url)} alt="Ảnh đăng ký" canh={320} />
              </div>
            </figure>
            {n.luot.map(oAnh)}
          </div>
        </div>
        <button type="button" className="cc-xn__mui cc-xn__mui--sau" onClick={onSau} disabled={khoaSau}
          aria-label="Dòng sau" title="Dòng sau (phím →)">
          <ChevronRight size={20} />
        </button>

        <footer className="cc-xn__chan">
          {loi && (
            <div className="banner banner--error" role="alert">
              {loi}
            </div>
          )}
          {mo?.viec === "thu-hoi" ? (
            <form
              className="cc-xn__hoi"
              onSubmit={(e) => {
                e.preventDefault();
                thuHoi();
              }}
            >
              <p>Ngày này sẽ tính là không chấm công.</p>
              <label>
                <span>Lý do thu hồi (bắt buộc)</span>
                <textarea ref={oLyDo} value={lyDo} onChange={(e) => setLyDo(e.target.value)} maxLength={300} rows={2}
                  autoFocus />
              </label>
              <div className="cc-xn__duoi">
                <div className="cc-xn__goiy">
                  {LY_DO_GOI_Y.map((g) => (
                    <button
                      key={g}
                      type="button"
                      className="cc-xn__goiy-nut"
                      onClick={() => {
                        setLyDo(g);
                        oLyDo.current?.focus();
                      }}
                    >
                      {g}
                    </button>
                  ))}
                </div>
                <div className="cc-xn__nut cc-xn__nut--phai">
                  <button type="button" className="btn btn--ghost" onClick={() => setMo(null)} disabled={gui}>
                    Thôi
                  </button>
                  <button type="submit" className="btn btn--danger" disabled={gui || !lyDo.trim()}>
                    Xác nhận thu hồi
                  </button>
                </div>
              </div>
            </form>
          ) : mo ? (
            <div className="cc-xn__hoi">
              <p>
                {mo.viec === "khoi-phuc"
                  ? `Khôi phục công ngày ${ngaySo(n.ngay)} của ${ten}?`
                  : `Dùng ảnh lượt ${tenLuot(mo.luot)} làm ảnh đăng ký? Các lượt còn ảnh của ${ten} sẽ được so lại.`}
              </p>
              <div className="cc-xn__nut">
                <button type="button" className="btn btn--ghost" onClick={() => setMo(null)} disabled={gui}>
                  Thôi
                </button>
                <button type="button" className="btn btn--primary" disabled={gui}
                  onClick={() => (mo.viec === "khoi-phuc" ? khoiPhuc() : lamMau(mo.luot))}>
                  {mo.viec === "khoi-phuc" ? "Khôi phục" : "Đổi ảnh đăng ký"}
                </button>
              </div>
            </div>
          ) : (
            <div className="cc-xn__nut">
              {onXemCaThang && (
                <button type="button" className="btn btn--ghost cc-xn__trai" onClick={() => onXemCaThang(n)}>
                  Xem cả tháng
                </button>
              )}
              {coThuHoi && (
                <button type="button" className="btn btn--ghost cc-xn__phai"
                  onClick={() => setMo({ viec: "khoi-phuc" })}>
                  Khôi phục
                </button>
              )}
              {conHieuLuc && (
                <button type="button" className="btn btn--danger cc-xn__phai"
                  onClick={() => setMo({ viec: "thu-hoi" })}>
                  Thu hồi
                </button>
              )}
            </div>
          )}
        </footer>
      </div>
    </div>
  );
}
