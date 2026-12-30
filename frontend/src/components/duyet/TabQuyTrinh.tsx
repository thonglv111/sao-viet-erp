// Tab "Quy trình" trong ngăn chứng từ (ảnh chu-02, `road-view.tsx` của qt-mold): đường đi nằm ngang ở trên, bảng
// Lúc, Ai, Làm gì, Nội dung, Lần gửi ở dưới. Ngăn tự nạp đường đi bằng `useDuongChungTu` (dải trả lại và số trên
// tab cũng đọc câu trả lời này).
import { useCallback, useEffect, useMemo, useState } from "react";

import { authed } from "../../api/client";
import type { DuongChungTu, TruongLoai } from "../../api/duyet";
import { AnhNguoi } from "./ChuoiNguoi";
import { DuongDi } from "./SoDoDuongDi";
import { cacCot, cacO, lucChu, suKien, type SauDuyet, type SuKien } from "./duongDi";
import "./duong-di.css";

/** Câu trả lời của `/documents/{type}/{id}/road`, kèm nhãn trường của loại (đã bỏ trường người xem không thấy). */
export type DuongNgan = DuongChungTu & {
  fieldInfo?: readonly TruongLoai[];
  lineFieldInfo?: readonly TruongLoai[];
  /** Loại chứng từ đã hỏi, để đơn xin hủy ghi "Đồng ý hủy", "Giữ nguyên đơn". */
  loai?: string;
};

/**
 * Nạp đường đi của một chứng từ. `nhip` đổi (sự kiện real-time "duyet", hay vừa bấm một nút) thì nạp lại, giữ
 * nội dung đang hiện cho tới khi có câu trả lời mới.
 */
export function useDuongChungTu(token: string, loai: string, id: string | number | null, nhip: unknown = 0) {
  const khoa = id === null ? "" : `${loai}/${id}`;
  const [co, setCo] = useState<{ khoa: string; duong: DuongNgan | null; loi: boolean }>({ khoa: "", duong: null, loi: false });
  const [lan, setLan] = useState(0);
  useEffect(() => {
    if (!khoa) return;
    let bo = false;
    authed<DuongNgan>(`/api/duyet/documents/${encodeURIComponent(loai)}/${encodeURIComponent(String(id))}/road`, token)
      .then((duong) => !bo && setCo({ khoa, duong: { ...duong, loai }, loi: false }))
      // Nạp lại mà hỏng thì giữ cái đang xem.
      .catch(() => !bo && setCo((cu) => ({ khoa, duong: cu.khoa === khoa ? cu.duong : null, loi: true })));
    return () => { bo = true; };
  }, [token, khoa, loai, id, nhip, lan]);
  const taiLai = useCallback(() => setLan((n) => n + 1), []);
  const dung = co.khoa === khoa;
  return {
    duong: dung ? co.duong : null,
    dangTai: !!khoa && !dung,
    loi: dung && co.loi && !co.duong,
    taiLai,
  };
}

const MAU: Record<SuKien["viec"], "gui" | "duyet" | "tra" | "rut"> = {
  "Gửi duyệt": "gui", "Gửi lại": "gui", "Duyệt": "duyet", "Tự duyệt": "duyet",
  "Trả lại": "tra", "Từ chối": "tra", "Tự trả lại": "tra", "Rút lại": "rut",
  "Đồng ý hủy": "duyet", "Giữ nguyên đơn": "tra",
};

function BangLichSu({ suKien: ds, bayGio }: { suKien: readonly SuKien[]; bayGio: Date }) {
  return (
    <div className="dy-su">
      <div className="dy-su__khung">
        <table aria-label="Lịch sử duyệt">
          <thead>
            <tr><th>Lúc</th><th>Ai</th><th>Làm gì</th><th>Nội dung</th><th>Lần gửi</th></tr>
          </thead>
          <tbody>
            {ds.map((e) => (
              <tr key={e.key}>
                <td className="dy-su__luc">{lucChu(e.luc, bayGio, true)}</td>
                <td className="dy-su__ai">
                  <span>
                    {e.ai && <AnhNguoi nguoi={e.ai} co={24} />}
                    {e.ai ? e.ai.name ?? "Người đã nghỉ" : "Máy tự làm"}
                  </span>
                </td>
                <td className={`dy-su__viec is-${MAU[e.viec]}`}>{e.viec}</td>
                <td className={`dy-su__noi${e.noiDung ? "" : " is-trong"}`}>{e.noiDung || "Không ghi gì"}</td>
                <td className="dy-su__lan">{e.lan}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function TabQuyTrinh({ duong, dangTai, loi, onThuLai, sauDuyet, chuaGui, bayGio }: {
  duong: DuongNgan | null;
  dangTai?: boolean;
  loi?: boolean;
  onThuLai?: () => void;
  /** Nơi chứng từ đi tiếp khi ai cũng đồng ý. Để trống thì đọc `work`/`pending` của đường đi. */
  sauDuyet?: readonly SauDuyet[];
  /** Câu thay cho "chưa gửi duyệt lần nào" khi loại chứng từ có đường không qua duyệt. */
  chuaGui?: string;
  /** Cho test. */
  bayGio?: Date;
}) {
  const nay = bayGio ?? new Date();
  const ve = useMemo(() => {
    const rounds = duong?.rounds ?? [];
    const sau = sauDuyet ?? ((duong?.work.length ? duong.work : duong?.pending ?? []) as readonly SauDuyet[]);
    const vong = rounds[0];
    return {
      cot: vong ? cacCot(vong.graph, vong.route, cacO(rounds, bayGio ?? new Date(), sau, duong?.loai), duong?.fieldInfo ?? []) : [],
      suKien: suKien(rounds, duong?.loai),
    };
  }, [duong, sauDuyet, bayGio]);

  if (dangTai) {
    return (
      <div className="dy-tab" aria-busy="true" aria-label="Đang tải quy trình">
        <div className="dy-tab__cho" />
        <div className="dy-tab__cho dy-tab__cho--bang" />
      </div>
    );
  }
  if (loi) {
    return (
      <div className="dy-tab__bao" role="alert">
        Không tải được quy trình.
        {onThuLai && <button type="button" className="btn btn--ghost" onClick={onThuLai}>Thử lại</button>}
      </div>
    );
  }
  if (!ve.cot.length) {
    return <div className="dy-tab__bao">{chuaGui ?? "Chứng từ chưa gửi duyệt lần nào. Gửi duyệt thì đường đi hiện ở đây."}</div>;
  }
  return (
    <div className="dy-tab">
      <div className="dy-tab__khung"><DuongDi cot={ve.cot} /></div>
      {ve.suKien.length > 0 && <BangLichSu suKien={ve.suKien} bayGio={nay} />}
    </div>
  );
}
