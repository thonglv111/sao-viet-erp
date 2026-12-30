// "Việc của tôi", theo `work/mine-table.tsx` của qt-mold: việc tôi đang cầm, mỗi dòng một nút làm.
import { useState, type ReactNode } from "react";
import { CheckCircle2 } from "lucide-react";

import { viecBangApi, type DongViecBang, type TheViec } from "../../api/phanViec";
import { EmptyState } from "../../components/EmptyState";
import {
  ChonCot, CuonLuoi, LocNhanhTrangThai, TieuDeSapXep, useCauHinhLuoi, type CotLuoi,
} from "../../components/LuoiDs";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { nhacHopThu } from "../../lib/demHopThu";
import { phatToast } from "../../lib/toastNoi";
import { useLaDienThoai } from "../../utils/dienThoai";
import { useDebounced } from "../../utils/useDebounced";
import { loiCua, useBang, useRong } from "./useBang";
import {
  coLoc, GhiTraLai, HopTraViec, KHONG_LOC, LocViec, MenuBa, mucNguon, NutLam, OHan, OHang, ONguoiGiao, ONguon, OViec,
  type MoMan,
} from "./ViecPhan";

export const HEP = "(max-width: 1023px)";

type Cot = CotLuoi & { w?: number; sap?: string };

const COT: Cot[] = [
  { key: "viec", label: "Việc", coDinh: true, sap: "work" },
  { key: "hang", label: "Hàng", w: 240, sap: "goods" },
  { key: "nguon", label: "Theo chứng từ", w: 168, sap: "source" },
  { key: "giao", label: "Người giao", w: 164 },
  { key: "han", label: "Hạn", w: 104, sap: "due" },
  { key: "lam", label: "Làm", w: 156 },
];
/** Màn hẹp (chưa tới điện thoại): hàng gộp vào ô Việc; bỏ chứng từ và người giao như bản mẫu. */
const COT_HEP = ["viec", "han", "lam"];
const RONG_VUA: Record<string, number> = { hang: 170, nguon: 148, giao: 128, han: 96, lam: 136 };

export function BangCuaToi({ token, che, dem, onChe, onViec, onMo }: {
  token: string;
  che: "open" | "done";
  dem: number | undefined;
  onChe: (c: "open" | "done") => void;
  onViec: (id: number) => void;
  onMo: MoMan;
}) {
  const [loc, setLoc] = useState(KHONG_LOC);
  const q = useDebounced(loc.q, 300);
  const [sort, setSort] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [tra, setTra] = useState<TheViec | null>(null);
  const [ban, setBan] = useState(false);
  const xong = che === "done";
  const { du, loi, dangTai, taiLai } = useBang(token, {
    view: xong ? "done" : "mine", q: q.trim(), steps: loc.khau, overdue: loc.quaHan,
    sort: sort.replace("-", ""), dir: sort.startsWith("-") ? "desc" : "asc", page, pageSize: size,
  }, setPage);
  const laDT = useLaDienThoai();
  const hep = useRong(HEP);
  const vua = useRong("(max-width: 1365px)");
  const luoi = useCauHinhLuoi("cong-viec-cua-toi");
  const cot = luoi.rongHien(luoi.xep(COT)
    .filter((c) => !luoi.an.has(c.key) && (!hep || COT_HEP.includes(c.key)))
    .map((c) => (vua && RONG_VUA[c.key] ? { ...c, w: RONG_VUA[c.key] } : c)));
  const veDau = <T,>(dat: (v: T) => void) => (v: T) => { dat(v); setPage(1); };

  async function traLai(v: TheViec, lyDo: string) {
    setBan(true);
    try {
      await viecBangApi.traLai(token, v.id, lyDo);
      phatToast("Đã trả lại việc", "ok");
      setTra(null);
    } catch (e) {
      phatToast(loiCua(e), "warn");
    } finally {
      setBan(false);
      nhacHopThu();
    }
  }

  const menu = (v: TheViec) => (
    <MenuBa ten={`${v.title} ${v.source.number}`} muc={[
      { key: "xem", chu: "Mở chi tiết", lam: () => onViec(v.id) },
      mucNguon(v, onMo),
      !xong && v.status === "assigned" && { key: "tra", chu: "Trả lại việc", lam: () => setTra(v) },
    ]} />
  );

  function o(v: TheViec, key: string, bayGio: number): ReactNode {
    switch (key) {
      case "viec":
        return (
          <OViec v={v} onMo={() => onViec(v.id)}
            phu={hep ? <><OHang v={v} /><GhiTraLai v={v} /></> : <GhiTraLai v={v} />} />
        );
      case "hang": return <OHang v={v} />;
      case "nguon": return <ONguon v={v} onMo={onMo} />;
      case "giao": return <ONguoiGiao v={v} bayGio={bayGio} />;
      case "han": return <OHan v={v} xong={xong} bayGio={bayGio} />;
      case "lam": return <NutLam v={v} xong={xong} onMo={onMo} />;
      default: return null;
    }
  }

  const the = (rows: DongViecBang[], bayGio: number) => (
    <ul className="vc-the">
      {rows.map(({ key, item: v }) => (
        <li key={key} className="vc-the__muc" onClick={() => onViec(v.id)}>
          <div className="vc-the__dau">
            <OViec v={v} onMo={() => onViec(v.id)} />
            <OHan v={v} xong={xong} bayGio={bayGio} />
            {menu(v)}
          </div>
          <OHang v={v} kemGhi />
          <ONguon v={v} onMo={onMo} />
          <NutLam v={v} xong={xong} onMo={onMo} />
        </li>
      ))}
    </ul>
  );

  return (
    <>
      <div className="vc-thanh">
        <LocNhanhTrangThai ariaLabel="Xem"
          muc={[{ key: "open", label: "Đang mở", count: dem }, { key: "done", label: "Đã xong" }]}
          dang={che} onChon={(k) => k !== che && onChe(k as "open" | "done")} />
        <LocViec giaTri={loc} loai={du?.kinds ?? []} onDoi={veDau(setLoc)} />
        {!laDT && !hep && <span className="vc-thanh__cot"><ChonCot cot={COT} {...luoi.chonCot} /></span>}
      </div>

      <div className="lds-sheet" aria-busy={dangTai || undefined}>
        {!du && loi ? (
          <EmptyState trangThai="loi" tieuDeLoi="Không tải được danh sách" loi={loi} onThuLai={taiLai} />
        ) : !du ? (
          <EmptyState trangThai="dang-tai" />
        ) : !du.rows.length ? (
          <div className="lds-trong cv-trong">
            {coLoc(loc) ? (
              <>
                Không có việc nào khớp bộ lọc.{" "}
                <button type="button" className="lds-lk" onClick={() => veDau(setLoc)(KHONG_LOC)}>Bỏ lọc</button>
              </>
            ) : xong ? "Chưa có việc nào xong." : (
              <>
                <CheckCircle2 className="cv-trong__hinh" size={32} strokeWidth={1.5} aria-hidden="true" />
                Bạn đã làm hết việc.
              </>
            )}
          </div>
        ) : laDT ? (
          the(du.rows, du.bayGio)
        ) : (
          <CuonLuoi ghim={luoi.soGhim(cot)}>
            <table className="lds-g cv-g vc-g">
              <colgroup>
                {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
                <col style={{ width: 44 }} />
              </colgroup>
              <thead>
                <tr>
                  {cot.map((c) => (
                    <th key={c.key}>
                      {c.sap
                        ? <TieuDeSapXep label={xong && c.key === "han" ? "Xong lúc" : String(c.label)} cot={c.sap}
                            sort={sort} onSort={veDau(setSort)} />
                        : c.label}
                      {luoi.keo(c.key)}
                    </th>
                  ))}
                  <th aria-label="Thao tác" />
                </tr>
              </thead>
              <tbody>
                {du.rows.map(({ key, item: v }) => (
                  <tr key={key} className="cv-dong" onClick={() => onViec(v.id)}>
                    {cot.map((c) => <td key={c.key}>{o(v, c.key, du.bayGio)}</td>)}
                    <td className="cv-menu">{menu(v)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CuonLuoi>
        )}
        {du && du.total > 0 && (
          <PhanTrangDayDu trang={page} size={size} tong={du.total} soDong={du.rows.length} onTrang={setPage}
            onSize={veDau(setSize)} loading={dangTai} donVi="việc" ariaLabel="Phân trang việc của tôi" />
        )}
      </div>

      <HopTraViec mo={tra !== null} ban={ban} onDong={() => setTra(null)} onGui={(l) => tra && void traLai(tra, l)} />
    </>
  );
}
