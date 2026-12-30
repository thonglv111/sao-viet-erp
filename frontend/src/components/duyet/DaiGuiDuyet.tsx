// Dải "gửi đi sẽ qua ai" dưới phiếu nháp (`send-strip.tsx` của qt-mold). Máy tính: hàng người nối nhau. Điện thoại:
// một câu, bấm "Xem quy trình" ra tấm trượt từ dưới lên. Ngăn chứng từ tự vẽ nút gửi, lấy chữ từ `chuNutGui`.
import { Fragment, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, Send } from "lucide-react";

import { authed } from "../../api/client";
import type { XemTruocDuong } from "../../api/duyet";
import { DetailModal } from "../DetailModal";
import { AnhNguoi } from "./ChuoiNguoi";
import { DuongDi } from "./SoDoDuongDi";
import { cacCot, cacOXemTruoc, chuNutGui, nguoiDuocHoi, tenBuocRieng, type Cot } from "./duongDi";
import "./dai-gui.css";

/**
 * Hỏi đường của phiếu chưa gửi, 400 ms sau khi ngừng gõ; giữ câu trả lời cũ trong lúc đọc câu mới để màn không
 * nhảy. `giaTri` là ô đầu phiếu đang gõ, `id` là phiếu đã lưu. Không đọc được thì dải không hiện.
 */
export function useXemTruoc(token: string, loai: string, o: Parameters<typeof useXemTruocCho>[2]): XemTruocDuong | null {
  return useXemTruocCho(token, loai, o).xemTruoc;
}

/** Như `useXemTruoc`, thêm `dangCho`: đã hỏi mà chưa có câu trả lời nào (được hay hỏng) cho phiếu này.
 *  Nút gửi dùng để không hiện chữ "Xác nhận" khi chưa biết phiếu có phải qua duyệt không. */
export function useXemTruocCho(token: string, loai: string, { id, giaTri, nhip = 0, bat = true, ho }: {
  id?: string | number | null;
  giaTri?: Readonly<Record<string, unknown>>;
  nhip?: unknown;
  bat?: boolean;
  /** Khai hộ: mã nhân viên được khai. */
  ho?: number | null;
}): { xemTruoc: XemTruocDuong | null; dangCho: boolean } {
  const than = bat
    ? JSON.stringify({ type: loai, ...(id != null ? { id: String(id) } : {}), ...(giaTri ? { values: giaTri } : {}), ...(ho != null ? { employeeId: ho } : {}) })
    : "";
  const khoa = bat ? `${loai}/${id ?? ""}/${ho ?? ""}` : "";
  const [co, setCo] = useState<{ khoa: string; xt: XemTruocDuong | null }>({ khoa: "", xt: null });
  useEffect(() => {
    if (!than) return;
    let bo = false;
    const hen = window.setTimeout(() => {
      authed<XemTruocDuong>("/api/duyet/route/preview", token, { method: "POST", body: than })
        .then((xt) => !bo && setCo({ khoa, xt }))
        .catch(() => !bo && setCo({ khoa, xt: null }));
    }, 400);
    return () => { bo = true; window.clearTimeout(hen); };
  }, [token, than, khoa, nhip]);
  return { xemTruoc: co.khoa === khoa ? co.xt : null, dangCho: bat && co.khoa !== khoa };
}

/** Nhãn nhánh đứng trước bước nào. */
function nhanhTruocBuoc(cot: readonly Cot[]): Map<string, string> {
  const ra = new Map<string, string>();
  let cho = "";
  for (const c of cot) {
    if (c.kieu === "re") cho = c.nhanh;
    else if (cho && c.o[0]) {
      ra.set(c.o[0].key, cho);
      cho = "";
    }
  }
  return ra;
}

export function DaiGuiDuyet({ xemTruoc, gui }: {
  xemTruoc: XemTruocDuong | null;
  /** Nút gửi lặp lại ở chân tấm "Xem quy trình". */
  gui?: { onGui: () => void; dangGui?: boolean };
}) {
  const [mo, setMo] = useState(false);
  const [xemAi, setXemAi] = useState<number | null>(null);
  const duyet = xemTruoc?.approval;
  const buoc = duyet?.steps.filter((b) => b.status !== "skipped") ?? [];
  // Không có ai để hỏi và không có gì chặn thì không vẽ đường.
  if (!xemTruoc || (!buoc.length && !xemTruoc.blocked)) return null;
  const cot = duyet ? cacCot(duyet.graph, duyet.route, cacOXemTruoc(xemTruoc), xemTruoc.fieldInfo ?? []) : [];
  const nhanh = nhanhTruocBuoc(cot);
  const hoi = buoc.map((b) => ({ b, ...nguoiDuocHoi(b) }));
  // Một câu cho điện thoại: bước có nhiều người thì nói đủ, như dòng "Hoặc / Cùng N người" ở máy tính.
  const kemNguoi = (them: string[]) =>
    them.filter((t) => /^(Hoặc|Cùng) \d/.test(t)).map((t) => ` ${t[0]!.toLocaleLowerCase("vi-VN")}${t.slice(1)}`).join("");
  const cau = hoi.length && !xemTruoc.blocked ? `Gửi ${hoi.map((x) => x.ten + kemNguoi(x.them)).join(" rồi ")}` : "";

  return (
    <div className={`dy-gui${xemTruoc.blocked ? " is-chan" : ""}`}>
      <ol className="dy-gui__hang" aria-label="Đơn này gửi qua ai">
        <li className="dy-gui__o">
          <AnhNguoi nguoi={xemTruoc.submitter} co={24} />
          <span className="dy-gui__chu">
            <span>{xemTruoc.submitter.name}</span>
            <span className="dy-gui__duoi">Bạn gửi</span>
          </span>
        </li>
        {hoi.map(({ b, nguoi, ten, them, thay }, i) => (
          <Fragment key={b.index}>
            {/* Hai bước cùng đứng sau một chỗ là song song. */}
            <li aria-hidden="true" className="dy-gui__noi">
              {i > 0 && String(hoi[i - 1]!.b.after) === String(b.after) ? "và" : <ArrowRight className="dy-gui__vach" size={16} />}
            </li>
            <li className="dy-gui__o">
              {nhanh.get(`level:${b.index}`) && <span className="dy-gui__nhanh">{nhanh.get(`level:${b.index}`)}</span>}
              {nguoi ? <AnhNguoi nguoi={nguoi} co={24} /> : <span className="dy-gui__thieu" aria-hidden="true" />}
              <span className="dy-gui__chu">
                <span className={nguoi ? undefined : "dy-gui__do"}>{ten}</span>
                {(!nguoi || tenBuocRieng(b.title, b.groups[0]?.members ?? [])) && (
                  <span className="dy-gui__duoi">{nguoi ? b.title : "Nhờ quản trị viên chọn"}</span>
                )}
                {them.map((t, k) => {
                  const lop = `dy-gui__duoi${thay && k === 0 ? " is-thay" : ""}`;
                  // Dòng "Hoặc / Cùng N người" bấm xem được là ai.
                  return /^(Hoặc|Cùng) \d/.test(t) ? (
                    <button key={t} type="button" className={`${lop} dy-gui__ai`} aria-expanded={xemAi === b.index}
                      onClick={() => setXemAi(xemAi === b.index ? null : b.index)}>{t}</button>
                  ) : <span key={t} className={lop}>{t}</span>;
                })}
                {xemAi === b.index && (b.groups[0]?.members ?? []).slice(1).map((m) => (
                  <span key={m.id} className="dy-gui__duoi">{m.name}</span>
                ))}
              </span>
            </li>
          </Fragment>
        ))}
      </ol>
      {cau && <p className="dy-gui__cau">{cau}</p>}
      {duyet && (
        <button type="button" className="dy-gui__xem" onClick={() => setMo(true)}>Xem quy trình</button>
      )}
      {xemTruoc.blocked && (
        <div className="dy-gui__loi" role="alert">
          <span>Chưa gửi được</span>
          {xemTruoc.problems.map((p) => <span key={`${p.node}:${p.message}`}>{p.message}</span>)}
        </div>
      )}
      {mo && createPortal(
        <div className="dy-gui__tam">
          <DetailModal
            title="Đơn này gửi qua ai"
            width={1080}
            onClose={() => setMo(false)}
            footer={gui && (
              <button type="button" className="btn btn--primary dy-gui__nut" disabled={gui.dangGui || xemTruoc.blocked}
                onClick={() => { setMo(false); gui.onGui(); }}>
                <Send size={16} aria-hidden="true" />
                {chuNutGui(xemTruoc).nhan}
              </button>
            )}
          >
            <DuongDi cot={cot} />
          </DetailModal>
        </div>,
        document.body,
      )}
    </div>
  );
}
