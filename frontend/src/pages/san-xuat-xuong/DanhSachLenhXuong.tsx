// Danh sách lệnh của màn Sản xuất tại xưởng, theo chuẩn mọi danh sách bản ghi (15/12/2026): hàng lọc nhanh
// trạng thái kèm số, ô tìm, nút kỳ, nút Lọc (Trạng thái, Cần lo, Khách hàng, Công đoạn đang làm), nút Cột; lưới
// kéo rộng / ghim / ẩn / xếp cột; chân bảng phân trang. Tìm, lọc, đếm, cắt trang ở MÁY CHỦ.
import { useEffect, useState } from "react";
import { AlertTriangle, CircleDot, Users, Workflow } from "lucide-react";
import { ApiError } from "../../api/client";
import { sxxApi, type LenhXuongList, type LocLenhXuong, type TrangThaiLenhXuong } from "../../api/sanXuatXuong";
import { useTat } from "../../auth/permissions";
import { useAuth } from "../../auth/useAuth";
import { EmptyRow } from "../../components/EmptyState";
import {
  ChipTT, ChonCot, CuonLuoi, LocNhanhTrangThai, OTim, rongLuoi, useCauHinhLuoi, type CotLuoi, type MauTT,
} from "../../components/LuoiDs";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { ThanhLoc } from "../thanh-loc/ThanhLoc";
import { chuThanhId, idThanhChu } from "../thanh-loc/lua-chon";
import type { DieuKien, GiaTriDK } from "../thanh-loc/thanh-loc";
import { useDebounced } from "../../utils/useDebounced";
import { ngayDayDu } from "../loc-san-xuat/ngay";
import type { CanLo, ManXuong } from "./SanXuatXuongPage";

/** Mốc của kỳ: ngày tạo lệnh như mọi danh sách bản ghi, hạn giao khách là mốc thứ hai. */
export const MOC_XUONG: [string, string][] = [["tao", "Ngày tạo lệnh"], ["han_giao", "Hạn giao khách"]];

export const NHAN_TRANG_THAI: Record<TrangThaiLenhXuong, string> = {
  chua_bat_dau: "Chưa bắt đầu",
  dang_lam: "Đang làm",
  tam_dung: "Tạm dừng",
  hoan_thanh: "Hoàn thành",
};
const MAU_TRANG_THAI: Record<TrangThaiLenhXuong, MauTT> = {
  chua_bat_dau: "xam", dang_lam: "xanh", tam_dung: "vang", hoan_thanh: "la",
};
export const NHAN_VAT_TU: Record<string, string> = {
  chua_yeu_cau: "Chưa xin vật tư",
  cho_kho: "Chờ kho",
  kho_dang_soan: "Kho đang soạn",
  cap_thieu: "Kho cấp thiếu",
};
const NHAN_CAN_LO: Record<CanLo, string> = { ghi: "Có việc cần ghi", vt: "Chờ vật tư", kcs: "Lỗi KCS chờ xem", gui_kho: "Chưa gửi kho" };
/** Giá trị Cần lo của bản cài: không dùng KCS thì "Chưa gửi kho" thế chỗ "Lỗi KCS chờ xem". */
export const canLoCua = (boKcs: boolean): CanLo[] => (boKcs ? ["ghi", "vt", "gui_kho"] : ["ghi", "vt", "kcs"]);
const FACET_CAN_LO: Record<CanLo, string> = { ghi: "co_viec_can_ghi", vt: "cho_vat_tu", kcs: "loi_kcs_cho_xem", gui_kho: "chua_gui_kho" };

interface CotXx extends CotLuoi { w?: number; n?: boolean }
const COT: CotXx[] = [
  { key: "ma", label: "Mã lệnh", coDinh: true, w: 168 },
  { key: "tao", label: "Ngày tạo", w: 100 },
  { key: "sp", label: "Sản phẩm", w: 170 },
  { key: "khach", label: "Khách hàng", w: 150 },
  { key: "sl", label: "Số lượng", w: 90, n: true },
  { key: "han", label: "Hạn giao", w: 100 },
  { key: "buoc", label: "Bước đang làm", w: 160 },
  { key: "tt", label: "Trạng thái", w: 200 },
  { key: "vt", label: "Vật tư", w: 120 },
  { key: "gc", label: "Ghi chú", w: 150 },
];

function Dong({ cot, d, boKcs }: { cot: string; d: LenhXuongList["items"][number]; boKcs: boolean }) {
  switch (cot) {
    case "ma":
      return <td>{d.ma}{d.gap && <span className="sxx-the sxx-the--do">Gấp</span>}</td>;
    case "tao":
      return <td>{ngayDayDu(d.ngay_tao)}</td>;
    case "sp":
      return <td title={d.san_pham ?? undefined}>{d.san_pham}</td>;
    case "khach":
      return <td title={d.khach ?? undefined}>{d.khach ?? "—"}</td>;
    case "sl":
      return (
        <td className="n">
          {d.so_luong != null ? d.so_luong.toLocaleString("vi-VN") : "—"}
          {d.don_vi && <span className="lds-mu3"> {d.don_vi}</span>}
        </td>
      );
    case "han":
      return <td>{ngayDayDu(d.han_giao)}</td>;
    case "buoc":
      return (
        <td>
          {d.buoc_dang_lam ? (
            <>
              {d.buoc_dang_lam.ten && <span title={d.buoc_dang_lam.ten}>{d.buoc_dang_lam.ten}</span>}
              <span className="sxx-the">{d.buoc_dang_lam.vi_tri}</span>
            </>
          ) : <span className="lds-mu3">—</span>}
        </td>
      );
    case "tt":
      return (
        <td>
          <ChipTT mau={MAU_TRANG_THAI[d.trang_thai]}>{NHAN_TRANG_THAI[d.trang_thai]}</ChipTT>
          {d.loi_kcs_cho_xem && !boKcs && <span className="sxx-the sxx-the--do">Lỗi KCS</span>}
        </td>
      );
    case "vt":
      return (
        <td>
          {d.vat_tu_muc
            ? <ChipTT mau="cam">{NHAN_VAT_TU[d.vat_tu_muc] ?? "Chưa sẵn sàng"}</ChipTT>
            : <span className="lds-mu3">—</span>}
        </td>
      );
    case "gc":
      return <td title={d.ghi_chu ?? undefined}>{d.ghi_chu ?? <span className="lds-mu3">—</span>}</td>;
    default:
      return <td />;
  }
}

/** Điều kiện của nút Lọc. Trạng thái đọc / ghi thẳng `tt` (cũng là hàng lọc nhanh) nên không có khối riêng
 *  cạnh nút Lọc; Cần lo gộp ba chip nhanh cũ; Khách hàng và Công đoạn lấy giá trị kèm số từ máy chủ. */
export function dieuKienXuong(data: LenhXuongList | null, boKcs = false): DieuKien<ManXuong>[] {
  const f = data?.facets ?? {};
  const trangThai: GiaTriDK[] = (Object.keys(NHAN_TRANG_THAI) as TrangThaiLenhXuong[])
    .map((k) => ({ value: k, nhan: NHAN_TRANG_THAI[k], so: f[k] }));
  const canLo: GiaTriDK[] = canLoCua(boKcs)
    .map((k) => ({ value: k, nhan: NHAN_CAN_LO[k], so: f[FACET_CAN_LO[k]] }));
  return [
    {
      khoa: "tt", nhan: "Trạng thái", icon: CircleDot, kieu: "mot", giaTri: trangThai, anKhoi: true,
      doc: (l) => (l.tt.length === 1 ? l.tt[0] : undefined),
      ghi: (l, v) => ({ ...l, tt: v ? [v as TrangThaiLenhXuong] : [] }),
    },
    {
      khoa: "lo", nhan: "Cần lo", icon: AlertTriangle, kieu: "mot", giaTri: canLo,
      doc: (l) => l.lo,
      ghi: (l, v) => ({ ...l, lo: v as CanLo | undefined }),
    },
    {
      khoa: "khach", nhan: "Khách hàng", icon: Users, kieu: "mot", tim: true,
      giaTri: (data?.khach_loc ?? []).map((k) => ({ value: String(k.id), nhan: k.ten, so: k.so })),
      doc: (l) => idThanhChu(l.khach),
      ghi: (l, v) => ({ ...l, khach: chuThanhId(v) }),
    },
    {
      khoa: "buoc", nhan: "Công đoạn đang làm", icon: Workflow, kieu: "mot", tim: true,
      giaTri: (data?.buoc_loc ?? []).map((b) => ({ value: b.ten, nhan: b.ten, so: b.so })),
      doc: (l) => l.buoc,
      ghi: (l, v) => ({ ...l, buoc: v }),
    },
  ];
}

export function DanhSachLenhXuong({
  man, onMan, loc, eventTick, onMo,
}: {
  man: ManXuong;
  onMan: (m: ManXuong) => void;
  loc: LocLenhXuong;
  eventTick?: number;
  onMo: (id: number) => void;
}) {
  const { token } = useAuth();
  const boKcs = useTat()("kcs");
  const luoi = useCauHinhLuoi("san-xuat-xuong");
  const cotHien = luoi.rongHien(luoi.xep(COT).filter((c) => !luoi.an.has(c.key)));
  const [tim, setTim] = useState(man.q);
  const timCham = useDebounced(tim.trim());
  const [trang, setTrang] = useState(1);
  const [coTrang, setCoTrang] = useState(25);
  const [data, setData] = useState<LenhXuongList | null>(null);
  const [loading, setLoading] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [thuLai, setThuLai] = useState(0);

  // Ô tìm đã chờ gõ xong mới ghi vào bộ lọc (và URL).
  useEffect(() => {
    if (timCham !== man.q) onMan({ ...man, q: timCham });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [timCham]);
  const khoaLoc = JSON.stringify(loc);
  useEffect(() => { setTrang(1); }, [khoaLoc]);

  useEffect(() => {
    if (!token) return;
    let alive = true;
    setLoading(true);
    sxxApi.danhSach(token, loc, trang, coTrang)
      .then((r) => { if (alive) { setData(r); setLoi(null); } })
      .catch((e) => { if (alive) setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách lệnh."); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, trang, coTrang, khoaLoc, thuLai, eventTick]);

  const f = data?.facets ?? {};
  const dang = man.tt.length === 1 ? man.tt[0] : "tat_ca";
  const chonTrangThai = (k: string) => onMan({ ...man, tt: k === "tat_ca" ? [] : [k as TrangThaiLenhXuong] });
  const dieuKien = dieuKienXuong(data, boKcs);
  const coLoc = !!(man.q || man.tt.length || man.lo || man.khach != null || man.buoc || man.ky.loai !== "tat_ca");
  const xoaLoc = () => {
    setTim("");
    onMan({ ...man, q: "", tt: [], lo: undefined, khach: undefined, buoc: undefined, ky: { loai: "tat_ca", moc: man.ky.moc } });
  };
  const coKhoi = !!(man.lo || man.khach != null || man.buoc);

  return (
    <main className="lds sxx-ds" aria-label="Lệnh ở xưởng">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Sản xuất tại xưởng</h1>
      </header>
      <section className="lds-loc" aria-label="Lọc lệnh">
        <LocNhanhTrangThai
          muc={[
            { key: "tat_ca", label: "Tất cả", count: data ? f.tong : undefined },
            ...(Object.keys(NHAN_TRANG_THAI) as TrangThaiLenhXuong[]).map((k) => ({
              key: k, label: NHAN_TRANG_THAI[k], mau: MAU_TRANG_THAI[k], count: f[k],
            })),
          ]}
          dang={dang}
          onChon={chonTrangThai}
          ariaLabel="Lọc lệnh theo trạng thái"
        />
        <div className="lds-loc__thanh tl-thanh" role="search">
          <OTim value={tim} onChange={setTim} placeholder="Tìm mã lệnh, sản phẩm, khách hàng, mã đơn" ariaLabel="Tìm lệnh" />
          <ThanhLoc ky={man.ky} moc={MOC_XUONG} onKy={(ky) => onMan({ ...man, ky })}
            dieuKien={dieuKien} loc={man} onLoc={onMan} onXoaHet={xoaLoc} />
          {/* Có khối điều kiện thì "Xoá bộ lọc" nằm cuối hàng khối (ThanhLoc); chỉ lọc bằng ô tìm / kỳ / tab thì ở đây. */}
          {coLoc && !coKhoi && <button type="button" className="lds-lk" onClick={xoaLoc}>Xoá bộ lọc</button>}
          <ChonCot cot={COT} {...luoi.chonCot} />
        </div>
      </section>

      <div className="lds-sheet">
        <CuonLuoi ghim={luoi.soGhim(cotHien)}>
          <table className="lds-g sxx-bang" aria-label="Danh sách lệnh ở xưởng" style={{ minWidth: rongLuoi(cotHien) }}>
            <colgroup>
              {cotHien.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
            </colgroup>
            <thead>
              <tr>{cotHien.map((c) => <th key={c.key} scope="col" className={c.n ? "n" : undefined}>{c.label}{luoi.keo(c.key)}</th>)}</tr>
            </thead>
            <tbody>
              {loi ? (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    <span className="lds-do">{loi}</span>{" "}
                    <button type="button" className="lds-lk" onClick={() => setThuLai((k) => k + 1)}>Thử lại</button>
                  </td>
                </tr>
              ) : data == null ? (
                <EmptyRow colSpan={cotHien.length} trangThai="dang-tai" />
              ) : data.items.length === 0 ? (
                <tr>
                  <td colSpan={cotHien.length} className="lds-trong">
                    {coLoc ? "Không có lệnh nào khớp điều kiện đang lọc." : "Chưa có lệnh nào xuống xưởng."}
                  </td>
                </tr>
              ) : (
                data.items.map((d) => (
                  <tr key={d.lsx_id} className="lds-dong lds-dong--bam" tabIndex={0}
                    onClick={() => onMo(d.lsx_id)}
                    onKeyDown={(e) => { if (e.key === "Enter") onMo(d.lsx_id); }}>
                    {cotHien.map((c) => <Dong key={c.key} cot={c.key} d={d} boKcs={boKcs} />)}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CuonLuoi>
        {!loi && data != null && data.items.length > 0 && (
          <PhanTrangDayDu trang={data.page} size={data.page_size} tong={data.total} soDong={data.items.length}
            onTrang={setTrang} onSize={(n) => { setCoTrang(n); setTrang(1); }}
            loading={loading} donVi="lệnh" ariaLabel="Phân trang danh sách lệnh" />
        )}
      </div>
    </main>
  );
}
