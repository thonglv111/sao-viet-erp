// Lưới người của dải ghi và của phần sửa một lần ghi: mỗi người một dòng Sản lượng, Lỗi. Từ 11 người thì chia hai
// cột (cột chia bằng CSS theo bề rộng khung, hẹp thì xếp một cột), đổ từ trên xuống nên thứ tự trong trang là
// thứ tự đọc, cũng là thứ tự Tab.
import {
  forwardRef, useImperativeHandle, useRef,
  type ChangeEvent, type KeyboardEvent, type ReactNode,
} from "react";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { Icon } from "../../components/Icons";
import { num } from "../keHoachSxShared";
import { dinhDangSo, soVuot, tron3, viTriConTro, type SoGo, type SoNguoiGo } from "./tinhTungNguoi";

export interface DongLuoi {
  id: number;
  ten: string;
  /** Chữ xám sau tên: mã (khi trùng tên), tổ (người tổ khác). */
  phu: string[];
  nghi: string | null;
  coO: boolean;
  /** Có nút × để bỏ người vừa thêm. */
  bo: boolean;
}

export interface LuoiNguoiRef {
  /** Ô Sản lượng của người đầu tiên có ô, chỉ khi máy có chuột (điện thoại thì không bật bàn phím ảo). Trả về
   *  true khi lưới đã vẽ ô. */
  vaoDau: () => boolean;
  /** Ô Sản lượng của một người; false khi dòng chưa vẽ. */
  vaoNguoi: (id: number) => boolean;
}

/** Máy có chuột: chỉ ở đó mới tự đưa con trỏ vào ô. */
export const coChuot = () => typeof matchMedia === "function" && matchMedia("(hover: hover) and (pointer: fine)").matches;

/** Quá chừng này người thì lưới ghi chia hai cột. */
const NHIEU_NGUOI = 10;

export const LuoiNguoi = forwardRef<LuoiNguoiRef, {
  dong: DongLuoi[];
  so: SoNguoiGo;
  onSo?: (id: number, cot: keyof SoGo, chu: string) => void;
  onBo?: (id: number) => void;
  /** Enter hoặc mũi tên xuống ở ô cuối: đi tới nút Ghi (hoặc Lưu). */
  onCuoi?: () => void;
  /** Chỉ xem: số là chữ, không có ô. */
  chiDoc?: boolean;
  /** Có thì lưới có hàng tiêu đề Sản lượng, Lỗi và ô này nằm ở đầu cột thứ nhất (ô ngày làm). */
  ngay?: ReactNode;
  /** Dòng cuối của cột cuối (dòng Còn ghi được). */
  chan?: ReactNode;
  /** Lưới ghi rộng cả khung: đông người thì chia hai cột. Lưới nằm trong cột lần ghi hẹp thì luôn một cột. */
  chiaHai?: boolean;
}>(function LuoiNguoi({ dong, so, onSo, onBo, onCuoi, chiDoc, ngay, chan, chiaHai }, ref) {
  const khung = useRef<HTMLDivElement>(null);
  const oTot = () => khung.current?.querySelector<HTMLInputElement>('input[data-cot="tot"]') ?? null;

  useImperativeHandle(ref, () => ({
    vaoDau: () => {
      const o = oTot();
      if (o && coChuot()) o.focus({ preventScroll: true });
      return !!o;
    },
    vaoNguoi: (id) => {
      const o = khung.current?.querySelector<HTMLInputElement>(`input[data-cot="tot"][data-id="${id}"]`);
      o?.focus();
      return !!o;
    },
  }));

  function phim(e: KeyboardEvent<HTMLInputElement>, cot: keyof SoGo) {
    // Ctrl+Enter là phím ghi của cả dải, để cho form bắt.
    if (e.ctrlKey || e.metaKey) return;
    if (e.key !== "Enter" && e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    // Enter đi ngang như Tab (Sản lượng, Lỗi, người sau); mũi tên lên xuống giữ nguyên cột.
    const ds = [...(khung.current?.querySelectorAll<HTMLInputElement>(e.key === "Enter" ? "input[data-cot]" : `input[data-cot="${cot}"]`) ?? [])];
    const ke = ds.indexOf(e.currentTarget) + (e.key === "ArrowUp" ? -1 : 1);
    if (ke >= ds.length) onCuoi?.();
    else ds[ke]?.focus();
  }

  /** Chấm nghìn ngay khi gõ, giữ con trỏ đúng chỗ. Bộ gõ đang giữ từ thì để nguyên chữ, chốt xong mới chấm. */
  function go(e: ChangeEvent<HTMLInputElement>, id: number, cot: keyof SoGo) {
    const el = e.target;
    if ((e.nativeEvent as InputEvent).isComposing) { onSo?.(id, cot, el.value); return; }
    const cu = el.value;
    const moi = dinhDangSo(cu);
    if (moi !== cu) {
      const tro = viTriConTro(cu, el.selectionStart ?? cu.length, moi);
      el.value = moi;
      el.setSelectionRange(tro, tro);
    }
    onSo?.(id, cot, moi);
  }

  const hai = !!chiaHai && dong.length > NHIEU_NGUOI;
  const nua = hai ? Math.ceil(dong.length / 2) : dong.length;
  const cacCot = hai ? [dong.slice(0, nua), dong.slice(nua)] : [dong];

  return (
    <div ref={khung} className={`sxx-cot${hai ? " sxx-cot--hai" : ""}`}>
      {cacCot.map((c, i) => (
        <div key={i}>
          {ngay !== undefined && (
            <div className="sxx-h sxx-h--dau">
              {i === 0 ? ngay : <span />}
              <span className="sxx-h__p" aria-hidden="true">Sản lượng</span>
              <span className="sxx-h__p" aria-hidden="true">Lỗi</span>
            </div>
          )}
          {c.map((d) => (
            <div key={d.id} className="sxx-h">
              <span className={`sxx-h__ten${d.nghi && !d.coO ? " mo" : ""}`} title={[d.ten, ...d.phu].join(" ")}>
                <span>{d.ten}</span>
                {d.phu.map((p) => <small key={p}>{p}</small>)}
                {d.nghi && d.coO && <small className="do">{d.nghi}</small>}
                {d.bo && (
                  <button type="button" className="sxx-h__bo" tabIndex={-1} aria-label={`Bỏ ${d.ten}`} onClick={() => onBo?.(d.id)}>
                    <Icon name="x" size={13} />
                  </button>
                )}
              </span>
              {chiDoc ? (["tot", "hong"] as const).map((k) => (
                <span key={k} className="sxx-h__p">{so[d.id]?.[k] && so[d.id]?.[k] !== "0" ? so[d.id]?.[k] : ""}</span>
              )) : d.coO ? (["tot", "hong"] as const).map((k) => (
                <OGoDinhDang key={k} className="sxx-h__o" inputMode="decimal" autoComplete="off" data-cot={k} data-id={d.id}
                  aria-label={`${k === "tot" ? "Sản lượng" : "Lỗi"} của ${d.ten}`} value={so[d.id]?.[k] ?? ""}
                  onChange={(e) => go(e, d.id, k)} onKeyDown={(e) => phim(e, k)} onFocus={(e) => e.currentTarget.select()} />
              )) : <span className="sxx-h__nghi">{d.nghi}</span>}
            </div>
          ))}
          {i === cacCot.length - 1 && chan}
        </div>
      ))}
    </div>
  );
});

/** Dòng cuối của lưới ghi: số còn ghi được tụt dần theo tay gõ, quá thì thành "Vượt N" màu đỏ. Hai số là tổng
 *  Sản lượng và Lỗi đang gõ, thẳng cột với các ô. `tran` null (không có trần): không hiện số còn ghi được. */
export function HangTong({ tran, tot, hong, dv, testid }: {
  tran: number | null;
  tot: number;
  hong: number;
  dv: string;
  testid?: string;
}) {
  const vuot = soVuot(tran, tot);
  const dd = dv ? ` ${dv}` : "";
  return (
    <div className="sxx-h sxx-h--tong" data-testid={testid}>
      <span className={`sxx-h__ten${vuot > 0 ? " do" : ""}`}>
        {vuot > 0 ? <span role="alert">{`Vượt ${num(vuot)}${dd}`}</span>
          : tran != null ? `Còn ghi được ${num(tron3(tran - tot))}${dd}`
          : tot || hong ? `Tổng${dd}` : ""}
      </span>
      <span className={`sxx-h__p${vuot > 0 ? " do" : ""}`}>{tot ? num(tot) : ""}</span>
      <span className="sxx-h__p">{hong ? num(hong) : ""}</span>
    </div>
  );
}
