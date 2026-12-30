// Lưới của một tab màn Lệnh sản xuất: bài và lệnh lẻ trộn chung, bài bung ra các lệnh con. Tick rồi Ghép,
// Giao, Xoá; chip "Chưa có lệnh" bày dòng đơn để tạo lệnh. Lọc, tìm, đếm, phân trang ở máy chủ.
// Chip, chữ tìm, trang nằm ở màn cha (`xem`) để mở chi tiết rồi quay lại vẫn đúng chỗ.
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { ApiError, api } from "../../api/client";
import { chuCon } from "../../lib/chuCon";
import {
  lsxGhepApi, type BaiTrongLenh, type DonViLsx, type DongChuaCoLenh, type TabLenh,
} from "../../api/lsxGhep";
import { useAuth } from "../../auth/useAuth";
import { useCan } from "../../auth/permissions";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { EmptyRow } from "../../components/EmptyState";
import {
  ChonCot, CuonLuoi, LocNhanhTrangThai, OTim, rongLuoi, useCauHinhLuoi, type MucLocNhanh,
} from "../../components/LuoiDs";
import { trangHopLe } from "../../components/Pager";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { MOC_LENH_KHSX, thamSoLocLenhKhsx, type LocLenhKhsx, type LocTab } from "../loc-san-xuat/dieu-kien-ke-hoach-sx";
import { ThanhLoc } from "../thanh-loc/ThanhLoc";
import { thamSoKy } from "../thanh-loc/ky-danh-sach";
import { daAp, type DieuKien } from "../thanh-loc/thanh-loc";
import type { NguoiChon } from "./ChonNguoi";
import {
  COT_CHUA_CO_LENH, COT_THEO_TAB, ChipGap, OChuaCoLenh, OLuoi, chuaPhatHanh, conNhap, khoaDonVi, soLenhCua,
} from "./cotLuoi";
import { HopGhepLenh } from "./HopGhepLenh";
import { HopGiaoLenh } from "./HopGiaoLenh";

export type XemTab = { chip: string; q: string; trang: number };
const CHUA_CO = "chua_co_lenh";
export const CHIP_MAC_DINH: Record<TabLenh, string> = { cho: "tat_ca", lenh: "all" };

const cauLoi = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** `can_chon_nguoi` của lỗi 409 khi ghép các lệnh khác người phụ trách. */
function nguoiCanChon(e: unknown): NguoiChon[] | null {
  const d = e instanceof ApiError ? (e.detail as { can_chon_nguoi?: NguoiChon[] } | null) : null;
  return d && typeof d === "object" && Array.isArray(d.can_chon_nguoi) ? d.can_chon_nguoi : null;
}

/** Bài vừa ghép, dựng tạm để giữ tick cho tới khi lưới nạp lại. */
function donViTam(b: BaiTrongLenh): DonViLsx {
  const con = b.thanh_vien.map((t) => ({
    loai: "lenh", id: t.lsx_id, ma: t.lsx_ma, nguoi_phu_trach_id: b.nguoi_phu_trach_id,
    nguoi_phu_trach_ten: b.nguoi_phu_trach_ten ?? null, nhieu: [], con: [],
  }));
  return {
    loai: "bai", id: b.id, ma: b.ma, trang_thai: b.trang_thai, nguoi_phu_trach_id: b.nguoi_phu_trach_id,
    nguoi_phu_trach_ten: b.nguoi_phu_trach_ten ?? null, nhieu: [], con,
  } as unknown as DonViLsx;
}

export function DanhSachLenh({
  tab, dieuKien, locTab, onLocTab, xem, onXem, size, onSize, tick, onMo, onDoi, onBao, tickSan,
}: {
  tab: TabLenh;
  dieuKien: { chinh: DieuKien<LocLenhKhsx>[]; chuaCo: DieuKien<LocLenhKhsx>[] };
  locTab: LocTab;
  onLocTab: (t: LocTab) => void;
  xem: XemTab;
  onXem: (x: XemTab) => void;
  size: number;
  onSize: (n: number) => void;
  /** Nhích khi có sự kiện thời gian thực: lưới nạp lại. */
  tick: number;
  onMo: (d: { loai: "lenh" | "bai"; id: number }) => void;
  /** Vừa ghi xong: màn cha nạp lại chấm, huy hiệu, nguồn ô lọc. */
  onDoi: () => void;
  onBao: (chu: string | null) => void;
  /** Dòng đơn tick sẵn (màn mở từ một việc). */
  tickSan?: number[];
}) {
  const { token, user } = useAuth();
  const can = useCan();
  const canGiao = can("san_xuat", "reassign");
  const canGhep = can("san_xuat", "update");
  const canXoa = can("san_xuat", "delete");
  const canTao = can("san_xuat", "create");

  const dangChuaCo = tab === "cho" && xem.chip === CHUA_CO;
  const [dong, setDong] = useState<DonViLsx[] | null>(null);
  const [dongDon, setDongDon] = useState<DongChuaCoLenh[] | null>(null);
  const [tong, setTong] = useState(0);
  const [dem, setDem] = useState<Record<string, number>>({});
  const [loiNap, setLoiNap] = useState<string | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [ban, setBan] = useState(false);
  const [gap, setGap] = useState<Set<number>>(new Set());
  const [chon, setChon] = useState<Map<string, DonViLsx>>(new Map());
  const [chonDon, setChonDon] = useState<Set<number>>(new Set());
  const [hop, setHop] = useState<"giao" | "xoa" | { nguoi: NguoiChon[] } | { rut: [DonViLsx, DonViLsx] } | null>(null);

  const { ky, loc } = locTab;
  const khoaLoc = JSON.stringify({ ...thamSoKy(ky), ...thamSoLocLenhKhsx(loc) });

  // Số thứ tự lượt tải: lượt cũ về muộn không được ghi đè lượt mới.
  const luot = useRef(0);
  const nap = useCallback(async () => {
    if (!token) return;
    const n = ++luot.current;
    const chung = { ...JSON.parse(khoaLoc), q: xem.q.trim() || undefined };
    try {
      const [chinh, don] = await Promise.all([
        lsxGhepApi.danhSach(token, tab, {
          ...chung,
          trang_thai: dangChuaCo || xem.chip === CHIP_MAC_DINH[tab] ? undefined : xem.chip,
          page: dangChuaCo ? 1 : xem.trang,
          size: dangChuaCo ? 1 : size,
        }),
        dangChuaCo
          ? lsxGhepApi.chuaCoLenh(token, { ...chung, nguoi_phu_trach_id: undefined, page: xem.trang, size })
          : null,
      ]);
      if (n !== luot.current) return;
      const t = don ? don.tong : chinh.tong;
      setLoiNap(null);
      setDem(chinh.dem);
      setTong(t);
      if (don) {
        setDongDon(don.dong);
        const con = new Set(don.dong.map((d) => d.order_line_id));
        setChonDon((s) => new Set([...s].filter((id) => con.has(id))));
      } else {
        setDong(chinh.dong);
        // Dòng đang tick lấy bản mới (người khác vừa giao); lệnh vừa vào bài thì thôi tick lẻ.
        setChon((m) => {
          if (m.size === 0) return m;
          const moi = new Map(m);
          for (const d of chinh.dong) {
            if (moi.has(khoaDonVi(d))) moi.set(khoaDonVi(d), d);
            for (const c of d.con) moi.delete(khoaDonVi(c));
          }
          return moi;
        });
      }
      const ve = trangHopLe(xem.trang, t, size);
      if (ve) onXem({ ...xem, trang: ve });
      // Tạo xong dòng cuối thì chip này không còn: về Tất cả.
      else if (don && t === 0 && !chinh.dem[CHUA_CO] && !chung.q) onXem({ ...xem, chip: "tat_ca", trang: 1 });
    } catch (e: unknown) {
      if (n === luot.current) setLoiNap(cauLoi(e));
    }
    // `onXem` là hàm dựng lại mỗi lượt vẽ của màn cha; `xem` đã nằm trong danh sách.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, tab, dangChuaCo, xem, size, khoaLoc]);

  useEffect(() => {
    const t = setTimeout(() => void nap(), xem.q ? 250 : 0);
    return () => clearTimeout(t);
  }, [nap, tick, xem.q]);

  const khoaTickSan = tickSan?.join(",") ?? "";
  useEffect(() => {
    if (khoaTickSan) setChonDon(new Set(khoaTickSan.split(",").map(Number)));
  }, [khoaTickSan]);

  const boChon = () => {
    setChon(new Map());
    setChonDon(new Set());
  };
  const doiXem = (x: Partial<XemTab>) => onXem({ ...xem, trang: 1, ...x });
  const doiChip = (chip: string) => {
    boChon();
    setLoi(null);
    doiXem({ chip });
  };
  const doiLoc = (t: LocTab) => {
    onLocTab(t);
    if (xem.trang !== 1) onXem({ ...xem, trang: 1 });
  };
  const xoaLoc = () => {
    onLocTab({ ky: { loai: "tat_ca", moc: ky.moc }, loc: {} });
    onXem({ chip: CHIP_MAC_DINH[tab], q: "", trang: 1 });
  };

  /** Chạy một thao tác ghi: khoá nút, báo lỗi tại chỗ, xong thì nạp lại. */
  async function lam(viec: (t: string) => Promise<string>): Promise<boolean> {
    if (!token || ban) return false;
    setBan(true);
    setLoi(null);
    onBao(null);
    try {
      onBao(await viec(token));
      return true;
    } catch (e: unknown) {
      setLoi(cauLoi(e));
      return false;
    } finally {
      onDoi();
      // Mở khoá nút sau khi có danh sách mới: bấm tiếp trên số lệnh cũ sẽ tan bài mà không hỏi.
      await nap();
      setBan(false);
    }
  }

  const dsChon = [...chon.values()];
  const baiChon = dsChon.filter((d) => d.loai === "bai");
  const leChon = dsChon.filter((d) => d.loai === "lenh");

  async function ghep(nguoiId: number | null = null) {
    if (!token || ban) return;
    onBao(null);
    if (baiChon.length > 1) return setLoi("Chọn tối đa một bài.");
    setBan(true);
    setLoi(null);
    try {
      const b = await lsxGhepApi.ghep(token, {
        lsx_ids: leChon.map((d) => d.id), bai_ghep_id: baiChon[0]?.id ?? null, nguoi_phu_trach_id: nguoiId,
      });
      onBao(baiChon.length ? `Đã thêm ${leChon.length} lệnh vào ${b.ma}.` : `Đã ghép ${leChon.length} lệnh thành ${b.ma}.`);
      setHop(null);
      // Bài mới vẫn được tick để bấm Giao luôn.
      const moi = donViTam(b);
      setChon(new Map([[khoaDonVi(moi), moi]]));
      void nap();
      onDoi();
    } catch (e: unknown) {
      const nguoi = nguoiCanChon(e);
      if (nguoi) setHop({ nguoi });
      else setLoi(cauLoi(e));
    } finally {
      setBan(false);
    }
  }

  const rut = (b: DonViLsx, l: DonViLsx) => lam(async (t) => {
    const kq = await lsxGhepApi.rut(t, b.id, l.id);
    if (kq.da_tan) setChon((m) => new Map([...m].filter(([k]) => k !== khoaDonVi(b))));
    return kq.da_tan
      ? `Đã rút ${l.ma}. Bài ${kq.ma_bai} chỉ còn một lệnh nên đã tan.`
      : `Đã rút ${l.ma} khỏi ${kq.ma_bai}.`;
  });

  const taoLenh = () => lam(async (t) => {
    const kq = await lsxGhepApi.taoLenh(t, [...chonDon]);
    setChonDon(new Set());
    if (kq.hong.length) {
      const dau = kq.da_tao.length ? `Đã tạo ${kq.da_tao.length} lệnh. ` : "";
      throw new Error(`${dau}${kq.hong.length} dòng chưa tạo được: ${kq.hong[0].ly_do}`);
    }
    return `Đã tạo ${kq.da_tao.length} lệnh.`;
  });

  async function xoa() {
    const xong = await lam(async (t) => {
      for (const l of leChon) {
        await api.lsx.remove(t, l.id);
        setChon((m) => new Map([...m].filter(([k]) => k !== khoaDonVi(l))));
      }
      return `Đã xoá ${leChon.length} lệnh.`;
    });
    if (xong) boChon();
    setHop(null);
  }

  // Hộp chọn người phụ trách tự hiện lỗi của nó, không lặp ở dải đỏ sau hộp.
  const dangChonNguoi = hop != null && typeof hop === "object" && "nguoi" in hop;

  // ---------------------------------------------------------------- lưới
  const cotGoc = dangChuaCo ? COT_CHUA_CO_LENH : COT_THEO_TAB[tab];
  const luoi = useCauHinhLuoi(dangChuaCo ? "lsx-chua-co-lenh" : tab === "cho" ? "lsx-cho" : "lsx-lenh");
  const cotHien = luoi.rongHien(luoi.xep(cotGoc).filter((c) => !luoi.an.has(c.key)));
  const coTick = dangChuaCo ? canTao : canGiao || canGhep;
  const soCot = cotHien.length + (coTick ? 1 : 0);
  const dk = dangChuaCo ? dieuKien.chuaCo : dieuKien.chinh;
  const coLoc = ky.loai !== "tat_ca" || xem.q.trim() !== "" || xem.chip !== CHIP_MAC_DINH[tab]
    || dieuKien.chinh.some((d) => daAp(d, loc));
  const dangTai = dangChuaCo ? dongDon === null : dong === null;
  const soDong = dangChuaCo ? dongDon?.length ?? 0 : dong?.length ?? 0;

  const tickHet = dangChuaCo
    ? soDong > 0 && dongDon!.every((d) => chonDon.has(d.order_line_id))
    : soDong > 0 && dong!.every((d) => chon.has(khoaDonVi(d)));
  const bamTickHet = () => {
    if (dangChuaCo) {
      setChonDon(tickHet ? new Set() : new Set(dongDon!.map((d) => d.order_line_id)));
      return;
    }
    const m = new Map(chon);
    for (const d of dong ?? []) if (tickHet) m.delete(khoaDonVi(d)); else m.set(khoaDonVi(d), d);
    setChon(m);
  };
  const bamTick = (d: DonViLsx) => {
    const m = new Map(chon);
    if (!m.delete(khoaDonVi(d))) m.set(khoaDonVi(d), d);
    setChon(m);
  };
  const bamTickDon = (id: number) => {
    const s = new Set(chonDon);
    if (!s.delete(id)) s.add(id);
    setChonDon(s);
  };

  const oTick = (nhan: string, dang: boolean, bam: () => void) => (
    <td
      className="khsx-cot-tick"
      onClick={(e) => {
        e.stopPropagation();
        // Bấm trượt ra lề ô vẫn tính là tick, khỏi phải nhắm đúng ô vuông nhỏ.
        if (e.target === e.currentTarget) bam();
      }}
    >
      <input type="checkbox" className="khsx-tick" aria-label={nhan} checked={dang} onChange={bam} />
    </td>
  );

  function dongLenh(d: DonViLsx, bai?: DonViLsx): ReactNode {
    const laBai = d.loai === "bai";
    const mo = laBai && !gap.has(d.id);
    const dangTick = !bai && chon.has(khoaDonVi(d));
    const moDong = () => onMo({ loai: d.loai, id: d.id });
    return (
      <tr
        key={khoaDonVi(d)}
        className={`lds-dong${dangTick ? " is-tick" : ""}${laBai ? " gb-bai" : bai ? " gb-con" : ""}`}
        tabIndex={0}
        aria-label={`Mở ${laBai ? "bài ghép" : "lệnh"} ${d.ma}`}
        onClick={(e: MouseEvent<HTMLElement>) => {
          if (!(e.target as HTMLElement).closest("button, input")) moDong();
        }}
        onKeyDown={(e: KeyboardEvent) => {
          if (e.target !== e.currentTarget || (e.key !== "Enter" && e.key !== " ")) return;
          e.preventDefault();
          moDong();
        }}
      >
        {coTick && (bai ? <td className="khsx-cot-tick" /> : oTick(`Chọn ${d.ma}`, dangTick, () => bamTick(d)))}
        {cotHien.map((c) => (c.key !== "ma" ? <OLuoi key={c.key} cot={c} d={d} tab={tab} /> : (
          <td key={c.key}>
            <span className="gb-ma">
              {laBai && (
                <button
                  type="button"
                  className="gb-gap"
                  aria-expanded={mo}
                  aria-label={`${mo ? "Gập" : "Bung"} các lệnh của ${d.ma}`}
                  onClick={() => setGap((s) => {
                    const m = new Set(s);
                    if (!m.delete(d.id)) m.add(d.id);
                    return m;
                  })}
                >
                  {mo ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                </button>
              )}
              {!bai && d.chua_mo && <span className="khsx-cham-dong" aria-label="Mới giao cho bạn, chưa mở" />}
              <span>{d.ma}</span>
              {d.is_rush && <ChipGap />}
              {bai && canGhep && chuaPhatHanh(bai.trang_thai) && (
                <button type="button" className="khsx-xlink gb-rut" disabled={ban}
                  aria-label={`Rút ${d.ma} khỏi ${bai.ma}`} onClick={() => (bai.con.length > 2 ? void rut(bai, d) : setHop({ rut: [bai, d] }))}>
                  Rút
                </button>
              )}
            </span>
          </td>
        )))}
      </tr>
    );
  }

  // ---------------------------------------------------------------- thanh chọn
  const nut = (chu: string, bam: () => void, chinh = false) => (
    <button type="button" className={`khsx-bulk__btn khsx-bulk__btn--${chinh ? "pri" : "ghost"}`} disabled={ban} onClick={bam}>
      {chu}
    </button>
  );
  const soChon = dangChuaCo ? chonDon.size : soLenhCua(dsChon);
  const xoaDuoc = tab === "cho" && canXoa && leChon.length > 0 && baiChon.length === 0
    && leChon.every((d) => conNhap(d.trang_thai));
  const thanhChon = soChon > 0 && (
    <div className="khsx-bulk" role="region" aria-label={dangChuaCo ? "Dòng đơn đã chọn" : "Lệnh đã chọn"}>
      <span>Đã chọn {soChon} {dangChuaCo ? "dòng" : "lệnh"}</span>
      {nut("Bỏ chọn", boChon)}
      {dangChuaCo ? nut("Tạo lệnh", () => void taoLenh(), true) : (
        <>
          {xoaDuoc && nut("Xoá", () => setHop("xoa"))}
          {canGhep && dsChon.length > 1 && nut("Ghép", () => void ghep(), !canGiao)}
          {canGiao && nut("Giao", () => setHop("giao"), true)}
        </>
      )}
    </div>
  );

  const muc: MucLocNhanh[] = tab === "cho"
    ? [
        { key: "tat_ca", label: "Tất cả", count: dem.tat_ca },
        { key: "chua_giao", label: "Chưa giao", count: dem.chua_giao, mau: "cam" },
        { key: "da_giao", label: "Đã giao", count: dem.da_giao, mau: "xanh" },
        ...(dem[CHUA_CO] || dangChuaCo
          ? [{ key: CHUA_CO, label: "Chưa có lệnh", count: dem[CHUA_CO], mau: "do" as const }] : []),
      ]
    : [
        { key: "all", label: "Tất cả", count: dem.all },
        { key: "nhap,cho_bo_sung", label: "Nháp", count: (dem.nhap ?? 0) + (dem.cho_bo_sung ?? 0), mau: "slate" },
        { key: "san_sang", label: "Sẵn sàng", count: dem.san_sang, mau: "cyan" },
      ];
  const cuaToi = tab === "lenh" && user != null && loc.nguoi === user.id;

  const cauTrong = coLoc ? (
    <>
      Không có {dangChuaCo ? "dòng đơn" : "lệnh"} nào khớp điều kiện đang lọc.{" "}
      <button type="button" className="lds-lk" onClick={xoaLoc}>Xoá bộ lọc</button>
    </>
  ) : tab === "cho"
    ? "Không có lệnh nào chờ tiếp nhận. Đơn chuyển xuống sản xuất thì lệnh tự hiện ở đây, không cần tải lại trang."
    : "Chưa có lệnh nào giao cho người trong phạm vi của bạn. Lệnh vừa giao tự hiện ở đây.";

  return (
    <>
      {((loi && !dangChonNguoi) || (loiNap && !dangTai)) && (
        <div className="banner banner--error gb-bao" role="alert">
          <span>{loi ?? loiNap}</span>
          {loi
            ? <button type="button" className="khsx-xlink" onClick={() => setLoi(null)}>Đóng</button>
            : <button type="button" className="khsx-xlink" onClick={() => void nap()}>Tải lại</button>}
        </div>
      )}
      <section className="lds-loc">
        <div className="khsx-loc-hang khsx-loc-hang--trai">
          <LocNhanhTrangThai muc={muc} dang={xem.chip} onChon={doiChip} />
          {tab === "lenh" && user && (
            <div className="lds-flt" role="group" aria-label="Lọc theo người phụ trách">
              <button type="button" aria-pressed={cuaToi} className={cuaToi ? "on" : ""}
                onClick={() => doiLoc({ ky, loc: { ...loc, nguoi: cuaToi ? undefined : user.id } })}>
                <span>Của tôi</span>
              </button>
            </div>
          )}
          {thanhChon}
        </div>
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={xem.q} onChange={(q) => doiXem({ q })} placeholder="Tìm mã lệnh, mã đơn, tên sản phẩm"
            ariaLabel="Tìm lệnh sản xuất" maxLength={100} />
          <ThanhLoc ky={ky} moc={MOC_LENH_KHSX} onKy={(k) => doiLoc({ ky: k, loc })}
            dieuKien={dk} loc={loc} onLoc={(l) => doiLoc({ ky, loc: l })} />
          <ChonCot cot={cotGoc} {...luoi.chonCot} />
        </div>
      </section>
      <div className="lds-sheet">
        {/* Cột tick đứng trước mã: ghim thêm một cột, không thì mã trượt xuống dưới cột tick. */}
        <CuonLuoi ghim={luoi.soGhim(cotHien) + (coTick ? 1 : 0)}>
          <table className="lds-g" style={{ minWidth: rongLuoi(cotHien) + (coTick ? 36 : 0) }}>
            <caption className="sr-only">
              {dangChuaCo ? "Dòng đơn đã xuống sản xuất mà chưa có lệnh" : "Danh sách lệnh sản xuất và bài ghép"}
            </caption>
            <colgroup>
              {coTick && <col style={{ width: 36 }} />}
              {cotHien.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
            </colgroup>
            <thead>
              <tr>
                {coTick && (
                  <th className="khsx-cot-tick">
                    <input type="checkbox" className="khsx-tick" checked={tickHet} disabled={soDong === 0}
                      aria-label={`Chọn mọi ${dangChuaCo ? "dòng" : "lệnh"} của trang này`} onChange={bamTickHet} />
                  </th>
                )}
                {cotHien.map((c) => (
                  <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{luoi.keo(c.key)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {dangTai && loiNap ? (
                <tr>
                  <td colSpan={soCot} className="lds-trong">
                    <span role="alert" className="lds-do">{loiNap}</span>{" "}
                    <button type="button" className="lds-lk" onClick={() => void nap()}>Thử lại</button>
                  </td>
                </tr>
              ) : dangTai ? (
                <EmptyRow colSpan={soCot} trangThai="dang-tai" />
              ) : soDong === 0 ? (
                <tr><td colSpan={soCot} className="lds-trong">{cauTrong}</td></tr>
              ) : dangChuaCo ? (
                dongDon!.map((d) => (
                  <tr key={d.order_line_id} className={chonDon.has(d.order_line_id) ? "is-tick" : undefined}>
                    {coTick && oTick(`Chọn ${d.ten} của đơn ${d.order_no}`, chonDon.has(d.order_line_id),
                      () => bamTickDon(d.order_line_id))}
                    {cotHien.map((c) => <OChuaCoLenh key={c.key} cot={c} d={d} />)}
                  </tr>
                ))
              ) : (
                dong!.flatMap((d) => [
                  dongLenh(d),
                  ...(d.loai === "bai" && !gap.has(d.id) ? d.con.map((c) => dongLenh(c, d)) : []),
                ])
              )}
            </tbody>
          </table>
        </CuonLuoi>
        {tong > 0 && (
          <PhanTrangDayDu trang={xem.trang} size={size} tong={tong} soDong={soDong}
            onTrang={(p) => onXem({ ...xem, trang: p })} onSize={onSize} loading={dangTai}
            donVi={dangChuaCo ? "dòng đơn" : "bài và lệnh"} ariaLabel="Phân trang lệnh sản xuất" />
        )}
      </div>

      {hop === "giao" && (
        <HopGiaoLenh
          chon={dsChon}
          onDong={() => setHop(null)}
          onXong={(kq) => {
            setHop(null);
            const n = soLenhCua(dsChon);
            boChon();
            onBao(kq.da_giao.length + kq.giao_lai.length > 0
              ? `Đã giao ${n} lệnh cho ${kq.nguoi_nhan_ten}.` : `Các lệnh đã ở chỗ ${kq.nguoi_nhan_ten}.`);
            void nap();
            onDoi();
          }}
        />
      )}
      {hop === "xoa" && (
        <ConfirmDialog
          open
          danger
          title={leChon.length === 1 ? `Xoá lệnh ${leChon[0].ma}?` : `Xoá ${leChon.length} lệnh?`}
          message="Lệnh bị xoá không khôi phục được. Dòng đơn quay về Chưa có lệnh, tạo lại lúc nào cũng được."
          confirmLabel="Xoá"
          cancelLabel="Thôi"
          busy={ban}
          onConfirm={() => void xoa()}
          onCancel={() => setHop(null)}
        />
      )}
      {hop && typeof hop === "object" && "rut" in hop && (
        <ConfirmDialog
          open
          title={`Rút ${hop.rut[1].ma} khỏi ${hop.rut[0].ma}?`}
          message={`Bài chỉ có hai lệnh nên rút là tan bài: số ${chuCon()} trên tờ, công đoạn làm chung, vật tư và khuôn đã khai cho ${hop.rut[0].ma} sẽ mất.`}
          confirmLabel="Rút và tan bài"
          cancelLabel="Thôi"
          busy={ban}
          onConfirm={() => void rut(...hop.rut).then(() => setHop(null))}
          onCancel={() => setHop(null)}
        />
      )}
      {hop && typeof hop === "object" && "nguoi" in hop && (
        <HopGhepLenh nguoi={hop.nguoi} soLenh={leChon.length} maBai={baiChon[0]?.ma ?? null} ban={ban} loi={loi}
          onGhep={(id) => void ghep(id)}
          onDong={() => {
            setHop(null);
            setLoi(null);
          }} />
      )}
    </>
  );
}
