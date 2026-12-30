// Dòng Khuôn ở ngăn Việc của tổ bày nút theo đúng cổng máy chủ: xin xuất và trả khuôn lấy từ kho đòi quyền Kho.
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import type { SxWorkItemChiTiet } from "../../api/client";
import { ThsxDrawer } from "../ThsxDrawer";
import type { ThsxExec } from "../ThsxExecPanels";

vi.mock("../ThsxTepLenh", () => ({ ThsxTepLenh: () => null }));
vi.mock("../ThsxKetQuaKcs", () => ({ ThsxKetQuaKcs: () => null }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

function mo(quyen: Record<string, boolean>, cv: Record<string, unknown> = {}, tt = "released") {
  const ct = {
    cong_viec: {
      id: 1, department_id: 7, nguon_ma: "LSX26-0001", nguon_ten: "Hộp bánh", ten_cong_doan: "Bế",
      loai_buoc: "may", nha_cung_cap: null, may_id: null, may: null, quy_cach: null, ghi_chu: null, trang_thai: tt,
      khuons: [{ ma: "KB-0004", ten: "Hộp 4 ngăn", trong_kho: false }], khuon_da_nhan: false, khuon_da_tra: false, ...cv,
    },
    trang_thai: tt, version: 1, quyen, quyen_muc: {},
    phan_cong: [], phien_chay: [], khoang_tham_gia: [],
    ban_giao_di: [], ban_giao_den: [], ban_giao_chang_sau: [], ho_tro: [],
    san_luong: { tong_tot: 0, da_giao: 0, batches: [], muc_tieu: null, thuc_nhan: null, con_thieu: null, don_vi: null },
  } as unknown as SxWorkItemChiTiet;
  render(
    <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]} mayOptions={[]}
      exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()} onBatDau={vi.fn()} onNhanKhuon={vi.fn()}
      onYeuCauXuatKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()} onKetThuc={vi.fn()} onClose={vi.fn()} />,
  );
}

const trongKho = { khuons: [{ ma: "KB-0004", ten: "Hộp 4 ngăn", trong_kho: true }] };
const nut = (name: string) => screen.queryByRole("button", { name });

describe("Việc của tổ · dòng Khuôn", () => {
  it("khuôn trong kho mà thiếu quyền Kho: không bày nút, nói cần nhờ ai", () => {
    mo({ run_order: true }, trongKho);
    expect(nut("Yêu cầu xuất khuôn")).toBeNull();
    expect(nut("Đã nhận khuôn")).toBeNull();
    expect(document.body.textContent).toContain("Khuôn KB-0004 còn trong kho");
    expect(screen.getByText("Cần quyền Kho ở tổ này mới yêu cầu xuất được")).toBeTruthy();
  });

  it("chỉ có quyền Kho: thấy nút Yêu cầu xuất khuôn", () => {
    mo({ warehouse: true }, trongKho);
    expect(nut("Yêu cầu xuất khuôn")).toBeTruthy();
  });

  it("đã yêu cầu xuất: không bảo bấm nút nữa", () => {
    mo({ run_order: true, warehouse: true }, { ...trongKho, khuon_yeu_cau: { ma: "DNX1", loai: "XUAT", trang_thai: "approved" } });
    expect(nut("Yêu cầu xuất khuôn")).toBeNull();
    expect(document.body.textContent).toContain("Đang chờ kho xuất khuôn KB-0004 theo yêu cầu DNX1");
  });

  it("trả khuôn lấy từ kho theo quyền Kho, khuôn khai tay theo quyền Thực hiện lệnh", () => {
    const tra = { khuon_da_nhan: true, khuon_tra_can_kho: true };
    mo({ run_order: true }, tra, "completed");
    expect(nut("Trả khuôn")).toBeNull();
  });

  it("người chỉ có quyền Kho trả được khuôn lấy từ kho", () => {
    mo({ warehouse: true }, { khuon_da_nhan: true, khuon_tra_can_kho: true }, "completed");
    expect(nut("Trả khuôn")).toBeTruthy();
  });
});
