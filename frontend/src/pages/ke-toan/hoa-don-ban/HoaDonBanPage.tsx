/** Màn HÓA ĐƠN BÁN (chứng từ bán, 04/12/2026) — phương án A của docs/mockups/hoa-don-ban-mua-3-phuong-an.html.
 *
 *  Khuôn trang như Phiếu thu: đầu trang (tiêu đề, nút "Đã giao chưa ghi" có chấm, nút "Ghi chứng từ bán")
 *  → ô tìm + thanh lọc chung `ThanhLoc` (kỳ theo Ngày chứng từ / Ngày hóa đơn / Ngày ghi + điều kiện) + nút
 *  Cột → lưới đặc + chân phân trang đầy đủ. Bấm dòng mở ngăn chi tiết, nút ghi mở ngăn ghi.
 *  Lọc, đếm, phân trang ở MÁY CHỦ; kỳ và bộ lọc ghi lên URL.
 *
 *  Hàng lọc nhanh trạng thái có chấm màu nằm trên ô tìm (như Phiếu thu); cuối bảng có dòng Cộng và gợi ý phím.
 *
 *  Mở từ Tiến độ đơn, Công nợ phải thu hay Quy trình kinh doanh thì có `locDon`: lọc sẵn theo đơn, kỳ để
 *  Tất cả, viên thuốc "Đơn …" ngay dưới thanh công cụ có nút ✕ bỏ lọc. */
import { Plus, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  ApiError, api, type HoaDonBan, type HoaDonBanFacets, type HoaDonBanHangCho,
} from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { useCan } from "../../../auth/permissions";
import type { NavigateFn } from "../../../components/AppShell";
import { Button } from "../../../components/Button";
import { ChonCot, LocNhanhTrangThai, OTim, useCauHinhLuoi, type MucLocNhanh } from "../../../components/LuoiDs";
import type { KhachDaChon } from "../../../components/ChonKhachHang";
import { DaiViec, NutTraViec, useViecTrenPhieu } from "../../../components/phan-viec/DaiViec";
import { nhacHopThu } from "../../../lib/demHopThu";
import { ThanhLoc } from "../../thanh-loc/ThanhLoc";
import { GoiYPhim } from "../shared/BangPhieu";
import { useKyKeToan } from "../shared/kyKeToan";
import { useTimTre, useTrangTheoKhoa } from "../shared/trangPhieu";
import { docThamSoMan, useDongBoUrl } from "../shared/urlMan";
import { BangHoaDonBan, COT_HDB, MAU_TT } from "./BangHoaDonBan";
import { HangCho } from "./HangCho";
import {
  LOC_HDB_TRONG, MAN, MOC_HDB, NHAN_TRANG_THAI, dieuKienHDB, locLenUrl, locTuUrl, soDieuKien, thamSoLoc, type LocHDB,
} from "./loc";
import { NganChiTiet } from "./NganChiTiet";
import { NganGhi } from "./NganGhi";
import "../ke-toan.css";
import "../shared/hoa-don-chung.css";
import "./hoa-don-ban.css";

const PAGE_SIZE = 25;

export function HoaDonBanPage({
  navigate,
  viecId = null,
  eventTick = 0,
  locDon = null,
  ghiKhach = null,
  moMa = null,
}: {
  navigate?: NavigateFn;
  /** Việc được giao đang làm: mở sẵn ngăn ghi cho đơn của việc. */
  viecId?: number | null;
  eventTick?: number;
  /** Liên thông: lọc sẵn theo đơn này, kỳ Tất cả. */
  locDon?: { id: number; ma: string | null } | null;
  /** Liên thông: mở ngăn ghi với khách này chọn sẵn (khách phải có trong hàng chờ). */
  ghiKhach?: number | null;
  /** Liên thông: mở ngăn chi tiết của hoá đơn có mã này. */
  moMa?: string | null;
}) {
  const { token, user } = useAuth();
  const can = useCan();
  const coGhi = can("hoa_don_ban", "create");
  const coSua = can("hoa_don_ban", "update");
  const coHuy = can("hoa_don_ban", "cancel");

  const [ky, setKy] = useKyKeToan(MAN, MOC_HDB, MOC_HDB[0][0], "thang");
  const [dauUrl] = useState(() => locTuUrl(docThamSoMan(MAN)));
  const [loc, setLoc] = useState<LocHDB>(() => ({ ...dauUrl.loc, don: locDon?.id ?? dauUrl.loc.don }));
  const { tim, setTim, timTre, datCaHai: datTim } = useTimTre(dauUrl.tim);
  useDongBoUrl(MAN, locLenUrl(loc, timTre));
  const [donMa, setDonMa] = useState<string | null>(locDon?.ma ?? null);
  // Mở qua liên kết: chờ kỳ về Tất cả rồi mới tải, kẻo gọi trước một lần với kỳ tháng.
  const [san, setSan] = useState(locDon == null);
  const [size, setSize] = useState(PAGE_SIZE);
  const { trang, datTrang } = useTrangTheoKhoa(JSON.stringify([loc, timTre, ky, size]));

  const [rows, setRows] = useState<HoaDonBan[]>([]);
  const [tong, setTong] = useState(0);
  /** Tổng thanh toán của mọi chứng từ còn hiệu lực khớp bộ lọc (máy chủ cộng); null = chưa có. */
  const [tongTien, setTongTien] = useState<number | null>(null);
  const [facets, setFacets] = useState<HoaDonBanFacets | null>(null);
  const [loading, setLoading] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [mo, setMo] = useState<HoaDonBan | null>(null);
  const [moGhi, setMoGhi] = useState<{ khach: KhachDaChon | null; donViec?: number } | null>(null);
  const [moHangCho, setMoHangCho] = useState(false);
  const [hangCho, setHangCho] = useState<HoaDonBanHangCho[] | null>(null);
  const [loiHangCho, setLoiHangCho] = useState<string | null>(null);

  // Liên kết từ màn khác (lần đầu và mỗi lần bấm lại): lọc theo đơn, kỳ Tất cả.
  const kyRef = useRef(ky);
  kyRef.current = ky;
  useEffect(() => {
    if (!locDon) return;
    setLoc((l) => ({ ...l, don: locDon.id }));
    setDonMa(locDon.ma);
    setKy({ loai: "tat_ca", moc: kyRef.current.moc });
    setSan(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locDon?.id]);

  // Chỉ có id đơn (từ Công nợ phải thu): đọc mã đơn cho dải lọc; không đọc được thì dải ghi "Đơn này".
  useEffect(() => {
    if (!token || loc.don == null || donMa != null) return;
    let conHieuLuc = true;
    api.orders.get(token, loc.don)
      .then((o) => conHieuLuc && setDonMa(o.order_no))
      .catch(() => undefined);
    return () => {
      conHieuLuc = false;
    };
  }, [token, loc.don, donMa]);

  // Liên thông: bấm mã hoá đơn ở Công nợ / Phiếu thu, chi ⇒ mở thẳng ngăn của hoá đơn đó, không phụ
  // thuộc kỳ và bộ lọc đang đặt.
  useEffect(() => {
    if (!token || !moMa) return;
    let conHieuLuc = true;
    api.hoaDonBan.danhSach(token, { q: moMa, page: 1, size: 25 })
      .then((r) => {
        const hd = r.items.find((x) => x.ma === moMa);
        if (conHieuLuc && hd) setMo(hd);
      })
      .catch((e) => conHieuLuc && setLoi(e instanceof ApiError ? e.message : "Không mở được hóa đơn bán."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, moMa]);

  const lanTai = useRef(0);
  const load = useCallback(() => {
    if (!token || !san) return;
    const lan = ++lanTai.current;
    setLoading(true);
    api.hoaDonBan.danhSach(token, { ...thamSoLoc(loc, timTre, ky), page: trang, size })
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
        setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách hóa đơn bán.");
      })
      .finally(() => {
        if (lan === lanTai.current) setLoading(false);
      });
  }, [token, san, loc, timTre, ky, trang, size]);
  useEffect(() => {
    load();
  }, [load]);

  const taiHangCho = useCallback(() => {
    if (!token) return;
    api.hoaDonBan.hangCho(token)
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

  // Mở ngăn ghi từ liên kết có khách: khách phải đang nằm trong hàng chờ để biết tên.
  const daMoKhach = useRef<number | null>(null);
  useEffect(() => {
    if (ghiKhach == null || !coGhi || !hangCho || daMoKhach.current === ghiKhach) return;
    const k = hangCho.find((x) => x.customer_id === ghiKhach);
    if (!k) return;
    daMoKhach.current = ghiKhach;
    setMoGhi({ khach: { id: k.customer_id, name: k.customer_name } });
  }, [ghiKhach, coGhi, hangCho]);

  // Mở từ việc được giao: khách của đơn chọn sẵn, chỉ lượt của đơn đó được tích.
  const viec = useViecTrenPhieu(token, MAN, viecId);
  const daLapViec = useRef<number | null>(null);
  const duViec = viec.du;
  useEffect(() => {
    if (!duViec || daLapViec.current === duViec.item.id) return;
    const { item, actions, duong } = duViec;
    const khachId = duong.source.customerId;
    if (item.source.type !== "don_hang_ban" || item.status !== "assigned" || !actions.create || khachId == null) return;
    daLapViec.current = item.id;
    setMoGhi({ khach: { id: khachId, name: item.summary.party ?? "" }, donViec: item.source.id });
  }, [duViec]);
  const trongNgan = moGhi?.donViec != null;
  const daiViec = <DaiViec viec={viec} toiId={user?.id ?? null} onMo={navigate} />;
  const roiViec = () => {
    setMoGhi(null);
    viec.bo();
    navigate?.("cong-viec");
  };
  const dongGhi = () => {
    if (trongNgan) viec.bo();
    setMoGhi(null);
  };

  const luoi = useCauHinhLuoi(MAN);
  const cotHien = luoi.rongHien(luoi.xep(COT_HDB).filter((c) => !luoi.an.has(c.key)));
  const dieuKien = useMemo(() => dieuKienHDB(facets), [facets]);
  const coLoc = !!timTre.trim() || soDieuKien(loc) > 0;
  const boLoc = () => {
    setLoc(LOC_HDB_TRONG);
    setDonMa(null);
    datTim("");
  };

  const viTri = mo ? rows.findIndex((r) => r.id === mo.id) : -1;
  const len = viTri > 0 ? () => setMo(rows[viTri - 1]) : undefined;
  const xuong = viTri >= 0 && viTri < rows.length - 1 ? () => setMo(rows[viTri + 1]) : undefined;

  const soChoGhi = hangCho?.length ?? 0;

  // Hàng lọc nhanh trạng thái: số đếm lấy từ `facets` (đếm với mọi bộ lọc khác trừ trạng thái).
  const dem = facets?.trang_thai;
  const muc = useMemo<MucLocNhanh[]>(() => [
    { key: "tat_ca", label: "Tất cả", count: dem ? Object.values(dem).reduce((t, n) => t + n, 0) : undefined },
    ...(["issued", "replaced", "cancelled"] as const).map((k) => ({
      key: k, label: NHAN_TRANG_THAI[k], mau: MAU_TT[k], count: dem?.[k],
    })),
  ], [dem]);
  // Số chứng từ còn hiệu lực khớp `tongTien`: đang lọc trạng thái khác "còn hiệu lực" thì không có dòng nào để cộng.
  const soHieuLuc = loc.trang_thai && loc.trang_thai !== "issued" ? 0 : dem?.issued ?? null;

  return (
    <main className="kt-trang lds">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Hóa đơn bán</h1>
        <div className="lds-dau__nut">
          <Button variant="secondary" onClick={() => setMoHangCho(true)}
            title="Lượt khách đã nhận mà chưa ghi chứng từ bán">
            {soChoGhi > 0 && <i className="lds-dot lds-dot--cham" aria-hidden="true" />}
            Đã giao chưa ghi chứng từ
          </Button>
          {coGhi && (
            <Button variant="accent" onClick={() => setMoGhi({ khach: null })}>
              <Plus size={15} aria-hidden="true" /> Ghi chứng từ bán
            </Button>
          )}
        </div>
      </header>

      {!trongNgan && (viec.du || viec.loi) && daiViec}

      <section className="lds-loc">
        <LocNhanhTrangThai muc={muc} dang={loc.trang_thai ?? "tat_ca"}
          onChon={(k) => setLoc((l) => ({ ...l, trang_thai: k === "tat_ca" ? undefined : (k as LocHDB["trang_thai"]) }))} />
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={tim} onChange={setTim} placeholder="Tìm mã, khách, số hóa đơn, đơn…" ariaLabel="Tìm hóa đơn bán" />
          <ThanhLoc ky={ky} moc={MOC_HDB} onKy={setKy} dieuKien={dieuKien} loc={loc} onLoc={setLoc} />
          <ChonCot cot={COT_HDB} {...luoi.chonCot} />
        </div>
      </section>

      {loc.don != null && (
        <div className="hdb-loc-don" role="status">
          <span className="hdb-loc-don__the" title="Đang xem hóa đơn của riêng đơn này. Bấm ✕ để xem cả kỳ đang chọn.">
            <span className="hdb-loc-don__nhan">Đơn</span>
            {donMa ?? "này"}
            <button type="button" aria-label="Bỏ lọc theo đơn" title="Bỏ lọc theo đơn"
              onClick={() => {
                setLoc((l) => ({ ...l, don: undefined }));
                setDonMa(null);
              }}>
              <X size={13} aria-hidden="true" />
            </button>
          </span>
        </div>
      )}

      <BangHoaDonBan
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
        onGhi={coGhi ? () => setMoGhi({ khach: null }) : undefined}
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
          quyen={{ sua: coSua, huy: coHuy, tao: coGhi }}
          chuyenSang={setMo}
          len={len}
          xuong={xuong}
          onDong={() => setMo(null)}
          onDoi={() => {
            load();
            taiHangCho();
          }}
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
            setMoGhi({ khach: { id: k.customer_id, name: k.customer_name } });
          }}
        />
      )}
      {moGhi && (
        <NganGhi
          khachSan={moGhi.khach}
          donSan={moGhi.donViec}
          dauPhieu={trongNgan ? daiViec : null}
          nutTra={trongNgan && token ? <NutTraViec token={token} viec={viec} onXong={roiViec} /> : null}
          onDong={dongGhi}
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
