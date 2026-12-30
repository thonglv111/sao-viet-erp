// Danh sách khuôn có sẵn, hiện thẳng trong hộp bật dưới nút khuôn của dòng bước: bấm một dòng là chọn.
import { useState } from "react";

import type { SelectOption } from "../components/Select";
import { khopGanDung } from "../utils/timGanDung";

/** Từ ngần này khuôn trở lên mới cần ô tìm. */
const CAN_TIM = 7;

export function DanhSachKhuon({ khuon, onChon }: {
  khuon: SelectOption<string>[];
  onChon: (id: string) => void;
}) {
  const [tim, setTim] = useState("");
  const hien = khuon.filter((k) => khopGanDung(`${k.label} ${k.sub ?? ""}`, tim));
  if (!khuon.length) return null;
  return (
    <>
      {khuon.length >= CAN_TIM && (
        <input
          className="khsx-input-std"
          value={tim}
          onChange={(e) => setTim(e.target.value)}
          placeholder="Gõ tên hoặc mã"
          aria-label="Tìm khuôn có sẵn"
        />
      )}
      <ul className="khsx-khuon-hop__ds" aria-label="Khuôn có sẵn">
        {hien.map((k) => (
          <li key={k.value}>
            <button type="button" className="popo__item" onClick={() => onChon(k.value)}>
              <span className="khsx-khuon-hop__ten">{k.label}</span>
              {k.sub && <span className="khsx-khuon-hop__phu">{k.sub}</span>}
            </button>
          </li>
        ))}
      </ul>
      {!hien.length && <span className="popo__hint">Không có khuôn nào khớp.</span>}
    </>
  );
}
