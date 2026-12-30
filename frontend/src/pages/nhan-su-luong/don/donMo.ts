// Đơn đang mở ở ngăn: mở từ một dòng, hoặc theo mã (từ Hộp thư, Công việc), và đọc lại sau mỗi việc.
import { useCallback, useEffect, useRef, useState } from "react";

import { authed } from "../../../api/client";
import { phatToast } from "../../../lib/toastNoi";

/** Lối sang chỗ quyết đơn: màn Công việc (tab Duyệt là tab mở sẵn). */
export const MAN_CONG_VIEC = "cong-viec";

export function useDonMo<T extends { id: number }>(
  token: string,
  duong: "leaves" | "overtime" | "late-early" | "attendance/adjust-requests" | "attendance/devices" | "luong/advances" | "employees/update-requests",
  openDonId?: number,
  navSeq?: number,
) {
  const [don, setDon] = useState<T | null>(null);
  const dang = useRef<number | null>(null);

  const doc = useCallback((id: number) => {
    authed<T>(`/api/${duong}/${id}`, token)
      // Đã đóng hoặc mở đơn khác trong lúc chờ thì bỏ câu trả lời này.
      .then((r) => { if (dang.current === id) setDon(r); })
      .catch((e) => {
        if (dang.current !== id) return;
        phatToast(e instanceof Error ? e.message : "Không mở được đơn.", "warn");
      });
  }, [token, duong]);

  const mo = useCallback((r: T) => { dang.current = r.id; setDon(r); }, []);
  /** Mở theo mã rồi đọc bản đầy đủ: dòng ở danh sách thiếu người duyệt, giờ đã ghi. */
  const moTheoMa = useCallback((id: number) => { dang.current = id; doc(id); }, [doc]);
  const dong = useCallback(() => { dang.current = null; setDon(null); }, []);
  const taiLai = useCallback(() => { if (dang.current != null) doc(dang.current); }, [doc]);

  useEffect(() => {
    if (!openDonId) return;
    dang.current = openDonId;
    doc(openDonId);
  }, [openDonId, navSeq, doc]);

  return { don, mo, moTheoMa, dong, taiLai };
}
