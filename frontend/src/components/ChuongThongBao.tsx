// Quả chuông thông báo ở góc phải thanh đầu, ngay trái ô tài khoản, có ở mọi màn.
// Số = số chưa đọc của Hộp thư, bằng số ở tab "Chưa đọc" (`lib/demHopThu`) — không tự đếm riêng. Bấm chuông: các dòng gần nhất, mới trên cùng. Bấm một dòng: mở đúng chứng từ và đánh dấu
// đã xem theo KÊNH (chấm đỏ của kênh đó tắt cùng lúc). Tự nạp lại khi `nhacChuong()` được gọi (SSE).
import { useCallback, useEffect, useRef, useState } from "react";
import { authed } from "../api/client";
import { hopThuApi } from "../api/hopThu";
import { khoiPhucDuyet } from "./duyet/HoanDuyet";
import { nhacHopThu, useDemHopThu } from "../lib/demHopThu";
import { moHopThu, type DichHopThu } from "../lib/moHopThu";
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
  /** Mọi tin gộp vào dòng này (nhắc hạn của cùng một việc). */
  ma_tin?: string[];
  so_lan?: number;
}
interface ChuongDuLieu {
  chua_xem: number;
  dong: ChuongDong[];
}

const SU_KIEN = "svn:chuong-doi";
/** Báo cho quả chuông nạp lại (có dòng mới, hoặc một kênh vừa được đánh dấu đã xem). */
export function nhacChuong(): void {
  window.dispatchEvent(new Event(SU_KIEN));
  nhacHopThu();
}

const goi = {
  ds: (token: string) => authed<ChuongDuLieu>("/api/module-notifications/chuong", token),
  docKenh: (token: string, kenh: string) =>
    authed<void>(`/api/module-notifications/${kenh}/mark-read`, token, { method: "POST" }),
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
  const so = useDemHopThu(token)?.total ?? 0;
  const [mo, setMo] = useState(false);
  const [dong, setDong] = useState<ChuongDong[] | null>(null);
  const goc = useRef<HTMLDivElement>(null);
  const moRef = useRef(mo);
  moRef.current = mo;

  // Chuông có mặt ở mọi màn sau khi đăng nhập: chỗ hỏi lại những lần duyệt chưa có câu trả lời.
  useEffect(() => khoiPhucDuyet(token), [token]);

  const nap = useCallback(() => {
    if (moRef.current) goi.ds(token).then((r) => setDong(r.dong)).catch(() => {});
  }, [token]);

  useEffect(() => {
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
      (d.nguon === "cu" || d.dich.kenh === "duyet" || !d.dich.kenh ? x.khoa === d.khoa : x.nguon === "moi" && x.dich.kenh === d.dich.kenh)
        ? { ...x, chua_xem: false } : x));
    // Tin duyệt đọc riêng từng dòng (không tắt cả kênh) và mở đúng việc ở Hộp thư.
    if (d.dich.kenh === "duyet") {
      void hopThuApi.daDoc(token, d.ma_tin ?? [`moi:${d.id}`]).catch(() => {}).finally(nhacChuong);
      if (d.dich.params.quyTrinhLoai) {
        onMo("quy-trinh-duyet", d.dich.params as NavParams);
        return;
      }
      moHopThu(d.dich.params as DichHopThu);
      onMo("hop-thu");
      return;
    }
    // Không có kênh = người này không mở được màn đích: đọc đúng dòng đó, không nhảy đi đâu.
    const xong = d.nguon === "cu" || !d.dich.kenh
      ? hopThuApi.daDoc(token, d.ma_tin ?? [`${d.nguon}:${d.id}`])
      : goi.docKenh(token, d.dich.kenh);
    void xong.catch(() => {}).finally(nhacChuong);
    const nav = d.dich.kenh ? navCuaKenh(d.dich.kenh) : null;
    if (nav) onMo(nav, d.dich.params as NavParams);
  }

  function docHet() {
    setDong((ds) => ds && ds.map((x) => ({ ...x, chua_xem: false })));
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
                        {(d.so_lan ?? 1) > 1 && <span>{d.so_lan} lần</span>}
                      </span>
                    </span>
                  </button>
                </li>
              ))
            )}
          </ul>
          <button type="button" className="chuong__hopthu" onClick={() => { setMo(false); onMo("hop-thu"); }}>
            Mở Hộp thư
          </button>
        </div>
      )}
    </div>
  );
}
