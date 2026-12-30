// Lối tắt sang màn Công việc: ghi số việc đang chờ CHÍNH người xem, không có thì không hiện.
import { useEffect, useState } from "react";

import { authed } from "../../../api/client";
import { Button } from "../../../components/Button";

type Trang = { items: unknown[]; nextCursor: string | null };

export function NutChoDuyet({ token, loai, onMo, tick }: {
  token: string;
  /** Các loại chứng từ cộng chung một số, vd đơn nghỉ và đơn xin hủy. */
  loai: string[];
  onMo: () => void;
  tick?: unknown;
}) {
  const [so, setSo] = useState<{ n: number; con: boolean }>({ n: 0, con: false });
  const khoa = loai.join(",");
  useEffect(() => {
    let bo = false;
    Promise.all(khoa.split(",").map((l) =>
      authed<Trang>(`/api/duyet/tasks?view=pending&type=${l}&limit=100`, token)))
      .then((ds) => {
        if (!bo) setSo({ n: ds.reduce((t, x) => t + (x.items?.length ?? 0), 0), con: ds.some((x) => x.nextCursor) });
      })
      .catch(() => !bo && setSo({ n: 0, con: false }));
    return () => { bo = true; };
  }, [token, khoa, tick]);
  if (!so.n) return null;
  return <Button variant="secondary" onClick={onMo}>Đơn chờ bạn duyệt ({so.n}{so.con ? "+" : ""})</Button>;
}
