// "Ủy quyền của tôi": nhờ người khác duyệt thay trong một khoảng ngày, và thu hồi. Mọi loại chứng từ.
import { useCallback, useEffect, useState } from "react";

import { duyetApi, type Delegation, type NguoiChon } from "../../api/duyet";
import { hopThuApi } from "../../api/hopThu";
import { useAuth } from "../../auth/useAuth";
import { ChonNgay } from "../../components/ChonNgay";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { phatToast } from "../../lib/toastNoi";
import { useDebounced } from "../../utils/useDebounced";
import { ngayNgan } from "./chu";

const TRANG: Record<Delegation["state"], { chu: string; sac: string }> = {
  active: { chu: "Đang hiệu lực", sac: "la" },
  scheduled: { chu: "Sắp tới", sac: "xanh" },
  ended: { chu: "Đã kết thúc", sac: "xam" },
  cancelled: { chu: "Đã thu hồi", sac: "do" },
};
const loiCua = (e: unknown) => (e instanceof Error && e.message ? e.message : "Chưa thực hiện được. Thử lại.");

export function UyQuyenCuaToi({ token, mo, onDong }: { token: string; mo: boolean; onDong: () => void }) {
  const toi = String(useAuth().user?.id ?? "");
  const [ds, setDs] = useState<Delegation[] | null>(null);
  const [tim, setTim] = useState("");
  const timTre = useDebounced(tim, 250);
  const [nguoi, setNguoi] = useState<NguoiChon[]>([]);
  const [chon, setChon] = useState<NguoiChon | null>(null);
  const [tu, setTu] = useState("");
  const [den, setDen] = useState("");
  const [chuyenCu, setChuyenCu] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangGui, setDangGui] = useState(false);

  const nap = useCallback(() => {
    hopThuApi.uyQuyen(token).then(setDs, (e) => { setDs([]); setLoi(loiCua(e)); });
  }, [token]);

  useEffect(() => {
    if (!mo) return;
    setTim(""); setChon(null); setTu(""); setDen(""); setLoi(null); setDs(null);
    nap();
  }, [mo, nap]);

  useEffect(() => {
    if (!mo || chon) return;
    let song = true;
    duyetApi.users(token, timTre).then(
      (ra) => { if (song) setNguoi(ra.filter((n) => n.id !== toi)); },
      () => { if (song) setNguoi([]); },
    );
    return () => { song = false; };
  }, [mo, chon, timTre, token, toi]);

  if (!mo) return null;

  async function lam(viec: () => Promise<unknown>, xong: string) {
    setDangGui(true);
    setLoi(null);
    try {
      await viec();
      phatToast(xong, "ok");
      setChon(null); setTu(""); setDen("");
      nap();
    } catch (e) {
      setLoi(loiCua(e));
    } finally {
      setDangGui(false);
    }
  }

  function luu() {
    if (!chon || !tu || !den) {
      setLoi("Chọn người duyệt thay, ngày bắt đầu và ngày kết thúc.");
      return;
    }
    void lam(
      () => hopThuApi.themUyQuyen(token, {
        toUserId: chon.id, startsAt: `${tu}T00:00:00`, endsAt: `${den}T23:59:00`, types: null, moveExisting: chuyenCu,
      }),
      "Đã ủy quyền.",
    );
  }

  return (
    <ConfirmDialog
      open
      wide
      title="Ủy quyền của tôi"
      message="Trong khoảng ngày đã chọn, người được ủy quyền duyệt thay bạn."
      confirmLabel="Ủy quyền"
      cancelLabel="Đóng"
      busy={dangGui}
      error={loi}
      closeOnBackdrop={false}
      onCancel={onDong}
      onConfirm={luu}
    >
      <div className="ht-uq">
        {ds === null ? (
          <p className="ht-uq__ghi" role="status">Đang tải…</p>
        ) : ds.length === 0 ? (
          <p className="ht-uq__ghi">Chưa có ủy quyền nào.</p>
        ) : (
          <ul className="ht-uq__ds">
            {ds.map((u) => (
              <li key={u.id}>
                <span>{u.fromUserId === toi ? `${u.toName ?? "?"} duyệt thay bạn` : `Bạn duyệt thay ${u.fromName ?? "?"}`}</span>
                <span className="ht-uq__ghi">{ngayNgan(u.startsAt)} đến {ngayNgan(u.endsAt)}</span>
                <span className={`ht-chip ht-chip--${TRANG[u.state].sac}`}>{TRANG[u.state].chu}</span>
                {u.fromUserId === toi && (u.state === "active" || u.state === "scheduled") && (
                  <button
                    type="button"
                    className="btn btn--secondary"
                    disabled={dangGui}
                    onClick={() => void lam(() => hopThuApi.huyUyQuyen(token, u.id), "Đã thu hồi.")}
                  >
                    Thu hồi
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        <div className="ht-uq__o">
          <span>Người duyệt thay</span>
          {chon ? (
            <div className="ht-uq__chon">
              <span>{chon.name}</span>
              <button type="button" className="btn btn--secondary" onClick={() => setChon(null)}>Đổi</button>
            </div>
          ) : (
            <>
              <input className="input" aria-label="Tìm người duyệt thay" placeholder="Gõ tên để tìm" value={tim} onChange={(e) => setTim(e.target.value)} />
              <ul className="ht-uq__nguoi">
                {nguoi.map((n) => (
                  <li key={n.id}>
                    <button type="button" onClick={() => setChon(n)}>
                      <span>{n.name}</span>
                      {n.unit && <span className="ht-uq__ghi">{n.unit}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
        <div className="ht-uq__ngay">
          <div className="ht-uq__o">
            <span>Từ ngày</span>
            <ChonNgay value={tu} onChange={setTu} aria-label="Từ ngày" />
          </div>
          <div className="ht-uq__o">
            <span>Đến hết ngày</span>
            <ChonNgay value={den} onChange={setDen} min={tu || undefined} aria-label="Đến hết ngày" />
          </div>
        </div>
        <label className="ht-uq__hop">
          <input type="checkbox" checked={chuyenCu} onChange={(e) => setChuyenCu(e.target.checked)} />
          <span>Chuyển cả việc đang chờ tôi</span>
        </label>
      </div>
    </ConfirmDialog>
  );
}
