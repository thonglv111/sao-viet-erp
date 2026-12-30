// "Các lần ghi" của một công đoạn. Bản cài ghi từng người (cờ `san_luong_tung_nguoi`, chỉ In Hà Phương): mỗi lần
// một dòng Sản lượng, Lỗi, bấm dòng để xem số từng người và sửa lại ngay tại đó. Bản cài khác: một dòng một lần
// ghi như cũ.
import { Fragment, useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import type { SxBatch } from "../../api/client";
import { sxxApi, type NguoiGhiXuong } from "../../api/sanXuatXuong";
import { useAuth } from "../../auth/useAuth";
import { Icon } from "../../components/Icons";
import { num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import { gopSo, soThanhChu, soVuot, tron3, trungTen, type SoGo, type SoNguoiGo } from "./tinhTungNguoi";
import { LuoiNguoi, type DongLuoi, type LuoiNguoiRef } from "./LuoiNguoi";
import { ThemNguoi } from "./ThemNguoi";
import type { HanhDongXuong } from "./useHanhDongXuong";

function ngayNgan(ymd: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(ymd ?? "");
  return m ? `${m[3]}/${m[2]}` : "—";
}

/** "2026-12-17T11:40:00" thành "17/12 11:40". */
function gioNhap(iso: string | null | undefined): string {
  const m = /^\d{4}-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(iso ?? "");
  return m ? `${m[2]}/${m[1]} ${m[3]}:${m[4]}` : "";
}

/** Người của một lần ghi có số riêng; lần ghi cũ (ghi số chung) thì rỗng. */
const coSoRieng = (b: SxBatch) => (b.nguoi_tham_gia ?? []).filter((n) => n.so_luong != null);

export function CacLanGhi(p: {
  lan: SxBatch[];
  /** Bản cài không có khối KCS bên cạnh: bảng rải hết bề ngang (chỉ bản ghi số chung). */
  rong: boolean;
  congViecId: number;
  donVi: string | null;
  donViTinhLenh?: string | null;
  conGhi: number | null;
  /** Người đang xem có quyền Ghi sản lượng: vẫn sửa được lần đã ghi kể cả khi công đoạn đã kết thúc. */
  duocSua: boolean;
  tungNguoi: boolean;
  hd: HanhDongXuong;
  /** Dưới dòng Tổng (hàng Gửi nhập kho). */
  children?: ReactNode;
}) {
  return p.tungNguoi ? <CacLanNguoi {...p} /> : <CacLanCu lan={p.lan} rong={p.rong} />;
}

/** Bản cài ghi số chung: một dòng một lần ghi, không bung. */
function CacLanCu({ lan, rong }: { lan: SxBatch[]; rong: boolean }) {
  return (
    <div className={`sxx-lan${rong ? " sxx-lan--rong" : ""}`}>
      <h4>Các lần ghi</h4>
      {lan.map((b) => (
        <div key={b.id} className="sxx-lan__dong">
          <span className="sxx-lan__ngay">{ngayNgan(b.ngay_lam ?? b.bat_dau)}</span>
          <span><span className="sxx-mu">Tốt</span>{num(b.tot)}</span>
          <span>{b.hong > 0 ? <><span className="sxx-mu">Hỏng</span><span className="sxx-do">{num(b.hong)}</span></> : null}</span>
          <span className="sxx-lan__gc">{b.ghi_chu ?? ""}</span>
          <span className="sxx-lan__ng">{b.nguoi_nhap ?? ""}</span>
        </div>
      ))}
    </div>
  );
}

function CacLanNguoi({ lan, congViecId, donVi, donViTinhLenh, conGhi, duocSua, hd, children }: {
  lan: SxBatch[];
  congViecId: number;
  donVi: string | null;
  donViTinhLenh?: string | null;
  conGhi: number | null;
  duocSua: boolean;
  hd: HanhDongXuong;
  children?: ReactNode;
}) {
  const [mo, setMo] = useState<number | null>(null);
  const [sua, setSua] = useState(false);
  // Số đang gõ trong form sửa: dòng của lần đó và dòng Tổng đổi theo tay gõ.
  const [dangSua, setDangSua] = useState<{ tot: number; hong: number; vuot: boolean } | null>(null);
  const [traVe, setTraVe] = useState<number | null>(null);
  const khung = useRef<HTMLElement>(null);
  useEffect(() => {
    if (traVe == null) return;
    khung.current?.querySelector<HTMLElement>(`[data-lan="${traVe}"]`)?.focus();
    setTraVe(null);
  }, [traVe]);

  const cuaDong = (b: SxBatch) => (sua && mo === b.id && dangSua ? dangSua : { tot: b.tot, hong: b.hong, vuot: false });
  const tong = lan.reduce((t, b) => ({ tot: tron3(t.tot + cuaDong(b).tot), hong: tron3(t.hong + cuaDong(b).hong) }), { tot: 0, hong: 0 });

  return (
    <section ref={khung} className="sxx-ln" aria-label="Các lần ghi">
      <div className="sxx-h sxx-h--dau">
        <span>Các lần ghi</span>
        <span className="sxx-h__p">Sản lượng</span>
        <span className="sxx-h__p">Lỗi</span>
      </div>
      {lan.map((b) => {
        const nguoi = coSoRieng(b);
        const dangMo = mo === b.id && nguoi.length > 0;
        const c = cuaDong(b);
        const dong = (
          <>
            <span className="sxx-h__ten">
              <span>{ngayNgan(b.ngay_lam ?? b.bat_dau)}</span>
              {b.ghi_chu && <small>{b.ghi_chu}</small>}
            </span>
            <span className={`sxx-h__p${c.vuot ? " do" : ""}`}>{c.tot ? num(c.tot) : ""}</span>
            <span className="sxx-h__p">{c.hong ? num(c.hong) : ""}</span>
          </>
        );
        return (
          <Fragment key={b.id}>
            {nguoi.length > 0 ? (
              <button type="button" className="sxx-h sxx-ln__dong" data-lan={b.id} aria-expanded={dangMo}
                onClick={() => { setSua(false); setMo(dangMo ? null : b.id); }}>
                {dong}
                <Icon name="chevron" size={14} />
              </button>
            ) : (
              <div className="sxx-h sxx-ln__dong" title={b.nguoi_nhap ?? undefined}>{dong}</div>
            )}
            {dangMo && (
              sua ? (
                <SuaLanGhi lan={b} congViecId={congViecId} donVi={donVi} donViTinhLenh={donViTinhLenh}
                  tran={conGhi == null ? null : tron3(conGhi + b.tot)} hd={hd} onDoi={setDangSua}
                  onXong={() => { setSua(false); setTraVe(b.id); }} />
              ) : (
                <XemLanGhi lan={b} onSua={duocSua && nguoi.every((n) => n.hong != null) ? () => setSua(true) : undefined} />
              )
            )}
          </Fragment>
        );
      })}
      {lan.length > 1 && (
        <div className="sxx-h sxx-h--tong" data-testid="sxx-lan-tong">
          <span className="sxx-h__ten">Tổng</span>
          <span className="sxx-h__p">{tong.tot ? num(tong.tot) : ""}</span>
          <span className="sxx-h__p">{tong.hong ? num(tong.hong) : ""}</span>
        </div>
      )}
      {children && <div className="sxx-ln__gui">{children}</div>}
    </section>
  );
}

function dongCuaNguoi(ds: NguoiGhiXuong[], them: Set<number>, chiDoc: boolean): DongLuoi[] {
  const trung = trungTen(ds);
  return ds.map((n) => ({
    id: n.employee_id,
    ten: n.ho_ten,
    phu: [
      ...(trung.has(n.employee_id) && n.ma ? [n.ma] : []),
      ...(n.to_khac && n.to_ten ? [n.to_ten] : []),
    ],
    nghi: null,
    coO: true,
    bo: !chiDoc && them.has(n.employee_id),
  }));
}

/** Như lưới ghi: người của tổ trước, người tổ khác sau, trong nhóm theo TÊN (máy chủ trả người của lần ghi theo họ). */
const theoTen = (a: string, b: string) =>
  (a.trim().split(/\s+/).pop() ?? "").localeCompare(b.trim().split(/\s+/).pop() ?? "", "vi") || a.localeCompare(b, "vi");

const nguoiCuaLan = (b: SxBatch): NguoiGhiXuong[] => [...coSoRieng(b)]
  .sort((x, y) => Number(!!x.la_ho_tro) - Number(!!y.la_ho_tro) || theoTen(x.ho_ten, y.ho_ten)).map((n) => ({
  employee_id: n.employee_id, ma: n.ma ?? null, ho_ten: n.ho_ten, to_ten: n.to_ten ?? null,
  san: true, to_khac: !!n.la_ho_tro, nghi: null,
}));

const soCuaLan = (b: SxBatch): SoNguoiGo => Object.fromEntries(coSoRieng(b).map((n) => [
  n.employee_id, { tot: soThanhChu(n.so_luong ?? 0), hong: soThanhChu(n.hong ?? 0) },
]));

function XemLanGhi({ lan, onSua }: { lan: SxBatch; onSua?: () => void }) {
  const gio = gioNhap(lan.ket_thuc || lan.bat_dau);
  return (
    <div className="sxx-bung">
      <LuoiNguoi chiDoc dong={dongCuaNguoi(nguoiCuaLan(lan), new Set(), true)} so={soCuaLan(lan)} />
      <div className="sxx-bung__chan">
        <span>{`${lan.nguoi_nhap ? `${lan.nguoi_nhap} nhập` : "Nhập"} ${gio}`.trim()}</span>
        <i className="sxx-gian" />
        {onSua && <button type="button" className="sxx-nhe" onClick={onSua}>Sửa</button>}
      </div>
    </div>
  );
}

function SuaLanGhi({ lan: lanDangCo, congViecId, donVi, donViTinhLenh, tran, hd, onXong, onDoi }: {
  lan: SxBatch;
  congViecId: number;
  donVi: string | null;
  donViTinhLenh?: string | null;
  /** Số tốt tối đa của lần này (còn ghi được cộng tốt cũ); null = không có trần. */
  tran: number | null;
  hd: HanhDongXuong;
  onXong: () => void;
  /** Báo số đang gõ lên dòng của lần ghi và dòng Tổng. */
  onDoi: (v: { tot: number; hong: number; vuot: boolean } | null) => void;
}) {
  const { token } = useAuth();
  // Chụp lần ghi LÚC MỞ FORM. Danh sách nạp lại theo sự kiện (người khác vừa sửa) mà gửi version mới kèm
  // số cũ trong form thì máy chủ nhận và đè mất số của họ; gửi version lúc mở thì máy chủ từ chối.
  const [lan] = useState(() => lanDangCo);
  const ngay = lan.ngay_lam ?? lan.bat_dau.slice(0, 10);
  const [so, setSo] = useState<SoNguoiGo>(() => soCuaLan(lan));
  const [them, setThem] = useState<NguoiGhiXuong[]>([]);
  const [ds, setDs] = useState<NguoiGhiXuong[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const luoi = useRef<LuoiNguoiRef>(null);
  const nutLuu = useRef<HTMLButtonElement>(null);
  const choVao = useRef<number | null>(null);
  useEffect(() => {
    if (choVao.current != null && luoi.current?.vaoNguoi(choVao.current)) choVao.current = null;
  });
  useEffect(() => { luoi.current?.vaoDau(); }, []);
  useEffect(() => {
    if (!token) return;
    let bo = false;
    Promise.resolve(sxxApi.nguoiGhi(token, congViecId, ngay))
      .then((r) => { if (!bo) setDs(r.nguoi); })
      .catch(() => { if (!bo) setLoi("Không tải được danh sách người."); });
    return () => { bo = true; };
  }, [token, congViecId, ngay]);

  const nguoi = [...nguoiCuaLan(lan), ...them];
  const co = new Set(nguoi.map((n) => n.employee_id));
  const g = gopSo([...co], so);
  const vuot = soVuot(tran, g.tot);
  const duocLuu = g.coNguoi && !g.sai && vuot === 0 && !hd.busy;
  const dv = donVi ? nhanChangLenh(donVi, donViTinhLenh) : "";
  useEffect(() => { onDoi({ tot: g.tot, hong: g.hong, vuot: vuot > 0 }); }, [g.tot, g.hong, vuot]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => onDoi(null), []); // eslint-disable-line react-hooks/exhaustive-deps

  async function luu() {
    if (!duocLuu) return;
    setLoi(null);
    const r = await hd.suaLanGhi(lan.id, {
      tot: g.tot, hong: g.hong, so_luong_nguoi: g.soLuong, hong_nguoi: g.soHong, expected_version: lan.version,
    });
    if ("loi" in r) setLoi(r.loi);
    else onXong();
  }
  const go = (id: number, cot: keyof SoGo, chu: string) =>
    setSo((c) => ({ ...c, [id]: { ...(c[id] ?? { tot: "", hong: "" }), [cot]: chu } }));
  function phim(e: KeyboardEvent) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void luu(); return; }
    // Esc trong hộp Thêm người (treo ở body, vẫn nổi lên theo cây React) chỉ đóng hộp đó.
    if (e.key === "Escape" && e.currentTarget.contains(e.target as Node)) { e.preventDefault(); onXong(); }
  }

  return (
    <form className="sxx-bung sxx-bung--sua" aria-label="Sửa lần ghi" onKeyDown={phim}
      onSubmit={(e: FormEvent) => { e.preventDefault(); void luu(); }}>
      <LuoiNguoi ref={luoi} dong={dongCuaNguoi(nguoi, new Set(them.map((n) => n.employee_id)), false)} so={so} onSo={go}
        onBo={(id) => {
          setThem((c) => c.filter((n) => n.employee_id !== id));
          setSo((c) => { const s = { ...c }; delete s[id]; return s; });
        }}
        onCuoi={() => nutLuu.current?.focus()} />
      <div className="sxx-bung__chan">
        <ThemNguoi ungVien={(ds ?? []).filter((n) => !co.has(n.employee_id))} dangBay={nguoi} disabled={!ds}
          onChon={(n) => { choVao.current = n.employee_id; setThem((c) => [...c, n]); }} />
        <i className="sxx-gian" />
        <button type="button" className="sxx-nut" onClick={onXong}>Hủy</button>
        <button ref={nutLuu} type="submit" className="sxx-nut sxx-nut--toi" disabled={!duocLuu}>
          {hd.busy ? "Đang lưu…" : "Lưu"}
        </button>
        {(vuot > 0 || loi) && (
          <span className="do sxx-bung__loi" role="alert">{vuot > 0 ? `Vượt ${num(vuot)}${dv ? ` ${dv}` : ""}` : loi}</span>
        )}
      </div>
    </form>
  );
}
