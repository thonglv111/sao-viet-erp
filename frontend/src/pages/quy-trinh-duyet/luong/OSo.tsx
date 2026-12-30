// Ô số nhóm nghìn kiểu Việt; phần thập phân gõ bằng dấu phẩy. Để trống thì là trống (null), không thành 0.
import { useState } from "react";

import { OGoDinhDang } from "../../../components/OGoDinhDang";

const doc = (chu: string): number | null => {
  const so = Number(chu.replace(/\./gu, "").replace(",", "."));
  return chu === "" || chu === "-" || !Number.isFinite(so) ? null : so;
};

/** Định dạng phần đang gõ, giữ lại dấu phẩy và số lẻ chưa gõ xong. */
function dinhDang(tho: string): string {
  const am = tho.trimStart().startsWith("-") ? "-" : "";
  const [nguyen = "", ...le] = tho.replace(/[^\d,]/gu, "").split(",");
  const dau = nguyen ? Number(nguyen).toLocaleString("vi-VN") : le.length ? "0" : "";
  return am + dau + (le.length ? `,${le.join("").slice(0, 4)}` : "");
}

export function OSo({ value, onChange, nhan, khoa }: {
  value: number | null;
  onChange: (v: number | null) => void;
  nhan: string;
  khoa?: boolean;
}) {
  const [nhap, setNhap] = useState("");
  const chu = doc(nhap) === value ? nhap : value === null ? "" : value.toLocaleString("vi-VN", { maximumFractionDigits: 4 });
  return (
    <OGoDinhDang className="input qtl__o-so" inputMode="decimal" aria-label={nhan} disabled={khoa} value={chu}
      onChange={(e) => {
        const moi = dinhDang(e.target.value);
        setNhap(moi);
        onChange(doc(moi));
      }} />
  );
}
