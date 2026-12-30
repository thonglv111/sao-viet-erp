import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { HopTraLai } from "./HopTraLai";

const mo = (guiLaiDuoc?: boolean) =>
  render(<HopTraLai mo tenLoai="Đơn mua hàng" returnTo="end" nguoiGui="Lan" dangGui={false}
    guiLaiDuoc={guiLaiDuoc} onDong={() => {}} onGui={() => {}} />);

describe("câu ở hộp Từ chối", () => {
  it("loại gửi lại được thì nói người gửi sửa rồi gửi lại", () => {
    mo(true);
    expect(screen.getByText("Đơn bị từ chối, người gửi sửa rồi gửi duyệt lại được.")).toBeTruthy();
    expect(screen.queryByText("Đơn bị từ chối và kết thúc tại đây.")).toBeNull();
  });

  it("đơn nhân sự thì từ chối là hết", () => {
    mo(false);
    expect(screen.getByText("Đơn bị từ chối và kết thúc tại đây.")).toBeTruthy();
  });
});
