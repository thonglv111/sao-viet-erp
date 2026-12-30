// Nút Thêm người: hộp nổi có ô tìm (bỏ dấu theo tên, mã, tổ) và danh sách người chưa nằm trong lưới.
import { useCallback, useState, type KeyboardEvent } from "react";
import type { NguoiGhiXuong } from "../../api/sanXuatXuong";
import { Icon } from "../../components/Icons";
import { OTim } from "../../components/LuoiDs";
import { PopoverO } from "../../components/PopoverO";
import { khopGanDung } from "../../utils/timGanDung";
import { trungTen } from "./tinhTungNguoi";

export function ThemNguoi({ ungVien, dangBay, onChon, disabled }: {
  /** Người chưa nằm trong lưới. */
  ungVien: NguoiGhiXuong[];
  /** Người đang nằm trong lưới: tên trùng với họ thì hộp cũng phải kèm mã. */
  dangBay: NguoiGhiXuong[];
  onChon: (nguoi: NguoiGhiXuong) => void;
  disabled?: boolean;
}) {
  const [neo, setNeo] = useState<HTMLButtonElement | null>(null);
  const [tim, setTim] = useState("");
  const [vi, setVi] = useState(0);
  const dong = useCallback(() => setNeo(null), []);

  const trung = trungTen([...ungVien, ...dangBay]);
  const ds = ungVien.filter((n) => khopGanDung(`${n.ho_ten} ${n.ma ?? ""} ${n.to_ten ?? ""}`, tim));
  const duoc = ds.filter((n) => !n.nghi);
  const dang = duoc[Math.min(vi, duoc.length - 1)];

  const chon = (n: NguoiGhiXuong) => {
    if (n.nghi) return;
    setNeo(null);
    onChon(n);
  };
  function phim(e: KeyboardEvent) {
    if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (dang) chon(dang); return; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const moi = Math.max(0, Math.min(duoc.length - 1, vi + (e.key === "ArrowDown" ? 1 : -1)));
    setVi(moi);
    const o = e.currentTarget.querySelector(`[data-id="${duoc[moi]?.employee_id}"]`);
    o?.scrollIntoView?.({ block: "nearest" });
  }

  return (
    <>
      <button type="button" className="sxx-nhe" aria-haspopup="dialog" aria-expanded={!!neo}
        disabled={disabled} onClick={(e) => { setTim(""); setVi(0); setNeo(neo ? null : e.currentTarget); }}>
        <Icon name="plus" size={14} /><span>Thêm người</span>
      </button>
      {neo && (
        <PopoverO anchor={neo} label="Thêm người" width={300} onDong={dong}>
          {/* Phím của hộp nổi không được trôi lên form (Enter ở đây là chọn người, không phải ghi). */}
          <div className="sxx-tn__hop" onKeyDown={phim}>
            <OTim value={tim} onChange={(v) => { setTim(v); setVi(0); }} placeholder="Tìm người" ariaLabel="Tìm người" />
            {ds.length === 0 ? <p className="sxx-tn__trong">Không tìm thấy.</p> : (
              <ul className="sxx-tn__ds" role="listbox" aria-label="Người có thể thêm">
                {ds.map((n) => (
                  <li key={n.employee_id} role="option" data-id={n.employee_id}
                    aria-selected={dang?.employee_id === n.employee_id} aria-disabled={!!n.nghi}
                    onClick={() => chon(n)}>
                    <span className="sxx-tn__hoten">{n.ho_ten}</span>
                    {trung.has(n.employee_id) && n.ma && <span className="sxx-tn__phu">{n.ma}</span>}
                    <span className="sxx-tn__cuoi">{n.nghi ?? n.to_ten ?? ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </PopoverO>
      )}
    </>
  );
}
