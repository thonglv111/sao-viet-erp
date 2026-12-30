// Tab "Còn nợ" của ngăn Công nợ phải thu — kiểu 3 (docs/mockups/ke-toan-gon-3-phuong-an.html, 07/10/2026):
// MỘT lưới `.lds-g` (khung `.lds-bang`) các hoá đơn bán CÒN nợ.
//
// Mỗi dòng giữ nút "Thu" riêng (ngăn chồng `ThuTienHoaDon`). Tick nhiều hoá đơn (17/10/2026: "một phiếu
// cho cả lượt") ⇒ chân ngăn "Lập một phiếu thu" mở form gộp. Ô tick nằm TRONG ô Số hoá đơn — thêm cột
// riêng thì bảng tràn khung ngăn 820px.
//
// Hàng đầu: "Nhóm theo đơn bán" + nhóm nút "Đơn bán | Hạn thu".
// - Đơn bán: dòng nhóm (mã đơn mở Đơn hàng bán, "N hoá đơn" mờ, 4 ô tổng) rồi các hoá đơn của đơn.
// - Hạn thu: bỏ dòng nhóm, xếp hoá đơn theo hạn thu tăng dần, hoá đơn chưa có hạn ở cuối; mã đơn bán
//   có cột riêng sau Ký hiệu.
// Cột: Số hoá đơn | Ký hiệu (tách cột 13/10/2026) | [Đơn bán khi xếp theo hạn] | Ngày | Hạn thu | Giá trị | Trừ cọc | Đã thu | Còn nợ | nút. Trừ cọc
// (`deposit_offset_amount`) và Đã thu (`direct_received_amount`) là HAI cột — cọc không phải tiền thu
// trong đợt này. Tiền đã trả khách ngoài đơn được cộng nợ lại (`hoan_khong_don`, 17/10/2026) là DÒNG PHỤ ngay
// dưới hoá đơn đó, số nằm ở cột Giá trị — không chiếm cột riêng (cột riêng làm bảng tràn khung ngăn). Dòng
// nhóm và dòng Cộng cộng cả dòng phụ vào Giá trị, nên mỗi dòng tổng vẫn Giá trị − Trừ cọc − Đã thu = Còn nợ.
// Khách chưa đặt cho nợ thì Hạn thu là gạch mờ: cột thuộc tính đã nói "chưa đặt", không lặp chữ ở từng
// dòng. Dòng Cộng cuối bảng.
//
// Bề rộng: xem `rong` trong thân; Mã co giãn có chỗ tối thiểu. Ngăn này rộng tới sát thanh bên với cột
// thuộc tính 208px; hẹp hơn tổng tối thiểu thì khung `.lds-bang` cuộn ngang, cột nút ghim mép phải.
import { Fragment, useState, type ReactNode } from "react";

import type { ReceivableItemRow } from "../../../../api/client";
import { ngay, rongCotTien, vietSo } from "../../shared/dinhDang";
import { LienHoaDon } from "../../shared/LienHoaDon";
import { khoaPhan, ngayChungTu, soHoaDonHien } from "../../shared/phanHoaDon";
import { soNgay } from "../../../../utils/ky";
import { chuHanDu, HangXep, OTien } from "../../shared/NganCongNo";

type Xep = "don" | "han";

const CO_GIAN = 104;

type CotTien = "amount" | "hoan_khong_don" | "deposit_offset_amount" | "direct_received_amount" | "remaining_amount";

const cong = (ds: ReceivableItemRow[], k: CotTien) => ds.reduce((s, r) => s + (r[k] ?? 0), 0);
/** Giá trị của dòng tổng = giá trị hoá đơn + các dòng phụ trả lại ngoài đơn nằm trong cùng cột. */
const congGiaTri = (ds: ReceivableItemRow[]) => cong(ds, "amount") + cong(ds, "hoan_khong_don");

function OHanThu({ row, homNay, khachChuaDatHan }: { row: ReceivableItemRow; homNay: string; khachChuaDatHan: boolean }) {
  // Ô chỉ ghi ngày, màu nói tình trạng: đỏ = trễ, vàng = tới hạn hôm nay. Số ngày còn/trễ ở `title` của ô
  // (`chuHanDu`) — bỏ chữ "còn 14"/"trễ 81" khỏi ô để bảng vừa khung ngăn (17/10/2026).
  if (row.due_date && !row.chua_dat_han) {
    const d = soNgay(homNay, row.due_date);
    return <span className={d < 0 ? "lds-do" : d === 0 ? "lds-vang" : undefined}>{ngay(row.due_date)}</span>;
  }
  return <span className="lds-mu3">{khachChuaDatHan ? "–" : "chưa đặt hạn"}</span>;
}

export function HoaDonConNoBlock({
  items,
  homNay,
  khachChuaDatHan,
  dangLoc,
  coThu,
  onThu,
  onMoDon,
  onMoHoaDon,
  chon,
  onChon,
  hienLienHe = false,
}: {
  /** Hoá đơn đang hiện (đã lọc), giữ thứ tự máy chủ. */
  items: ReceivableItemRow[];
  /** Ngày máy chủ tính nợ — mốc của "còn N ngày". */
  homNay: string;
  /** Khách chưa đặt số ngày cho nợ (`payment_term_days` null). */
  khachChuaDatHan: boolean;
  /** Đang lọc ⇒ câu "rỗng" nói về bộ lọc. */
  dangLoc: boolean;
  /** Có quyền lập phiếu thu ⇒ có nút "Thu". */
  coThu: boolean;
  /** Bấm "Thu" ⇒ ngăn chồng thu tiền hoá đơn này. */
  onThu: (item: ReceivableItemRow) => void;
  /** Không có = không có quyền xem Đơn hàng bán ⇒ mã đơn là chữ thường. */
  onMoDon?: (orderId: number) => void;
  /** Không có = không có quyền xem Hóa đơn bán ⇒ mã hoá đơn là chữ thường. */
  onMoHoaDon?: (ma: string) => void;
  /** Phần đã tick, theo khoá phần `khoaPhan` (chứng từ + đơn). Không có `onChon` = không có ô tick. */
  chon?: Set<string>;
  onChon?: (chon: Set<string>) => void;
  /** In Hà Phương, đang xem mọi người liên hệ của khách có từ hai người: ghi người liên hệ của đơn ở dòng
   *  nhóm (xếp theo hạn thì dưới mã đơn), để biết hoá đơn nào của ai. */
  hienLienHe?: boolean;
}) {
  const tenLh = (r: ReceivableItemRow) => r.lien_he_ten ?? "Chưa ghi người liên hệ";
  const [xep, setXep] = useState<Xep>("don");
  // Chứng từ gộp nhiều đơn ra nhiều dòng: tên truy cập thêm mã đơn để hai ô tick, hai nút Thu không trùng tên.
  const nhieuPhan = new Set(items.filter((r, i) => items.findIndex((x) => x.invoice_id === r.invoice_id) !== i).map((r) => r.invoice_id));
  const hauToDon = (r: ReceivableItemRow) => (nhieuPhan.has(r.invoice_id) ? ` đơn ${r.order_code}` : "");

  if (items.length === 0) {
    return <p className="kt-mo">{dangLoc ? "Không có hoá đơn nào còn nợ ở mục này." : "Không còn hoá đơn nào nợ."}</p>;
  }

  // Mã co giãn, tối thiểu 104 (ô tick + "HDB00002"), Số hoá đơn 80, Ngày 96 (ngày đọc đủ), Hạn thu 96 ("chưa đặt hạn"), nút Thu 64. Cột tiền
  // rộng theo số rộng nhất trong mọi dòng hoá đơn, dòng trả ngoài đơn, dòng nhóm và dòng Cộng.
  const theoHan = xep === "han";
  const nhomDon = [...new Set(items.map((r) => r.order_id))].map((id) => items.filter((r) => r.order_id === id));
  const cacTap = [...nhomDon, items];
  const cotTien = (k: CotTien) => [...items.map((r) => r[k] ?? 0), ...cacTap.map((ds) => cong(ds, k))];
  // Đệm ô bảng này 6px hai bên (`.kt-ncn-conno`).
  const rongTien = (so: (number | string)[], toiThieu: number) => rongCotTien(so, toiThieu, 10);
  const rong: (number | null)[] = [
    null, 80, ...(theoHan ? [rongCotTien(items.map((r) => r.order_code), 84, 6)] : []), 88, 96,
    rongTien([...items.map((r) => r.amount), ...items.map((r) => `+${vietSo(r.hoan_khong_don ?? 0)}`),
      ...cacTap.map(congGiaTri)], 96),
    rongTien(cotTien("deposit_offset_amount"), 90), rongTien(cotTien("direct_received_amount"), 90),
    rongTien(cotTien("remaining_amount"), 96),
    ...(coThu ? [60] : []),
  ];
  // Ô nhãn của dòng nhóm / dòng Cộng trải hết các cột trước Giá trị: Mã, Số, [Đơn bán], Ngày, Hạn thu.
  const cotDau = theoHan ? 5 : 4;
  const toiThieu = rong.reduce<number>((t, w) => t + (w ?? CO_GIAN), 0);

  // Xếp theo hạn thì không còn dòng nhóm: mã đơn bán có cột riêng.
  const dong = (row: ReceivableItemRow) => (
    <Fragment key={khoaPhan(row)}>
      <tr>
        <td title={soHoaDonHien(row.invoice_number, row.hoa_don_ma)}>
          {onChon && row.remaining_amount > 0 ? (
            <label className="kt-gop-trong">
              <input type="checkbox" aria-label={`Chọn hoá đơn ${soHoaDonHien(row.invoice_number, row.hoa_don_ma)}${hauToDon(row)}`}
                checked={chon?.has(khoaPhan(row)) ?? false}
                onChange={() => {
                  const moi = new Set(chon);
                  if (moi.has(khoaPhan(row))) moi.delete(khoaPhan(row));
                  else moi.add(khoaPhan(row));
                  onChon(moi);
                }} />
              <LienHoaDon ma={row.hoa_don_ma} onMo={onMoHoaDon}>{soHoaDonHien(row.invoice_number, row.hoa_don_ma)}</LienHoaDon>
            </label>
          ) : (
            <LienHoaDon ma={row.hoa_don_ma} onMo={onMoHoaDon}>{soHoaDonHien(row.invoice_number, row.hoa_don_ma)}</LienHoaDon>
          )}
        </td>
        <td title={row.invoice_number ? [row.invoice_symbol, row.invoice_number].filter(Boolean).join(" ") : undefined}>
          {row.invoice_number || <span className="lds-mu3">Không số</span>}
        </td>
        {theoHan && (
          <td title={hienLienHe ? `${row.order_code}, người liên hệ ${tenLh(row)}` : undefined}>
            {row.order_code}
            {hienLienHe && <div className="lds-mu kt-ncn-lh-duoi">{tenLh(row)}</div>}
          </td>
        )}
        <td>{ngay(ngayChungTu(row))}</td>
        <td title={row.due_date && !row.chua_dat_han ? chuHanDu(row.due_date, homNay) : undefined}>
          <OHanThu row={row} homNay={homNay} khachChuaDatHan={khachChuaDatHan} />
        </td>
        <td className="n">{vietSo(row.amount)}</td>
        <td className="n"><OTien so={row.deposit_offset_amount} /></td>
        <td className="n"><OTien so={row.direct_received_amount} /></td>
        <td className="n"><OTien so={row.remaining_amount} /></td>
        {coThu && (
          <td className="lds-nut">
            {row.remaining_amount > 0 && (
              <button type="button" className="kt-btn kt-btn--nho" aria-label={`Thu tiền hoá đơn ${soHoaDonHien(row.invoice_number, row.hoa_don_ma)}${hauToDon(row)}`}
                onClick={() => onThu(row)}>
                Thu
              </button>
            )}
          </td>
        )}
      </tr>
      {(row.hoan_khong_don ?? 0) > 0 && (
        <tr className="kt-ncn-phu" title="Tiền đã trả lại khách ngoài đơn, cộng nợ lại vào hoá đơn hạn muộn nhất">
          <td colSpan={cotDau} className="lds-mu">Trả lại khách ngoài đơn</td>
          <td className="n">{`+${vietSo(row.hoan_khong_don ?? 0)}`}</td>
          <td /><td /><td />
          {coThu && <td />}
        </tr>
      )}
    </Fragment>
  );

  let than: ReactNode;
  if (theoHan) {
    const ds = [...items].sort((a, b) =>
      a.due_date === b.due_date ? 0 : a.due_date == null ? 1 : b.due_date == null ? -1 : a.due_date < b.due_date ? -1 : 1);
    than = ds.map(dong);
  } else {
    // Gom theo đơn bán, giữ thứ tự máy chủ (đơn xuất hiện trước đứng trước).
    const nhom = new Map<number, { code: string; ds: ReceivableItemRow[] }>();
    for (const row of items) {
      const g = nhom.get(row.order_id) ?? { code: row.order_code, ds: [] };
      g.ds.push(row);
      nhom.set(row.order_id, g);
    }
    than = [...nhom.entries()].map(([orderId, g]) => (
      <Fragment key={orderId}>
        <tr className="lds-cong lds-nhom">
          <td colSpan={cotDau} title={`${g.code} ${vietSo(g.ds.length)} hoá đơn`}>
            <span className="lds-dinh-trai">
              {onMoDon ? (
                <button type="button" className="kt-lk" onClick={() => onMoDon(orderId)}>{g.code}</button>
              ) : (
                <span>{g.code}</span>
              )}
              <span className="lds-mu kt-ncn-ben">{`${vietSo(g.ds.length)} hoá đơn`}</span>
              {hienLienHe && <span className="kt-ncn-lh-ten">{tenLh(g.ds[0])}</span>}
            </span>
          </td>
          <td className="n">{vietSo(congGiaTri(g.ds))}</td>
          <td className="n"><OTien so={cong(g.ds, "deposit_offset_amount")} /></td>
          <td className="n"><OTien so={cong(g.ds, "direct_received_amount")} /></td>
          <td className="n"><OTien so={cong(g.ds, "remaining_amount")} /></td>
          {coThu && <td />}
        </tr>
        {g.ds.map(dong)}
      </Fragment>
    ));
  }

  return (
    <>
      <HangXep<Xep>
        chu={xep === "don" ? "Nhóm theo đơn bán" : "Xếp theo hạn thu, sớm nhất trên cùng"}
        giaTri={xep}
        luaChon={[["don", "Đơn bán"], ["han", "Hạn thu"]]}
        onDoi={setXep}
      />
      <div className="lds-bang">
        <table className={coThu ? "lds-g kt-ncn-conno kt-ghim-nut" : "lds-g kt-ncn-conno"} style={{ minWidth: toiThieu }} aria-label="Hoá đơn còn nợ">
          <colgroup>
            {rong.map((w, i) => <col key={i} style={w ? { width: w } : undefined} />)}
          </colgroup>
          <thead>
            <tr>
              <th>Mã</th>
              <th>Số hoá đơn</th>
              {theoHan && <th>Đơn bán</th>}
              <th>Ngày</th>
              <th>Hạn thu</th>
              <th className="n">Giá trị</th>
              <th className="n">Trừ cọc</th>
              <th className="n">Đã thu</th>
              <th className="n">Còn nợ</th>
              {coThu && <th aria-label="Thu tiền" />}
            </tr>
          </thead>
          <tbody>
            {than}
            <tr className="lds-cong">
              <td colSpan={cotDau}>{`Cộng ${vietSo(new Set(items.map((r) => r.invoice_id)).size)} hoá đơn`}</td>
              <td className="n">{vietSo(congGiaTri(items))}</td>
              <td className="n"><OTien so={cong(items, "deposit_offset_amount")} /></td>
              <td className="n"><OTien so={cong(items, "direct_received_amount")} /></td>
              <td className="n"><OTien so={cong(items, "remaining_amount")} /></td>
              {coThu && <td />}
            </tr>
          </tbody>
        </table>
      </div>
    </>
  );
}
