// Đã bấm Duyệt thì mọi con số trừ ngay, cùng lúc với dòng; Hoàn tác hay máy chủ báo lỗi thì cộng lại.
// Máy chủ nhận rồi vẫn trừ tiếp cho tới khi nơi đang hiện số đọc lại được số mới, để số không nhảy ngược.
import { useMemo, useSyncExternalStore } from "react";

interface Kho {
  dangCho: ReadonlySet<string>;
  /** Việc máy chủ đã nhận → nhịp lúc nhận. */
  xong: ReadonlyMap<string, number>;
}

let kho: Kho = { dangCho: new Set(), xong: new Map() };
let nhip = 0;
const nghe = new Set<() => void>();

function dat(moi: Partial<Kho>) {
  kho = { ...kho, ...moi };
  for (const f of nghe) f();
}

export const datDangDuyet = (dangCho: ReadonlySet<string>) => dat({ dangCho });

export function ghiDaDuyet(ids: readonly string[]) {
  if (!ids.length) return;
  const xong = new Map(kho.xong);
  nhip += 1;
  for (const i of ids) xong.set(i, nhip);
  dat({ xong });
}

/** Lấy TRƯỚC khi hỏi máy chủ, giữ cùng câu trả lời. */
export const mocDuyet = () => nhip;

const dangKy = (f: () => void) => {
  nghe.add(f);
  return () => void nghe.delete(f);
};

/** Các việc phải trừ khỏi một con số hay một danh sách đọc từ lúc `moc`. */
export function useViecDaTru(moc: number): ReadonlySet<string> {
  const k = useSyncExternalStore(dangKy, () => kho);
  return useMemo(() => {
    const ra = new Set(k.dangCho);
    for (const [id, luc] of k.xong) if (luc > moc) ra.add(id);
    return ra;
  }, [k, moc]);
}
