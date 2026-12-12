// XẾP LỊCH — lưới phẳng theo hạn giao (12/12/2026, mockup `docs/mockups/xep-lich-lam-lai/phuong-an-a.html`,
// spec `docs/superpowers/specs/2026-12-12-xep-lich-lam-lai-design.md`). Chỉ lệnh đã GIỮ CHỖ ĐỦ vật tư
// trong kho mới tick và đẩy được; máy chủ chặn cứng, màn chỉ đọc. Tick một lệnh trong cụm là tick cả
// cụm. Không còn hẹn giờ tự đẩy. Tìm, lọc, xếp, cắt trang, đếm chip đều ở máy chủ.
import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarDays, ChevronDown, RotateCcw, Search, Send, SlidersHorizontal, X } from "lucide-react";

import {
  ApiError, api,
  type XlBan as BanData, type XlDongBan, type XlGoiPhatHanh, type XlLichSu, type XlLoc, type XlNganHen as NganData, type XlTab,
} from "../api/client";
import { useAuth } from "../auth/useAuth";
import { useCan } from "../auth/permissions";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ChonCot, useCauHinhLuoi } from "../components/LuoiDs";
import { PhanTrangDayDu } from "../components/PhanTrangDayDu";
import { useDebounced } from "../utils/useDebounced";
import { COT_CHO_DAY, COT_DA_DAY, XlBan } from "./XlBan";
import { XlKhoangNgay } from "./XlKhoangNgay";
import { XlNganHen } from "./XlNganHen";
import { cauBaoPhatHanh } from "./cauBaoPhatHanh";
import { themNgay, ymd } from "./xlShared";
import "./ke-toan/ke-toan.css";
import "./xep-lich-a.css";
import "./xep-lich-hen.css";

const TAB: { id: XlTab; ten: string }[] = [
  { id: "cho_day", ten: "Chờ đẩy" },
  { id: "da_day", ten: "Đã đẩy" },
];
const CHIP_LOC: { k: XlLoc; ten: string; dot: string }[] = [
  { k: "day_duoc", ten: "Đẩy được", dot: "var(--tt-la-dot)" },
  { k: "thieu", ten: "Thiếu vật tư", dot: "var(--tt-do-dot)" },
  { k: "chua_giu", ten: "Chưa giữ chỗ", dot: "var(--tt-vang-dot)" },
  { k: "cho_cum", ten: "Chờ lệnh cùng cụm", dot: "var(--tt-tim-dot)" },
  { k: "qua_han", ten: "Quá hạn giao", dot: "var(--tt-cam-dot)" },
];
type Bao = { chu: string; loi?: boolean; giai?: string };
type Khoang = [string, string];

const dm = (s: string) => `${s.slice(8, 10)}/${s.slice(5, 7)}`;
/** "12/11 – 12/12/2026" — chữ trên nút chọn kỳ. */
export function chuKhoang(tu: string, den: string): string {
  return tu.slice(0, 4) === den.slice(0, 4) ? `${dm(tu)} – ${dm(den)}/${den.slice(0, 4)}` : `${dm(tu)}/${tu.slice(0, 4)} – ${dm(den)}/${den.slice(0, 4)}`;
}

/** Các lệnh một dòng kéo theo khi tick: cả cụm (kể cả thành viên ở trang khác), không cụm thì chính nó. */
export function idCuaCum(d: XlDongBan): number[] {
  const tv = (d.cum_lsx ?? []).map((m) => m.id);
  return tv.length >= 2 ? tv : [d.lsx_id];
}

export function XepLichPage({
  eventTick = 0,
  onBadgeStale,
  navigate,
}: {
  eventTick?: number;
  onBadgeStale?: () => void;
  navigate?: (id: string, params?: Record<string, unknown>) => void;
}) {
  const { token } = useAuth();
  const can = useCan();
  const duyetDuoc = can("xep_lich", "approve");
  const homNay = ymd(new Date());

  // ---------------------------------------------------------------- tab + kỳ + lọc
  const [tab, setTabGoc] = useState<XlTab>("cho_day");
  const [han, setHan] = useState<Khoang | null>(null);                                  // Chờ đẩy: hạn giao, null = mọi thời gian
  const [day, setDay] = useState<Khoang>(() => [themNgay(homNay, -29), homNay]);        // Đã đẩy: lúc đẩy, mặc định 30 ngày
  const [moKhoang, setMoKhoang] = useState(false);
  const [tim, setTim] = useState("");
  const timCho = useDebounced(tim, 300);
  const [loc, setLoc] = useState<XlLoc | null>(null);
  const [khachId, setKhachId] = useState<number | null>(null);
  const [chiGap, setChiGap] = useState(false);
  const [moLoc, setMoLoc] = useState(false);
  const [trang, setTrang] = useState(1);
  const [moiTrang, setMoiTrang] = useState(25);
  const choDay = tab === "cho_day";

  const khoaLoc = useMemo(() => JSON.stringify({
    tab, tim: timCho || undefined, loc: choDay ? loc ?? undefined : undefined,
    han_tu: han?.[0], han_den: han?.[1], day_tu: day[0], day_den: day[1],
    khach_id: khachId ?? undefined, gap: chiGap || undefined,
  }), [tab, timCho, loc, han, day, choDay, khachId, chiGap]);
  useEffect(() => setTrang(1), [khoaLoc]);

  // ---------------------------------------------------------------- dữ liệu
  const [ban, setBan] = useState<BanData | null>(null);
  const [dangTai, setDangTai] = useState(false);
  const [nhip, setNhip] = useState(0);
  const lamMoi = useCallback(() => setNhip((n) => n + 1), []);
  const [bao, setBao] = useState<Bao | null>(null);
  useEffect(() => {
    if (!bao) return;
    const h = window.setTimeout(() => setBao(null), bao.loi ? 10_000 : 6_000);
    return () => window.clearTimeout(h);
  }, [bao]);

  // ---------------------------------------------------------------- chọn
  const [chon, setChon] = useState<Set<number>>(new Set());
  const dong = ban?.dong ?? [];

  useEffect(() => {
    if (!token) return;
    let huy = false;
    setDangTai(true);
    api.xepLich.ban(token, { ...JSON.parse(khoaLoc), trang, moi_trang: moiTrang })
      .then((r) => {
        if (huy) return;
        setBan(r);
        // Lệnh vừa sang Đã đẩy (người khác đẩy) hay vừa mất giữ chỗ thì rời tập chọn.
        const khongTick = new Set(r.dong.filter((d) => !d.can_tick).map((d) => d.lsx_id));
        setChon((s) => (khongTick.size && [...s].some((i) => khongTick.has(i)) ? new Set([...s].filter((i) => !khongTick.has(i))) : s));
      })
      .catch((e) => !huy && setBao({ chu: e instanceof ApiError ? e.message : "Không tải được màn Xếp lịch.", loi: true }))
      .finally(() => !huy && setDangTai(false));
    return () => { huy = true; };
    // SSE `xep_lich_changed` / `ke_hoach_vat_tu_thay_doi` tăng eventTick ⇒ nạp lại đúng trang + bộ lọc đang xem.
  }, [token, khoaLoc, trang, moiTrang, eventTick, nhip]);

  const setTab = (t: XlTab) => { setTabGoc(t); setChon(new Set()); setLoc(null); setMoKhoang(false); setMoLoc(false); setKhachId(null); };
  // Cột: ẩn/hiện, thứ tự, bề rộng nhớ theo từng tab (mỗi người một cấu hình).
  const luoiCho = useCauHinhLuoi("xep-lich-cho-day");
  const luoiDa = useCauHinhLuoi("xep-lich-da-day");
  const luoi = choDay ? luoiCho : luoiDa;
  const cotGoc = choDay ? COT_CHO_DAY : COT_DA_DAY;
  const cotHien = luoi.rongHien(luoi.xep(cotGoc).filter((c) => !luoi.an.has(c.key)));
  const soLoc = (khachId !== null ? 1 : 0) + (chiGap ? 1 : 0);
  const coChon = duyetDuoc && choDay;
  const doiChon = (d: XlDongBan) => {
    const ids = idCuaCum(d);
    setChon((s) => {
      const m = new Set(s);
      if (m.has(d.lsx_id)) ids.forEach((i) => m.delete(i)); else ids.forEach((i) => m.add(i));
      return m;
    });
  };
  const chonTrang = (het: boolean) => {
    const ids = dong.filter((d) => d.can_tick).flatMap(idCuaCum);
    setChon((s) => {
      const m = new Set(s);
      ids.forEach((i) => (het ? m.add(i) : m.delete(i)));
      return m;
    });
  };
  const boChon = () => setChon(new Set());

  // ---------------------------------------------------------------- ngăn
  const [chonId, setChonId] = useState<number | null>(null);
  const [ngan, setNgan] = useState<NganData | null>(null);
  const [lichSu, setLichSu] = useState<XlLichSu[] | null>(null);
  const [goi, setGoi] = useState<XlGoiPhatHanh | null>(null);
  const [taiNgan, setTaiNgan] = useState(false);
  const [loiNgan, setLoiNgan] = useState(false);
  useEffect(() => {
    if (!token || chonId === null) { setNgan(null); setLichSu(null); setGoi(null); return; }
    let huy = false;
    setTaiNgan(true);
    setLoiNgan(false);
    api.xepLich.ngan(token, chonId)
      .then((r) => {
        if (huy) return;
        setNgan(r);
        const daDay = r.dau.trang_thai === "da_phat_hanh" || r.dau.trang_thai === "da_dong";
        if (daDay) api.xepLich.goiPhatHanh(token, chonId).then((g) => !huy && setGoi(g)).catch(() => !huy && setGoi(null));
        else setGoi(null);
      })
      .catch(() => !huy && setLoiNgan(true))
      .finally(() => !huy && setTaiNgan(false));
    api.xepLich.lichSu(token, chonId).then((r) => !huy && setLichSu(r)).catch(() => !huy && setLichSu([]));
    return () => { huy = true; };
  }, [token, chonId, eventTick, nhip]);
  const viTri = chonId === null ? -1 : dong.findIndex((d) => d.lsx_id === chonId);

  // ---------------------------------------------------------------- đẩy
  const [dangGhi, setDangGhi] = useState(false);
  const [hoi, setHoi] = useState(false);
  const xong = useCallback(() => { lamMoi(); onBadgeStale?.(); }, [lamMoi, onBadgeStale]);

  // Mã, tên, bộ phận nhận của các lệnh đã chọn — gom từ dòng trên trang và thành viên cụm.
  const thongTin = useMemo(() => {
    const m = new Map<number, { ma: string; ten: string; bp: string[] }>();
    for (const d of dong) {
      for (const t of d.cum_lsx ?? []) m.set(t.id, { ma: t.ma, ten: t.ten ?? "", bp: t.bo_phan_nhan ?? [] });
      m.set(d.lsx_id, { ma: d.ma, ten: d.san_pham, bp: d.bo_phan_nhan ?? [] });
    }
    return m;
  }, [dong]);
  const dsChon = useMemo(() => [...chon].map((id) => ({ id, ...(thongTin.get(id) ?? { ma: `#${id}`, ten: "", bp: [] }) }))
    .sort((a, b) => a.ma.localeCompare(b.ma)), [chon, thongTin]);

  const dayLenh = async () => {
    if (!token || chon.size === 0) return;
    setDangGhi(true);
    try {
      const r = await api.xepLich.dayNgay(token, [...chon]);
      const ok = r.da_day.length ? cauBaoPhatHanh(r.da_day.length, r.vat_tu) : null;
      const loi = r.loi.length ? ` Chưa đẩy được ${r.loi.map((x) => `${x.ma}: ${x.ly_do}`).join("; ")}` : "";
      setBao({ chu: ((ok?.chu ?? "") + loi).trim(), loi: r.loi.length > 0, giai: ok?.giai });
      // Giữ tick cho lệnh nằm lại, bỏ tick lệnh đã đẩy.
      const nam = new Set(r.loi.map((x) => x.ma));
      setChon(new Set(dsChon.filter((l) => nam.has(l.ma)).map((l) => l.id)));
      setHoi(false);
      xong();
    } catch (e) {
      setBao({ chu: e instanceof ApiError ? e.message : "Không đẩy được lệnh.", loi: true });
      setHoi(false);
    } finally {
      setDangGhi(false);
    }
  };

  // Thu hồi / Đẩy cập nhật (lệnh đã đẩy) — dùng lại đường có sẵn, bắt gõ lý do.
  const [prompt, setPrompt] = useState<"thu_hoi" | "cap_nhat" | null>(null);
  const [lyDo, setLyDo] = useState("");
  const [loiLyDo, setLoiLyDo] = useState<string | null>(null);
  const moPrompt = (p: "thu_hoi" | "cap_nhat") => { setLyDo(""); setLoiLyDo(null); setPrompt(p); };
  const xacNhanPrompt = async () => {
    if (!token || chonId === null || !prompt) return;
    const ld = lyDo.trim();
    if (ld.length < 3) { setLoiLyDo("Vui lòng nhập lý do dài ít nhất 3 ký tự."); return; }
    setDangGhi(true);
    try {
      if (prompt === "thu_hoi") {
        const r = await api.xepLich.thuHoi(token, chonId, ld);
        const n = r.cum_lsx?.length ?? 1;
        setBao({ chu: n > 1 ? `Đã thu hồi ${n} lệnh, các lệnh về tab Chờ đẩy.` : "Đã thu hồi, lệnh về tab Chờ đẩy." });
        setChonId(null);   // lệnh đã rời tab Đã đẩy: đóng ngăn thay vì để ngăn trống nút
      } else {
        const r = await api.xepLich.phatHanhCapNhat(token, chonId, ld);
        setBao({ chu: `Đã đẩy cập nhật: ${r.so_cong_viec_cap_nhat} việc cập nhật, ${r.so_giu_nguyen} việc đã bắt đầu giữ nguyên.` });
      }
      setPrompt(null);
      xong();
    } catch (e) {
      setLoiLyDo(e instanceof ApiError ? e.message : "Không thực hiện được.");
    } finally {
      setDangGhi(false);
    }
  };

  const khoang = choDay ? han : day;
  const nhanKy = choDay ? "Hạn giao" : "Lúc đẩy";
  const dem = ban?.dem_tab;

  return (
    <div className="xa xh">
      <header className="xa-dau">
        <h1>Xếp lịch</h1>
      </header>

      <div className="xh-tabs" role="tablist" aria-label="Nhóm lệnh">
        {TAB.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id}
            className={`xh-tab${tab === t.id ? " is-on" : ""}`} onClick={() => setTab(t.id)}>
            {t.ten} <span className="xh-n">{(dem?.[t.id] ?? 0).toLocaleString("vi-VN")}</span>
          </button>
        ))}
      </div>

      <div className="xh-cong-cu">
        <label className="xa-o-tim xh-o-tim">
          <Search size={15} />
          <input value={tim} placeholder="Tìm mã lệnh, sản phẩm, khách" aria-label="Tìm lệnh"
            onChange={(e) => setTim(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape") setTim(""); }} />
          {tim && (
            <button type="button" className="xa-btn xa-btn--tron" style={{ height: 22, padding: 0 }} aria-label="Xoá ô tìm" onClick={() => setTim("")}><X size={13} /></button>
          )}
        </label>
        <span className="xh-ky">
          <button type="button" className={`xa-btn${moKhoang ? " xa-btn--bat" : ""}`} aria-haspopup="dialog" aria-expanded={moKhoang}
            title={`Lọc theo ${nhanKy.toLowerCase()}`} onClick={() => setMoKhoang((m) => !m)}>
            <CalendarDays size={15} />
            {nhanKy}: {khoang ? chuKhoang(khoang[0], khoang[1]) : "mọi thời gian"}
            <ChevronDown size={14} className="xh-mo" />
          </button>
          {choDay && han && (
            <button type="button" className="xa-btn xa-btn--tron" aria-label="Bỏ lọc hạn giao" title="Về mọi thời gian" onClick={() => setHan(null)}><X size={14} /></button>
          )}
          {moKhoang && (
            <XlKhoangNgay tu={khoang?.[0] ?? homNay} den={khoang?.[1] ?? themNgay(homNay, 29)} onDong={() => setMoKhoang(false)}
              onApDung={(a, b) => { if (choDay) setHan([a, b]); else setDay([a, b]); setMoKhoang(false); }} />
          )}
        </span>
        <span className="xh-ky">
          <button type="button" className={`xa-btn${moLoc || soLoc > 0 ? " xa-btn--bat" : ""}`} aria-haspopup="dialog" aria-expanded={moLoc}
            onClick={() => setMoLoc((m) => !m)}>
            <SlidersHorizontal size={15} />
            Lọc{soLoc > 0 && <span className="xh-n">{soLoc}</span>}
          </button>
          {moLoc && (
            <div className="xh-loc-hop" role="dialog" aria-label="Lọc lệnh">
              <label className="xh-loc-dong">
                <span>Khách hàng</span>
                <select value={khachId ?? ""} onChange={(e) => setKhachId(e.target.value ? Number(e.target.value) : null)}>
                  <option value="">Tất cả khách</option>
                  {khachId !== null && !(ban?.khach_loc ?? []).some((k) => k.id === khachId) && <option value={khachId}>Khách đang lọc</option>}
                  {(ban?.khach_loc ?? []).map((k) => <option key={k.id} value={k.id}>{k.ten}</option>)}
                </select>
              </label>
              <label className="xh-loc-dong xh-loc-dong--hang">
                <input type="checkbox" checked={chiGap} onChange={(e) => setChiGap(e.target.checked)} />
                <span>Chỉ lệnh gấp</span>
              </label>
              <div className="xh-loc-chan">
                <button type="button" className="xa-btn" disabled={soLoc === 0} onClick={() => { setKhachId(null); setChiGap(false); }}>Bỏ lọc</button>
                <button type="button" className="xa-btn xa-btn--den" onClick={() => setMoLoc(false)}>Xong</button>
              </div>
            </div>
          )}
        </span>
        <span className="xa-gian" />
        <ChonCot cot={cotGoc} {...luoi.chonCot} />
      </div>

      {choDay && (
        <div className="xh-loc">
          {CHIP_LOC.map((l) => (
            <button key={l.k} type="button" className="xa-ln" aria-pressed={loc === l.k}
              onClick={() => setLoc(loc === l.k ? null : l.k)}>
              <i style={{ background: l.dot }} />{l.ten}<span className="xh-n">{ban?.dem_loc[l.k] ?? 0}</span>
            </button>
          ))}
          <span className="xa-gian" />
          <span className="xh-sap">Gấp trước, rồi hạn giao sớm</span>
        </div>
      )}

      {dong.length === 0 ? (
        <p className="xh-trong">
          {dangTai ? "Đang tải" : tim || loc || khoang || soLoc > 0 ? "Không có lệnh nào khớp bộ lọc."
            : choDay ? "Không còn lệnh nào chờ đẩy." : "Chưa có lệnh nào đẩy trong khoảng này."}
        </p>
      ) : (
        <XlBan dong={dong} tab={tab} cot={cotHien} keo={luoi.keo} coChon={coChon} chon={chon} chonId={chonId}
          onChon={doiChon} onChonTrang={chonTrang} onMo={setChonId} />
      )}

      {coChon && chon.size > 0 && (
        <div className="xh-chon-bar" role="region" aria-label="Lệnh đã chọn">
          <span>Đã chọn {chon.size} lệnh</span>
          <span className="xa-gian" />
          <button type="button" className="xa-btn" onClick={boChon}>Bỏ chọn</button>
          <button type="button" className="xa-btn xa-btn--den" disabled={dangGhi} onClick={() => setHoi(true)}>
            Đẩy {chon.size} lệnh xuống xưởng
          </button>
        </div>
      )}

      {ban && ban.tong > 0 && (
        <PhanTrangDayDu trang={trang} size={moiTrang} tong={ban.tong} soDong={dong.length} loading={dangTai}
          onTrang={setTrang} onSize={(s) => { setMoiTrang(s); setTrang(1); }} donVi="lệnh" />
      )}

      {bao && (
        <div className={`xa-toast${bao.loi ? " xa-toast--loi" : ""}`} role={bao.loi ? "alert" : "status"}>
          <span title={bao.giai}>{bao.chu}</span>
          <button type="button" className="xa-toast__x" aria-label="Đóng thông báo" onClick={() => setBao(null)}><X size={14} /></button>
        </div>
      )}

      {chonId !== null && (
        <XlNganHen
          key={chonId}
          ngan={ngan && ngan.dau.lsx_id === chonId ? ngan : null}
          lichSu={lichSu}
          goi={goi}
          dangTai={taiNgan}
          loi={loiNgan}
          duyetDuoc={duyetDuoc}
          dangGhi={dangGhi}
          onThuHoi={() => moPrompt("thu_hoi")}
          onCapNhat={() => moPrompt("cap_nhat")}
          onMoHoSo={navigate ? () => navigate("lenh-san-xuat", { openHoSoLsxId: chonId }) : undefined}
          onDong={() => setChonId(null)}
          len={viTri > 0 ? () => setChonId(dong[viTri - 1].lsx_id) : undefined}
          xuong={viTri >= 0 && viTri < dong.length - 1 ? () => setChonId(dong[viTri + 1].lsx_id) : undefined}
        />
      )}

      <ConfirmDialog
        open={hoi}
        title={`Đẩy ${chon.size} lệnh xuống xưởng`}
        icon={<Send size={20} />}
        message="Mỗi bước tới Kế hoạch của bộ phận nhận. Phần mềm tự lập yêu cầu xuất vật tư cho từng bước."
        confirmLabel={dangGhi ? "Đang đẩy" : `Đẩy ${chon.size} lệnh`}
        cancelLabel="Huỷ"
        busy={dangGhi}
        onConfirm={() => void dayLenh()}
        onCancel={() => setHoi(false)}
      >
        <table className="xh-xn">
          <tbody>
            {dsChon.map((l) => (
              <tr key={l.id}>
                <td>{l.ma}</td>
                <td>{l.ten}</td>
                <td>{l.bp.map((b) => <span key={b} className="xh-the">{b}</span>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="xh-mo xh-ghi">Máy chủ kiểm lại vật tư lúc bấm. Lệnh nào vừa mất giữ chỗ thì nằm lại kèm lý do, các lệnh khác vẫn đi.</p>
      </ConfirmDialog>

      <ConfirmDialog
        open={prompt !== null}
        title={prompt === "thu_hoi" ? "Thu hồi lệnh khỏi xưởng" : "Đẩy cập nhật"}
        icon={prompt === "thu_hoi" ? <RotateCcw size={20} /> : <Send size={20} />}
        message={prompt === "thu_hoi"
          ? `Rút lệnh ${ngan?.dau.ma ?? ""} (và các lệnh đẩy cùng cụm) khỏi xưởng. Lệnh về tab Chờ đẩy, giữ chỗ vật tư vẫn còn.`
          : `Đẩy bản mới của lệnh ${ngan?.dau.ma ?? ""} xuống xưởng cho ${goi?.so_chua_bat_dau ?? 0} việc chưa bắt đầu. ${goi?.so_da_bat_dau ?? 0} việc đã chạy giữ nguyên.`}
        confirmLabel={dangGhi ? "Đang xử lý" : prompt === "thu_hoi" ? "Thu hồi" : "Đẩy cập nhật"}
        cancelLabel="Huỷ"
        danger={prompt === "thu_hoi"}
        busy={dangGhi}
        error={loiLyDo}
        onConfirm={() => void xacNhanPrompt()}
        onCancel={() => setPrompt(null)}
      >
        <label style={{ display: "block", fontSize: 13, marginBottom: 6 }} htmlFor="xh-ly-do">
          {prompt === "thu_hoi" ? "Lý do thu hồi" : "Lý do cập nhật"}
        </label>
        <textarea id="xh-ly-do" className="xa-ly-do" autoFocus value={lyDo}
          placeholder={prompt === "thu_hoi" ? "Ví dụ: khách đổi quy cách tờ in" : "Ví dụ: đổi số lượng bước bế"}
          onChange={(e) => { setLyDo(e.target.value); if (loiLyDo && e.target.value.trim().length >= 3) setLoiLyDo(null); }} />
      </ConfirmDialog>
    </div>
  );
}
