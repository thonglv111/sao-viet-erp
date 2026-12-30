// Tab Vật tư của bài ghép: một bảng cho cả bài. Số lượng là của cả bài; các cột sau nói món đó dùng ở
// bước nào của phần làm chung hay của lệnh nào, chỉ món chia cho nhiều nơi mới ghi thêm số ở từng nơi.
import { Fragment } from "react";
import type { LsxDetail } from "../../../api/client";
import { chuCon } from "../../../lib/chuCon";
import { Button } from "../../../components/Button";
import { num } from "../../keHoachSxShared";
import { nhanDonVi } from "../../lsxBuoc";
import { useNapTenDonVi } from "../../tenDonVi";
import { COT_CHUNG, type MonBai, type NhomMon } from "./vatTuBai";

const NHOM: [NhomMon, string][] = [["giay", "Giấy"], ["vat_tu", "Vật tư khác"], ["khuon", "Khuôn"]];

export function TabVatTu({
  mons, lenhs, mau, du, chuaLuu, onMoLenh, onMoKeHoach,
}: {
  mons: MonBai[];
  lenhs: LsxDetail[];
  mau: (lsxId: number) => string;
  /** Bài đã lưu đủ số con. Thiếu thì chưa có số tờ, lượng để trống. */
  du: boolean;
  chuaLuu: boolean;
  onMoLenh: (id: number) => void;
  onMoKeHoach: (() => void) | null;
}) {
  useNapTenDonVi();
  const coKho = mons.some((m) => m.rong > 0 && m.dai > 0);
  const cots = [{ id: COT_CHUNG, ten: "Làm chung" }, ...lenhs.map((l) => ({ id: l.id, ten: l.ma }))];
  const nhac = !du ? `Điền đủ số ${chuCon()} trên tờ ở tab Bài in rồi lưu thì mới có lượng cần.`
    : chuaLuu ? "Lượng đang tính theo lần lưu gần nhất." : null;

  return (
    <div className="bi-the">
      <div className="bi-tieu">
        <h2>Vật tư cần cho bài</h2>
        {nhac && <span className="bi-vt__nhac">{nhac}</span>}
        <span className="bi-dau__cach" />
        {onMoKeHoach && <Button variant="ghost" onClick={onMoKeHoach}>Mở Kế hoạch vật tư</Button>}
      </div>
      {mons.length === 0 ? (
        <p className="bi-vt__trong">Chưa bước nào khai vật tư. Khai ở từng bước trong bảng Công đoạn.</p>
      ) : (
        <div className="bi-khung">
          <table className="bi-ql bi-vt">
            <caption className="sr-only">Vật tư cần cho cả bài, chia theo phần làm chung và từng lệnh</caption>
            <thead>
              <tr>
                <th scope="col">Vật tư</th>
                <th scope="col">Mã</th>
                {coKho && <th scope="col">Khổ</th>}
                <th scope="col" className="p">Số lượng</th>
                {cots.map((c) => (
                  <th scope="col" key={c.id} className="bi-vt__o">
                    {c.id === COT_CHUNG ? c.ten : (
                      <button type="button" className="bi-link bi-vt__lenh" onClick={() => onMoLenh(c.id)}>
                        <i style={{ background: mau(c.id) }} aria-hidden="true" />{c.ten}
                      </button>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {NHOM.map(([nhom, nhan]) => {
                const ds = mons.filter((m) => m.nhom === nhom);
                if (!ds.length) return null;
                return (
                  <Fragment key={nhom}>
                    <tr className="bi-vt__nhom">
                      <th scope="colgroup" colSpan={cots.length + (coKho ? 4 : 3)}>{nhan}</th>
                    </tr>
                    {ds.map((m) => (
                      <tr key={m.khoa}>
                        <td className="bi-vt__ten">{m.ten}</td>
                        <td data-n="Mã" className="bi-vt__ma">{m.ma}</td>
                        {coKho && (
                          <td data-n="Khổ" className="bi-nowrap">
                            {m.rong > 0 && m.dai > 0 ? `${num(m.rong)} × ${num(m.dai)}` : ""}
                          </td>
                        )}
                        <td data-n="Số lượng" className="p bi-vt__sl">
                          {m.tong != null && du && (
                            <span>{num(m.tong)} <em>{m.donVi ? nhanDonVi(m.donVi) : ""}</em></span>
                          )}
                        </td>
                        {cots.map((c) => {
                          const o = m.o[c.id];
                          return (
                            <td key={c.id} data-n={c.ten} className={`bi-vt__o${c.id === COT_CHUNG ? " is-chung" : ""}`}>
                              {o && (
                                <span className="bi-vt__dung">
                                  {o.so != null && du && Object.keys(m.o).length > 1 && <span className="bi-vt__phan">{num(o.so)}</span>}
                                  <span>{o.buoc.map((b) => <span key={b} className="bi-vt__buoc">{b}</span>)}</span>
                                </span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
