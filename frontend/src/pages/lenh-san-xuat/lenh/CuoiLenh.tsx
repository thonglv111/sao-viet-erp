// Cuối trang lệnh: bên trái là ba thứ kế hoạch gõ được, bên phải là chứng từ và người phụ trách.
import { useState } from "react";
import type { LsxDetail } from "../../../api/client";
import { useCan } from "../../../auth/permissions";
import { ngayGio } from "../../keHoachSxShared";
import { ChipPtg } from "../ChipPtg";

export interface NhapThongTin {
  ten: string;
  is_rush: boolean;
  ghi_chu: string;
  so_luong_dat: number;
}

export function CuoiLenh({ d, n, canSua, onSua, onMoDon, onMoPtg }: {
  d: LsxDetail;
  n: NhapThongTin;
  canSua: boolean;
  onSua: (p: Partial<NhapThongTin>) => void;
  onMoDon: (() => void) | null;
  onMoPtg: () => void;
}) {
  const can = useCan();
  const [daChep, setDaChep] = useState(false);
  const chep = () => {
    void navigator.clipboard?.writeText(d.order_no ?? "");
    setDaChep(true);
    setTimeout(() => setDaChep(false), 2000);
  };
  const dong: [string, React.ReactNode][] = [
    ["Đơn hàng", d.order_no && (
      <span className="lenh-don">
        {onMoDon && can("don_hang_ban", "read")
          ? <button type="button" className="khsx-xlink" onClick={onMoDon}>{d.order_no}</button>
          : d.order_no}
        <button type="button" className="khsx-xlink lenh-chep" onClick={chep}>{daChep ? "Đã chép" : "Chép mã"}</button>
      </span>
    )],
    ["PO của khách", d.customer_po_no],
    ["Báo giá", d.quote_number && `${d.quote_number}${d.quote_version_number ? ` v${d.quote_version_number}` : ""}`],
    ["Phiếu tính giá", d.ptg_ma && <ChipPtg ma={d.ptg_ma} onMo={onMoPtg} />],
    ["Kinh doanh phụ trách", d.sale_name],
    ["Người điều phối", d.nguoi_phu_trach_ten],
    ["Bàn giao", ngayGio(d.ban_giao_at)],
    ["Tạo lúc", ngayGio(d.created_at)],
    ["Sửa lúc", ngayGio(d.updated_at)],
  ];
  return (
    <div className="bi-the bi-duoi lenh-cuoi">
      <div className="lenh-cuoi__sua">
        <label className="khsx-field khsx-field--wide">
          <span className="khsx-field__label">Tên lệnh</span>
          <input value={n.ten} readOnly={!canSua} onChange={(e) => onSua({ ten: e.target.value })} />
        </label>
        <button
          type="button"
          role="switch"
          aria-checked={n.is_rush}
          className="lenh-gat"
          disabled={!canSua}
          onClick={() => onSua({ is_rush: !n.is_rush })}
        >
          <span aria-hidden="true" /> Hàng gấp
        </button>
        <label className="khsx-field khsx-field--wide">
          <span className="khsx-field__label">Ghi chú kế hoạch</span>
          <textarea rows={3} value={n.ghi_chu} readOnly={!canSua} onChange={(e) => onSua({ ghi_chu: e.target.value })} />
        </label>
      </div>
      <dl className="lenh-tt">
        {dong.filter(([, v]) => !!v).map(([k, v]) => (
          <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
        ))}
      </dl>
    </div>
  );
}
