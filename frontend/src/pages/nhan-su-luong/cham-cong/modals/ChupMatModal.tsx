// Màn chụp ảnh khi chấm công, theo lối camera điện thoại: người dùng TỰ bấm Chụp, xem ảnh, rồi bấm Chấm
// công; xong hiện giờ thật to. Không có gì tự chụp. Camera không mở được vẫn chấm được.
// Dò mặt trên máy và so với khuôn mặt đã đăng ký CHỈ để nhắc: không nút nào chờ kết quả.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check } from "lucide-react";
import type { KetQuaSoMat } from "../../../../api/client";
import { trongApp } from "../../../../lib/appVo";
import { CHO_CAMERA_MS, chupKhungHinh, khungHinhToi, loiCamera, moCamera, tatCamera } from "../shared/chupMat";
import { napDoMat, taoChongNhay, type TrangThaiMat } from "../shared/napDoMat";
import "./chup-mat.css";

/** Chờ người dùng trả lời hộp xin quyền (hoặc không biết máy có đang hỏi). */
const CHO_QUYEN_MS = 30_000;
/** Không hỏi được trạng thái quyền: chờ chừng này rồi mới nhắc bấm Cho phép (đã cho rồi thì khỏi nháy câu đó). */
const NHAC_QUYEN_MS = 1_500;
const NHAY_MS = 120;
const MANG_CHAM_MS = 4_000;
const TU_DONG_DONG_MS = 2_500;
/** Khoảng 4 lượt dò một giây. */
const NHIP_DO_MS = 250;
/** So mặt quá mức này thì bỏ, không hiện gì. */
const CHO_SO_MAT_MS = 1_500;

const CHU_MAT: Record<TrangThaiMat, string> = {
  khong_thay: "Đưa mặt vào giữa khung",
  nho: "Lại gần hơn",
  toi: "Tối quá, ra chỗ sáng hơn",
  mo: "Giữ yên máy",
  dat: "Đã rõ mặt",
};

const KET_QUA: Record<NonNullable<KetQuaSoMat>, { chu: string; tot: boolean }> = {
  dung: { chu: "Đúng là bạn", tot: true },
  chua_khop: { chu: "Chưa khớp khuôn mặt đã đăng ký", tot: false },
  khong_ro: { chu: "Chưa thấy rõ mặt, nên chụp lại", tot: false },
  chua_co_mau: { chu: "Ảnh này sẽ là khuôn mặt đăng ký của bạn", tot: true },
};

export interface ViTriTrenMan {
  chu: string;
  sac: "cho" | "trong" | "ngoai";
}

/** Lượt đã được máy chủ ghi. `gio` là giờ máy chủ trả. */
export interface ChamXong {
  chu: string;
  gio: string;
  noi: string | null;
}

/** Một lần mở camera. `daTat` giữ cả khi luồng chưa tới, để luồng tới muộn bị tắt ngay. */
interface PhienCamera {
  hua: Promise<MediaStream>;
  luong: MediaStream | null;
  daTat: boolean;
}

const taoPhien = (hua: Promise<MediaStream>): PhienCamera => ({ hua, luong: null, daTat: false });

function tatPhien(p: PhienCamera) {
  p.daTat = true;
  tatCamera(p.luong);
}

const itChuyenDong = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

export function ChupMatModal({
  tieuDe,
  viTri,
  camera,
  onChamCong,
  onDong,
  onSoMat,
}: {
  /** Chiều của lượt đang chấm ("Chấm vào", "Chấm ra"…). */
  tieuDe: string;
  viTri: ViTriTrenMan;
  /** Lời hứa `moCamera()` gọi trong chính lần bấm nút chấm (iPhone đòi vậy). */
  camera: Promise<MediaStream>;
  /** Ném lỗi = chưa gửi được: giữ ảnh để bấm lại. Trả `ChamXong` = hiện tick; `null` = nơi gọi tự đóng màn. */
  onChamCong: (anh: string | null) => Promise<ChamXong | null | void>;
  onDong: () => void;
  /** So ảnh vừa chụp với khuôn mặt của chính người đăng nhập. `null` = chưa kết luận được. */
  onSoMat?: (anh: string, tinHieu: AbortSignal) => Promise<KetQuaSoMat>;
}) {
  const [phien, setPhien] = useState(() => taoPhien(camera));
  const [coLuong, setCoLuong] = useState(false);
  const [sanSang, setSanSang] = useState(false);
  const [hong, setHong] = useState<{ ly: string; cach: string } | null>(null);
  // "co" đã cho phép, "hoi" máy đang hỏi, "khong_ro" không hỏi được.
  const [quyen, setQuyen] = useState<"co" | "hoi" | "khong_ro">("khong_ro");
  const [nhacQuyen, setNhacQuyen] = useState(false);
  const [anh, setAnh] = useState<string | null>(null);
  const [toi, setToi] = useState(false);
  const [nhay, setNhay] = useState(false);
  const [dangGui, setDangGui] = useState(false);
  const [mangCham, setMangCham] = useState(false);
  const [loiGui, setLoiGui] = useState<string | null>(null);
  const [xong, setXong] = useState<ChamXong | null>(null);
  // `null` = không dò được trên máy này.
  const [mat, setMat] = useState<TrangThaiMat | null>(null);
  const [so, setSo] = useState<{ dang: boolean; kq: KetQuaSoMat }>({ dang: false, kq: null });
  const huySo = useRef<AbortController | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  const conMo = useRef(true);
  // Chặn bấm đúp ngay trong cùng nhịp.
  const khoa = useRef(false);
  // Nơi gọi vẽ lại mỗi giây: giữ bản mới nhất mà không làm đếm lại giờ tự đóng.
  const dongMoi = useRef(onDong);
  dongMoi.current = onDong;

  useEffect(() => {
    conMo.current = true;
    return () => {
      conMo.current = false;
    };
  }, []);

  useEffect(() => {
    phien.hua.then(
      (luong) => {
        phien.luong = luong;
        if (phien.daTat) return tatCamera(luong);
        if (!conMo.current) return;
        setCoLuong(true);
        const v = video.current;
        if (!v) return;
        v.srcObject = luong;
        void Promise.resolve(v.play()).catch(() => undefined);
      },
      (e: unknown) => {
        if (conMo.current && !phien.daTat) setHong(loiCamera(e, trongApp()));
      },
    );
    // Hoãn một nhịp: StrictMode gỡ rồi gắn lại ngay thì không được tắt camera đang dùng.
    return () => queueMicrotask(() => {
      if (!conMo.current) tatPhien(phien);
    });
  }, [phien]);

  // Máy đang hỏi quyền thì chưa tính 10 giây.
  useEffect(() => {
    let bo = false;
    let trangThai: PermissionStatus | null = null;
    const doc = () => setQuyen(trangThai?.state === "prompt" ? "hoi" : "co");
    navigator.permissions
      ?.query({ name: "camera" as PermissionName })
      .then((s) => {
        if (bo) return;
        trangThai = s;
        s.onchange = doc;
        doc();
      })
      .catch(() => undefined); // trình duyệt không biết quyền "camera"
    return () => {
      bo = true;
      if (trangThai) trangThai.onchange = null;
    };
  }, [phien]);

  const dangMo = !sanSang && !hong && !anh && !xong;

  useEffect(() => {
    setNhacQuyen(false);
    if (!dangMo || coLuong || quyen !== "khong_ro") return;
    const hen = setTimeout(() => setNhacQuyen(true), NHAC_QUYEN_MS);
    return () => clearTimeout(hen);
  }, [phien, dangMo, coLuong, quyen]);

  // Không ra hình đúng hạn (camera treo, hộp xin quyền bị bỏ lửng) thì coi như không mở được.
  const han = coLuong || quyen === "co" ? CHO_CAMERA_MS : CHO_QUYEN_MS;
  useEffect(() => {
    if (!dangMo) return;
    const hen = setTimeout(() => {
      tatPhien(phien);
      setHong(loiCamera(undefined, trongApp()));
    }, han);
    return () => clearTimeout(hen);
  }, [phien, dangMo, han, coLuong]);

  // Ẩn trang thì tắt camera. Đã chụp thì giữ ảnh; chưa chụp thì đóng màn. Camera còn đang mở dở (hộp xin
  // quyền) thì để yên.
  useEffect(() => {
    const doiHien = () => {
      if (document.visibilityState !== "hidden" || !phien.luong || phien.daTat) return;
      tatPhien(phien);
      if (!anh && !khoa.current) dongMoi.current();
    };
    document.addEventListener("visibilitychange", doiHien);
    return () => document.removeEventListener("visibilitychange", doiHien);
  }, [phien, anh]);

  useEffect(() => {
    if (!nhay) return;
    const hen = setTimeout(() => setNhay(false), NHAY_MS);
    return () => clearTimeout(hen);
  }, [nhay]);

  useEffect(() => {
    setMangCham(false);
    if (!dangGui) return;
    const hen = setTimeout(() => setMangCham(true), MANG_CHAM_MS);
    return () => clearTimeout(hen);
  }, [dangGui]);

  useEffect(() => {
    if (!xong) return;
    const hen = setTimeout(() => dongMoi.current(), TU_DONG_DONG_MS);
    return () => clearTimeout(hen);
  }, [xong]);

  // Dò mặt trong lúc canh: không chồng lượt, chụp rồi hay đóng màn thì dừng. Chụp xong giữ câu cuối.
  const dangCanh = sanSang && !anh && !hong && !xong;
  useEffect(() => {
    if (!dangCanh) return;
    let thoi = false;
    let hen: ReturnType<typeof setTimeout> | undefined;
    const loc = taoChongNhay();
    void napDoMat().then((bo) => {
      if (!bo || thoi) return;
      const vong = async () => {
        const batDau = Date.now();
        const v = video.current;
        const kq = v && document.visibilityState !== "hidden" ? await bo.do(v) : "khong_thay";
        if (thoi) return;
        if (kq === null) return setMat(null); // máy yếu hay bộ dò hỏng
        setMat(loc(kq));
        hen = setTimeout(vong, Math.max(0, NHIP_DO_MS - (Date.now() - batDau)));
      };
      void vong();
    });
    return () => {
      thoi = true;
      clearTimeout(hen);
    };
  }, [dangCanh]);

  const huySoMat = () => huySo.current?.abort();
  useEffect(() => () => huySo.current?.abort(), []);

  function soAnh(du: string) {
    if (!onSoMat) return;
    huySoMat();
    const bo = new AbortController();
    huySo.current = bo;
    setSo({ dang: true, kq: null });
    const xongSo = (kq: KetQuaSoMat) => {
      if (bo.signal.aborted) return;
      clearTimeout(hen);
      setSo({ dang: false, kq });
    };
    const hen = setTimeout(() => {
      xongSo(null);
      bo.abort();
    }, CHO_SO_MAT_MS);
    bo.signal.addEventListener("abort", () => clearTimeout(hen));
    onSoMat(du, bo.signal).then(xongSo, () => xongSo(null));
  }

  function coHinh() {
    if (!phien.daTat && video.current?.videoWidth) setSanSang(true);
  }

  function chup() {
    const v = video.current;
    const moi = v ? chupKhungHinh(v) : "";
    if (!v || !moi) return;
    setAnh(moi);
    setToi(khungHinhToi(v));
    soAnh(moi);
    if (!itChuyenDong()) {
      setNhay(true);
      navigator.vibrate?.(30);
    }
  }

  /** Mở camera mới. Gọi trong chính lần bấm. */
  function moLai() {
    tatPhien(phien);
    setHong(null);
    setCoLuong(false);
    setSanSang(false);
    setPhien(taoPhien(moCamera()));
  }

  function chupLai() {
    setLoiGui(null);
    setAnh(null);
    setToi(false);
    huySoMat();
    setSo({ dang: false, kq: null });
    setMat(null);
    if (phien.daTat) moLai(); // camera đã tắt do ẩn trang
  }

  function dong() {
    huySoMat();
    tatPhien(phien);
    onDong();
  }

  async function gui(du: string | null) {
    if (khoa.current) return;
    khoa.current = true;
    setDangGui(true);
    setLoiGui(null);
    try {
      const kq = await onChamCong(du);
      if (kq && conMo.current) {
        tatPhien(phien);
        setXong(kq);
      }
    } catch (e) {
      if (conMo.current) setLoiGui(e instanceof Error ? e.message : "Chưa gửi được. Bấm lại.");
    } finally {
      khoa.current = false;
      if (conMo.current) setDangGui(false);
    }
  }

  const chuCho = quyen === "hoi" || nhacQuyen ? "Bấm Cho phép để mở camera" : "Đang mở camera…";
  const quay = <span className="cm__quay" aria-hidden="true" />;
  const ketQua = anh && so.kq ? KET_QUA[so.kq] : null;
  // Viền: có kết quả so thì theo kết quả; chưa có thì theo lượt dò. Không dò được: chụp xong viền xanh.
  const vien = ketQua ? (ketQua.tot ? "tot" : "canh") : mat === "dat" || (anh && mat === null) ? "tot" : null;

  return createPortal(
    <div className="cm" role="dialog" aria-modal="true" aria-label={tieuDe}>
      <div className="cm__hop">
        {xong ? (
          <>
            <div className="cm__xong" role="status" aria-label="Kết quả chấm công">
              <span className="cm__tick">
                <Check size={56} strokeWidth={3} aria-hidden="true" />
              </span>
              <span className="cm__gio">{xong.gio}</span>
              <span className="cm__xong-chu">{xong.chu}</span>
              {xong.noi && <span className="cm__xong-noi">{xong.noi}</span>}
            </div>
            <div className="cm__chan">
              <button type="button" className="cm__nut cm__nut--chinh cm__nut--rong" onClick={() => dongMoi.current()}>
                Xong
              </button>
            </div>
          </>
        ) : (
          <>
            <header className="cm__dau">
              <button type="button" className="cm__dong" onClick={dong} disabled={dangGui}>
                Đóng
              </button>
              <h2 className="cm__tieude">{tieuDe}</h2>
            </header>

            <div className="cm__than">
              {hong ? (
                <div className="cm__hong">
                  <p className="cm__hong-ly">{hong.ly}</p>
                  <p className="cm__hong-cach">{hong.cach}</p>
                  <p className="cm__hong-nho">Bạn vẫn chấm công được, lượt này sẽ ghi là không có ảnh.</p>
                </div>
              ) : (
                <>
                  <p className={`cm__nhac${ketQua ? ` cm__nhac--${vien}` : ""}`} aria-live="polite">
                    {ketQua?.chu ?? CHU_MAT[mat ?? "khong_thay"]}
                  </p>
                  <div className={`cm__khung${vien ? ` cm__khung--${vien}` : ""}`}>
                    <video
                      ref={video}
                      className="cm__hinh"
                      playsInline
                      muted
                      autoPlay
                      onLoadedData={coHinh}
                      onPlaying={coHinh}
                      onResize={coHinh}
                    />
                    {anh && <img className="cm__hinh" src={`data:image/jpeg;base64,${anh}`} alt="Ảnh vừa chụp" />}
                    {!sanSang && !anh && <span className="cm__cho">{chuCho}</span>}
                    {nhay && <span className="cm__nhay" />}
                  </div>
                </>
              )}
              {/* Chỗ báo giữ sẵn chiều cao để khung không nhảy khi chữ đổi. */}
              <div className="cm__bao">
                {loiGui ? (
                  <p className="cm__bao-loi" role="alert">
                    {loiGui}
                  </p>
                ) : mangCham ? (
                  <p className="cm__bao-nhac">Mạng chậm, chờ chút</p>
                ) : (
                  // Đang so hay đã có kết quả, hoặc câu trên đã nói tối, thì không nhắc thêm.
                  toi && anh && !so.dang && !so.kq && mat !== "toi" && <p className="cm__bao-nhac">Ảnh hơi tối, nên chụp lại</p>
                )}
                <p className={`cm__vitri cm__vitri--${viTri.sac}`} aria-live="polite">
                  {viTri.chu}
                </p>
              </div>
            </div>

            <div className="cm__chan">
              {hong ? (
                <>
                  <button type="button" className="cm__nut cm__nut--chinh cm__nut--rong" onClick={moLai} disabled={dangGui}>
                    Thử lại camera
                  </button>
                  <button type="button" className="cm__nut cm__nut--phu cm__nut--rong" onClick={() => gui(null)} disabled={dangGui}>
                    {dangGui && quay}
                    {dangGui ? "Đang chấm…" : "Chấm công không ảnh"}
                  </button>
                </>
              ) : anh ? (
                <>
                  <button type="button" className="cm__nut cm__nut--phu" onClick={chupLai} disabled={dangGui}>
                    Chụp lại
                  </button>
                  <button type="button" className="cm__nut cm__nut--chinh" onClick={() => gui(anh)} disabled={dangGui}>
                    {dangGui && quay}
                    {dangGui ? "Đang chấm…" : "Chấm công"}
                  </button>
                </>
              ) : (
                <button type="button" className="cm__chup" onClick={chup} disabled={!sanSang}>
                  <span>Chụp</span>
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
