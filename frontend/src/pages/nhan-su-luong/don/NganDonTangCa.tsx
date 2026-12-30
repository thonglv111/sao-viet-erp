// Ngăn một phiếu tăng ca: đổi phiếu thành các ô của ngăn chung.
import type { ReactNode } from "react";

import type { OvertimeRequest } from "../../../api/client";
import { fmtDateISO, fmtDateTimePhut } from "../../../utils/format";
import { gioPhut, minToHhmm } from "../tang-ca/shared/helpers";
import { NganDon } from "./NganDon";

export function NganDonTangCa({ token, don, nut, onDong, onThayDoi }: {
  token: string;
  don: OvertimeRequest;
  nut?: (rutDuoc: boolean, choQuyet: boolean) => ReactNode;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="tang_ca"
      id={don.id}
      tieuDe={`Tăng ca của ${don.employee_name ?? `NV#${don.employee_id}`}`}
      trangThai={don.status}
      thongTin={[
        { nhan: "Ngày công", giaTri: fmtDateISO(don.work_date) },
        { nhan: "Giờ tăng ca", giaTri: `${minToHhmm(don.from_minute)} đến ${minToHhmm(don.to_minute)}` },
        { nhan: "Số giờ", giaTri: gioPhut(don.minutes) },
        { nhan: "Lý do", giaTri: don.reason },
        { nhan: "Gửi lúc", giaTri: don.created_at ? fmtDateTimePhut(don.created_at) : "" },
        { nhan: "Người duyệt", giaTri: don.status === "rejected" ? "" : don.decided_by_name },
        { nhan: "Duyệt lúc", giaTri: don.decided_at && don.status !== "pending" && don.status !== "rejected" ? fmtDateTimePhut(don.decided_at) : "" },
        { nhan: "Ghi chú duyệt", giaTri: don.status === "rejected" ? "" : don.decision_note },
      ]}
      tuChoi={{ luc: don.decided_at, ai: don.decided_by_name, lyDo: don.decision_note }}
      yc={don.yeu_cau_huy}
      nut={nut}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
