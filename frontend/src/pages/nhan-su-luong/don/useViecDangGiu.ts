// Dòng nào đang hiện mà chờ CHÍNH người xem: nút quyết ở dòng chỉ hiện cho những dòng đó.
import { useCallback, useEffect, useState } from "react";

import { authed } from "../../../api/client";
import { SU_KIEN_HOP_THU } from "../../../lib/demHopThu";

/** Số mã gửi mỗi lần, để địa chỉ không dài quá mức máy chủ nhận. */
const MOI_LAN = 500;

export function useViecDangGiu(token: string, loai: string, ids: readonly number[], tick?: unknown) {
  const [ds, setDs] = useState<ReadonlySet<number>>(new Set());
  const [loi, setLoi] = useState<string | null>(null);
  const [lan, setLan] = useState(0);
  const thuLai = useCallback(() => setLan((n) => n + 1), []);
  useEffect(() => {
    window.addEventListener(SU_KIEN_HOP_THU, thuLai);
    return () => window.removeEventListener(SU_KIEN_HOP_THU, thuLai);
  }, [thuLai]);
  const khoa = ids.join(",");
  useEffect(() => {
    if (!khoa) return;
    let bo = false;
    const ma = khoa.split(",");
    const phan = Array.from({ length: Math.ceil(ma.length / MOI_LAN) }, (_, i) => ma.slice(i * MOI_LAN, (i + 1) * MOI_LAN));
    Promise.all(phan.map((p) =>
      authed<{ recordIds: number[] }>(`/api/duyet/tasks/holding?type=${loai}&ids=${p.join(",")}`, token)))
      .then((r) => {
        if (bo) return;
        setDs(new Set(r.flatMap((x) => x.recordIds)));
        setLoi(null);
      })
      // Đọc hỏng thì giữ kết quả cũ: rỗng hoá là nút Duyệt biến mất mà không ai biết vì sao.
      .catch((e: unknown) => {
        if (!bo) setLoi(e instanceof Error ? e.message : "Không đọc được việc đang chờ bạn.");
      });
    return () => { bo = true; };
  }, [token, loai, khoa, tick, lan]);
  return { ds, loi, thuLai };
}
