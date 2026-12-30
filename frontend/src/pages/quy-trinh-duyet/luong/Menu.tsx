// Menu nổi cạnh nút vừa bấm (dấu cộng, dòng "Từ chối →", nút ba chấm, chấm trạng thái lỗi).
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Check } from "lucide-react";

export function MenuNoi({ neo, onDong, nhan, rong, children, khoaVe }: {
  neo: HTMLElement;
  onDong: () => void;
  nhan: string;
  rong?: number;
  /** Đổi khi nội dung menu đổi (sang danh sách con) để đặt lại chỗ. */
  khoaVe?: string;
  children: ReactNode;
}) {
  const hop = useRef<HTMLDivElement>(null);
  const [cho, setCho] = useState<{ left: number; top: number } | null>(null);
  const dong = useRef(onDong);
  dong.current = onDong;
  useLayoutEffect(() => {
    const r = neo.getBoundingClientRect();
    const w = hop.current?.offsetWidth ?? 220;
    const h = hop.current?.offsetHeight ?? 160;
    const duoi = r.bottom + 4;
    setCho({
      left: Math.max(8, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 8)),
      top: Math.max(8, duoi + h > window.innerHeight - 8 ? r.top - h - 4 : duoi),
    });
  }, [neo, khoaVe]);
  useEffect(() => {
    if (cho) hop.current?.querySelector<HTMLElement>("button:not(:disabled)")?.focus();
  }, [Boolean(cho), khoaVe]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const ngoai = (e: PointerEvent) => { if (!hop.current?.contains(e.target as Node)) dong.current(); };
    const phim = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      dong.current();
      neo.focus();
    };
    document.addEventListener("pointerdown", ngoai, true);
    document.addEventListener("keydown", phim, true);
    return () => {
      document.removeEventListener("pointerdown", ngoai, true);
      document.removeEventListener("keydown", phim, true);
    };
  }, [neo]);
  const len = (e: KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const nut = [...(hop.current?.querySelectorAll<HTMLElement>("button:not(:disabled)") ?? [])];
    const o = nut.indexOf(document.activeElement as HTMLElement);
    nut[(o + (e.key === "ArrowDown" ? 1 : -1) + nut.length) % nut.length]?.focus();
  };
  return createPortal(
    <div ref={hop} role="menu" aria-label={nhan} className="qtl__menu" onKeyDown={len}
      style={{ ...(cho ?? { left: 0, top: 0, visibility: "hidden" }), ...(rong ? { width: rong } : {}) }}>
      {children}
    </div>,
    document.body,
  );
}

export function MucMenu({ children, onClick, icon, chon, khoa, nguy }: {
  children: ReactNode;
  onClick: () => void;
  icon?: ReactNode;
  chon?: boolean;
  khoa?: boolean;
  nguy?: boolean;
}) {
  return (
    <button type="button" role={chon === undefined ? "menuitem" : "menuitemradio"} aria-checked={chon}
      className={`qtl__muc${nguy ? " is-nguy" : ""}`} disabled={khoa} onClick={onClick}>
      {icon}
      <span>{children}</span>
      {chon && <Check size={15} aria-hidden="true" className="qtl__muc-chon" />}
    </button>
  );
}
