// Ô chọn khách hàng dùng chung: danh sách tìm khách của dải Khách hàng ở Phiếu tính giá
// (DaiKhachHang) tách ra để màn khác dùng lại cùng cách bày. Tìm ở MÁY CHỦ, đúng phạm vi Khách hàng
// của người dùng.
import { useEffect, useId, useRef, useState, type KeyboardEvent as PhimReact, type ReactNode } from "react";
import { Building2, Check, ChevronDown, Plus, User, X } from "lucide-react";
import { api, type CustomerContact, type CustomerRow } from "../api/client";
import { useAuth } from "../auth/useAuth";
import "./dai-khach-hang.css";

const phuMst = (k: CustomerRow) => (k.tax_code ? <span>MST {k.tax_code}</span> : null);

/** Ô tìm + danh sách khách, nằm trong khung `.dkh__pop`. Chọn bằng chuột, hoặc bằng phím: mũi tên lên xuống
 *  đổi dòng đang tô, Enter chọn dòng đó (chưa tô dòng nào thì Enter không làm gì), Esc do khung chứa đóng. */
export function DsTimKhach({
  chonId,
  onChon,
  goiY = "Gõ tên, mã hoặc mã số thuế",
  phu = phuMst,
}: {
  chonId: number | null;
  onChon: (k: CustomerRow) => void;
  goiY?: string;
  /** Mẩu phụ sau mã khách ở từng dòng; mặc định MST. */
  phu?: (k: CustomerRow) => ReactNode;
}) {
  const { token } = useAuth();
  const [tim, setTim] = useState("");
  const [khachs, setKhachs] = useState<CustomerRow[]>([]);
  const [dangTim, setDangTim] = useState(true);
  /** Dòng đang tô bằng phím; -1 = chưa tô dòng nào. */
  const [tro, setTro] = useState(-1);
  const idDs = useId();
  const dsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!token) return;
    setDangTim(true);
    const h = window.setTimeout(() => {
      api.customers
        .list(token, { q: tim.trim() || undefined, size: 20, sort: "name" })
        .then((r) => {
          setKhachs(r.items);
          setTro(-1);
        })
        .catch(() => setKhachs([]))
        .finally(() => setDangTim(false));
    }, 200);
    return () => window.clearTimeout(h);
  }, [tim, token]);

  // Dòng tô bằng phím luôn nằm trong tầm nhìn khi danh sách dài hơn khung.
  useEffect(() => {
    if (tro < 0) return;
    dsRef.current?.querySelector<HTMLElement>(`[data-tro="${tro}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [tro]);

  function phim(e: PhimReact<HTMLInputElement>) {
    const dem = khachs.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (dem === 0) return;
      e.preventDefault();
      setTro((t) => (e.key === "ArrowDown" ? (t + 1) % dem : t <= 0 ? dem - 1 : t - 1));
    } else if (e.key === "Enter") {
      // Luôn chặn Enter: ô nằm trong form (ngăn ghi chứng từ, tạo đơn) thì Enter không được gửi form.
      e.preventDefault();
      if (tro >= 0 && khachs[tro]) onChon(khachs[tro]);
    }
  }

  return (
    <div ref={dsRef} className="dkh__ds">
      <input
        autoFocus
        className="dkh__search"
        placeholder={goiY}
        value={tim}
        onChange={(e) => setTim(e.target.value)}
        onKeyDown={phim}
        aria-label="Tìm khách hàng"
        role="combobox"
        aria-expanded={khachs.length > 0}
        aria-controls={idDs}
        aria-autocomplete="list"
        aria-activedescendant={tro >= 0 && khachs[tro] ? `${idDs}-${tro}` : undefined}
      />
      <div id={idDs} role="listbox" aria-label="Khách hàng">
      {khachs.map((k, i) => (
        <button
          type="button"
          key={k.id}
          id={`${idDs}-${i}`}
          role="option"
          tabIndex={-1}
          aria-selected={k.id === chonId}
          data-tro={i}
          className={`dkh__opt${k.id === chonId ? " is-sel" : ""}${i === tro ? " is-tro" : ""}`}
          onMouseEnter={() => setTro(i)}
          onClick={() => onChon(k)}
        >
          <span>
            <span className="dkh__opt-t">{k.name}</span>
            <span className="dkh__opt-d">
              <span className="dkh__tag">{k.code}</span>
              {phu(k)}
            </span>
          </span>
          <Check size={14} className="dkh__ck" aria-hidden="true" />
        </button>
      ))}
      </div>
      {!dangTim && khachs.length === 0 && (
        <div className="dkh__none">Không tìm thấy khách trong phạm vi bạn được xem.</div>
      )}
    </div>
  );
}

export type KhachDaChon = { id: number; name: string; code?: string | null; phone?: string | null };

const phuSdt = (k: CustomerRow) => (k.phone ? <span>{k.phone}</span> : null);

/** Khung một ô chọn đứng riêng (cùng khuôn ô đầu của dải ở Phiếu tính giá): bấm mở danh sách tìm, bấm ra
 *  ngoài hoặc Esc thì gập. `children` dựng danh sách; chọn xong gọi `dong()`. */
export function OChonMot({
  nhan,
  value,
  trong,
  khoa,
  gon,
  onBo,
  children,
}: {
  nhan: string;
  value: { name: string; code?: string | null; phone?: string | null } | null;
  /** Chữ mời khi chưa chọn. */
  trong: string;
  khoa?: boolean;
  /** Dạng một dòng cho form đã có nhãn riêng bên trên: ô chỉ hiện tên, không lặp nhãn. */
  gon?: boolean;
  /** Dạng gọn, ô được để trống: có giá trị thì hiện nút × bỏ chọn. */
  onBo?: () => void;
  children: (dong: () => void) => ReactNode;
}) {
  const [mo, setMo] = useState(false);
  const goc = useRef<HTMLDivElement>(null);
  const nut = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);

  // Dạng gọn nằm trong ngăn cuộn: cuộn cho lộ trọn danh sách, không thì phần dưới lấp sau chân ngăn.
  // Theo dõi kích thước vì kết quả tìm về sau khi danh sách đã mở.
  useEffect(() => {
    const p = pop.current;
    if (!mo || !gon || !p || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => p.scrollIntoView?.({ block: "nearest" }));
    ro.observe(p);
    return () => ro.disconnect();
  }, [mo, gon]);

  useEffect(() => {
    if (!mo) return;
    const dong = (e: MouseEvent) => {
      if (goc.current && !goc.current.contains(e.target as Node)) setMo(false);
    };
    // Esc chỉ gập danh sách (không đóng cả ngăn chứa nó) và trả con trỏ về ô.
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      setMo(false);
      nut.current?.focus();
    };
    document.addEventListener("mousedown", dong);
    document.addEventListener("keydown", esc, true);
    return () => {
      document.removeEventListener("mousedown", dong);
      document.removeEventListener("keydown", esc, true);
    };
  }, [mo]);

  return (
    <div className={`dkh dkh--sua dkh--mot${gon ? " dkh--gon" : ""}`} ref={goc}>
      <button
        ref={nut}
        type="button"
        className={`dkh__o${mo ? " is-open" : ""}`}
        disabled={khoa}
        aria-expanded={mo}
        aria-label={gon ? `${nhan}: ${value?.name ?? trong}` : undefined}
        onClick={() => setMo((v) => !v)}
      >
        {gon ? (
          <>
            <span className={value ? "dkh__ten" : "dkh__moi"}>{value?.name ?? trong}</span>
            <ChevronDown size={14} className="dkh__chev" aria-hidden="true" />
          </>
        ) : (
          <>
            <div className="dkh__k">
              <Building2 size={13} aria-hidden="true" />
              {nhan}
              <ChevronDown size={13} className="dkh__chev" aria-hidden="true" />
            </div>
            {value ? (
              <>
                <div className="dkh__v">{value.name}</div>
                {(value.code || value.phone) && (
                  <div className="dkh__s dkh__s--manh">
                    {value.code && <span>{value.code}</span>}
                    {value.phone && <span>{value.phone}</span>}
                  </div>
                )}
              </>
            ) : (
              <span className="dkh__empty">
                <Plus size={13} aria-hidden="true" />
                {trong}
              </span>
            )}
          </>
        )}
      </button>
      {gon && value && onBo && !khoa && (
        <button
          type="button"
          className="dkh__bo"
          aria-label={`Bỏ ${nhan.toLowerCase()}`}
          title={`Bỏ ${nhan.toLowerCase()}`}
          onClick={() => {
            setMo(false);
            onBo();
            nut.current?.focus();
          }}
        >
          <X size={15} aria-hidden="true" />
        </button>
      )}
      {mo && (
        <div ref={pop} className="dkh__pop dkh__pop--kh">
          {children(() => {
            setMo(false);
            nut.current?.focus();
          })}
        </div>
      )}
    </div>
  );
}

/** Một ô Khách hàng đứng riêng. */
export function OChonKhach({
  value,
  onChange,
  khoa,
  gon,
  onBo,
}: {
  value: KhachDaChon | null;
  onChange: (k: KhachDaChon) => void;
  khoa?: boolean;
  gon?: boolean;
  onBo?: () => void;
}) {
  return (
    <OChonMot nhan="Khách hàng" trong="Chọn khách hàng" value={value} khoa={khoa} gon={gon} onBo={onBo}>
      {(dong) => (
        <DsTimKhach
          chonId={value?.id ?? null}
          // Dạng gọn chỉ rộng bằng một cột form: câu dài bị cắt đuôi.
          goiY={gon ? "Tên, số điện thoại, MST" : "Gõ tên, số điện thoại hoặc mã số thuế"}
          phu={phuSdt}
          onChon={(k) => {
            dong();
            if (k.id !== value?.id) onChange({ id: k.id, name: k.name, code: k.code, phone: k.phone });
          }}
        />
      )}
    </OChonMot>
  );
}

/** Ô chọn người liên hệ của một khách (docs/design-ha-phuong-30-11-2026.md phần 2): danh bạ của khách, người
 *  đã ngừng dùng không chọn được (người đang chọn sẵn vẫn hiện). `value` = id người đang chọn, null = để
 *  trống. Mỗi lần nạp danh bạ của khách (chọn / đổi khách): đang trống hoặc người đang chọn không thuộc
 *  khách này ⇒ `onChange` nhận liên hệ chính (null nếu khách chưa có ai). */
export function OChonLienHe({
  customerId,
  value,
  onChange,
  choTrong = false,
  giuNguyenLanDau = false,
  tenSan = null,
  onBoTrong,
  khoa,
}: {
  customerId: number | null;
  value: number | null;
  onChange: (id: number | null) => void;
  /** Cho chọn "Không ghi người liên hệ". */
  choTrong?: boolean;
  /** Chứng từ đã có (mở Sửa): lần nạp đầu giữ nguyên kể cả khi đang trống. */
  giuNguyenLanDau?: boolean;
  /** Người nhận đang ghi trên chứng từ nhưng không nằm trong danh bạ (lấy từ hồ sơ khách): hiện khi
   *  `value` trống, để ô hiện đúng cái sẽ lưu. */
  tenSan?: { name: string; phone: string | null } | null;
  /** Người dùng tự bấm "Không ghi người nhận" (khác với ô trống vì khách chưa có danh bạ). */
  onBoTrong?: () => void;
  khoa?: boolean;
}) {
  const { token } = useAuth();
  const [ds, setDs] = useState<CustomerContact[] | null>(null);
  const [mo, setMo] = useState(false);
  const goc = useRef<HTMLDivElement>(null);
  const lanDau = useRef(true);
  const giaTri = useRef(value);
  giaTri.current = value;

  useEffect(() => {
    if (!token || customerId == null) { setDs(null); return; }
    let huy = false;
    api.customers.contacts(token, customerId).then((r) => {
      if (huy) return;
      setDs(r.items);
      const dau = lanDau.current;
      lanDau.current = false;
      const v = giaTri.current;
      if (dau && giuNguyenLanDau) return;
      if (v == null || !r.items.some((c) => c.id === v)) {
        const dung = r.items.filter((c) => c.active !== false);
        const chinh = (dung.find((c) => c.is_primary) ?? dung[0])?.id ?? null;
        if (chinh !== v) onChange(chinh);
      }
    }).catch(() => { if (!huy) setDs([]); });
    return () => { huy = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, customerId]);

  useEffect(() => {
    if (!mo) return;
    const dong = (e: MouseEvent) => {
      if (goc.current && !goc.current.contains(e.target as Node)) setMo(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMo(false);
    document.addEventListener("mousedown", dong);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", dong);
      document.removeEventListener("keydown", esc);
    };
  }, [mo]);

  const dangChon = ds?.find((c) => c.id === value) ?? null;
  const chon = (ds ?? []).filter((c) => c.active !== false || c.id === value);
  const hien = dangChon ?? (value == null ? tenSan : null);

  return (
    <div className="dkh dkh--sua dkh--mot" ref={goc}>
      <button
        type="button"
        className={`dkh__o${mo ? " is-open" : ""}`}
        disabled={khoa || customerId == null}
        aria-expanded={mo}
        onClick={() => setMo((v) => !v)}
      >
        <div className="dkh__k">
          <User size={13} aria-hidden="true" />
          Người nhận
          <ChevronDown size={13} className="dkh__chev" aria-hidden="true" />
        </div>
        {hien ? (
          <>
            <div className="dkh__v">{hien.name}</div>
            {hien.phone && <div className="dkh__s dkh__s--manh"><span>{hien.phone}</span></div>}
          </>
        ) : (
          <span className="dkh__empty">
            {customerId == null ? "Chọn khách hàng trước" : choTrong ? "Không ghi người nhận" : "Chọn người nhận"}
          </span>
        )}
      </button>
      {mo && (
        <div className="dkh__pop" role="listbox">
          {choTrong && (
            <button type="button" className={`dkh__opt${value == null && !tenSan ? " is-sel" : ""}`}
              onClick={() => { setMo(false); onChange(null); onBoTrong?.(); }}>
              <span><span className="dkh__opt-t">Không ghi người nhận</span></span>
              <Check size={14} className="dkh__ck" aria-hidden="true" />
            </button>
          )}
          {chon.length ? chon.map((c) => (
            <button type="button" key={c.id} className={`dkh__opt${c.id === value ? " is-sel" : ""}`}
              onClick={() => { setMo(false); onChange(c.id); }}>
              <span>
                <span className="dkh__opt-t">
                  {c.name}
                  {c.is_primary && <span className="dkh__tag">liên hệ chính</span>}
                  {c.active === false && <span className="dkh__tag">đã ngừng</span>}
                </span>
                <span className="dkh__opt-d">
                  {c.title && <span>{c.title}</span>}
                  {c.phone && <span>{c.phone}</span>}
                </span>
              </span>
              <Check size={14} className="dkh__ck" aria-hidden="true" />
            </button>
          )) : (
            <div className="dkh__none">{ds == null ? "Đang tải…" : "Khách chưa khai người liên hệ. Thêm ở hồ sơ khách hàng."}</div>
          )}
        </div>
      )}
    </div>
  );
}
