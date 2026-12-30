// Hỏi lại trước khi rút hay hủy: bấm xong là đơn sang "Đã hủy", không lấy lại được.
import { useState } from "react";

import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { cauRutLai } from "../../../components/duyet/rutLai";
import "../../../components/duyet/hop-duyet.css";

type CauHoi = { tieuDe: string; cau: string; nut: string; lam: () => unknown };

/** `hoi(...)` mở hộp; `hop` đặt vào màn. Lỗi do chính `lam` tự báo ở màn. */
export function useHoiTruoc() {
  const [ch, setCh] = useState<CauHoi | null>(null);
  const [dang, setDang] = useState(false);
  const lam = async () => {
    if (!ch) return;
    setDang(true);
    try {
      await ch.lam();
    } finally {
      setDang(false);
      setCh(null);
    }
  };
  const hop = (
    <ConfirmDialog tieuDeNhe open={ch !== null} title={ch?.tieuDe ?? ""} message={ch?.cau} confirmLabel={ch?.nut}
      cancelLabel="Giữ lại" danger busy={dang} onCancel={() => !dang && setCh(null)} onConfirm={() => void lam()} />
  );
  return { hoi: setCh, hop };
}

/** Câu hỏi khi rút đơn hay phiếu đang chờ duyệt. */
export const hoiRutLai = (chu: "đơn" | "phiếu", lam: () => unknown): CauHoi =>
  ({ tieuDe: `Rút lại ${chu}?`, cau: cauRutLai(chu), nut: `Rút lại ${chu}`, lam });
