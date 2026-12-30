// XẾP LỊCH — chọn lệnh đủ vật tư rồi đẩy xuống xưởng (spec `docs/superpowers/specs/2026-12-12-xep-lich-lam-lai-design.md`).
// Dựng trên khuôn danh sách chung của app (`lds` + ThanhLoc), cùng khuôn Báo giá, Đơn hàng bán, Giao hàng.
// Chỉ lệnh đã GIỮ CHỖ ĐỦ vật tư trong kho mới tick và đẩy được; máy chủ chặn cứng, màn chỉ đọc. Tick một
// lệnh trong cụm là tick cả cụm. Tìm, lọc, xếp, cắt trang, đếm nút lọc đều ở máy chủ. Bộ lọc ghi lên URL.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Flame, RotateCcw, Send, Users, X } from "lucide-react";

import {
  ApiError, api,
  type XlBan as BanData, type XlDongBan, type XlGoiPhatHanh, type XlLichSu, type XlLoc, type XlNganHen as NganData, type XlTab,
} from "../api/client";
import { useAuth } from "../auth/useAuth";
import { useCan } from "../auth/permissions";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ChonCot, LocNhanhTrangThai, OTim, tenKhachGon, useCauHinhLuoi, type MucLocNhanh } from "../components/LuoiDs";
import { PhanTrangDayDu } from "../components/PhanTrangDayDu";
import { congNgay, homNayVN } from "../utils/ky";
import { useDebounced } from "../utils/useDebounced";
import { docThamSoMan, useDongBoUrl } from "./ke-toan/shared/urlMan";
import { ThanhLoc } from "./thanh-loc/ThanhLoc";
import { khoangKy, kyLenUrl, kyTuUrl, soLenUrl, soTuUrl, type KyDS } from "./thanh-loc/ky-danh-sach";
import { chuThanhId, idThanhChu } from "./thanh-loc/lua-chon";
import type { DieuKien } from "./thanh-loc/thanh-loc";
import { COT_AN_SAN, COT_CHO_DAY, COT_DA_DAY, XlBan, ngayNgan } from "./XlBan";
import { XlNganHen } from "./XlNganHen";
import { cauBaoPhatHanh, gopLyDo } from "./cauBaoPhatHanh";
import "./ke-toan/ke-toan.css";
import "./rebuild-catalog.css";
import "./xep-lich-hen.css";

const MAN = "xep-lich";
const TAB: { id: XlTab; ten: string }[] = [
  { id: "cho_day", ten: "Chờ đẩy" },
  { id: "da_day", ten: "Đã đẩy" },
];
const LOC_NHANH: { key: XlLoc; label: string; mau: MucLocNhanh["mau"] }[] = [
  { key: "day_duoc", label: "Đẩy được", mau: "la" },
  { key: "thieu", label: "Thiếu vật tư", mau: "do" },
  { key: "chua_giu", label: "Chưa giữ hàng", mau: "vang" },
  { key: "cho_cum", label: "Chờ lệnh cùng cụm", mau: "tim" },
  { key: "qua_han", label: "Quá hạn giao", mau: "cam" },
];

type LocMan = { khach?: number; gap?: boolean };
type Bao = { chu: string; loi?: boolean };
/** Điều cần đọc kỹ sau khi đẩy (lệnh nằm lại, món chưa tự lập yêu cầu xuất): ở lại tới khi bấm đóng. */
type GhiChu = { tieuDe: string; dong: string[] };
type ThongTinLenh = { ma: string; ten: string; khach?: string | null; han?: string | null; bp: string[]; cum: number[] };

/** Các lệnh một dòng kéo theo khi tick: cả cụm (kể cả thành viên ở trang khác), không cụm thì chính nó. */
export function idCuaCum(d: XlDongBan): number[] {
  const tv = (d.cum_lsx ?? []).map((m) => m.id);
  return tv.length >= 2 ? tv : [d.lsx_id];
}

/** Trạng thái lọc lúc mở màn, đọc từ URL. `ky` chỉ dùng cho tab đang ghi trên URL. */
function docUrl() {
  const p = docThamSoMan(MAN) ?? new URLSearchParams();
  const tab: XlTab = p.get("tab") === "da_day" ? "da_day" : "cho_day";
  const loc = LOC_NHANH.find((l) => l.key === p.get("loc"))?.key ?? null;
  const ky = kyTuUrl(p, ["han"], "han");
  return { tab, loc, ky, locMan: { khach: soTuUrl(p.get("khach")), gap: p.get("gap") === "1" || undefined } as LocMan };
}

export function XepLichPage({
  eventTick = 0,
  onBadgeStale,
  navigate,
  moTab,
}: {
  eventTick?: number;
  onBadgeStale?: () => void;
  navigate?: (id: string, params?: Record<string, unknown>) => void;
  moTab?: XlTab;
}) {
  const { token } = useAuth();
  const can = useCan();
  const duyetDuoc = can("xep_lich", "approve");

  // ---------------------------------------------------------------- tab + kỳ + lọc
  const [dau] = useState(docUrl);
  const [tab, setTabGoc] = useState<XlTab>(moTab ?? dau.tab);
  const choDay = tab === "cho_day";
  // Chờ đẩy lọc theo hạn giao, mặc định mọi thời gian. Đã đẩy lọc theo lúc đẩy; null = 30 ngày gần nhất
  // (máy chủ tự tính theo ngày hiện tại, nên để màn mở qua đêm vẫn thấy lệnh đẩy hôm nay).
  const [kyHan, setKyHan] = useState<KyDS>(dau.tab === "cho_day" ? dau.ky : { loai: "tat_ca", moc: "han" });
  const [kyDay, setKyDay] = useState<KyDS | null>(dau.tab === "da_day" && dau.ky.loai !== "tat_ca" ? { ...dau.ky, moc: "day" } : null);
  const homNay = homNayVN();
  const ky: KyDS = choDay ? kyHan : kyDay ?? { loai: "tuy", tu: congNgay(homNay, -29), den: homNay, moc: "day" };
  const [tim, setTim] = useState("");
  const timCho = useDebounced(tim, 300);
  const [loc, setLoc] = useState<XlLoc | null>(dau.loc);
  const [locMan, setLocMan] = useState<LocMan>(dau.locMan);
  const [trang, setTrang] = useState(1);
  const [moiTrang, setMoiTrang] = useState(25);

  useDongBoUrl(MAN, {
    tab: choDay ? undefined : tab,
    ...kyLenUrl(choDay ? kyHan : { ...(kyDay ?? { loai: "tat_ca" }), moc: "han" }, "han"),
    loc: choDay ? loc ?? undefined : undefined,
    khach: soLenUrl(locMan.khach),
    gap: locMan.gap ? "1" : undefined,
  });

  const khoaLoc = useMemo(() => {
    const k = khoangKy(choDay ? kyHan : kyDay ?? { loai: "tat_ca", moc: "day" });
    return JSON.stringify({
      tab, tim: timCho || undefined, loc: choDay ? loc ?? undefined : undefined,
      ...(choDay ? { han_tu: k?.tu, han_den: k?.den } : { day_tu: k?.tu, day_den: k?.den }),
      khach_id: locMan.khach, gap: locMan.gap,
    });
  }, [tab, timCho, loc, kyHan, kyDay, choDay, locMan]);
  useEffect(() => setTrang(1), [khoaLoc]);

  // ---------------------------------------------------------------- dữ liệu
  const [ban, setBan] = useState<{ tab: XlTab; khoa: string; so: BanData } | null>(null);
  const [dangTai, setDangTai] = useState(true);
  const [loiTai, setLoiTai] = useState<string | null>(null);
  const [nhip, setNhip] = useState(0);
  const lamMoi = useCallback(() => setNhip((n) => n + 1), []);
  const [bao, setBao] = useState<Bao | null>(null);
  const [ghiChu, setGhiChu] = useState<GhiChu[]>([]);
  useEffect(() => {
    if (!bao) return;
    const h = window.setTimeout(() => setBao(null), bao.loi ? 10_000 : 6_000);
    return () => window.clearTimeout(h);
  }, [bao]);

  // ---------------------------------------------------------------- chọn
  const [chon, setChon] = useState<Set<number>>(new Set());
  // Mã, tên, khách, bộ phận nhận của mọi lệnh đã đi qua màn: tick ở trang 1 rồi sang trang 2 hay đổi bộ
  // lọc thì hộp xác nhận vẫn ghi được đủ.
  const thongTin = useRef(new Map<number, ThongTinLenh>());
  const tenKhach = useRef(new Map<number, string>());
  const banTruoc = useRef<{ khoa: string; so: BanData } | null>(null);
  // Vừa đổi tab: số liệu trên tay còn là của tab kia, coi như đang tải.
  const so = ban?.tab === tab ? ban.so : null;
  const dong = so?.dong ?? [];

  useEffect(() => {
    if (!token) return;
    let huy = false;
    const khoa = `${khoaLoc}|${trang}|${moiTrang}`;
    setDangTai(true);
    api.xepLich.ban(token, { ...JSON.parse(khoaLoc), trang, moi_trang: moiTrang })
      .then((r) => {
        if (huy) return;
        for (const k of r.khach_loc ?? []) tenKhach.current.set(k.id, k.ten);
        for (const d of r.dong) {
          const cum = idCuaCum(d);
          for (const t of d.cum_lsx ?? []) {
            thongTin.current.set(t.id, { ...thongTin.current.get(t.id), ma: t.ma, ten: t.ten ?? "", bp: t.bo_phan_nhan ?? [], cum });
          }
          thongTin.current.set(d.lsx_id, { ma: d.ma, ten: d.san_pham, khach: d.khach, han: d.han_giao, bp: d.bo_phan_nhan ?? [], cum });
        }
        // Lệnh vừa mất giữ chỗ, hoặc vừa rời danh sách vì người khác đẩy, thì rời tập chọn. Chỉ biết chắc
        // "đã rời" khi cả danh sách nằm gọn một trang; nhiều trang thì có thể nó chỉ trôi sang trang khác.
        const bo = new Set(r.dong.filter((d) => !d.can_tick).map((d) => d.lsx_id));
        if (banTruoc.current?.khoa === khoa && r.tong === r.dong.length) {
          const con = new Set(r.dong.flatMap(idCuaCum));
          for (const d of banTruoc.current.so.dong) if (!con.has(d.lsx_id)) bo.add(d.lsx_id);
        }
        banTruoc.current = { khoa, so: r };
        setChon((s) => ([...s].some((i) => bo.has(i)) ? new Set([...s].filter((i) => !bo.has(i))) : s));
        setBan({ tab: JSON.parse(khoaLoc).tab, khoa, so: r });
        setLoiTai(null);
        // Đẩy hết lệnh của trang cuối thì lùi về trang còn lệnh.
        if (r.dong.length === 0 && r.tong > 0 && trang > 1) setTrang(Math.ceil(r.tong / moiTrang));
      })
      .catch((e) => !huy && setLoiTai(e instanceof ApiError ? e.message : "Không tải được màn Xếp lịch."))
      .finally(() => !huy && setDangTai(false));
    return () => { huy = true; };
    // SSE `xep_lich_changed` / `ke_hoach_vat_tu_thay_doi` tăng eventTick ⇒ nạp lại đúng trang + bộ lọc đang xem.
  }, [token, khoaLoc, trang, moiTrang, eventTick, nhip]);

  const boChon = () => setChon(new Set());
  const setTab = (t: XlTab) => {
    if (t === tab) return;
    setTabGoc(t);
    boChon();
    setLoc(null);
    setLocMan({});
    setGhiChu([]);
    setLoiTai(null);
  };
  const xoaLoc = () => {
    setTim("");
    setLoc(null);
    setLocMan({});
    if (choDay) setKyHan({ loai: "tat_ca", moc: "han" });
    else setKyDay(null);
  };
  const coLoc = !!tim || !!loc || locMan.khach != null || !!locMan.gap || (choDay ? kyHan.loai !== "tat_ca" : kyDay !== null);

  // Cột: ẩn/hiện, thứ tự, bề rộng, ghim nhớ theo từng tab (mỗi người một cấu hình).
  const luoiCho = useCauHinhLuoi("xep-lich-cho-day", COT_AN_SAN);
  const luoiDa = useCauHinhLuoi("xep-lich-da-day");
  const luoi = choDay ? luoiCho : luoiDa;
  const cotGoc = choDay ? COT_CHO_DAY : COT_DA_DAY;
  const cotHien = luoi.rongHien(luoi.xep(cotGoc).filter((c) => !luoi.an.has(c.key)));

  const dsKhach = (so?.khach_loc ?? []).map((k) => ({ value: String(k.id), nhan: k.ten }));
  if (locMan.khach != null && !dsKhach.some((k) => k.value === String(locMan.khach))) {
    dsKhach.push({ value: String(locMan.khach), nhan: tenKhach.current.get(locMan.khach) ?? "Khách đang lọc" });
  }
  const dieuKien: DieuKien<LocMan>[] = [
    {
      khoa: "khach", nhan: "Khách hàng", icon: Users, kieu: "mot", tim: true, giaTri: dsKhach,
      doc: (l) => idThanhChu(l.khach), ghi: (l, v) => ({ ...l, khach: chuThanhId(v) }),
    },
    {
      khoa: "gap", nhan: "Độ gấp", icon: Flame, kieu: "mot", giaTri: [{ value: "1", nhan: "Chỉ lệnh gấp" }],
      doc: (l) => (l.gap ? "1" : undefined), ghi: (l, v) => ({ ...l, gap: v ? true : undefined }),
    },
  ];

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
  /** Các lệnh đang hỏi xác nhận đẩy: từ thanh chọn, hoặc từ nút Đẩy trong ngăn. */
  const [hoiDay, setHoiDay] = useState<number[] | null>(null);
  const xong = useCallback(() => { lamMoi(); onBadgeStale?.(); }, [lamMoi, onBadgeStale]);

  // Lệnh cùng cụm đứng liền nhau trong hộp xác nhận.
  const dsDay = useMemo(() => (hoiDay ?? [])
    .map((id) => ({ id, ...(thongTin.current.get(id) ?? { ma: `#${id}`, ten: "", bp: [], cum: [id] }) }))
    .sort((a, b) => Math.min(...a.cum) - Math.min(...b.cum) || a.ma.localeCompare(b.ma)), [hoiDay]);

  const dayLenh = async () => {
    if (!token || !hoiDay?.length) return;
    setDangGhi(true);
    try {
      const r = await api.xepLich.dayNgay(token, hoiDay);
      const ok = r.da_day.length ? cauBaoPhatHanh(r.da_day.length, r.vat_tu) : null;
      if (ok) setBao({ chu: ok.chu });
      const gc: GhiChu[] = [];
      if (r.loi.length) gc.push({ tieuDe: `${r.loi.length} lệnh chưa đẩy được`, dong: gopLyDo(r.loi) });
      if (ok?.giai) gc.push({ tieuDe: "Món chưa tự lập được yêu cầu xuất, tổ xin tay", dong: ok.giai.split("\n") });
      setGhiChu(gc);
      // Giữ tick cho lệnh nằm lại, bỏ tick lệnh đã đẩy. Lệnh đã đẩy rời lưới ngay, không đợi nạp lại.
      const nam = new Set(r.loi.map((x) => x.ma));
      const di = new Set(dsDay.filter((l) => !nam.has(l.ma)).map((l) => l.id));
      setChon((s) => new Set([...s].filter((i) => !di.has(i))));
      setBan((b) => (b?.tab === "cho_day" ? { ...b, so: { ...b.so, dong: b.so.dong.filter((d) => !di.has(d.lsx_id)) } } : b));
      if (chonId !== null && di.has(chonId)) setChonId(null);
      xong();
    } catch (e) {
      setBao({ chu: e instanceof ApiError ? e.message : "Không đẩy được lệnh.", loi: true });
    } finally {
      setHoiDay(null);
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

  const mucLoc: MucLocNhanh[] = [
    { key: "", label: "Tất cả", count: so?.dem_tab.cho_day },
    ...LOC_NHANH.map((l) => ({ ...l, count: so?.dem_loc[l.key] })),
  ];

  return (
    <main className="rc lds xh">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Xếp lịch</h1>
        <div className="lds-xem" role="tablist" aria-label="Nhóm lệnh">
          {TAB.map((t) => (
            <button key={t.id} type="button" role="tab" aria-selected={tab === t.id}
              className={`lds-xem__nut${tab === t.id ? " is-active" : ""}`} onClick={() => setTab(t.id)}>{t.ten}</button>
          ))}
        </div>
      </header>

      {ghiChu.length > 0 && (
        <div className="xh-ghi-chu" role="alert">
          <div>
            {ghiChu.map((g) => (
              <div key={g.tieuDe}>
                {g.tieuDe}
                <ul>{g.dong.map((x) => <li key={x}>{x}</li>)}</ul>
              </div>
            ))}
          </div>
          <button type="button" className="xh-x" aria-label="Đóng ghi chú" onClick={() => setGhiChu([])}><X size={15} /></button>
        </div>
      )}

      <section className="lds-loc">
        {choDay && <LocNhanhTrangThai muc={mucLoc} dang={loc ?? ""} onChon={(k) => setLoc((k || null) as XlLoc | null)} />}
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={tim} onChange={setTim} placeholder="Tìm mã lệnh, sản phẩm, khách" ariaLabel="Tìm lệnh" />
          <ThanhLoc
            ky={ky}
            moc={choDay ? [["han", "Hạn giao"]] : [["day", "Lúc đẩy"]]}
            boLoaiKy={choDay ? undefined : ["tat_ca"]}
            luonGhiMoc
            onKy={choDay ? setKyHan : setKyDay}
            dieuKien={dieuKien}
            loc={locMan}
            onLoc={setLocMan}
            onXoaHet={xoaLoc}
          />
          <ChonCot cot={cotGoc} {...luoi.chonCot} />
        </div>
      </section>

      <div className="lds-sheet">
        <XlBan dong={loiTai ? [] : dong} tab={tab} cot={cotHien} keo={luoi.keo} ghim={luoi.soGhim(cotHien)} coChon={coChon}
          chon={chon} chonId={chonId} onChon={doiChon} onChonTrang={chonTrang} onMo={setChonId}
          trong={loiTai ? { trangThai: "loi", loi: loiTai, onThuLai: lamMoi }
            : !so || (dangTai && dong.length === 0) ? { trangThai: "dang-tai" }
              : {
                icon: coLoc ? "search" : "check",
                title: coLoc ? "Chưa có lệnh nào khớp bộ lọc" : choDay ? "Đã đẩy hết lệnh" : "Chưa đẩy lệnh nào trong 30 ngày qua",
                action: coLoc ? <button type="button" className="lds-btn" onClick={xoaLoc}>Xoá bộ lọc</button> : undefined,
              }} />
        {so && so.tong > 0 && !loiTai && (
          <PhanTrangDayDu trang={trang} size={moiTrang} tong={so.tong} soDong={dong.length} loading={dangTai}
            onTrang={setTrang} onSize={(s) => { setMoiTrang(s); setTrang(1); }} donVi="lệnh" ariaLabel="Phân trang lệnh" />
        )}
      </div>

      {coChon && chon.size > 0 && (
        <div className="xh-chon-bar" role="region" aria-label="Lệnh đã chọn">
          <span>Đã chọn {chon.size} lệnh</span>
          <button type="button" className="btn btn--ghost" onClick={boChon}>Bỏ chọn</button>
          <button type="button" className="btn btn--accent" disabled={dangGhi} onClick={() => setHoiDay([...chon])}>
            <Send size={15} aria-hidden="true" /> Đẩy xuống xưởng
          </button>
        </div>
      )}

      {bao && (
        <div className={`xh-toast${bao.loi ? " xh-toast--loi" : ""}`} role={bao.loi ? "alert" : "status"}>
          <span>{bao.chu}</span>
          <button type="button" className="xh-x" aria-label="Đóng thông báo" onClick={() => setBao(null)}><X size={14} /></button>
        </div>
      )}

      {chonId !== null && (
        <XlNganHen
          key={chonId}
          ngan={ngan && ngan.dau.lsx_id === chonId ? ngan : null}
          dong={viTri >= 0 ? dong[viTri] : undefined}
          lichSu={lichSu}
          goi={goi}
          dangTai={taiNgan}
          loi={loiNgan}
          duyetDuoc={duyetDuoc}
          dangGhi={dangGhi}
          onDay={viTri >= 0 ? () => setHoiDay(idCuaCum(dong[viTri])) : undefined}
          onThuHoi={() => moPrompt("thu_hoi")}
          onCapNhat={() => moPrompt("cap_nhat")}
          onMoHoSo={navigate ? () => navigate("lenh-san-xuat", { openHoSoLsxId: chonId }) : undefined}
          onDong={() => setChonId(null)}
          len={viTri > 0 ? () => setChonId(dong[viTri - 1].lsx_id) : undefined}
          xuong={viTri >= 0 && viTri < dong.length - 1 ? () => setChonId(dong[viTri + 1].lsx_id) : undefined}
        />
      )}

      <ConfirmDialog
        open={hoiDay !== null}
        wide
        title={`Đẩy ${dsDay.length} lệnh xuống xưởng`}
        icon={<Send size={20} />}
        message="Từng bước tới bộ phận nhận, kho nhận yêu cầu xuất vật tư."
        confirmLabel={dangGhi ? "Đang đẩy" : `Đẩy ${dsDay.length} lệnh`}
        cancelLabel="Huỷ"
        busy={dangGhi}
        onConfirm={() => void dayLenh()}
        onCancel={() => setHoiDay(null)}
      >
        <div className="lds-bang xh-xn">
          <table className="lds-g">
            <colgroup><col style={{ width: 164 }} /><col style={{ width: 166 }} /><col style={{ width: 112 }} /><col style={{ width: 74 }} /><col /></colgroup>
            <thead><tr><th>Lệnh</th><th>Sản phẩm</th><th>Khách hàng</th><th>Hạn giao</th><th>Bộ phận nhận</th></tr></thead>
            <tbody>
              {dsDay.map((l) => (
                <tr key={l.id}>
                  <td>{l.ma}{l.cum.length > 1 && <span className="lds-tag">Cụm {l.cum.length}</span>}</td>
                  <td>{l.ten}</td>
                  <td>{l.khach && <span title={l.khach}>{tenKhachGon(l.khach)}</span>}</td>
                  <td>{l.han && ngayNgan(l.han)}</td>
                  <td className="xh-bp">{l.bp.map((b) => <span key={b} className="lds-tag">{b}</span>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ConfirmDialog>

      <ConfirmDialog
        open={prompt !== null}
        title={prompt === "thu_hoi" ? `Thu hồi ${ngan?.dau.ma ?? "lệnh"}` : `Đẩy cập nhật ${ngan?.dau.ma ?? "lệnh"}`}
        icon={prompt === "thu_hoi" ? <RotateCcw size={20} /> : <Send size={20} />}
        message={prompt === "thu_hoi"
          ? "Lệnh và các lệnh đẩy cùng cụm về tab Chờ đẩy. Hàng đang giữ vẫn còn."
          : `${goi?.so_chua_bat_dau ?? 0} việc chưa bắt đầu nhận bản mới, ${goi?.so_da_bat_dau ?? 0} việc đã chạy giữ nguyên.`}
        confirmLabel={dangGhi ? "Đang xử lý" : prompt === "thu_hoi" ? "Thu hồi" : "Đẩy cập nhật"}
        cancelLabel="Huỷ"
        danger={prompt === "thu_hoi"}
        busy={dangGhi}
        error={loiLyDo}
        onConfirm={() => void xacNhanPrompt()}
        onCancel={() => setPrompt(null)}
      >
        <div className="xh-o-ly-do">
          <label htmlFor="xh-ly-do">{prompt === "thu_hoi" ? "Lý do thu hồi" : "Lý do cập nhật"}</label>
          <textarea id="xh-ly-do" autoFocus value={lyDo} rows={3}
            placeholder={prompt === "thu_hoi" ? "Ví dụ: khách đổi quy cách tờ in" : "Ví dụ: đổi số lượng bước bế"}
            onChange={(e) => { setLyDo(e.target.value); if (loiLyDo && e.target.value.trim().length >= 3) setLoiLyDo(null); }} />
        </div>
      </ConfirmDialog>
    </main>
  );
}
