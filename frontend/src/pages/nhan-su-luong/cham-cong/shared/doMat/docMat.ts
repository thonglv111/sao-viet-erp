// Đọc kết quả YuNet và chấm chất lượng mặt trên khung vuông 320×320, cùng ngưỡng với máy chủ
// (backend/app/khuon_mat/mo_hinh.py). Thuần tính toán: chạy trong Web Worker và trong test.
// Kết quả CHỈ để nhắc người chụp; không bao giờ chặn chấm công.

export type TrangThaiMat = "khong_thay" | "nho" | "toi" | "mo" | "dat";

export interface KhungMat {
  x: number;
  y: number;
  rong: number;
  cao: number;
}

/** Đầu ra của mô hình theo tên: cls_8, obj_8, bbox_8… */
export type DauRa = Record<string, Float32Array>;

/** Cạnh khung hình đem chấm chất lượng, như máy chủ. */
export const CANH_KHUNG = 320;
/** Cạnh ảnh vào mô hình. Nhỏ bằng nửa khung: bản int8 chạy wasm chậm, ở 320 mất khoảng 180 ms một lượt
 *  trên máy bàn (điện thoại sẽ vượt 400 ms), ở 160 còn khoảng 46 ms. Xem NGUON.md. */
export const CANH_MO_HINH = 160;

const DIEM_TIM_MAT = 0.8;
const CHONG_NHAU = 0.3;
const CANH_MAT_TOI_THIEU = 80;
const SANG_TOI_THIEU = 40;
const NET_TOI_THIEU = 20;
const CANH_DO = 112;

/** RGBA 320×320 → tensor NCHW 160×160, thứ tự B G R, giá trị 0–255 như `blobFromImage` của OpenCV. */
export function thanhTensor(rgba: Uint8ClampedArray): Float32Array {
  const n = CANH_MO_HINH;
  const t = new Float32Array(3 * n * n);
  const hang = CANH_KHUNG * 4;
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const i = (2 * y * CANH_KHUNG + 2 * x) * 4;
      for (let k = 0; k < 3; k++) {
        const c = 2 - k; // B, G, R
        t[k * n * n + y * n + x] = (rgba[i + c] + rgba[i + 4 + c] + rgba[i + hang + c] + rgba[i + hang + 4 + c]) / 4;
      }
    }
  }
  return t;
}

function chong(a: KhungMat, b: KhungMat): number {
  const rong = Math.max(0, Math.min(a.x + a.rong, b.x + b.rong) - Math.max(a.x, b.x));
  const cao = Math.max(0, Math.min(a.y + a.cao, b.y + b.cao) - Math.max(a.y, b.y));
  const giao = rong * cao;
  return giao / (a.rong * a.cao + b.rong * b.cao - giao);
}

/** Mặt to nhất (toạ độ trên khung 320), hoặc null. Giải như `FaceDetectorYN` của OpenCV. */
export function timMat(ra: DauRa): KhungMat | null {
  const phong = CANH_KHUNG / CANH_MO_HINH;
  const ung: Array<KhungMat & { diem: number }> = [];
  for (const buoc of [8, 16, 32]) {
    const cot = CANH_MO_HINH / buoc;
    const cls = ra[`cls_${buoc}`];
    const obj = ra[`obj_${buoc}`];
    const hop = ra[`bbox_${buoc}`];
    for (let i = 0; i < cls.length; i++) {
      const diem = Math.sqrt(Math.min(1, Math.max(0, cls[i])) * Math.min(1, Math.max(0, obj[i])));
      if (diem < DIEM_TIM_MAT) continue;
      const rong = Math.exp(hop[i * 4 + 2]) * buoc * phong;
      const cao = Math.exp(hop[i * 4 + 3]) * buoc * phong;
      const tamX = ((i % cot) + hop[i * 4]) * buoc * phong;
      const tamY = (Math.floor(i / cot) + hop[i * 4 + 1]) * buoc * phong;
      ung.push({ x: tamX - rong / 2, y: tamY - cao / 2, rong, cao, diem });
    }
  }
  // Mỗi mặt giữ khung điểm cao nhất, rồi mới chọn mặt to nhất.
  ung.sort((a, b) => b.diem - a.diem);
  const giu: KhungMat[] = [];
  for (const { diem: _diem, ...k } of ung) if (giu.every((g) => chong(g, k) <= CHONG_NHAU)) giu.push(k);
  return giu.reduce<KhungMat | null>((to, k) => (!to || k.rong * k.cao > to.rong * to.cao ? k : to), null);
}

/** Độ sáng trung bình và phương sai Laplacian của vùng mặt xám thu về 112×112. Null khi khung nằm ngoài. */
export function doSangNet(rgba: Uint8ClampedArray, khung: KhungMat): { sang: number; net: number } | null {
  const x = Math.trunc(khung.x);
  const y = Math.trunc(khung.y);
  const x0 = Math.max(x, 0);
  const y0 = Math.max(y, 0);
  const x1 = Math.min(x + Math.trunc(khung.rong), CANH_KHUNG);
  const y1 = Math.min(y + Math.trunc(khung.cao), CANH_KHUNG);
  if (x1 <= x0 || y1 <= y0) return null;

  const n = CANH_DO;
  const buocX = (x1 - x0) / n;
  const buocY = (y1 - y0) / n;
  const xam = new Float64Array(n * n);
  // Thu bằng trung bình theo diện tích (INTER_AREA).
  for (let j = 0; j < n; j++) {
    const tu = y0 + j * buocY;
    const den = tu + buocY;
    for (let i = 0; i < n; i++) {
      const trai = x0 + i * buocX;
      const phai = trai + buocX;
      let tong = 0;
      for (let py = Math.floor(tu); py < den - 1e-9; py++) {
        const hy = Math.min(py + 1, den) - Math.max(py, tu);
        for (let px = Math.floor(trai); px < phai - 1e-9; px++) {
          const hx = Math.min(px + 1, phai) - Math.max(px, trai);
          const p = (Math.min(py, y1 - 1) * CANH_KHUNG + Math.min(px, x1 - 1)) * 4;
          tong += (0.299 * rgba[p] + 0.587 * rgba[p + 1] + 0.114 * rgba[p + 2]) * hx * hy;
        }
      }
      xam[j * n + i] = Math.round(tong / (buocX * buocY));
    }
  }

  const phan = (v: number) => (v < 0 ? -v : v >= n ? 2 * n - 2 - v : v); // viền phản chiếu 101
  const o = (i: number, j: number) => xam[phan(j) * n + phan(i)];
  let tongSang = 0;
  let tongLap = 0;
  let tongLap2 = 0;
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const giua = xam[j * n + i];
      const lap = o(i - 1, j) + o(i + 1, j) + o(i, j - 1) + o(i, j + 1) - 4 * giua;
      tongSang += giua;
      tongLap += lap;
      tongLap2 += lap * lap;
    }
  }
  const dem = n * n;
  return { sang: tongSang / dem, net: tongLap2 / dem - (tongLap / dem) ** 2 };
}

export function chatLuong(rgba: Uint8ClampedArray, khung: KhungMat | null): TrangThaiMat {
  if (!khung) return "khong_thay";
  if (Math.min(Math.trunc(khung.rong), Math.trunc(khung.cao)) < CANH_MAT_TOI_THIEU) return "nho";
  const so = doSangNet(rgba, khung);
  if (!so) return "khong_thay";
  if (so.sang < SANG_TOI_THIEU) return "toi";
  if (so.net < NET_TOI_THIEU) return "mo";
  return "dat";
}

/** Chữ chỉ đổi khi hai lượt liền cho cùng một kết quả, để không nháy. */
export function taoChongNhay() {
  let dang: TrangThaiMat = "khong_thay";
  let truoc: TrangThaiMat | null = null;
  return (moi: TrangThaiMat): TrangThaiMat => {
    if (moi === truoc) dang = moi;
    truoc = moi;
    return dang;
  };
}
