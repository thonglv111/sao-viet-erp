// Tab Vật tư của lệnh, cùng hình với tab Vật tư của bài: một món một dòng, chia Giấy / Vật tư khác /
// Khuôn. Món dùng ở nhiều bước thì ghi số của từng bước.
import { Fragment, type ReactNode } from "react";
import { Button } from "../../../components/Button";
import { num } from "../../keHoachSxShared";
import type { BangKeVatTu, NhomVatTu, TongKe } from "../../lsxVatTu";

const NHOM: [NhomVatTu, string][] = [["nvl", "Giấy"], ["vat_tu", "Vật tư khác"], ["dung_cu", "Khuôn"]];

/** Cột đã tên Khổ nên chỉ ghi số, cùng kiểu với bài ghép: "khổ 840 mm" → "840". */
const soKho = (chu: string) => chu.match(/\d+/g)?.map((x) => num(Number(x))).join(" × ") ?? chu;

/** Các bước ăn món này, kèm số của riêng bước đó. */
function noiDung(ke: BangKeVatTu, m: TongKe) {
  return ke.buocs.flatMap((b) => {
    const ds = b.dong.filter((x) => x.khoa === m.khoa && (x.nhom === "dung_cu" || x.don_vi === m.don_vi));
    return ds.length ? [{ id: b.id, ten: b.ten, so: ds.reduce((s, x) => s + (x.so_luong ?? 0), 0) }] : [];
  });
}

export function VatTuLenh({ trangThai, ke, theoPhieu, chuaLuu, onMoBuoc, onMoKeHoach }: {
  /** Đèn giữ hàng của lệnh. */
  trangThai?: ReactNode;
  ke: BangKeVatTu;
  /** Vật tư ghi ở phiếu tính giá mà chưa bước nào khai. */
  theoPhieu: { ten?: string; so_luong?: number }[];
  chuaLuu: boolean;
  onMoBuoc: ((buocId: number) => void) | null;
  onMoKeHoach: (() => void) | null;
}) {
  const coKho = ke.tong.some((m) => m.chu_thich);
  const thieuKhuon = ke.buocs.filter((b) => b.thieu_khuon);
  const cot = coKho ? 5 : 4;
  const nhom = (nhan: string, con: ReactNode) => (
    <Fragment key={nhan}>
      <tr className="bi-vt__nhom"><th scope="colgroup" colSpan={cot}>{nhan}</th></tr>
      {con}
    </Fragment>
  );
  const trong = ke.tong.length === 0 && thieuKhuon.length === 0 && theoPhieu.length === 0;

  return (
    <div className="bi-the">
      <div className="bi-tieu">
        <h2>Vật tư cần cho lệnh</h2>
        {trangThai}
        {chuaLuu && <span className="bi-vt__nhac">Lượng đang tính theo lần lưu gần nhất.</span>}
        <span className="bi-dau__cach" />
        {onMoKeHoach && <Button variant="ghost" onClick={onMoKeHoach}>Mở Kế hoạch vật tư</Button>}
      </div>
      {trong ? (
        <p className="bi-vt__trong">Chưa bước nào khai vật tư. Khai ở từng bước trong bảng Công đoạn.</p>
      ) : (
        <div className="bi-khung" data-khong-the>
          <table className="bi-ql bi-vt">
            <caption className="sr-only">Vật tư cần cho lệnh</caption>
            <thead>
              <tr>
                <th scope="col">Vật tư</th>
                <th scope="col">Mã</th>
                {coKho && <th scope="col">Khổ</th>}
                <th scope="col" className="p">Số lượng</th>
                <th scope="col">Dùng ở bước</th>
              </tr>
            </thead>
            <tbody>
              {NHOM.map(([k, nhan]) => {
                const ds = ke.tong.filter((m) => m.nhom === k);
                const thieu = k === "dung_cu" ? thieuKhuon : [];
                if (!ds.length && !thieu.length) return null;
                return nhom(nhan, (
                  <>
                    {ds.map((m) => {
                      const buoc = noiDung(ke, m);
                      return (
                        <tr key={`${m.khoa}|${m.don_vi}`}>
                          <td className="bi-vt__ten">{m.ten}</td>
                          <td data-n="Mã" className="bi-vt__ma">{m.ma}</td>
                          {coKho && <td data-n="Khổ" className="bi-nowrap">{m.chu_thich && soKho(m.chu_thich)}</td>}
                          <td data-n="Số lượng" className="p bi-vt__sl">
                            {m.so_luong != null && <span>{num(m.so_luong)} <em>{m.don_vi}</em></span>}
                          </td>
                          <td data-n="Dùng ở bước">
                            <span>
                              {buoc.map((b) => (
                                <span key={b.id} className="lenh-vt__buoc">
                                  <span>{b.ten}</span>
                                  {buoc.length > 1 && m.nhom !== "dung_cu" && <span className="bi-vt__phan">{num(b.so)}</span>}
                                </span>
                              ))}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                    {thieu.map((b) => (
                      <tr key={`thieu-${b.id}`}>
                        <td className="bi-vt__ten">
                          {onMoBuoc
                            ? <button type="button" className="bi-thieu" onClick={() => onMoBuoc(b.id)}>Chưa chọn khuôn</button>
                            : <span className="khsx-muted">Chưa chọn khuôn</span>}
                        </td>
                        <td />
                        {coKho && <td />}
                        <td />
                        <td data-n="Dùng ở bước">{b.ten}</td>
                      </tr>
                    ))}
                  </>
                ));
              })}
              {theoPhieu.length > 0 && nhom("Ghi ở phiếu tính giá", theoPhieu.map((v, i) => (
                <tr key={i}>
                  <td className="bi-vt__ten">{v.ten || `Vật tư ${i + 1}`}</td>
                  <td />
                  {coKho && <td />}
                  <td data-n="Số lượng" className="p">{v.so_luong ? num(Number(v.so_luong)) : "theo định mức"}</td>
                  <td />
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
