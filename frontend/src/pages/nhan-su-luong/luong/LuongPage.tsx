// Lương (module `luong`, Phase 1 — lương thời gian). 6 tab:
//   • Bảng lương tháng — Tạo → soát ô vàng → Chốt → xuất Excel + file chuyển khoản.
//   • Khoán theo tổ — quỹ tổ, chia cho người, sổ sản lượng (22/10/2026), cùng ô với Bảng lương tháng.
//   • Lương nhân viên — khai báo mức riêng từng người & điều chỉnh (lịch sử).
//   • Tạm ứng — ghi nhiều lần → duyệt → tự trừ.
//   • Cấu hình lương — 3 tab con: cơ chế theo bộ phận · danh mục khoản thu nhập · bảo hiểm & thuế.
//   • Phiếu lương của tôi — self-service.
import { useEffect, useState } from "react";
import {
  Calendar,
  Users,
  Sliders,
  Wallet,
  Receipt,
  HandCoins,
  Factory,
} from "lucide-react";
import type { NavigateFn } from "../../../components/AppShell";
import { useAuth } from "../../../auth/useAuth";
import { useCan, useScopeOf, useSelfService } from "../../../auth/permissions";
import { CauHinhLuongTab } from "./cau-hinh";
import { DiscardChangesDialog } from "../../../components/DiscardChangesDialog";
import { docThamSoMan } from "../../ke-toan/shared/urlMan";
import { XemMotTamUng } from "../../duyet-chi-xem/XemMotTamUng";
import type { Tab } from "./shared/types";
import { BangLuongTab } from "./tabs/BangLuongTab";
import { KhoanTheoToTab } from "./tabs/KhoanTheoToTab";
import { NhanVienTab } from "./tabs/NhanVienTab";
import { TamUngTab } from "./tabs/TamUngTab";
import { TamUngCuaToiTab } from "./tabs/TamUngCuaToiTab";
import { PhieuLuongTab } from "./tabs/PhieuLuongTab";
import "../../nhan-su.css";
import "../../luong.css";

export function LuongPage({
  navigate,
  focusEmployeeId,
  eventTick,
  openTab,
  kyMo,
  openDonId,
  navSeq,
}: {
  /** Nhảy chéo màn — tab Tạm ứng mở phiếu chi đã lập bên Kế toán. */
  navigate?: NavigateFn;
  focusEmployeeId?: number;
  /** Tăng mỗi sự kiện real-time (SSE) → tab Tạm ứng đang mở tự refetch, không cần đổi màn. */
  eventTick?: number;
  /** Liên thông từ màn Phòng ban ("Sửa ở Cấu hình lương") → mở thẳng tab cấu hình. */
  openTab?: "cauhinh" | "phieu" | "tam-ung";
  /** Kỳ "YYYY-MM" của Phiếu lương của tôi khi mở từ một tin. */
  kyMo?: string;
  /** Mở sẵn ngăn của một phiếu tạm ứng. */
  openDonId?: number;
  navSeq?: number;
}) {
  const { token } = useAuth();
  const can = useCan();
  const scopeOf = useScopeOf();
  const canManage = can("luong", "update");
  // `luong:read` (cột Xem) nay chỉ MỞ MÀN — không còn mở tab quản lý nào. Hai tab cá nhân
  // (Phiếu lương / Tạm ứng của tôi) là dữ liệu của chính người đăng nhập, không cần ô.
  const canCreateAdvance = can("luong", "create");
  const canApproveAdvance = can("luong", "approve");
  const canLockPeriod = can("luong", "lock");
  // Ô TỰ PHỤC VỤ (đợt 3) — quản trị TẮT ĐƯỢC. Không hỏi thì tắt xong nút vẫn bày ra, bấm
  // mới ăn 403: trông như hệ thống hỏng chứ không như "anh không có quyền".
  const tuPhucVu = useSelfService();
  // Ô RIÊNG (10/08/2026): "Đã chi" tuyên bố TIỀN ĐÃ RA TỚI TAY người lao động và khoá kỳ —
  // khác hẳn "Chốt" (số đã tính xong). Ngoài đời hai người: người tính lương chốt số, kế toán
  // mới xác nhận đã trả.
  const canMarkPaid = can("luong", "manage_status");
  const canExportPayroll = can("luong", "export");
  // BẢNG LƯƠNG THÁNG là công cụ QUẢN LÝ (danh sách cả công ty + Tính lại + Chốt kỳ) ⇒ Ô RIÊNG
  // từ 15/08/2026, cùng khuôn "Bảng công tháng" bên Chấm công. Trước đó nó đi theo cột Xem, nên
  // cấp ô Lương ở phạm vi "Của tôi" là thợ vẫn mở được bảng lương của cả công ty.
  // Vẫn cho những ai có việc PHẢI làm trên bảng đó (chốt kỳ · đánh dấu đã chi · xuất file) vào —
  // không thì cấp đúng ô của họ mà vẫn không thấy chỗ để bấm.
  // Cột Thao tác KHÔNG mở tab nào (chủ chốt 15/08/2026) — nó chỉ cho GHI vào tab đã mở được.
  // Trước đó `|| canManage` làm tab hiện ra rồi bấm vào ăn 403, vì máy chủ đòi ô riêng.
  const canOpenBangLuong = can("luong", "view_payroll_table");
  const canLuongNhanVien = can("luong", "manage_salary_profiles");
  // Tab TẠM ỨNG là danh sách phiếu của NGƯỜI KHÁC ⇒ đi theo ô "Duyệt tạm ứng" (đã có sẵn), không
  // theo cột Xem. Tạm ứng CỦA MÌNH nằm ở tab riêng bên phải, không cần ô nào.
  // Người có ô Phiếu chi → Tạo cũng vào được (24/12/2026): phiếu đã duyệt chờ họ lập phiếu chi. Phạm vi
  // Lương "Của tôi" thì máy chủ chỉ trả phiếu của chính họ, không có gì để chi nên không mở tab.
  const canChiTamUng =
    can("phieu_chi", "create") && can("luong", "read") && scopeOf("luong") !== "own";
  const canOpenTamUng = canApproveAdvance || canChiTamUng;
  // Cấu hình lương là dữ liệu nhạy cảm: quyền đọc module không đủ.
  // Người có quyền sửa luôn được xem để tránh ma trận quyền cũ khóa nhầm quản trị viên.
  // Tab "Cấu hình lương" đi theo ĐÚNG ô của nó (`Xem cấu hình lương`). Trước 11/08/2026 còn
  // `|| canManage`: ai bật ô Thao tác là tab cấu hình tự bung ra — mà sửa một dòng lương và sửa
  // cơ chế / hệ số / thuế của cả công ty là hai mức khác hẳn nhau.
  const canReadConfig = can("luong", "view_salary");
  // Link / tải lại trang có `tab=tamung` (thanh lọc Tạm ứng ghi lên URL) ⇒ mở thẳng tab Tạm ứng.
  const [tab, setTab] = useState<Tab>(() =>
    canOpenTamUng && docThamSoMan("luong")?.get("tab") === "tamung"
      ? "tamung"
      : canOpenBangLuong ? "bang" : canReadConfig ? "cauhinh" : "phieu",
  );
  // Cấu hình lương đang có thay đổi chưa lưu → chặn rời tab (S5).
  const [cfgDirty, setCfgDirty] = useState(false);
  const [pendingTab, setPendingTab] = useState<Tab | null>(null);
  function go(next: Tab) {
    if (next === tab) return;
    if (tab === "cauhinh" && cfgDirty) setPendingTab(next);
    else setTab(next);
  }

  // Liên thông từ Hồ sơ nhân sự → mở tab "Lương nhân viên" tại đúng NV.
  useEffect(() => {
    // Gác bằng ĐÚNG ô của tab (bản rà E7): dùng `canManage` (luong:update) thì người có ô
    // Lương nhân viên mà thiếu ô Sửa không được nhảy tab, còn ngược lại thì rơi vào màn trắng.
    if (focusEmployeeId && canLuongNhanVien) setTab("nhanvien");
  }, [focusEmployeeId, canLuongNhanVien]);
  useEffect(() => {
    if (openTab === "cauhinh" && canReadConfig) setTab("cauhinh");
    // Ô "Phiếu lương" ở thanh dưới điện thoại.
    else if (openTab === "phieu" && tuPhucVu) setTab("phieu");
  }, [openTab, canReadConfig, tuPhucVu, navSeq]);
  // Mở một phiếu tạm ứng: người duyệt vào tab Tạm ứng, người đứng tên vào tab của mình.
  useEffect(() => {
    if (openTab === "tam-ung") setTab(canOpenTamUng ? "tamung" : "tamung-me");
  }, [openTab, openDonId, navSeq, canOpenTamUng]);

  // Không mở được tab Tạm ứng và cũng không có tab của mình: hiện đúng phiếu được giao.
  if (openTab === "tam-ung" && openDonId && !canOpenTamUng && !tuPhucVu) {
    return <XemMotTamUng key={openDonId} id={openDonId} navSeq={navSeq} navigate={navigate} />;
  }

  return (
    <main className="ns">
      <header className="ns__head">
        <div>
          {/* Eyebrow = TÊN SECTION trên thanh bên, chép NGUYÊN VĂN và chỉ MỘT cấp — không ghi
              tên item ("Lương") vì <h1> ngay dưới đã nói rồi. Lớp phải là `eyebrow` (global.css);
              `ns__eyebrow` KHÔNG có CSS ở đâu cả, dùng nhầm là ra chữ thường 15px. */}
          <p className="eyebrow">Nhân sự &amp; Lương</p>
          <h1 className="ns__title">Lương</h1>
        </div>
      </header>

      <nav className="ns-tabs cc-tabs lg-tabs" aria-label="Phân hệ Lương">
        <div className="lg-tabs__group">
          {canOpenBangLuong && (
            <button
              className={`lg-tab-btn ${tab === "bang" ? "is-active" : ""}`}
              onClick={() => go("bang")}
              title="Quản lý bảng lương tháng"
            >
              <Calendar className="lg-tab-btn__icon" />
              <span>Bảng lương tháng</span>
            </button>
          )}
          {canOpenBangLuong && (
            <button
              className={`lg-tab-btn ${tab === "khoanto" ? "is-active" : ""}`}
              onClick={() => go("khoanto")}
              title="Quỹ khoán của tổ và chia cho từng người"
            >
              <Factory className="lg-tab-btn__icon" />
              <span>Khoán theo tổ</span>
            </button>
          )}
          {canLuongNhanVien && (
            <button
              className={`lg-tab-btn ${tab === "nhanvien" ? "is-active" : ""}`}
              onClick={() => go("nhanvien")}
              title="Khai báo & điều chỉnh lương nhân viên"
            >
              <Users className="lg-tab-btn__icon" />
              <span>Lương nhân viên</span>
            </button>
          )}
          {canOpenTamUng && (
            <button
              className={`lg-tab-btn ${tab === "tamung" ? "is-active" : ""}`}
              onClick={() => go("tamung")}
              title="Duyệt tạm ứng, lập phiếu chi"
            >
              <Wallet className="lg-tab-btn__icon" />
              <span>Tạm ứng</span>
            </button>
          )}
          {canReadConfig && (
            <button
              className={`lg-tab-btn ${tab === "cauhinh" ? "is-active" : ""}`}
              onClick={() => go("cauhinh")}
              title="Cấu hình cơ chế lương, khoản thu nhập, bảo hiểm & thuế"
            >
              <Sliders className="lg-tab-btn__icon" />
              <span>Cấu hình lương</span>
              {cfgDirty && (
                <span className="lg-tab-badge lg-tab-badge--dirty" title="Có thay đổi chưa lưu">•</span>
              )}
            </button>
          )}
        </div>

        {(canOpenBangLuong || canManage || canOpenTamUng) && (
          <div className="lg-tabs__divider" aria-hidden="true" />
        )}

        {tuPhucVu && (
          <div className="lg-tabs__group lg-tabs__group--personal">
            <button
              className={`lg-tab-btn ${tab === "phieu" ? "is-active" : ""}`}
              onClick={() => go("phieu")}
              title="Xem phiếu lương cá nhân"
            >
              <Receipt className="lg-tab-btn__icon" />
              <span>Phiếu lương của tôi</span>
            </button>
            <button
              className={`lg-tab-btn ${tab === "tamung-me" ? "is-active" : ""}`}
              onClick={() => go("tamung-me")}
              title="Đề nghị & theo dõi tạm ứng cá nhân"
            >
              <HandCoins className="lg-tab-btn__icon" />
              <span>Tạm ứng của tôi</span>
            </button>
          </div>
        )}
      </nav>

      {tab === "bang" && canOpenBangLuong && (
        <BangLuongTab
          token={token!}
          canManage={canManage}
          canLockPeriod={canLockPeriod}
          canMarkPaid={canMarkPaid}
          canExportPayroll={canExportPayroll}
          canSoiChiTiet={can("luong", "view_salary") || canManage}
        />
      )}
      {tab === "khoanto" && canOpenBangLuong && <KhoanTheoToTab token={token!} eventTick={eventTick} />}
      {tab === "nhanvien" && canLuongNhanVien && (
        <NhanVienTab token={token!} focusEmployeeId={focusEmployeeId} />
      )}
      {tab === "tamung" && canOpenTamUng && (
        <TamUngTab
          token={token!}
          navigate={navigate}
          eventTick={eventTick}
          // Lập thay người khác là việc của người duyệt; người chỉ lập phiếu chi không có nút này.
          canCreateAdvance={canCreateAdvance && canApproveAdvance}
          canApproveAdvance={canApproveAdvance}
          openDonId={openDonId}
          navSeq={navSeq}
        />
      )}
      {tab === "cauhinh" && canReadConfig && (
        <CauHinhLuongTab
          token={token!}
          readOnly={!canManage}
          onDirtyChange={setCfgDirty}
        />
      )}
      {tab === "phieu" && tuPhucVu && <PhieuLuongTab token={token!} eventTick={eventTick} kyMo={kyMo} navSeq={navSeq} />}
      {tab === "tamung-me" && tuPhucVu && (
        <TamUngCuaToiTab token={token!} eventTick={eventTick} canCreate={canCreateAdvance}
          openDonId={openDonId} navSeq={navSeq} />
      )}

      <DiscardChangesDialog
        open={pendingTab !== null}
        message="Bạn có thay đổi chưa lưu ở Cấu hình lương. Rời đi mà không lưu?"
        onDiscard={() => {
          setCfgDirty(false);
          if (pendingTab) setTab(pendingTab);
          setPendingTab(null);
        }}
        onKeepEditing={() => setPendingTab(null)}
      />
    </main>
  );
}
