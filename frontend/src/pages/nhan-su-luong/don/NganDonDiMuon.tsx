// Ngăn một phiếu đi muộn, về sớm: đổi phiếu thành các ô của ngăn chung. Loại này không có xin hủy.
import type { ReactNode } from "react";

import type { LateEarlyRequest } from "../../../api/client";
import { fmtDateISO, fmtDateTimePhut } from "../../../utils/format";
import { gioPhut, minToHhmm } from "../tang-ca/shared/helpers";
import { NganDon } from "./NganDon";

export function NganDonDiMuon({ token, don, nut, onDong, onThayDoi }: {
  token: string;
  don: LateEarlyRequest;
  nut?: (rutDuoc: boolean, choQuyet: boolean) => ReactNode;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="di_muon"
      id={don.id}
      tieuDe={`Đi muộn, về sớm của ${don.employee_name ?? `NV#${don.employee_id}`}`}
      trangThai={don.status}
      thongTin={[
        { nhan: "Ngày công", giaTri: fmtDateISO(don.work_date) },
        { nhan: "Vắng mặt", giaTri: `${minToHhmm(don.from_minute)} đến ${minToHhmm(don.to_minute)}` },
        { nhan: "Thời gian", giaTri: gioPhut(don.minutes) },
        { nhan: "Trừ phép", giaTri: don.leave_type_name },
        { nhan: "Lý do", giaTri: don.reason },
        { nhan: "Gửi lúc", giaTri: don.created_at ? fmtDateTimePhut(don.created_at) : "" },
        { nhan: "Người duyệt", giaTri: don.status === "rejected" ? "" : don.decided_by_name },
        { nhan: "Duyệt lúc", giaTri: don.decided_at && don.status !== "pending" && don.status !== "rejected" ? fmtDateTimePhut(don.decided_at) : "" },
        { nhan: "Ghi chú duyệt", giaTri: don.status === "rejected" ? "" : don.decision_note },
      ]}
      tuChoi={{ luc: don.decided_at, ai: don.decided_by_name, lyDo: don.decision_note }}
      nut={nut}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
