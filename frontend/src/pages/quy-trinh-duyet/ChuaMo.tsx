// Dải đầu tab Lượt chạy: chứng từ đang chờ duyệt mà chưa mở được lượt vì chưa có người duyệt. Không có thì ẩn.
import { useState } from "react";

import { duyetApi, type UnopenedDoc } from "../../api/duyet";
import { useAuth } from "../../auth/useAuth";
import { phatToast } from "../../lib/toastNoi";
import { useTai } from "./chung";
import { lucGui } from "./LuotChay";

export function ChuaMo({ suaDuoc, onDaMo }: { suaDuoc: boolean; onDaMo: () => void }) {
  const token = useAuth().token!;
  const tai = useTai<UnopenedDoc[]>("chua-mo", () => duyetApi.unopened(token));
  const [xem, setXem] = useState(false);
  const [dang, setDang] = useState(false);
  const ds = tai.data ?? [];
  if (!ds.length) return null;

  const mo = async (mot?: UnopenedDoc) => {
    setDang(true);
    try {
      const ra = await duyetApi.openUnopened(token, mot ? { type: mot.type, id: mot.id } : {});
      if (ra.opened) phatToast(`Đã gửi ${ra.opened} đơn tới người duyệt.`, "ok");
      else phatToast("Chưa mở được. Cột Vì sao ghi chỗ cần sửa.", "warn");
      tai.nap();
      onDaMo();
    } catch (e) {
      phatToast(e instanceof Error ? e.message : "Không mở lại được.", "warn");
    } finally {
      setDang(false);
    }
  };

  return (
    <section className="qtd__chua-mo">
      <div className="qtd__goi-y">
        <span>{ds.length} đơn đang chờ chưa có người duyệt</span>
        <span className="qtd__phai">
          <button type="button" className="btn btn--secondary" aria-expanded={xem} onClick={() => setXem(!xem)}>
            {xem ? "Ẩn danh sách" : "Xem danh sách"}
          </button>
          {xem && suaDuoc && (
            <button type="button" className="btn btn--secondary" disabled={dang} onClick={() => void mo()}>Mở lại tất cả</button>
          )}
        </span>
      </div>
      {xem && (
        <div className="qtd__khung" data-khong-the="">
          <table className="qtd__bang qtd__bang--the">
            <thead>
              <tr>
                <th style={{ width: 170 }}>Chứng từ</th>
                <th style={{ width: 170 }}>Người gửi</th>
                <th style={{ width: 150 }}>Gửi lúc</th>
                <th>Vì sao</th>
                {suaDuoc && <th style={{ width: 120 }} aria-label="Thao tác" />}
              </tr>
            </thead>
            <tbody>
              {ds.map((d) => (
                <tr key={`${d.type}-${d.id}`}>
                  <td data-nhan="Chứng từ">
                    <span className="qtd__hai-dong"><span className="qtd__so">{d.number ?? "Chưa có số"}</span><span>{d.typeTitle}</span></span>
                  </td>
                  <td data-nhan="Người gửi">{d.submitterName}</td>
                  <td data-nhan="Gửi lúc">{d.sentAt ? lucGui(d.sentAt) : ""}</td>
                  <td data-nhan="Vì sao">{d.reason}</td>
                  {suaDuoc && (
                    <td className="qtd__o-nut">
                      <button type="button" className="btn btn--secondary" disabled={dang} onClick={() => void mo(d)}>Mở lại</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
