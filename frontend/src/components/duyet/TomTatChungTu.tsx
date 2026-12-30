// Phần "đang duyệt cái gì": bảng dòng và các ô thông tin của chứng từ. Ngăn bên phải và hộp Duyệt mở từ
// dòng danh sách dùng chung, để hai chỗ không bao giờ nói khác nhau.
import type { TomTat } from "../../api/duyetViec";
import { money } from "../../utils/format";

/** `daNoi`: chữ đã nằm ở đầu ngăn (loại đơn, số tiền lớn); ô dữ kiện lặp lại đúng chữ đó thì bỏ. */
export function TomTatChungTu({ tom, daNoi = [] }: { tom: TomTat; daNoi?: readonly (string | null)[] }) {
  const gon = (s: string) => s.replace(/\s/g, "");
  const bo = new Set(daNoi.filter((s): s is string => !!s).map(gon));
  const duKien = tom.facts.filter((f) => !bo.has(gon(f.value)));
  return (
    <>
      <BangDong tom={tom} />
      {duKien.length > 0 && (
        <dl className="ht-doc__dukien">
          {duKien.map((f) => (
            <div key={f.label}>
              <dt>{f.label}</dt>
              <dd className={f.tone ? `is-${f.tone}` : undefined}>{f.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </>
  );
}

function BangDong({ tom }: { tom: TomTat }) {
  if (tom.columns.length === 0 || tom.rows.length === 0) return null;
  const so = (kind: string) => kind !== "text";
  const chu = (kind: string, v: string | number | null | undefined) => {
    if (v === null || v === undefined || v === "") return "";
    if (typeof v !== "number") return v;
    return kind === "money" ? money(v) : v.toLocaleString("vi-VN");
  };
  return (
    <div className="ht-doc__bang">
      <table>
        <thead>
          <tr>{tom.columns.map((c) => <th key={c.key} className={so(c.kind) ? "is-so" : undefined}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {tom.rows.map((r, i) => (
            <tr key={i}>
              {tom.columns.map((c) => (
                <td key={c.key} data-nhan={c.label} className={so(c.kind) ? "is-so" : undefined}>
                  {chu(c.kind, r[c.key])}
                  {c.note && r[c.note] != null && r[c.note] !== "" && <span className="ht-doc__chu">{r[c.note]}</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {tom.moreRows > 0 && <p className="ht-doc__them">Còn {tom.moreRows} dòng nữa</p>}
    </div>
  );
}
