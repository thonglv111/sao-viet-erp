import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { SalaryAdvance } from "../../../../api/client";
import { TamUngChonNhieu } from "./TamUngChonNhieu";
import { TamUngHanhDong } from "./TamUngHanhDong";

afterEach(cleanup);

const phieu = (id: number) => ({ id, status: "pending", amount: 1_000_000 }) as SalaryAdvance;
const khong = () => {};

const thanh = (choToi: Set<number>, daChon = [phieu(1), phieu(2)], idsLoc = new Set([1, 2])) => render(
  <TamUngChonNhieu tab="cho_duyet" coPhieuTrongTab idsLoc={idsLoc} daChon={daChon}
    dangChonTatCa={false} onChonTatCa={khong} onBoChon={khong} chiXemChon={false} setChiXemChon={khong} busy={false}
    choToi={choToi} canLapPhieuChi={false} canXuat={false} onDuyet={vi.fn()} onTuChoi={vi.fn()}
    onLapPhieuChi={khong} onXuatExcel={khong} />,
);

describe("nút quyết tạm ứng đi theo luồng duyệt", () => {
  it("dòng có nút khi phiếu chờ mình, dù vai không tích ô duyệt", () => {
    render(<table><tbody><tr><TamUngHanhDong a={phieu(1)} pc={null} choToi canApproveAdvance={false} onTuChoi={khong} canLapPhieuChi={false}
      act={khong} token="t" onLapPhieuChi={khong} /></tr></tbody></table>);
    expect(screen.getByRole("button", { name: "Duyệt" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Từ chối" })).toBeTruthy();
  });

  it("thanh chọn nhiều đếm riêng phiếu chờ mình", () => {
    thanh(new Set([2]));
    expect(screen.getByRole("button", { name: /Duyệt 1 phiếu/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Từ chối 1 phiếu/ })).toBeTruthy();
  });

  it("không có phiếu chờ mình và chưa tick gì thì không có thanh", () => {
    thanh(new Set(), []);
    expect(screen.queryByRole("toolbar")).toBeNull();
  });

  it("có phiếu chờ mình mà chưa tick gì vẫn có nút chọn tất cả", () => {
    thanh(new Set([2]), []);
    expect(screen.getByRole("button", { name: "Chọn tất cả 2 phiếu đang lọc" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Duyệt/ })).toBeNull();
  });

  it("chỉ tick phiếu của người khác thì nói vì sao và bỏ chọn được, không có nút Duyệt", () => {
    thanh(new Set([2]), [phieu(1)]);
    expect(screen.getByRole("toolbar").textContent).toContain("Đã chọn 1 phiếu. Tổng 1.000.000đ");
    expect(screen.getByText("Phiếu đã chọn đang chờ người khác duyệt.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Bỏ chọn" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Duyệt|Từ chối/ })).toBeNull();
  });

  it("câu báo phiếu bị bộ lọc che không thừa dấu cách trước dấu chấm", () => {
    thanh(new Set([1]), [phieu(1), phieu(2)], new Set([1]));
    expect(screen.getByRole("toolbar").textContent).toContain("Tổng 2.000.000đ. 1 phiếu đang không hiện vì bộ lọc");
  });
});
