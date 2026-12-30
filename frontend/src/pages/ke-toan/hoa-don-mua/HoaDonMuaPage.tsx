/** Màn HÓA ĐƠN MUA (hóa đơn của nhà cung cấp, 04/12/2026) — cùng khuôn Hóa đơn bán.
 *
 *  Đầu trang (tiêu đề, nút "Ghi hóa đơn mua") → ô tìm + thanh lọc chung `ThanhLoc` (kỳ theo Ngày hóa đơn /
 *  Ngày ghi + nhà cung cấp, trạng thái, lệch so với dòng) + nút Cột → lưới đặc + chân phân trang đầy đủ.
 *  Bấm dòng mở ngăn chi tiết, nút ghi mở ngăn ghi một màn. Lọc, đếm, phân trang ở MÁY CHỦ; kỳ và bộ lọc
 *  ghi lên URL. Sự kiện `purchase_invoice_changed` (qua `eventTick`) làm bảng và ngăn tự nạp lại. */
import { Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError, api, type HoaDonMua, type HoaDonMuaFacets, type HoaDonMuaHangCho } from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { useCan } from "../../../auth/permissions";
import type { NavigateFn } from "../../../components/AppShell";
import { Button } from "../../../components/Button";
import { DaiViec, NutTraViec, useViecTrenPhieu } from "../../../components/phan-viec/DaiViec";
import { nhacHopThu } from "../../../lib/demHopThu";
import { ChonCot, LocNhanhTrangThai, OTim, useCauHinhLuoi, type MucLocNhanh } from "../../../components/LuoiDs";
import { ThanhLoc } from "../../thanh-loc/ThanhLoc";
import { GoiYPhim } from "../shared/BangPhieu";
import { useKyKeToan } from "../shared/kyKeToan";
import { useTimTre, useTrangTheoKhoa } from "../shared/trangPhieu";
import { docThamSoMan, useDongBoUrl } from "../shared/urlMan";
import { BangHoaDonMua, COT_HDM, MAU_TT } from "./BangHoaDonMua";
import {
  LOC_HDM_TRONG, MAN, MOC_HDM, NHAN_TRANG_THAI, dieuKienHDM, locLenUrl, locTuUrl, soDieuKien, thamSoLoc, type LocHDM,
} from "./loc";
import type { NccDaChon } from "./ChonNcc";
import { HangCho } from "./HangCho";
import { NganChiTiet } from "./NganChiTiet";
import { NganGhi } from "./NganGhi";
import "../ke-toan.css";
import "../shared/hoa-don-chung.css";
import "./hoa-don-mua.css";

const PAGE_SIZE = 25;

export function HoaDonMuaPage({ navigate, eventTick = 0, moMa = null, viecId = null }: {
  navigate?: NavigateFn;
  /** Mở từ việc "Ghi hóa đơn mua" được giao. */
  viecId?: number | null;
  eventTick?: number;
  /** Liên thông: mở ngăn chi tiết của hoá đơn có mã này. */
  moMa?: string | null;
}) {
  const { token, user } = useAuth();
  const can = useCan();
  const coGhi = can("hoa_don_mua", "create");
  const coSua = can("hoa_don_mua", "update");
  const coHuy = can("hoa_don_mua", "cancel");

  const [ky, setKy] = useKyKeToan(MAN, MOC_HDM, MOC_HDM[0][0], "thang");
  const [dauUrl] = useState(() => locTuUrl(docThamSoMan(MAN)));
  const [loc, setLoc] = useState<LocHDM>(dauUrl.loc);
  const { tim, setTim, timTre, datCaHai: datTim } = useTimTre(dauUrl.tim);
  useDongBoUrl(MAN, locLenUrl(loc, timTre));
  const [size, setSize] = useState(PAGE_SIZE);
  const { trang, datTrang } = useTrangTheoKhoa(JSON.stringify([loc, timTre, ky, size]));

  const [rows, setRows] = useState<HoaDonMua[]>([]);
  const [tong, setTong] = useState(0);
  /** Tổng thanh toán của mọi hóa đơn còn hiệu lực khớp bộ lọc (máy chủ cộng); null = chưa có. */
  const [tongTien, setTongTien] = useState<number | null>(null);
  const [facets, setFacets] = useState<HoaDonMuaFacets | null>(null);
  const [loading, setLoading] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [mo, setMo] = useState<HoaDonMua | null>(null);
  /** Ngăn ghi: `sua` có = đang sửa hóa đơn đó (đã nạp đủ dòng), không có = ghi mới. */
  const [moGhi, setMoGhi] = useState<{ sua: HoaDonMua | null; ncc?: NccDaChon | null; dotViec?: number } | null>(null);
  const [moHangCho, setMoHangCho] = useState(false);
  const [hangCho, setHangCho] = useState<HoaDonMuaHangCho[] | null>(null);
  const [loiHangCho, setLoiHangCho] = useState<string | null>(null);

  // Liên thông: bấm mã hoá đơn ở Công nợ / Phiếu thu, chi ⇒ mở thẳng ngăn của hoá đơn đó, không phụ
  // thuộc kỳ và bộ lọc đang đặt.
  useEffect(() => {
    if (!token || !moMa) return;
    let conHieuLuc = true;
    api.hoaDonMua.danhSach(token, { q: moMa, page: 1, size: 25 })
      .then((r) => {
        const hd = r.items.find((x) => x.ma === moMa);
        if (conHieuLuc && hd) setMo(hd);
      })
      .catch((e) => conHieuLuc && setLoi(e instanceof ApiError ? e.message : "Không mở được hóa đơn mua."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, moMa]);

  const lanTai = useRef(0);
  const load = useCallback(() => {
    if (!token) return;
    const lan = ++lanTai.current;
    setLoading(true);
    api.hoaDonMua.danhSach(token, { ...thamSoLoc(loc, timTre, ky), page: trang, size })
      .then((r) => {
        if (lan !== lanTai.current) return;
        setRows(r.items);
        setTong(r.total);
        setTongTien(r.tong_tien ?? null);
        setFacets(r.facets);
        setLoi(null);
      })
      .catch((e) => {
        if (lan !== lanTai.current) return;
        setRows([]);
        setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách hóa đơn mua.");
      })
      .finally(() => {
        if (lan === lanTai.current) setLoading(false);
      });
  }, [token, loc, timTre, ky, trang, size]);
  useEffect(() => {
    load();
  }, [load]);

  const taiHangCho = useCallback(() => {
    if (!token) return;
    api.hoaDonMua.hangCho(token)
      .then((r) => {
        setHangCho(r);
        setLoiHangCho(null);
      })
      .catch((e) => setLoiHangCho(e instanceof ApiError ? e.message : "Không tải được hàng chờ."));
  }, [token]);
  useEffect(() => {
    taiHangCho();
  }, [taiHangCho]);

  // Sự kiện đẩy (SSE): bảng, hàng chờ và ngăn đang mở tự nạp lại. Bỏ giá trị lúc mở màn.
  const moiNhat = useRef({ load, taiHangCho });
  moiNhat.current = { load, taiHangCho };
  const tickDau = useRef(eventTick);
  useEffect(() => {
    if (eventTick === tickDau.current) return;
    tickDau.current = eventTick;
    moiNhat.current.load();
    moiNhat.current.taiHangCho();
  }, [eventTick]);

  // Mở từ việc được giao: nhà cung cấp của đợt chọn sẵn, chỉ dòng của đợt đó được tích.
  const viec = useViecTrenPhieu(token, MAN, viecId);
  const daLapViec = useRef<number | null>(null);
  const duViec = viec.du;
  useEffect(() => {
    if (!duViec || daLapViec.current === duViec.item.id) return;
    const { item, actions, duong } = duViec;
    const nccId = duong.source.supplierId;
    if (item.source.type !== "dot_nhan_hang" || item.status !== "assigned" || !actions.create || nccId == null) return;
    daLapViec.current = item.id;
    setMoGhi({ sua: null, ncc: { id: nccId, name: item.summary.party ?? "" }, dotViec: item.source.id });
  }, [duViec]);
  const trongNgan = moGhi?.dotViec != null;
  const daiViec = <DaiViec viec={viec} toiId={user?.id ?? null} onMo={navigate} />;
  const roiViec = () => {
    setMoGhi(null);
    viec.bo();
    navigate?.("cong-viec");
  };

  const luoi = useCauHinhLuoi(MAN);
  const cotHien = luoi.rongHien(luoi.xep(COT_HDM).filter((c) => !luoi.an.has(c.key)));
  const dieuKien = useMemo(() => dieuKienHDM(facets), [facets]);
  const coLoc = !!timTre.trim() || soDieuKien(loc) > 0;
  const boLoc = () => {
    setLoc(LOC_HDM_TRONG);
    datTim("");
  };

  // Hàng lọc nhanh trạng thái: số đếm lấy từ `facets` (đếm với mọi bộ lọc khác trừ trạng thái).
  const dem = facets?.trang_thai;
  const muc = useMemo<MucLocNhanh[]>(() => [
    { key: "tat_ca", label: "Tất cả", count: dem ? Object.values(dem).reduce((t, n) => t + n, 0) : undefined },
    ...(["issued", "cancelled"] as const).map((k) => ({
      key: k, label: NHAN_TRANG_THAI[k], mau: MAU_TT[k], count: dem?.[k],
    })),
  ], [dem]);
  // Số hóa đơn còn hiệu lực khớp `tongTien`: đang lọc trạng thái Hủy thì không có dòng nào để cộng.
  const soHieuLuc = loc.trang_thai && loc.trang_thai !== "issued" ? 0 : dem?.issued ?? null;

  const viTri = mo ? rows.findIndex((r) => r.id === mo.id) : -1;
  const len = viTri > 0 ? () => setMo(rows[viTri - 1]) : undefined;
  const xuong = viTri >= 0 && viTri < rows.length - 1 ? () => setMo(rows[viTri + 1]) : undefined;

  return (
    <main className="kt-trang lds">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Hóa đơn mua</h1>
        <div className="lds-dau__nut">
          <Button variant="secondary" onClick={() => setMoHangCho(true)}
            title="Đợt giao đã nhận mà chưa ghi hóa đơn mua">
            {(hangCho?.length ?? 0) > 0 && <i className="lds-dot lds-dot--cham" aria-hidden="true" />}
            Đã nhận chưa có hóa đơn
          </Button>
          {coGhi && (
            <Button variant="accent" onClick={() => setMoGhi({ sua: null })}>
              <Plus size={15} aria-hidden="true" /> Ghi hóa đơn mua
            </Button>
          )}
        </div>
      </header>

      {!trongNgan && (viec.du || viec.loi) && daiViec}

      <section className="lds-loc">
        <LocNhanhTrangThai muc={muc} dang={loc.trang_thai ?? "tat_ca"}
          onChon={(k) => setLoc((l) => ({ ...l, trang_thai: k === "tat_ca" ? undefined : (k as LocHDM["trang_thai"]) }))} />
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={tim} onChange={setTim} placeholder="Tìm mã, nhà cung cấp, số hóa đơn…" ariaLabel="Tìm hóa đơn mua" />
          <ThanhLoc ky={ky} moc={MOC_HDM} onKy={setKy} dieuKien={dieuKien} loc={loc} onLoc={setLoc} />
          <ChonCot cot={COT_HDM} {...luoi.chonCot} />
        </div>
      </section>

      <BangHoaDonMua
        cot={cotHien}
        luoi={luoi}
        rows={rows}
        loading={loading}
        loi={loi}
        onTaiLai={load}
        dangXem={mo?.id ?? null}
        onMo={(id) => setMo(rows.find((r) => r.id === id) ?? null)}
        coLoc={coLoc}
        onBoLoc={boLoc}
        onGhi={coGhi ? () => setMoGhi({ sua: null }) : undefined}
        trang={trang}
        size={size}
        tong={tong}
        onTrang={datTrang}
        onSize={setSize}
        tongTien={tongTien}
        soHieuLuc={soHieuLuc}
      />
      <GoiYPhim />

      {mo && (
        <NganChiTiet
          dau={mo}
          eventTick={eventTick}
          quyen={{ sua: coSua, huy: coHuy }}
          len={len}
          xuong={xuong}
          onDong={() => setMo(null)}
          onDoi={() => {
            load();
            taiHangCho();
          }}
          onSua={(hd) => setMoGhi({ sua: hd })}
        />
      )}
      {moHangCho && (
        <HangCho
          ds={hangCho}
          loi={loiHangCho}
          coGhi={coGhi}
          onDong={() => setMoHangCho(false)}
          onGhi={(k) => {
            setMoHangCho(false);
            setMoGhi({ sua: null, ncc: { id: k.supplier_id, name: k.supplier_name } });
          }}
        />
      )}
      {moGhi && (
        <NganGhi
          sua={moGhi.sua}
          nccSan={moGhi.ncc ?? null}
          dotSan={moGhi.dotViec}
          dauPhieu={trongNgan ? daiViec : null}
          nutTra={trongNgan && token ? <NutTraViec token={token} viec={viec} onXong={roiViec} /> : null}
          onDong={() => {
            if (trongNgan) viec.bo();
            setMoGhi(null);
          }}
          onDaGhi={(hd) => {
            if (trongNgan) nhacHopThu(); // dải trên đầu màn đọc lại: việc đã xong chưa
            setMoGhi(null);
            setMo(hd);
            load();
            taiHangCho();
          }}
        />
      )}
    </main>
  );
}
