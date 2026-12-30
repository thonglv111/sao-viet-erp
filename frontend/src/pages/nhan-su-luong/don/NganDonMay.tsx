// Ngăn một máy chấm công chờ duyệt (hoặc đã xử lý).
import type { DeviceRow } from "../../../api/client";
import { fmtDateTimePhut } from "../../../utils/format";
import { NganDon } from "./NganDon";

const TRANG_THAI: Record<string, string> = { cho_duyet: "pending", tu_choi: "rejected", huy: "cancelled" };

export function NganDonMay({ token, don, onDong, onThayDoi }: {
  token: string;
  don: DeviceRow;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  const tuChoi = don.trang_thai === "tu_choi";
  return (
    <NganDon
      key={don.id}
      token={token}
      loai="may_cham_cong"
      id={don.id}
      tieuDe={`Máy chấm công của ${don.ten_nhan_vien ?? `NV#${don.employee_id}`}`}
      trangThai={TRANG_THAI[don.trang_thai] ?? don.trang_thai}
      thongTin={[
        { nhan: "Máy", giaTri: don.ten_may },
        { nhan: "Cách chấm", giaTri: don.loai === "app" ? "App" : "Trình duyệt" },
        { nhan: "Phòng ban", giaTri: don.phong_ban },
        { nhan: "Gửi lúc", giaTri: fmtDateTimePhut(don.requested_at) },
        { nhan: "Đang dùng trước đó", giaTri: don.may_dang_dung_cu },
        { nhan: "Lưu ý", giaTri: don.trung_voi ? `Có thể cùng một điện thoại với máy chấm công của ${don.trung_voi}.` : "" },
        { nhan: "Người duyệt", giaTri: tuChoi ? "" : don.decided_by_name },
        { nhan: "Duyệt lúc", giaTri: !tuChoi && don.decided_at ? fmtDateTimePhut(don.decided_at) : "" },
        { nhan: "Ghi chú", giaTri: tuChoi ? "" : don.decision_note },
      ]}
      tuChoi={{ luc: don.decided_at, ai: don.decided_by_name ?? null, lyDo: don.decision_note ?? null }}
      onDong={onDong}
      onThayDoi={onThayDoi}
    />
  );
}
