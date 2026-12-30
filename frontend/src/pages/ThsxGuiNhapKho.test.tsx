import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { SxWorkItemChiTiet } from "../api/client";
import { PermissionsProvider, buildCapabilities, type PhanHe } from "../auth/permissions";
import { ThsxDrawer, tabTuCu, type ThsxDrawerTab } from "./ThsxDrawer";
import type { ThsxExec } from "./ThsxExecPanels";

vi.mock("./ThsxTepLenh", () => ({ ThsxTepLenh: () => null }));
vi.mock("./ThsxKetQuaKcs", () => ({ ThsxKetQuaKcs: () => <div>[kết quả KCS]</div> }));
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

function chiTiet(them: { run?: boolean; nhapKho?: { con_gui: number; da_gui: number; da_nhan: number } | null } = {}) {
  const { run = true, nhapKho = { con_gui: 2000, da_gui: 0, da_nhan: 0 } } = them;
  return {
    cong_viec: {
      id: 1, department_id: 7, nguon_ma: "LSX26-0001", nguon_ten: "Hộp bánh", ten_cong_doan: "Dán",
      loai_buoc: "may", nha_cung_cap: null, may_id: null, may: null, quy_cach: null, ghi_chu: null,
      trang_thai: "completed", khuons: [], don_vi_tinh: "hộp",
    },
    trang_thai: "completed", version: 1,
    quyen: { run_order: run }, quyen_muc: run ? { run_order: "all" } : {},
    phan_cong: [], phien_chay: [], khoang_tham_gia: [],
    ban_giao_di: [], ban_giao_den: [], ban_giao_chang_sau: [], ho_tro: [],
    san_luong: { tong_tot: 2000, da_giao: 0, batches: [], muc_tieu: null, thuc_nhan: null, con_thieu: null, don_vi: "cai" },
    nhap_kho: nhapKho,
  } as unknown as SxWorkItemChiTiet;
}

function mo(ct: SxWorkItemChiTiet, tat: PhanHe[], tab: ThsxDrawerTab = "gn") {
  const guiNhapKho = vi.fn().mockResolvedValue(true);
  render(
    <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set<PhanHe>(tat)}>
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]} mayOptions={[]}
        exec={{ guiNhapKho } as unknown as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onTamDung={vi.fn()} onKetThuc={vi.fn()} onClose={vi.fn()} tabDau={tab}
        onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} />
    </PermissionsProvider>,
  );
  return { guiNhapKho };
}

describe("ThsxDrawer · Gửi nhập kho khi tắt KCS", () => {
  it("bấm một lần gửi số máy chủ tính, nút khoá tới khi số mới về", async () => {
    const { guiNhapKho } = mo(chiTiet(), ["kcs"]);
    const nut = screen.getByRole("button", { name: "Gửi kho 2.000 hộp" });
    fireEvent.click(nut);
    expect(guiNhapKho).toHaveBeenCalledWith(1, "Đã gửi nhập kho 2.000 hộp.");
    await vi.waitFor(() => expect((nut as HTMLButtonElement).disabled).toBe(true));
  });

  it("chỉ có Xem: thấy số, không thấy nút", () => {
    mo(chiTiet({ run: false, nhapKho: { con_gui: 800, da_gui: 1200, da_nhan: 1200 } }), ["kcs"]);
    expect(screen.queryByRole("button", { name: /Gửi kho/ })).toBeNull();
    expect(screen.getByText("800 hộp chưa gửi kho")).toBeTruthy();
    expect(screen.getByText("Đã gửi kho 1.200 hộp")).toBeTruthy();
    expect(screen.getByText("Kho đã nhận 1.200 hộp")).toBeTruthy();
  });

  it("chưa ghi sản lượng thì nói chưa có hàng chờ gửi", () => {
    mo(chiTiet({ nhapKho: { con_gui: 0, da_gui: 0, da_nhan: 0 } }), ["kcs"]);
    expect(screen.getByText("Chưa có hàng gửi kho")).toBeTruthy();
  });

  it("tắt KCS: không còn tab KCS, không chữ KCS; đường dẫn tab cũ về tab mặc định", () => {
    mo(chiTiet(), ["kcs"], tabTuCu("kcs"));
    expect(screen.queryByRole("tab", { name: /KCS/ })).toBeNull();
    expect(screen.getByRole("tab", { name: "Làm việc" }).getAttribute("aria-selected")).toBe("true");
    // Tab Vật tư và Lịch sử tự gọi API / cần dữ liệu riêng — không có chữ KCS ở đó (đã rà bằng máy thử).
    for (const t of screen.getAllByRole("tab").filter((x) => !/Vật tư|Lịch sử/.test(x.textContent ?? ""))) {
      fireEvent.click(t);
      expect(document.body.textContent).not.toContain("KCS");
    }
  });

  it("còn KCS thì như cũ: có tab KCS, bước cuối nói gửi kho ở tab KCS", () => {
    mo(chiTiet({ nhapKho: null }), []);
    expect(screen.getByRole("tab", { name: "KCS" })).toBeTruthy();
    expect(screen.getByText("Đề nghị nhập kho ở tab KCS")).toBeTruthy();
  });
});
