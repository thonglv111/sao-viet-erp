// Màn THUÊ GIA CÔNG (spec docs/superpowers/specs/2026-12-24-thue-gia-cong-gon-design.md): MỘT danh sách,
// mỗi việc thuê ngoài một dòng, mỗi dòng đúng một nút cho việc kế tiếp (đặt nhà, mang đi, nhận về, lập
// phiếu chi). Tick nhiều dòng để làm một lượt, bấm dòng xem các lần đã ghi. Tìm, lọc, đếm, cắt trang ở
// MÁY CHỦ.
import { useEffect, useMemo, useState } from "react";
import { ApiError } from "../../api/client";
import {
  tgcApi, type TgcChoTraTien, type TgcKetQua, type TgcLoc, type TgcNut, type TgcViec, type TgcViecChiTiet, type TgcViecListOut,
} from "../../api/thueGiaCong";
import { useAuth } from "../../auth/useAuth";
import { useCan } from "../../auth/permissions";
import type { NavigateFn } from "../../components/AppShell";
import { Button } from "../../components/Button";
import { EmptyRow } from "../../components/EmptyState";
import {
  ChipTT, ChonCot, CuonLuoi, LocNhanhTrangThai, OTim, rongLuoi, useCauHinhLuoi, type CotLuoi,
} from "../../components/LuoiDs";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { phatToast } from "../../lib/toastNoi";
import { useDebounced } from "../../utils/useDebounced";
import { LapPhieuChiGiaCongModal } from "../ke-toan/phieu-chi/modals/LapPhieuChiGiaCongModal";
import { ngayDayDu } from "../loc-san-xuat/ngay";
import { nhanChang } from "../lsxBuoc";
import { useNapTenDonVi } from "../tenDonVi";
import { ThanhLoc } from "../thanh-loc/ThanhLoc";
import { khoangKy, kyLenUrl, kyTuUrl, type KyDS } from "../thanh-loc/ky-danh-sach";
import { useLocMan } from "../thanh-loc/useLocMan";
import { DatNhaHop, SuaViecHop } from "./DatNhaHop";
import { HuyLanHop } from "./HuyLanHop";
import { MangDiHop } from "./MangDiHop";
import { NhanVeHop } from "./NhanVeHop";
import { ViecNgan } from "./ViecNgan";
import { MAU_TINH_TRANG, mocDaVe, NHAN_NUT, NHAN_TINH_TRANG, nutCuaDong, so, thaoTacChung, type QuyenTgc } from "./tgc";
import "../rebuild-catalog.css";
import "../kcs/kcs-b.css";
import "../ke-toan/ke-toan.css";
import "./thue-gia-cong.css";

const NHANH: TgcLoc[] = ["song", "dat", "di", "ngoai", "tra", "xong"];
const TRONG: Record<TgcLoc, string> = {
  song: "Không còn việc thuê gia công nào đang làm. Việc tự vào đây khi lệnh có bước Thuê ngoài được phát hành, hoặc khi lệnh đặt trọn gói.",
  dat: "Không có việc nào chưa đặt nhà.",
  di: "Không có việc nào chờ mang đi.",
  ngoai: "Không có hàng nào đang ở ngoài.",
  tra: "Không có việc nào chờ trả tiền.",
  xong: "Chưa có việc nào xong.",
};

interface CotViec extends CotLuoi { w?: number; n?: boolean }
// Tổng bề rộng các cột mặc định vừa khung ở màn 1440 (thanh bên mở): không phải cuộn ngang mới thấy nút.
const COT: CotViec[] = [
  { key: "chon", label: "Chọn", coDinh: true, w: 38 },
  { key: "lenh", label: "Lệnh", coDinh: true, w: 112 },
  { key: "khach", label: "Khách hàng", w: 170 },
  { key: "don", label: "Đơn hàng", w: 110 },
  { key: "mat_hang", label: "Mặt hàng", w: 150 },
  { key: "han", label: "Hạn giao", w: 124 },
  { key: "viec", label: "Việc", w: 140 },
  { key: "sl", label: "Số lượng", n: true, w: 136 },
  { key: "nha", label: "Nhà gia công", w: 130 },
  { key: "hen", label: "Hẹn về", w: 104 },
  { key: "ve", label: "Đã về", n: true, w: 102 },
  { key: "tt", label: "Tình trạng", w: 122 },
  { key: "nut", label: "Việc cần làm", coDinh: true, w: 120 },
];

type LocMan = { tt: TgcLoc; ky: KyDS };
const LOC_TRONG: LocMan = { tt: "song", ky: { loai: "tat_ca", moc: "xong" } };
const docLoc = (p: URLSearchParams): LocMan => {
  const t = p.get("tt") as TgcLoc | null;
  return { tt: t && NHANH.includes(t) ? t : "song", ky: kyTuUrl(p, ["xong"], "xong") };
};
const ghiLoc = (l: LocMan) => ({ tt: l.tt === "song" ? undefined : l.tt, ...(l.tt === "xong" ? kyLenUrl(l.ky, "xong") : {}) });

/** Ô có nhiều lệnh (bài ghép): lệnh đầu, còn lại đếm; rê chuột xem đủ. */
function NhieuLenh({ ds }: { ds: string[] }) {
  const khac = [...new Set(ds.filter(Boolean))];
  return (
    <td title={khac.join("\n")}>
      {khac[0]}
      {khac.length > 1 && <span className="lds-tag">+{khac.length - 1}</span>}
    </td>
  );
}

function OViec({ cot, v, quyen, chon, onTick, onNut }: {
  cot: string; v: TgcViec; quyen: QuyenTgc; chon: boolean; onTick: () => void; onNut: (nut: TgcNut) => void;
}) {
  const dv = nhanChang(v.don_vi);
  switch (cot) {
    case "chon":
      return (
        <td className="kt-gop-tick" onClick={(e) => e.stopPropagation()}>
          {v.tinh_trang !== "xong" && (
            <input type="checkbox" className="lds-cb" checked={chon} onChange={onTick}
              aria-label={`Chọn ${v.ten_viec} ${v.bai_ghep_ma ?? v.lenh[0]?.lsx_ma ?? ""}`} />
          )}
        </td>
      );
    case "lenh":
      return v.bai_ghep_ma
        ? <td title={v.lenh.map((l) => l.lsx_ma).join("\n")}>{v.bai_ghep_ma}</td>
        : <td>{v.lenh[0]?.lsx_ma}</td>;
    case "khach":
      return <NhieuLenh ds={v.lenh.map((l) => l.khach_hang)} />;
    case "don":
      return <NhieuLenh ds={v.lenh.map((l) => l.don_hang_ma)} />;
    case "mat_hang":
      return <NhieuLenh ds={v.lenh.map((l) => l.mat_hang)} />;
    case "han":
      return <NhieuLenh ds={v.lenh.map((l) => (l.han_giao ? ngayDayDu(l.han_giao) : ""))} />;
    case "viec":
      return <td title={v.ten_viec}>{v.ten_viec}</td>;
    case "sl":
      return <td className="n">{v.so_luong != null && <>{so(v.so_luong)}<span className="lds-u">{dv}</span></>}</td>;
    case "nha":
      return <td title={v.nha_ten ?? undefined}>{v.nha_ten}</td>;
    case "hen":
      return <td className={v.qua_hen ? "lds-do" : undefined}>{v.ngay_hen_ve && ngayDayDu(v.ngay_hen_ve)}</td>;
    case "ve":
      return (
        <td className="n" title={v.hong > 0 ? `Hỏng ${so(v.hong)} ${dv}` : undefined}>
          {(v.co_nhan || v.tinh_trang === "ngoai") && `${so(v.dat)} / ${so(mocDaVe(v))}`}
        </td>
      );
    case "tt":
      return <td><ChipTT mau={MAU_TINH_TRANG[v.tinh_trang]}>{v.nhan}</ChipTT></td>;
    case "nut": {
      const n = nutCuaDong(v, quyen);
      return (
        <td className="lds-nut" onClick={(e) => { if (n && "nut" in n) e.stopPropagation(); }}>
          {n && ("nut" in n
            ? <button type="button" className="btn btn--ghost" onClick={() => onNut(n.nut)}>{NHAN_NUT[n.nut]}</button>
            : <span className="tgc-cho">{n.cho}</span>)}
        </td>
      );
    }
    default:
      return <td />;
  }
}

type HopMo =
  | { loai: "dat" | "di" | "nhan" | "ket_thuc"; viecs: TgcViec[] }
  | { loai: "tra"; rows: TgcChoTraTien[] }
  | { loai: "sua"; viec: TgcViec }
  | { loai: "huy"; viec: TgcViecChiTiet };

export function ThueGiaCongPage({ navigate, eventTick, openViecId, openSeq }: {
  navigate?: NavigateFn;
  eventTick?: number;
  /** Mở thẳng ngăn của một việc (từ màn lệnh). `openSeq` đổi mỗi lần bấm. */
  openViecId?: number | null;
  openSeq?: number | null;
}) {
  const { token } = useAuth();
  const can = useCan();
  useNapTenDonVi();
  const quyen: QuyenTgc = {
    dat: can("thue_gia_cong", "create"),
    di: can("thue_gia_cong", "create"),
    nhan: can("thue_gia_cong", "handover"),
    ket_thuc: can("thue_gia_cong", "handover"),
    tra: can("phieu_chi", "create"),
    sua: can("thue_gia_cong", "update"),
    huy: can("thue_gia_cong", "cancel"),
  };
  const lamDuoc = quyen.dat || quyen.nhan || quyen.tra;

  const [loc, setLoc] = useLocMan("thue-gia-cong", LOC_TRONG, docLoc, ghiLoc);
  const luoi = useCauHinhLuoi("tgc-viec", ["khach", "don", "han"]);
  // Việc Xong không tick, không còn nút: chip Xong bỏ hẳn hai cột đó.
  const goc = COT.filter((c) => (c.key !== "chon" && c.key !== "nut") || (loc.tt !== "xong" && (c.key === "nut" || lamDuoc)));
  const cotHien = luoi.rongHien(luoi.xep(goc).filter((c) => !luoi.an.has(c.key)));
  const [tim, setTim] = useState("");
  const timCham = useDebounced(tim.trim());
  const [trang, setTrang] = useState(1);
  const [coTrang, setCoTrang] = useState(25);
  const [data, setData] = useState<TgcViecListOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  // Việc đã tick — giữ cả bản ghi để đổi trang không mất lựa chọn.
  const [chon, setChon] = useState<Map<number, TgcViec>>(new Map());
  const [viecMo, setViecMo] = useState<number | null>(openViecId ?? null);
  const [hop, setHop] = useState<HopMo | null>(null);

  const khoang = useMemo(() => (loc.tt === "xong" ? khoangKy(loc.ky) : null), [loc]);

  useEffect(() => { if (openViecId != null) setViecMo(openViecId); }, [openViecId, openSeq]);
  useEffect(() => { setTrang(1); }, [timCham, loc]);
  useEffect(() => {
    if (!token) return;
    let song = true;
    setLoading(true);
    tgcApi.dsViec(token, {
      tinh_trang: loc.tt, q: timCham || undefined, tu_ngay: khoang?.tu, den_ngay: khoang?.den, page: trang, size: coTrang,
    })
      .then((r) => {
        if (!song) return;
        setData(r);
        setLoi(null);
        // Việc đang tick mà vừa đổi (người khác làm): thay bằng bản mới để tình trạng và nút đúng.
        setChon((cu) => {
          if (cu.size === 0) return cu;
          const m = new Map(cu);
          for (const v of r.items) if (m.has(v.viec_id)) { if (v.tinh_trang === "xong") m.delete(v.viec_id); else m.set(v.viec_id, v); }
          return m;
        });
      })
      .catch((e) => { if (song) setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách."); })
      .finally(() => { if (song) setLoading(false); });
    return () => { song = false; };
  }, [token, trang, coTrang, timCham, loc, khoang, tick, eventTick]);

  const doiLoc = (l: LocMan) => { setChon(new Map()); setLoc(l); };
  const tickViec = (v: TgcViec) =>
    setChon((cu) => {
      const m = new Map(cu);
      if (!m.delete(v.viec_id)) m.set(v.viec_id, v);
      return m;
    });

  function xong(cau: string, canhBao: string[] = []) {
    setHop(null);
    setChon(new Map());
    setTick((k) => k + 1);
    phatToast(cau, "ok");
    canhBao.forEach((c) => phatToast(c, "warn"));
  }
  const xongViec = (cau: (n: string) => string) => (kq: TgcKetQua) =>
    xong(cau(kq.viec_ids.length > 1 ? `${kq.viec_ids.length} việc` : "1 việc"), kq.canh_bao);

  async function thaoTac(nut: TgcNut, viecs: TgcViec[]) {
    if (nut !== "tra") { setHop({ loai: nut, viecs }); return; }
    if (!token) return;
    try {
      const can = new Set(viecs.flatMap((v) => v.phieu_nhan_cho_tra));
      const rows = (await tgcApi.choTraTien(token)).filter((r) => can.has(r.phieu_nhan_id));
      if (rows.length === 0) { phatToast("Việc này vừa được trả tiền.", "info"); setTick((k) => k + 1); return; }
      setHop({ loai: "tra", rows });
    } catch (e) {
      phatToast(e instanceof ApiError ? e.message : String(e), "warn");
    }
  }

  const daChon = [...chon.values()];
  const chung = daChon.length > 0 ? thaoTacChung(daChon, quyen) : null;
  const facets = data?.facets ?? {};
  const ds = data?.items ?? [];
  const viTri = viecMo != null ? ds.findIndex((v) => v.viec_id === viecMo) : -1;
  const moLenh = navigate && can("san_xuat", "read")
    ? (lsxId: number) => navigate("ke-hoach-sx", { openLsxId: lsxId }) : undefined;

  return (
    <main className="rc kcs-page lds tgc-man">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Thuê gia công</h1>
      </header>

      <section className="lds-loc">
        <LocNhanhTrangThai
          muc={NHANH.map((k) => ({
            key: k,
            label: k === "song" ? "Đang làm" : NHAN_TINH_TRANG[k],
            mau: k === "song" ? undefined : MAU_TINH_TRANG[k],
            count: facets[k],
          }))}
          dang={loc.tt}
          onChon={(k) => doiLoc({ ...loc, tt: k as TgcLoc })}
          ariaLabel="Lọc theo tình trạng"
        />
        {/* Đang tick: hàng công cụ nhường chỗ cho nút làm một lượt, cùng chiều cao nên lưới không bị đẩy. */}
        {chung ? (
          <div className="lds-loc__thanh lds-loc__chon" role="region" aria-label="Việc đã chọn">
            <span>{`Đã chọn ${daChon.length} việc`}</span>
            {"nut" in chung
              ? <Button variant="accent" onClick={() => void thaoTac(chung.nut, daChon)}>{NHAN_NUT[chung.nut]}</Button>
              : <span className="tgc-mu">{chung.loi}</span>}
            <button type="button" className="lds-btn" onClick={() => setChon(new Map())}>Bỏ chọn</button>
          </div>
        ) : (
          <div className="lds-loc__thanh tl-thanh" role="search">
            <OTim value={tim} onChange={setTim} placeholder="Tìm lệnh, khách, mặt hàng, nhà gia công" ariaLabel="Tìm việc thuê gia công" />
            {loc.tt === "xong" && (
              <ThanhLoc ky={loc.ky} moc={[["xong", "Ngày xong"]]} onKy={(ky) => doiLoc({ ...loc, ky })}
                dieuKien={[]} loc={null} onLoc={() => {}} />
            )}
            <span className="kcsb-gian" />
            <ChonCot cot={goc} {...luoi.chonCot} />
          </div>
        )}
      </section>

      <div className="lds-sheet">
        <CuonLuoi ghim={luoi.soGhim(cotHien)}>
          <table className="lds-g" style={{ minWidth: rongLuoi(cotHien) }}>
            <colgroup>
              {cotHien.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
            </colgroup>
            <thead>
              <tr>
                {cotHien.map((c) => (
                  <th key={c.key} className={c.n ? "n" : c.key === "nut" ? "tgc-cot-nut" : undefined}
                    aria-label={c.key === "chon" || c.key === "nut" ? c.label : undefined}>
                    {c.key === "chon" || c.key === "nut" ? null : c.label}
                    {luoi.keo(c.key)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loi ? (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    <span className="lds-do">{loi}</span>{" "}
                    <button type="button" className="lds-lk" onClick={() => setTick((k) => k + 1)}>Thử lại</button>
                  </td>
                </tr>
              ) : data == null ? (
                <EmptyRow colSpan={cotHien.length} trangThai="dang-tai" />
              ) : ds.length === 0 ? (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    {timCham || khoang ? "Không có việc nào khớp điều kiện đang lọc." : TRONG[loc.tt]}
                  </td>
                </tr>
              ) : ds.map((v) => (
                <tr key={v.viec_id} tabIndex={0}
                  className={`lds-dong lds-dong--bam${viecMo === v.viec_id ? " is-mo" : ""}${chon.has(v.viec_id) ? " is-chon" : ""}`}
                  onClick={() => setViecMo(v.viec_id)}
                  onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) setViecMo(v.viec_id); }}>
                  {cotHien.map((c) => (
                    <OViec key={c.key} cot={c.key} v={v} quyen={quyen} chon={chon.has(v.viec_id)}
                      onTick={() => tickViec(v)} onNut={(n) => void thaoTac(n, [v])} />
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </CuonLuoi>
      </div>
      {!loi && data != null && ds.length > 0 && (
        <PhanTrangDayDu trang={data.page} size={data.size} tong={data.total} soDong={ds.length}
          onTrang={setTrang} onSize={(n) => { setCoTrang(n); setTrang(1); }}
          loading={loading} donVi="việc" ariaLabel="Phân trang việc thuê gia công" />
      )}

      {viecMo != null && (
        <ViecNgan key={viecMo} viecId={viecMo} tick={tick + (eventTick ?? 0)} quyen={quyen}
          onDong={() => setViecMo(null)}
          onThaoTac={(n, v) => void thaoTac(n, [v])}
          onSua={(viec) => setHop({ loai: "sua", viec })}
          onHuy={(viec) => setHop({ loai: "huy", viec })}
          onMoLenh={moLenh}
          len={viTri > 0 ? () => setViecMo(ds[viTri - 1].viec_id) : undefined}
          xuong={viTri >= 0 && viTri < ds.length - 1 ? () => setViecMo(ds[viTri + 1].viec_id) : undefined} />
      )}

      {hop?.loai === "dat" && (
        <DatNhaHop viecs={hop.viecs} canTach={quyen.sua} onDong={() => setHop(null)}
          onXong={xongViec((n) => `Đã đặt nhà cho ${n}.`)}
          onTach={(n) => { setViecMo(null); xong(`Đã tách thành ${n} việc.`); }} />
      )}
      {hop?.loai === "di" && (
        <MangDiHop viecIds={hop.viecs.map((v) => v.viec_id)} onDong={() => setHop(null)}
          onXong={xongViec((n) => `Đã ghi mang đi ${n}.`)} />
      )}
      {(hop?.loai === "nhan" || hop?.loai === "ket_thuc") && (
        <NhanVeHop viecIds={hop.viecs.map((v) => v.viec_id)} chotXong={hop.loai === "ket_thuc"} onDong={() => setHop(null)}
          onXong={xongViec(hop.loai === "ket_thuc" ? (n) => `Đã chốt xong ${n}.` : (n) => `Đã ghi nhận về ${n}.`)} />
      )}
      {hop?.loai === "tra" && (
        <LapPhieuChiGiaCongModal rows={hop.rows} onClose={() => setHop(null)}
          onDone={(pc) => xong(`Đã lập phiếu chi ${pc.code}.`)} />
      )}
      {hop?.loai === "sua" && (
        <SuaViecHop viec={hop.viec} onDong={() => setHop(null)} onXong={() => xong("Đã lưu giá và ngày hẹn về.")} />
      )}
      {hop?.loai === "huy" && (
        <HuyLanHop viec={hop.viec} onDong={() => setHop(null)}
          onXong={() => xong(hop.viec.huy_loai === "xong" ? "Đã mở lại việc." : "Đã huỷ lần ghi cuối.")} />
      )}
    </main>
  );
}
