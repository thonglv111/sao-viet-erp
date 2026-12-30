// Huỷ LẦN GHI CUỐI của một việc thuê gia công, kèm lý do: việc lùi về tình trạng ngay trước đó.
import { useState } from "react";
import { ApiError } from "../../api/client";
import { tgcApi, type TgcLanGhi, type TgcViecChiTiet } from "../../api/thueGiaCong";
import { useAuth } from "../../auth/useAuth";
import { DauViec, Hop } from "./Hop";

const TEN: Record<Exclude<TgcLanGhi["loai"], "tra">, [string, string]> = {
  dat: ["Huỷ đặt nhà gia công?", "Việc về lại Chưa đặt, chọn nhà khác được."],
  di: ["Huỷ lần mang đi?", "Hàng tính là chưa mang đi, đề nghị xuất kho của lần này nếu có thì bị huỷ theo."],
  nhan: ["Huỷ lần nhận về?", "Số hàng của lần này tính là còn ở nhà gia công."],
  xong: ["Mở lại việc này?", "Việc nhận thêm hàng được, đề nghị trả vật tư về kho nếu có thì bị huỷ theo."],
};

export function HuyLanHop({ viec, onDong, onXong }: { viec: TgcViecChiTiet; onDong: () => void; onXong: () => void }) {
  const { token } = useAuth();
  const [lyDo, setLyDo] = useState("");
  const [loi, setLoi] = useState<string | null>(null);
  const [dangLuu, setDangLuu] = useState(false);
  const loai = viec.huy_loai && viec.huy_loai !== "tra" ? viec.huy_loai : "dat";

  async function luu() {
    if (!token) return;
    if (lyDo.trim().length < 3) { setLoi("Ghi lý do, ít nhất 3 ký tự."); return; }
    setDangLuu(true);
    setLoi(null);
    try {
      await tgcApi.huyLanCuoi(token, viec.viec_id, { phien_ban: viec.phien_ban, ly_do: lyDo.trim() });
      onXong();
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : String(e));
      setDangLuu(false);
    }
  }

  return (
    <Hop ten={TEN[loai][0]} nut={loai === "xong" ? "Mở lại" : "Huỷ lần này"} loi={loi} dangLuu={dangLuu} onDong={onDong} onLuu={luu}>
      <DauViec ten={viec.ten_viec} lenh={viec.lenh} />
      <p className="tgc-u">{TEN[loai][1]}</p>
      <label className="tgc-f__o">
        <span className="tgc-f__nhan">Lý do</span>
        <span className="tgc-f__khung tgc-f__khung--chu">
          <input value={lyDo} maxLength={500} autoFocus aria-label="Lý do huỷ" placeholder="Ví dụ: ghi nhầm số"
            onChange={(e) => { setLoi(null); setLyDo(e.target.value); }} />
        </span>
      </label>
    </Hop>
  );
}
