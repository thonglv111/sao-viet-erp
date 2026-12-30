// Hàng đợi duyệt "yêu cầu cập nhật hồ sơ" (tách từ pages/NhanSuPage.tsx).
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type UpdateRequest } from "../../../../api/client";
import { EmptyState } from "../../../../components/EmptyState";
import { fmtDateTime } from "../../../../utils/format";
import { AlertTriangle, ArrowRight, Clock, User } from "lucide-react";
import { REQ_FIELD_LABEL } from "../shared/constants";
import { errMsg, reqQuaDai } from "../shared/helpers";
import { SU_KIEN_HOP_THU } from "../../../../lib/demHopThu";
import { CAU_CHE, coSoChe, giaTriDeNghi } from "../../don/deNghiHoSo";
import { useViecDangGiu } from "../../don/useViecDangGiu";
import { DongLoiViecGiu } from "../../don/DongLoiViecGiu";

export function RequestQueueModal({
  token,
  onClose,
  onMo,
  onCount,
}: {
  token: string;
  onClose: () => void;
  /** Mở ngăn chi tiết: nút quyết, ô lý do và quy trình nằm ở đó. */
  onMo: (r: UpdateRequest) => void;
  /** Số yêu cầu còn chờ sau mỗi lần tải — trang cha cập nhật nhãn nút mà khỏi tự gọi lại API. */
  onCount?: (n: number) => void;
}) {
  const onCountRef = useRef(onCount);
  onCountRef.current = onCount;
  const [items, setItems] = useState<UpdateRequest[] | null>(null);
  const { ds: choToi, loi: loiGiu, thuLai } = useViecDangGiu(token, "cap_nhat_ho_so", (items ?? []).map((r) => r.id));
  /** Lỗi TẢI hàng đợi. Trước đây `.catch` nuốt lỗi rồi `setItems([])` ⇒ máy chủ chết mà bảng
   *  vẫn in "không có yêu cầu": HCNS tưởng sạch việc và đóng màn. */
  const [listError, setListError] = useState<string | null>(null);
  const load = useCallback(() => {
    setListError(null);
    api.employees
      .updateRequests(token, "pending")
      .then((r) => {
        setItems(r.items);
        onCountRef.current?.(r.items.length);
      })
      .catch((e) => {
        setItems([]);
        setListError(errMsg(e));
      });
  }, [token]);
  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    window.addEventListener(SU_KIEN_HOP_THU, load);
    return () => window.removeEventListener(SU_KIEN_HOP_THU, load);
  }, [load]);

  return (
    <div className="ns-modal" role="dialog" aria-modal="true" aria-labelledby="nsq-title">
      <div className="ns-modal__box ns-modal__box--wide">
        <header className="ns-modal__head">
          <h2 id="nsq-title">Yêu cầu cập nhật hồ sơ (chờ duyệt)</h2>
          <button className="ns-modal__x" onClick={onClose} aria-label="Đóng">
            ×
          </button>
        </header>
        <div className="ns-modal__body">
          {loiGiu && <DongLoiViecGiu onThuLai={thuLai} />}
          {!items && !listError && <EmptyState trangThai="dang-tai" inline />}
          {listError && (
            <EmptyState trangThai="loi" loi={listError} onThuLai={load} inline />
          )}
          {!listError && items?.length === 0 && (
            <EmptyState
              icon="clipboard"
              title="Chưa có yêu cầu chờ duyệt"
              sub="Nhân viên gửi đề nghị sửa hồ sơ thì việc sẽ hiện ở đây."
              inline
            />
          )}
          {/* MỖI ĐỀ NGHỊ MỘT THẺ, không nhồi vào một ô bảng nữa: chuỗi nối bằng dấu "·" không
              xuống dòng nên hộ khẩu / nơi cấp CCCD dài là đẩy luôn cột Lý do và hai nút
              Duyệt–Từ chối ra khỏi màn. Thẻ cũng là chỗ đặt được cột "Hiện tại" — người duyệt
              phải thấy đang đổi TỪ GÌ sang gì mới quyết được. */}
          {!listError && !!items?.length && (
            <ul className="nsq__list">
              {items.map((r) => {
                const entries = Object.entries(r.changes);
                const quaDai = reqQuaDai(r.changes);
                return (
                  <li className="nsq__item" key={r.id}>
                    <div className="nsq__head">
                      <span className="nsq__who">
                        <User size={13} />
                        {r.employee_name ?? `NV#${r.employee_id}`}
                      </span>
                      <span className="nsq__sent">
                        <Clock size={12} />
                        Gửi {fmtDateTime(r.created_at)}
                      </span>
                    </div>

                    <div className="nsq__diff">
                      <div className="nsq__diff-head">
                        <span>Mục thông tin</span>
                        <span>Hiện tại</span>
                        <span aria-hidden="true" />
                        <span>Đề nghị mới</span>
                      </div>
                      {entries.map(([k, v]) => (
                        <div className="nsq__diff-row" key={k}>
                          <span className="nsq__diff-name">
                            {REQ_FIELD_LABEL[k] ?? k}
                          </span>
                          <span className="nsq__chip nsq__chip--old">
                            {giaTriDeNghi(k, r.current?.[k], "(chưa có)")}
                          </span>
                          <ArrowRight
                            size={13}
                            className="nsq__arrow"
                            aria-hidden="true"
                          />
                          <span className="nsq__chip nsq__chip--new">
                            {giaTriDeNghi(k, v, "(bỏ trống)")}
                          </span>
                        </div>
                      ))}
                    </div>

                    {coSoChe(r) && <p className="nsq__reason">Số đang che vì {CAU_CHE.charAt(0).toLowerCase() + CAU_CHE.slice(1)}</p>}

                    {r.reason && (
                      <p className="nsq__reason">
                        <span className="nsq__reason-label">Lý do đề nghị:</span>{" "}
                        {r.reason}
                      </p>
                    )}

                    {quaDai.length > 0 && (
                      <p className="nsq__warn" role="alert">
                        <AlertTriangle size={13} />
                        <span>
                          Nội dung dài hơn ô hồ sơ cho phép ({quaDai.join("; ")}) nên duyệt
                          sẽ bị chặn. Đề nghị nhân viên gửi lại bản ngắn gọn.
                        </span>
                      </p>
                    )}

                    <div className="nsq__foot">
                      <button type="button" className={`btn ${choToi.has(r.id) ? "btn--primary" : "btn--ghost"}`}
                        onClick={() => onMo(r)}>
                        {choToi.has(r.id) ? "Mở để duyệt" : "Xem quy trình"}
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        <footer className="ns-modal__foot">
          <button className="btn btn--ghost" onClick={onClose}>
            Đóng
          </button>
        </footer>
      </div>
    </div>
  );
}
