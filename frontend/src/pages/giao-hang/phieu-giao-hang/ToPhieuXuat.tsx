// TỜ IN phiếu xuất kho, hai mẫu — phần TRÌNH BÀY, không biết dữ liệu từ đâu tới. Hai nơi dùng: ngăn đơn
// hàng (một yêu cầu giao) và phiếu giao hàng (một hay nhiều đơn). Mẫu CÓ GIÁ dựng theo mẫu 02-VT
// (TT 133/2016) chủ gửi 28/12/2026.
import { useEffect, useState } from "react";
import { PrintSheet } from "../../../components/PrintSheet";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { COMPANY } from "../../../constants/company";
import { amountInWords } from "../../../utils/format";
import "./phieu-xuat-ban-hang.css";

type Mau = "co_gia" | "khong_gia";

export interface DongToIn {
  key: string;
  maHang: string;
  ten: string;
  /** Số đơn ghi sau tên khi phiếu gộp nhiều đơn; không cho gãy ở dấu gạch. */
  donSo?: string;
  donViTinh: string;
  /** Số đã yêu cầu giao; dòng 0 mà cũng không xuất thì không in. */
  yeuCau: number;
  /** Số khách thực nhận — mẫu có giá ghi số này ở cột Thực xuất (#34). */
  khachNhan: number;
  /** Số kho thực xuất — mẫu không giá là chứng từ kho. */
  khoXuat: number;
  /** Tiền trước thuế của `khachNhan`. */
  thanhTien: number;
}

export interface DuLieuToIn {
  soPhieu: string;
  khoTen: string | null;
  /** Mã phiếu giao hàng — mẫu có giá lấy làm số phiếu, mẫu không giá ghi thêm một dòng. */
  phieuGiao?: string | null;
  ngay: string | null;
  nguoiMua: string | null;
  khach: string;
  khachDiaChi: string | null;
  dienGiai: string;
  /** Chỉ bản cài Hà Phương gửi; có thì in ở cả hai mẫu. */
  bienSoXe?: string | null;
  dong: DongToIn[];
}

// Tiền nguyên đồng, đơn giá tối đa 3 số lẻ; số lượng mẫu không giá 2 số lẻ (kiểu MISA).
const tien = (n: number): string => Math.round(n || 0).toLocaleString("vi-VN");
const sl2 = (n: number): string => n.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const gia = (n: number): string => n.toLocaleString("vi-VN", { maximumFractionDigits: 3 });
const slTron = (n: number): string => n.toLocaleString("vi-VN", { maximumFractionDigits: 2 });

/** "Ngày 29 tháng 8 năm 2026" — đúng cách MISA ghi trên đầu phiếu. */
function ngayChu(v: string | null | undefined): string {
  const d = v ? new Date(v) : null;
  if (!d || isNaN(d.getTime())) return "Ngày ..... tháng ..... năm .........";
  return `Ngày ${d.getDate()} tháng ${d.getMonth() + 1} năm ${d.getFullYear()}`;
}

function Ky({ ten, ghiThem }: { ten: string; ghiThem?: string }) {
  return (
    <div>
      <div className="mx-ky__ten">{ten}</div>
      {ghiThem && <div>{ghiThem}</div>}
      <div className="mx-ky__goi-y">(Ký, họ tên)</div>
    </div>
  );
}

export function ToPhieuXuat({
  du, loi, onClose, coTien = true, onIn,
}: {
  /** Chưa tải xong thì null. */
  du: DuLieuToIn | null;
  loi: string | null;
  onClose: () => void;
  /** Người không có Xem tiền chỉ in được mẫu không giá. */
  coTien?: boolean;
  onIn?: (mau: Mau) => void;
}) {
  // Esc đóng tờ xem trước; chặn ở window (pha bắt) để ngăn nằm dưới không đóng theo.
  useEffect(() => {
    const bam = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      onClose();
    };
    window.addEventListener("keydown", bam, true);
    return () => window.removeEventListener("keydown", bam, true);
  }, [onClose]);
  const [chon, setMau] = useState<Mau>("co_gia");
  const mau: Mau = coTien ? chon : "khong_gia";
  const coGia = mau === "co_gia";
  // Điện thoại thu cả tờ A4 cho vừa bề ngang nên chữ rất nhỏ: cho phóng to để đọc (giấy in không đổi).
  const dienThoai = useLaDienThoai();
  const [to, setTo] = useState(false);
  const lopTo = to ? " is-to" : "";
  const chonMau = coTien || dienThoai ? (
    <>
      {coTien && (
        <div className="ps-chon-mau" role="group" aria-label="Chọn mẫu in">
          <button type="button" aria-pressed={coGia} onClick={() => setMau("co_gia")}>Có giá</button>
          <button type="button" aria-pressed={!coGia} onClick={() => setMau("khong_gia")}>Không giá (02-VT)</button>
        </div>
      )}
      {dienThoai && (
        <div className="ps-chon-mau">
          <button type="button" onClick={() => setTo((x) => !x)}>{to ? "Thu nhỏ" : "Phóng to"}</button>
        </div>
      )}
    </>
  ) : undefined;
  const tieuDe = "PHIẾU XUẤT KHO";

  if (!du) {
    return (
      <PrintSheet title={tieuDe} onClose={onClose} canPrint={false} chonMau={chonMau} boDauTrang>
        <p className="mx-tai">{loi ?? "Đang tải phiếu xuất…"}</p>
      </PrintSheet>
    );
  }

  const dong = du.dong
    .map((g) => ({ ...g, xuat: coGia ? g.khachNhan : g.khoXuat }))
    .filter((g) => g.yeuCau > 0 || g.xuat > 0);
  const tienHang = Math.round(dong.reduce((a, g) => a + g.thanhTien, 0));
  const tongXuat = dong.reduce((a, g) => a + g.xuat, 0);
  // Mẫu có giá lấy số phiếu giao làm số phiếu (in từ đơn bán chưa có phiếu giao thì số phiếu xuất).
  const soPhieu = coGia ? du.phieuGiao || du.soPhieu : du.soPhieu;
  const khach = du.khach;

  const congTy = (
    <div className="mx-cty">
      <div>{COMPANY.name}</div>
      <div>{COMPANY.address}</div>
    </div>
  );

  return (
    <PrintSheet title={tieuDe} docNo={soPhieu} onClose={onClose} chonMau={chonMau} boDauTrang
      onPrint={() => onIn?.(mau)}>
      {coGia ? (
        <div className={`mx${lopTo}`}>
          <div className="mx-dau-02">
            <div className="mx-cty">
              <div>Đơn vị: {COMPANY.name}</div>
              <div className="mx-dong--cham"><span>Bộ phận:</span><span className="mx-cham" /></div>
            </div>
            <div className="mx-mau-so">
              <div><b>Mẫu số 02 - VT</b></div>
              <i>(Ban hành theo Thông tư số 133/2016/TT-BTC<br />ngày 26/8/2016 của Bộ Tài chính)</i>
            </div>
          </div>
          <div className="mx-tieu-de mx-tieu-de--02">
            <h1>PHIẾU XUẤT KHO</h1>
            <div className="mx-ngay">{ngayChu(du.ngay)}</div>
            <div className="mx-so-02">
              <span>Số: {soPhieu}</span>
              <span className="mx-no-co-02">Nợ: ..........<br />Có: ..........</span>
            </div>
          </div>
          <div className="mx-dong-02">
            <div><span>- Họ và tên người nhận hàng:</span><span>{du.nguoiMua ?? ""}</span></div>
            <div><span>- Địa chỉ (bộ phận):</span><span>{[khach, du.khachDiaChi].filter(Boolean).join(", ")}</span></div>
            <div><span>- Lý do xuất kho:</span><span>Xuất kho giao hàng cho khách theo đơn {du.dienGiai}</span></div>
            <div><span>- Xuất tại kho (ngăn lô):</span><span>{du.khoTen ?? ""}</span></div>
            {du.bienSoXe && <div><span>- Biển số xe:</span><span>{du.bienSoXe}</span></div>}
          </div>
          <table className="mx-bang">
            <colgroup>
              <col style={{ width: "7%" }} />
              <col style={{ width: "23%" }} />
              <col style={{ width: "13%" }} />
              <col style={{ width: "8%" }} />
              <col style={{ width: "10%" }} />
              <col style={{ width: "10%" }} />
              <col style={{ width: "13%" }} />
              <col style={{ width: "16%" }} />
            </colgroup>
            <thead>
              <tr>
                <th rowSpan={2}>STT</th>
                <th rowSpan={2}>Tên, nhãn hiệu, quy cách, phẩm chất vật tư, dụng cụ, sản phẩm, hàng hóa</th>
                <th rowSpan={2}>Mã số</th>
                <th rowSpan={2}>Đơn vị tính</th>
                <th colSpan={2}>Số lượng</th>
                <th rowSpan={2}>Đơn giá</th>
                <th rowSpan={2}>Thành tiền</th>
              </tr>
              <tr>
                <th>Yêu cầu</th>
                <th>Thực xuất</th>
              </tr>
              <tr>
                {["A", "B", "C", "D", "1", "2", "3", "4"].map((k) => <th key={k}>{k}</th>)}
              </tr>
            </thead>
            <tbody>
              {dong.map((g, i) => (
                <tr key={g.key}>
                  <td className="c">{i + 1}</td>
                  <td>{g.ten}{g.donSo && <> <span className="mx-don">({g.donSo})</span></>}</td>
                  <td>{g.maHang}</td>
                  <td>{g.donViTinh}</td>
                  <td className="r">{slTron(g.yeuCau)}</td>
                  <td className="r">{slTron(g.xuat)}</td>
                  <td className="r">{gia(g.xuat > 0 ? g.thanhTien / g.xuat : 0)}</td>
                  <td className="r">{tien(g.thanhTien)}</td>
                </tr>
              ))}
              <tr className="mx-dam">
                <td />
                <td className="c">Cộng</td>
                {["C", "D", "1", "2", "3"].map((k) => <td key={k} className="c">x</td>)}
                <td className="r">{tien(tienHang)}</td>
              </tr>
            </tbody>
          </table>
          <div className="mx-dong">- Tổng số tiền (viết bằng chữ): <b>{amountInWords(tienHang)}.</b></div>
          <div className="mx-dong mx-dong--cham"><span>- Số chứng từ gốc kèm theo:</span><span className="mx-cham" /></div>
          <div className="mx-ngay-ky">Ngày ..... tháng ..... năm .........</div>
          <div className="mx-ky mx-ky--5">
            <Ky ten="Người lập phiếu" />
            <Ky ten="Người nhận hàng" />
            <Ky ten="Thủ kho" />
            <Ky ten="Kế toán trưởng" ghiThem="(Hoặc bộ phận có nhu cầu nhập)" />
            <Ky ten="Giám đốc" />
          </div>
        </div>
      ) : (
        <div className={`mx${lopTo}`}>
          <div className="mx-dau-02">
            {congTy}
            <div className="mx-mau-so">
              <div><b>Mẫu số: 02-VT</b></div>
              <i>(Ban hành theo QĐ số 15/2006/QĐ-BTC<br />ngày 20/03/2006 của Bộ trưởng BTC)</i>
            </div>
          </div>
          <div className="mx-tieu-de mx-tieu-de--02">
            <h1>PHIẾU XUẤT KHO</h1>
            <div className="mx-ngay">{ngayChu(du.ngay)}</div>
            {du.phieuGiao && <div className="mx-ngay">Phiếu giao: {du.phieuGiao}</div>}
            <div className="mx-so-02">
              <span>Số: {soPhieu}</span>
              <span className="mx-no-co-02">Nợ: ..........<br />Có: ..........</span>
            </div>
          </div>
          <div className="mx-dong-02">
            <div><span>- Họ tên người nhận hàng:</span><span>{khach}</span></div>
            <div><span>- Địa chỉ (bộ phận):</span><span>{du.khachDiaChi ?? ""}</span></div>
            <div><span>- Lý do xuất kho:</span><span>Xuất kho bán hàng {khach}</span></div>
            {du.bienSoXe && <div><span>- Biển số xe:</span><span>{du.bienSoXe}</span></div>}
          </div>
          <table className="mx-bang">
            <colgroup>
              <col style={{ width: "8%" }} />
              <col style={{ width: "26%" }} />
              <col style={{ width: "9%" }} />
              <col style={{ width: "14%" }} />
              <col style={{ width: "10%" }} />
              <col style={{ width: "11%" }} />
              <col style={{ width: "12%" }} />
              <col style={{ width: "10%" }} />
            </colgroup>
            <thead>
              <tr>
                <th rowSpan={2}>STT</th>
                <th rowSpan={2}>Tên, nhãn hiệu, quy cách, phẩm chất vật tư, dụng cụ, sản phẩm, hàng hóa</th>
                <th rowSpan={2}>Đơn vị tính</th>
                <th colSpan={2}>Số lượng</th>
                <th rowSpan={2}>Đơn giá</th>
                <th rowSpan={2}>Thành tiền</th>
                <th rowSpan={2}>Ghi chú</th>
              </tr>
              <tr>
                <th>Thực xuất</th>
                <th>Bù hao</th>
              </tr>
              <tr>
                {["A", "B", "C", "1", "2", "3", "4", "5"].map((k) => <th key={k}>{k}</th>)}
              </tr>
            </thead>
            <tbody>
              {dong.map((g, i) => (
                <tr key={g.key}>
                  <td className="c">{i + 1}</td>
                  <td>{g.ten}{g.donSo && <> <span className="mx-don">({g.donSo})</span></>}</td>
                  <td>{g.donViTinh}</td>
                  <td className="r">{sl2(g.xuat)}</td>
                  <td />
                  <td />
                  <td />
                  <td />
                </tr>
              ))}
              <tr className="mx-dam">
                <td />
                <td className="c">Cộng</td>
                <td />
                <td className="r">{slTron(tongXuat)}</td>
                <td />
                <td />
                <td />
                <td />
              </tr>
            </tbody>
          </table>
          <div className="mx-dong mx-dong--cham"><span>- Tổng số tiền (Viết bằng chữ):</span><span className="mx-cham" /></div>
          <div className="mx-dong mx-dong--cham"><span>- Số chứng từ gốc kèm theo:</span><span className="mx-cham" /></div>
          <div className="mx-ky mx-ky--5">
            <Ky ten="Người lập phiếu" />
            <Ky ten="Người nhận hàng" />
            <Ky ten="Thủ kho" />
            <Ky ten="NV Giao hàng" />
            <Ky ten="NV Bán hàng" />
          </div>
        </div>
      )}
    </PrintSheet>
  );
}
