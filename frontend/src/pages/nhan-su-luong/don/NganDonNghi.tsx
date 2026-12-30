// Ngăn một đơn nghỉ: đổi đơn thành các ô của ngăn chung.
import type { ReactNode } from "react";

import type { LeaveRequest } from "../../../api/client";
import { fmtDate, fmtDateTimePhut } from "../../../utils/format";
import { NganDon } from "./NganDon";

export function NganDonNghi({ token, don, nut, onDong, onThayDoi }: {
  token: string;
  don: LeaveRequest;
  nut?: (rutDuoc: boolean, choQuyet: boolean) => ReactNode;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="nghi_phep"
      id={don.id}
      tieuDe={`Nghỉ phép của ${don.employee_name ?? `NV#${don.employee_id}`}`}
      trangThai={don.status}
      thongTin={[
        { nhan: "Loại nghỉ", giaTri: don.leave_type_name },
        { nhan: "Lương", giaTri: don.is_paid === false ? "Không lương" : "Có lương" },
        { nhan: "Từ ngày", giaTri: fmtDate(don.start_date) },
        { nhan: "Đến ngày", giaTri: fmtDate(don.end_date) },
        { nhan: "Số ngày", giaTri: `${don.days} ngày` },
        { nhan: "Lý do", giaTri: don.reason },
        { nhan: "Gửi lúc", giaTri: don.created_at ? fmtDateTimePhut(don.created_at) : "" },
        { nhan: "Người duyệt", giaTri: don.status === "rejected" ? "" : don.decided_by_name },
        { nhan: "Duyệt lúc", giaTri: don.decided_at && don.status !== "pending" && don.status !== "rejected" ? fmtDateTimePhut(don.decided_at) : "" },
        { nhan: "Ghi chú duyệt", giaTri: don.status === "rejected" ? "" : don.decision_note },
      ]}
      tuChoi={{ luc: don.decided_at, ai: don.decided_by_name ?? null, lyDo: don.decision_note ?? null }}
      yc={don.yeu_cau_huy}
      nut={nut}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
