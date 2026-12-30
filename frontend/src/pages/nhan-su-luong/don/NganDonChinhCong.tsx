// Ngăn một yêu cầu chỉnh công. Ba ô người duyệt nhập (giờ, sang hôm sau, lỗi do ai) nằm ở hộp Duyệt.
import type { AdjustRequest } from "../../../api/client";
import { fmtDateISO, fmtDateTimePhut } from "../../../utils/format";
import { FAULT_OPTIONS } from "../cham-cong/shared/constants";
import { NganDon } from "./NganDon";

export function NganDonChinhCong({ token, don, onDong, onThayDoi }: {
  token: string;
  don: AdjustRequest;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  const xong = don.status === "approved";
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="chinh_cong"
      id={don.id}
      tieuDe={`Chỉnh công của ${don.employee_name ?? `NV#${don.employee_id}`}`}
      trangThai={don.status}
      thongTin={[
        { nhan: "Ngày công", giaTri: fmtDateISO(don.work_date) },
        { nhan: "Vào hay ra", giaTri: don.check_type === "in" ? "Vào" : "Ra" },
        { nhan: "Giờ đề nghị", giaTri: don.suggested_time ? `${don.suggested_time}${don.suggested_next_day ? " (hôm sau)" : ""}` : "Chưa ghi" },
        { nhan: "Giờ đã ghi", giaTri: don.logged_time ? `${don.logged_time}${don.logged_next_day ? " (hôm sau)" : ""}` : "" },
        { nhan: "Lý do", giaTri: don.reason },
        { nhan: "Gửi lúc", giaTri: don.created_at ? fmtDateTimePhut(don.created_at) : "" },
        { nhan: "Lỗi do ai", giaTri: xong ? FAULT_OPTIONS.find((o) => o.value === don.fault_party)?.label : "" },
        { nhan: "Người duyệt", giaTri: xong ? don.decided_by_name : "" },
        { nhan: "Duyệt lúc", giaTri: xong && don.decided_at ? fmtDateTimePhut(don.decided_at) : "" },
        { nhan: "Ghi chú duyệt", giaTri: xong ? don.decision_note : "" },
      ]}
      tuChoi={{ luc: don.decided_at, ai: don.decided_by_name ?? null, lyDo: don.decision_note }}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
