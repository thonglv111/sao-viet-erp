// Một dòng của danh sách (theo `pane-row.tsx` của qt-mold): chấm chưa đọc, ô biểu tượng (rê chuột hay đang
// tick thì thành ô chọn), tiêu đề, dòng phụ kèm tiền và hạn, giờ; rê chuột ra nút duyệt nhanh và mở.
import { memo, type ElementType, type MouseEvent } from "react";
import { ArrowUpRight, Bell, Check, ClipboardCheck, Clock, Info } from "lucide-react";

import type { Dong } from "../../api/hopThu";
import type { KieuQuyet } from "../../components/duyet/HoanDuyet";
import { cauDau } from "../../components/duyet/vuongDuyet";
import { money } from "../../utils/format";
import { chuTrangThaiViec, chuHan, duyetDuoc, gio } from "./chu";

export const DongHopThu = memo(function DongHopThu({
  dong,
  dangXem,
  daTick,
  dangTick,
  daDuyet,
  kieuQuyet,
  onChon,
  onTick,
  onDuyet,
  khoaDuyet,
  onMo,
  onTheo,
  lienKet,
  onXem,
}: {
  dong: Dong;
  dangXem: boolean;
  daTick: boolean;
  /** Đang có dòng được tick: ô chọn hiện ở mọi dòng duyệt được. */
  dangTick: boolean;
  /** Đã bấm Duyệt, đang trong 5 giây chờ. */
  daDuyet: boolean;
  /** Quyết khác Duyệt mà máy chủ đã nhận, màn chưa đọc lại. */
  kieuQuyet?: KieuQuyet;
  onChon: (dong: Dong) => void;
  onTick: (dong: Dong) => void;
  onDuyet: (dong: Dong) => void;
  /** Máy chủ sẽ từ chối lần duyệt này: nút mờ, câu lý do hiện trên dòng. */
  khoaDuyet?: string;
  onMo: (dong: Dong) => void;
  /** Liên kết được mở ở thẻ mới: tính là đã đọc. */
  onTheo: (dong: Dong) => void;
  /** Địa chỉ mở thẳng chứng từ; dòng không có đích thì là nút thường. */
  lienKet: string | null;
  /** Điện thoại: bấm dòng vào thẳng chứng từ, nút này mới mở nội dung tin. */
  onXem: ((dong: Dong) => void) | null;
}) {
  const viec = dong.kind === "task" ? dong : null;
  const tickDuoc = !daDuyet;
  const duyetNgay = duyetDuoc(dong) && !daDuyet;
  // Vừa quyết: dòng đổi cùng lúc với ngăn, không đợi danh sách đọc lại.
  const sauQuyet = !daDuyet || !viec ? null
    : kieuQuyet === "reject" ? chuTrangThaiViec("rejected", viec.type, viec.returnTo)
    : kieuQuyet === "answer" ? { chu: "Đã trả lời", sac: "xam" }
    : kieuQuyet === "transfer" ? { chu: "Đã chuyển", sac: "xam" }
    : { chu: "Đã duyệt", sac: "la" };
  const tieuDe = daDuyet ? dong.title.replace(/ chờ bạn (duyệt|cho ý kiến)$/, "") : dong.title;
  const han = daDuyet ? null : chuHan(dong);
  const trangThai = viec && viec.status !== "pending" ? chuTrangThaiViec(viec.status, viec.type, viec.returnTo) : null;
  const Hinh = viec ? ClipboardCheck : Bell;
  const Than = (lienKet ? "a" : "button") as ElementType;
  return (
    <li
      className={`ht-dong${dangXem ? " is-xem" : ""}${dong.unread ? " is-moi" : ""}${daTick || dangTick ? " is-tick" : ""}`}
      data-key={dong.key}
    >
      <span className="ht-dong__cham" aria-hidden="true" />
      <span className="ht-dong__o">
        <span className={`ht-dong__hinh ht-dong__hinh--${viec ? "viec" : "tin"}`} aria-hidden="true">
          <Hinh size={16} />
        </span>
        {tickDuoc && (
          <label className="ht-dong__tick">
            <input type="checkbox" checked={daTick} onChange={() => onTick(dong)} aria-label={`Chọn ${dong.title}`} />
          </label>
        )}
      </span>
      <Than
        {...(lienKet ? { href: lienKet } : { type: "button" })}
        className="ht-dong__than"
        aria-current={dangXem ? "true" : undefined}
        onClick={(e: MouseEvent) => {
          // Ctrl-bấm, Shift-bấm: để trình duyệt mở thẻ mới; bấm thường vẫn đọc tại chỗ.
          if (lienKet && (e.ctrlKey || e.metaKey || e.shiftKey)) return onTheo(dong);
          e.preventDefault();
          onChon(dong);
        }}
        onAuxClick={(e: MouseEvent) => { if (lienKet && e.button === 1) onTheo(dong); }}
      >
        <span className="ht-dong__tieude">
          {dong.unread && <span className="ht-an">Chưa đọc. </span>}
          {tieuDe}
        </span>
        <span className="ht-dong__phu">
          {sauQuyet ? (
            <span className={`ht-chip ht-chip--${sauQuyet.sac}`}>{sauQuyet.chu}</span>
          ) : (
            trangThai && <span className={`ht-chip ht-chip--${trangThai.sac}`}>{trangThai.chu}</span>
          )}
          {duyetNgay && khoaDuyet && <span className="ht-dong__khoa">{cauDau(khoaDuyet)}</span>}
          {dong.sub && <span className="ht-dong__ai">{dong.sub}</span>}
          {viec?.note && <span className="ht-dong__mota">{viec.note}</span>}
          {dong.amount !== null && <span className="ht-chip">{money(dong.amount)}</span>}
          {han && !trangThai && (
            <span className={`ht-chip${dong.overdue ? " ht-chip--do" : ""}`}>
              <Clock size={12} aria-hidden="true" />
              {han}
            </span>
          )}
        </span>
      </Than>
      <span className="ht-dong__cuoi">
        <span className="ht-dong__gio">
          <time dateTime={dong.at}>{gio(dong.at)}</time>
          {dong.count > 1 && <span>{dong.count} lần</span>}
        </span>
        <span className="ht-dong__nut">
          {duyetNgay && (
            <button type="button" title={khoaDuyet ?? "Duyệt"} aria-label={`Duyệt ${dong.title}`} disabled={!!khoaDuyet}
              onClick={() => onDuyet(dong)}>
              <Check size={16} aria-hidden="true" />
            </button>
          )}
          <button type="button" title="Mở" aria-label={`Mở ${tieuDe}`} onClick={() => onMo(dong)}>
            <ArrowUpRight size={16} aria-hidden="true" />
          </button>
        </span>
        {onXem && (
          <button type="button" className="ht-dong__xem" aria-label={`Xem nội dung ${dong.title}`} title="Xem nội dung" onClick={() => onXem(dong)}>
            <Info size={18} aria-hidden="true" />
          </button>
        )}
      </span>
    </li>
  );
});
