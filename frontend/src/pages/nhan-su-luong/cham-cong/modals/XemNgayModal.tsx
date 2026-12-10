// Khung xem lớn một người một ngày công: ảnh đăng ký cạnh từng lượt, thu hồi / khôi phục cả ngày,
// đổi ảnh đăng ký, sang dòng trước/sau. Danh sách và việc "sang dòng" do nơi mở quyết.
import { useEffect, useLayoutEffect, useRef, useState, type TouchEvent } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { api, assetUrl, type AnhMauKhuonMat, type AttendanceLog, type NgayChamCong } from "../../../../api/client";
import { AnhCham, ChipNhan } from "../components/AnhChamCong";
import { HoiViecNgay, chuThuHoi, tenLuot, useViecNgayCong } from "../components/ViecNgayCong";
import { CHU_KHONG_ANH, cacNhan, chuaTungCoAnh } from "../shared/nhanMat";
import { khacNgay, tenNguoiCua, thuNgay } from "../shared/ngayCong";

/** Tải ảnh vào bộ nhớ trình duyệt trước khi cần bày. */
function napTruoc(url: string | null | undefined) {
  if (url) new Image().src = url;
}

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
  // Ảnh đăng ký theo người, giữ lại trong lúc khung còn mở. Chưa có khoá = đang hỏi hoặc hỏi lỗi.
  const mauDaCo = useRef(new Map<number, AnhMauKhuonMat>());
  const dangHoi = useRef(new Set<number>());
  const [, setVe] = useState(0);
  const viec = useViecNgayCong({
    token,
    ngay: n,
    onDoiNgay,
    onDoiMau: (id, anh) => {
      mauDaCo.current.set(id, anh);
      onDoiMau(id);
    },
  });
  const { mo, gui, loi, canhBao, setMo } = viec;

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

  const khoaTruoc = !coTruoc || dangChuyen || gui;
  const khoaSau = !coSau || dangChuyen || gui;

  // Gắn ngay lúc vẽ xong (không đợi effect thường) để phím luôn theo đúng dòng đang hiện.
  useLayoutEffect(() => {
    function phim(e: KeyboardEvent) {
      if (e.key === "Escape") {
        if (gui) return;
        if (mo) viec.dong();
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

  const chamTay = useRef<{ x: number; y: number } | null>(null);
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
              <span className="cc-xn__phu">{chuThuHoi(n.thu_hoi)}</span>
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
          {mo ? (
            <HoiViecNgay viec={viec} ngay={n} />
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
