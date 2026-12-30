// Xác nhận duyệt nhiều việc một lượt, dùng chung cho Hộp thư và Công việc. Một lượt không gửi được ý kiến
// hay ô điền, nên việc bị vướng được kể ra TRƯỚC khi bấm chứ không hỏng sau 5 giây.
import type { CanhBaoDuyet, VuongDuyet } from "../../api/hopThu";
import { money } from "../../utils/format";
import { ConfirmDialog } from "../ConfirmDialog";
import "./hop-duyet.css";

export interface ViecDuyetNhieu {
  taskId: string;
  /** vd "Đơn mua hàng PMH-0001". */
  ten: string;
  amount: number | null;
  /** Câu phân biệt hai đơn cùng loại, như trên dòng danh sách. */
  moTa?: string | null;
}

export function HopDuyetNhieu({ hop, onDong, onDuyet }: {
  hop: { viec: ViecDuyetNhieu[]; vuong: VuongDuyet[]; canhBao?: CanhBaoDuyet[] } | null;
  onDong: () => void;
  onDuyet: (viec: ViecDuyetNhieu[]) => void;
}) {
  const seDuyet = hop ? hop.viec.filter((v) => !hop.vuong.some((x) => x.taskId === v.taskId)) : [];
  const moTaCua = new Map((hop?.viec ?? []).map((v) => [v.taskId, v.moTa]));
  const nhac = new Map((hop?.canhBao ?? []).map((c) => [c.taskId, c]));
  const theoCau = new Map<string, number>();
  seDuyet.forEach((d) => {
    const n = nhac.get(d.taskId);
    if (n) theoCau.set(n.message, (theoCau.get(n.message) ?? 0) + 1);
  });
  return (
    <ConfirmDialog
      tieuDeNhe
      open={hop !== null}
      title={seDuyet.length ? `Duyệt ${seDuyet.length} đơn?` : "Không đơn nào duyệt được một lượt"}
      message={seDuyet.length ? "Mỗi đơn được duyệt nguyên như hiện có, không kèm ý kiến. Bạn có 5 giây để hoàn tác." : undefined}
      confirmLabel={`Duyệt ${seDuyet.length} đơn`}
      cancelLabel="Thôi"
      hideConfirm={seDuyet.length === 0}
      onCancel={onDong}
      onConfirm={() => onDuyet(seDuyet)}
    >
      {[...theoCau].map(([cau, so]) => (
        <p key={cau} className="ht-lo__canhbao" role="alert">{so} {cau}</p>
      ))}
      {seDuyet.length > 0 && (
        <ul className="ht-lo">
          {seDuyet.map((d) => (
            <li key={d.taskId}>
              <span>{d.ten}{d.moTa && <span className="ht-lo__mota">{d.moTa}</span>}{nhac.has(d.taskId) && <span className="ht-lo__nhac">{nhac.get(d.taskId)?.note}</span>}</span>
              <span>{d.amount === null ? "" : money(d.amount)}</span>
            </li>
          ))}
          {seDuyet.every((d) => d.amount !== null) && (
            <li className="ht-lo__tong">
              <span>Tổng cộng</span>
              <span>{money(seDuyet.reduce((s, d) => s + (d.amount ?? 0), 0))}</span>
            </li>
          )}
        </ul>
      )}
      {hop && hop.vuong.length > 0 && (
        <div className="ht-vuong" role="alert">
          <p>Không duyệt lượt này, mở từng đơn để duyệt:</p>
          <ul>
            {hop.vuong.map((v) => (
              <li key={v.taskId}>
                <span>
                  {v.number ? `${v.typeTitle} ${v.number}` : v.typeTitle}
                  {moTaCua.get(v.taskId) && <span className="ht-lo__mota">{moTaCua.get(v.taskId)}</span>}
                </span>
                <span>{v.reason}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ConfirmDialog>
  );
}
