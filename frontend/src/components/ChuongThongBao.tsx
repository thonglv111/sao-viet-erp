// Quả chuông thông báo ở góc phải thanh đầu, ngay trái ô tài khoản, có ở mọi màn.
// Số = tổng dòng CHƯA XEM của người đăng nhập, gộp mọi kênh (máy chủ tính, cùng luật thấy với chấm đỏ
// thanh bên). Bấm chuông: các dòng gần nhất, mới trên cùng. Bấm một dòng: mở đúng chứng từ và đánh dấu
// đã xem theo KÊNH (chấm đỏ của kênh đó tắt cùng lúc). Tự nạp lại khi `nhacChuong()` được gọi (SSE).
import { useCallback, useEffect, useRef, useState } from "react";
import { authed } from "../api/client";
import { navCuaKenh } from "../lib/thongBaoMan";
import type { NavParams } from "./AppShell";
import { Icon } from "./Icons";
import "./chuong-thong-bao.css";

interface ChuongDong {
  khoa: string;
  nguon: "moi" | "cu";
  id: number;
  cau: string;
  chi_tiet: string | null;
  nguoi_lam: string | null;
  luc: string;
  chua_xem: boolean;
  dich: { kenh: string | null; nav: string | null; params: Record<string, unknown> };
}
interface ChuongDuLieu {
  chua_xem: number;
  dong: ChuongDong[];
}

const SU_KIEN = "svn:chuong-doi";
/** Báo cho quả chuông nạp lại (có dòng mới, hoặc một kênh vừa được đánh dấu đã xem). */
export function nhacChuong(): void {
  window.dispatchEvent(new Event(SU_KIEN));
}

const goi = {
  dem: (token: string) => authed<{ chua_xem: number }>("/api/module-notifications/chuong/dem", token),
  ds: (token: string) => authed<ChuongDuLieu>("/api/module-notifications/chuong", token),
  docKenh: (token: string, kenh: string) =>
    authed<void>(`/api/module-notifications/${kenh}/mark-read`, token, { method: "POST" }),
  docCu: (token: string, id: number) =>
    authed<void>(`/api/notifications/${id}/read`, token, { method: "POST" }),
  docHet: (token: string) =>
    authed<void>("/api/module-notifications/chuong/danh-dau-het", token, { method: "POST" }),
};

function gioHienThi(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const cungNgay = d.toDateString() === new Date().toDateString();
  const gio = d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false });
  return cungNgay ? gio : `${gio} ${d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" })}`;
}

interface Props {
  token: string;
  onMo: (id: string, params?: NavParams) => void;
}

export function ChuongThongBao({ token, onMo }: Props) {
  const [so, setSo] = useState(0);
  const [mo, setMo] = useState(false);
  const [dong, setDong] = useState<ChuongDong[] | null>(null);
  const goc = useRef<HTMLDivElement>(null);
  const moRef = useRef(mo);
  moRef.current = mo;

  const nap = useCallback(() => {
    if (moRef.current) {
      goi.ds(token).then((r) => { setSo(r.chua_xem); setDong(r.dong); }).catch(() => {});
    } else {
      goi.dem(token).then((r) => setSo(r.chua_xem)).catch(() => {});
    }
  }, [token]);

  useEffect(() => {
    nap();
    window.addEventListener(SU_KIEN, nap);
    return () => window.removeEventListener(SU_KIEN, nap);
  }, [nap]);

  useEffect(() => {
    if (!mo) return;
    nap();
    const ngoai = (e: MouseEvent) => {
      if (goc.current && !goc.current.contains(e.target as Node)) setMo(false);
    };
    const phim = (e: KeyboardEvent) => { if (e.key === "Escape") setMo(false); };
    document.addEventListener("mousedown", ngoai);
    document.addEventListener("keydown", phim);
    return () => {
      document.removeEventListener("mousedown", ngoai);
      document.removeEventListener("keydown", phim);
    };
  }, [mo, nap]);

  function bamDong(d: ChuongDong) {
    setMo(false);
    // Tắt ngay trên màn: mọi dòng cùng kênh (hoặc đúng dòng cũ) thành đã xem; số lấy lại từ máy chủ.
    setDong((ds) => ds && ds.map((x) =>
      (d.nguon === "cu" ? x.khoa === d.khoa : x.nguon === "moi" && x.dich.kenh === d.dich.kenh)
        ? { ...x, chua_xem: false } : x));
    const xong = d.nguon === "cu"
      ? goi.docCu(token, d.id)
      : d.dich.kenh ? goi.docKenh(token, d.dich.kenh) : Promise.resolve();
    void xong.catch(() => {}).finally(nhacChuong);
    const nav = d.dich.kenh ? navCuaKenh(d.dich.kenh) : null;
    if (nav) onMo(nav, d.dich.params as NavParams);
  }

  function docHet() {
    setDong((ds) => ds && ds.map((x) => ({ ...x, chua_xem: false })));
    setSo(0);
    void goi.docHet(token).catch(() => {}).finally(nhacChuong);
  }

  return (
    <div className="chuong" ref={goc}>
      <button
        type="button"
        id="topbar-chuong"
        className={`chuong__nut${mo ? " is-on" : ""}`}
        aria-label={so ? `Thông báo, ${so} chưa xem` : "Thông báo"}
        aria-haspopup="true"
        aria-expanded={mo}
        onClick={() => setMo((v) => !v)}
      >
        <Icon name="bell" size={20} />
        {so > 0 && <span className="chuong__so">{so > 99 ? "99+" : so}</span>}
      </button>

      {mo && (
        <div className="chuong__bang" role="dialog" aria-label="Thông báo">
          <div className="chuong__dau">
            <h2>Thông báo</h2>
            <button type="button" className="chuong__het" disabled={so === 0} onClick={docHet}>
              Đánh dấu đã xem hết
            </button>
          </div>
          <ul className="chuong__ds">
            {dong === null ? (
              <li className="chuong__trong">Đang tải…</li>
            ) : dong.length === 0 ? (
              <li className="chuong__trong">Chưa có thông báo nào trong 14 ngày qua.</li>
            ) : (
              dong.map((d) => (
                <li key={d.khoa}>
                  <button type="button" className="chuong__dong" onClick={() => bamDong(d)}>
                    <span className={`chuong__cham${d.chua_xem ? " is-moi" : ""}`} aria-hidden="true" />
                    <span className="chuong__chu">
                      <span className="chuong__cau">{d.cau}</span>
                      {d.chi_tiet && <span className="chuong__phu">{d.chi_tiet}</span>}
                      <span className="chuong__meta">
                        {d.nguoi_lam && <span>{d.nguoi_lam}</span>}
                        <span>{gioHienThi(d.luc)}</span>
                      </span>
                    </span>
                  </button>
                </li>
              ))
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
