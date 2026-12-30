// Left navigation rail (ERP shell). Dark `--ink` surface, uppercase
// section labels, rust active row — per docs/UI_DESIGN.md (Navigation + Color).
// Sections collapse; items with `children` expand. Active row sets aria-current.
// Each item is gated by a `module` key: only modules the current role can Read
// are shown (feat-010) — sections with no visible items are dropped.
// The user widget lives in the top header (Topbar), not here (feat-018).
import { useEffect, useState } from "react";
import { useTat, useTenNhomNhanSu } from "../auth/permissions";
import logoUrl from "../assets/sao-viet-nhat-logo-mark.png";
import { VOUCHER_PAGE_LABEL } from "../constants/features";
import { Icon, type IconName } from "./Icons";
import { useLaDienThoai } from "../utils/dienThoai";
import { boDau, khopGanDung } from "../utils/timGanDung";
import "./sidebar.css";

interface NavChild {
  id: string;
  label: string;
  /** Khoá quyền RIÊNG của menu con. Bỏ trống thì con dùng chung khoá của cha (mặc định cũ).
   *  Có từ 10/08/2026 khi phân hệ Kế toán tách mỗi màn một khoá — ba màn con của "Kế toán thu
   *  mua" nay là ba ô quyền khác nhau, không còn cùng bật/tắt theo cha. */
  module?: string;
}

export interface NavItem {
  id: string;
  label: string;
  icon: IconName;
  module: string;
  modules?: string[];
  children?: NavChild[];
  /** Mức thụt lề (item ĐỘNG theo cây, vd bàn tổ dưới xưởng) — 0/undefined = thẳng hàng. */
  indent?: number;
  /** Id item CHA trong cây ĐỘNG (vd "Nhóm in máy 5 màu" nằm dưới "Tổ in"). Khai nó thì hàng cha
   *  mọc nút ▾ để GẬP cả nhánh — cây xưởng 11 tổ + nhóm in kéo menu dài quá màn hình. Khác
   *  `children`: con ở đây vẫn là item đầy đủ (icon, badge, bấm vào mở bàn của chính nó). */
  parentId?: string;
}

// Ô `self_service` ĐÃ BỎ 15/08/2026 — phần "của tôi" là quyền đương nhiên, không phải ô cấp.
// Hằng giữ lại tạm cho tới khi dọn xong khoá cũ ở máy chủ; menu KHÔNG còn ăn theo nó.
export const SELF_SERVICE_MODULE = "self_service";
// Menu hiện cho MỌI tài khoản đăng nhập KHÔNG CẦN cấp ô nào — tức luật ngầm, đi ngược Luật 1
// của đợt phân quyền ("không có ô nào bật thì không vào được").
//
// ⚠️ NAY RỖNG, và cố ý để rỗng. Hai mục từng nằm đây đều đã có ô thật:
//   • "yeu-cau-mua-hang" → khoá `yeu_cau_mua_hang` (10/08/2026)
//   • "noi-quy"          → khoá `noi_quy`, được seed + migration cấp cho MỌI vai nên thực tế ai
//                          cũng vẫn đọc được, khác ở chỗ giờ quản trị GỠ ĐƯỢC.
// Thêm id mới vào đây = tạo lại đúng cái luật ngầm vừa dọn. Muốn "ai cũng vào được" thì cấp ô đó
// cho mọi vai (xem `RoleRepository.O_MAC_DINH`), đừng bỏ qua cổng quyền.
// Ngoại lệ có chủ ý: "Hộp thư" và "Công việc" ai cũng có (thiết kế quy trình duyệt 24/12), vì người duyệt là
// bất kỳ ai được luồng chỉ tên và mỗi người chỉ thấy việc, tin của chính mình. Từ 28/12 AppShell ẩn "Công việc"
// với người không có đơn duyệt nào để xem.
export const AUTHENTICATED_NAV_IDS: ReadonlySet<string> = new Set(["hop-thu", "cong-viec"]);

interface NavSection {
  id: string;
  label: string;
  items: NavItem[];
}

// Mirrors the reference rail. `module` is the permission key each item is gated
// on; `children` entries are placeholder sub-pages — rename/extend as routes land.
export const NAV: NavSection[] = [
  {
    id: "tong-quan",
    label: "Tổng quan",
    items: [
      { id: "hop-thu", label: "Hộp thư", icon: "inbox", module: "" },
      { id: "cong-viec", label: "Công việc", icon: "listChecks", module: "" },
      // Hồ sơ CỦA CHÍNH MÌNH ⇒ khoá `self_service` — ô mà `rbac_repo.O_MAC_DINH` cấp sẵn cho
      // MỌI vai mới, và cũng chính là ô máy chủ gác dữ liệu tự phục vụ (`employees.py` ·
      // `attendance.py`). Trước 24/09/2026 mục này ăn ké `dashboard`: tắt Trang chủ của một vai
      // là họ mất luôn đường vào hồ sơ của chính mình. Ô này có DÒNG RIÊNG trong ma trận (nhóm
      // "Tổng quan", ngay dưới Trang chủ) — nó quyết định mục menu này hiện hay không.
      { id: "ho-so-cua-toi", label: "Hồ sơ của tôi", icon: "userCircle", module: "self_service" },
      // "Nội quy công ty" ĐÃ DỜI xuống section "Nhân sự & Lương" (chốt của chủ 09/08/2026):
      // nội quy lao động là tài liệu của HCNS, để ở "Tổng quan" thì không ai đoán ra chỗ tìm.
    ],
  },
  {
    id: "kinh-doanh",
    label: "Kinh doanh",
    items: [
      // Bản đồ luồng khối bán hàng. MỘT MỤC = MỘT Ô QUYỀN từ 24/09/2026 (mg `0329`): trước đó
      // mục này ăn ké bốn khoá KD, nên ma trận phân quyền không có dòng nào mang tên nó và
      // không ai tắt riêng được. Migration đã cấp `quy_trinh_kinh_doanh` cho mọi vai đang đọc
      // được một trong bốn khoá cũ ⇒ không ai mất mục menu.
      {
        id: "quy-trinh-kinh-doanh",
        label: "Quy trình kinh doanh",
        icon: "workflow",
        module: "quy_trinh_kinh_doanh",
      },
      { id: "tinh-gia", label: "Tính giá", icon: "calculator", module: "tinh_gia_thanh" },
      { id: "bao-gia", label: "Báo giá in ấn", icon: "fileText", module: "bao_gia" },
      // Thương mại tách khỏi sản xuất (30/11/2026, chỉ In Hà Phương — docs/design-ha-phuong-30-11-2026.md
      // phần 4): mỗi loại một màn, một ô quyền. Bản cài không bật phân hệ `thuong_mai` thì máy chủ
      // không cấp hai ô này cho ai nên hai mục tự ẩn.
      { id: "bao-gia-thuong-mai", label: "Báo giá thương mại", icon: "fileText", module: "bao_gia_thuong_mai" },
      { id: "don-hang-ban", label: "Đơn hàng bán", icon: "receipt", module: "don_hang_ban" },
      { id: "don-hang-thuong-mai", label: "Đơn hàng thương mại", icon: "store", module: "don_ban_thuong_mai" },
      { id: "phieu-giao-hang", label: "Phiếu giao hàng", icon: "clipboardCheck", module: "phieu_giao_hang" },
      // Giao hàng là khúc SAU của đơn hàng bán nên nằm ngay dưới nó, không dựng nhóm mới.
      // Gác bằng MỘT ô `giao_hang` — không có cửa phụ nào khác (bài học ô ma `self_service`).
      { id: "giao-hang", label: "Giao hàng", icon: "route", module: "giao_hang" },
      { id: "khach-hang", label: "Khách hàng", icon: "contact", module: "khach_hang" },
      // "Báo cáo kinh doanh" ĐÃ DỜI sang phân hệ "Báo cáo" (01/10/2026) — id/module giữ nguyên.
    ],
  },
  {
    // Bàn của bộ phận Kế hoạch sản xuất: nhận đơn Sale đã chuyển xuống → bung lệnh sản xuất.
    id: "san-xuat",
    label: "Sản xuất",
    items: [
      // MỘT MÀN = MỘT Ô QUYỀN (17/08/2026). Trước đó 6 mục dưới đây treo trên đúng hai khoá
      // (`san_xuat` mở 4 màn, `ky_thuat_may` mở 2), nên không có cách nào cho ai đó xem lệnh mà
      // không dời được lịch cả xưởng. Migration 0209 đã sao chép quyền cũ sang 4 khoá mới.
      // 07/11/2026: "Kế hoạch sản xuất" đổi tên "Lệnh sản xuất" — nơi lập lệnh. Id + khoá giữ nguyên.
      { id: "ke-hoach-sx", label: "Lệnh sản xuất", icon: "clipboardList", module: "san_xuat" },
      // Thuê gia công (13/11/2026): đặt, giao, nhận, trả tiền gia công ngoài — lệnh chỉ còn cờ.
      { id: "thue-gia-cong", label: "Thuê gia công", icon: "truck", module: "thue_gia_cong" },
      // Sản xuất tại xưởng (15/12/2026, cờ `san_xuat_tai_xuong`): một người nhập hộ cả xưởng, thay Kế hoạch và Việc của tổ.
      { id: "san-xuat-xuong", label: "Sản xuất tại xưởng", icon: "machine", module: "san_xuat_xuong" },
      // Bàn TRA (điều độ · QC · sale), khác hẳn Kế hoạch SX là bàn LẬP: chỉ lệnh ĐÃ PHÁT HÀNH, và
      // không một nút ghi nào. Nhãn "Hồ sơ lệnh sản xuất" chứ không "Lệnh sản xuất" — màn Kế hoạch
      // SX đã có sẵn một TAB mang đúng chữ đó. ĐỊNH DANH giữ nguyên: nav id `lenh-san-xuat`,
      // khoá quyền `lenh_san_xuat`, prefix API `/api/lenh-san-xuat`.
      { id: "lenh-san-xuat", label: "Hồ sơ lệnh sản xuất", icon: "folderOpen", module: "lenh_san_xuat" },
      // Bàn TRA thứ hai, đứng NGAY SAU "Hồ sơ lệnh sản xuất" vì cùng nhóm người dùng (điều độ · QC ·
      // sale) và cùng module `lenh_sx` — khác câu hỏi: màn kia tra MỘT lệnh theo mã, màn này quét
      // TOÀN XƯỞNG để thấy việc nào tắc / máy nào trống (Task 17, module riêng `theo_doi_san_xuat`,
      // ô quyền đã seed từ Task 1).
      { id: "theo-doi-san-xuat", label: "Theo dõi sản xuất", icon: "gauge", module: "theo_doi_san_xuat" },
      // Đứng ngay sau Kế hoạch SX vì nó là bước kế tiếp của cùng một người: lệnh chốt xong thì hỏi
      // "còn thiếu vật tư gì, hôm nào phải đặt".
      { id: "ke-hoach-vat-tu", label: "Kế hoạch vật tư", icon: "scale", module: "ke_hoach_vat_tu" },
      // Xếp lịch — bàn cấp LỆNH SẢN XUẤT, màn xếp lịch DUY NHẤT của hệ. Bàn theo công đoạn
      // (`xep-lich-cong-doan-2` / `xep_lich_2`, ẩn từ 10/09/2026) xoá hẳn 18/09/2026; khoá quyền
      // bỏ đánh số về `xep_lich`, mg `0314` chép quyền của `xep_lich_3` sang nên không ai mất
      // đường vào. Dấu trang cũ `/xep-lich-3` và `/xep-lich-cong-doan-2` không còn dùng được.
      { id: "xep-lich", label: "Xếp lịch", icon: "gantt", module: "xep_lich" },
      // (Mục chung "Kế hoạch bộ phận" gỡ 08/11/2026: mỗi bộ phận có mục "Kế hoạch" riêng, ĐỘNG dưới
      // khối Tổ sản xuất, khoá `ke_hoach_bp_<id>` — AppShell dựng.)
      // KCS (09/10/2026) — ô quyền thật `kcs` (Xem · Thao tác · Đóng lệnh thiếu), thay cờ phòng ban
      // "Tổ KCS đích danh" từng tiêm mục này động vào khối Tổ sản xuất. Kiểm cả chuỗi mọi tổ.
      { id: "kcs", label: "KCS", icon: "badgeCheck", module: "kcs" },
    ],
  },
  // KHỐI RIÊNG 24/09/2026 (chủ chốt: *"tách ra làm phân hệ sản xuất riêng đi"*). Mục ở đây KHÔNG
  // khai tĩnh: cây tổ do AppShell tiêm động qua `dynamicItems["to-san-xuat"]` theo đúng
  // những tổ mà người dùng có Xem. Không ai thấy tổ nào ⇒ khối rỗng ⇒ Sidebar tự ẩn cả khối.
  // Ma trận có nhóm cùng tên ("Tổ sản xuất", dựng runtime từ các dòng `to_sx_<id>`), nay hai bên
  // là một khối đúng nghĩa chứ không còn nấp chung trong "Sản xuất".
  {
    id: "to-san-xuat",
    label: "Tổ sản xuất",
    items: [],
  },
  // KHỐI RIÊNG 24/09/2026 (chủ chốt: *"module sửa chữa máy với phiếu bảo trì thì tách ra làm phân
  // hệ sửa chữa & bảo dưỡng"*). Hai màn này là việc của tổ kỹ thuật — hỏng thì sửa, đến hạn thì
  // bảo dưỡng — khác hẳn chuỗi lập lệnh · xếp lịch · chạy hàng của khối Sản xuất.
  {
    id: "sua-chua-bao-duong",
    label: "Sửa chữa & bảo dưỡng",
    items: [
      // MỘT ô quyền cho MỘT mục (24/09/2026, mg `0332`): khung "Yêu cầu báo hỏng" là tab của
      // chính màn này nên `yeu_cau_sua_chua` gỡ hẳn, còn lại ô chi tiết `ky_thuat_may:request`.
      { id: "sua-chua-may", label: "Sửa chữa máy", icon: "wrench", module: "ky_thuat_may" },
      { id: "phieu-bao-tri", label: "Phiếu bảo trì", icon: "clipboardCheck", module: "phieu_bao_tri" },
    ],
  },
  {
    id: "thu-mua",
    label: "Thu mua",
    items: [
      {
        id: "yeu-cau-mua-hang",
        label: "Yêu cầu mua hàng",
        icon: "filePlus",
        // CHỈ ô Xem của chính màn này mở menu (chủ chốt 28/09/2026: "tôi có bật xem đâu mà hiển
        // thị"). Trước đó thêm danh sách `modules` gồm bao_gia · kho · san_xuat · dm_giay · ke_toan
        // — cấp Xem Báo giá là mục này tự hiện dù ô của nó TẮT. Máy chủ đã thu cổng đọc theo.
        //
        // `thu_mua` vẫn đọc được YCMH ở máy chủ (màn Mua hàng nạp ô chọn nguồn) nhưng KHÔNG mở
        // menu — khai lý do ở `MENU_YCMH_CO_Y_AN` trong `test_giao_dien_khop_may_chu.py`.
        module: "yeu_cau_mua_hang",
      },
      { id: "mua-hang", label: "Mua hàng", icon: "bag", module: "thu_mua" },
      { id: "nha-cung-cap", label: "Nhà cung cấp", icon: "store", module: "nha_cung_cap" },
    ],
  },
  {
    id: "ke-toan",
    label: "Kế toán",
    items: [
      // BỎ NHÓM CON "Kế toán thu mua" (chủ chốt 12/08/2026): ba màn dưới nay đứng NGANG HÀNG với
      // Phiếu thu · Công nợ phải thu · Tài khoản ngân hàng. Lý do gộp cũ (số liệu công nợ phải trả
      // đến từ PMH + phiếu chi) đúng về dữ liệu nhưng sai về thao tác: bên THU đã phẳng, để bên CHI
      // thụt thêm một cấp thì hai vế đối xứng của cùng một việc lại nằm hai độ sâu khác nhau.
      //
      // Icon đi theo CẶP: hai phiếu cùng hình tờ tiền (mũi tên ra = chi, vào = thu).
      //
      {
        id: "ke-toan-phieu-chi",
        label: VOUCHER_PAGE_LABEL,
        icon: "banknoteOut",
        module: "phieu_chi",
      },
      {
        id: "ke-toan-cong-no",
        label: "Công nợ phải trả",
        icon: "wallet",
        module: "cong_no_phai_tra",
      },
      // Hóa đơn bán / Hóa đơn mua (04/12/2026): hai module RIÊNG, mỗi module một ô quyền. Hóa đơn bán
      // là chứng từ bán gộp nhiều đơn; ghi và xem hóa đơn chỉ ở đây, không còn ở ngăn Đơn hàng bán.
      {
        id: "ke-toan-hoa-don-mua",
        label: "Hóa đơn mua",
        icon: "fileText",
        module: "hoa_don_mua",
      },
      {
        id: "ke-toan-phieu-thu",
        label: "Phiếu thu",
        icon: "banknoteIn",
        module: "phieu_thu",
      },
      {
        id: "ke-toan-hoa-don-ban",
        label: "Hóa đơn bán",
        icon: "fileCheck",
        module: "hoa_don_ban",
      },
      {
        id: "ke-toan-cong-no-phai-thu",
        label: "Công nợ phải thu",
        icon: "handCoins",
        module: "cong_no_phai_thu",
      },
      // "Báo cáo công nợ" ĐÃ DỜI sang phân hệ "Báo cáo" (01/10/2026) — id/module giữ nguyên.
      {
        id: "ke-toan-tai-khoan-ngan-hang",
        label: "Tài khoản ngân hàng",
        icon: "landmark",
        module: "tk_ngan_hang",
      },
      // Tài sản & CCDC — module RIÊNG (`tai_san`), không ăn ké quyền `ke_toan`: người quản tài
      // sản có thể không phải người làm phiếu chi, và ngược lại.
      {
        id: "tai-san",
        label: "Tài sản & CCDC",
        icon: "toolbox",
        module: "tai_san",
      },
    ],
  },
  {
    // SECTION "Kho hàng" — GỘP màn nghiệp vụ kho (Yêu cầu nhập xuất · Báo cáo kho) + các kho ĐÃ
    // KHAI BÁO (inject ĐỘNG từ AppShell qua dynamicItems, key theo section id → xếp SAU 2 mục
    // nghiệp vụ, vì merge = [...items, ...dynamicItems]). `id`/`module` giữ nguyên nên routing +
    // quyền không đổi khi dời khỏi section "Nhập xuất kho" cũ (đã bỏ).
    id: "kho-hang",
    label: "Kho hàng",
    items: [
      // MỘT mục — bên trong chia tab VIỆC (Yêu cầu · Hộp yêu cầu) × CHIỀU (Nhập · Xuất).
      // Tab "Hộp yêu cầu" tự ẩn nếu vai không có create/view_stock (gate trong KhoPage).
      { id: "kho-main", label: "Yêu cầu nhập xuất", icon: "transfer", module: "kho" },
      // "Báo cáo kho" ĐÃ DỜI sang phân hệ "Báo cáo" (01/10/2026) — id/module giữ nguyên.
    ],
  },
  {
    // PHÂN HỆ "Báo cáo" (chủ chốt 01/10/2026): gom ba báo cáo của ba khối vào MỘT chỗ. Chỉ dời
    // vị trí menu — `id`, `module` và ô quyền của từng mục GIỮ NGUYÊN nên route, badge, dấu trang
    // và phân quyền không đổi.
    id: "bao-cao",
    label: "Báo cáo",
    items: [
      // Theo khách — ô quyền RIÊNG từ 24/09/2026, Xem = xem + xuất Excel.
      {
        id: "bao-cao-kinh-doanh",
        label: "Báo cáo kinh doanh",
        icon: "chartLine",
        module: "bao_cao_kinh_doanh",
      },
      // Sổ nhập-xuất + khóa kỳ + export MISA (kế toán). Module RIÊNG từ 24/09/2026 (mg `0329`).
      { id: "kho-baocao", label: "Báo cáo kho", icon: "chartColumn", module: "bao_cao_kho" },
      // MỘT mục, bên trong chia tab Phải trả / Phải thu (chủ chốt 03/09/2026). Module RIÊNG
      // `bao_cao_cong_no` từ 04/09/2026.
      {
        id: "ke-toan-bao-cao",
        label: "Báo cáo công nợ",
        icon: "bookOpen",
        module: "bao_cao_cong_no",
      },
      // Thu, chi theo mục × tháng (11/10/2026) — ô quyền RIÊNG, Xem = xem + xuất Excel.
      { id: "bao-cao-thu-chi", label: "Báo cáo thu chi", icon: "scale", module: "bao_cao_thu_chi" },
    ],
  },
  {
    id: "cau-hinh-dm",
    label: "Cấu hình danh mục",
    items: [
      { id: "may-thiet-bi", label: "Thiết bị & Máy móc", icon: "machine", module: "dm_thiet_bi" },
      { id: "cong-doan", label: "Công đoạn", icon: "listOrdered", module: "dm_cong_doan" },
      // Đơn vị & quy đổi: dùng chung cho khoán · kho · mua hàng, nên nằm ở danh mục chứ không
      // chôn trong màn Lương. MỘT mục cho hai bảng (đơn vị · cặp "1 tấn = 1.000 kg") — tách hai
      // mục thì hai cái tên gần trùng nhau, không ai đoán được vào đâu làm gì.
      { id: "don-vi", label: "Đơn vị & quy đổi", icon: "ruler", module: "dm_don_vi" },
      { id: "giay", label: "Giấy", icon: "paper", module: "dm_giay" },
      { id: "vat-tu-in-an", label: "Vật tư khác", icon: "canister", module: "dm_vat_tu" },
      // Thành phẩm: hàng của đơn hàng bán, hệ tự khai khi chốt đơn. Đứng CẠNH Vật tư khác vì
      // chung một bảng và người dùng hay nhầm hai chỗ (docs/prd-thanh-pham.md).
      { id: "thanh-pham", label: "Thành phẩm", icon: "packageCheck", module: "dm_thanh_pham" },
      // Hàng thương mại (08/11/2026, chỉ In Hà Phương): hàng mua về bán. Bản cài không bật phân hệ
      // `thuong_mai` thì máy chủ không trả module này ⇒ mục tự ẩn.
      { id: "hang-thuong-mai", label: "Hàng thương mại", icon: "store", module: "hang_thuong_mai" },
      // Khuôn: kho khuôn bế của xưởng — tên · khách · loại.
      // Bước cần dụng cụ ở Lệnh sản xuất chọn từ đây. Nhan đề đổi 18/09/2026;
      // `module` GIỮ chuỗi `khuon_be` vì nó nằm trong bảng phân quyền của DB thật.
      { id: "khuon-be", label: "Khuôn & phim", icon: "dieCut", module: "khuon_be" },
      // Khai báo kho: màn CRUD tạo/sửa kho. Kho tạo ở đây tự hiện thành mục dưới SECTION "Kho hàng".
      { id: "khai-bao-kho", label: "Khai báo kho", icon: "shelves", module: "dm_kho_hang" },
      // Tiêu chí KCS (module KCS kiêm nhiệm, mg 0250): checklist chuẩn hoá + công đoạn nào áp
      // dụng — dùng để chụp (snapshot) checklist khi phát hành lệnh (Task 3).
      { id: "kcs-tieu-chi", label: "Tiêu chí KCS", icon: "listChecks", module: "dm_kcs_tieu_chi" },
      // Xe giao hàng (12/09/2026): biển số · tải trọng · xe này ăn MỨC khoán km nào. Bảng giá
      // của từng mức khai ở Cấu hình lương — sửa giá là việc kế toán, không phải việc của
      // người khai biển số.
      { id: "xe", label: "Xe giao hàng", icon: "truck", module: "dm_xe" },
      // Xe giao hàng kiểu Hà Phương (`giao_hang_hp`): biển số + người phụ trách, không khoán km.
      // Hai mục cùng tên không bao giờ cùng hiện: bản cài HP tắt `giao_hang` (mất `dm_xe`).
      { id: "xe-giao-hang", label: "Xe giao hàng", icon: "truck", module: "xe_giao_hang" },
      // Mục thu chi (11/10/2026): mỗi phiếu thu / phiếu chi mang một mục từ đây.
      { id: "muc-thu-chi", label: "Mục thu chi", icon: "layers", module: "dm_muc_thu_chi" },
    ],
  },
  {
    id: "nhan-su-luong",
    label: "Nhân sự & Lương",
    items: [
      // Phòng ban = cây tổ chức: liệt kê theo HỒ SƠ, đếm theo hồ sơ, điều chuyển ghi Quá
      // trình công tác → việc của HCNS, không phải quản trị hệ thống. Đứng trước Hồ sơ nhân
      // sự vì nó là cái khung chứa.
      { id: "phong-ban", label: "Phòng ban", icon: "network", module: "phong_ban" },
      { id: "nhan-su", label: "Hồ sơ nhân sự", icon: "idCard", module: "nhan_su" },
      // Khoá RIÊNG `cham_cong` (10/08/2026) — trước đây dùng chung `nhan_su` nên cấp quyền xem
      // hồ sơ là mở luôn bảng công cả công ty. Vẫn nhận SELF_SERVICE: thợ chỉ có ô Tự phục vụ
      // cũng phải vào được màn này để bấm chấm công và xem công của mình.
      // Menu theo ĐÚNG ô của chính nó. Vai Công nhân được cấp `cham_cong` ở phạm vi "Của tôi"
      // ⇒ vẫn vào bấm giờ được; ai không được cấp thì không thấy menu (chủ chốt 15/08/2026).
      { id: "cham-cong", label: "Chấm công", icon: "mapPinCheck", module: "cham_cong" },
      { id: "nghi-phep", label: "Nghỉ phép", icon: "calendarX", module: "nghi_phep" },
      { id: "tang-ca", label: "Tăng ca", icon: "clockPlus", module: "tang_ca" },
      // Lương vào bằng Ô THẬT của chính nó. Trước 15/08/2026 còn mở qua `self_service` —
      // ô cấp sẵn cho mọi vai và ĐÃ GỠ khỏi bảng phân quyền, tức một cái cổng không tay nắm:
      // HCNS tắt ô Lương mà người ta vẫn vào được màn. Migration 0198 + `_luong_self()` bên
      // seed đã rót ô `luong` (Của tôi: Xem + Thao tác) cho mọi vai nên gỡ cổng ma không ai mất màn.
      { id: "luong", label: "Lương", icon: "coins", module: "luong" },
      // Nội quy lao động: ai cũng phải đọc, nhưng từ 10/08/2026 đi qua Ô QUYỀN `noi_quy` thật
      // (seed + migration cấp cho MỌI vai) chứ không còn nằm trong AUTHENTICATED_NAV_IDS.
      // ⚠ ĐỪNG dời lại lên "Tổng quan" và ĐỪNG đổi `id`/`module`: id là khoá route + khoá
      // MODULE_BY_NAV_ID, đổi là gãy cả điều hướng lẫn cổng quyền.
      {
        id: "noi-quy",
        label: "Nội quy công ty",
        icon: "scrollText",
        module: "noi_quy",
        modules: ["noi_quy"],
      },
    ],
  },
  {
    id: "quan-tri",
    label: "Quản lý hệ thống",
    items: [
      // Màn "Người dùng" ĐÃ BỎ: mọi tài khoản thuộc một hồ sơ nhân viên → quản tài khoản
      // ngay trong Hồ sơ nhân sự (tab "Tài khoản & Quyền"). Khoá `nguoi_dung` cũng GỠ HẲN
      // 24/09/2026 (mg `0331`) — bốn thao tác tài khoản thành ô chi tiết của `nhan_su`.
      // "Phòng ban" dời sang Nhân sự & Lương.
      { id: "quy-trinh-duyet", label: "Quy trình duyệt", icon: "workflow", module: "quy_trinh_duyet" },
      { id: "nhat-ky", label: "Nhật ký", icon: "history", module: "activity_log" },
    ],
  },
];

// id -> module key, for the shell's route gating.
export const MODULE_BY_NAV_ID: Record<string, string> = Object.fromEntries(
  NAV.flatMap((s) => s.items.map((i) => [i.id, i.module])),
);

/** nav id → những module cần có quyền đọc để vào được mục đó.
 *
 * ⚠️ PHẢI gom cả MENU CON. `NavChild` không khai `module` riêng nên nó **thừa hưởng** của item
 * cha; thiếu vế này thì mọi mục con tra ra `undefined` và `AppShell` chặn 403 — kể cả giám đốc
 * toàn quyền. Đúng lỗi đã xảy ra 04/08/2026 khi gom "Đơn mua hàng" + "Phiếu chi" thành con của
 * "Kế toán thu mua": hai mục đang chạy tốt bỗng báo "không có quyền truy cập".
 */
export const MODULES_BY_NAV_ID: Record<string, string[]> = Object.fromEntries(
  NAV.flatMap((s) =>
    s.items.flatMap((i) => {
      const mods = i.modules ?? [i.module];
      return [
        [i.id, mods] as [string, string[]],
        // Menu con có khoá riêng thì dùng khoá đó — nếu vẫn kế thừa của cha thì hàng rào ở
        // AppShell sẽ cho vào cả ba màn con chỉ vì có quyền một màn.
        ...(i.children ?? []).map(
          (c) => [c.id, c.module ? [c.module] : mods] as [string, string[]],
        ),
      ];
    }),
  ),
);

interface SidebarProps {
  activeId: string;
  onSelect: (id: string) => void;
  readable: ReadonlySet<string>;
  /** Menu con ĐỘNG theo item id (vd các kho đã cấu hình dưới "Kho hàng"). */
  itemChildren?: Record<string, NavChild[]>;
  /** Item ĐỘNG chèn vào 1 SECTION (theo section id) — vd các kho đã khai báo dưới section "Kho hàng". */
  dynamicItems?: Record<string, NavItem[]>;
  /** Badge số (đỏ) theo item id — vd "nghi-phep": số đơn chờ duyệt. Ẩn khi ≤0/absent. */
  badges?: Record<string, number>;
  /** Mục in SỐ thay cho chấm đỏ (Hộp thư: số chưa đọc). */
  counts?: Record<string, number>;
  /** Item ẩn hẳn dù có quyền Read module — cho mục cần quyền CHI TIẾT (vd "Hộp yêu cầu kho"
   *  cần `can_create`/`can_view_stock`). Sidebar không biết ma trận quyền nên AppShell tính sẵn. */
  hiddenIds?: ReadonlySet<string>;
  /** Đóng ngăn kéo — CHỈ dùng ở màn hẹp (≤1024px), nút ✕ ẩn hoàn toàn ở màn rộng. */
  onClose?: () => void;
}

/** Nhánh cây ĐỘNG đang GẬP — nhớ qua lần vào, nếu không thì mỗi lần F5 lại bung cả 11 tổ và
 *  việc gập thành vô nghĩa. Chế độ riêng tư chặn localStorage ⇒ bọc try, mất nhớ chứ không vỡ màn. */
const GAP_KEY = "sidebar.gapNhanh";

/** Cắt những item bị nhánh GẬP che: leo chuỗi cha, gặp một nút đang gập là ẩn. Cha bị bộ lọc
 *  quyền loại mất thì chuỗi đứt ngay đó (coi như gốc) — không ẩn oan tổ mà người này xem được. */
function locGap(items: NavItem[], gap: ReadonlySet<string>): NavItem[] {
  if (!gap.size) return items;
  const cha = new Map(items.map((i) => [i.id, i.parentId]));
  return items.filter((i) => {
    for (let p = i.parentId; p && cha.has(p); p = cha.get(p)) {
      if (gap.has(p)) return false;
    }
    return true;
  });
}

function docGap(): Set<string> {
  try {
    const raw = localStorage.getItem(GAP_KEY);
    const xs = raw ? JSON.parse(raw) : [];
    return new Set(Array.isArray(xs) ? xs.filter((x) => typeof x === "string") : []);
  } catch {
    return new Set();
  }
}

/** Tên mục theo bản cài, dùng chung cho thanh bên và điện thoại. Bật phân hệ thương mại thì đơn còn
 *  lại gọi là "Đơn hàng sản xuất" cho khỏi lẫn với đơn thương mại. */
export function mucTheoBanCai<T extends { id: string; label: string }>(muc: T, tachThuongMai: boolean): T {
  return tachThuongMai && muc.id === "don-hang-ban" ? { ...muc, label: "Đơn hàng sản xuất" } : muc;
}

/** Tên màn của một đơn theo loại, đúng chữ đang hiện trên thanh bên — ngăn đơn ghi ở dòng trên cùng. */
export function tenManDon(sourceType: string | null | undefined, tachThuongMai: boolean): string {
  const id = sourceType === "thuong_mai" ? "don-hang-thuong-mai" : "don-hang-ban";
  const muc = NAV.flatMap((s) => s.items).find((i) => i.id === id)!;
  return mucTheoBanCai(muc, tachThuongMai).label;
}

export function Sidebar({ activeId, onSelect, readable, itemChildren, dynamicItems, badges, counts, hiddenIds, onClose }: SidebarProps) {
  const tenNhomNhanSu = useTenNhomNhanSu();
  const tachThuongMai = !useTat()("thuong_mai");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [gap, setGap] = useState<Set<string>>(docGap);
  // Điện thoại: menu là trang toàn màn ~60 mục — có ô tìm. Máy lớn không vẽ ô này.
  const laDT = useLaDienThoai();
  const [tim, setTim] = useState("");
  const timChuan = laDT ? boDau(tim.trim()) : "";

  useEffect(() => {
    try { localStorage.setItem(GAP_KEY, JSON.stringify([...gap])); } catch { /* riêng tư/đầy */ }
  }, [gap]);

  function toggle(set: Set<string>, id: string): Set<string> {
    const next = new Set(set);
    next.has(id) ? next.delete(id) : next.add(id);
    return next;
  }

  // Only show items whose module the role can Read; drop now-empty sections. Inject any
  // dynamic children (e.g. configured warehouses) onto their host item.
  const sections = NAV.map((s) => {
    // Gộp item tĩnh + item ĐỘNG của section (vd kho đã khai báo dưới "Kho hàng"), rồi lọc theo quyền.
    const merged = [...s.items, ...(dynamicItems?.[s.id] ?? [])];
    const duoc = merged
        .filter((i) => !hiddenIds?.has(i.id))
        .filter((i) =>
          AUTHENTICATED_NAV_IDS.has(i.id) ||
          (i.modules ?? [i.module]).some((module) => readable.has(module)),
        )
        .map((i) => mucTheoBanCai(i, tachThuongMai))
        .map((i) => {
          const dyn = itemChildren?.[i.id];
          if (dyn && dyn.length) return { ...i, children: dyn };
          // Menu con có khoá riêng → ẩn con nào chưa được cấp. Con không khai khoá thì theo cha
          // (giữ nguyên nếp cũ của mọi nhóm khác).
          if (!i.children?.some((c) => c.module)) return i;
          return {
            ...i,
            children: i.children.filter((c) => !c.module || readable.has(c.module)),
          };
        });
    // Nút cha phải tính TRƯỚC khi cắt nhánh gập — cắt xong thì cha không còn con nào để nhận ra
    // mình là cha, nút ▾ biến mất và nhánh gập rồi không mở lại được.
    const coCon = new Set(duoc.map((i) => i.parentId).filter((x): x is string => !!x));
    if (timChuan) {
      // Đang tìm: phẳng, bỏ gập — khớp tên mục, tên menu con hoặc tên nhóm.
      const khop = (t: string) => khopGanDung(t, timChuan);
      const theoNhom = khop(s.label);
      const items = duoc
        .map((i) => {
          if (theoNhom || khop(i.label)) return i;
          const con = i.children?.filter((c) => khop(c.label));
          return con?.length ? { ...i, children: con } : null;
        })
        .filter((i): i is NavItem => !!i);
      return { ...s, coCon: new Set<string>(), items };
    }
    return { ...s, coCon, items: locGap(duoc, gap) };
  }).filter((s) => s.items.length > 0);

  // Auto-mở item cha khi một menu con của nó đang active (mở lại trang / deep-link).
  useEffect(() => {
    const host = sections
      .flatMap((s) => s.items)
      .find((i) => i.children?.some((c) => c.id === activeId));
    if (host) setExpanded((prev) => (prev.has(host.id) ? prev : new Set(prev).add(host.id)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId, itemChildren]);

  // Đi thẳng tới một tổ nằm trong nhánh đang GẬP (bấm toast "có việc mới", mở lại link cũ) → bung
  // chuỗi cha ra cho thấy hàng đang đứng. Chỉ bám `activeId`: tự tay gập trong lúc đang đứng ở một
  // nút con thì nhánh KHÔNG bung lại — đó là ý người dùng.
  useEffect(() => {
    const cha = new Map(
      Object.values(dynamicItems ?? {}).flat().map((i) => [i.id, i.parentId]),
    );
    const chuoi: string[] = [];
    for (let p = cha.get(activeId); p; p = cha.get(p)) chuoi.push(p);
    if (!chuoi.length) return;
    setGap((prev) => {
      if (!chuoi.some((x) => prev.has(x))) return prev;
      const next = new Set(prev);
      for (const x of chuoi) next.delete(x);
      return next;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId, dynamicItems]);

  return (
    <aside className="sidebar">
      {/* ✕ chỉ hiện khi sidebar là NGĂN KÉO (màn hẹp): lúc đó nó phủ lên Topbar nên nút
          hamburger khuất, người dùng cần một đường đóng nhìn thấy được ngoài việc chạm màn che. */}
      <button
        type="button"
        className="sidebar__close"
        onClick={onClose}
        aria-label="Đóng menu điều hướng"
      >
        <Icon name="x" size={18} />
      </button>
      <a className="sidebar__brand" href="#" aria-label="Sao Việt Nhật — Hệ thống ERP">
        <span className="sidebar__logo">
          <img src={logoUrl} alt="" width={28} height={28} />
        </span>
        <span className="sidebar__brandtext">
          <strong className="sidebar__name">Sao Việt Nhật</strong>
          <span className="sidebar__tag">Hệ thống ERP</span>
        </span>
      </a>

      {laDT && (
        <div className="sidebar__tim">
          <Icon name="search" size={16} />
          <input
            type="search"
            value={tim}
            onChange={(e) => setTim(e.target.value)}
            placeholder="Tìm màn: lương, phiếu chi, kho…"
            aria-label="Tìm mục menu"
          />
        </div>
      )}
      <nav className="sidebar__nav" aria-label="Điều hướng chính">
        {sections.map((section) => {
          const isCollapsed = !timChuan && collapsed.has(section.id);
          return (
            <div className="sidebar__section" key={section.id}>
              <button
                type="button"
                className="sidebar__sectionhead"
                aria-expanded={!isCollapsed}
                onClick={() => setCollapsed((s) => toggle(s, section.id))}
              >
                <span>{section.id === "nhan-su-luong" ? tenNhomNhanSu : section.label}</span>
                <Icon
                  name="chevron"
                  size={14}
                  className={`sidebar__caret${isCollapsed ? " is-collapsed" : ""}`}
                />
              </button>

              {!isCollapsed && (
                <ul className="sidebar__items">
                  {section.items.map((item) => (
                    <NavRow
                      key={item.id}
                      item={item}
                      activeId={activeId}
                      isOpen={expanded.has(item.id) || (!!timChuan && !!item.children?.length)}
                      badge={badges?.[item.id] ?? 0}
                      so={counts?.[item.id] ?? 0}
                      coCon={section.coCon.has(item.id)}
                      dangGap={gap.has(item.id)}
                      onSelect={onSelect}
                      onToggle={() => setExpanded((s) => toggle(s, item.id))}
                      onGap={() => setGap((s) => toggle(s, item.id))}
                    />
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </nav>
    </aside>
  );
}

interface NavRowProps {
  item: NavItem;
  activeId: string;
  isOpen: boolean;
  badge?: number;
  so?: number;
  /** Có item khác nhận mình làm `parentId` → mọc nút ▾ gập nhánh. */
  coCon?: boolean;
  dangGap?: boolean;
  onSelect: (id: string) => void;
  onToggle: () => void;
  onGap?: () => void;
}

function NavRow({ item, activeId, isOpen, badge, so, coCon, dangGap, onSelect, onToggle, onGap }: NavRowProps) {
  const hasChildren = !!item.children?.length;
  const childActive = item.children?.some((c) => c.id === activeId) ?? false;
  const active = activeId === item.id || (childActive && !isOpen);

  return (
    <li>
      <div className={`sidebar__row${coCon ? " has-twisty" : ""}${active ? " is-active" : ""}`}>
      <button
        type="button"
        className={`sidebar__link${active ? " is-active" : ""}`}
        // Tooltip = nhãn ĐẦY ĐỦ: hàng menu cắt chữ (…) khi rail hẹp, rê chuột vẫn đọc được tên module.
        title={coCon ? `${item.label}: nhóm tổ, bấm để ${dangGap ? "mở" : "thu gọn"} các tổ bên trong` : item.label}
        // Thụt tối đa 4 nấc: cây sâu hơn mà thụt tiếp thì rail hẹp không còn chỗ cho tên tổ.
        style={item.indent ? { paddingLeft: `calc(var(--sp-3) + ${Math.min(item.indent, 4) * 14}px)` } : undefined}
        aria-current={activeId === item.id ? "page" : undefined}
        aria-expanded={hasChildren ? isOpen : coCon ? !dangGap : undefined}
        // Tổ cha chỉ là nhóm: bấm tên = gập/mở nhánh, không mở bàn (chỉ tổ lá nhận việc, 10/10/2026).
        onClick={() => (hasChildren ? onToggle() : coCon ? onGap?.() : onSelect(item.id))}
      >
        {/* Tổ cha là nhóm, không có bàn ⇒ không mang icon tổ; icon chỉ ở tổ lá (nơi nhận việc). */}
        {!coCon && <Icon name={item.icon} className="sidebar__icon" />}
        <span className="sidebar__label">{item.label}</span>
        {!!so && <span className="sidebar__so" aria-label={`${so} mục chờ`}>{so > 99 ? "99+" : so}</span>}
        {/* Chỉ CHẤM ĐỎ, không in số (chủ chốt 29/09/2026). */}
        {badge != null && badge > 0 && (
          <span
            className="sidebar__badge"
            aria-label="Có việc mới"
            title="Có việc mới"
          />
        )}
        {hasChildren && (
          <Icon
            name="chevron"
            size={14}
            className={`sidebar__caret${isOpen ? "" : " is-collapsed"}`}
          />
        )}
      </button>
      {/* Mũi tên gập ở mép phải — cùng việc với bấm tên tổ cha, giữ làm dấu hiệu "có nhánh". */}
      {coCon && (
        <button
          type="button"
          className={`sidebar__twisty${dangGap ? " is-collapsed" : ""}`}
          aria-expanded={!dangGap}
          aria-label={`${dangGap ? "Mở" : "Thu gọn"} các tổ trong ${item.label}`}
          title={dangGap ? "Mở các tổ bên trong" : "Thu gọn các tổ bên trong"}
          onClick={onGap}
        >
          <Icon name="chevron" size={14} />
        </button>
      )}
      </div>

      {hasChildren && isOpen && (
        <ul className="sidebar__sub">
          {item.children!.map((child) => (
            <li key={child.id}>
              <button
                type="button"
                className={`sidebar__sublink${activeId === child.id ? " is-active" : ""}`}
                title={child.label}
                aria-current={activeId === child.id ? "page" : undefined}
                onClick={() => onSelect(child.id)}
              >
                {child.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
