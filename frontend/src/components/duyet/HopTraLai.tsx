// Hộp Trả lại (hoặc Từ chối khi bước kết thúc đơn): dòng cần sửa, vì sao, trả về đâu.
// Theo `RejectDialog` của `decision-bar.tsx` bên qt-mold. Trả lại gửi ngay, không có Hoàn tác.
import { useEffect, useState } from "react";

import { ConfirmDialog } from "../ConfirmDialog";
import { Select } from "../Select";
import "./hop-duyet.css";

export interface DongCanSua {
  id: string;
  ten: string;
  /** Dòng phụ: số lượng, đơn giá... */
  phu?: string;
}

export interface GuiTraLai {
  reason: string;
  /** Bước nhận lại; bỏ trống là người gửi. */
  returnTo?: number;
  lineIds?: string[];
}

const CAU_VE: Record<string, string> = {
  submitter: "Đơn trả về người gửi.",
  previous: "Đơn trả về bước trước.",
  step: "Đơn trả về bước đã đặt sẵn.",
  choose: "Chọn nơi trả về.",
  end: "Đơn bị từ chối và kết thúc tại đây.",
};

export function HopTraLai({
  mo,
  tenLoai,
  returnTo,
  nguoiGui,
  dich = [],
  dong = [],
  yKienSan = "",
  dangGui,
  loi,
  chu,
  conCho,
  guiLaiDuoc,
  onDong,
  onGui,
}: {
  mo: boolean;
  /** "Đơn mua hàng". */
  tenLoai: string;
  /** `level.returnTo` của việc. */
  returnTo: string;
  nguoiGui: string | null;
  /** Các bước được chọn để trả về (chỉ khi `returnTo` là "choose"). */
  dich?: readonly { index: number; title: string }[];
  dong?: readonly DongCanSua[];
  /** Chữ đã gõ ở ô ý kiến, mang sang làm lý do. */
  yKienSan?: string;
  dangGui: boolean;
  loi?: string | null;
  /** Chữ riêng cho tiêu đề và nút, vd "Giữ nguyên đơn" ở đơn xin hủy. */
  chu?: string | null;
  /** Bước cần N người đồng ý và còn người khác quyết được: số N. Một lần từ chối chưa làm đơn dừng. */
  conCho?: number | null;
  /** `viec.canResubmit`: bị từ chối ở bước kết thúc mà người gửi vẫn sửa rồi gửi duyệt lại được. */
  guiLaiDuoc?: boolean;
  onDong: () => void;
  onGui: (than: GuiTraLai) => void;
}) {
  const ketThuc = returnTo === "end";
  const [lyDo, setLyDo] = useState(yKienSan);
  const [ve, setVe] = useState("submitter");
  const [chon, setChon] = useState<string[]>([]);
  // Mỗi lần mở bắt đầu lại từ chữ mang theo, không giữ của lần trước.
  useEffect(() => {
    if (!mo) return;
    setLyDo(yKienSan);
    setVe("submitter");
    setChon([]);
  }, [mo]); // eslint-disable-line react-hooks/exhaustive-deps
  const thieu = !lyDo.trim();

  const nut = chu ?? (ketThuc ? "Từ chối" : ve === "submitter" && nguoiGui ? `Trả lại cho ${nguoiGui}` : "Trả lại");
  return (
    <ConfirmDialog
      tieuDeNhe
      open={mo}
      title={chu ?? (ketThuc ? "Từ chối đơn này" : `Trả lại ${tenLoai.toLocaleLowerCase("vi-VN")}`)}
      confirmLabel={nut}
      cancelLabel="Thôi"
      danger={!chu}
      confirmDisabled={thieu}
      busy={dangGui}
      error={loi}
      closeOnBackdrop={false}
      onCancel={onDong}
      onConfirm={() => {
        if (thieu) return;
        onGui({
          reason: lyDo.trim(),
          ...(ve !== "submitter" ? { returnTo: Number(ve) } : {}),
          ...(chon.length ? { lineIds: chon } : {}),
        });
      }}
    >
      {!ketThuc && dong.length > 0 && (
        <fieldset className="dy-hop__nhom">
          <legend>Bấm món cần sửa</legend>
          <ul className="dy-hop__dong">
            {dong.map((d, i) => (
              <li key={d.id}>
                <label className={`dy-hop__mon${chon.includes(d.id) ? " is-chon" : ""}`}>
                  <input
                    type="checkbox"
                    checked={chon.includes(d.id)}
                    onChange={(e) => setChon(e.target.checked ? [...chon, d.id] : chon.filter((x) => x !== d.id))}
                  />
                  <span className="dy-hop__so">{i + 1}</span>
                  <span className="dy-hop__ten">
                    <span>{d.ten}</span>
                    {d.phu && <span className="dy-hop__phu">{d.phu}</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      )}
      <label className="dy-hop__nhom">
        <span>Vì sao (bắt buộc)</span>
        <textarea
          className="input dy-hop__chu"
          autoFocus
          rows={4}
          maxLength={2000}
          value={lyDo}
          onChange={(e) => setLyDo(e.target.value)}
        />
      </label>
      {returnTo === "choose" && dich.length > 0 ? (
        <div className="dy-hop__nhom">
          <span>Trả về</span>
          <Select
            portal
            ariaLabel="Trả về"
            value={ve}
            onChange={setVe}
            options={[
              { value: "submitter", label: nguoiGui ? `Người gửi: ${nguoiGui}` : "Người gửi" },
              ...dich.map((b) => ({ value: String(b.index), label: `Bước ${b.index + 1}: ${b.title}` })),
            ]}
          />
        </div>
      ) : (
        <p className="dy-hop__goi">{conCho
          ? `Bước này cần ${conCho} người đồng ý. Còn người khác quyết được nên đơn chưa dừng.`
          : chu && ketThuc
          ? `Yêu cầu hủy không được chấp nhận, ${tenLoai.includes("tăng ca") ? "phiếu tăng ca" : "đơn nghỉ"} vẫn còn hiệu lực.`
          : ketThuc && guiLaiDuoc
          ? "Đơn bị từ chối, người gửi sửa rồi gửi duyệt lại được."
          : CAU_VE[returnTo] ?? CAU_VE.submitter}</p>
      )}
    </ConfirmDialog>
  );
}
