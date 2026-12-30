// Tab và bộ lọc Hộp thư: ghi vào địa chỉ (tải lại không mất) và nhớ trong trình duyệt cho lần mở sau.
import type { TabHopThu } from "../../api/hopThu";
import { docThamSoMan } from "../ke-toan/shared/urlMan";

export interface LocNho {
  tab: TabHopThu | null;
  loai: string;
  quaHan: boolean;
  q: string;
}

const KHO = "svn.hopthu.loc";
const TAB: readonly string[] = ["all", "todo", "unread", "done"];
const laTab = (v: unknown): TabHopThu | null => (typeof v === "string" && TAB.includes(v) ? (v as TabHopThu) : null);

/** Địa chỉ có ghi bộ lọc thì theo địa chỉ, không thì theo lần trước. Từ khoá tìm không nhớ qua lần mở. */
export function locLucMo(): LocNho {
  const p = docThamSoMan("hop-thu");
  if (p && ["muc", "loaitin", "quahan", "tim"].some((k) => p.has(k))) {
    return { tab: laTab(p.get("muc")), loai: p.get("loaitin") ?? "", quaHan: p.get("quahan") === "1", q: p.get("tim") ?? "" };
  }
  let cu: Partial<LocNho> = {};
  try {
    cu = JSON.parse(window.localStorage.getItem(KHO) ?? "{}") as Partial<LocNho>;
  } catch {
    // Kho hỏng hay bị chặn: mở như lần đầu.
  }
  return { tab: laTab(cu.tab), loai: typeof cu.loai === "string" ? cu.loai : "", quaHan: cu.quaHan === true, q: "" };
}

/** Chỉ gọi khi người dùng tự bấm: liên kết mở thẳng một tin không đổi thói quen đã nhớ. */
export function nhoLoc(them: Partial<Omit<LocNho, "q">>): void {
  try {
    const cu = JSON.parse(window.localStorage.getItem(KHO) ?? "{}") as object;
    window.localStorage.setItem(KHO, JSON.stringify({ ...cu, ...them }));
  } catch {
    // Không nhớ được thì thôi.
  }
}
