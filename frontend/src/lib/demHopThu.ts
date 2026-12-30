// Mọi con số của Hộp thư (menu, chuông, tab) và số cạnh Công việc lấy từ MỘT lượt hỏi `/api/hop-thu/dem`
// ở đây, không chỗ nào tự đếm. `nhacHopThu()` báo "có thể đã đổi": khung app gọi khi SSE tới, màn Hộp thư gọi sau khi thao tác.
import { useEffect, useMemo, useSyncExternalStore } from "react";

import { hopThuApi, type DemHopThu } from "../api/hopThu";
import { AN_KHAI_PHAN_VIEC } from "../components/phan-viec/anPhanViec";
import { mocDuyet, useViecDaTru } from "./duyetDaTru";

export const SU_KIEN_HOP_THU = "svn:hop-thu-doi";
/** Nhiều sự kiện dồn dập (duyệt cả lô) chỉ hỏi máy chủ một lần. */
const GOP_MS = 300;

let dem: DemHopThu | null = null;
let mocCuaDem = 0;
let token: string | null = null;
let hen: ReturnType<typeof setTimeout> | null = null;
let lan = 0;
const nghe = new Set<() => void>();

async function hoi() {
  hen = null;
  const t = token;
  if (!t) return;
  const cua = ++lan;
  const moc = mocDuyet();
  try {
    const ra = await hopThuApi.dem(t);
    if (cua !== lan || t !== token) return;
    dem = ra;
    mocCuaDem = moc;
    for (const f of nghe) f();
  } catch {
    // Giữ số cũ; lần báo sau hỏi lại.
  }
}

function henHoi(ms = GOP_MS) {
  if (hen === null) hen = setTimeout(() => void hoi(), ms);
}

export function nhacHopThu(): void {
  window.dispatchEvent(new Event(SU_KIEN_HOP_THU));
}

if (typeof window !== "undefined") window.addEventListener(SU_KIEN_HOP_THU, () => henHoi());

const dangKy = (f: () => void) => {
  nghe.add(f);
  return () => void nghe.delete(f);
};

/** `congViec` là số cạnh Công việc: đơn chờ tôi duyệt, thêm việc của tôi và việc chưa ai nhận khi có phân việc.
 *  `mayChu` là số đúng như máy chủ trả, chưa trừ việc đang chờ gửi: để biết có gì MỚI tới hay không. */
export function useDemHopThu(tokenMoi: string | null): (DemHopThu & { congViec: number; mayChu: DemHopThu }) | null {
  const so = useSyncExternalStore(dangKy, () => dem);
  useEffect(() => {
    if (tokenMoi === token) return;
    // Đổi người thì không để số của người trước hiện dù một nhịp.
    token = tokenMoi;
    dem = null;
    for (const f of nghe) f();
    if (tokenMoi) henHoi(0);
  }, [tokenMoi]);
  const tru = useViecDaTru(mocCuaDem);
  return useMemo(() => {
    if (!so) return so;
    // Việc đang chờ gửi rời số việc chờ; số chưa đọc chỉ giảm nếu việc đó còn chưa đọc.
    const chuaDoc = (so.unreadTasks ?? []).filter((id) => tru.has(id)).length;
    const pending = Math.max(0, so.pending - tru.size);
    return {
      ...so, pending, congViec: pending + (AN_KHAI_PHAN_VIEC ? 0 : (so.mine ?? 0) + (so.unclaimed ?? 0)),
      total: Math.max(0, so.total - chuaDoc), unread: Math.max(0, so.unread - chuaDoc), mayChu: so,
    };
  }, [so, tru]);
}
