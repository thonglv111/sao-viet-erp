// Khối khuôn của MỘT bước ở mục Phí khuôn: tick "Có sẵn" (chọn khuôn của khách), "Làm mới" (bảng gõ
// loại, kích thước, tiền từng khuôn), bật được cả hai.
import type { KhuonCuaKhach } from "../api/client";
import { OSoLe } from "../components/OSoLe";
import { Select } from "../components/Select";
import { MA_LOAI_KHUON, chuKichThuoc, nhanLoaiKhuon } from "../lib/loaiKhuon";
import {
  chonKhuon, suaDong, themDong, tickCoSan, tickLamMoi, xoaDong, type BuocKhuon,
} from "./ptgKhuon";

export function PtgKhoiKhuon({
  tenBuoc, chuLoai, loais: loaisTho, buoc, coKhach, khuonKhach, onSua,
}: {
  tenBuoc: string;
  /** "khuôn ép kim" khi bước một loại, "khuôn" khi nhiều loại. */
  chuLoai: string;
  loais: string[];
  buoc: BuocKhuon;
  coKhach: boolean;
  /** null = đang tải. */
  khuonKhach: KhuonCuaKhach[] | null;
  onSua: (moi: BuocKhuon) => void;
}) {
  // Theo thứ tự chuẩn bốn loại, không theo thứ tự tick lúc khai công đoạn: loại mặc định của dòng
  // mới là loại đứng đầu, không phải loại người khai tick trước.
  const loais = [...loaisTho].sort((a, b) => {
    const ia = MA_LOAI_KHUON.indexOf(a);
    const ib = MA_LOAI_KHUON.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
  });
  const motLoai = loais.length <= 1;
  const loaiMacDinh = loais[0] ?? null;
  const coSan = (khuonKhach ?? []).filter((k) => loais.includes(k.loai));
  const daChon = new Set(
    buoc.khuons.filter((k) => k.nguon === "co_san").map((k) => k.khuon_be_id),
  );
  // Khuôn đã tick từ trước mà nay không còn trong danh sách (ngừng dùng) vẫn phải bỏ tick được.
  const laMat = khuonKhach
    ? buoc.khuons.filter((k) => k.nguon === "co_san" && !coSan.some((x) => x.id === k.khuon_be_id))
    : [];
  const dongMoi = buoc.khuons.filter((k) => k.nguon === "lam_moi");

  return (
    <div className="tg-khuon__buoc">
      <div className="tg-khuon__row">
        <span className="tg-khuon__ten">
          <span className="tg-khuon__ten-chu" title={tenBuoc}>{tenBuoc}</span>
          <em>{chuLoai}</em>
        </span>
        <div className="tg-khuon__nguon" role="group" aria-label={`Nguồn khuôn của bước ${tenBuoc}`}>
          <label>
            <input
              type="checkbox"
              checked={buoc.tick_co_san}
              onChange={(e) => onSua(tickCoSan(buoc, e.target.checked))}
            />
            Có sẵn
          </label>
          <label>
            <input
              type="checkbox"
              checked={buoc.tick_lam_moi}
              onChange={(e) => onSua(tickLamMoi(buoc, e.target.checked, loaiMacDinh))}
            />
            Làm mới
          </label>
        </div>
      </div>

      {buoc.tick_co_san && (
        <div className="tg-khuon__cosan">
          {!coKhach ? (
            <p className="tg-khuon__hint">Chọn khách để xem khuôn.</p>
          ) : khuonKhach === null ? (
            <p className="tg-khuon__hint">Đang tải khuôn của khách…</p>
          ) : coSan.length === 0 && laMat.length === 0 ? (
            <p className="tg-khuon__hint">Khách chưa khai khuôn nào.</p>
          ) : (
            <>
              {coSan.map((k) => (
                <label key={k.id} className="tg-khuon__chon">
                  <input
                    type="checkbox"
                    checked={daChon.has(k.id)}
                    onChange={(e) => onSua(chonKhuon(buoc, k, e.target.checked))}
                  />
                  <span className="tg-khuon__ma">{k.ma}</span>
                  <span className="tg-khuon__chonten">
                    {k.ten}
                    {!motLoai && <em>{nhanLoaiKhuon(k.loai)}</em>}
                  </span>
                  <span className="tg-khuon__co">{chuKichThuoc(k.dai_cm, k.rong_cm)}</span>
                </label>
              ))}
              {laMat.map((k) => (
                <label key={k.uid} className="tg-khuon__chon">
                  <input type="checkbox" checked onChange={() => onSua(xoaDong(buoc, k.uid))} />
                  <span className="tg-khuon__chonten">Khuôn đã chọn trước, nay không còn dùng</span>
                </label>
              ))}
            </>
          )}
        </div>
      )}

      {buoc.tick_lam_moi && (
        <div className={`tg-khuon__moi${motLoai ? " tg-khuon__moi--mot" : ""}`}>
          {dongMoi.length > 0 && (
            <div className="tg-khuon__dong tg-khuon__dong--dau" aria-hidden="true">
              {!motLoai && <span className="tg-khuon__cot-chu">Loại</span>}
              <span>Dài (cm)</span>
              <span>Rộng (cm)</span>
              <span>Chi phí (đ)</span>
              <span />
            </div>
          )}
          {dongMoi.map((k, i) => {
            const goi = `khuôn mới ${i + 1} của bước ${tenBuoc}`;
            return (
              <div key={k.uid} className="tg-khuon__dong">
                {!motLoai && (
                  <Select
                    className="tg-khuon__loai"
                    listClassName="tg-pop"
                    portal
                    ariaLabel={`Loại ${goi}`}
                    placeholder="Chọn loại"
                    options={loais.map((l) => ({ value: l, label: nhanLoaiKhuon(l) }))}
                    value={k.loai ?? null}
                    onChange={(v) => onSua(suaDong(buoc, k.uid, { loai: v == null ? null : String(v) }))}
                  />
                )}
                <OSoLe
                  className="tg-khuon__num"
                  aria-label={`Dài ${goi}`}
                  toiDaLe={2}
                  value={k.dai_cm}
                  onChange={(v) => onSua(suaDong(buoc, k.uid, { dai_cm: v }))}
                />
                <OSoLe
                  className="tg-khuon__num"
                  aria-label={`Rộng ${goi}`}
                  toiDaLe={2}
                  value={k.rong_cm}
                  onChange={(v) => onSua(suaDong(buoc, k.uid, { rong_cm: v }))}
                />
                <OSoLe
                  className="tg-khuon__num"
                  aria-label={`Chi phí ${goi}`}
                  placeholder="Nhập số tiền"
                  toiDaLe={0}
                  value={k.chi_phi}
                  onChange={(v) => onSua(suaDong(buoc, k.uid, { chi_phi: v }))}
                />
                <button
                  type="button"
                  className="tg-khuon__xoa"
                  aria-label={`Xoá ${goi}`}
                  onClick={() => onSua(xoaDong(buoc, k.uid))}
                >
                  ×
                </button>
              </div>
            );
          })}
          <button type="button" className="tg-khuon__them" onClick={() => onSua(themDong(buoc, loaiMacDinh))}>
            + Thêm khuôn
          </button>
        </div>
      )}
    </div>
  );
}
