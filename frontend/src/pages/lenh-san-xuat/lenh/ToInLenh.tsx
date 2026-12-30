// Cột "Tờ in": hình xếp con thu nhỏ rồi các số máy chủ đã tính. Lệnh trong bài ghép thì hiện số của bài.
// Không đủ khổ thì không vẽ hình; không có số nào thì nơi gọi bỏ cả cột (`coCotToIn`).
import type { LsxDetail } from "../../../api/client";
import { num } from "../../keHoachSxShared";
import { ImpositionDiagram } from "../../ImpositionDiagram";
import type { DonViChuoi } from "../../lsxBuoc";

const so = (v: unknown) => Number(v) || 0;

export interface SoToIn {
  vaoMay: number;
  giayKho: number;
  xa: number;
  kem: number;
  luot: number;
  soTo: number;
  soTay: number;
}

/** Số của cột. Lệnh trong bài: chỉ số của bài (kẽm, lượt riêng của lệnh không còn đúng). Trọn gói:
 *  chỉ còn giấy lấy kho, và chỉ khi xưởng cấp giấy. */
export function soToIn(d: LsxDetail, tronGoi: { xuong_cap_giay?: boolean } | null): SoToIn {
  const q = (d.quy_cach_json ?? {}) as Record<string, unknown>;
  const bai = d.bai_ghep;
  const giayKho = bai?.to_nguyen_can ?? d.so_to_nguyen;
  if (tronGoi) {
    return { vaoMay: 0, giayKho: tronGoi.xuong_cap_giay ? giayKho : 0, xa: 0, kem: 0, luot: 0, soTo: 0, soTay: 0 };
  }
  const trangMoiTay = Math.max(so(q.trang_moi_tay) || 1, 1);
  const soTay = trangMoiTay > 1 ? Math.max(Math.ceil(Math.max(so(q.so_trang), 1) / trangMoiTay), 1) : 0;
  const soTo = Math.max(so(q.so_to_per_sp) || 1, 1);
  return {
    vaoMay: bai?.tong_to ?? d.so_to_ke_hoach,
    giayKho,
    xa: bai || so(q.so_manh_xa) === 1 ? 0 : so(q.so_manh_xa),
    kem: bai ? 0 : so(q.so_kem),
    luot: bai ? 0 : so(q.so_luot),
    soTo: !soTay && soTo > 1 ? soTo : 0,
    soTay,
  };
}

export const coCotToIn = (s: SoToIn) => Object.values(s).some((v) => v > 0);

export function ToInLenh({ d, so: s, dv, giaiThich, tronGoi }: {
  d: LsxDetail;
  so: SoToIn;
  dv: DonViChuoi;
  giaiThich?: string;
  tronGoi: boolean;
}) {
  const q = (d.quy_cach_json ?? {}) as Record<string, unknown>;
  const khoDai = so(q.kho_in_dai);
  const khoRong = so(q.kho_in_rong);
  // Lệnh trong bài in chung tờ với lệnh khác: hình của riêng lệnh là hình sai.
  const veDuoc = !tronGoi && !d.bai_ghep && khoDai > 0 && khoRong > 0
    && so(q.dai_thanh_pham) > 0 && so(q.rong_thanh_pham) > 0;
  const to = (v: number, don?: string) => `${num(v)}${don ? ` ${don}` : ""}`;
  return (
    <div className="bi-the lenh-toin">
      <div className="bi-tieu">
        <h2>{tronGoi ? "Giấy lấy kho" : "Tờ in"}</h2>
        {d.bai_ghep && <span className="lenh-phu">Số của bài {d.bai_ghep.ma}</span>}
      </div>
      <div className="bi-to">
        {veDuoc && (
          <ImpositionDiagram
            khoInDai={khoDai}
            khoInRong={khoRong}
            daiTP={so(q.dai_thanh_pham)}
            rongTP={so(q.rong_thanh_pham)}
            caoTP={so(q.cao_thanh_pham)}
            chuaMm={0}
            chuaTho={{
              chua_nhip: so(q.chua_nhip),
              nhip_giay_mm: so(q.nhip_giay_mm),
              le_hong_mm: so(q.le_hong_mm),
              duoi_thang_mau_mm: so(q.duoi_thang_mau_mm),
            }}
            soCon={so(q.so_con) || d.so_con}
            trangMoiTay={so(q.trang_moi_tay) || 1}
            dvCon={dv.tp}
            dvTo={dv.to}
          />
        )}
        <dl className="bi-so">
          {s.vaoMay > 0 && <div className="bi-so__vao"><dt>Vào máy in</dt><dd>{to(s.vaoMay, dv.to)}</dd></div>}
          {s.giayKho > 0 && (
            <div>
              <dt>
                Giấy lấy kho
                {!d.bai_ghep && so(q.kho_nguyen_dai) > 0 && so(q.kho_nguyen_rong) > 0 && (
                  <small>khổ {num(so(q.kho_nguyen_rong))} × {num(so(q.kho_nguyen_dai))}</small>
                )}
              </dt>
              <dd>{to(s.giayKho, dv.toNguyen)}</dd>
            </div>
          )}
          {s.xa > 0 && <div><dt>Một tờ nguyên xả thành</dt><dd>{to(s.xa, dv.to)}</dd></div>}
          {s.kem > 0 && <div><dt>Kẽm</dt><dd>{num(s.kem)} bản</dd></div>}
          {s.luot > 0 && <div><dt>Lượt chạy máy</dt><dd>{num(s.luot)}</dd></div>}
          {s.soTo > 0 && <div><dt>Số tờ mỗi sản phẩm</dt><dd>{to(s.soTo, dv.to)}</dd></div>}
          {s.soTay > 0 && <div><dt>Số tay mỗi cuốn</dt><dd>{to(s.soTay, dv.tay || dv.to)}</dd></div>}
        </dl>
        {!tronGoi && giaiThich && <p className="lenh-phu">{giaiThich}</p>}
      </div>
    </div>
  );
}
