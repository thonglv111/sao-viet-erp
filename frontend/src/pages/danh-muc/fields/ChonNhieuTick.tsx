/** Chọn NHIỀU từ một danh sách ngắn, cố định: mỗi mục một chip tick, cùng kiểu chip với ô chọn tổ
 *  (ô `tick-nhieu` của form danh mục).
 *  Giá trị đã gỡ nhưng bản ghi còn mang thì vẫn hiện để bỏ tick được. */
export function ChonNhieuTick({ value, options, nhanCu, khoa, onChange }: {
  value: string[];
  options: { value: string; label: string }[];
  nhanCu?: Record<string, string>;
  khoa?: boolean;
  onChange: (v: string[]) => void;
}) {
  const cu = value
    .filter((v) => !options.some((o) => o.value === v))
    .map((v) => ({ value: v, label: `${nhanCu?.[v] ?? v} (đã gỡ)` }));
  return (
    <div className="rc-nhom-may rc-nhom-may--nhe">
      {[...options, ...cu].map((o) => {
        const on = value.includes(o.value);
        return (
          <label key={o.value} className={`seg${on ? " is-active" : ""}`}>
            <input
              type="checkbox"
              checked={on}
              disabled={khoa}
              onChange={(e) =>
                onChange(e.target.checked ? [...value, o.value] : value.filter((v) => v !== o.value))
              }
            />
            {o.label}
          </label>
        );
      })}
    </div>
  );
}
