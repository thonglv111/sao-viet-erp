// Cột "Màu và cách in" của bảng Quy cách, dùng chung cho trang bài ghép và trang lệnh.
import { getPantoneColor, laMucPha } from "../../../components/MucIn";
import { nhanCachIn } from "../../keHoachSxShared";

/** Mực thường theo thứ tự C M Y K, màu pha đứng sau. */
const thuTu = (m: string) => {
  const i = ["C", "M", "Y", "K"].indexOf(m);
  return i < 0 ? 4 : i;
};

/** Chấm mực một mặt: luôn một dòng. Tên màu pha dài thì cắt, chú thích nổi ghi đủ. */
function MucCham({ muc }: { muc: string[] }) {
  const sap = [...muc].sort((x, y) => thuTu(x) - thuTu(y));
  const thuong = sap.filter((m) => !laMucPha(m));
  return (
    <span className="bi-muc">
      {thuong.length > 0 && <span className="bi-muc__cum">{thuong.map((m) => <b key={m} data-muc={m}>{m}</b>)}</span>}
      {sap.filter(laMucPha).map((m) => (
        <span key={m} className="bi-muc__pha" title={m}>
          <i style={{ background: getPantoneColor(m).bg }} />
          <span>{m.replace(/^PANTONE\s+/i, "")}</span>
        </span>
      ))}
    </span>
  );
}

const HAI_MAT = ["hai_mat", "tu_tro", "tro_nhip"];

function chuCachIn(cachIn: string | null | undefined, haiMatGiong: boolean): string | null {
  const nhan = nhanCachIn(cachIn);
  if (cachIn === "tu_tro" || cachIn === "tro_nhip") return `2 mặt ${nhan!.toLowerCase()}`;
  if (haiMatGiong && !(cachIn && HAI_MAT.includes(cachIn))) return "2 mặt";
  return nhan;
}

/** Hai mặt giống hệt nhau thì một hàng chấm; chỉ khác màu mới tách hàng A, hàng B. */
export function MauIn({ a, b, cachIn }: { a: string[]; b: string[]; cachIn: string | null | undefined }) {
  const tapA = new Set(a);
  const giong = b.length > 0 && tapA.size === new Set(b).size && b.every((m) => tapA.has(m));
  const chu = chuCachIn(cachIn, giong);
  return (
    <span className="bi-mau">
      {b.length > 0 && !giong ? (
        <span className="bi-muc2">
          <span><em>A</em><MucCham muc={a} /></span>
          <span><em>B</em><MucCham muc={b} /></span>
        </span>
      ) : <MucCham muc={a} />}
      {chu && <small>{chu}</small>}
    </span>
  );
}
