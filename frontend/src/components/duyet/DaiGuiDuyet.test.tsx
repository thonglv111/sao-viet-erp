import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { VongTrenDuong, XemTruocDuong } from "../../api/duyet";
import { DaiGuiDuyet } from "./DaiGuiDuyet";
import { DaiDaSua, DaiTraLai } from "./DaiTraLai";
import { chuNutGui } from "./duongDi";
import type { DuongNgan } from "./TabQuyTrinh";

const nguoi = (id: string, name: string) => ({ id, name, unit: null });
type Buoc = NonNullable<XemTruocDuong["approval"]>["steps"][number];
const buoc = (index: number, title: string, members: Buoc["groups"][number]["members"], them: Partial<Buoc> = {}): Buoc => ({
  index, node: `s${index}`, title, after: index ? [index - 1] : [], status: "waiting", reason: null, error: null,
  groups: [{ mode: "one", quorum: null, members }], dueAfterHours: null, returnTo: "submitter", resubmit: "restart", ...them,
});
const xemTruoc = (steps: Buoc[], them: Partial<XemTruocDuong> = {}): XemTruocDuong => ({
  submitter: nguoi("1", "Dương Quỳnh Trang"),
  approval: {
    flow: { id: "f", title: "Đơn mua hàng", version: 1, versionId: "v" }, target: "review", steps,
    graph: { nodes: [], names: {} } as unknown as NonNullable<XemTruocDuong["approval"]>["graph"],
    route: { nodes: [], choices: {}, values: {} },
  },
  blocked: false, problems: [], downstream: [], fields: [], fieldInfo: [], ...them,
});
const PHUC = { ...nguoi("2", "Ngô Hồng Phúc"), delegate: null };
const DAT = { ...nguoi("3", "Đỗ Tiến Đạt"), delegate: { ...nguoi("4", "Phan Kim Loan"), until: "2026-12-31T00:00:00Z" } };

describe("chuNutGui", () => {
  it("gọi đúng tên người được hỏi đầu tiên, người duyệt thay nếu có", () => {
    expect(chuNutGui(xemTruoc([buoc(0, "Kho duyệt", [PHUC])])).nhan).toBe("Gửi Ngô Hồng Phúc duyệt");
    expect(chuNutGui(xemTruoc([buoc(0, "Kho duyệt", [DAT])])).daGui).toBe("Đã gửi Phan Kim Loan duyệt.");
  });
  it("không còn ai để hỏi thì là Xác nhận", () => {
    expect(chuNutGui(xemTruoc([buoc(0, "Kho duyệt", [], { status: "skipped" })])).nhan).toBe("Xác nhận");
    expect(chuNutGui(null).nhan).toBe("Gửi duyệt");
  });
});

describe("DaiGuiDuyet", () => {
  it("kể người lập, người được hỏi và người duyệt thay; mở được sơ đồ kèm nút gửi", () => {
    const gui = vi.fn();
    render(<DaiGuiDuyet xemTruoc={xemTruoc([buoc(0, "Kho duyệt", [DAT]), buoc(1, "Giám đốc duyệt", [PHUC])])} gui={{ onGui: gui }} />);
    const hang = screen.getByRole("list", { name: "Đơn này gửi qua ai" });
    expect(within(hang).getByText("Phan Kim Loan")).toBeTruthy();
    expect(within(hang).getByText("Duyệt thay Đỗ Tiến Đạt")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Xem quy trình" }));
    fireEvent.click(screen.getByRole("button", { name: "Gửi Phan Kim Loan duyệt" }));
    expect(gui).toHaveBeenCalledOnce();
  });
  it("thiếu người duyệt thì nói chưa gửi được và vì sao", () => {
    render(<DaiGuiDuyet xemTruoc={xemTruoc([buoc(0, "Trưởng ca duyệt", [], { status: "error" })], {
      blocked: true, problems: [{ code: "x", message: "Chưa ai giữ vai Trưởng ca.", node: "s0" }],
    })} />);
    expect(screen.getByRole("alert").textContent).toContain("Chưa gửi được");
    expect(screen.getByRole("alert").textContent).toContain("Chưa ai giữ vai Trưởng ca.");
    expect(screen.getByText("Nhờ quản trị viên chọn")).toBeTruthy();
  });
  it("câu ngắn ở điện thoại kể đủ người của bước, cả khi ai cũng phải duyệt", () => {
    const { container, rerender } = render(<DaiGuiDuyet xemTruoc={xemTruoc([buoc(0, "Duyệt", [PHUC, DAT])])} />);
    const cau = () => container.querySelector(".dy-gui__cau")!.textContent;
    expect(cau()).toBe("Gửi Ngô Hồng Phúc hoặc 1 người khác");
    rerender(<DaiGuiDuyet xemTruoc={xemTruoc([
      buoc(0, "Duyệt", [PHUC, DAT], { groups: [{ mode: "all", quorum: null, members: [PHUC, DAT] }] }),
      buoc(1, "Giám đốc duyệt", [PHUC]),
    ])} />);
    expect(cau()).toBe("Gửi Ngô Hồng Phúc cùng 1 người nữa rồi Ngô Hồng Phúc");
  });
  it("không có ai phải duyệt thì không vẽ gì", () => {
    const { container } = render(<DaiGuiDuyet xemTruoc={xemTruoc([])} />);
    expect(container.textContent).toBe("");
  });
});

const vong = (them: Partial<VongTrenDuong>): VongTrenDuong => ({
  runId: "r", round: 1, flowTitle: null, flowVersion: 1, status: "returned", submitter: nguoi("1", "Dương Quỳnh Trang"),
  submittedAt: "2026-12-24T10:00:00Z", endedAt: null, currentLevel: null, active: [], levels: [], message: null,
  returned: null, changes: null, graph: null, route: null, ...them,
});
const duong = (v: VongTrenDuong, them: Partial<DuongNgan> = {}): DuongNgan => ({ rounds: [v], work: [], pending: [], next: [], ...them });

describe("phiếu bị trả", () => {
  it("nói ai trả, vì sao, dòng nào cần sửa và cho nhắn khi gửi lại", () => {
    const nhan = vi.fn();
    render(<DaiTraLai duong={duong(vong({ returned: { reason: "Đơn giá cao.", lineIds: ["b"], at: "", by: nguoi("2", "Ngô Hồng Phúc") } }))}
      dong={[{ id: "a", ten: "Giấy Couche" }, { id: "b", ten: "Mực đen" }]} onLoiNhan={nhan} />);
    expect(screen.getByText("Ngô Hồng Phúc trả lại")).toBeTruthy();
    expect(screen.getByRole("list", { name: "Dòng cần sửa" }).textContent).toBe("Sửa dòng 2: Mực đen");
    fireEvent.change(screen.getByLabelText("Nhắn Ngô Hồng Phúc (không bắt buộc)"), { target: { value: "Đã sửa" } });
    expect(nhan).toHaveBeenCalledWith("Đã sửa");
  });
  it("bị từ chối chỉ hiện khi màn xin, không có ô nhắn; đơn xin hủy nói giữ nguyên đơn", () => {
    const d = duong(vong({ status: "rejected", returned: { reason: "Chưa tới kỳ.", lineIds: [], at: "", by: nguoi("2", "Ngô Hồng Phúc") } }));
    const { container, rerender } = render(<DaiTraLai duong={d} onLoiNhan={vi.fn()} />);
    expect(container.textContent).toBe("");
    rerender(<DaiTraLai duong={d} tuChoi="tam_ung" onLoiNhan={vi.fn()} />);
    expect(screen.getByRole("alert").textContent).toContain("Ngô Hồng Phúc từ chối");
    expect(screen.getByText("Chưa tới kỳ.")).toBeTruthy();
    expect(screen.queryByRole("textbox")).toBeNull();
    rerender(<DaiTraLai duong={d} tuChoi="huy_nghi_phep" />);
    expect(screen.getByRole("alert").textContent).toContain("Ngô Hồng Phúc giữ nguyên đơn");
  });
  it.each([["running", true], ["returned", false], ["approved", false]] as const)(
    "dải đã sửa: vòng %s thì hiện = %s", (status, hien) => {
      render(<DaiDaSua duong={duong(vong({ round: 2, status, changes: { fields: [], lines: [
        { table: "lines", lineId: "a", position: 1, kind: "removed", fields: [] },
      ], matched: {} } }))} />);
      expect(Boolean(screen.queryByText("Dương Quỳnh Trang đã sửa và gửi lại"))).toBe(hien);
    });
  it("vòng đang chạy thì không hiện dải đỏ, chỉ kể phần đã sửa", () => {
    const d = duong(vong({ round: 2, status: "running", changes: { fields: [], lines: [
      { table: "lines", lineId: "a", position: 1, kind: "removed", fields: [] },
    ], matched: {} } }));
    render(<><DaiTraLai duong={d} /><DaiDaSua duong={d} /></>);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText("Dương Quỳnh Trang đã sửa và gửi lại")).toBeTruthy();
    expect(screen.getByRole("listitem").textContent).toBe("Bỏ dòng 1");
  });
});
