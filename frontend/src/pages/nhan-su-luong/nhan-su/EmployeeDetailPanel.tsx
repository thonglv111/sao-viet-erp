// Khay hồ sơ nhân viên: điều phối tab + chuỗi reload (tách từ pages/NhanSuPage.tsx).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  assetUrl,
  type EmployeeDetail,
  type EmployeeMeta,
} from "../../../api/client";
import { EmptyState } from "../../../components/EmptyState";
import { useCan, useTat } from "../../../auth/permissions";
import { fmtDate } from "../../../utils/format";
import type { NavigateFn } from "../../../components/AppShell";
import {
  AlertTriangle,
  Briefcase,
  Calendar,
  ChevronDown,
  Clock,
  CreditCard,
  Edit2,
  TrendingUp,
  UserCheck,
  UserMinus,
  UserPlus,
  X,
} from "lucide-react";
import type { Tab } from "./shared/types";
import { errMsg } from "./shared/helpers";
import { StatusBadge, useHoaHong } from "./components/badges";
import { TaiKhoanMoi } from "./tabs/TaiKhoanMoi";
import { InfoTab } from "./tabs/InfoTab";
import { SalaryTab } from "./tabs/SalaryTab";
import { AccountTab, useTaiKhoan } from "./tabs/AccountTab";
import { EventsTab } from "./tabs/EventsTab";
import { FilesTab } from "./tabs/FilesTab";
import { FaceTab } from "./tabs/FaceTab";
import { ActivityTab } from "./tabs/ActivityTab";
import { ActionDialog } from "./modals/ActionDialog";
import type { BoNhoTab } from "./shared/useNapGiuQuaTab";

export function EmployeeDetailPanel({
  token,
  employeeId,
  meta,
  navigate,
  onClose,
  onChanged,
}: {
  token: string;
  employeeId: number;
  meta: EmployeeMeta | null;
  navigate?: NavigateFn;
  onClose: () => void;
  onChanged: () => void;
}) {
  const can = useCan();
  const canUpdate = can("nhan_su", "update");
  // Nút tắt sang màn khác chỉ hiện khi xem được màn đó — bản cài tắt phân hệ cũng rơi vào đây.
  const coChamCong = can("cham_cong", "read");
  const coNghiPhep = can("nghi_phep", "read");
  const coLuong = can("luong", "read");
  const canEditSalaryFields = can("nhan_su", "edit_salary");
  const canViewSalary =
    can("nhan_su", "view_salary") || canEditSalaryFields;
  const canManageStatus = can("nhan_su", "manage_status");
  const canTransfer = can("nhan_su", "transfer");
  // Tab "Tài khoản & Quyền" nay đi theo ô XEM của chính màn Hồ sơ nhân sự — khoá `nguoi_dung`
  // gỡ 24/09/2026 (mg `0331`). Vào được hồ sơ là thấy được tài khoản của hồ sơ đó; bốn thao tác
  // quản trị bên trong vẫn gác riêng từng ô chi tiết.
  const canViewAccount = can("nhan_su", "read");
  const tat = useTat();
  const canViewFace = can("cham_cong", "view_face") && !tat("khuon_mat");
  // Nút "Đặt ca nền" ở tab Thông tin đi theo đúng ô của tab Khai ca bên Chấm công.
  const canKhaiCa = can("cham_cong", "manage_shifts");
  // % hoa hồng đọc từ hồ sơ lương bên Lương (`GET /api/luong/salaries/{id}`, cùng cổng quyền).
  // Tải NGAY lúc mở khay, song song với hồ sơ, một lần cho mỗi người — xem `useHoaHong`.
  const hoaHong = useHoaHong(
    token,
    employeeId,
    canViewSalary &&
      (can("luong", "view_salary") || can("luong", "manage_salary_profiles")),
  );
  const [emp, setEmp] = useState<EmployeeDetail | null>(null);
  // Tài khoản / phiên / nhật ký tài khoản: tải ngay khi hồ sơ về (biết `user_id`), giữ qua các lần
  // chuyển tab — xem `useTaiKhoan`. `user_id` của hồ sơ CŨ thì đừng tải (đổi người giữa chừng).
  const taiKhoan = useTaiKhoan(
    token,
    emp && emp.id === employeeId ? emp.user_id : null,
    canViewAccount,
  );
  const [tab, setTab] = useState<Tab>("info");
  const [error, setError] = useState<string | null>(null);
  const [action, setAction] = useState<string | null>(null); // dialog kind
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [editInfo, setEditInfo] = useState(false);
  const [editSalary, setEditSalary] = useState(false);

  const panelRef = useRef<HTMLElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    panelRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if (document.querySelector(".cdlg-overlay, .ns-modal")) return;
      onCloseRef.current();
    };
    document.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, []);

  // Tăng mỗi lần hồ sơ nạp lại sau một thao tác. Tab Quá trình công tác / Nhật ký tự tải theo
  // `employeeId` nên không biết hồ sơ vừa đổi: thiếu dấu này thì đang mở tab mà bấm "Đổi chức
  // danh" xong, đầu hồ sơ đã đổi còn timeline vẫn cũ tới khi chuyển tab.
  const [lanNap, setLanNap] = useState(0);
  // Dữ liệu các tab Quá trình công tác / Đính kèm / Nhật ký giữ ở đây qua các lần chuyển tab
  // (tab bị gỡ khi bấm sang tab khác) — đổi hồ sơ là bộ nhớ mới.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const boNho = useMemo<BoNhoTab>(() => new Map(), [employeeId]);
  const reload = useCallback(() => {
    api.employees
      .get(token, employeeId)
      .then((e) => {
        setEmp(e);
        setLanNap((n) => n + 1);
      })
      .catch((e) => setError(errMsg(e)));
  }, [token, employeeId]);

  // Về tab Thông tin CHỈ khi đổi sang hồ sơ khác. `reload` còn đổi theo token (tự làm mới 15 phút
  // một lần) — gộp chung một effect thì đang sửa dở cũng bị đá về tab đầu, mất hết ô đã gõ.
  useEffect(() => {
    setTab("info");
    setEditInfo(false);
    setEditSalary(false);
  }, [employeeId]);

  useEffect(() => {
    reload();
  }, [reload]);

  if (!emp) {
    return (
      <div className="rc-drawer__scrim" onClick={onClose}>
        <aside
          ref={panelRef}
          className="rc-drawer ns-detail-drawer"
          role="dialog"
          aria-modal="true"
          aria-label="Chi tiết hồ sơ nhân sự"
          tabIndex={-1}
          onClick={(e) => e.stopPropagation()}
        >
          <header className="rc-drawer__head ns-drawer__head">
            <div className="rc-drawer__kicker">HỒ SƠ NHÂN SỰ</div>
            <button
              type="button"
              className="rc-drawer__x"
              onClick={onClose}
              aria-label="Đóng"
            >
              <X size={18} />
            </button>
          </header>
          <div className="rc-drawer__body ns2-detail__loading">
            {error ? (
              <EmptyState trangThai="loi" loi={error} onThuLai={reload} />
            ) : (
              <EmptyState trangThai="dang-tai" />
            )}
          </div>
        </aside>
      </div>
    );
  }

  const resigned = emp.status === "resigned";
  const tabs: [Tab, string][] = [
    ["info", "Thông tin"],
    ...(canViewSalary ? [["salary", "Lương & BHXH"] as [Tab, string]] : []),
    // Gộp từ màn Người dùng (đã bỏ): mọi tài khoản thuộc một hồ sơ nên quản ngay tại đây.
    ...(canViewAccount
      ? [["account", "Tài khoản & Quyền"] as [Tab, string]]
      : []),
    ["events", "Quá trình công tác"],
    ["files", "Đính kèm"],
    ...(canViewFace ? [["face", "Khuôn mặt"] as [Tab, string]] : []),
    ["activity", "Nhật ký"],
  ];

  return (
    <div className="rc-drawer__scrim" onClick={onClose}>
      <aside
        ref={panelRef}
        className="rc-drawer ns-detail-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="employee-detail-title"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <header className="rc-drawer__head ns-drawer__head">
          <div className="ns-drawer__head-info">
            <div className="rc-drawer__kicker">
              HỒ SƠ NHÂN SỰ · {emp.code}
            </div>
            <div className="ns-drawer__head-main">
              <div className="ns-avatar ns-avatar--drawer">
                {assetUrl(emp.photo_url) ? (
                  <img src={assetUrl(emp.photo_url)!} alt={emp.full_name} />
                ) : (
                  emp.full_name.trim().slice(0, 1).toUpperCase()
                )}
              </div>
              <div className="ns-drawer__head-text">
                <h2 className="rc-drawer__title ns-drawer__title" id="employee-detail-title">
                  {emp.full_name}
                  <StatusBadge status={emp.status} />
                </h2>
                <div className="ns-detail__meta-wrap">
                  <p className="ns-detail__meta">
                    <Briefcase size={13} />
                    <span>
                      {emp.department_name ?? "—"} · {emp.position ?? "—"}
                    </span>
                  </p>
                  <p className="ns-detail__meta">
                    <Calendar size={13} />
                    <span>
                      Vào làm <span className="ns-num">{fmtDate(emp.hire_date)}</span> ·{" "}
                      {emp.account_username
                        ? `🔑 ${emp.account_username}`
                        : "chưa nối tài khoản"}
                    </span>
                  </p>
                </div>
              </div>
            </div>
          </div>
          <button
            type="button"
            className="rc-drawer__x"
            onClick={onClose}
            aria-label="Đóng"
          >
            <X size={18} />
          </button>
        </header>

      {((navigate && (coChamCong || coNghiPhep || coLuong)) || canUpdate || canManageStatus || canTransfer) && (
        <div className="ns-detail__actions">
          <div className="ns-detail__shortcuts">
            {navigate && (
              <>
                {coChamCong && <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() =>
                    navigate("cham-cong", { focusEmployeeId: emp.id })
                  }
                >
                  <Clock size={12} />
                  Chấm công
                </button>}
                {coNghiPhep && <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() =>
                    navigate("nghi-phep", { focusEmployeeId: emp.id })
                  }
                >
                  <Calendar size={12} />
                  Nghỉ phép
                </button>}
                {coLuong && <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() => navigate("luong", { focusEmployeeId: emp.id })}
                >
                  <CreditCard size={12} />
                  Lương
                </button>}
              </>
            )}
          </div>
          <div className="ns-detail__ops">
            {canUpdate && tab === "info" && !resigned && (
              <button
                type="button"
                className="btn btn--ghost btn--sm"
                onClick={() => setEditInfo(!editInfo)}
              >
                <Edit2 size={12} />
                {editInfo ? "Hủy sửa" : "Sửa thông tin"}
              </button>
            )}
            {canUpdate &&
              canEditSalaryFields &&
              tab === "salary" &&
              canViewSalary &&
              !resigned && (
              <button
                type="button"
                className="btn btn--ghost btn--sm"
                onClick={() => setEditSalary(!editSalary)}
              >
                <Edit2 size={12} />
                {editSalary ? "Hủy sửa" : "Sửa lương & BHXH"}
              </button>
            )}
            {(canManageStatus || canTransfer) && (
              <div className="ns-dropdown">
                <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() => setDropdownOpen(!dropdownOpen)}
                >
                  Thao tác hồ sơ
                  <ChevronDown size={12} />
                </button>
                {dropdownOpen && (
                  <div className="ns-dropdown-menu">
                    {/* Hiện ở CẢ "Thử việc" (xác nhận sớm) lẫn "Hết thử việc · chờ xác nhận".
                        Thiếu vế thứ hai là người đã hết hạn không còn đường nào lên chính thức. */}
                    {canManageStatus
                      && (emp.status === "probation" || emp.status === "probation_ended") && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("confirm");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserCheck size={14} /> Chuyển chính thức
                      </button>
                    )}
                    {/* Khai nhầm "Đang làm việc" lúc vào làm, hoặc cho thử việc lại (24/10/2026). */}
                    {canManageStatus
                      && (emp.status === "active" || emp.status === "probation_ended") && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("probation_restart");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserMinus size={14} /> Chuyển về thử việc
                      </button>
                    )}
                    {canManageStatus && emp.status === "active" && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("leave_start");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserMinus size={14} /> Cho nghỉ dài hạn
                      </button>
                    )}
                    {canManageStatus && emp.status === "on_leave" && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("leave_end");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserCheck size={14} /> Đi làm lại
                      </button>
                    )}
                    {canTransfer && !resigned && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("transfer");
                          setDropdownOpen(false);
                        }}
                      >
                        <TrendingUp size={14} /> Điều chuyển tổ
                      </button>
                    )}
                    {canTransfer && !resigned && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("promote");
                          setDropdownOpen(false);
                        }}
                      >
                        <TrendingUp size={14} /> Đổi chức danh
                      </button>
                    )}
                    {/* Đang đình chỉ thì bày "Gỡ đình chỉ" thay vì "Đình chỉ" lần nữa (máy chủ vẫn
                        chặn, nhưng bày nút vô nghĩa là người ta tưởng hết đường về — test luồng
                        08/09/2026). Gỡ xong về đúng trạng thái trước khi đình chỉ. */}
                    {canManageStatus && emp.status === "suspended" && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("unsuspend");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserCheck size={14} /> Gỡ đình chỉ · đi làm lại
                      </button>
                    )}
                    {canManageStatus && !resigned && emp.status !== "suspended" && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("suspend");
                          setDropdownOpen(false);
                        }}
                      >
                        <AlertTriangle size={14} /> Đình chỉ công tác
                      </button>
                    )}
                    {canManageStatus && !resigned && (
                      <button
                        type="button"
                        className="ns-dropdown-item ns-danger"
                        onClick={() => {
                          setAction("resign");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserMinus size={14} /> Thôi việc / Nghỉ việc
                      </button>
                    )}
                    {canManageStatus && resigned && (
                      <button
                        type="button"
                        className="ns-dropdown-item"
                        onClick={() => {
                          setAction("reinstate");
                          setDropdownOpen(false);
                        }}
                      >
                        <UserPlus size={14} /> Tuyển dụng lại
                      </button>
                    )}
                    {/* Tài khoản đăng nhập quản ở tab "Tài khoản & Quyền" — mọi tài khoản
                        thuộc một hồ sơ nên không còn "gỡ liên kết". */}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <nav className="ns-tabs ns2-detail__tabs">
        {tabs.map(([id, label]) => (
          <button
            key={id}
            className={tab === id ? "is-active" : ""}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </nav>

      <div className="ns2-detail__body">
        {tab === "info" && (
          <InfoTab
            token={token}
            emp={emp}
            edit={editInfo}
            setEdit={setEditInfo}
            onSaved={() => {
              reload();
              onChanged();
            }}
            onDatCaNen={
              navigate && canKhaiCa && !resigned
                ? () =>
                    navigate("cham-cong", {
                      focusEmployeeId: emp.id,
                      chamCongTab: "khai-ca",
                    })
                : undefined
            }
          />
        )}
        {/* Bản tắt lương: tab Lương & BHXH ẩn, người có ô Thao tác gõ tài khoản MỚI ngay đây (số đang có
            không trả về). Đang sửa hồ sơ thì cất đi để khay chỉ có một nút Lưu. */}
        {tab === "info" && tat("luong") && canUpdate && !resigned && !editInfo && (
          <TaiKhoanMoi key={emp.id} token={token} employeeId={emp.id} />
        )}
        {tab === "salary" && canViewSalary && (
          <SalaryTab
            token={token}
            emp={emp}
            edit={editSalary}
            setEdit={setEditSalary}
            hoaHong={hoaHong}
            onSaved={() => {
              reload();
              onChanged();
            }}
          />
        )}
        {tab === "account" && canViewAccount && (
          <AccountTab
            token={token}
            emp={emp}
            meta={meta}
            taiKhoan={taiKhoan}
            onChanged={() => {
              reload();
              onChanged();
            }}
          />
        )}
        {tab === "events" && (
          <EventsTab token={token} employeeId={employeeId} meta={meta} lanNap={lanNap}
            boNho={boNho} />
        )}
        {tab === "files" && (
          <FilesTab
            token={token}
            employeeId={employeeId}
            canUpdate={canUpdate}
            boNho={boNho}
          />
        )}
        {tab === "face" && canViewFace && (
          <FaceTab
            key={employeeId}
            token={token}
            employeeId={employeeId}
            tenNguoi={emp.full_name}
            canXemLuot={can("cham_cong", "view_log")}
            boNho={boNho}
          />
        )}
        {tab === "activity" && (
          <ActivityTab token={token} employeeId={employeeId} lanNap={lanNap} boNho={boNho} />
        )}
      </div>

      {action && (
        <ActionDialog
          token={token}
          emp={emp}
          meta={meta}
          kind={action}
          onClose={() => setAction(null)}
          onDone={() => {
            setAction(null);
            reload();
            // Nghỉ việc / tuyển lại đổi khoá tài khoản — tab Tài khoản phải tải lại (L-VAI-22).
            taiKhoan.loadRow();
            taiKhoan.loadActivity();
            onChanged();
          }}
        />
      )}
    </aside>
  </div>
);
}
