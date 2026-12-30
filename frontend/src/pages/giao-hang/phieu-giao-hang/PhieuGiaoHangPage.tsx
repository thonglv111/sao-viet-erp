/** Màn PHIẾU GIAO HÀNG (docs/superpowers/specs/2026-12-24-phieu-giao-hang-design.md): tiêu đề → bốn tab có
 *  số và nút Đã hủy → ô tìm, thanh lọc chung, Cột, Xuất Excel → lưới đặc (điện thoại: mỗi phiếu một thẻ).
 *  Bấm dòng mở ngăn xem phiếu. Lọc, đếm, phân trang ở máy chủ. */
import { Download, EyeOff, Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError } from "../../../api/client";
import { phieuGiaoHangApi, type PhieuGiaoBoLoc, type PhieuGiaoDs } from "../../../api/phieuGiaoHang";
import { useCan, useTat } from "../../../auth/permissions";
import { useAuth } from "../../../auth/useAuth";
import type { NavigateFn } from "../../../components/AppShell";
import { Button } from "../../../components/Button";
import { ChonCot, LocNhanhTrangThai, OTim, useCauHinhLuoi } from "../../../components/LuoiDs";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { useKyKeToan } from "../../ke-toan/shared/kyKeToan";
import { useTimTre, useTrangTheoKhoa } from "../../ke-toan/shared/trangPhieu";
import { docThamSoMan, useDongBoUrl } from "../../ke-toan/shared/urlMan";
import { ThanhLoc } from "../../thanh-loc/ThanhLoc";
import { DaiViec, NutTraViec, useViecTrenPhieu } from "../../../components/phan-viec/DaiViec";
import { nhacHopThu } from "../../../lib/demHopThu";
import { BangPhieu, COT_PGH } from "./BangPhieu";
import {
  LOC_TRONG, MAN, MOC, NHAN_TAB, dieuKienPhieu, locLenUrl, locTuUrl, soDieuKien, thamSoLoc, type LocPhieuGiao,
} from "./loc";
import { NganLapPhieu } from "./NganLapPhieu";
import { NganPhieu } from "./NganPhieu";
import { useMoDon } from "./moDon";
import { TheDienThoai } from "./TheDienThoai";
import "../../ke-toan/ke-toan.css";
import "./phieu-giao.css";

const PAGE_SIZE = 25;

export function PhieuGiaoHangPage({ navigate, eventTick = 0, moPhieu, lapTuDon, navSeq, viecId }: {
  navigate?: NavigateFn;
  eventTick?: number;
  /** Ngăn đơn bán bấm sang: mở đúng phiếu, hoặc mở phiếu mới với đơn chọn sẵn. */
  moPhieu?: number;
  lapTuDon?: number;
  navSeq?: number;
  /** Mở từ việc được giao: form lập có dải việc và nút Trả lại việc. */
  viecId?: number | null;
}) {
  const { token, user } = useAuth();
  const viec = useViecTrenPhieu(token, MAN, viecId);
  const can = useCan();
  const coTien = can("phieu_giao_hang", "view_cost");
  const dienThoai = useLaDienThoai();

  const [ky, setKy] = useKyKeToan(MAN, MOC, "giao", "tat_ca");
  const [dauUrl] = useState(() => locTuUrl(docThamSoMan(MAN)));
  const [loc, setLoc] = useState<LocPhieuGiao>(dauUrl.loc);
  const { tim, setTim, timTre, datCaHai: datTim } = useTimTre(dauUrl.tim);
  useDongBoUrl(MAN, locLenUrl(loc, timTre));
  const [size, setSize] = useState(PAGE_SIZE);
  const { trang, datTrang } = useTrangTheoKhoa(JSON.stringify([loc, timTre, ky, size]));

  const [ds, setDs] = useState<PhieuGiaoDs | null>(null);
  const [boLoc, setBoLoc] = useState<PhieuGiaoBoLoc | null>(null);
  const [loading, setLoading] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [loiXuat, setLoiXuat] = useState<string | null>(null);
  const [dangXuat, setDangXuat] = useState(false);
  const [mo, setMo] = useState<number | null>(null);
  // Ngăn lập phiếu: `id` null là phiếu mới, có số là sửa phiếu Nháp hoặc Bị trả lại.
  const [lap, setLap] = useState<{ id: number | null; donId?: number } | null>(null);
  useEffect(() => {
    if (moPhieu != null) setMo(moPhieu);
    // Mở từ việc được giao thì chờ đọc việc: đơn có thể đã có phiếu nháp để làm tiếp.
    if (lapTuDon != null && !viecId) setLap({ id: null, donId: lapTuDon });
  }, [moPhieu, lapTuDon, viecId, navSeq]);
  // Đang làm một việc (cả khi tải lại trang): mở phiếu nháp của đơn nếu có, không thì phiếu mới.
  const viecMo = viec.du?.item.status === "assigned" ? viec.du.item : null;
  const daMoViec = useRef<number | null>(null);
  useEffect(() => {
    if (!viecMo || daMoViec.current === viecMo.id || viecMo.source.type !== "don_hang_ban") return;
    daMoViec.current = viecMo.id;
    const nhap = viecMo.summary.drafts?.[0];
    setLap(nhap ? { id: nhap.id } : { id: null, donId: viecMo.source.id });
  }, [viecMo]);
  // Phiếu đã tick để xuất. Giữ qua các trang; đổi bộ lọc thì bỏ, không để phiếu đang khuất còn được tick.
  const [chon, setChon] = useState<ReadonlySet<number>>(new Set());
  const khoaLoc = JSON.stringify([loc.tab, loc.da_huy, loc.khach, loc.kho, loc.lap, loc.tt, timTre, ky]);
  useEffect(() => setChon(new Set()), [khoaLoc]);
  const doiChon = (ids: number[], tick: boolean) =>
    setChon((cu) => {
      const moi = new Set(cu);
      for (const i of ids) {
        if (tick) moi.add(i);
        else moi.delete(i);
      }
      return moi;
    });

  const lanTai = useRef(0);
  const load = useCallback(() => {
    if (!token) return;
    const lan = ++lanTai.current;
    setLoading(true);
    phieuGiaoHangApi.danhSach(token, { ...thamSoLoc(loc, timTre, ky), trang, moi_trang: size })
      .then((r) => {
        if (lan !== lanTai.current) return;
        setDs(r);
        setLoi(null);
      })
      .catch((e) => {
        if (lan !== lanTai.current) return;
        setDs(null);
        setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách phiếu giao hàng.");
      })
      .finally(() => {
        if (lan === lanTai.current) setLoading(false);
      });
  }, [token, loc, timTre, ky, trang, size]);
  useEffect(() => {
    load();
  }, [load]);

  const taiBoLoc = useCallback(() => {
    if (!token) return;
    // Hỏng thì chỉ thiếu danh sách chọn trong bộ lọc, bảng vẫn chạy.
    phieuGiaoHangApi.boLoc(token).then(setBoLoc).catch(() => undefined);
  }, [token]);
  useEffect(() => {
    taiBoLoc();
  }, [taiBoLoc]);

  // Sự kiện đẩy (SSE): bảng, số trên tab tự nạp lại (ngăn đang mở nhận cùng `eventTick`).
  const moiNhat = useRef({ load, taiBoLoc });
  moiNhat.current = { load, taiBoLoc };
  const tickDau = useRef(eventTick);
  useEffect(() => {
    if (eventTick === tickDau.current) return;
    tickDau.current = eventTick;
    moiNhat.current.load();
    moiNhat.current.taiBoLoc();
  }, [eventTick]);

  async function xuatExcel() {
    if (!token || dangXuat) return;
    setDangXuat(true);
    setLoiXuat(null);
    try {
      const blob = await phieuGiaoHangApi.excel(token, thamSoLoc(loc, timTre, ky), dienThoai ? [] : [...chon]);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "phieu-giao-hang.xlsx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    } catch (e) {
      setLoiXuat(e instanceof ApiError ? e.message : "Xuất tệp thất bại.");
    } finally {
      setDangXuat(false);
    }
  }

  const nutHuy = (
    <button type="button" className={`lds-btn pgh-huy${loc.da_huy ? " is-on" : ""}`} aria-pressed={loc.da_huy}
      aria-label="Đã hủy" title="Đã hủy" onClick={() => setLoc((l) => ({ ...l, da_huy: !l.da_huy }))}>
      <EyeOff size={14} aria-hidden="true" /> {!dienThoai && "Đã hủy"}
    </button>
  );
  const chuXuat = dangXuat ? "Đang xuất…" : chon.size && !dienThoai ? `Xuất Excel ${chon.size} phiếu` : "Xuất Excel";

  const rows = ds?.items ?? [];
  const tong = ds?.tong ?? 0;
  const luoi = useCauHinhLuoi(MAN);
  const coCachGiao = !useTat()("giao_hang_hp");
  const cotDu = useMemo(() => COT_PGH.filter((c) => (coTien || !c.tien) && (coCachGiao || !c.hp)),
    [coTien, coCachGiao]);
  const cotHien = luoi.rongHien(luoi.xep(cotDu).filter((c) => !luoi.an.has(c.key)));
  const dieuKien = useMemo(() => dieuKienPhieu(boLoc), [boLoc]);
  const coLoc = !!timTre.trim() || soDieuKien(loc) > 0;
  const boHetLoc = () => {
    setLoc((l) => ({ ...LOC_TRONG, tab: l.tab }));
    datTim("");
  };

  const viTri = mo == null ? -1 : rows.findIndex((r) => r.id === mo);
  const len = viTri > 0 ? () => setMo(rows[viTri - 1].id) : undefined;
  const xuong = viTri >= 0 && viTri < rows.length - 1 ? () => setMo(rows[viTri + 1].id) : undefined;

  const moDon = useMoDon(navigate);

  return (
    <main className="kt-trang lds pgh-trang">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Phiếu giao hàng</h1>
        {can("phieu_giao_hang", "create") && (
          <span className="lds-dau__nut">
            <Button variant="accent" onClick={() => setLap({ id: null })}>
              <Plus size={15} aria-hidden="true" /> Phiếu mới
            </Button>
          </span>
        )}
      </header>

      <div className="pgh-tab">
        <LocNhanhTrangThai ariaLabel="Nhóm phiếu" dang={loc.tab}
          muc={NHAN_TAB.map(([key, label]) => ({ key, label, count: ds?.dem[key] }))}
          onChon={(k) => setLoc((l) => ({ ...l, tab: k as LocPhieuGiao["tab"] }))} />
        {!dienThoai && nutHuy}
      </div>

      <section className="lds-loc">
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={tim} onChange={setTim} placeholder="Tìm số phiếu, khách, đơn bán, yêu cầu kho" ariaLabel="Tìm phiếu giao hàng" />
          <ThanhLoc ky={ky} moc={MOC} onKy={setKy} dieuKien={dieuKien} loc={loc} onLoc={setLoc} />
          {!dienThoai && <ChonCot cot={cotDu} {...luoi.chonCot} />}
          {dienThoai && nutHuy}
          <button type="button" className={`lds-btn${dienThoai ? " pgh-nut-dt" : ""}`} onClick={() => void xuatExcel()}
            disabled={dangXuat} aria-label={chuXuat} title={chuXuat}>
            <Download size={14} aria-hidden="true" /> {!dienThoai && chuXuat}
          </button>
        </div>
      </section>
      {loiXuat && <p className="lds-do" role="alert">{loiXuat}</p>}

      {dienThoai ? (
        <TheDienThoai rows={rows} loading={loading} loi={loi} onTaiLai={load} homNay={loc.tab === "hom_nay"}
          onMo={setMo} coTien={coTien} trang={trang} size={size} tong={tong} onTrang={datTrang} onSize={setSize} />
      ) : (
        <BangPhieu cot={cotHien} luoi={luoi} rows={rows} loading={loading} loi={loi} onTaiLai={load} dangXem={mo}
          onMo={setMo} onMoDon={moDon} coLoc={coLoc} onBoLoc={boHetLoc}
          trang={trang} size={size} tong={tong} onTrang={datTrang} onSize={setSize}
          sapXep={loc.sx} onSapXep={(sx) => setLoc((l) => ({ ...l, sx }))} chon={chon} onChon={doiChon} />
      )}

      {mo != null && (
        <NganPhieu key={mo} id={mo} eventTick={eventTick} navigate={navigate} len={len} xuong={xuong}
          onDong={() => setMo(null)} onDoi={load}
          onSua={(id) => {
            setMo(null);
            setLap({ id });
          }} />
      )}
      {lap && (
        <NganLapPhieu id={lap.id} donId={lap.donId} navigate={navigate}
          dauViec={viec.viecId
            ? <DaiViec viec={viec} toiId={user?.id ?? null} onMo={navigate} /> : undefined}
          traViec={viec.viecId && token
            ? <NutTraViec token={token} viec={viec} onXong={() => { viec.bo(); setLap(null); }} /> : undefined}
          onDong={() => { viec.bo(); setLap(null); }}
          onXong={(id) => {
            if (viec.viecId) {
              nhacHopThu();
              viec.bo();
            }
            setLap(null);
            setMo(id);
            load();
            taiBoLoc();
          }} />
      )}
    </main>
  );
}
