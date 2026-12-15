// Hộp "Ghi sản lượng" của màn Sản xuất tại xưởng — kế toán nhập từ tờ giấy xưởng gửi lên.
// Khác BatchForm của bàn tổ: không người làm, không giờ, không khoán; thêm NGÀY LÀM (ngày ghi trên tờ).
// Bố cục bám ảnh tham khảo: Ngày làm một hàng, Số tốt và Số hỏng cạnh nhau, rồi Ghi chú.
// Trần, cổng đầu vào, ngày sau hôm nay và mọi câu lỗi đều do máy chủ trả, hộp chỉ hiện nguyên văn.
import { useState } from "react";
import type { SxKetQuaNhanh, SxTranGhi } from "../../api/client";
import { ChonNgay, ymdCuaNgay } from "../../components/ChonNgay";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { nhanChangLenh } from "../lsxBuoc";
import { num } from "../keHoachSxShared";
import { ThsxHop } from "../thsx/ThsxHop";
import type { HanhDongXuong } from "./useHanhDongXuong";

const toNum = (s: string) => {
  const n = Number(s.replace(/\./g, "").replace(",", "."));
  return Number.isFinite(n) ? n : NaN;
};

export function HopGhiSanLuongXuong({
  congViecId, tenBuoc, donVi, donViTinhLenh, tranGhi, ngayMacDinh, hd, onDong, onXong,
}: {
  congViecId: number;
  tenBuoc: string;
  donVi: string | null;
  /** Đơn vị tính của sản phẩm trên lệnh — chặng thành phẩm gọi bằng chữ này. */
  donViTinhLenh?: string | null;
  tranGhi: SxTranGhi | null;
  /** Ngày làm của lần ghi trước trong phiên nhập — nhập liền nhiều tờ cùng ngày khỏi chọn lại. */
  ngayMacDinh?: string;
  hd: HanhDongXuong;
  onDong: () => void;
  /** Ghi xong: `ngay` giữ cho lần ghi tiếp. */
  onXong: (ketQua: SxKetQuaNhanh[], ngay: string) => void;
}) {
  const homNay = ymdCuaNgay(new Date());
  const [ngay, setNgay] = useState(ngayMacDinh || homNay);
  const [so, setSo] = useState("");
  const [hong, setHong] = useState("");
  const [ghiChu, setGhiChu] = useState("");
  const [loi, setLoi] = useState<string | null>(null);

  const donViHienThi = donVi ? nhanChangLenh(donVi, donViTinhLenh) : "";
  const n = toNum(so);
  const h = hong.trim() === "" ? 0 : toNum(hong);
  const daGo = so.trim() !== "" && Number.isFinite(n) && n >= 0 && Number.isFinite(h) && h >= 0;

  async function luu() {
    if (!daGo || hd.busy) return;
    setLoi(null);
    const r = await hd.ghiSanLuong(congViecId, {
      tong: n + h, tot: n, hong: h, don_vi: donVi, ghi_chu: ghiChu.trim() || null, ngay_lam: ngay,
    });
    if ("loi" in r) setLoi(r.loi);
    else onXong(r.ketQua, ngay);
  }

  return (
    <ThsxHop
      tieuDe="Ghi sản lượng"
      phuDe={tenBuoc}
      co="hep"
      nutChinh="Ghi"
      nutChinhKhoa={!daGo}
      dangGui={hd.busy}
      loi={loi}
      phimTat="Ctrl + Enter để ghi"
      onPhimTat={luu}
      onDong={onDong}
      onChinh={luu}
    >
      <div className="sxx-ghi">
        <label className="sxx-ghi__o">
          <span>Ngày làm</span>
          <ChonNgay value={ngay} onChange={setNgay} max={homNay} required aria-label="Ngày làm" />
        </label>
        <div className="sxx-ghi__hai">
          <label className="sxx-ghi__o">
            <span>Số tốt</span>
            <span className="sxx-ghi__ovuong">
              <OGoDinhDang
                className="sxx-ghi__so" inputMode="decimal" autoFocus value={so}
                aria-label="Số tốt"
                onChange={(e) => setSo(e.target.value.replace(/[^\d.,]/g, ""))}
              />
              {donViHienThi && <span className="sxx-ghi__dv">{donViHienThi}</span>}
            </span>
          </label>
          <label className="sxx-ghi__o">
            <span>Số hỏng <small>không bắt buộc</small></span>
            <span className="sxx-ghi__ovuong">
              <OGoDinhDang
                className="sxx-ghi__so" inputMode="decimal" value={hong} aria-label="Số hỏng" placeholder="0"
                onChange={(e) => setHong(e.target.value.replace(/[^\d.,]/g, ""))}
              />
              {donViHienThi && <span className="sxx-ghi__dv">{donViHienThi}</span>}
            </span>
          </label>
        </div>
        {tranGhi && (
          <p className="sxx-ghi__tran">Còn ghi được {num(tranGhi.con_ghi_duoc)} {donViHienThi}. Số hỏng không tính vào số này.</p>
        )}
        <label className="sxx-ghi__o">
          <span>Ghi chú <small>không bắt buộc</small></span>
          <textarea rows={2} value={ghiChu} onChange={(e) => setGhiChu(e.target.value)} aria-label="Ghi chú" />
        </label>
      </div>
    </ThsxHop>
  );
}
