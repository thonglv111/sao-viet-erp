// Quy cách của một lệnh: một bảng một dòng, chỉ xem, cùng cột và cùng cách vẽ với Quy cách từng lệnh
// của bài ghép. Muốn đổi thì sửa ở phiếu tính giá rồi tạo lại lệnh.
import type { LsxDetail } from "../../../api/client";
import { chuConHoa } from "../../../lib/chuCon";
import { classHan, ngay, num } from "../../keHoachSxShared";
import { nhanDonVi } from "../../lsxBuoc";
import { MauIn } from "../bai/MauIn";

const so = (v: unknown) => Number(v) || 0;
const chu = (v: unknown) => (Array.isArray(v) ? v.map(String) : []);

export function conNgay(han: string | null | undefined): string {
  if (!han) return "";
  const dich = new Date(han);
  const nay = new Date();
  dich.setHours(0, 0, 0, 0);
  nay.setHours(0, 0, 0, 0);
  const d = Math.round((dich.getTime() - nay.getTime()) / 86_400_000);
  if (d < 0) return `Quá hạn ${-d} ngày`;
  return d === 0 ? "Hôm nay giao" : `Còn ${d} ngày`;
}

export function QuyCachLenh({ d, soLuong, giays, songs, giaiThich, onMoDon }: {
  d: LsxDetail;
  /** Số lượng đang hiện (có thể vừa sửa ở ngăn bước cuối, chưa lưu). */
  soLuong: number;
  giays: string[];
  songs: string[];
  /** Vì sao giấy không tính theo số con (sách, tờ rời nhiều trang). */
  giaiThich?: string;
  onMoDon: (() => void) | null;
}) {
  const q = (d.quy_cach_json ?? {}) as Record<string, unknown>;
  const tp = [q.dai_thanh_pham, q.rong_thanh_pham, q.cao_thanh_pham].map(so).filter((v) => v > 0);
  const soTrang = so(q.so_trang);
  const trangMoiTay = so(q.trang_moi_tay);
  const khoDai = so(q.kho_in_dai);
  const khoRong = so(q.kho_in_rong);
  const a = chu(q.muc_a);
  const b = chu(q.muc_b);
  const con = d.bai_ghep?.so_con_tren_to ?? d.so_con;
  const ten = String(q.ten ?? "") || d.ten;
  const nhom = d.nhom || String(q.nhom_bao_gia ?? "");

  return (
    <div className="bi-khung" data-khong-the>
      <table className="bi-ql">
        <caption className="sr-only">Quy cách của lệnh</caption>
        <thead>
          <tr>
            <th scope="col">Sản phẩm</th>
            <th scope="col">Thành phẩm</th>
            <th scope="col">Giấy</th>
            <th scope="col">Khổ tờ in</th>
            <th scope="col">Màu và cách in</th>
            <th scope="col" className="p lenh-qc__sl">Số lượng</th>
            <th scope="col">Hạn giao</th>
            <th scope="col" className="p">{chuConHoa()} trên tờ</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className="bi-ql__sp">
              <span className="lenh-sp">
                <span>{ten}</span>
                {nhom && nhom !== ten && <small>{nhom}</small>}
                {d.customer_name && <small>{d.customer_name}</small>}
                {d.order_no && (
                  <small>
                    {onMoDon
                      ? <button type="button" className="bi-link" onClick={onMoDon}>{d.order_no}</button>
                      : d.order_no}
                  </small>
                )}
              </span>
            </td>
            <td data-n="Khổ thành phẩm">
              <span>
                <span className="bi-nowrap">{tp.map(num).join(" × ")}</span>
                {soTrang > 1 && <small>{num(soTrang)} trang</small>}
                {trangMoiTay > 1 && <small>{num(trangMoiTay)} trang mỗi tay</small>}
              </span>
            </td>
            <td data-n="Giấy">
              <span>
                {giays.map((t) => <span key={t} className="lenh-dong">{t}</span>)}
                {giays.length <= 1 && so(q.gsm) > 0 && <small>{num(so(q.gsm))} gsm</small>}
                {songs.map((t) => <small key={t}>Sóng {t}</small>)}
              </span>
            </td>
            <td data-n="Khổ tờ in">
              {khoDai > 0 && khoRong > 0
                ? <span className="bi-nowrap">{num(khoRong)} × {num(khoDai)}</span>
                : <span className="khsx-muted">In thẳng khổ nguyên</span>}
            </td>
            <td data-n="Màu và cách in">
              <MauIn a={a} b={b} cachIn={q.quy_cach_in ? String(q.quy_cach_in) : null} />
            </td>
            <td className="p lenh-qc__sl" data-n="Số lượng đặt">
              <span>{num(soLuong)}<small>{nhanDonVi(d.don_vi_tinh)}</small></span>
            </td>
            <td data-n="Hạn giao">
              <span>
                <span className={`bi-nowrap ${classHan(d.han_giao_khach)}`}>{ngay(d.han_giao_khach)}</span>
                {d.han_giao_khach && <small>{conNgay(d.han_giao_khach)}</small>}
              </span>
            </td>
            <td className="p" data-n={`${chuConHoa()} trên tờ`} title={giaiThich}>{con > 0 ? num(con) : d.bai_ghep && <span className="khsx-muted">Nhập ở bài ghép</span>}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
