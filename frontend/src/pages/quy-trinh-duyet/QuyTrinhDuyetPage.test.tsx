// Bấm lại mục "Quy trình duyệt" ở thanh bên khi đang ở trong một luồng: về danh sách luồng.
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { chanRoiTrang, useChanRoiTrang } from "../../lib/chanRoiTrang";
import { QuyTrinhDuyetPage } from "./QuyTrinhDuyetPage";

vi.mock("../../auth/permissions", () => ({ useCan: () => () => true }));
vi.mock("./BangLuong", () => ({
  BangLuong: ({ onMo }: { onMo: (loai: string) => void }) => (
    <button type="button" onClick={() => onMo("bao_gia")}>Mở luồng Báo giá</button>
  ),
}));
vi.mock("./luong/TrangLuong", () => ({
  // Giữ đúng móc chặn rời trang như trang luồng thật: đang sửa dở thì hỏi.
  TrangLuong: ({ loai }: { loai: string }) => {
    const [dangSua, setDangSua] = useState(false);
    const hoi = useChanRoiTrang(dangSua, () => {}, () => setDangSua(false));
    return (
      <div>
        <p>Trang luồng {loai}</p>
        <button type="button" onClick={() => setDangSua(true)}>Sửa</button>
        {hoi.dangHoi && (
          <>
            <button type="button" onClick={hoi.roi}>Bỏ thay đổi</button>
            <button type="button" onClick={hoi.oLai}>Ở lại</button>
          </>
        )}
      </div>
    );
  },
}));

/** Thanh bên bấm lại đúng mục đang mở: làm y như `navigate` của AppShell. */
function Vo() {
  const [seq, setSeq] = useState(1);
  const bamLai = () => {
    const di = () => setSeq((n) => n + 1);
    if (!chanRoiTrang(di)) di();
  };
  return (
    <>
      <button type="button" onClick={bamLai}>Thanh bên</button>
      <QuyTrinhDuyetPage navSeq={seq} />
    </>
  );
}

const bam = (ten: string) => fireEvent.click(screen.getByRole("button", { name: ten }));

describe("Quy trình duyệt: bấm lại mục đang mở", () => {
  beforeEach(() => window.history.replaceState(null, "", "/"));

  it("đang ở trong một luồng thì về danh sách", async () => {
    render(<Vo />);
    bam("Mở luồng Báo giá");
    bam("Thanh bên");
    expect(await screen.findByRole("heading", { name: "Quy trình duyệt" })).toBeTruthy();
    expect(screen.queryByText("Trang luồng bao_gia")).toBeNull();
  });

  it("đang sửa dở thì hỏi; ở lại giữ nguyên trang, bỏ thay đổi mới về danh sách", async () => {
    render(<Vo />);
    bam("Mở luồng Báo giá");
    bam("Sửa");
    bam("Thanh bên");
    bam("Ở lại");
    expect(screen.getByText("Trang luồng bao_gia")).toBeTruthy();
    bam("Thanh bên");
    bam("Bỏ thay đổi");
    expect(await screen.findByRole("heading", { name: "Quy trình duyệt" })).toBeTruthy();
  });

  it("mở lần đầu bằng địa chỉ có sẵn loai thì giữ nguyên trang luồng", () => {
    window.history.replaceState(null, "", "/?man=quy-trinh-duyet&loai=bao_gia");
    render(<Vo />);
    expect(screen.getByText("Trang luồng bao_gia")).toBeTruthy();
  });

  it.each(["luot-chay", "phan-viec"])("tab %s đang ẩn: không có trên dải tab, địa chỉ cũ về Luồng duyệt", (tab) => {
    window.history.replaceState(null, "", `/?man=quy-trinh-duyet&tab=${tab}`);
    render(<Vo />);
    expect(screen.queryByText("Lượt chạy")).toBeNull();
    expect(screen.queryByText("Phân việc")).toBeNull();
    expect(screen.getByText("Ủy quyền")).toBeTruthy();
    expect(screen.getByText("Mở luồng Báo giá")).toBeTruthy();
  });
});
