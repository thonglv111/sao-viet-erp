import { describe, expect, it } from "vitest";

import { chiaTheoNhanh } from "./chiaTheoNhanh";
import mau from "./chiaTheoNhanh.mau.json";

// Cùng bộ số với backend/tests/test_ghep_bai_chia_san_luong.py — sửa luật thì sửa cả hai phía.
describe("chiaTheoNhanh", () => {
  it.each(mau)("chia $tot theo $he_so", ({ tot, he_so, phan }) => {
    expect(chiaTheoNhanh(tot, he_so)).toEqual(phan);
  });
});
