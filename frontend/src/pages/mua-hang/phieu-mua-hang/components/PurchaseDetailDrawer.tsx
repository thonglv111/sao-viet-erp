// Ngăn CHI TIẾT ĐƠN MUA ở màn Mua hàng — phương án 3 (07/10/2026): thân ngăn là `NganDonMua` dùng
// CHUNG với Kế toán; ở đây chỉ còn cụm nút đầu ngăn và các việc trên đợt giao của Thu mua.
import type { Dispatch, ReactNode, SetStateAction } from "react";
import {
  api,
  type MuaChoLenh,
  type PurchaseDeliveryRow,
  type PurchaseRequestRow,
} from "../../../../api/client";
import { useAuth } from "../../../../auth/useAuth";
import { useCan, useTat } from "../../../../auth/permissions";
import { Button } from "../../../../components/Button";
import { Icon } from "../../../../components/Icons";
import { NganDonMua } from "../../don-mua-chung/NganDonMua";
import { DaiGuiDuyet } from "./DaiGuiDuyet";
import { GHI_DOT_DUOC } from "../shared/constants";
import { useHanMucNcc } from "./useHanMucNcc";
import type {
  CloseModalState,
  DeletingDeliveryState,
  DeliveryModalState,
  ReasonModalState,
  ReceiveModalState,
} from "../shared/types";

export function PurchaseDetailDrawer({
  selected,
  setSelectedId,
  openYcmh,
  onMoLenh,
  onMoNcc,
  canUpdate,
  canApprovePurchase,
  updateRow,
  setError,
  actionBusy,
  runAction,
  openEdit,
  nhapKhoTuDot,
  xemYeuCauNhap,
  setReceiveModal,
  setReasonModal,
  setDeliveryModal,
  setDeletingDelivery,
  setCloseModal,
  viecLam,
}: {
  viecLam?: { dau: ReactNode; nut: ReactNode };
  selected: PurchaseRequestRow;
  setSelectedId: Dispatch<SetStateAction<number | null>>;
  /** Thiếu = không có ô Xem màn Yêu cầu mua hàng ⇒ mã chỉ hiện dạng chữ. */
  openYcmh?: (code: string) => void;
  onMoLenh?: (l: MuaChoLenh) => void;
  /** Mở hồ sơ NCC — thiếu = không có quyền xem màn Nhà cung cấp. */
  onMoNcc?: (supplierId: number) => void;
  canUpdate: boolean;
  canApprovePurchase: boolean;
  updateRow: (next: PurchaseRequestRow) => void;
  setError: (message: string | null) => void;
  actionBusy: string | null;
  runAction: (
    row: PurchaseRequestRow,
    key: string,
    fn: () => Promise<PurchaseRequestRow>,
  ) => Promise<void>;
  openEdit: (row: PurchaseRequestRow) => void;
  nhapKhoTuDot: (row: PurchaseRequestRow, dot: PurchaseDeliveryRow) => void;
  xemYeuCauNhap: (dot: PurchaseDeliveryRow) => void;
  setReceiveModal: Dispatch<SetStateAction<ReceiveModalState | null>>;
  setReasonModal: Dispatch<SetStateAction<ReasonModalState | null>>;
  setDeliveryModal: Dispatch<SetStateAction<DeliveryModalState | null>>;
  setDeletingDelivery: Dispatch<SetStateAction<DeletingDeliveryState | null>>;
  setCloseModal: Dispatch<SetStateAction<CloseModalState | null>>;
}) {
  const { token } = useAuth();
  const can = useCan();
  const khongDuyet = useTat()("duyet_don_mua");
  // "Nhập kho" nhảy sang màn Kho, tab Đề nghị nhập với form điền sẵn ⇒ hỏi đúng ô mở tab đó
  // (`kho:request`), KHÔNG phải `kho:create` — bộ phận mua hàng có `request` mà không có `create`.
  const coQuyenNhapKho = can("kho", "request");
  // Lưu đợt giao = tạo luôn yêu cầu NHẬP kho (20/10/2026) ⇒ ghi / sửa / xoá đợt đòi cả ô đó — ma
  // trận bày nó dưới dòng Mua hàng thành ô "Ghi đợt giao". Máy chủ gác y hệt.
  const ghiDotDuoc = (row: PurchaseRequestRow) =>
    canUpdate && coQuyenNhapKho && GHI_DOT_DUOC.includes(row.status);

  // Hạn mức và tiền đang nợ NCC (15/10/2026): trước đây chỉ ngăn Kế toán nạp, người lập đơn và đặt
  // cọc không biết NCC đã vượt hạn mức.
  const credit = useHanMucNcc(token, selected);

  // Cụm nút đầu ngăn — cùng kiểu với ngăn Yêu cầu mua: nút thường có icon, VIỆC TIẾP THEO của đơn
  // (Đã đặt hàng / Ghi đợt giao) tô màu và đứng cuối bên phải; In, Sửa, Hủy để trơn.
  // Trước 11/10/2026 dùng `RowActionButton` (nút cỡ ô bảng, padding 2px) nên đầu ngăn trông lép.
  function actionButtons(row: PurchaseRequestRow) {
    const busy = (key: string) => actionBusy === `${key}:${row.id}`;
    const canEdit =
      canUpdate && (row.status === "draft" || row.status === "rejected");
    return (
      <>
        {/* "Xem chi tiết" đã bỏ: bấm vào DÒNG là mở drawer, mà nút này lại nằm TRONG drawer nên
            thừa. Thao tác nằm GỌN trong bản ghi (drawer), không còn cột "Thao tác" ngoài dòng
            (24/08/2026). */}
        {/* Nút "In phiếu" đã gỡ ở mọi trạng thái (15/10/2026, user yêu cầu ẩn). */}
        {canEdit && (
          <Button variant="ghost" onClick={() => openEdit(row)}>
            <Icon name="pencil" size={14} /> Sửa
          </Button>
        )}
        {/* Máy chủ quyết ai huỷ được, ở trạng thái nào (`PurchaseService.cancel`). */}
        {row.duoc_huy && (
          <Button
            variant="ghost"
            loading={busy("cancel")}
            onClick={() =>
              setReasonModal({ kind: "cancel", row, reason: "", error: null })
            }
          >
            <Icon name="ban" size={14} /> Hủy phiếu
          </Button>
        )}
        {/* "Đóng đơn" chỉ có nghĩa khi còn hàng chưa về: nhà cung cấp báo không giao nốt. Server đòi
            `thu_mua:approve` + lý do. */}
        {canUpdate && canApprovePurchase && row.status === "partially_received" && (
          <Button
            variant="ghost"
            onClick={() => setCloseModal({ row, reason: "", error: null })}
          >
            <Icon name="packageCheck" size={14} /> Đóng đơn
          </Button>
        )}
        {/* Sửa số thực nhận: chỉ cho đơn KHÔNG theo đợt — đơn theo đợt thì sửa ở đúng đợt giao
            đó, sửa ở đây sẽ bị nhánh dẫn xuất ghi đè trong im lặng (server chặn).
            Nút "Đã nhận (giao một lần)" và "Mở lại đơn" ĐÃ GỠ (12/08/2026); endpoint vẫn giữ. */}
        {canUpdate &&
          canApprovePurchase &&
          row.status === "received" &&
          row.deliveries.length === 0 && (
            <Button
              variant="ghost"
              onClick={() => setReceiveModal({ row, mode: "edit" })}
            >
              <Icon name="pencil" size={14} /> Sửa số nhận
            </Button>
          )}
        {/* Nút Trả lại, Duyệt, Rút lại nằm ở bộ duyệt theo luồng (`coDuyet` của `NganDonMua`), chỉ hiện cho
            người đang giữ việc. Nút GỬI DUYỆT nằm ở dải "Tiếp theo: gửi duyệt" để đi cùng ô cọc. */}
        {canUpdate && row.status === "approved" && (
          <Button
            variant="accent"
            loading={busy("purchased")}
            onClick={() =>
              runAction(row, "purchased", () =>
                api.purchaseRequests.markPurchased(token!, row.id),
              )
            }
          >
            <Icon name="bag" size={14} /> Đã đặt hàng
          </Button>
        )}
        {/* GHI ĐỢT GIAO — đường CHÍNH để hàng về vào hệ từ 06/08/2026. Hàng về tới đâu nợ tới đó;
            giao đủ thì phiếu tự lên "Đã nhận", không ai phải bấm. */}
        {ghiDotDuoc(row) && (
          <Button
            variant="accent"
            onClick={() => setDeliveryModal({ row, delivery: null })}
          >
            <Icon name="truck" size={14} /> Ghi đợt giao
          </Button>
        )}
      </>
    );
  }

  return (
    <NganDonMua
      key={selected.id}
      row={selected}
      duongDan="Mua hàng"
      tabDau="mh"
      hanhDong={actionButtons(selected)}
      tiepTheo={
        // Chờ duyệt thì khoá (muốn sửa cọc phải Rút lại); còn dải chỉ khi đơn kẹt hay bản cài không duyệt.
        canUpdate && (["draft", "rejected"].includes(selected.status)
          || (selected.status === "pending_approval" && (khongDuyet || selected.ket_duyet))) ? (
          <DaiGuiDuyet
            row={selected}
            credit={credit}
            guiBusy={actionBusy === `submit:${selected.id}`}
            onGui={(coc) =>
              runAction(selected, "submit", () =>
                api.purchaseRequests.submit(token!, selected.id, { deposit_expected: coc }),
              )
            }
            onRut={() => runAction(selected, "submit", () => api.purchaseRequests.rutVeNhap(token!, selected.id))}
            onMoNcc={onMoNcc}
          />
        ) : undefined
      }
      openYcmh={openYcmh}
      onMoLenh={onMoLenh}
      credit={credit}
      coDuyet
      viecLam={viecLam}
      viecDot={{
        ghiDuoc: ghiDotDuoc(selected),
        nhapKhoDuoc: canUpdate && coQuyenNhapKho,
        onSua: (delivery) => setDeliveryModal({ row: selected, delivery }),
        onXoa: (delivery) => setDeletingDelivery({ row: selected, delivery }),
        onNhapKho: (dot) => nhapKhoTuDot(selected, dot),
        onXemNhap: (dot) => xemYeuCauNhap(dot),
      }}
      suaDuoc={canUpdate}
      onDoi={updateRow}
      onLoi={setError}
      onDong={() => setSelectedId(null)}
    />
  );
}
