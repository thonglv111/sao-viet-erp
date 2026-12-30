// Hộp Ghép: chỉ mở khi các lệnh đang chọn khác người phụ trách (máy chủ trả `can_chon_nguoi`). Các lệnh
// cùng một người thì bấm Ghép là có bài, không qua hộp này.
import { useState } from "react";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ChonNguoi, type NguoiChon } from "./ChonNguoi";

export function HopGhepLenh({ nguoi, soLenh, maBai, ban, loi, onGhep, onDong }: {
  nguoi: NguoiChon[];
  soLenh: number;
  /** Có = thêm lệnh vào bài này. */
  maBai: string | null;
  ban: boolean;
  loi: string | null;
  onGhep: (nguoiId: number) => void;
  onDong: () => void;
}) {
  const [chon, setChon] = useState<number | null>(null);
  return (
    <ConfirmDialog
      open
      title={maBai ? `Ghép thêm ${soLenh} lệnh vào ${maBai}` : `Ghép ${soLenh} lệnh thành một bài`}
      message="Các lệnh chưa cùng một người phụ trách. Chọn người phụ trách bài, mọi lệnh trong bài sẽ chuyển sang người này."
      confirmLabel="Ghép"
      cancelLabel="Thôi"
      busy={ban}
      error={loi}
      confirmDisabled={chon == null}
      closeOnBackdrop={false}
      onConfirm={() => chon != null && onGhep(chon)}
      onCancel={onDong}
    >
      <ChonNguoi ds={nguoi} chon={chon} onChon={setChon} dangTai={false} trong="Không có ai để chọn." />
    </ConfirmDialog>
  );
}
