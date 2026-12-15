// Ô ĐVT của một dòng đơn mua (spec 2026-12-15-quy-doi-don-vi-kieu-misa §7).
//
// `Select` của app, gõ để tìm, mỗi lựa chọn có dòng phụ "1 thùng = 50 cuộn" lấy từ bảng Đơn vị chuyển đổi
// của mặt hàng. Gõ một đơn vị mà mặt hàng chưa có thì chân danh sách mời THÊM TẠI CHỖ: chọn đơn vị trong
// danh mục Đơn vị, gõ tỷ lệ, Enter là ghi vào danh mục mặt hàng và chọn luôn cho dòng. Người không có
// quyền sửa danh mục chỉ thấy câu nhờ người quản lý khai.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Pencil } from "lucide-react";

import { ApiError, type DonViDungDuoc } from "../../../../api/client";
import { OGoDinhDang } from "../../../../components/OGoDinhDang";
import { Select, type SelectOption } from "../../../../components/Select";
import { docTyLe, soViet } from "../../../danh-muc/BangDonViChuyenDoi";
import { tenDonVi } from "../../../tenDonVi";

const chuan = (m: unknown) => String(m ?? "").trim().toLowerCase();
const boDau = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").toLowerCase();

export type DonViDanhMuc = { ma: string; ten: string };

type Props = {
  /** Mã ĐVT đang chọn của dòng. */
  value: string;
  /** Các đơn vị chọn được (đã lọc theo loại hàng). */
  opts: DonViDungDuoc[];
  /** ĐVT chính (nơi kho ghi số); chỉ vật tư khác mới có chân thêm tại chỗ. */
  chinh?: { ma: string; ten: string } | null;
  tenMatHang: string;
  /** Có quyền sửa danh mục Vật tư khác (`dm_vat_tu` sửa). */
  coQuyenThem: boolean;
  /** Danh mục Đơn vị đang dùng, nguồn gõ tìm đơn vị mới. */
  danhMucDonVi: DonViDanhMuc[];
  ariaLabel: string;
  /** Chọn một đơn vị. `dsMoi` có khi vừa thêm tại chỗ: danh sách đơn vị đã nạp lại của mặt hàng. */
  onChon: (ma: string, dsMoi?: DonViDungDuoc[]) => void;
  /** Ghi đơn vị chuyển đổi mới vào danh mục mặt hàng; trả danh sách đơn vị mới. */
  onThem: (donVi: string, tyLe: number) => Promise<DonViDungDuoc[]>;
  /** Nạp lại danh sách đơn vị khi người khác vừa thêm trước (409). */
  onNapLai?: () => Promise<DonViDungDuoc[]>;
};

export function ODvtDongMua({
  value, opts, chinh, tenMatHang, coQuyenThem, danhMucDonVi, ariaLabel, onChon, onThem, onNapLai,
}: Props) {
  // Chân danh sách báo cho ô tìm biết cách "vào" chân khi bấm Enter (focus ô tỷ lệ hoặc chọn đơn vị đầu).
  const vao = useRef<(() => void) | null>(null);

  const options = useMemo<SelectOption<string>[]>(() => {
    const ra: SelectOption<string>[] = opts.map((d) => ({
      value: d.ma,
      label: d.ten,
      sub: chinh && chuan(d.ma) === chuan(chinh.ma) ? "đơn vị kho"
        : d.nguon === "mat_hang" && (d.ty_le_danh_muc ?? 0) > 0 && chinh
          ? `1 ${d.ten} = ${soViet(d.ty_le_danh_muc!)} ${chinh.ten}` : undefined,
      search: d.ma,
    }));
    if (value && !ra.some((o) => chuan(o.value) === chuan(value))) {
      ra.unshift({ value, label: tenDonVi(value) ?? value });     // đơn vị cũ của dòng không còn trong danh sách vẫn hiện
    }
    return ra;
  }, [opts, chinh, value]);

  const khop = (q: string) => {
    const k = boDau(q.trim());
    return !!k && options.some((o) => boDau(o.label).includes(k) || boDau(o.value).includes(k));
  };
  const duocThem = !!chinh;       // chỉ vật tư khác có ĐVT chính để tính tỷ lệ

  return (
    <div className="dvt-dm">
      <Select<string>
        portal
        searchable
        className="kna-o dfa-vat dfa-vat--dvt"
        listClassName="dvt-dm__list"
        ariaLabel={ariaLabel}
        searchPlaceholder={duocThem ? "Gõ tìm hoặc thêm đơn vị" : "Gõ tìm đơn vị"}
        options={options}
        value={options.find((o) => chuan(o.value) === chuan(value))?.value ?? value}
        onChange={(ma) => onChon(ma)}
        chan={duocThem && chinh ? {
          onEnter: () => vao.current?.(),
          render: (q, dong) => {
            if (!q.trim() || khop(q)) return null;
            if (!coQuyenThem) {
              return <div className="dvt-dm__ghi">{tenMatHang} chưa có đơn vị này, nhờ người quản lý danh mục khai.</div>;
            }
            return (
              <KhoiThemTaiCho
                key={q.trim()}
                chu={q.trim()} chinh={chinh} tenMatHang={tenMatHang}
                co={danhMucDonVi.filter((d) => !options.some((o) => chuan(o.value) === chuan(d.ma)))}
                vao={vao}
                onDong={dong}
                onThem={onThem} onNapLai={onNapLai}
                onXong={(ma, dsMoi) => { dong(); onChon(ma, dsMoi); }}
              />
            );
          },
        } : undefined}
      />
    </div>
  );
}

function KhoiThemTaiCho({ chu, chinh, tenMatHang, co, vao, onDong, onThem, onNapLai, onXong }: {
  chu: string;
  chinh: { ma: string; ten: string };
  tenMatHang: string;
  /** Đơn vị của danh mục Đơn vị mà mặt hàng chưa có. */
  co: DonViDanhMuc[];
  vao: { current: (() => void) | null };
  onDong: () => void;
  onThem: Props["onThem"];
  onNapLai?: Props["onNapLai"];
  onXong: (ma: string, dsMoi: DonViDungDuoc[]) => void;
}) {
  const k = boDau(chu);
  const ung = useMemo(() => co.filter((d) => boDau(d.ten).includes(k) || boDau(d.ma).includes(k)), [co, k]);
  const [daChon, setDaChon] = useState<DonViDanhMuc | null>(ung.length === 1 ? ung[0] : null);
  const [so, setSo] = useState("");
  const [loi, setLoi] = useState<string | null>(null);
  const [dangLuu, setDangLuu] = useState(false);
  const oSo = useRef<HTMLInputElement>(null);

  // Enter ở ô tìm: đã rõ đơn vị thì nhảy sang ô tỷ lệ, còn nhiều đơn vị khớp thì lấy đơn vị đầu.
  useEffect(() => {
    vao.current = () => {
      if (daChon) { oSo.current?.focus(); return; }
      if (ung[0]) { doiFocus.current = true; setDaChon(ung[0]); }
    };
    return () => { vao.current = null; };
  }, [vao, daChon, ung]);
  // Chỉ nhảy sang ô tỷ lệ khi người dùng bấm Enter / chọn đơn vị; tự khớp một đơn vị lúc đang gõ thì KHÔNG cướp focus.
  const doiFocus = useRef(false);
  useEffect(() => { if (daChon && doiFocus.current) { doiFocus.current = false; oSo.current?.focus(); } }, [daChon]);

  const luu = async () => {
    if (!daChon || dangLuu) return;
    const v = docTyLe(so);
    if (v === null) { setLoi("Gõ tỷ lệ là số lớn hơn 0."); return; }
    setDangLuu(true);
    setLoi(null);
    try {
      onXong(daChon.ma, await onThem(daChon.ma, v));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && onNapLai) {
        // Người khác vừa thêm đơn vị này: nạp lại danh sách và chọn đơn vị có sẵn, không mất dòng.
        try {
          const ds = await onNapLai();
          if (ds.some((d) => chuan(d.ma) === chuan(daChon.ma))) { onXong(daChon.ma, ds); return; }
        } catch { /* rơi xuống báo lỗi */ }
      }
      setLoi(e instanceof Error ? e.message : "Không ghi được đơn vị này.");
    } finally {
      setDangLuu(false);
    }
  };

  const phim = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onDong(); }
    else if (e.key === "Enter" && daChon) { e.preventDefault(); e.stopPropagation(); void luu(); }
  };

  return (
    <div className="dvt-dm__them" onKeyDown={phim} role="group"
      aria-label={`Thêm đơn vị vào danh mục ${tenMatHang}`}>
      <div className="dvt-dm__tieu">Thêm vào danh mục {tenMatHang}</div>
      {ung.length === 0 ? (
        <div className="dvt-dm__ghi">Chưa có đơn vị này trong danh mục Đơn vị.</div>
      ) : !daChon ? (
        <div className="dvt-dm__goiy">
          {ung.map((d) => (
            <button type="button" key={d.ma} className="dvt-dm__goiy-nut" onClick={() => { doiFocus.current = true; setDaChon(d); }}>{d.ten}</button>
          ))}
          <span className="dvt-dm__phim"><kbd>Enter</kbd>chọn {ung[0].ten}</span>
        </div>
      ) : (
        <div className="dvt-dm__hang">
          <span>1 {daChon.ten} =</span>
          <OGoDinhDang ref={oSo} className="dfa-ty-le" inputMode="decimal"
            aria-label={`Tỷ lệ 1 ${daChon.ten} bằng bao nhiêu ${chinh.ten}`}
            value={so} onChange={(e) => setSo(e.target.value)} />
          <span>{chinh.ten}</span>
          <span className="dvt-dm__phim"><kbd>Enter</kbd>lưu</span>
        </div>
      )}
      {loi && <div className="dvt-dm__loi" role="alert">{loi}</div>}
    </div>
  );
}

/** Chip tỷ lệ dưới ô ĐVT của dòng mua theo một dòng của bảng Đơn vị chuyển đổi: "1 thùng = 50 cuộn" kèm bút
 *  sửa. Tỷ lệ gõ khác danh mục thì thêm chip vàng "khác danh mục"; chỉ áp cho dòng đơn này. */
export function ChipTyLeDong({ ten, chinhTen, quyDoi, tyLeDanhMuc, onDat }: {
  ten: string;
  chinhTen: string;
  quyDoi: number | null | undefined;
  tyLeDanhMuc: number;
  onDat: (v: number | null) => void;
}) {
  const [sua, setSua] = useState(false);
  const [chu, setChu] = useState("");
  const dang = Number(quyDoi) > 0 ? Number(quyDoi) : tyLeDanhMuc;
  const khac = dang !== tyLeDanhMuc;
  const chipKhac = khac && (
    <span className="dvt-dm__chip dvt-dm__chip--vang"
      title={`Danh mục: 1 ${ten} = ${soViet(tyLeDanhMuc)} ${chinhTen}. Tỷ lệ ${soViet(dang)} chỉ áp cho dòng đơn này.`}>
      khác danh mục
    </span>
  );
  if (sua) {
    return (
      <div className="dfa-duoi dfa-tyle">
        <span className="dvt-dm__dong">
          <span>1 {ten} =</span>
          <OGoDinhDang className="dfa-ty-le" inputMode="decimal" autoFocus
            aria-label={`Tỷ lệ 1 ${ten} bằng bao nhiêu ${chinhTen}`}
            value={chu}
            onChange={(e) => { setChu(e.target.value); onDat(docTyLe(e.target.value)); }}
            onBlur={() => setSua(false)}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setSua(false); } }} />
          <span>{chinhTen}</span>
        </span>
        {chipKhac}
      </div>
    );
  }
  return (
    <div className="dfa-duoi dfa-tyle">
      <span className="dvt-dm__dong">
        <span>1 {ten} = {soViet(dang)} {chinhTen}</span>
        <button type="button" className="dvt-dm__but" aria-label={`Sửa tỷ lệ 1 ${ten}`}
          onClick={() => { setChu(soViet(dang)); setSua(true); }}>
          <Pencil size={11} aria-hidden="true" />
        </button>
      </span>
      {chipKhac}
    </div>
  );
}
