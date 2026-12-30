// Modal tạo đơn xin nghỉ phép (tách từ pages/NghiPhepPage.tsx).
import type React from "react";
import { useState } from "react";
import type { LeaveType } from "../../../../api/client";
import { Button } from "../../../../components/Button";
import { ChonNgay } from "../../../../components/ChonNgay";
import { DaiGuiDuyet, useXemTruoc } from "../../../../components/duyet/DaiGuiDuyet";
import { CalendarPlus, Calendar, Clock, Info } from "lucide-react";

export function LeaveRequestFormModal({
  token,
  types,
  busy,
  error,
  form,
  setForm,
  onClose,
  onSubmit,
}: {
  token: string;
  types: LeaveType[];
  busy: boolean;
  error: string | null;
  form: { leave_type_id: number | ""; start_date: string; end_date: string; reason: string };
  setForm: React.Dispatch<React.SetStateAction<{ leave_type_id: number | ""; start_date: string; end_date: string; reason: string }>>;
  onClose: () => void;
  onSubmit: () => void;
}) {
  // Ngày ngược (vd 1/8 → 31/7). Backend đã chặn (`leave_service.create_request`), nhưng để nó
  // chặn nghĩa là bắt người dùng đi hết một vòng gửi–chờ–báo đỏ mới biết mình gõ nhầm.
  const ngayNguoc = !!form.start_date && !!form.end_date && form.end_date < form.start_date;

  // Tính số ngày nghỉ dự kiến khi ngày hợp lệ
  let soNgay: number | null = null;
  if (form.start_date && form.end_date && !ngayNguoc) {
    const start = new Date(form.start_date + "T00:00:00");
    const end = new Date(form.end_date + "T00:00:00");
    const diffDays = Math.round((end.getTime() - start.getTime()) / (1000 * 60 * 60 * 24)) + 1;
    if (diffDays > 0) soNgay = diffDays;
  }

  const selectedType = types.find((t) => t.id === form.leave_type_id);
  // Ô bắt buộc để trống: báo ngay tại ô và chưa gửi. Để máy chủ trả 422 thì người dùng đọc tên trường.
  const [daBam, setDaBam] = useState(false);
  const thieu = {
    loai: form.leave_type_id === "" ? "Chọn loại nghỉ" : null,
    tu: !form.start_date ? "Chọn ngày bắt đầu nghỉ" : null,
    den: !form.end_date ? "Chọn ngày kết thúc nghỉ" : null,
  };
  const loiO = (cau: string | null) => daBam && cau && <span className="cc-form-loi" role="alert">{cau}</span>;
  function bamGui() {
    const dau = thieu.loai ? "leave-type-select" : thieu.tu ? "leave-start-date" : thieu.den ? "leave-end-date" : null;
    if (!dau) return onSubmit();
    setDaBam(true);
    const o = document.getElementById(dau);
    o?.scrollIntoView?.({ block: "center" });
    o?.focus({ preventScroll: true });
  }
  // Đơn sẽ đi qua ai, thấy trước khi gửi.
  const xemTruoc = useXemTruoc(token, "nghi_phep", {
    giaTri: {
      ...(soNgay !== null ? { so_ngay: soNgay } : {}),
      ...(selectedType ? { loai_phep: String(selectedType.id), co_luong: selectedType.is_paid } : {}),
    },
  });

  return (
    <div className="ns-modal" role="dialog" aria-modal="true" aria-labelledby="leave-form-modal-title">
      <div className="ns-modal__box cc-leave-form-modal">
        {/* Header với icon emblem */}
        <header className="cc-modal-header">
          <div className="cc-modal-header__main">
            <div className="cc-modal-emblem">
              <CalendarPlus size={22} className="cc-modal-emblem__icon" />
            </div>
            <div className="cc-modal-header__text">
              <h2 id="leave-form-modal-title" className="cc-modal-header__title">
                Tạo đơn xin nghỉ phép
              </h2>
            </div>
          </div>
          <button
            type="button"
            className="cc-modal-close-btn"
            onClick={onClose}
            aria-label="Đóng"
            disabled={busy}
          >
            ×
          </button>
        </header>

        {/* Body */}
        <div className="cc-modal-body">
          {error && (
            <div className="banner banner--error cc-modal-error-banner" role="alert">
              {error}
            </div>
          )}

          {/* Chọn loại nghỉ với badge Có lương / Không lương */}
          <div className="cc-form-section">
            <div className="cc-form-label-row">
              <label htmlFor="leave-type-select" className="cc-form-label">
                Loại nghỉ <span className="cc-form-required">*</span>
              </label>
              {selectedType && (
                <span
                  className={`cc-type-badge ${
                    selectedType.is_paid ? "cc-type-badge--paid" : "cc-type-badge--unpaid"
                  }`}
                >
                  {selectedType.is_paid ? "Có lương" : "Không lương"}
                </span>
              )}
            </div>
            <select
              id="leave-type-select"
              className="cc-form-select"
              value={form.leave_type_id}
              onChange={(e) =>
                setForm({
                  ...form,
                  leave_type_id: e.target.value === "" ? "" : Number(e.target.value),
                })
              }
            >
              <option value="">— chọn —</option>
              {types.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} {t.is_paid ? "(Có lương)" : "(Không lương)"}
                </option>
              ))}
            </select>
            {selectedType && selectedType.annual_quota > 0 && (
              <span className="cc-form-hint">Hạn mức {selectedType.annual_quota} ngày mỗi năm</span>
            )}
            {loiO(thieu.loai)}
          </div>

          {/* Date range selector: Dual cards/inputs với duration live calculation */}
          <div className="cc-form-section">
            <div className="cc-form-label-row">
              <span className="cc-form-label">
                Thời gian nghỉ <span className="cc-form-required">*</span>
              </span>
              {soNgay !== null && (
                <span className="cc-duration-badge">
                  <Clock size={12} className="cc-duration-icon" />
                  {soNgay === 1 ? "1 ngày nghỉ" : `${soNgay} ngày nghỉ`}
                </span>
              )}
            </div>

            <div className="cc-date-dual-grid">
              <div className="cc-date-card">
                <label htmlFor="leave-start-date" className="cc-date-card__header">
                  <Calendar size={14} className="cc-date-card__icon" />
                  <span>Từ ngày *</span>
                </label>
                <ChonNgay
                  id="leave-start-date"
                  className="cc-date-card__input"
                  value={form.start_date ?? ""}
                  aria-label="Từ ngày"
                  xoaDuoc={false}
                  onChange={(bd) => {
                    setForm({
                      ...form,
                      start_date: bd,
                      end_date: bd && form.end_date && form.end_date < bd ? bd : form.end_date,
                    });
                  }}
                />
                {loiO(thieu.tu)}
              </div>

              <div className="cc-date-card">
                <label htmlFor="leave-end-date" className="cc-date-card__header">
                  <Calendar size={14} className="cc-date-card__icon" />
                  <span>Đến ngày *</span>
                </label>
                <ChonNgay
                  id="leave-end-date"
                  className="cc-date-card__input"
                  min={form.start_date || undefined}
                  value={form.end_date ?? ""}
                  aria-label="Đến ngày"
                  xoaDuoc={false}
                  onChange={(v) => setForm({ ...form, end_date: v })}
                />
                {loiO(thieu.den)}
              </div>
            </div>

            {ngayNguoc && (
              <div className="banner banner--error cc-date-inline-error" role="alert">
                Đến ngày phải sau hoặc bằng từ ngày.
              </div>
            )}
          </div>

          {/* Textarea lý do xin nghỉ */}
          <div className="cc-form-section">
            <div className="cc-form-label-row">
              <label htmlFor="leave-reason-textarea" className="cc-form-label">
                Lý do xin nghỉ
              </label>
              <span className="cc-form-hint">Tối đa 500 ký tự</span>
            </div>
            <textarea
              id="leave-reason-textarea"
              className="cc-form-textarea"
              rows={3}
              maxLength={500}
              value={form.reason}
              onChange={(e) => setForm({ ...form, reason: e.target.value })}
              placeholder="vd: Về quê, khám bệnh…"
            />
          </div>

          <DaiGuiDuyet xemTruoc={xemTruoc} />

          {/* Policy info callout card */}
          <div className="cc-policy-card">
            <div className="cc-policy-card__icon-wrap">
              <Info size={16} className="cc-policy-card__icon" />
            </div>
            <div className="cc-policy-card__body">
              <div className="cc-policy-card__title">Lưu ý chính sách nghỉ phép</div>
              <p className="cc-policy-card__text">
                Ngày nghỉ theo lịch công ty (mặc định Chủ nhật) và ngày lễ không trừ vào phép năm.
                Đơn xin nghỉ phép năm sẽ bị chặn khi vượt quá số ngày phép còn lại.
              </p>
            </div>
          </div>
        </div>

        {/* Polished footer */}
        <footer className="cc-modal-footer">
          <button
            type="button"
            className="btn btn--ghost cc-modal-btn-cancel"
            onClick={onClose}
            disabled={busy}
          >
            Hủy
          </button>
          <Button
            variant="accent"
            onClick={bamGui}
            loading={busy}
            disabled={busy || ngayNguoc}
            className="cc-modal-btn-submit"
          >
            {busy ? "Đang gửi đơn…" : "Gửi đơn xin nghỉ"}
          </Button>
        </footer>
      </div>
    </div>
  );
}
