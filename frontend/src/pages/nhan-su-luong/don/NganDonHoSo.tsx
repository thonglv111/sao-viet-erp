// Ngăn một đề nghị cập nhật hồ sơ: đổi gì thành gì, quy trình và nút quyết của người đang giữ việc.
import type { UpdateRequest } from "../../../api/client";
import { fmtDateTimePhut } from "../../../utils/format";
import { REQ_FIELD_LABEL } from "../nhan-su/shared/constants";
import { reqQuaDai } from "../nhan-su/shared/helpers";
import { CAU_CHE, coSoChe, giaTriDeNghi } from "./deNghiHoSo";
import { NganDon } from "./NganDon";

export function NganDonHoSo({ token, don, onDong, onThayDoi }: {
  token: string;
  don: UpdateRequest;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  const cho = don.status === "pending";
  const quaDai = cho ? reqQuaDai(don.changes) : [];
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="cap_nhat_ho_so"
      id={don.id}
      tieuDe={`Cập nhật hồ sơ của ${don.employee_name ?? `NV#${don.employee_id}`}`}
      trangThai={don.status}
      thongTin={[
        ...Object.entries(don.changes).map(([k, v]) => ({
          nhan: REQ_FIELD_LABEL[k] ?? k,
          // Đã quyết xong thì hồ sơ có thể đã mang giá trị mới, chỉ ghi giá trị đã đề nghị.
          giaTri: cho
            ? `${giaTriDeNghi(k, don.current?.[k], "chưa có")} thành ${giaTriDeNghi(k, v, "bỏ trống")}`
            : giaTriDeNghi(k, v, "bỏ trống"),
        })),
        { nhan: "Số đang che", giaTri: coSoChe(don) ? CAU_CHE : "" },
        { nhan: "Quá dài", giaTri: quaDai.length ? `${quaDai.join("; ")}. Duyệt sẽ bị chặn.` : "" },
        { nhan: "Lý do", giaTri: don.reason },
        { nhan: "Gửi lúc", giaTri: fmtDateTimePhut(don.created_at) },
        { nhan: "Người quyết", giaTri: don.decided_by_name },
        { nhan: "Quyết lúc", giaTri: don.decided_at ? fmtDateTimePhut(don.decided_at) : "" },
      ]}
      tuChoi={{ luc: don.decided_at, ai: don.decided_by_name ?? null, lyDo: don.decision_note ?? null }}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
