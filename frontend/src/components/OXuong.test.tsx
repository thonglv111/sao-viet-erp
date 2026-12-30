import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { OXuong } from "./LuoiDs";

const o = (el: JSX.Element) => render(<table><tbody><tr>{el}</tr></tbody></table>).container.querySelector("td")!;

describe("Ô mang tên của lưới danh sách", () => {
  it("tên nằm trong khối kẹp hai dòng, chip đứng ngay sau tên và không bị kẹp theo", () => {
    const td = o(<OXuong title="Hộp bánh trung thu" kem={<span className="lds-tag">+4</span>}>Hộp bánh trung thu</OXuong>);
    const kep = td.querySelector(".lds-2d")!;
    expect(kep.textContent).toBe("Hộp bánh trung thu");
    expect(kep.nextElementSibling?.textContent).toBe("+4");
    expect(td.getAttribute("title")).toBe("Hộp bánh trung thu");
  });

  it("giữ lớp riêng của ô và lớp xuống dòng", () => {
    const td = o(<OXuong className="dhb-po">PO-1</OXuong>);
    expect(td.className).toBe("lds-xuong dhb-po");
  });
});
