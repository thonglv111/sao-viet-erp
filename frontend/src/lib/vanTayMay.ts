// Vân tay phần cứng của MÁY (không phải của trình duyệt) — gửi kèm lượt chấm công để máy chủ phát hiện
// một điện thoại dùng cho nhiều tài khoản (spec 2026-12-04-may-cham-cong-design.md, Đợt 2, luật F).
// Chỉ dùng những trị giống nhau giữa Chrome / Firefox / Samsung Internet trên cùng một máy. KHÔNG dùng
// deviceMemory, WebGL, canvas, platform, User-Agent. Không tính được ⇒ `null`; vân tay chỉ để giữ lượt
// chấm lại chờ duyệt, không bao giờ để cho phép chấm, và không hiện ở bất kỳ màn nào.

/** Chuỗi chuẩn hoá từ các trị phần cứng, hoặc `null` khi môi trường không đọc được. */
export function chuoiVanTay(): string | null {
  try {
    const s = globalThis.screen;
    const n = globalThis.navigator;
    if (!s || !n) return null;
    const w = Number(s.width);
    const h = Number(s.height);
    const dpr = Number(globalThis.devicePixelRatio);
    const tz = new Intl.DateTimeFormat().resolvedOptions().timeZone;
    return [
      Math.min(w, h),
      Math.max(w, h),
      Number.isFinite(dpr) ? dpr.toFixed(2) : "",
      s.colorDepth ?? "",
      n.hardwareConcurrency ?? "",
      n.maxTouchPoints ?? 0,
      tz ?? "",
    ].join("|");
  } catch {
    return null;
  }
}

let nho: Promise<string | null> | null = null;

async function tinh(): Promise<string | null> {
  try {
    const subtle = globalThis.crypto?.subtle;
    if (!subtle) return null; // http không an toàn: không có crypto.subtle
    const chuoi = chuoiVanTay();
    if (!chuoi) return null;
    const buf = await subtle.digest("SHA-256", new TextEncoder().encode(chuoi));
    return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return null;
  }
}

/** SHA-256 hex (64 ký tự) của vân tay máy, hoặc `null`. Nhớ đệm trong phiên trang (phần cứng không đổi giữa các lần chấm). */
export function vanTayMay(): Promise<string | null> {
  if (!nho) nho = tinh();
  return nho;
}

/** Chỉ cho test: xoá nhớ đệm. */
export function xoaNhoVanTay(): void {
  nho = null;
}
