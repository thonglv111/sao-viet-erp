// Khối "Yêu cầu kho" ở ngăn phiếu giao: số yêu cầu và trạng thái, phiếu kho đã ghi, việc đang chờ. Bấm số
// yêu cầu mở thẳng yêu cầu đó ở màn Kho; không có quyền ở màn Kho thì chỉ là chữ.
import type { PhieuGiaoYeuCauKho } from "../../../api/phieuGiaoHang";
import { useCan } from "../../../auth/permissions";
import type { NavigateFn } from "../../../components/AppShell";
import { ChipLoaiYeuCau, ChipTrangThaiYeuCau, laNguoiKho } from "../../khoShared";

/** Việc đang chờ ở kho; yêu cầu đã xong hay đã hủy thì không có câu. */
function buocTiep(y: PhieuGiaoYeuCauKho): string | null {
  const xuat = y.loai === "XUAT";
  switch (y.trang_thai) {
    case "pending":
    case "approved":
    case "received":
      return `Kho đang giữ yêu cầu, chờ lập phiếu ${xuat ? "xuất" : "nhập hàng khách trả"}.`;
    case "preparing":
      return "Kho đã lập phiếu, chờ ghi sổ.";
    case "partial":
      return `Chờ kho ${xuat ? "xuất" : "nhập"} phần còn lại.`;
    default:
      return null;
  }
}

export function KhoiYeuCauKho({ ds, navigate, onMoPhieu }: {
  /** Vắng (máy chủ cũ) hay rỗng (phiếu cũ) thì không hiện gì. */
  ds?: PhieuGiaoYeuCauKho[];
  navigate?: NavigateFn;
  /** Mở phiếu kho ngay trên ngăn này (cùng lớp chồng của tab Sổ kho). */
  onMoPhieu: (id: number) => void;
}) {
  const can = useCan();
  if (!ds?.length) return null;
  const xemKho = can("kho", "read");
  // Người làm ở kho mở tab "Phiếu từ yêu cầu" (có nút lập phiếu), người chỉ xin mở tab "Yêu cầu".
  const tab = laNguoiKho(can) ? "yeucau" : can("kho", "request") ? "denghi" : null;
  const moDuoc = !!navigate && xemKho && tab != null;
  const coKhachTra = ds.some((y) => y.loai === "NHAP");
  return (
    <div className="pgh-khoi">
      <span className="pgh-khoi__nhan">Yêu cầu kho</span>
      {ds.map((y) => {
        const cau = buocTiep(y);
        return (
          <div key={y.id} className="pgh-yc">
            <div className="pgh-yc__dau">
              {moDuoc ? (
                <button type="button" className="lds-lk"
                  onClick={() => navigate!("kho-main", { khoOpenRequest: { id: y.id, view: tab! } })}>
                  {y.ma}
                </button>
              ) : <span>{y.ma}</span>}
              {coKhachTra && <ChipLoaiYeuCau loai={y.loai} />}
              <ChipTrangThaiYeuCau status={y.trang_thai} loai={y.loai} />
            </div>
            {y.phieu_kho.length > 0 && (
              <div className="pgh-yc__dau">
                <span className="pgh-phu">Phiếu kho</span>
                {y.phieu_kho.map((v) => (xemKho
                  ? <button key={v.id} type="button" className="lds-lk" onClick={() => onMoPhieu(v.id)}>{v.ma}</button>
                  : <span key={v.id}>{v.ma}</span>))}
              </div>
            )}
            {cau && <span className="pgh-phu">{cau}</span>}
          </div>
        );
      })}
    </div>
  );
}
