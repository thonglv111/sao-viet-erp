/** Phần của từng nhánh từ `tot` đơn vị ra của bước chung — CÙNG luật với `chia_theo_nhanh` ở máy chủ
 * (`san_xuat/san_luong.py`), khoá bằng bộ số `chiaTheoNhanh.mau.json`. `heSo` xếp theo thứ tự cạnh toả.
 * Hệ số ≥ 1 nhân thẳng; < 1 là tỷ lệ chia: phần dư lớn nhất, bằng nhau thì nhánh đứng trước được. */
export function chiaTheoNhanh(tot: number, heSo: number[]): number[] {
  const tron = (x: number) => Math.round(x * 1000) / 1000;
  const ra = heSo.map((h) => tron(tot * h));
  const w = heSo.map((h, i) => ({ h, i })).filter((x) => x.h < 1);
  if (!w.length) return ra;
  const buoc = Math.abs(tot - Math.round(tot)) < 1e-6 ? 1 : 0.001;
  const don = tot / buoc;
  const tongW = w.reduce((t, x) => t + x.h, 0);
  const duMat = tongW > 1 - 1e-4;
  const tho = w.map((x) => (don * x.h) / (duMat ? tongW : 1));
  const nguyen = tho.map((v) => Math.floor(v + 1e-6));
  const du = (i: number) => Math.round((tho[i] - nguyen[i]) * 1e6);
  const phai = duMat ? Math.round(don) : Math.floor(don * tongW + 1e-6);
  w.map((_, k) => k)
    .sort((a, b) => du(b) - du(a) || a - b)
    .slice(0, Math.max(0, phai - nguyen.reduce((t, v) => t + v, 0)))
    .forEach((k) => { nguyen[k] += 1; });
  w.forEach((x, k) => { ra[x.i] = tron(nguyen[k] * buoc); });
  return ra;
}
