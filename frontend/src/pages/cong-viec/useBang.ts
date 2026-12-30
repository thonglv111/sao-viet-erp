// Một trang của bảng việc: đọc theo bộ lọc, đọc lại khi có người chia, nhận, trả (SSE) và mỗi phút.
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { viecBangApi, type BangViec, type LocViecBang } from "../../api/phanViec";
import { SU_KIEN_HOP_THU } from "../../lib/demHopThu";

export const loiCua = (e: unknown) => (e instanceof Error ? e.message : "Chưa thực hiện được. Thử lại.");

/** Gọi `lam` khi có việc đổi (SSE hay thao tác vừa xong) và mỗi phút một lần. */
export function useKhiViecDoi(lam: () => void) {
  useEffect(() => {
    let hen: ReturnType<typeof setTimeout> | undefined;
    const doi = () => { clearTimeout(hen); hen = setTimeout(lam, 300); };
    window.addEventListener(SU_KIEN_HOP_THU, doi);
    const nhip = setInterval(lam, 60_000);
    return () => { clearTimeout(hen); clearInterval(nhip); window.removeEventListener(SU_KIEN_HOP_THU, doi); };
  }, [lam]);
}

export function useBang(token: string, loc: LocViecBang, onTrangTrong: (trangCuoi: number) => void) {
  const [du, setDu] = useState<(BangViec & { bayGio: number }) | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangTai, setDangTai] = useState(true);
  const [nhip, setNhip] = useState(0);
  const khoa = JSON.stringify(loc);
  const taiLai = useCallback(() => setNhip((n) => n + 1), []);

  useEffect(() => {
    let song = true;
    setDangTai(true);
    const l = JSON.parse(khoa) as LocViecBang;
    viecBangApi.bang(token, l)
      .then((ra) => {
        if (!song) return;
        // Việc ở trang cuối vừa hết thì lùi về trang còn dòng.
        if (!ra.rows.length && ra.total > 0 && l.page > 1) onTrangTrong(Math.ceil(ra.total / l.pageSize));
        setDu({ ...ra, bayGio: Date.now() });
        setLoi(null);
      })
      .catch((e: unknown) => song && setLoi(loiCua(e)))
      .finally(() => song && setDangTai(false));
    return () => { song = false; };
  }, [token, khoa, nhip, onTrangTrong]);
  useKhiViecDoi(taiLai);

  return { du, loi, dangTai, taiLai };
}

export function useRong(mq: string): boolean {
  return useSyncExternalStore(
    (bao) => {
      const m = window.matchMedia?.(mq);
      m?.addEventListener("change", bao);
      return () => m?.removeEventListener("change", bao);
    },
    () => window.matchMedia?.(mq).matches ?? false,
  );
}
