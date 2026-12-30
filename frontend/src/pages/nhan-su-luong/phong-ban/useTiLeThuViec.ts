// Tỷ lệ thử việc chung toàn công ty — chỉ để HIỂN THỊ (read-only) ở form phòng.
import { useEffect, useState } from "react";
import { api } from "../../../api/client";
import { useCan, useTat } from "../../../auth/permissions";

export function useTiLeThuViec(token: string | null): number | null {
  const tat = useTat();
  const can = useCan();
  // Đúng cặp quyền máy chủ đòi ở tham số lương; không có thì khỏi gọi cho nhận 403.
  const duoc = !tat("luong") && (can("luong", "view_salary") || can("luong", "update"));
  const [tiLe, setTiLe] = useState<number | null>(null);
  useEffect(() => {
    if (!token || !duoc) return;
    api.luong.getParams(token)
      .then((p) => setTiLe(p.probation_ratio))
      .catch(() => setTiLe(null));
  }, [token, duoc]);
  return tiLe;
}
