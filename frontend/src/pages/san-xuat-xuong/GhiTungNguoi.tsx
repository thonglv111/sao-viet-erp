// Ghi sản lượng TỪNG NGƯỜI tại chỗ (17/12/2026, chỉ In Hà Phương: bật cả `san_xuat_tai_xuong` lẫn
// `san_luong_tung_nguoi`; vẽ lại gọn 17/12): chọn ngày làm, máy bày sẵn tên người trong tổ của công đoạn, gõ Sản
// lượng và Lỗi cạnh từng tên (Enter đi ngang, hết thì tới nút Ghi), bấm Ghi một lần là lưu hết. Không có số chung
// cho cả nhóm, không chia số. Ghi chú ẩn sau nút cho tới khi cần.
import {
  useEffect, useRef, useState, type Dispatch, type FormEvent, type KeyboardEvent, type SetStateAction,
} from "react";
import { ApiError } from "../../api/client";
import { sxxApi, type DanhSachNguoiGhi, type NguoiGhiXuong } from "../../api/sanXuatXuong";
import { useAuth } from "../../auth/useAuth";
import { ChonNgay, ymdCuaNgay } from "../../components/ChonNgay";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { Icon } from "../../components/Icons";
import { num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import { daGo, gopSo, soVuot, trungTen, xepDong, tron3, type NguoiNho, type SoGo, type SoNguoiGo } from "./tinhTungNguoi";
import { HangTong, LuoiNguoi, type DongLuoi, type LuoiNguoiRef } from "./LuoiNguoi";
import { ThemNguoi } from "./ThemNguoi";
import type { HanhDongXuong } from "./useHanhDongXuong";

/** Số đang gõ dở của một công đoạn, giữ ở trang lệnh để bấm sang bước khác rồi quay lại vẫn còn. */
export interface NhapTungNguoi {
  /** Trống = chưa đổi ngày, lấy ngày của lần ghi trước hoặc hôm nay. */
  ngay?: string;
  so: SoNguoiGo;
  them: number[];
  /** Tên người đã gõ / đã thêm, phòng khi đổi ngày máy chủ không trả họ về nữa. */
  nho: Record<number, NguoiNho>;
  ghiChu: string;
}
export type KhoNhap = [Record<number, NhapTungNguoi>, Dispatch<SetStateAction<Record<number, NhapTungNguoi>>>];
const TRONG: NhapTungNguoi = { so: {}, them: [], nho: {}, ghiChu: "" };

export function GhiTungNguoi({ congViecId, donVi, donViTinhLenh, conGhi, chung, ngayMacDinh, hd, onDaGhi, khoNhap }: {
  congViecId: number;
  donVi: string | null;
  donViTinhLenh?: string | null;
  conGhi: number | null;
  chung?: { daGhi: number; keHoach: number | null } | null;
  ngayMacDinh?: string;
  hd: HanhDongXuong;
  onDaGhi: (ngay: string) => void;
  khoNhap?: KhoNhap;
}) {
  const { token } = useAuth();
  const rieng = useState<Record<number, NhapTungNguoi>>({});
  const [kho, setKho] = khoNhap ?? rieng;
  const nhap = kho[congViecId] ?? TRONG;
  const sua = (lam: (n: NhapTungNguoi) => Partial<NhapTungNguoi>) =>
    setKho((c) => { const n = c[congViecId] ?? TRONG; return { ...c, [congViecId]: { ...n, ...lam(n) } }; });

  const homNay = ymdCuaNgay(new Date());
  const ngay = nhap.ngay ?? ngayMacDinh ?? homNay;

  const [tai, setTai] = useState<{ ngay: string; ds: DanhSachNguoiGhi } | null>(null);
  const [loiTai, setLoiTai] = useState<string | null>(null);
  const [lanTai, setLanTai] = useState(0);
  useEffect(() => {
    if (!token || !ngay) return;
    let bo = false;          // trả lời đến muộn của ngày cũ thì bỏ
    setLoiTai(null);
    Promise.resolve(sxxApi.nguoiGhi(token, congViecId, ngay))
      .then((ds) => { if (!bo) setTai({ ngay, ds }); })
      .catch((e) => { if (!bo) setLoiTai(e instanceof ApiError ? e.message : "Không tải được danh sách người."); });
    return () => { bo = true; };
  }, [token, congViecId, ngay, lanTai]);

  const [loi, setLoi] = useState<string | null>(null);
  const [hoiVuot, setHoiVuot] = useState(false);
  const [moChu, setMoChu] = useState(false);
  const luoi = useRef<LuoiNguoiRef>(null);
  const oGhiChu = useRef<HTMLInputElement>(null);
  const nutGhi = useRef<HTMLButtonElement>(null);
  const form = useRef<HTMLFormElement>(null);
  // Người vừa thêm: chờ dòng vẽ xong rồi mới đưa con trỏ vào ô Sản lượng của họ.
  const choVao = useRef<number | null>(null);
  useEffect(() => {
    if (choVao.current != null && luoi.current?.vaoNguoi(choVao.current)) choVao.current = null;
  });
  // Mở công đoạn thì con trỏ đứng ở ô đầu, đúng một lần sau lần nạp đầu tiên (nạp lại theo sự kiện không kéo con
  // trỏ về). Người dùng đang gõ ở ô chữ khác của trang thì để yên. Điện thoại không tự bật bàn phím (LuoiNguoi lo).
  const daVao = useRef(false);
  useEffect(() => {
    if (!tai || daVao.current) return;
    daVao.current = true;
    const a = document.activeElement;
    const goODau = a instanceof HTMLElement && !form.current?.contains(a) && a.matches("input, textarea, select, [contenteditable='true']");
    if (!goODau) luoi.current?.vaoDau();
  }, [tai]);
  useEffect(() => { if (moChu) oGhiChu.current?.focus(); }, [moChu]);

  const ds = tai?.ds.nguoi ?? [];
  const dong = tai ? xepDong(ds, nhap.them, nhap.so, nhap.nho) : [];
  const trung = trungTen(dong.map((d) => d.nguoi));
  const dongLuoi: DongLuoi[] = dong.map((d) => ({
    id: d.nguoi.employee_id,
    ten: d.nguoi.ho_ten,
    phu: [
      ...(trung.has(d.nguoi.employee_id) && d.nguoi.ma ? [d.nguoi.ma] : []),
      ...(d.nguoi.to_khac && d.nguoi.to_ten ? [d.nguoi.to_ten] : []),
    ],
    nghi: d.nguoi.nghi,
    coO: d.coO,
    bo: d.them,
  }));
  const trongLuoi = new Set(dong.map((d) => d.nguoi.employee_id));

  const g = gopSo(dong.filter((d) => d.coO).map((d) => d.nguoi.employee_id), nhap.so);
  const vuot = soVuot(conGhi, g.tot);
  const coLoiDong = dong.some((d) => d.nguoi.nghi && d.coO);
  const moiNhat = tai?.ngay === ngay;
  const duocGhi = g.coNguoi && !g.sai && vuot === 0 && !coLoiDong && !!ngay && moiNhat && !hd.busy;

  const dv = donVi ? nhanChangLenh(donVi, donViTinhLenh) : "";
  const tongSauGhi = chung ? tron3(chung.daGhi + g.tot) : 0;
  const vuotKeHoach = !!chung && chung.keHoach != null && tongSauGhi > chung.keHoach + 1e-9;

  async function luu(daXacNhan = false) {
    if (!duocGhi) return;
    if (vuotKeHoach && !daXacNhan) { setHoiVuot(true); return; }
    setHoiVuot(false);
    setLoi(null);
    const r = await hd.ghiSanLuong(congViecId, {
      tong: tron3(g.tot + g.hong), tot: g.tot, hong: g.hong, don_vi: donVi, ghi_chu: nhap.ghiChu.trim() || null,
      ngay_lam: ngay, so_luong_nguoi: g.soLuong, hong_nguoi: g.soHong,
    });
    if ("loi" in r) { setLoi(r.loi); return; }
    // Ngày và người vừa thêm giữ nguyên để chép tờ tiếp theo.
    sua(() => ({ ngay, so: {}, ghiChu: "" }));
    setMoChu(false);
    onDaGhi(ngay);
    luoi.current?.vaoDau();
  }

  const go = (id: number, cot: keyof SoGo, chu: string) => sua((n) => {
    const i = ds.findIndex((x) => x.employee_id === id);
    const nguoi = i < 0 ? n.nho[id] : { ...ds[i], truoc: ds.slice(0, i).map((x) => x.employee_id) };
    const so = { ...n.so, [id]: { ...(n.so[id] ?? { tot: "", hong: "" }), [cot]: chu } };
    if (!daGo(so[id])) delete so[id];
    return { so, nho: nguoi ? { ...n.nho, [id]: nguoi } : n.nho };
  });
  const them = (nguoi: NguoiGhiXuong) => {
    choVao.current = nguoi.employee_id;
    sua((n) => ({ them: [...n.them, nguoi.employee_id], nho: { ...n.nho, [nguoi.employee_id]: nguoi } }));
  };
  const bo = (id: number) => sua((n) => {
    const so = { ...n.so };
    delete so[id];
    return { so, them: n.them.filter((x) => x !== id) };
  });

  function phim(e: KeyboardEvent) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void luu(); return; }
    // Enter ở ô Ghi chú không ghi luôn: đưa con trỏ tới nút Ghi, Enter lần nữa mới ghi.
    if (e.key === "Enter" && e.target === oGhiChu.current) { e.preventDefault(); nutGhi.current?.focus(); }
  }

  const hienChu = moChu || nhap.ghiChu !== "";
  const oNgay = (
    <span className="sxx-gn__ngay">
      <ChonNgay value={ngay} onChange={(v) => sua(() => ({ ngay: v }))} max={homNay} required
        aria-label="Ngày làm" title="Ngày làm" />
    </span>
  );

  return (
    <form ref={form} className="sxx-gn__nhap" aria-label="Ghi sản lượng" onKeyDown={phim}
      onSubmit={(e: FormEvent) => { e.preventDefault(); void luu(); }}>
      {loiTai ? (
        <>
          <div className="sxx-h sxx-h--dau">{oNgay}</div>
          <p className="sxx-gn__bao sai" role="alert">
            {loiTai}
            <button type="button" className="sxx-nut" onClick={() => setLanTai((x) => x + 1)}>Tải lại</button>
          </p>
        </>
      ) : !tai ? (
        <>
          <div className="sxx-h sxx-h--dau">{oNgay}</div>
          <p className="sxx-gn__bao">Đang tải…</p>
        </>
      ) : dong.length === 0 ? (
        <>
          <div className="sxx-h sxx-h--dau">{oNgay}</div>
          <p className="sxx-gn__bao">{tai.ds.co_to ? "Tổ chưa có người, bấm Thêm người." : "Công đoạn chưa khai tổ, bấm Thêm người."}</p>
        </>
      ) : (
        <LuoiNguoi ref={luoi} dong={dongLuoi} so={nhap.so} onSo={go} onBo={bo} ngay={oNgay} chiaHai
          onCuoi={() => nutGhi.current?.focus()}
          chan={<HangTong tran={conGhi} tot={g.tot} hong={g.hong} dv={dv} testid="sxx-tn-tong" />} />
      )}

      <div className="sxx-gn__viec">
        <ThemNguoi ungVien={ds.filter((n) => !trongLuoi.has(n.employee_id))} dangBay={dong.map((d) => d.nguoi)}
          onChon={them} disabled={!tai} />
        {hienChu ? (
          <input ref={oGhiChu} className="sxx-gn__chu" value={nhap.ghiChu} aria-label="Ghi chú" placeholder="Ghi chú" autoComplete="off"
            onChange={(e) => sua(() => ({ ghiChu: e.target.value }))} />
        ) : (
          <button type="button" className="sxx-nhe" onClick={() => setMoChu(true)}><Icon name="plus" size={14} />Ghi chú</button>
        )}
        <button ref={nutGhi} type="submit" className="sxx-nut sxx-nut--toi sxx-gn__ghi" disabled={!duocGhi}>
          {hd.busy ? "Đang ghi…" : "Ghi sản lượng"}
        </button>
      </div>
      {loi && <p className="sxx-gn__bao sai" role="alert">{loi}</p>}
      <ConfirmDialog open={hoiVuot} title="Ghi vượt số kế hoạch của bài?" confirmLabel="Vẫn ghi" busy={hd.busy}
        message={chung ? `Cả bài đã ghi ${num(chung.daGhi)} ${dv}. Lần này ghi thêm ${num(g.tot)} ${dv} thành ${num(tongSauGhi)} ${dv}, vượt số kế hoạch của bài là ${num(chung.keHoach ?? 0)} ${dv}.` : ""}
        onCancel={() => setHoiVuot(false)} onConfirm={() => void luu(true)} />
    </form>
  );
}
