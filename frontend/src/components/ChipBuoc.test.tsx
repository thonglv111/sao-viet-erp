import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChipKhuon, ChipLoaiBuoc, chipKhuonTuDs } from "./ChipBuoc";

describe("ChipLoaiBuoc", () => {
  it("thuê ngoài → chỉ nói LOẠI bước, KHÔNG đòi nơi làm", () => {
    // Nơi làm giờ là MÁY của nhà thầu, cột "Thực hiện" đã bày. Ô nhập nhà cung cấp đã gỡ khỏi
    // màn kế hoạch nên nếu chip còn kêu "chưa chọn nơi làm" thì mọi bước thuê ngoài đỏ vĩnh viễn.
    const { container } = render(<ChipLoaiBuoc loai_buoc="thue_ngoai" />);
    expect(screen.getByText("Thuê ngoài")).toBeTruthy();
    expect(container.querySelector(".chip-buoc--canhbao")).toBeNull();
  });

  it("dữ liệu CŨ còn tên nhà gia công → vẫn bày ra", () => {
    render(<ChipLoaiBuoc loai_buoc="thue_ngoai" nha_cung_cap="Cơ sở Minh Phát" />);
    expect(screen.getByText("Thuê ngoài Cơ sở Minh Phát")).toBeTruthy();
  });

  it("máy và tổ vẫn có nhãn riêng", () => {
    render(<ChipLoaiBuoc loai_buoc="may" />);
    expect(screen.getByText("Máy")).toBeTruthy();
  });

  it("không biết loại → không vẽ gì", () => {
    const { container } = render(<ChipLoaiBuoc />);
    expect(container.firstChild).toBeNull();
  });
});

describe("ChipKhuon", () => {
  it("bước cần dụng cụ mà chưa chốt dao → chip đỏ", () => {
    const { container } = render(<ChipKhuon can_khuon />);
    expect(screen.getByText("chưa chốt khuôn")).toBeTruthy();
    expect(container.querySelector(".chip-khuon--thieu")).toBeTruthy();
  });

  it("đã chốt dao → chỉ bày mã", () => {
    render(<ChipKhuon can_khuon khuon={{ ma: "KB-0123" }} />);
    expect(screen.getByText("KB-0123")).toBeTruthy();
  });

  it("bước nhiều khuôn → mã khuôn đầu kèm +N", () => {
    render(<ChipKhuon can_khuon khuon={chipKhuonTuDs([{ ma: "KB-1" }, { ma: "KB-2" }, { ma: "KB-3" }])} />);
    expect(screen.getByText("KB-1 +2")).toBeTruthy();
  });

  it("bước một khuôn → không có +N", () => {
    render(<ChipKhuon can_khuon khuon={chipKhuonTuDs([{ ma: "KB-1" }])} />);
    expect(screen.getByText("KB-1")).toBeTruthy();
  });

  it("tổ đã tích nhận → nói 'đã nhận'", () => {
    render(<ChipKhuon can_khuon khuon={{ ma: "KB-0123", da_nhan: true }} />);
    expect(screen.getByText("KB-0123 đã nhận")).toBeTruthy();
  });

  it("bước không cần dụng cụ → không vẽ gì", () => {
    const { container } = render(<ChipKhuon />);
    expect(container.firstChild).toBeNull();
  });
});
