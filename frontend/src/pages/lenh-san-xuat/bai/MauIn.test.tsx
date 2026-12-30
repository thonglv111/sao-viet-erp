// @vitest-environment jsdom
// Cột "Màu và cách in" của bảng Quy cách (trang bài ghép và trang lệnh).
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MauIn } from "./MauIn";

afterEach(cleanup);

const CMYK = ["C", "M", "Y", "K"];
const hang = (c: HTMLElement) => c.querySelectorAll(".bi-muc").length;
const chu = (c: HTMLElement) => c.querySelector("small")?.textContent;

describe("màu và cách in", () => {
  it("hai mặt giống nhau thì một hàng chấm, không chữ A B", () => {
    const { container } = render(<MauIn a={CMYK} b={["K", "Y", "M", "C"]} cachIn="tu_tro" />);
    expect([hang(container), container.querySelector("em"), chu(container)]).toEqual([1, null, "2 mặt tự trở"]);
  });

  it("chữ dưới đi theo cách in đang có", () => {
    const ve = (b: string[], cachIn: string) => {
      const { container } = render(<MauIn a={CMYK} b={b} cachIn={cachIn} />);
      const ra = chu(container);
      cleanup();
      return ra;
    };
    expect([ve([], "mot_mat"), ve([], "tu_tro"), ve(CMYK, "tro_nhip"), ve(CMYK, "hai_mat")])
      .toEqual(["1 mặt", "2 mặt tự trở", "2 mặt trở nhíp", "2 mặt (AB)"]);
  });

  it("hai mặt khác màu thì hàng A và hàng B", () => {
    const { container } = render(<MauIn a={CMYK} b={["K"]} cachIn="hai_mat" />);
    expect([...container.querySelectorAll("em")].map((e) => e.textContent)).toEqual(["A", "B"]);
    expect([hang(container), chu(container)]).toEqual([2, "2 mặt (AB)"]);
  });

  it("màu pha nằm cùng hàng sau bốn màu, có chú thích ghi đủ tên", () => {
    const { container } = render(<MauIn a={["PANTONE REFLEX BLUE C", ...CMYK]} b={[]} cachIn="mot_mat" />);
    const muc = container.querySelector(".bi-muc")!;
    expect(muc.children[0].className).toBe("bi-muc__cum");
    expect(muc.children[0].textContent).toBe("CMYK");
    expect(muc.children[1].getAttribute("title")).toBe("PANTONE REFLEX BLUE C");
    // Trên chip bỏ chữ PANTONE để còn chỗ cho phần phân biệt màu.
    expect(muc.children[1].textContent).toBe("REFLEX BLUE C");
    expect(hang(container)).toBe(1);
  });
});
