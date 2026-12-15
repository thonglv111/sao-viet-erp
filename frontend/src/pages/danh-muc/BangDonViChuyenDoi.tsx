// Bảng "Đơn vị chuyển đổi" của danh mục Vật tư khác và Giấy (spec 2026-12-15-quy-doi-don-vi-kieu-misa §7).
//
// Một lưới gõ như MISA: mỗi dòng là một đơn vị ngoài ĐVT chính kèm "bằng bao nhiêu ĐVT chính"; luôn có
// một dòng trống cuối, gõ vào ô Đơn vị là thành dòng và dòng trống mới hiện ra. Tỷ lệ khai MỘT lần ở
// đây, đơn mua và phiếu kho tự lấy. Đơn vị cùng nhóm quy đổi với ĐVT chính (tấn với kg) đã có cặp chung
// ở danh mục Đơn vị nên không khai ở đây; máy chủ vẫn là cửa chặn thật (`_kiem_don_vi_them`).
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Lock, Trash2 } from "lucide-react";

import { useAuth } from "../../auth/useAuth";
import { crud, type Row } from "../../api/rebuildCatalog";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { tenDonVi } from "../tenDonVi";
import { chuan, doThi, nhomCua } from "./ODonViNhieu";
import "./bang-don-vi-chuyen-doi.css";

const apiCap = crud("/api/don-vi/quy-doi");

/** Chữ gõ ở ô tỷ lệ → số dương, hiểu số kiểu Việt: "12,5" là 12,5; "1.000" là một nghìn. Không phải số dương: null. */
export function docTyLe(chu: string): number | null {
  let s = String(chu ?? "").trim().replace(/\s/g, "");
  if (!s) return null;
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
  if (!/^\d+(\.\d+)?$/.test(s)) return null;
  const v = Number(s);
  return Number.isFinite(v) && v > 0 ? v : null;
}

/** Số → chữ kiểu Việt cho ô tỷ lệ và dòng mô tả: 12,5 và 1.000. */
export function soViet(n: number): string {
  return new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 4 }).format(n);
}

type Props = {
  /** Mã các đơn vị chuyển đổi, theo thứ tự khai. */
  donVi: string[];
  /** Tỷ lệ theo mã đơn vị: `{thung: 50}`. Đơn vị không có khoá là dòng chưa có tỷ lệ. */
  tyLe: Record<string, number>;
  /** ĐVT chính của mặt hàng: tỷ lệ tính bằng đơn vị này. */
  chinh: { ma: string; ten: string };
  /** Danh mục Đơn vị (ô gợi ý). Mục ngừng dùng không được gợi ý. */
  danhMucDonVi: Row[];
  /** Chỉ đọc: không dòng trống, không ô gõ, không xoá. */
  chiDoc?: boolean;
  /** Mã đơn vị máy giữ (giấy: tờ): hiện khoá, không xoá, tỷ lệ "theo khổ". */
  khoa?: string[];
  /** Mô tả cho dòng khoá, mặc định "tính theo khổ của từng dòng". */
  moTaKhoa?: string;
  /** Cặp quy đổi chung đã nạp sẵn; không truyền thì tự nạp từ máy chủ. */
  cap?: Row[];
  onChange: (donVi: string[], tyLe: Record<string, number>) => void;
};

export function BangDonViChuyenDoi({ donVi, tyLe, chinh, danhMucDonVi, chiDoc, khoa, moTaKhoa, cap, onChange }: Props) {
  const { token } = useAuth();
  const [caps, setCaps] = useState<Row[] | null>(() => cap ?? (token ? apiCap.daNho(token) ?? null : null));
  useEffect(() => {
    if (cap) { setCaps(cap); return; }
    if (!token) return;
    let song = true;
    const { nho, moi } = apiCap.thamChieu(token);
    if (nho) setCaps(nho);
    moi.then((r) => { if (song) setCaps(r); }).catch(() => { if (song) setCaps((c) => c ?? []); });
    return () => { song = false; };
  }, [token, cap]);

  const g = useMemo(() => doThi(caps ?? []), [caps]);
  const ds = useMemo(() => (Array.isArray(donVi) ? donVi.map(chuan).filter(Boolean) : []), [donVi]);
  const maChinh = chuan(chinh.ma);
  const khoaSet = useMemo(() => new Set((khoa ?? []).map(chuan)), [khoa]);
  const tenCua = useMemo(() => {
    const m = new Map(danhMucDonVi.map((d) => [chuan(d.ma), String(d.ten || d.ma)]));
    return (ma: string) => m.get(chuan(ma)) ?? tenDonVi(ma) ?? ma;
  }, [danhMucDonVi]);

  // Chữ đang gõ dở ở ô tỷ lệ của từng dòng ("12," chưa thành số), và ở ô Đơn vị của dòng trống.
  const [chuTyLe, setChuTyLe] = useState<Record<string, string>>({});
  const [chuSua, setChuSua] = useState<Record<string, string>>({});
  const [go, setGo] = useState("");
  const [viTri, setViTri] = useState(0);
  const [mo, setMo] = useState(false);

  const oTyLe = useRef(new Map<string, HTMLInputElement | null>());
  const oTrong = useRef<HTMLInputElement | null>(null);
  const [canFocus, setCanFocus] = useState<string | null>(null);
  useEffect(() => {
    if (!canFocus) return;
    const o = oTyLe.current.get(canFocus);
    if (o) { o.focus(); setCanFocus(null); }
  }, [canFocus, ds]);

  /** Gợi ý: đơn vị còn dùng, khác nhóm với ĐVT chính và với mọi dòng đã khai, khớp chữ gõ. */
  const goiY = useMemo(() => {
    const an = new Set<string>();
    for (const u of [maChinh, ...ds]) if (u) for (const x of nhomCua(u, g)) an.add(x);
    const q = chuan(go);
    return danhMucDonVi.filter((d) => {
      if (d.active === false) return false;
      const ma = chuan(d.ma);
      if (an.has(ma)) return false;
      return !q || ma.includes(q) || String(d.ten ?? "").toLowerCase().includes(q);
    });
  }, [danhMucDonVi, maChinh, ds, g, go]);

  const phat = (moiDs: string[], moiTyLe: Record<string, number>) => {
    const sach: Record<string, number> = {};
    for (const m of moiDs) if (moiTyLe[m] > 0) sach[m] = moiTyLe[m];
    onChange(moiDs, sach);
  };
  const bo = (ma: string) => {
    const { [ma]: _bo, ...con } = tyLe;
    void _bo;
    phat(ds.filter((x) => x !== ma), con);
  };
  const them = (ma: string) => {
    phat([...ds, ma], tyLe);
    setGo("");
    setMo(false);
    setViTri(0);
    setCanFocus(ma);
  };

  const phimOTrong = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setMo(true); setViTri((v) => Math.min(v + 1, goiY.length - 1)); return; }
    if (e.key === "ArrowUp") { e.preventDefault(); setViTri((v) => Math.max(v - 1, 0)); return; }
    if (e.key === "Escape") { setMo(false); return; }
    if ((e.key === "Enter" || (e.key === "Tab" && !e.shiftKey)) && go.trim()) {
      const chon = goiY[Math.min(viTri, goiY.length - 1)];
      e.preventDefault();
      if (chon) them(chuan(chon.ma));
    } else if (e.key === "Enter") {
      e.preventDefault();      // dòng trống mà Enter thì không gửi cả form của ngăn
    }
  };

  const phimTyLe = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    oTrong.current?.focus();
  };

  const nhanTyLe = `Bằng bao nhiêu ${chinh.ten || chinh.ma}`;
  const moTa = (ma: string) => {
    if (khoaSet.has(ma)) return moTaKhoa ?? "tính theo khổ của từng dòng";
    const v = tyLe[ma];
    return v > 0 ? `1 ${tenCua(ma)} = ${soViet(v)} ${chinh.ten || chinh.ma}` : "Chưa có tỷ lệ, đơn mua gõ trên dòng";
  };

  return (
    <div className="bdv">
      <p className="bdv__mota">
        Khai khi mua, nhập hoặc xuất {chinh.ten || chinh.ma} theo đơn vị khác. Đơn mua và phiếu kho tự lấy tỷ lệ ở đây.
      </p>
      <table className="bdv__luoi">
        <colgroup>
          <col className="bdv__c1" /><col className="bdv__c2" /><col />{!chiDoc && <col className="bdv__c4" />}
        </colgroup>
        <thead>
          <tr>
            <th>Đơn vị</th><th className="bdv__n">{nhanTyLe}</th><th>Mô tả</th>{!chiDoc && <th aria-label="Xoá dòng" />}
          </tr>
        </thead>
        <tbody>
          {ds.map((ma) => {
            const khoaDong = khoaSet.has(ma) || !!chiDoc;
            const chuHienThi = chuTyLe[ma] ?? (tyLe[ma] > 0 ? soViet(tyLe[ma]) : "");
            return (
              <tr key={ma}>
                <td>
                  {khoaSet.has(ma) ? (
                    <div className="bdv__chu"><Lock size={12} aria-hidden="true" />{tenCua(ma)}</div>
                  ) : chiDoc ? (
                    <div className="bdv__chu">{tenCua(ma)}</div>
                  ) : (
                    <input className="bdv__o" aria-label={`Đơn vị ${tenCua(ma)}`}
                      value={chuSua[ma] ?? tenCua(ma)}
                      onChange={(e) => {
                        // Xoá hết chữ là bỏ dòng; gõ chữ khác thì chỉ là nháp, rời ô thì trả lại tên đơn vị.
                        if (!e.target.value.trim()) { bo(ma); return; }
                        setChuSua((c) => ({ ...c, [ma]: e.target.value }));
                      }}
                      onBlur={() => setChuSua((c) => { const { [ma]: _x, ...con } = c; void _x; return con; })}
                      onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); oTyLe.current.get(ma)?.focus(); } }} />
                  )}
                </td>
                <td>
                  {khoaSet.has(ma) ? (
                    <div className="bdv__chu bdv__chu--so">theo khổ</div>
                  ) : chiDoc ? (
                    <div className="bdv__chu bdv__chu--so">{chuHienThi}</div>
                  ) : (
                    <OGoDinhDang
                      ref={(el) => { oTyLe.current.set(ma, el); }}
                      className={`bdv__o bdv__o--so${tyLe[ma] > 0 ? "" : " bdv__o--thieu"}`}
                      inputMode="decimal" aria-label={`${nhanTyLe} của ${tenCua(ma)}`}
                      value={chuHienThi}
                      onKeyDown={phimTyLe}
                      onBlur={() => setChuTyLe((c) => { const { [ma]: _x, ...con } = c; void _x; return con; })}
                      onChange={(e) => {
                        const chu = e.target.value;
                        setChuTyLe((c) => ({ ...c, [ma]: chu }));
                        const v = docTyLe(chu);
                        const { [ma]: _cu, ...con } = tyLe;
                        void _cu;
                        phat(ds, v ? { ...con, [ma]: v } : con);
                      }} />
                  )}
                </td>
                <td><div className="bdv__chu">{moTa(ma)}</div></td>
                {!chiDoc && (
                  <td>
                    {khoaDong ? null : (
                      <button type="button" className="bdv__xoa" tabIndex={-1}
                        title={`Bỏ đơn vị ${tenCua(ma)}`} aria-label={`Bỏ đơn vị ${tenCua(ma)}`}
                        onClick={() => bo(ma)}>
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </td>
                )}
              </tr>
            );
          })}
          {!chiDoc && (
            <tr>
              <td>
                <input ref={oTrong} className="bdv__o" placeholder="Gõ đơn vị" aria-label="Đơn vị mới"
                  role="combobox" aria-expanded={mo && go.trim() !== ""} aria-autocomplete="list"
                  disabled={!maChinh}
                  value={go}
                  onChange={(e) => { setGo(e.target.value); setMo(true); setViTri(0); }}
                  onFocus={() => setMo(true)}
                  onBlur={() => setTimeout(() => setMo(false), 120)}
                  onKeyDown={phimOTrong} />
                {mo && go.trim() !== "" && (
                  <ul className="bdv__ds" role="listbox">
                    {goiY.length === 0 ? (
                      <li className="bdv__khong">Không có đơn vị nào khác nhóm khớp chữ này</li>
                    ) : goiY.map((d, i) => (
                      <li key={d.id} role="option" aria-selected={i === viTri}
                        className={i === viTri ? "is-on" : ""}
                        onMouseDown={(e) => { e.preventDefault(); them(chuan(d.ma)); }}>
                        {String(d.ten || d.ma)}
                        <small>trong danh mục Đơn vị</small>
                      </li>
                    ))}
                  </ul>
                )}
              </td>
              <td><div className="bdv__chu bdv__chu--goi bdv__chu--so" /></td>
              <td><div className="bdv__chu bdv__chu--goi">Gõ tỷ lệ, mô tả tự hiện</div></td>
              <td />
            </tr>
          )}
        </tbody>
      </table>
      {!chiDoc && (
        <p className="bdv__phim">
          <span><kbd>Enter</kbd><kbd>Tab</kbd>chọn đơn vị và sang ô kế</span>
          <span><kbd>Enter</kbd>ở ô tỷ lệ xuống dòng trống</span>
          <span><kbd>Shift</kbd><kbd>Tab</kbd>lùi một ô</span>
        </p>
      )}
    </div>
  );
}
