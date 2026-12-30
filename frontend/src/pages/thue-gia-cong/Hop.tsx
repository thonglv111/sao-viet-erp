// Vỏ chung của các hộp thao tác Thuê gia công và các mẩu dùng lại bên trong: đầu việc, ô số có đơn vị,
// hàng lựa chọn. Bấm Enter trong ô là lưu; bấm ra nền không đóng vì hộp có chữ đang gõ. Trên điện thoại
// hộp là tấm trượt từ đáy.
import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import type { TgcLenh } from "../../api/thueGiaCong";
import { Button } from "../../components/Button";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { vietSoGo } from "./tgc";
import "../../components/confirm-dialog.css";
import "./thue-gia-cong.css";

export function Hop({ ten, nut, loi, khoa = false, dangLuu, coHopTren = false, onDong, onLuu, children }: {
  ten: string;
  /** Chữ trên nút lưu. */
  nut: string;
  loi: string | null;
  khoa?: boolean;
  dangLuu: boolean;
  /** Đang có hộp hỏi chồng lên: Esc là của hộp đó. */
  coHopTren?: boolean;
  onDong: () => void;
  onLuu: () => void;
  children: ReactNode;
}) {
  const moi = useRef({ onDong, dangLuu, coHopTren });
  moi.current = { onDong, dangLuu, coHopTren };
  useEffect(() => {
    const phim = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || moi.current.dangLuu || moi.current.coHopTren) return;
      moi.current.onDong();
    };
    document.addEventListener("keydown", phim);
    return () => document.removeEventListener("keydown", phim);
  }, []);
  return createPortal(
    // Hộp treo ở body nhưng sự kiện React vẫn nổi lên nơi gọi (vd ngăn Việc của tổ) — chặn lại ở đây.
    <div className="cdlg-overlay tgc-hop-nen" onClick={(e) => e.stopPropagation()} onMouseDown={(e) => e.stopPropagation()}>
      <form className="cdlg tgc-hop" role="dialog" aria-modal="true" aria-label={ten} noValidate
        onSubmit={(e) => { e.preventDefault(); e.stopPropagation(); if (!dangLuu && !khoa) onLuu(); }}>
        <div className="cdlg__head">
          <h2 className="tgc-hop__ten">{ten}</h2>
          <button type="button" className="cdlg__close" aria-label="Đóng" disabled={dangLuu} onClick={onDong}><X size={18} /></button>
        </div>
        <div className="cdlg__body">{children}</div>
        <div className="cdlg__foot">
          {loi && <span className="tgc-hop__loi" role="alert">{loi}</span>}
          <button type="button" className="btn btn--ghost" disabled={dangLuu} onClick={onDong}>Đóng</button>
          <Button type="submit" variant="accent" loading={dangLuu} disabled={khoa}>{nut}</Button>
        </div>
      </form>
    </div>,
    document.body,
  );
}

/** Đầu khối một việc: tên việc, mã lệnh, mặt hàng — cách nhau bằng khoảng trắng. */
export function DauViec({ ten, lenh }: { ten: string; lenh: TgcLenh[] }) {
  return (
    <div className="tgc-viec">
      <span>{ten}</span>
      {lenh.map((l) => <span key={l.lsx_id} className="tgc-mu">{l.lsx_ma}</span>)}
      {lenh.length === 1 && lenh[0].mat_hang && <span className="tgc-mu tgc-viec__hang">{lenh[0].mat_hang}</span>}
    </div>
  );
}

export function OSo({ value, onChange, hau, nhan, tuChon = false }: {
  value: string;
  onChange: (v: string) => void;
  hau: string;
  /** Tên ô cho trình đọc màn hình. */
  nhan: string;
  /** Mở hộp là đứng sẵn ở ô này, bôi đen số điền sẵn để gõ đè. */
  tuChon?: boolean;
}) {
  const o = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!tuChon) return;
    o.current?.focus({ preventScroll: true });
    o.current?.select();
  }, [tuChon]);
  return (
    <span className="tgc-f__khung">
      <OGoDinhDang ref={o} inputMode="decimal" value={value} placeholder="0" aria-label={nhan}
        onChange={(e) => onChange(vietSoGo(e.target.value))} />
      <span className="tgc-f__hau">{hau}</span>
    </span>
  );
}

export function HangChon<T extends string>({ ten, nhan, muc, dang, onChon }: {
  ten: string;
  nhan: string;
  muc: { gia: T; chu: string }[];
  dang: T | null;
  onChon: (v: T) => void;
}) {
  return (
    <div className="tgc-chon" role="radiogroup" aria-label={nhan}>
      {muc.map((m) => (
        <label key={m.gia}>
          <input type="radio" name={ten} checked={dang === m.gia} onChange={() => onChon(m.gia)} />
          {m.chu}
        </label>
      ))}
    </div>
  );
}
