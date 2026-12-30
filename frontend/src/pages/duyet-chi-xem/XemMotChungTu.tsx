// Người đang giữ (hoặc đã giữ) việc duyệt mà không có quyền xem cả màn: mở đúng MỘT chứng từ, chỉ xem.
// Máy chủ gác từng đường đọc; ở đây chỉ dựng lại ngăn của đơn mua, phiếu giao và trang chi tiết báo giá.
import { useCallback, useEffect, useState } from "react";

import { ApiError, api, type EnumOption, type PurchaseRequestRow, type SupplierCredit } from "../../api/client";
import { useAuth } from "../../auth/useAuth";
import { QuotationDetailView } from "../BaoGiaPage";
import { NganPhieu } from "../giao-hang/phieu-giao-hang/NganPhieu";
import { NganDonMua } from "../mua-hang/don-mua-chung/NganDonMua";
import "../accounting.css";
import "../purchase.css";

type DiToi = (id: string, params?: any) => void;

export function XemMotBaoGia({ id, navigate, eventTick, tabDau }: {
  id: number; navigate: DiToi; eventTick?: number; tabDau?: "qt";
}) {
  const { token } = useAuth();
  const [statuses, setStatuses] = useState<EnumOption[]>([]);
  useEffect(() => {
    if (token) api.quotations.enums(token).then((r) => setStatuses(r.statuses)).catch(() => {});
  }, [token]);
  return (
    <QuotationDetailView quotationId={id} tabDau={tabDau} statuses={statuses} navigate={navigate} eventTick={eventTick}
      onClose={() => navigate("cong-viec")} onChanged={() => {}} />
  );
}

export function XemMotDonMua({ id, navigate }: { id: number; navigate: DiToi }) {
  const { token } = useAuth();
  const [row, setRow] = useState<PurchaseRequestRow | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const tai = useCallback(() => {
    if (!token) return;
    api.purchaseRequests.get(token, id)
      .then((r) => { setRow(r); setLoi(null); })
      .catch((e) => setLoi(e instanceof ApiError ? e.message : "Không tải được đơn mua."));
  }, [token, id]);
  useEffect(tai, [tai]);
  // Vượt hạn mức nợ nhà cung cấp: người duyệt cần thấy ngay trên đơn. Chỉ nhắc, hỏng thì bỏ qua.
  const [credit, setCredit] = useState<SupplierCredit | null>(null);
  useEffect(() => {
    if (token) api.purchaseRequests.supplierCredit(token, id).then(setCredit).catch(() => setCredit(null));
  }, [token, id]);
  return (
    <>
      {loi && <div className="banner banner--error" role="alert">{loi}</div>}
      {row && (
        <NganDonMua row={row} duongDan="Đơn mua" tabDau="mh" suaDuoc={false} coDuyet credit={credit}
          onDoi={setRow} onLoi={setLoi} onDong={() => navigate("cong-viec")} />
      )}
    </>
  );
}

export function XemMotPhieuGiao({ id, navigate, eventTick = 0 }: { id: number; navigate: DiToi; eventTick?: number }) {
  // Không bọc `.rdx-quote`: kiểu bảng của màn Báo giá sẽ tràn vào ngăn.
  return (
    <>
      <NganPhieu chiXem id={id} eventTick={eventTick} onDong={() => navigate("cong-viec")} onDoi={() => {}} />
    </>
  );
}
