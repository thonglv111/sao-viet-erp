// Cầu nối giữa màn chụp và Web Worker dò mặt. Nạp bằng import động (xem ../napDoMat.ts) nên không nằm
// trong gói chính.
import { CANH_KHUNG, type TrangThaiMat } from "./docMat";

/** Một lượt dò quá mức này là máy yếu: tắt dò, màn chụp như cũ. */
const LUOT_TOI_DA_MS = 400;
/** Thợ không trả lời trong khoảng này thì coi như hỏng. */
const CHO_TRA_LOI_MS = 2_000;

export interface BoDoMat {
  /** Chấm khung đang chiếu. `null` = bộ dò đã tắt (máy yếu, hỏng): đừng gọi nữa. */
  do(video: HTMLVideoElement): Promise<TrangThaiMat | null>;
  readonly daTat: boolean;
}

type Tin = { sanSang?: boolean; trangThai?: TrangThaiMat; loi?: string };

export function taoBoDoMat(): Promise<BoDoMat | null> {
  return new Promise((xongNap) => {
    const tho = new Worker(new URL("./tho.worker.ts", import.meta.url), { type: "module" });
    const khung = document.createElement("canvas");
    khung.width = CANH_KHUNG;
    khung.height = CANH_KHUNG;
    let daTat = false;
    let dangCho: ((t: TrangThaiMat | null) => void) | null = null;

    const traLoi = (t: TrangThaiMat | null) => {
      const goi = dangCho;
      dangCho = null;
      goi?.(t);
    };
    const tat = () => {
      daTat = true;
      tho.terminate();
      traLoi(null);
      xongNap(null);
    };

    const bo: BoDoMat = {
      get daTat() {
        return daTat;
      },
      do(video) {
        if (daTat) return Promise.resolve(null);
        const canh = Math.min(video.videoWidth, video.videoHeight);
        if (!canh || dangCho) return Promise.resolve("khong_thay");
        const ve = khung.getContext("2d", { willReadFrequently: true });
        if (!ve) {
          tat();
          return Promise.resolve(null);
        }
        const batDau = performance.now();
        // Cắt vuông giữa đúng như ảnh gửi đi.
        ve.drawImage(video, (video.videoWidth - canh) / 2, (video.videoHeight - canh) / 2, canh, canh, 0, 0, CANH_KHUNG, CANH_KHUNG);
        const { data } = ve.getImageData(0, 0, CANH_KHUNG, CANH_KHUNG);
        return new Promise((xong) => {
          const hen = setTimeout(tat, CHO_TRA_LOI_MS);
          dangCho = (t) => {
            clearTimeout(hen);
            if (t !== null && performance.now() - batDau > LUOT_TOI_DA_MS) {
              daTat = true;
              tho.terminate();
              xong(null);
            } else xong(t);
          };
          tho.postMessage({ rgba: data }, [data.buffer]);
        });
      },
    };

    tho.onerror = tat;
    tho.onmessage = (e: MessageEvent<Tin>) => {
      if (e.data.loi) tat();
      else if (e.data.sanSang) xongNap(bo);
      else traLoi(e.data.trangThai ?? null);
    };
  });
}
