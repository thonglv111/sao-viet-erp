// Mã / số hoá đơn bấm được: mở thẳng ngăn của hoá đơn đó ở màn Hóa đơn bán / Hóa đơn mua. Dùng ở Công nợ,
// Phiếu thu, Phiếu chi. Máy chủ ghép nhiều hoá đơn của một đợt bằng "; " nên mỗi mã thành một nút.
import { Fragment, type ReactNode } from "react";

const tach = (s: string) => s.split("; ").filter(Boolean);

export function LienHoaDon({ ma, so, onMo, lop = "kt-lk", children }: {
  /** Mã hoá đơn, có thể ghép "HDM00001; HDM00002". */
  ma?: string | null;
  /** Chữ hiện trên nút thay cho mã (số hoá đơn), ghép cùng thứ tự với mã. */
  so?: string | null;
  /** Không có = không có quyền xem màn hoá đơn ⇒ giữ chữ thường. */
  onMo?: (ma: string) => void;
  lop?: string;
  /** Chữ khi không bấm được. */
  children: ReactNode;
}) {
  const cacMa = ma ? tach(ma) : [];
  const nhan = so ? tach(so) : cacMa;
  // Số đã gộp trùng nên lệch số lượng với mã: không biết số nào của hoá đơn nào, để chữ thường.
  if (!onMo || cacMa.length === 0 || nhan.length !== cacMa.length) return <>{children}</>;
  return (
    <>
      {cacMa.map((m, i) => (
        <Fragment key={m}>
          {i > 0 && "; "}
          <button type="button" className={lop} title={`Mở hoá đơn ${m}`}
            onClick={(e) => {
              e.stopPropagation();
              onMo(m);
            }}
            onKeyDown={(e) => e.stopPropagation()}>
            {nhan[i]}
          </button>
        </Fragment>
      ))}
    </>
  );
}
