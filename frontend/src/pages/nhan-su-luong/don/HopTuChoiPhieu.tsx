// Từ chối một hay nhiều phiếu ngay trên danh sách: máy chủ bắt ghi lý do.
import { useEffect, useState } from "react";

import { ConfirmDialog } from "../../../components/ConfirmDialog";
import "../../../components/duyet/hop-duyet.css";

export function HopTuChoiPhieu({ mo, tieuDe, cau, dang, onDong, onTuChoi }: {
  mo: boolean;
  tieuDe: string;
  cau?: string;
  dang: boolean;
  onDong: () => void;
  onTuChoi: (lyDo: string) => void;
}) {
  const [lyDo, setLyDo] = useState("");
  useEffect(() => { if (mo) setLyDo(""); }, [mo]);
  return (
    <ConfirmDialog tieuDeNhe open={mo} title={tieuDe} message={cau} confirmLabel="Từ chối" cancelLabel="Thôi" danger
      confirmDisabled={!lyDo.trim()} busy={dang} closeOnBackdrop={false} onCancel={onDong}
      onConfirm={() => lyDo.trim() && onTuChoi(lyDo.trim())}>
      <label className="dy-hop__nhom">
        <span>Vì sao (bắt buộc)</span>
        <textarea className="input dy-hop__chu" autoFocus rows={3} maxLength={255} value={lyDo}
          onChange={(e) => setLyDo(e.target.value)} />
      </label>
    </ConfirmDialog>
  );
}
