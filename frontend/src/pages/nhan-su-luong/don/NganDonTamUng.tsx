// Ngăn một phiếu tạm ứng hay lương đợt 1: thông tin, quy trình và nút quyết của người đang giữ việc.
import type { SalaryAdvance } from "../../../api/client";
import { fmtDate, fmtDateTimePhut } from "../../../utils/format";
import { money } from "../luong/shared/helpers";
import { NganDon } from "./NganDon";

export function NganDonTamUng({ token, don, onDong, onThayDoi }: {
  token: string;
  don: SalaryAdvance;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  const loai = don.kind === "luong_dot_1" ? "Lương đợt 1" : "Tạm ứng";
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="tam_ung"
      id={don.id}
      tieuDe={`${loai} của ${don.employee_name ?? `NV#${don.employee_id}`}`}
      trangThai={don.status === "approved" ? "cho_chi" : don.status}
      thongTin={[
        { nhan: "Mã phiếu", giaTri: don.code },
        { nhan: "Số tiền", giaTri: `${money(don.amount)}đ` },
        { nhan: "Kỳ lương", giaTri: `${String(don.period_month).padStart(2, "0")}/${don.period_year}` },
        { nhan: "Ngày ứng", giaTri: fmtDate(don.advance_date) },
        { nhan: "Lý do", giaTri: don.reason },
        { nhan: "Lập lúc", giaTri: don.created_at ? fmtDateTimePhut(don.created_at) : "" },
        { nhan: "Phiếu chi", giaTri: don.phieu_chi_code },
        { nhan: "Ghi chú duyệt", giaTri: don.status === "approved" || don.status === "paid" ? don.decision_note : "" },
      ]}
      tuChoi={{ ai: null, lyDo: don.decision_note ?? null }}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
