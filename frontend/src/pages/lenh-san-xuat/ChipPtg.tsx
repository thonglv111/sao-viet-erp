// Mã phiếu tính giá trên đầu lệnh sản xuất. Không có quyền xem Tính giá thì chỉ là chữ.
import { Icon } from "../../components/Icons";
import { useCan } from "../../auth/permissions";

export function ChipPtg({ ma, onMo }: { ma: string; onMo: () => void }) {
  const can = useCan();
  const noiDung = <><Icon name="clipboard" size={13} /> {ma}</>;
  if (!can("tinh_gia_thanh", "read")) return <span className="khsx-chip-tag">{noiDung}</span>;
  return (
    <button type="button" className="khsx-chip-btn khsx-chip-btn--accent" onClick={onMo}>
      {noiDung}
    </button>
  );
}
