// Bảng "Quy cách từng lệnh": mỗi lệnh một dòng, dòng cuối "Cả bài" chọn giấy và khổ tờ in. Ô nào của
// lệnh khác với bài thì tô vàng.
import { useMemo } from "react";
import type { LsxDetail } from "../../../api/client";
import { chuCon, chuConHoa } from "../../../lib/chuCon";
import type { BaiTrongLenh } from "../../../api/lsxGhep";
import { mauNhanh } from "../../../components/BaiGhepDagCanvas";
import { KhungKho } from "../../../components/kho-giay/KhungKho";
import { Select } from "../../../components/Select";
import { classHan, ngay, num } from "../../keHoachSxShared";
import { nhanDonVi } from "../../lsxBuoc";
import type { DanhMucBuoc } from "../danhMucBuoc";
import type { NhapBai } from "./bai";
import { MauIn } from "./MauIn";

const so = (v: unknown) => Number(v) || 0;
const khoChu = (rong: number, dai: number) => `${num(rong)} × ${num(dai)}`;

export function QuyCachBang({
  d, lenhs, n, danhMuc, canSua, coRut, dangRut, du, onSua, onMoLenh, onRut, onMoDon,
}: {
  d: BaiTrongLenh;
  lenhs: LsxDetail[];
  n: NhapBai;
  danhMuc: DanhMucBuoc;
  canSua: boolean;
  /** Còn nút Rút cả khi trang đang bận, để dòng đang rút báo được là đang chạy. */
  coRut: boolean;
  dangRut: number | null;
  /** Đủ số con thì mới có số tờ, số dư. */
  du: boolean;
  onSua: (p: Partial<NhapBai>) => void;
  onMoLenh: (id: number) => void;
  onRut: (lsxId: number, ma: string) => void;
  onMoDon: ((orderId: number) => void) | null;
}) {
  const giays = useMemo(() => {
    const ds = (danhMuc.giayRefs ?? []).map((g) => ({ value: g.id as number | null, label: g.ten, search: g.ma ?? "" }));
    // Giấy của bài đã ngừng dùng vẫn phải đọc được tên.
    if (d.giay_id && !ds.some((g) => g.value === d.giay_id)) {
      ds.unshift({ value: d.giay_id, label: d.giay_ten ?? "", search: "" });
    }
    return ds;
  }, [danhMuc.giayRefs, d.giay_id, d.giay_ten]);
  const tongCon = d.thanh_vien.reduce((s, t) => s + so(n.so_con[t.lsx_id]), 0);
  const coKhoBai = !!(n.kho_in_dai && n.kho_in_rong);

  return (
    <div className="bi-khung" data-khong-the>
      <table className="bi-ql">
        <caption className="sr-only">Quy cách từng lệnh trong bài</caption>
        <thead>
          <tr>
            <th scope="col">Lệnh</th>
            <th scope="col">Sản phẩm</th>
            <th scope="col">Thành phẩm</th>
            <th scope="col">Giấy</th>
            <th scope="col">Khổ tờ in</th>
            <th scope="col">Màu và cách in</th>
            <th scope="col" className="p">Số lượng</th>
            <th scope="col">Hạn giao</th>
            <th scope="col" className="p">{chuConHoa()} trên tờ</th>
            <th scope="col" className="p">Tờ tốt cần</th>
            <th scope="col" className="p">Dư</th>
            {coRut && <th scope="col"><span className="sr-only">Thao tác</span></th>}
          </tr>
        </thead>
        <tbody>
          {d.thanh_vien.map((t, i) => {
            const l = lenhs.find((x) => x.id === t.lsx_id);
            const q = (l?.quy_cach_json ?? {}) as Record<string, unknown>;
            const dv = nhanDonVi(t.don_vi_tinh ?? "");
            const con = n.so_con[t.lsx_id] ?? "";
            const tp = [q.dai_thanh_pham, q.rong_thanh_pham, q.cao_thanh_pham].map(so).filter((v) => v > 0);
            const khacGiay = !!n.giay_id && !!t.giay_id && t.giay_id !== n.giay_id;
            const khoDai = so(q.kho_in_dai);
            const khoRong = so(q.kho_in_rong);
            const khacKho = coKhoBai && khoDai > 0 && (khoDai !== n.kho_in_dai || khoRong !== n.kho_in_rong);
            const khacIn = !!d.quy_cach_in && !!t.quy_cach_in && t.quy_cach_in !== d.quy_cach_in;
            return (
              <tr key={t.lsx_id}>
                <td>
                  <span className="bi-lenh">
                    <i style={{ background: mauNhanh(i) }} />
                    <span>
                      <button type="button" className="bi-link" onClick={() => onMoLenh(t.lsx_id)}>{t.lsx_ma}</button>
                      <small title={t.customer_name ?? undefined}>{t.customer_name}</small>
                    </span>
                  </span>
                </td>
                <td className="bi-ql__sp" data-n="Sản phẩm">
                  <span>
                    {t.lsx_ten}
                    {l?.order_no && (
                      <small>
                        {onMoDon
                          ? <button type="button" className="bi-link" onClick={() => onMoDon(l.order_id)}>{l.order_no}</button>
                          : l.order_no}
                      </small>
                    )}
                  </span>
                </td>
                <td className="bi-nowrap" data-n="Khổ thành phẩm">
                  <span>
                    {tp.map(num).join(" × ")}
                    {so(q.so_trang) > 1 && <small>{num(so(q.so_trang))} trang</small>}
                  </span>
                </td>
                <td data-n="Giấy">
                  {(t.giay_ten || q.gsm) ? (
                    <span className={khacGiay ? "bi-khac" : undefined} title={khacGiay ? "Khác với cả bài" : undefined}>
                      {t.giay_ten}
                      {so(q.gsm) > 0 && <small>{num(so(q.gsm))} gsm</small>}
                    </span>
                  ) : null}
                </td>
                <td className="bi-nowrap" data-n="Khổ tờ in">
                  {khoDai > 0 && (
                    <span className={khacKho ? "bi-khac" : undefined} title={khacKho ? "Khác với cả bài" : undefined}>
                      {khoChu(khoRong, khoDai)}
                    </span>
                  )}
                </td>
                <td data-n="Màu và cách in">
                  <span className={khacIn ? "bi-khac" : undefined} title={khacIn ? "Khác với cả bài" : undefined}>
                    <MauIn a={t.muc_a} b={t.muc_b} cachIn={t.quy_cach_in} />
                  </span>
                </td>
                <td className="p" data-n="Số lượng đặt">
                  <span>{num(t.so_luong_dat)}<small>{dv}</small></span>
                </td>
                <td className="bi-nowrap" data-n="Hạn giao">
                  {t.han_giao_khach && <span className={classHan(t.han_giao_khach)}>{ngay(t.han_giao_khach)}</span>}
                </td>
                <td className="p" data-n={`${chuConHoa()} trên tờ`}>
                  {canSua ? (
                    <input
                      id={`gb-con-${t.lsx_id}`}
                      className={`bi-o${so(con) > 0 ? "" : " is-thieu"}`}
                      inputMode="numeric"
                      maxLength={3}
                      autoComplete="off"
                      aria-label={`Số ${chuCon()} của ${t.lsx_ma} trên một tờ in`}
                      value={con}
                      onChange={(e) => {
                        const v = e.target.value.trim();
                        if (/^\d*$/.test(v)) onSua({ so_con: { ...n.so_con, [t.lsx_id]: v.replace(/^0+/, "") } });
                      }}
                    />
                  ) : so(con) > 0 && num(so(con))}
                </td>
                <td className="p" data-n="Tờ tốt cần">{du && t.nhu_cau_to > 0 && `${num(t.nhu_cau_to)} tờ`}</td>
                <td className="p" data-n="Dư">{du && num(t.du)}</td>
                {coRut && (
                  <td className="p">
                    <button
                      type="button"
                      className="bi-link"
                      aria-label={`Rút ${t.lsx_ma} khỏi bài`}
                      aria-busy={dangRut === t.lsx_id}
                      disabled={!canSua}
                      onClick={() => onRut(t.lsx_id, t.lsx_ma ?? "")}
                    >
                      {dangRut === t.lsx_id ? "Đang rút" : "Rút"}
                    </button>
                  </td>
                )}
              </tr>
            );
          })}
          <tr className="bi-ql__bai">
            <td>Cả bài</td>
            <td />
            <td />
            <td data-n="Giấy">
              {canSua ? (
                <div id="gb-giay" className={`bi-giay${n.giay_id ? "" : " is-thieu"}`}>
                  <Select
                    searchable
                    portal
                    className="khsx-select-std"
                    ariaLabel="Giấy của bài"
                    placeholder="Chọn giấy"
                    searchPlaceholder="Gõ tên hoặc mã giấy"
                    options={giays}
                    value={n.giay_id}
                    onChange={(v) => onSua({ giay_id: v })}
                  />
                </div>
              ) : d.giay_ten}
            </td>
            <td data-n="Khổ tờ in">
              {canSua ? (
                <div id="gb-kho" className={`bi-kho${coKhoBai ? "" : " is-thieu"}`}>
                  <KhungKho
                    ariaLabel="Khổ tờ in của bài"
                    rong={n.kho_in_rong ?? 0}
                    dai={n.kho_in_dai ?? 0}
                    onChange={(k) => onSua({ kho_in_rong: k.rong || null, kho_in_dai: k.dai || null })}
                  />
                </div>
              ) : coKhoBai && <span className="bi-nowrap">{khoChu(n.kho_in_rong!, n.kho_in_dai!)}</span>}
            </td>
            <td data-n="Màu và cách in">
              <MauIn a={d.muc_a} b={d.muc_b} cachIn={d.quy_cach_in} />
            </td>
            <td />
            <td />
            <td className="p" data-n={`${chuConHoa()} trên tờ`}>{tongCon > 0 && <span className="bi-ql__tong">{num(tongCon)}</span>}</td>
            <td className="p" data-n="Tờ tốt cần">{du && d.so_to.so_to_tot > 0 && `${num(d.so_to.so_to_tot)} tờ`}</td>
            <td />
            {coRut && <td />}
          </tr>
        </tbody>
      </table>
    </div>
  );
}
