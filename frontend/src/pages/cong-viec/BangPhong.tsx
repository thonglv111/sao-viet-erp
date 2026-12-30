// "Việc phòng", theo `work/unit-table.tsx` của qt-mold: việc chưa ai giữ đứng trước hạn gần. Ô "Người làm" giao,
// đổi và chia từng món; chứng từ đã tách đứng một dòng, các món nằm ngay dưới.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { viecBangApi, type DongViecBang, type MonViec, type NguoiBang, type TheViec } from "../../api/phanViec";
import { EmptyState } from "../../components/EmptyState";
import {
  ChonCot, CuonLuoi, LocNhanhTrangThai, soVN, TieuDeSapXep, useCauHinhLuoi, type CotLuoi,
} from "../../components/LuoiDs";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { PopoverO } from "../../components/PopoverO";
import { AnhNguoi } from "../../components/duyet/ChuoiNguoi";
import { ChonNguoi, DanhSachNguoi, type UngVien } from "../../components/phan-viec/ChonNguoi";
import { nhacHopThu } from "../../lib/demHopThu";
import { phatToast } from "../../lib/toastNoi";
import { useLaDienThoai } from "../../utils/dienThoai";
import { useDebounced } from "../../utils/useDebounced";
import { HEP } from "./BangCuaToi";
import { loiCua, useBang, useKhiViecDoi, useRong } from "./useBang";
import { tenNguoiGon } from "./viecChu";
import {
  coLoc, GhiTraLai, HopTraViec, KHONG_LOC, LocViec, MenuBa, mucNguon, NutLam, OHan, OHang, ONguon, OViec,
  type MoMan,
} from "./ViecPhan";

type Cot = CotLuoi & { w?: number; sap?: string };

const COT: Cot[] = [
  { key: "viec", label: "Việc", coDinh: true, sap: "work" },
  { key: "hang", label: "Hàng", w: 250, sap: "goods" },
  { key: "nguon", label: "Theo chứng từ", w: 168, sap: "source" },
  { key: "han", label: "Hạn", w: 104, sap: "due" },
  { key: "nguoi", label: "Người làm", w: 232, sap: "assignee" },
];
const COT_HEP = ["viec", "han", "nguoi"];
const RONG_VUA: Record<string, number> = { hang: 170, nguon: 160, han: 108, nguoi: 208 };

export interface DonVi {
  id: number;
  title: string;
  role: "dispatch" | "pool";
  open: number;
}

export function BangPhong({ token, toiId, donVi, che, onChe, onViec, onMo }: {
  token: string;
  toiId: number | null;
  donVi: DonVi;
  che: "open" | "done";
  onChe: (c: "open" | "done") => void;
  onViec: (id: number) => void;
  onMo: MoMan;
}) {
  const [loc, setLoc] = useState(KHONG_LOC);
  const q = useDebounced(loc.q, 300);
  const [sort, setSort] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [nguoi, setNguoi] = useState<number | null>(null);
  const [moRa, setMoRa] = useState<ReadonlySet<string>>(new Set());
  const [chon, setChon] = useState<ReadonlySet<string>>(new Set());
  const [chonNhieu, setChonNhieu] = useState(false);
  const [giao, setGiao] = useState<{ neo: HTMLElement; viec: TheViec[] } | null>(null);
  const [tra, setTra] = useState<TheViec | null>(null);
  const [ban, setBan] = useState(false);
  const mo = che === "open";
  const chiaViec = donVi.role === "dispatch";
  const { du, loi, dangTai, taiLai } = useBang(token, {
    view: mo ? "unit" : "unitDone", unitId: donVi.id, q: q.trim(), steps: loc.khau, overdue: loc.quaHan,
    person: nguoi, sort: sort.replace("-", ""), dir: sort.startsWith("-") ? "desc" : "asc", page, pageSize: size,
  }, setPage);
  const laDT = useLaDienThoai();
  const hep = useRong(HEP);
  const vua = useRong("(max-width: 1279px)");
  const luoi = useCauHinhLuoi("cong-viec-phong");
  const cot = luoi.rongHien(luoi.xep(COT)
    .filter((c) => !luoi.an.has(c.key) && (!hep || COT_HEP.includes(c.key)))
    .map((c) => (vua && RONG_VUA[c.key] ? { ...c, w: RONG_VUA[c.key] } : c)));
  const veDau = <T,>(dat: (v: T) => void) => (v: T) => { dat(v); setPage(1); setChon(new Set()); };

  const ung = useMemo(() => du?.people ?? [], [du?.people]);
  const tichDuoc = chiaViec && mo;

  // Các dòng đang mở từng món: dòng có nhiều phần, hay người chia bấm "Chia từng món".
  const canMon = useMemo(
    () => (mo ? (du?.rows ?? []).filter((r) => r.pieces.length > 1 || moRa.has(r.key)) : []),
    [du?.rows, moRa, mo],
  );
  const khoaMon = canMon.map((r) => `${r.key}:${r.item.id}`).join("|");
  const [mon, setMon] = useState<ReadonlyMap<string, MonViec[]>>(new Map());
  const [nhipMon, setNhipMon] = useState(0);
  const docLaiMon = useCallback(() => setNhipMon((n) => n + 1), []);
  useKhiViecDoi(docLaiMon);
  useEffect(() => {
    let song = true;
    const ds = khoaMon ? khoaMon.split("|").map((s) => [s.slice(0, s.lastIndexOf(":")), Number(s.slice(s.lastIndexOf(":") + 1))] as const) : [];
    Promise.all(ds.map(async ([key, id]) => [key, (await viecBangApi.cacMon(token, id)).lines] as const))
      .then((ra) => song && setMon(new Map(ra)))
      .catch((e: unknown) => song && phatToast(loiCua(e), "warn"));
    return () => { song = false; };
  }, [token, khoaMon, nhipMon, du]);

  async function lam(gui: () => Promise<unknown>, bao: string) {
    setBan(true);
    try {
      await gui();
      phatToast(bao, "ok");
      setChon(new Set());
    } catch (e) {
      phatToast(loiCua(e), "warn");
    } finally {
      setBan(false);
      // Số ở tab, bảng này và bảng của người nhận đọc lại, kể cả khi người khác làm trước.
      nhacHopThu();
      docLaiMon();
    }
  }

  const giaoCho = (viec: TheViec[], n: UngVien) => {
    const con = viec.filter((v) => (v.status === "queued" || v.status === "assigned") && v.assignee?.id !== n.id);
    if (!con.length) return;
    void lam(() => viecBangApi.chiaNhieu(token, con.map((v) => v.id), n.id),
      con.length > 1 ? `Đã giao ${con.length} việc cho ${n.name}` : `Đã giao cho ${n.name}`);
  };
  const tuLam = (viec: TheViec[]) =>
    void lam(() => viecBangApi.tuLamNhieu(token, viec.map((v) => v.id)), "Bạn nhận việc này");
  const giaoMon = (m: MonViec, n: UngVien) => {
    if (m.assignee?.id === n.id) return;
    void lam(() => viecBangApi.giaoMon(token, m.pieceId, m.lineId, n.id), `Đã giao cho ${n.name}`);
  };
  // Người đang xem có trong danh sách thì chọn mình là "Tôi tự làm".
  const ungVien = useMemo(() => ung.filter((n) => n.id !== toiId), [ung, toiId]);
  const toi = ung.find((n) => n.id === toiId);
  /** "Tôi tự làm": người giữ vai thì giao cho mình; người chia ngoài vai chỉ nhận được việc đang chờ. */
  const chonMinh = (viec: TheViec[]) => {
    if (toi) return () => giaoCho(viec, toi);
    return viec.every((v) => v.status === "queued") ? () => tuLam(viec) : undefined;
  };

  const anh = (n: { id: number; name: string }) => <AnhNguoi nguoi={{ id: String(n.id), name: n.name }} />;
  const tenTinh = (n: { id: number; name: string } | null) =>
    n ? <span className="cv-gui">{anh(n)}<span>{n.name}</span></span> : <span className="vc-mu">—</span>;

  // Dòng đang chia theo món: dòng cha chỉ nói số món, món và số lượng nằm ở dòng con.
  const soMon = (r: DongViecBang) =>
    mo && (r.pieces.length > 1 || moRa.has(r.key)) ? mon.get(r.key)?.length ?? 0 : 0;
  const oHang = (r: DongViecBang, kemGhi?: boolean) =>
    soMon(r) ? (
      <span className="vc-hang">
        <span>{soMon(r)} món</span>
        {kemGhi && <GhiTraLai v={r.item} />}
      </span>
    ) : <OHang v={r.item} kemGhi={kemGhi} />;

  function oNguoi(r: DongViecBang): ReactNode {
    const v = r.item;
    if (soMon(r)) return null;
    if (chiaViec && (v.status === "queued" || v.status === "assigned")) {
      return (
        <ChonNguoi gon nguoi={du ? ungVien : null} dang={v.assignee} traId={v.note ? v.returnedBy?.id ?? null : null}
          khoa={ban} tuLam={chonMinh([v])}
          tach={mo && v.splitLines && v.summary.goodsCount > 1 ? () => setMoRa(new Set([...moRa, r.key])) : undefined}
          onChon={(n) => giaoCho([v], n)} />
      );
    }
    if (v.status === "queued") {
      return v.queue === "pool" ? (
        <button type="button" className="btn cv-duyet vc-nut" disabled={ban}
          onClick={(e) => { e.stopPropagation(); void lam(() => viecBangApi.nhan(token, v.id), "Bạn đã nhận việc"); }}>
          Nhận việc
        </button>
      ) : <span className="vc-mu">Chờ chọn người</span>;
    }
    if (v.status === "assigned" && v.assignee?.id === toiId) return <NutLam v={v} onMo={onMo} />;
    return tenTinh(v.assignee);
  }

  const menu = (r: DongViecBang) => {
    const v = r.item;
    const moViec = v.status === "queued" || v.status === "assigned";
    const dong = r.pieces.length > 1 || moRa.has(r.key);
    return (
      <MenuBa ten={`${v.title} ${v.source.number}`} muc={[
        { key: "xem", chu: "Mở chi tiết", lam: () => onViec(v.id) },
        mucNguon(v, onMo),
        chiaViec && moViec && !dong && v.splitLines && v.summary.goodsCount > 1
          && { key: "tach", chu: "Chia từng món", lam: () => setMoRa(new Set([...moRa, r.key])) },
        chiaViec && moViec && { key: "giao", chu: "Giao cho", lam: (neo) => setGiao({ neo, viec: r.pieces }) },
        chiaViec && v.status === "assigned" && v.assignee?.id !== toiId && !dong && {
          key: "thu", chu: "Nhận lại",
          lam: () => void lam(() => viecBangApi.thuLai(token, v.id), "Đã nhận lại việc"),
        },
        v.status === "assigned" && v.assignee?.id === toiId
          && { key: "tra", chu: "Trả lại việc", lam: () => setTra(v) },
      ]} />
    );
  };

  const oMon = (m: MonViec) => (
    <span className="vc-mon">
      <span className="vc-cat2">{m.name}</span>
      <span className="vc-mu vc-mon__sl">{soVN(m.left)} {m.uom ?? ""}</span>
    </span>
  );
  const nguoiMon = (m: MonViec) =>
    chiaViec ? (
      <ChonNguoi gon nguoi={ungVien} dang={m.assignee} traId={null} khoa={ban}
        tuLam={toi ? () => giaoMon(m, toi) : toiId !== null ? () => giaoMon(m, { id: toiId, name: "", open: 0 }) : undefined}
        onChon={(n) => giaoMon(m, n)} />
    ) : tenTinh(m.assignee);

  function o(r: DongViecBang, key: string, bayGio: number): ReactNode {
    const v = r.item;
    switch (key) {
      case "viec":
        return (
          <OViec v={v} onMo={() => onViec(v.id)}
            phu={hep ? <>{oHang(r)}<GhiTraLai v={v} /></> : undefined} />
        );
      case "hang": return oHang(r, true);
      case "nguon": return <ONguon v={v} onMo={onMo} />;
      case "han": return <OHan v={v} xong={!mo} bayGio={bayGio} />;
      case "nguoi": return oNguoi(r);
      default: return null;
    }
  }

  const daChon = (du?.rows ?? []).filter((r) => chon.has(r.key)).flatMap((r) => r.pieces);
  const tich = (r: DongViecBang) => (
    <input type="checkbox" aria-label={`Chọn ${r.item.title} ${r.item.source.number}`} checked={chon.has(r.key)}
      onClick={(e) => e.stopPropagation()}
      onChange={(e) => {
        const moi = new Set(chon);
        if (e.target.checked) moi.add(r.key);
        else moi.delete(r.key);
        setChon(moi);
      }} />
  );
  const coLocGi = coLoc(loc) || nguoi !== null;
  const boLoc = () => { setLoc(KHONG_LOC); setNguoi(null); setPage(1); };
  const xepNguoiLoc = [...ung].sort((a, b) => BAC[a.role] - BAC[b.role] || b.open - a.open || a.name.localeCompare(b.name, "vi"));

  return (
    <>
      <div className="vc-thanh">
        <LocNhanhTrangThai ariaLabel="Xem"
          muc={[{ key: "open", label: "Đang mở", count: donVi.open }, { key: "done", label: "Đã xong" }]}
          dang={che} onChon={(k) => k !== che && onChe(k as "open" | "done")} />
        <LocViec giaTri={loc} loai={du?.kinds ?? []} onDoi={veDau(setLoc)} />
        {tichDuoc && laDT && (
          <button type="button" className="btn btn--secondary vc-nhieu" aria-pressed={chonNhieu}
            onClick={() => { setChonNhieu(!chonNhieu); setChon(new Set()); }}>
            {chonNhieu ? "Thôi chọn" : "Chọn nhiều"}
          </button>
        )}
        {tichDuoc && !laDT && (
          <span className="vc-nguoi">
            {xepNguoiLoc.map((n) => (
              <button key={n.id} type="button" className="vc-nguoi__muc" aria-pressed={nguoi === n.id} title={n.name}
                onClick={() => veDau(setNguoi)(nguoi === n.id ? null : n.id)}>
                {anh(n)}
                <span>{tenNguoiGon(n.name)}</span>
                <span className="vc-mu">{n.open ? `${n.open} việc` : "rảnh"}</span>
              </button>
            ))}
          </span>
        )}
        {!laDT && !hep && <span className="vc-thanh__cot"><ChonCot cot={COT} {...luoi.chonCot} /></span>}
      </div>

      {daChon.length > 0 && (
        <div className="cv-lo vc-lo">
          <span>Đã chọn {daChon.length}</span>
          <button type="button" className="btn btn--accent" disabled={ban}
            onClick={(e) => setGiao({ neo: e.currentTarget, viec: daChon })}>Giao cho</button>
          <button type="button" className="btn btn--secondary" onClick={() => setChon(new Set())}>Bỏ chọn</button>
        </div>
      )}

      <div className="lds-sheet" aria-busy={dangTai || undefined}>
        {!du && loi ? (
          <EmptyState trangThai="loi" tieuDeLoi="Không tải được danh sách" loi={loi} onThuLai={taiLai} />
        ) : !du ? (
          <EmptyState trangThai="dang-tai" />
        ) : !du.rows.length ? (
          <div className="lds-trong cv-trong">
            {coLocGi ? (
              <>
                Không có việc nào khớp bộ lọc.{" "}
                <button type="button" className="lds-lk" onClick={boLoc}>Bỏ lọc</button>
              </>
            ) : mo ? "Không còn việc nào." : "Chưa có việc nào xong."}
          </div>
        ) : laDT ? (
          <ul className="vc-the">
            {du.rows.map((r) => {
              const v = r.item;
              const cac = mon.get(r.key);
              const tung = mo && (r.pieces.length > 1 || moRa.has(r.key));
              return (
                <li key={r.key} className="vc-the__muc" onClick={() => onViec(v.id)}>
                  <div className="vc-the__dau">
                    {chonNhieu && <label className="vc-the__tich" onClick={(e) => e.stopPropagation()}>{tich(r)}</label>}
                    <OViec v={v} />
                    {mo && <OHan v={v} bayGio={du.bayGio} />}
                    {menu(r)}
                  </div>
                  {oHang(r, true)}
                  <ONguon v={v} onMo={onMo} />
                  {!soMon(r) && <div onClick={(e) => e.stopPropagation()}>{oNguoi(r)}</div>}
                  {tung && cac?.map((m) => (
                    <div key={m.lineId} className="vc-the__mon" onClick={(e) => e.stopPropagation()}>
                      {oMon(m)}
                      {nguoiMon(m)}
                    </div>
                  ))}
                </li>
              );
            })}
          </ul>
        ) : (
          <CuonLuoi ghim={luoi.soGhim(cot)}>
            <table className="lds-g cv-g vc-g">
              <colgroup>
                {tichDuoc && <col style={{ width: 40 }} />}
                {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
                <col style={{ width: 44 }} />
              </colgroup>
              <thead>
                <tr>
                  {tichDuoc && (
                    <th className="cv-tick">
                      <input type="checkbox" aria-label="Chọn cả trang"
                        checked={du.rows.every((r) => chon.has(r.key))}
                        onChange={(e) => setChon(new Set(e.target.checked ? du.rows.map((r) => r.key) : []))} />
                    </th>
                  )}
                  {cot.map((c) => (
                    <th key={c.key}>
                      {c.sap
                        ? <TieuDeSapXep label={!mo && c.key === "han" ? "Xong lúc" : String(c.label)} cot={c.sap}
                            sort={sort} onSort={veDau(setSort)} />
                        : c.label}
                      {luoi.keo(c.key)}
                    </th>
                  ))}
                  <th aria-label="Thao tác" />
                </tr>
              </thead>
              <tbody>
                {du.rows.flatMap((r) => {
                  const cac = mo && (r.pieces.length > 1 || moRa.has(r.key)) ? mon.get(r.key) ?? [] : [];
                  return [
                    <tr key={r.key} className="cv-dong" onClick={() => onViec(r.item.id)}>
                      {tichDuoc && <td className="cv-tick" onClick={(e) => e.stopPropagation()}>{tich(r)}</td>}
                      {cot.map((c) => <td key={c.key}>{o(r, c.key, du.bayGio)}</td>)}
                      <td className="cv-menu">{menu(r)}</td>
                    </tr>,
                    ...cac.map((m) => (
                      <tr key={`${r.key}:${m.lineId}`} className="vc-dong-mon">
                        {tichDuoc && <td />}
                        {cot.map((c) => (
                          <td key={c.key}>
                            {c.key === "viec" ? (hep ? oMon(m) : <span className="vc-nhanh" aria-hidden="true">└</span>)
                              : c.key === "hang" ? oMon(m)
                                : c.key === "nguoi" ? nguoiMon(m) : null}
                          </td>
                        ))}
                        <td />
                      </tr>
                    )),
                  ];
                })}
              </tbody>
            </table>
          </CuonLuoi>
        )}
        {du && du.total > 0 && (
          <PhanTrangDayDu trang={page} size={size} tong={du.total} soDong={du.rows.length} onTrang={setPage}
            onSize={veDau(setSize)} loading={dangTai} donVi="việc" ariaLabel="Phân trang việc phòng" />
        )}
      </div>

      {giao && (
        <PopoverO anchor={giao.neo} label={`Giao ${giao.viec.length} việc cho ai?`} width={320} onDong={() => setGiao(null)}>
          <span className="vc-hop-ten">Giao {giao.viec.length} việc cho ai?</span>
          <DanhSachNguoi nguoi={ungVien} dang={null} traId={null}
            tuLam={chonMinh(giao.viec) && (() => { setGiao(null); chonMinh(giao.viec)!(); })}
            onChon={(n) => { setGiao(null); giaoCho(giao.viec, n); }} />
        </PopoverO>
      )}
      <HopTraViec mo={tra !== null} ban={ban} onDong={() => setTra(null)}
        onGui={(l) => {
          const v = tra!;
          setTra(null);
          void lam(() => viecBangApi.traLai(token, v.id, l), "Đã trả lại việc");
        }} />
    </>
  );
}

const BAC: Record<NguoiBang["role"], number> = { head: 0, dispatcher: 1, member: 2 };
