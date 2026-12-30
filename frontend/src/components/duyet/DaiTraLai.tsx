// Phiếu bị trả (`road-view.tsx` và `resend-note.ts` của qt-mold): dải đỏ nói ai trả, vì sao, dòng nào cần sửa, và
// ô nhắn đi cùng lần gửi lại. `DaiDaSua` cho người duyệt: vòng này người gửi đã sửa gì.
import { Ban, Undo2 } from "lucide-react";

import type { DuongChungTu } from "../../api/duyet";
import type { DongCanSua } from "./HopTraLai";
import type { DuongNgan } from "./TabQuyTrinh";
import { chuQuyet, tenDaSua } from "./duongDi";
import "./dai-gui.css";

/** Lần trả ở vòng mới nhất, null khi phiếu không đang bị trả. */
export function biTra(duong: DuongChungTu | null | undefined) {
  const vong = duong?.rounds[0];
  return vong?.status === "returned" ? vong.returned : null;
}

export function DaiTraLai({ duong, dong = [], loiNhan, onLoiNhan, tuChoi }: {
  duong: DuongChungTu | null;
  /** Dòng hàng của phiếu đang mở, để gọi tên dòng cần sửa. */
  dong?: readonly DongCanSua[];
  /** Có `onLoiNhan` thì hiện ô nhắn; chỉ người gửi lại mới cần. */
  loiNhan?: string;
  onLoiNhan?: (chu: string) => void;
  /** Loại đơn: hiện cả lượt bị từ chối. Chỉ màn chưa tự nói lý do từ chối ở chỗ khác mới truyền. */
  tuChoi?: string;
}) {
  const vong = duong?.rounds[0];
  const bac = tuChoi !== undefined && vong?.status === "rejected";
  const tra = bac ? vong.returned : biTra(duong);
  if (!tra) return null;
  const can = dong.map((d, i) => ({ ...d, so: i + 1 })).filter((d) => tra.lineIds.includes(d.id));
  const ten = tra.by.name ?? "Người duyệt";
  return (
    <div className="dy-tra">
      <div className="dy-tra__bao" role="alert">
        {bac ? <Ban size={18} aria-hidden="true" /> : <Undo2 size={18} aria-hidden="true" />}
        <div className="dy-tra__chu">
          <span className="dy-tra__ai">
            {ten} {bac ? (chuQuyet(tuChoi).tuChoi?.toLowerCase() ?? "từ chối") : "trả lại"}
          </span>
          <span>{tra.reason || "Không ghi lý do"}</span>
          {can.length > 0 && (
            <ul className="dy-tra__dong" aria-label="Dòng cần sửa">
              {can.map((d) => <li key={d.id}>Sửa dòng {d.so}: {d.ten}</li>)}
            </ul>
          )}
        </div>
      </div>
      {onLoiNhan && !bac && (
        <label className="dy-tra__nhan">
          <span>Nhắn {ten} (không bắt buộc)</span>
          <input className="input" maxLength={500} value={loiNhan ?? ""} onChange={(e) => onLoiNhan(e.target.value)} />
        </label>
      )}
    </div>
  );
}

export function DaiDaSua({ duong }: { duong: DuongNgan | null }) {
  const vong = duong?.rounds[0];
  // Chỉ kể khi vòng đang chạy (qt-mold): bị trả hay đã quyết thì đây là phần sửa của lần gửi trước, đọc tưởng đã gửi lại.
  const ds = vong && vong.status === "running" && vong.round > 1 ? tenDaSua(vong.changes, duong.fieldInfo ?? [], duong.lineFieldInfo ?? []) : [];
  if (!vong || !ds.length) return null;
  return (
    <div className="dy-sua">
      <span>{vong.submitter?.name ?? "Người gửi"} đã sửa và gửi lại</span>
      <ul>{ds.map((c) => <li key={c}>{c}</li>)}</ul>
    </div>
  );
}
