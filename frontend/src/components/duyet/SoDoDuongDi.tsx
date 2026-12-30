// Đường đi của một chứng từ vẽ ngang: người lập, từng bước, chỗ rẽ kèm nhánh không đi, nơi đi tiếp. Khung hẹp
// thì xếp dọc. Theo `road-diagram.tsx` của qt-mold (ảnh chu-02). Cột do `duongDi.ts` tính.
import { Fragment, useLayoutEffect, useRef, useState } from "react";
import { ArrowRight, GitBranch } from "lucide-react";

import { AnhNguoi } from "./ChuoiNguoi";
import { veNgang, type Cot, type ODuong } from "./duongDi";
import "./duong-di.css";

function O({ o }: { o: ODuong }) {
  return (
    <div className={`dy-o is-${o.trangThai}`}>
      <span className="dy-o__dau">
        <span className="dy-o__nhan">{o.nhan}</span>
        {o.chu && <span className="dy-o__chu">{o.chu}</span>}
      </span>
      {o.ten && (
        <span className="dy-o__nguoi">
          {o.nguoi && <AnhNguoi nguoi={o.nguoi} co={24} />}
          <span className="dy-o__ten">{o.ten}</span>
        </span>
      )}
      {o.ghiChu.map((g) => <span key={g} className="dy-o__ghi">{g}</span>)}
    </div>
  );
}

/** Đường vào cột sau đã đi qua hết cột trước chưa (tô xanh khi xếp dọc). */
const daQua = (c: Cot) => c.kieu === "re" || c.o.every((o) => o.trangThai === "xong");

export function DuongDi({ cot }: { cot: readonly Cot[] }) {
  const khung = useRef<HTMLDivElement>(null);
  const [rong, setRong] = useState(0);
  useLayoutEffect(() => {
    const el = khung.current;
    if (!el) return;
    setRong(el.clientWidth);
    if (typeof ResizeObserver === "undefined") return;
    const xem = new ResizeObserver(() => setRong(el.clientWidth));
    xem.observe(el);
    return () => xem.disconnect();
  }, []);
  const ngang = veNgang(rong, cot.length);
  // Các thẻ cùng hàng chính cao bằng thẻ cao nhất; nhánh và bước song song xếp dưới giữ chiều cao của nó.
  useLayoutEffect(() => {
    const el = khung.current;
    if (!el) return;
    el.style.removeProperty("--dy-cao");
    if (!ngang) return;
    const cao = Array.from(el.querySelectorAll<HTMLElement>(".dy-cot > :first-child"), (t) => t.offsetHeight);
    if (Math.max(0, ...cao) > 0) el.style.setProperty("--dy-cao", `${Math.max(...cao)}px`);
  }, [ngang, rong, cot]);
  return (
    <div ref={khung} className={`dy-duong${ngang ? " is-ngang" : ""}`}>
      <ol className="dy-duong__hang" aria-label="Đường đi của chứng từ">
        {cot.map((c, i) => (
          <Fragment key={c.key}>
            {i > 0 && (
              <li className={`dy-noi${daQua(cot[i - 1]!) ? " is-xong" : ""}`} aria-hidden={c.nhanVao ? undefined : true}>
                <span className="dy-noi__vach" aria-hidden="true" />
                {c.nhanVao && <span className="dy-noi__nhan">{c.nhanVao}</span>}
                <ArrowRight className="dy-noi__ten" size={16} aria-hidden="true" />
              </li>
            )}
            <li className="dy-cot">
              {c.kieu === "o" ? (
                c.o.map((o) => <O key={o.key} o={o} />)
              ) : (
                <>
                  <div className="dy-re">
                    <span className="dy-re__ten">
                      <GitBranch size={16} aria-hidden="true" />
                      {c.tieuDe}
                    </span>
                    <span className="dy-re__so">{c.giaTri}</span>
                  </div>
                  {c.khongDi.map((n) => (
                    <div key={n.key} className="dy-bo">
                      <span className="dy-bo__vi">
                        <span className="dy-bo__vach" aria-hidden="true" />
                        {n.vi}
                      </span>
                      <div className="dy-bo__hop">{n.lamGi}</div>
                    </div>
                  ))}
                </>
              )}
            </li>
          </Fragment>
        ))}
      </ol>
    </div>
  );
}
