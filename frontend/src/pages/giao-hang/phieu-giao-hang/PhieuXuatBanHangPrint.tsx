// In PHIẾU XUẤT KHO (có giá / không giá) của MỘT yêu cầu giao. Mở từ nút "In phiếu giao" ở ngăn đơn,
// chỉ sau khi kho ghi sổ phiếu xuất. Bố cục hai mẫu nằm ở `ToPhieuXuat`.
//
// Giá bán, tên hàng ghép cụm lấy ở chi tiết đơn đã nạp; máy chủ trả phần đơn chưa có (số phiếu, tên
// kho, thực xuất + mã hàng theo dòng, địa chỉ khách).
import { useEffect, useState } from "react";
import { ApiError, api } from "../../../api/client";
import type { DonTienDoYeuCau, OrderDetail, PhieuXuatIn } from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { gopTheoNhom } from "../../../utils/gop-nhom";
import { ToPhieuXuat, type DuLieuToIn } from "./ToPhieuXuat";

function duLieuTo(d: OrderDetail, yc: DonTienDoYeuCau, px: PhieuXuatIn): DuLieuToIn {
  // Gộp cụm (ruột + bìa) như bản in báo giá; yêu cầu giao và thực xuất chỉ mang dòng ĐẦU cụm.
  const nhom = gopTheoNhom(d.lines, (l) => ({
    nhom: l.nhom,
    ten: l.description,
    soLuong: l.qty,
    donViTinh: l.don_vi_tinh,
    dvtNhom: l.dvt_nhom,
    thanhTien: l.line_total ?? 0,
    // Hai mẫu không in thuế, nhưng phép gộp cụm đòi đủ trường.
    tienVat: Math.round(((l.line_total ?? 0) * (l.vat_pct_estimate || 0)) / 100),
    vatPct: l.vat_pct_estimate,
  }));
  const slYc = new Map(yc.dong.map((x) => [x.order_line_id, x.qty]));
  const xuatTheoDong = new Map(px.thuc_xuat.map((x) => [x.order_line_id, x]));
  const dong = nhom.map((g) => {
    const ids = g.goc.map((x) => x.id);
    const tx = ids.map((i) => xuatTheoDong.get(i)).filter((x) => x !== undefined);
    const khachNhan = Math.max(0, ...tx.map((x) => x.so_luong));
    const tile = g.soLuong > 0 ? khachNhan / g.soLuong : 0;
    return {
      key: g.key, ten: g.ten, donViTinh: g.donViTinh, maHang: tx[0]?.ma_hang ?? "",
      yeuCau: Math.max(0, ...ids.map((i) => slYc.get(i) ?? 0)),
      khachNhan, khoXuat: Math.max(0, ...tx.map((x) => x.so_xuat)),
      thanhTien: g.thanhTien * tile,
    };
  });
  return {
    soPhieu: px.so_phieu.join(", "), khoTen: px.kho_ten ?? null, ngay: px.ngay, nguoiMua: px.nguoi_mua,
    khach: d.customer_name ?? "", khachDiaChi: px.khach_dia_chi,
    dienGiai: `${d.order_no}${d.customer_po_no ? ` - PO ${d.customer_po_no}` : ""}`,
    dong,
  };
}

export function PhieuXuatBanHangPrint({
  d,
  yc,
  onClose,
}: {
  d: OrderDetail;
  yc: DonTienDoYeuCau;
  onClose: () => void;
}) {
  const { token } = useAuth();
  const [px, setPx] = useState<PhieuXuatIn | null>(null);
  const [loi, setLoi] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let huy = false;
    api.orders
      .phieuXuatIn(token, d.id, yc.id)
      .then((r) => { if (!huy) setPx(r); })
      .catch((e) => { if (!huy) setLoi(e instanceof ApiError ? e.message : "Không tải được phiếu xuất."); });
    return () => { huy = true; };
  }, [token, d.id, yc.id]);

  return <ToPhieuXuat du={px ? duLieuTo(d, yc, px) : null} loi={loi} onClose={onClose} />;
}
