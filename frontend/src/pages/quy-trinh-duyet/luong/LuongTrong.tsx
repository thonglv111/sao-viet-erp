// Loại chưa có luồng: chọn một mẫu để bắt đầu. Theo `flow/start-page.tsx` của qt-mold.
import { useState } from "react";
import { ArrowDownUp, ChevronRight, Copy, PenLine, Split, UserCheck } from "lucide-react";

import { duyetApi, type Suggestion, type TruongLoai } from "../../../api/duyet";
import { templateGraph, type FlowGraph, type TemplateId } from "../../../lib/so-do-duyet/index.ts";
import { soVi } from "./chu";

const CHU_MAU = { head: "Trưởng đơn vị", up: "Cấp trên" };

export function LuongTrong({ token, tenLoai, goiY, truong, onVe }: {
  token: string;
  tenLoai: string;
  goiY: readonly Suggestion[];
  truong: readonly TruongLoai[];
  /** `null` = vẽ từ đầu. */
  onVe: (graph: FlowGraph | null) => void;
}) {
  const [chep, setChep] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const khoang = goiY.find((g) => g.id === "ranges");
  // Mốc chia theo trường máy chủ gợi ý: tiền, hay một số khác như số ngày nghỉ.
  const chia = truong.find((t) => t.name === khoang?.field);
  const tieuDe = !chia || chia.money ? "Theo khoảng tiền" : `Theo ${chia.title.toLocaleLowerCase("vi")}`;
  const loaiChep = goiY.find((g) => g.id === "copy")?.types ?? [];
  const moc = soVi(khoang?.bound ?? 20_000_000);
  const mau = (id: TemplateId) => onVe(templateGraph(id, CHU_MAU,
    id === "ranges" ? { field: khoang?.field ?? "", bound: khoang?.bound } : {}));
  const chepTu = async (type: string) => {
    setLoi(null);
    try {
      onVe((await duyetApi.flow(token, type)).graph);
    } catch {
      setLoi("Không chép được luồng của loại đó. Thử lại hoặc chọn mẫu khác.");
    }
  };
  const the = (ten: string, phu: string, Icon: typeof UserCheck, onClick: () => void, khoa?: boolean) => (
    <button type="button" className="qtl__mau" onClick={onClick} disabled={khoa}>
      <Icon size={18} aria-hidden="true" />
      <span className="qtl__mau-chu">
        <span>{ten}</span>
        <span className="qtl__phu">{phu}</span>
      </span>
      <ChevronRight size={16} aria-hidden="true" />
    </button>
  );
  return (
    <div className="qtl__bat-dau">
      <h2>Ai duyệt {tenLoai.toLocaleLowerCase("vi")}?</h2>
      {chep ? (
        <>
          <p className="qtl__phu">Chọn loại để chép luồng</p>
          {loaiChep.map((t) => (
            <button key={t.type} type="button" className="qtl__mau qtl__mau--dong" onClick={() => void chepTu(t.type)}>
              <span className="qtl__mau-chu">{t.title}</span>
              <ChevronRight size={16} aria-hidden="true" />
            </button>
          ))}
          {loi && <p className="qtl__ds-loi is-loi" role="alert">{loi}</p>}
          <button type="button" className="btn btn--secondary" onClick={() => setChep(false)}>Quay lại</button>
        </>
      ) : (
        <>
          <p className="qtl__phu">Bắt đầu từ một mẫu</p>
          <div className="qtl__mau-ds">
            {the("Một người duyệt", "Trưởng đơn vị của người lập", UserCheck, () => mau("one"))}
            {the("Hai bước", "Trưởng đơn vị của người lập, rồi cấp trên của họ", ArrowDownUp, () => mau("two"))}
            {the(tieuDe,
              khoang?.field ? `Dưới ${moc}: trưởng đơn vị. Từ ${moc}: thêm cấp trên` : "Loại này không có trường tiền để chia",
              Split, () => mau("ranges"), !khoang?.field)}
            {the("Chép từ loại khác", loaiChep.length ? "Chọn một loại đã có luồng" : "Chưa có loại nào có luồng để chép",
              Copy, () => setChep(true), !loaiChep.length)}
            {the("Vẽ từ đầu", "Sơ đồ trống, thêm bằng dấu cộng", PenLine, () => onVe(null))}
          </div>
        </>
      )}
    </div>
  );
}
