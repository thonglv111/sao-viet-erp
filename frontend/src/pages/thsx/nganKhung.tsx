// Khung chung của ngăn công việc: thanh kéo mép trái, độ rộng nhớ lại, đo ngăn hẹp (điện thoại).
import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { batTatRongHet, docDoRong, doRongToiDa, DO_RONG_MIN, ghiDoRong } from "../ke-toan/shared/doRongNgan";

/** Ngăn hẹp (điện thoại) — đo CHÍNH khung ngăn, không đo cửa sổ: ngăn kéo hẹp trên máy tính cũng
 *  về một cột. Không có ResizeObserver (jsdom) ⇒ coi như máy tính. */
const NGAN_HEP = 640;
export function useNganHep(ref: RefObject<HTMLElement | null>): boolean {
  const [hep, setHep] = useState(false);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setHep(e.contentRect.width > 0 && e.contentRect.width <= NGAN_HEP));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return hep;
}

/** Cửa sổ hẹp tới mức ngăn đã kẹp sẵn ở 480px (điện thoại, cửa sổ thu bé) — kéo cũng không đổi được
 *  gì nên mới gỡ thanh kéo. Đo CỬA SỔ chứ không đo ngăn: 10/10/2026 gỡ theo ngăn hẹp thì ai lỡ kéo
 *  ngăn về dưới 640px là kẹt luôn, không còn chỗ nắm để nới ra. */
export function useCuaSoHep(): boolean {
  const tinh = () => typeof window !== "undefined" && doRongToiDa() <= DO_RONG_MIN;
  const [hep, setHep] = useState(tinh);
  useLayoutEffect(() => {
    const doi = () => setHep(tinh());
    window.addEventListener("resize", doi);
    return () => window.removeEventListener("resize", doi);
  }, []);
  return hep;
}

/** Đặt độ rộng chung `--kt-ngan-w` lúc mở ngăn và mỗi lần đổi cỡ cửa sổ. Gắn ở NGĂN, không gắn ở
 *  thanh kéo: thanh kéo bị gỡ khi cửa sổ hẹp, mà cửa sổ thu nhỏ rồi nới lại thì lúc đó sẽ không
 *  còn ai nghe — ngăn kẹt ở 480px (gặp khi bấm thử 10/10/2026). */
export function useDoRongNganChung() {
  useLayoutEffect(() => {
    const dat = () => document.documentElement.style.setProperty("--kt-ngan-w", `${docDoRong()}px`);
    dat();
    window.addEventListener("resize", dat);
    return () => window.removeEventListener("resize", dat);
  }, []);
}

/** Thanh kéo mép trái — dùng CHUNG độ rộng `--kt-ngan-w` với mọi ngăn mở từ bên phải (mặc định
 *  1180px, nhớ trong localStorage). Bấm đúp bật/tắt rộng hết. */
export function ThanhKeoNgan() {
  const dangKeo = useRef(false);
  const [keo, setKeo] = useState(false);
  return (
    <div
      className={`thsx-b-keo${keo ? " is-keo" : ""}`}
      role="separator"
      aria-orientation="vertical"
      aria-label="Kéo để đổi độ rộng"
      title="Kéo để nới rộng. Bấm đúp để mở rộng hết."
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        dangKeo.current = true;
        setKeo(true);
        try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* jsdom */ }
      }}
      onPointerMove={(e) => { if (dangKeo.current) ghiDoRong(window.innerWidth - e.clientX); }}
      onPointerUp={() => { dangKeo.current = false; setKeo(false); }}
      onPointerCancel={() => { dangKeo.current = false; setKeo(false); }}
      onDoubleClick={() => batTatRongHet()}
    />
  );
}
