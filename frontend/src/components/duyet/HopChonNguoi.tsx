// Bốn việc trong nút Thêm cần chọn người: xin ý kiến, thêm người duyệt sau, thêm cùng, chuyển.
// Theo `PeopleDialog` của `decision-bar.tsx` bên qt-mold.
import { useEffect, useState } from "react";
import { X } from "lucide-react";

import { duyetApi, type NguoiChon } from "../../api/duyet";
import { useDebounced } from "../../utils/useDebounced";
import { ConfirmDialog } from "../ConfirmDialog";
import { AnhNguoi } from "./ChuoiNguoi";
import "./hop-duyet.css";

export type ViecChonNguoi = "consult" | "addAfter" | "addWith" | "transfer";

export const CHU_CHON_NGUOI: Record<ViecChonNguoi, { ten: string; goi: string; nut: string; xong: string }> = {
  consult: {
    ten: "Xin ý kiến",
    goi: "Người được hỏi trả lời đồng ý hay không, bạn vẫn là người quyết.",
    nut: "Gửi câu hỏi",
    xong: "Đã gửi xin ý kiến.",
  },
  addAfter: {
    ten: "Thêm người duyệt sau tôi",
    goi: "Sau khi bạn duyệt, người này duyệt tiếp.",
    nut: "Thêm",
    xong: "Đã thêm người duyệt sau bạn.",
  },
  addWith: {
    ten: "Thêm người duyệt cùng tôi",
    goi: "Họ duyệt cùng lúc với bạn, theo cách quyết của bước.",
    nut: "Thêm",
    xong: "Đã thêm người duyệt cùng.",
  },
  transfer: {
    ten: "Chuyển cho người khác",
    goi: "Việc duyệt chuyển hẳn cho người đó, bạn không quyết nữa.",
    nut: "Chuyển",
    xong: "Đã chuyển.",
  },
};

export function HopChonNguoi({
  token,
  viec,
  dangGui,
  loi,
  onDong,
  onGui,
}: {
  token: string;
  /** Null: hộp đóng. */
  viec: ViecChonNguoi | null;
  dangGui: boolean;
  loi?: string | null;
  onDong: () => void;
  onGui: (userIds: string[], chu: string) => void;
}) {
  const [tim, setTim] = useState("");
  const timTre = useDebounced(tim, 250);
  const [ds, setDs] = useState<NguoiChon[] | null>(null);
  const [chon, setChon] = useState<NguoiChon[]>([]);
  const [chu, setChu] = useState("");
  const [daThu, setDaThu] = useState(false);

  useEffect(() => {
    setTim("");
    setChon([]);
    setChu("");
    setDaThu(false);
    setDs(null);
  }, [viec]);
  useEffect(() => {
    if (!viec) return;
    let song = true;
    duyetApi.users(token, timTre).then(
      (ra) => { if (song) setDs(ra); },
      () => { if (song) setDs([]); },
    );
    return () => { song = false; };
  }, [viec, timTre, token]);

  if (!viec) return null;
  const chuDo = CHU_CHON_NGUOI[viec];
  const mot = viec === "addAfter" || viec === "transfer";
  const coChu = viec === "consult" || viec === "transfer";
  const thieuNguoi = chon.length === 0;
  const thieuChu = viec === "transfer" && !chu.trim();
  const bam = (n: NguoiChon) =>
    setChon((cu) => (cu.some((x) => x.id === n.id) ? cu.filter((x) => x.id !== n.id) : mot ? [n] : [...cu, n]));
  return (
    <ConfirmDialog
      tieuDeNhe
      open
      title={chuDo.ten}
      message={chuDo.goi}
      confirmLabel={chuDo.nut}
      cancelLabel="Thôi"
      busy={dangGui}
      error={loi}
      closeOnBackdrop={false}
      onCancel={onDong}
      onConfirm={() => {
        setDaThu(true);
        if (thieuNguoi || thieuChu) return;
        onGui(chon.map((n) => n.id), chu.trim());
      }}
    >
      <div className="dy-hop__nhom">
        <span>{mot ? "Người" : "Những người"}</span>
        {chon.length > 0 && (
          <div className="dy-hop__the">
            {chon.map((n) => (
              <span key={n.id} className="dy-hop__ten-the">
                {n.name}
                <button type="button" aria-label={`Bỏ ${n.name}`} onClick={() => bam(n)}><X size={13} /></button>
              </span>
            ))}
          </div>
        )}
        <input
          className="input"
          autoFocus
          type="search"
          placeholder="Gõ tên để tìm"
          aria-label="Tìm người"
          value={tim}
          onChange={(e) => setTim(e.target.value)}
        />
        <ul className="dy-hop__nguoi" aria-label="Danh sách người">
          {ds === null ? (
            <li className="dy-hop__goi">Đang tìm...</li>
          ) : ds.length === 0 ? (
            <li className="dy-hop__goi">Không thấy ai tên như vậy.</li>
          ) : (
            ds.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  aria-pressed={chon.some((x) => x.id === n.id)}
                  className={`dy-hop__mon${chon.some((x) => x.id === n.id) ? " is-chon" : ""}`}
                  onClick={() => bam(n)}
                >
                  <AnhNguoi nguoi={n} />
                  <span className="dy-hop__ten">
                    <span>{n.name}</span>
                    {n.unit && <span className="dy-hop__phu">{n.unit}</span>}
                  </span>
                </button>
              </li>
            ))
          )}
        </ul>
        {daThu && thieuNguoi && <span className="field__error" role="alert">Chọn một người.</span>}
      </div>
      {coChu && (
        <label className="dy-hop__nhom">
          <span>{viec === "transfer" ? "Vì sao" : "Câu hỏi (không bắt buộc)"}</span>
          <textarea className="input dy-hop__chu" rows={3} maxLength={2000} value={chu} onChange={(e) => setChu(e.target.value)} />
          {daThu && thieuChu && <span className="field__error" role="alert">Ghi lý do chuyển.</span>}
        </label>
      )}
    </ConfirmDialog>
  );
}
