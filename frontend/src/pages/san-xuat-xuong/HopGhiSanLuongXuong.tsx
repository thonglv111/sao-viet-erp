// Ghi sản lượng TẠI CHỖ (15/12/2026): kế toán chép từ tờ giấy xưởng gửi lên ngay dưới số liệu của bước, không mở
// hộp. Một dải: ngày, Tốt, Hỏng, ghi chú, nút Ghi; nhãn nằm trong ô, số còn ghi được là chữ mờ trong ô Tốt. Ghi xong ô số trống lại, ngày giữ nguyên, con trỏ
// về ô Số tốt để chép tờ tiếp theo. Trần (`conGhi`) do máy chủ tính; gõ quá thì báo ngay và khoá nút, máy chủ vẫn
// là nơi chặn cuối cùng (câu lỗi của máy chủ hiện nguyên văn dưới hàng ô).
import { useRef, useState, type KeyboardEvent } from "react";
import { ChonNgay, ymdCuaNgay } from "../../components/ChonNgay";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { Icon } from "../../components/Icons";
import { nhanChangLenh } from "../lsxBuoc";
import { num } from "../keHoachSxShared";
import type { HanhDongXuong } from "./useHanhDongXuong";

/** "1.250" / "1250,5" thành số; chữ rỗng thành NaN. */
export function docSo(s: string): number {
  if (s.trim() === "") return NaN;
  const n = Number(s.replace(/\./g, "").replace(",", "."));
  return Number.isFinite(n) ? n : NaN;
}

/** Đọc hai ô số của hàng ghi. Hỏng để trống là 0. `vuot` > 0 khi số tốt quá số còn ghi được máy chủ báo. */
export function kiemGhi(soChu: string, hongChu: string, conGhi: number | null) {
  const tot = docSo(soChu);
  const hong = hongChu.trim() === "" ? 0 : docSo(hongChu);
  const daGo = Number.isFinite(tot) && tot >= 0 && Number.isFinite(hong) && hong >= 0 && tot + hong > 0;
  const vuot = conGhi != null && Number.isFinite(tot) && tot > conGhi + 1e-9 ? tot - conGhi : 0;
  return { tot, hong, daGo, vuot };
}

export function GhiSanLuongTaiCho({ congViecId, donVi, donViTinhLenh, conGhi, chung, ngayMacDinh, hd, onDaGhi }: {
  congViecId: number;
  donVi: string | null;
  /** Đơn vị tính của sản phẩm trên lệnh — chặng thành phẩm gọi bằng chữ này. */
  donViTinhLenh?: string | null;
  conGhi: number | null;
  /** Bước chạy chung của bài ghép: số đã ghi và số kế hoạch của CẢ bài. Ghi nhiều đợt vẫn hợp lệ,
   *  chỉ hỏi lại một câu khi lần này đẩy tổng vượt kế hoạch. */
  chung?: { daGhi: number; keHoach: number | null } | null;
  ngayMacDinh?: string;
  hd: HanhDongXuong;
  onDaGhi: (ngay: string) => void;
}) {
  const homNay = ymdCuaNgay(new Date());
  const [ngay, setNgay] = useState(ngayMacDinh || homNay);
  const [so, setSo] = useState("");
  const [hong, setHong] = useState("");
  const [ghiChu, setGhiChu] = useState("");
  const [loi, setLoi] = useState<string | null>(null);
  const [hoiVuot, setHoiVuot] = useState(false);
  const oSo = useRef<HTMLInputElement>(null);

  const dv = donVi ? nhanChangLenh(donVi, donViTinhLenh) : "";
  const { tot, hong: h, daGo, vuot } = kiemGhi(so, hong, conGhi);
  const duocGhi = daGo && vuot === 0 && !!ngay && !hd.busy;

  const tongSauGhi = chung ? chung.daGhi + tot : 0;
  const vuotKeHoach = !!chung && chung.keHoach != null && Number.isFinite(tot) && tongSauGhi > chung.keHoach + 1e-9;

  async function luu(daXacNhan = false) {
    if (!duocGhi) return;
    if (vuotKeHoach && !daXacNhan) { setHoiVuot(true); return; }
    setHoiVuot(false);
    setLoi(null);
    const r = await hd.ghiSanLuong(congViecId, {
      tong: tot + h, tot, hong: h, don_vi: donVi, ghi_chu: ghiChu.trim() || null, ngay_lam: ngay,
    });
    if ("loi" in r) { setLoi(r.loi); return; }
    setSo(""); setHong(""); setGhiChu("");
    onDaGhi(ngay);
    oSo.current?.focus();
  }
  const enter = (e: KeyboardEvent) => { if (e.key === "Enter") { e.preventDefault(); void luu(); } };

  const goiY = conGhi != null ? `còn ${num(conGhi)}` : undefined;
  return (
    <form className="sxx-ghi" aria-label="Ghi sản lượng" onSubmit={(e) => { e.preventDefault(); void luu(); }}>
      <span className="sxx-ghi__ngay">
        <ChonNgay value={ngay} onChange={setNgay} max={homNay} required aria-label="Ngày làm" title="Ngày làm" />
      </span>
      <label className={`sxx-ghi__khung sxx-ghi__khung--so${vuot > 0 ? " sai" : ""}`}
        title={conGhi != null ? `Còn ghi được ${num(conGhi)} ${dv}` : undefined}>
        <span className="sxx-ghi__nhan">Tốt</span>
        <OGoDinhDang ref={oSo} className="sxx-ghi__so" inputMode="decimal" value={so} aria-label="Số tốt" placeholder={goiY}
          onKeyDown={enter} onChange={(e) => setSo(e.target.value.replace(/[^\d.,]/g, ""))} />
        {dv && <span className="sxx-ghi__dv">{dv}</span>}
      </label>
      <label className="sxx-ghi__khung sxx-ghi__khung--so">
        <span className="sxx-ghi__nhan">Hỏng</span>
        <OGoDinhDang className="sxx-ghi__so" inputMode="decimal" value={hong} aria-label="Số hỏng" placeholder="0"
          onKeyDown={enter} onChange={(e) => setHong(e.target.value.replace(/[^\d.,]/g, ""))} />
        {dv && <span className="sxx-ghi__dv">{dv}</span>}
      </label>
      <label className="sxx-ghi__khung sxx-ghi__khung--gc">
        <input className="sxx-ghi__chu" value={ghiChu} aria-label="Ghi chú" placeholder="Ghi chú" onKeyDown={enter}
          onChange={(e) => setGhiChu(e.target.value)} />
      </label>
      <button type="submit" className="sxx-nut sxx-nut--toi sxx-ghi__nut" disabled={!duocGhi}>
        <Icon name="edit" size={15} /><span>{hd.busy ? "Đang ghi…" : "Ghi sản lượng"}</span>
      </button>
      {vuot > 0 && (
        <p className="sxx-ghi__goi sai" role="alert">Quá {num(vuot)} {dv} so với số còn ghi được ({num(conGhi ?? 0)} {dv}).</p>
      )}
      {loi && <p className="sxx-ghi__goi sai" role="alert">{loi}</p>}
      <ConfirmDialog open={hoiVuot} title="Ghi vượt số kế hoạch của bài?" confirmLabel="Vẫn ghi" busy={hd.busy}
        message={chung ? `Cả bài đã ghi ${num(chung.daGhi)} ${dv}. Lần này ghi thêm ${num(tot)} ${dv} thành ${num(tongSauGhi)} ${dv}, vượt số kế hoạch của bài là ${num(chung.keHoach ?? 0)} ${dv}.` : ""}
        onCancel={() => setHoiVuot(false)} onConfirm={() => void luu(true)} />
    </form>
  );
}
