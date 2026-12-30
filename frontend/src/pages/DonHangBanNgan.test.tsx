/** Ngăn chi tiết đơn dùng vỏ ngăn chung: Esc đóng, đang gõ trong hộp thì hỏi trước. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const treo = vi.hoisted(() => {
  const moi = (): unknown => new Proxy(() => new Promise(() => {}), { get: (_t, k) => (k === "then" ? undefined : moi()) });
  return moi;
});
vi.mock("../api/client", async (goc) => ({ ...(await goc<typeof import("../api/client")>()), api: treo() }));
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 1 } }) }));
vi.mock("../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../auth/permissions")>()), useCan: () => () => true,
}));

import { OrderDrawer } from "./DonHangBanPage";

const don = {
  id: 1, order_no: "DH-1", status: "draft", source_type: "bao_gia", customer_id: 7, customer_name: "Minh Phát",
  lines: [], deposits: [], consent_attachments: [], confirm_blockers: [], can_confirm: true, deposit_received: 0, production_note: "", is_rush: false,
  grand_total: 0, total: 0, ordered_at: null, delivery_committed_date: null,
} as never;

const onClose = vi.fn();
const onXuong = vi.fn();
const mo = () => render(
  <OrderDrawer order={don} canUpdate canRecordDeposit onClose={onClose} onSaved={() => {}} xuong={onXuong} />,
);

beforeEach(() => { onClose.mockReset(); onXuong.mockReset(); });

describe("Ngăn đơn bán", () => {
  it("có nút bản ghi sau, mở rộng, đóng; Esc đóng ngăn", async () => {
    mo();
    await userEvent.click(screen.getByRole("button", { name: "Bản ghi sau" }));
    expect(onXuong).toHaveBeenCalled();
    screen.getByRole("button", { name: "Mở rộng" });
    screen.getByRole("button", { name: "Đóng" });
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("hộp Sửa chưa gõ gì thì Esc đóng hộp, ngăn còn nguyên", async () => {
    mo();
    await userEvent.click(screen.getByRole("button", { name: "Sửa" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("heading", { name: "Sửa đơn DH-1" })).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("đang gõ trong hộp Sửa mà bấm Esc thì hỏi trước khi bỏ", async () => {
    mo();
    await userEvent.click(screen.getByRole("button", { name: "Sửa" }));
    await userEvent.type(screen.getByPlaceholderText(/Dặn tổ in/), "canh màu");
    await userEvent.keyboard("{Escape}");
    expect(screen.getByText("Bỏ nội dung đang nhập?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Bỏ" }));
    expect(screen.queryByRole("heading", { name: "Sửa đơn DH-1" })).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe("Ngăn đơn thương mại ghi người nhận", () => {
  const tm = (them: object) => ({ ...(don as object), order_no: "TM009", source_type: "thuong_mai", ...them }) as never;
  const ve = (d: never) => render(
    <OrderDrawer order={d} canUpdate canRecordDeposit onClose={() => {}} onSaved={() => {}} xuong={() => {}} />,
  );
  const nguoi = { delivery_contact_name: "Chị Ngọc", delivery_contact_phone: "0908 123 456", delivery_address: "5 Nguyễn Huệ" };

  it.each(["draft", "ordered"])("đơn %s hiện người nhận, điện thoại, địa chỉ giao mỗi thứ một dòng", (status) => {
    ve(tm({ status, ...nguoi }));
    expect(screen.getByText("Người nhận").nextSibling?.textContent).toBe("Chị Ngọc");
    expect(screen.getByText("Điện thoại").nextSibling?.textContent).toBe("0908 123 456");
    expect(screen.getByText("Địa chỉ giao").nextSibling?.textContent).toBe("5 Nguyễn Huệ");
  });

  it("đơn chưa ghi ai thì không có dòng nào", () => {
    ve(tm({ status: "ordered" }));
    expect(screen.queryByText("Người nhận")).not.toBeInTheDocument();
    expect(screen.queryByText("Địa chỉ giao")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Giao tới" })).not.toBeInTheDocument();
  });
});
