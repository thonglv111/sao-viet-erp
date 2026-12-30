// Người được luồng giao duyệt mà không mở được màn Lương hay tab Tạm ứng: chỉ đúng MỘT phiếu trong ngăn,
// không nạp danh sách nào. Máy chủ gác đường đọc (người đang giữ hoặc đã giữ việc).
import type { SalaryAdvance } from "../../api/client";
import { useAuth } from "../../auth/useAuth";
import { useDonMo } from "../nhan-su-luong/don/donMo";
import { NganDonTamUng } from "../nhan-su-luong/don/NganDonTamUng";

export function XemMotTamUng({ id, navSeq, navigate }: {
  id: number; navSeq?: number; navigate?: (id: string) => void;
}) {
  const { token } = useAuth();
  const { don, dong, taiLai } = useDonMo<SalaryAdvance>(token ?? "", "luong/advances", id, navSeq);
  return (
    <main className="ns">
      {don && token && (
        <NganDonTamUng token={token} don={don} onDong={() => { dong(); navigate?.("cong-viec"); }} onThayDoi={taiLai} />
      )}
    </main>
  );
}
