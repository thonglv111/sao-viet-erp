/** Hộp Khách trả hàng: gõ số trả theo từng dòng. Máy chủ gửi đề nghị nhập lại cho kho; số đã giao chỉ giảm
 *  khi kho ghi sổ. */
import { Undo2 } from "lucide-react";
import { useState } from "react";

import { ApiError } from "../../../api/client";
import { phieuGiaoHangApi, type PhieuGiaoChiTiet } from "../../../api/phieuGiaoHang";
import { soVN } from "../../../components/LuoiDs";
import { OGoDinhDang } from "../../../components/OGoDinhDang";
import { HopHoi } from "../../ke-toan/shared/HopHoi";
import { goSoGiuConTro } from "./lapPhieu";

export function HopKhachTra({ p, token, onDong, onXong }: {
  p: PhieuGiaoChiTiet;
  token: string;
  onDong: () => void;
  onXong: (moi: PhieuGiaoChiTiet) => void;
}) {
  const dong = p.dong.filter((d) => d.con_tra > 0);
  const [so, setSo] = useState<Record<number, string>>({});
  const [loi, setLoi] = useState<string | null>(null);
  const [dangGui, setDangGui] = useState(false);

  // Gõ quá là báo ngay, khỏi đợi bấm Gửi. Máy chủ vẫn chặn như cũ.
  const qua = dong.find((d) => Number(so[d.id] || 0) > d.tra_ngay);
  const loiQua = qua
    ? `«${qua.ten}» của đơn ${qua.order_no} chỉ ${qua.tra_ngay < qua.con_tra ? "trả ngay được" : "còn trả được"} ${soVN(qua.tra_ngay)}.`
    : null;

  const gui = () => {
    const chon = dong.map((d) => ({ dong_id: d.id, so_luong: Number(so[d.id] || 0) })).filter((x) => x.so_luong > 0);
    if (loiQua) return;
    if (!chon.length) return setLoi("Gõ số khách trả ở ít nhất một dòng.");
    setDangGui(true);
    setLoi(null);
    phieuGiaoHangApi.traHang(token, p.id, p.ban_sua, chon)
      .then(onXong)
      .catch((e) => {
        setLoi(e instanceof ApiError ? e.message : "Không gửi được.");
        setDangGui(false);
      });
  };

  return (
    <HopHoi icon={<Undo2 size={18} aria-hidden="true" />} tieuDe="Khách trả hàng" nhanChinh="Gửi kho nhập lại"
      nhanDangLam="Đang gửi…" dangLam={dangGui} loi={loiQua ?? loi} onDong={onDong} onXacNhan={gui}>
      <p>Kho ghi sổ phiếu nhập xong thì số đã giao mới giảm và phần đó trở lại còn phải giao của đơn.</p>
      <ul className="pgh-tra">
        {dong.map((d) => (
          <li key={d.id}>
            <span className="pgh-tra__ten">
              <span>{d.ten}</span>
              <span className="pgh-phu">{`Đơn ${d.order_no}`}</span>
              <span className="pgh-phu">
                {`${d.tra_ngay < d.con_tra ? "Trả ngay được" : "Còn trả được"} ${soVN(d.tra_ngay)} ${d.dvt ?? ""}`}
              </span>
              {d.tra_ngay < d.con_tra && (
                <span className="pgh-phu">
                  {`${soVN(d.con_tra - d.tra_ngay)} còn lại đã lập hóa đơn, phải điều chỉnh hóa đơn trước`}
                </span>
              )}
            </span>
            <OGoDinhDang className={`pgh-o pgh-o--so${Number(so[d.id] || 0) > d.tra_ngay ? " is-sai" : ""}`}
              inputMode="numeric" aria-label={`Số trả ${d.ten} của ${d.order_no}`} placeholder="0"
              value={so[d.id] ? soVN(Number(so[d.id])) : ""}
              onChange={(e) => {
                setLoi(null);
                goSoGiuConTro(e.target, (moi) => setSo((cu) => ({ ...cu, [d.id]: moi })));
              }} />
          </li>
        ))}
      </ul>
    </HopHoi>
  );
}
