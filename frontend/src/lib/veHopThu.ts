// Mở chứng từ từ Hộp thư rồi đóng (hay bấm lùi) thì về lại Hộp thư đúng tab, bộ lọc, dòng và chỗ cuộn.
// Màn chứng từ không phải biết gì: khung app canh ngăn của nó đóng lại.
import type { Dong, TabHopThu } from "../api/hopThu";

export interface ViTriHopThu {
  tab: TabHopThu | null;
  loai: string;
  quaHan: boolean;
  q: string;
  hienTim: boolean;
  dong: Dong | null;
  soDong: number;
  cuon: number;
}

let nho: ViTriHopThu | null = null;
let dangVe = false;

export const nhoViTri = (v: ViTriHopThu) => { nho = v; };
/** Chỉ trả chỗ cũ khi đang quay về; bấm mục Hộp thư ở thanh bên thì mở mới. */
export const viTriCu = () => (dangVe ? nho : null);
export const daKhoiPhuc = () => { dangVe = false; };

export const laMucChungTu = () => Boolean((window.history.state as { tuHopThu?: boolean } | null)?.tuHopThu);
const laMucNgan = () => Boolean((window.history.state as { ngan?: boolean } | null)?.ngan);

/** Ngăn hay trang chi tiết đang mở trên màn chứng từ. */
const NGAN_CHUNG_TU = '[aria-modal="true"]:not(.ht-ngan), .dhb__drawer-overlay, .rdx-quote.bgv, .cv-phu';

let goCanh: (() => void) | null = null;
// Nút lùi vẫn phải về Hộp thư sau khi thôi canh, nên gỡ riêng.
let goLui: (() => void) | null = null;

/** Người dùng đi tiếp sang màn khác: thôi canh việc đóng ngăn (nút lùi vẫn về Hộp thư). */
export function thoiCanhDong(): void {
  goCanh?.();
  goCanh = null;
}

/** Gọi ngay trước khi rời Hộp thư sang chứng từ. `ve` đưa khung app về lại Hộp thư. */
export function roiHopThu(ve: () => void): void {
  thoiCanhDong();
  goLui?.();
  window.history.pushState({ tuHopThu: true }, "");

  const lui = () => {
    if (laMucChungTu()) return;
    goLui?.();
    thoiCanhDong();
    dangVe = true;
    ve();
  };
  window.addEventListener("popstate", lui);
  goLui = () => window.removeEventListener("popstate", lui);

  let daThay = false;
  let hen: ReturnType<typeof setTimeout> | undefined;
  const xet = () => {
    clearTimeout(hen);
    if (document.querySelector(NGAN_CHUNG_TU)) {
      daThay = true;
      return;
    }
    if (!daThay) return;
    // Chờ mục lịch sử tạm của ngăn gỡ xong rồi mới lùi tiếp.
    hen = setTimeout(() => {
      if (laMucNgan()) return xet();
      thoiCanhDong();
      if (laMucChungTu()) window.history.back();
    }, 150);
  };
  const canh = new MutationObserver(xet);
  canh.observe(document.body, { childList: true, subtree: true });
  goCanh = () => {
    clearTimeout(hen);
    canh.disconnect();
  };
}
