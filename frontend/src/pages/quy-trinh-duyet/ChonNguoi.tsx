// Ô chọn một người, gõ tên để tìm ở máy chủ. Giữ lại người đã chọn dù danh sách tìm đổi.
import { useState } from "react";

import { duyetApi, type NguoiChon } from "../../api/duyet";
import { Select } from "../../components/Select";
import { useTai } from "./chung";

export function ChonNguoi({ token, value, onChange, nhan, goiY = "Chọn người", bo, truoc }: {
  token: string;
  value: NguoiChon | null;
  onChange: (n: NguoiChon) => void;
  nhan: string;
  goiY?: string;
  /** Người không được chọn ở ô này. */
  bo?: string;
  /** Người được gợi ý, đứng đầu danh sách khi chưa gõ tìm. */
  truoc?: readonly { id: string; name: string | null }[];
}) {
  const [tim, setTim] = useState("");
  const ds = useTai<NguoiChon[]>(`nguoi:${tim}`, () => duyetApi.users(token, tim));
  const tra = ds.data ?? [];
  const dau: NguoiChon[] = tim ? [] : (truoc ?? []).map((p) => tra.find((n) => n.id === p.id) ?? { id: p.id, name: p.name ?? "Người đã nghỉ" });
  const danh = [...dau, ...tra.filter((n) => !dau.some((d) => d.id === n.id))].filter((n) => n.id !== bo);
  const co = value && !danh.some((n) => n.id === value.id) ? [value, ...danh] : danh;
  return (
    <Select portal searchable onSearch={setTim} ariaLabel={nhan} placeholder={goiY} value={value?.id ?? ""}
      options={co.map((n) => ({ value: n.id, label: n.name, sub: n.unit ?? undefined }))}
      onChange={(id) => {
        const n = co.find((x) => x.id === id);
        if (n) onChange(n);
      }} />
  );
}
