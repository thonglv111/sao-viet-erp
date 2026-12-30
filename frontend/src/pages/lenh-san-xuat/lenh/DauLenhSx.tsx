// Đầu trang lệnh sản xuất: một hàng (cùng lớp `bi-dau` với bài ghép) và dải tab. Nút ⋯ gom việc ít dùng;
// việc đang bị chặn vẫn hiện trong danh sách kèm lý do bằng chữ.
import { useState } from "react";
import type { LsxTrangThai } from "../../../api/client";
import { Button } from "../../../components/Button";
import { Icon } from "../../../components/Icons";
import { PopoverO } from "../../../components/PopoverO";
import { TrangThaiPill } from "../../keHoachSxShared";

export const TABS = [
  ["lenh", "Lệnh in"], ["vattu", "Vật tư"], ["dinhkem", "Tệp đính kèm"], ["nhatky", "Nhật ký"],
] as const;
export type Tab = (typeof TABS)[number][0];

export interface MucThem {
  chu: string;
  icon: "truck" | "trash";
  /** Vì sao đang không làm được. Có lý do thì mục mờ, lý do nằm ngay dưới. */
  lyDo?: string;
  /** Lối đi tiếp khi bị chặn (mở bài ghép). */
  loiRa?: { chu: string; lam: () => void };
  lam: () => void;
  danger?: boolean;
}

export function DauLenhSx({
  ma, trangThai, gap, coMoi, onQuayLai, onLamMoi, them, con, onToiThieu, dangLuu, dangDoi, coDoi, chanLuu,
  onHoanTac, onLuu, nutBai, sanSang, onSanSang, onMoLai, tab, onTab, chuaLuu, soTep,
}: {
  ma: string;
  trangThai: LsxTrangThai;
  gap: boolean;
  coMoi: boolean;
  onQuayLai: () => void;
  onLamMoi: () => void;
  them: MucThem[];
  /** Số ô còn thiếu; `null` = không hỏi (đã sẵn sàng, đã qua kế hoạch, đơn hủy). */
  con: number | null;
  onToiThieu: () => void;
  dangLuu: boolean;
  dangDoi: boolean;
  coDoi: boolean;
  chanLuu: boolean;
  onHoanTac: () => void;
  onLuu: () => void;
  nutBai: { ma: string; mo: () => void } | null;
  /** Nút Sẵn sàng; `null` = không vẽ. `tat` = còn thiếu. */
  sanSang: { tat: boolean } | null;
  onSanSang: () => void;
  onMoLai: (() => void) | null;
  tab: Tab;
  onTab: (t: Tab) => void;
  chuaLuu: boolean;
  soTep: number;
}) {
  const [neo, setNeo] = useState<HTMLElement | null>(null);
  return (
    <header className="bi-the">
      <div className="bi-dau">
        <button type="button" className="khsx-back" onClick={onQuayLai}>
          <Icon name="chevron" size={13} style={{ transform: "rotate(90deg)" }} /> Quay lại
        </button>
        <h1>{ma}</h1>
        <TrangThaiPill tt={trangThai} lg />
        {gap && <span className="lds-chip lds-chip--do lds-chip--vuong">Gấp</span>}
        <span className="bi-dau__cach" />
        <button type="button" className={`khsx-lammoi${coMoi ? " is-moi" : ""}`} onClick={onLamMoi}>
          <Icon name="refresh" size={13} />
          {coMoi ? "Có thay đổi mới, làm mới" : "Làm mới"}
        </button>
        {them.length > 0 && (
          <button
            type="button"
            className="lenh-them"
            aria-label="Thao tác khác với lệnh"
            aria-haspopup="menu"
            aria-expanded={!!neo}
            onClick={(e) => setNeo(neo ? null : e.currentTarget)}
          >
            <Icon name="more" size={16} />
          </button>
        )}
        {neo && (
          <PopoverO anchor={neo} label="Thao tác khác với lệnh" role="menu" width={300} onDong={() => setNeo(null)}>
            {them.map((m) => (
              <div key={m.chu} className="lenh-them__muc">
                <button
                  type="button"
                  role="menuitem"
                  className={`popo__item${m.danger ? " popo__item--xoa" : ""}`}
                  disabled={!!m.lyDo}
                  onClick={() => { setNeo(null); m.lam(); }}
                >
                  <Icon name={m.icon} size={14} /> {m.chu}
                </button>
                {m.lyDo && <span className="lenh-them__lydo">{m.lyDo}</span>}
                {m.loiRa && (
                  <button type="button" className="khsx-xlink lenh-them__loira" onClick={() => { setNeo(null); m.loiRa!.lam(); }}>
                    {m.loiRa.chu}
                  </button>
                )}
              </div>
            ))}
          </PopoverO>
        )}
        {con != null && (con > 0 ? (
          <button type="button" className="bi-con" onClick={onToiThieu}>
            <Icon name="alert" size={14} /> Còn {con} ô chưa điền
          </button>
        ) : <span className="bi-con bi-con--du"><Icon name="check" size={14} /> Đã điền đủ</span>)}
        {coDoi && <Button variant="ghost" disabled={dangLuu} onClick={onHoanTac}>Hoàn tác</Button>}
        {coDoi && <Button variant="primary" loading={dangLuu} disabled={chanLuu} onClick={onLuu}>Lưu thay đổi</Button>}
        {nutBai && <Button variant="ghost" onClick={nutBai.mo}>Mở {nutBai.ma}</Button>}
        {onMoLai && <Button variant="ghost" loading={dangDoi} onClick={onMoLai}>Mở lại để sửa</Button>}
        {sanSang && !coDoi && (
          <Button variant="accent" loading={dangDoi} disabled={sanSang.tat} onClick={onSanSang}>Sẵn sàng</Button>
        )}
      </div>
      <div className="bi-tabs" role="tablist" aria-label="Nội dung lệnh sản xuất">
        {TABS.map(([k, chu]) => (
          <button
            key={k}
            type="button"
            role="tab"
            id={`khsx-tab-${k}`}
            aria-selected={tab === k}
            aria-controls={`khsx-panel-${k}`}
            onClick={() => onTab(k)}
          >
            {chu}
            {k === "dinhkem" && soTep > 0 && (
              <span className="khsx-tabs__count" aria-label={`${soTep} tệp`}>{soTep}</span>
            )}
            {k === "lenh" && chuaLuu && <span className="khsx-tabs__dot" aria-label="có thay đổi chưa lưu" />}
          </button>
        ))}
      </div>
    </header>
  );
}
