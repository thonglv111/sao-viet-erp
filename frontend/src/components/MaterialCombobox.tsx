// Ô CHỌN MẶT HÀNG cho dòng đề nghị kho / bảng giá NCC.
//
// Nguồn là DANH MỤC GỐC (Giấy + Vật tư khác) qua `/api/vat-lieu-kho/mat-hang` — trước đây ô này
// đọc bảng `materials` riêng của kho, nên cùng một tờ giấy tồn tại hai bản ghi không biết nhau.
//
// KHÔNG còn dòng "＋ Tạo …": mọi thứ nhập kho phải có sẵn trong danh mục (chủ chốt 2026-08-08).
// Gõ không ra thì chỉ đường về danh mục, chứ không mời người ta đẻ mã tại chỗ — mã đẻ vội là
// nguồn của tên lệch/mã trùng, đúng thứ làm kho và mua hàng không nối được với nhau.
//
// Dropdown render qua PORTAL (position: fixed) vì bảng dòng + thân drawer đều overflow.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type HangLoai, type MatHangOption } from "../api/client";
import { tenDonVi, useNapTenDonVi } from "../pages/tenDonVi";

export function MaterialCombobox({
  token,
  hangTen,
  onPick,
  placeholder = "Gõ tên vật tư…",
  disabled = false,
  chiCoNhaCungCap = false,
  /** Ô của Kho: mời cả khuôn (nhập, xuất, trả khuôn). Ô của Yêu cầu mua và NCC không bật. */
  gomKhuon = false,
  /** Lọc theo tồn: màn đề nghị XUẤT chỉ nên mời mặt hàng đang có hàng. */
  loc,
}: {
  token: string;
  /** Tên mặt hàng đang chọn (hiện trong ô). Null = chưa chọn. */
  hangTen: string | null;
  onPick: (m: MatHangOption) => void;
  placeholder?: string;
  disabled?: boolean;
  /** Chỉ mời mặt hàng đã có ít nhất một NCC đang bán. */
  chiCoNhaCungCap?: boolean;
  gomKhuon?: boolean;
  loc?: (m: MatHangOption) => boolean;
}) {
  const [text, setText] = useState(hangTen ?? "");
  const [opts, setOpts] = useState<MatHangOption[]>([]);
  // Đang chờ máy chủ trả gợi ý cho chữ vừa gõ: chưa có kết quả thì KHÔNG được báo "Không có trong
  // danh mục" — câu đó hiện nửa giây rồi mới ra đúng hàng, người dùng tưởng hàng chưa khai.
  const [dangTim, setDangTim] = useState(false);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [rect, setRect] = useState<{ top: number; left: number; width: number } | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setText(hangTen ?? "");
  }, [hangTen]);

  // Tìm (debounce) khi đang mở + gõ.
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setDangTim(true);
    const t = setTimeout(() => {
      api.matHang
        .tim(token, text.trim() || null, 20, chiCoNhaCungCap, gomKhuon)
        .then((r) => {
          if (!cancelled) {
            setOpts(loc ? r.filter(loc) : r);
            setActive(0);
          }
        })
        .catch(() => {})
        .finally(() => {
          if (!cancelled) setDangTim(false);
        });
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [text, open, token, loc, chiCoNhaCungCap, gomKhuon]);

  function reposition() {
    const el = inputRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setRect({ top: r.bottom + 4, left: r.left, width: r.width });
  }

  useLayoutEffect(() => {
    if (open) reposition();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    window.addEventListener("resize", reposition);
    window.addEventListener("scroll", reposition, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("resize", reposition);
      window.removeEventListener("scroll", reposition, true);
    };
  }, [open]);

  function pick(m: MatHangOption) {
    setText(m.ten);
    setOpen(false);
    onPick(m);
  }

  const list = (
    <ul
      className="kho-combo__list"
      role="listbox"
      style={rect ? { top: rect.top, left: rect.left, width: rect.width } : undefined}
    >
      {opts.map((o, i) => (
        <li
          key={`${o.hang_loai}:${o.hang_id}`}
          role="option"
          aria-selected={i === active}
          className={`kho-combo__opt${i === active ? " is-active" : ""}`}
          title={`${o.ten} — ${o.nhom} · ${o.ma}`}
          onMouseEnter={() => setActive(i)}
          onMouseDown={(e) => {
            e.preventDefault();
            pick(o);
          }}
        >
          {/* CHỈ HIỆN TÊN (chủ chốt 29/08/2026: *"chỉ hiện tên vật tư thôi"*). Trước đây có
              thêm chip nhóm ("Giấy" · "Vật tư khác" · "Thành phẩm") để phòng hai mặt hàng trùng
              tên ở hai nhóm — nhưng nó chiếm chỗ trong một dòng gợi ý vốn đã hẹp, mà ca trùng
              tên là hiếm. Nhóm chuyển xuống `title` của dòng: rê chuột vẫn tra được, không còn
              chen vào giữa tên và mã. */}
          <span className="kho-combo__name">{o.ten}</span>
          <span className="kho-combo__code">{o.ma}</span>
        </li>
      ))}
      {opts.length === 0 && (
        <li className="kho-combo__empty" role="presentation">
          {dangTim
            ? "Đang tìm…"
            : chiCoNhaCungCap
            ? "Chưa có NCC nào khai bán mặt hàng này. Hãy khai ở Nhà cung cấp trước."
            : "Không có trong danh mục — khai ở Cấu hình danh mục → Giấy / Vật tư khác."}
        </li>
      )}
    </ul>
  );

  return (
    <div className="kho-combo" ref={rootRef}>
      <input
        ref={inputRef}
        className="rc-input kho-combo__input"
        value={text}
        disabled={disabled}
        placeholder={placeholder}
        aria-label="Vật tư"
        autoComplete="off"
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
            setActive((a) => Math.min(a + 1, Math.max(0, opts.length - 1)));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter") {
            if (!open) return;
            e.preventDefault();
            if (active < opts.length) pick(opts[active]);
          } else if (e.key === "Escape") {
            // Danh sách đang xổ thì Esc chỉ gập nó — nuốt phím để hộp thoại/drawer chứa ô này
            // (chúng nhường phím đã `defaultPrevented`) không đóng theo, mất cả biểu mẫu.
            if (open) e.preventDefault();
            setOpen(false);
          }
        }}
      />
      {open && createPortal(list, document.body)}
    </div>
  );
}

/** Ô CHỌN ĐƠN VỊ theo mặt hàng đang chọn.
 *
 *  Danh sách KHÔNG cố định: nó là "đơn vị gốc + mọi đơn vị đổi được với nó", tính riêng cho từng
 *  mặt hàng (giấy đếm kg thì thấy kg/g/tấn; keo khai quy cách thùng thì thấy thêm thùng). Vì thế
 *  không tái dùng được ô chọn đơn vị dùng-chung nào — phải hỏi server theo mặt hàng.
 *
 *  Mặt hàng chưa khai đơn vị gốc → khoá ô + hiện nguyên văn `ly_do` để người dùng biết đi đâu sửa,
 *  thay vì đưa một ô rỗng không giải thích.
 */
export function DonViChonTheoHang({
  token,
  hangLoai,
  hangId,
  value,
  onChange,
  onQuyDoi,
  disabled = false,
  chiDoc = false,
  heSoDaLuu = null,
  gon = false,
  nhomDangTon,
}: {
  token: string;
  hangLoai: HangLoai | null;
  hangId: number | null;
  value: string;
  onChange: (ma: string, heSoVeGoc: number | null) => void;
  /** Hệ số quy đổi của ĐƠN VỊ ĐANG CHỌN về đơn vị gốc — bắn cả khi dòng nạp sẵn từ DB, không chỉ
   *  lúc người dùng bấm đổi (`onChange`). Thiếu nó thì dòng cũ không có gì để quy đổi hiển thị.
   *  `heSoVeGoc` = 1 đơn vị này bằng bao nhiêu đơn vị gốc (dùng CHIA để ra giá/đơn-vị-gốc).
   *  `goc` = MÃ đơn vị gốc của họ chứa đơn vị đang chọn — giấy có hai họ (tờ, kg) nên nơi gọi cần nó
   *  để khớp tồn đúng dòng (mã + khổ + đơn vị gốc). */
  onQuyDoi?: (info: { donViGocTen: string; heSoVeGoc: number; goc?: string } | null) => void;
  disabled?: boolean;
  /** CHỈ ĐỌC — hiện đơn vị của mặt hàng, KHÔNG cho chọn đơn vị quy đổi.
   *
   *  • Yêu cầu mua hàng (12/08/2026): người đề nghị mua không phải người quyết đơn vị giao dịch.
   *  • Nhà cung cấp (15/08/2026): *"2 nhà cung cấp cùng bán 1 sản phẩm, 1 bên ghi cái 1 bên ghi
   *    con thì sao"* — chủ chốt chốt lấy đơn vị gốc, không cho chọn. Đánh đổi đã nêu rõ và đã
   *    được chấp nhận: NCC báo giá theo ram/tấn phải tự quy về đơn vị gốc trước khi nhập.
   *
   *  Dòng CŨ đã lưu đơn vị quy đổi thì hiện ĐÚNG đơn vị đã lưu, không viết lại: đổi "ram" thành
   *  "tờ" mà giữ nguyên số tiền là biến 250.000 đ/ram thành 250.000 đ/tờ — sai gấp 500 lần.
   *
   *  Màn Kho GIỮ NGUYÊN ô chọn: nhập/xuất kho theo thùng, bao là việc có thật. */
  chiDoc?: boolean;
  /** Hệ số về gốc máy chủ đã tính cho dòng ĐÃ LƯU — chỉ để ô hiện đúng chữ (kèm "(gốc)" khi = 1)
   *  NGAY lúc mở, trong khi danh sách đơn vị còn đang nạp. */
  heSoDaLuu?: number | null;
  /** Ô đơn vị nằm TRONG ô số lượng hẹp (form Yêu cầu nhập xuất): bỏ hậu tố "(gốc)" — chữ đó đè lên
   *  mũi tên, còn người xin kho chỉ cần thấy "tờ", "kg". Danh sách thả xuống vẫn đủ đơn vị. */
  gon?: boolean;
  /** Xuất kho: vật tư khác chỉ cho chọn đơn vị thêm (thùng…) khi kho còn lô đếm theo nó. Truyền danh
   *  sách đơn vị gốc của các lô đang tồn; không truyền thì hiện đủ (nhập kho, điều chuyển giữ như cũ).
   *  Đơn vị đang chọn của dòng cũ vẫn được giữ trong danh sách. */
  nhomDangTon?: string[];
}) {
  // Tên đơn vị cho khung hình đầu (trước khi danh sách đơn vị về) — không nạp thì hiện mã "cai".
  useNapTenDonVi();
  // Giấy / vật tư khác khai nhiều đơn vị (10/10/2026): danh sách GỘP nhóm của mọi đơn vị đã khai,
  // mỗi dòng mang `goc` của nhóm nó — hệ số về gốc chỉ có nghĩa trong CÙNG nhóm (tờ và kg không quy
  // đổi lẫn nhau).
  const [ds, setDs] = useState<{
    ma: string; ten: string; he_so_ve_goc: number; la_goc: boolean; goc?: string; goc_ten?: string;
  }[]>([]);
  const [lyDo, setLyDo] = useState<string | null>(null);
  // Callback giữ trong ref: nơi gọi hay truyền arrow inline, đưa thẳng vào deps là vòng lặp render.
  const quyDoiRef = useRef(onQuyDoi);
  quyDoiRef.current = onQuyDoi;

  useEffect(() => {
    if (!hangLoai || !hangId) {
      setDs([]);
      setLyDo(null);
      return;
    }
    let alive = true;
    api.matHang
      .donVi(token, hangLoai, hangId)
      .then((r) => {
        if (!alive) return;
        setDs(r.ds);
        setLyDo(r.ly_do);
        // Chưa chọn đơn vị → mặc định ĐƠN VỊ GỐC, khỏi bắt người ta chọn lại thứ hiển nhiên.
        if (!value && r.don_vi_goc) {
          const goc = r.ds.find((d) => d.ma === r.don_vi_goc) ?? r.ds.find((d) => d.la_goc);
          onChange(r.don_vi_goc, goc ? goc.he_so_ve_goc : 1);
        }
      })
      .catch(() => {
        if (alive) {
          setDs([]);
          setLyDo("Không tải được danh sách đơn vị.");
        }
      });
    return () => {
      alive = false;
    };
    // `value`/`onChange` cố tình KHÔNG nằm trong deps: chỉ nạp lại khi ĐỔI MẶT HÀNG, không phải
    // mỗi lần người dùng đổi đơn vị.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, hangLoai, hangId]);

  // Dòng cũ có thể lưu TÊN đơn vị ("cái") thay vì mã ("cai") — máy chủ nhận cả hai (mg 0341 đã
  // dọn dữ liệu, cửa ghi nay lưu mã). So theo mã TRƯỚC, không khớp thì so theo tên; không có bước
  // này thì hệ số không tìm ra và <select> lặng lẽ hiện lựa chọn ĐẦU TIÊN như thể đúng.
  const chuan = (value ?? "").trim().toLowerCase();
  const dangChon =
    ds.find((d) => d.ma === value) ??
    (chuan ? ds.find((d) => (d.ten ?? "").trim().toLowerCase() === chuan) : undefined);

  // Xuất kho vật tư khác: đơn vị thêm chỉ hiện khi kho còn lô đếm theo nó; nhóm của ĐVT chính và
  // đơn vị dòng đang chọn luôn còn.
  const dsChon = (() => {
    if (!nhomDangTon || hangLoai !== "vat_tu") return ds;
    const chinh = ds.find((d) => d.la_goc)?.goc;
    return ds.filter((d) => !d.goc || d.goc === chinh || nhomDangTon.includes(d.goc) || d.ma === dangChon?.ma);
  })();

  // Báo hệ số của đơn vị ĐANG chọn mỗi khi danh sách hoặc lựa chọn đổi.
  useEffect(() => {
    if (!quyDoiRef.current) return;
    const dv = dangChon;
    // Gốc của ĐÚNG họ đơn vị đang chọn: danh sách gộp của giấy có hai dòng `la_goc` (tờ, kg).
    const goc = ds.find((d) => d.la_goc && (dv?.goc == null || d.goc === dv.goc));
    const tenGoc = dv?.goc_ten || goc?.ten;
    quyDoiRef.current(
      tenGoc && dv && dv.he_so_ve_goc > 0
        ? { donViGocTen: tenGoc, heSoVeGoc: dv.he_so_ve_goc, goc: dv.goc ?? goc?.ma }
        : null,
    );
  }, [ds, dangChon]);

  if (lyDo) {
    return (
      <span className="kho-dv__loi" title={lyDo}>
        ⚠ {lyDo}
      </span>
    );
  }
  if (chiDoc) {
    const dvHien = dangChon ?? ds.find((d) => d.la_goc);
    // `||` chứ KHÔNG phải `??`: chưa chọn vật tư thì `value` là CHUỖI RỖNG, mà `??` chỉ bắt
    // null/undefined ⇒ ô hiện ra trống trơn, trông như một ô nhập vỡ.
    const chu = dvHien?.ten || value || "—";
    return (
      <span
        className={`kho-dv__ro${dvHien ? "" : " kho-dv__ro--trong"}`}
        title={dvHien ? `Đơn vị của mặt hàng: ${dvHien.ten}` : "Chọn vật tư trước"}
      >
        {chu}
      </span>
    );
  }
  if (gon) {
    return (
      <DonViMenu
        ds={dsChon}
        chu={dangChon?.ten || (value ? tenDonVi(value) ?? value : "—")}
        ma={dangChon?.ma ?? value}
        disabled={disabled}
        onChon={(d) => onChange(d.ma, d.he_so_ve_goc)}
      />
    );
  }
  // Mã khai từ hai đơn vị trở lên (giấy tờ + kg, keo kg + thùng): mỗi nhóm một gốc, không quy đổi
  // lẫn nhau — gắn "(gốc)" thì danh sách có hai chữ "(gốc)" khó hiểu, nên chỉ hiện tên đơn vị như
  // cột ĐVT ở kho (10/10/2026). Mã một nhóm vẫn giữ chữ "(gốc)".
  const anGoc = gon || new Set(ds.map((d) => d.goc).filter(Boolean)).size >= 2;
  return (
    <select
      className="rc-input"
      style={{ minWidth: 88 }}
      value={dangChon?.ma ?? value}
      disabled={disabled || ds.length === 0}
      aria-label="Đơn vị tính"
      onChange={(e) => {
        const d = ds.find((x) => x.ma === e.target.value);
        onChange(e.target.value, d ? d.he_so_ve_goc : null);
      }}
    >
      {/* Đang chờ danh sách đơn vị: hiện LUÔN đơn vị đã lưu (tên đọc từ danh mục) thay vì "—",
          để ô không nháy từ gạch sang chữ khi danh sách về. */}
      {ds.length === 0 && (
        <option value={value}>
          {value ? `${tenDonVi(value) ?? value}${heSoDaLuu === 1 && !anGoc ? " (gốc)" : ""}` : "—"}
        </option>
      )}
      {dsChon.map((d) => (
        <option key={d.ma} value={d.ma}>
          {d.ten}
          {d.la_goc && !anGoc ? " (gốc)" : ""}
        </option>
      ))}
    </select>
  );
}

/** Menu đơn vị gọn nằm trong ô số lượng (form Yêu cầu nhập xuất). Hộp chọn gốc của trình duyệt thả
 *  danh sách RỘNG BẰNG CHÍNH NÓ (vài chục px, chữ "tờ"/"ram" dính nhau) và tự vẽ thêm vòng focus
 *  lồng trong viền ô — nên ở đây tự vẽ: nút chữ + mũi tên, danh sách đủ rộng, mỗi đơn vị kèm quy đổi
 *  về đơn vị gốc ("ram = 500 tờ"). Chỉ một đơn vị thì chỉ hiện chữ, không có gì để chọn. */
function DonViMenu({
  ds,
  chu,
  ma,
  disabled,
  onChon,
}: {
  ds: { ma: string; ten: string; he_so_ve_goc: number; la_goc: boolean; goc?: string }[];
  chu: string;
  ma: string;
  disabled?: boolean;
  onChon: (d: { ma: string; ten: string; he_so_ve_goc: number; la_goc: boolean }) => void;
}) {
  const [mo, setMo] = useState(false);
  const [viTri, setViTri] = useState<{ top: number; right: number } | null>(null);
  const nutRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  // Gốc của ĐÚNG nhóm chứa dòng `d` — danh sách gộp nhiều nhóm có nhiều dòng `la_goc`.
  const gocCua = (d: { goc?: string }) => ds.find((x) => x.la_goc && (d.goc == null || x.goc === d.goc));

  useEffect(() => {
    if (!mo) return;
    const neo = () => {
      const r = nutRef.current?.getBoundingClientRect();
      if (r) setViTri({ top: r.bottom + 6, right: window.innerWidth - r.right });
    };
    neo();
    const dong = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!nutRef.current?.contains(t) && !listRef.current?.contains(t)) setMo(false);
    };
    const phim = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setMo(false);
        nutRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", dong);
    document.addEventListener("keydown", phim, true);
    window.addEventListener("scroll", neo, true);
    window.addEventListener("resize", neo);
    return () => {
      document.removeEventListener("mousedown", dong);
      document.removeEventListener("keydown", phim, true);
      window.removeEventListener("scroll", neo, true);
      window.removeEventListener("resize", neo);
    };
  }, [mo]);

  if (ds.length <= 1) return <span className="kho-dv__chu">{chu}</span>;
  return (
    <>
      <button
        ref={nutRef}
        type="button"
        className="kho-dv__nut"
        aria-label="Đơn vị tính"
        aria-haspopup="listbox"
        aria-expanded={mo}
        disabled={disabled}
        onClick={() => setMo((v) => !v)}
      >
        {chu}
        <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
          <path d="M2 3.5 5 6.5 8 3.5" fill="none" stroke="currentColor" strokeWidth="1.4" />
        </svg>
      </button>
      {mo &&
        createPortal(
          <ul
            ref={listRef}
            className="kho-combo__list kho-dv__ds"
            role="listbox"
            style={viTri ? { top: viTri.top, right: viTri.right, left: "auto" } : undefined}
          >
            {ds.map((d) => {
              const goc = gocCua(d);
              return (
                <li
                  key={d.ma}
                  role="option"
                  aria-selected={d.ma === ma}
                  className={`kho-combo__opt${d.ma === ma ? " is-active" : ""}`}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onChon(d);
                    setMo(false);
                  }}
                >
                  <span className="kho-combo__name">{d.ten}</span>
                  <span className="kho-dv__hs">
                    {d.la_goc || !goc ? "" : `= ${d.he_so_ve_goc.toLocaleString("vi-VN")} ${goc.ten}`}
                  </span>
                </li>
              );
            })}
          </ul>,
          document.body,
        )}
    </>
  );
}
