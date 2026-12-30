// Hộp MANG ĐI (spec 2026-12-24): mỗi việc một khối gồm hàng tổ trước giao sang (số có sẵn, không gõ),
// vật tư và giấy kho xuất (điền sẵn phần còn thiếu, sửa được). Việc đứng đầu lệnh không có tổ trước thì
// gõ số mang đi. Lưu xong kho nhận ngay đề nghị xuất.
import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { tgcApi, type TgcKetQua, type TgcMangDiMoi, type TgcMangDiViec, type TgcMangDiViecIn } from "../../api/thueGiaCong";
import { useAuth } from "../../auth/useAuth";
import { nhanKho } from "../../lib/khoGiay";
import { nhanChang, nhanDonVi } from "../lsxBuoc";
import { DauViec, Hop, OSo } from "./Hop";
import { docSoVi, oSo, so } from "./tgc";

type KhoGiay = NonNullable<TgcMangDiViec["giay"]>["kho"][number];
export type DongMangDi = {
  slGo: string;
  vatTu: Record<number, string>;
  kho: { kho_rong: number; kho_dai: number } | null;
  slGiay: string;
};

export function dongMangDiMacDinh(d: TgcMangDiViec): DongMangDi {
  const kho = d.giay?.kho.find((k) => k.dung_de_xuat) ?? d.giay?.kho[0] ?? null;
  const cungDv = d.ban_thanh_pham?.don_vi === d.don_vi;
  return {
    slGo: d.ban_thanh_pham?.go_tay && cungDv ? oSo(d.sl_dat - d.da_giao) : "",
    vatTu: Object.fromEntries(d.vat_tu.map((v) => [v.lsx_cong_doan_vat_tu_id, oSo(v.goi_y)])),
    kho: kho ? { kho_rong: kho.kho_rong, kho_dai: kho.kho_dai } : null,
    slGiay: oSo(d.giay?.de_xuat?.so_to),
  };
}

/** Phần gửi lên máy chủ của một việc; null = chưa có gì để mang đi. */
export function guiMangDi(d: TgcMangDiViec, f: DongMangDi): TgcMangDiViecIn | null {
  const btp = d.ban_thanh_pham;
  const slGo = docSoVi(f.slGo) ?? 0;
  const coBtp = !!btp && (btp.ban_giao.length > 0 || (btp.go_tay && slGo > 0));
  const slGiay = docSoVi(f.slGiay) ?? 0;
  const vatTu = d.vat_tu
    .map((v) => ({ lsx_cong_doan_vat_tu_id: v.lsx_cong_doan_vat_tu_id, so_luong: docSoVi(f.vatTu[v.lsx_cong_doan_vat_tu_id] ?? "") ?? 0 }))
    .filter((v) => v.so_luong > 0);
  const giay = d.giay?.giay_id && f.kho && slGiay > 0 ? { ...f.kho, so_luong: slGiay } : null;
  if (!coBtp && vatTu.length === 0 && !giay) return null;
  return {
    viec_id: d.viec_id, phien_ban: d.phien_ban, giao_ban_thanh_pham: coBtp,
    sl_go: btp?.go_tay && coBtp ? slGo : null, vat_tu: vatTu, giay,
  };
}

/** Giấy xưởng cấp cho việc trọn gói: chọn khổ rồi gõ số xin xuất. Không được xem tồn thì ô chỉ còn khổ. */
function GiayXuongCap({ d, f, xemTon, onSua }: {
  d: TgcMangDiViec; f: DongMangDi; xemTon: boolean; onSua: (p: Partial<DongMangDi>) => void;
}) {
  const g = d.giay;
  if (!g) return null;
  if (g.ly_do) return <p className="tgc-f__canh">{g.ly_do}</p>;
  const laChon = (k: KhoGiay) => f.kho?.kho_rong === k.kho_rong && f.kho?.kho_dai === k.kho_dai;
  const dang = g.kho.find(laChon) ?? null;
  const dv = f.kho?.kho_dai === 0 ? "kg" : "tờ";
  const sl = docSoVi(f.slGiay) ?? 0;
  const theoLenh = dang?.dung_de_xuat ? g.de_xuat?.so_to ?? null : null;
  const thieu = xemTon && dang?.ton != null && sl > dang.ton ? sl - dang.ton : 0;
  // Đổi sang khổ khác đơn vị (tờ sang kg) thì số cũ vô nghĩa: xoá; quay về khổ theo lệnh thì điền lại.
  const chonKho = (k: KhoGiay) => {
    if (laChon(k)) return;
    const doiDv = (k.kho_dai === 0) !== (f.kho?.kho_dai === 0);
    onSua({
      kho: { kho_rong: k.kho_rong, kho_dai: k.kho_dai },
      ...(k.dung_de_xuat ? { slGiay: oSo(g.de_xuat?.so_to) } : doiDv ? { slGiay: "" } : {}),
    });
  };
  return (
    <>
      {g.kho.length > 1 && (
        <div className="tgc-f__o">
          <span className="tgc-f__nhan">Khổ giấy</span>
          <div className="tgc-kho-giay" role="radiogroup" aria-label="Chọn khổ giấy xuất">
            {g.kho.map((k) => (
              <label key={`${k.kho_rong}x${k.kho_dai}`} className={`tgc-kho-giay__o${laChon(k) ? " is-chon" : ""}`}>
                <input type="radio" name={`kho-${d.viec_id}`} checked={laChon(k)} onChange={() => chonKho(k)} />
                <span>{nhanKho(k.kho_rong, k.kho_dai)}</span>
                {k.dung_de_xuat && <span className="tgc-the">Theo lệnh</span>}
              </label>
            ))}
          </div>
        </div>
      )}
      <table className="tgc-bang tgc-bang--hop">
        <tbody>
          <tr>
            <td>
              Giấy {g.giay_ten ?? g.giay_ma}
              {dang && g.kho.length === 1 && <span className="tgc-u">Khổ {nhanKho(dang.kho_rong, dang.kho_dai)}</span>}
              <span className="tgc-u">
                {xemTon && dang ? `Kho còn ${so(dang.ton ?? 0)} ${nhanDonVi(dang.don_vi)}` : "Kho xuất"}
              </span>
            </td>
            <td className="n">
              <OSo value={f.slGiay} hau={dv} nhan={`Số giấy kho xuất cho ${d.ten_viec}`} onChange={(x) => onSua({ slGiay: x })} />
              {thieu > 0
                ? <span className="tgc-u tgc-canh">Kho thiếu {so(thieu)} {dv}</span>
                : theoLenh != null && sl !== theoLenh && <span className="tgc-u">Theo lệnh cần {so(theoLenh)} {dv}</span>}
            </td>
          </tr>
        </tbody>
      </table>
    </>
  );
}

export function MangDiHop({ viecIds, onDong, onXong }: {
  viecIds: number[];
  onDong: () => void;
  onXong: (kq: TgcKetQua) => void;
}) {
  const { token } = useAuth();
  const [moi, setMoi] = useState<TgcMangDiMoi | null>(null);
  const [form, setForm] = useState<Record<number, DongMangDi>>({});
  const [loiNap, setLoiNap] = useState<string | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangLuu, setDangLuu] = useState(false);

  useEffect(() => {
    if (!token) return;
    let song = true;
    tgcApi.moiMangDi(token, viecIds)
      .then((m) => {
        if (!song) return;
        setForm(Object.fromEntries(m.viec.map((d) => [d.viec_id, dongMangDiMacDinh(d)])));
        setMoi(m);
      })
      .catch((e) => { if (song) setLoiNap(e instanceof ApiError ? e.message : String(e)); });
    return () => { song = false; };
    // Danh sách việc cố định từ lúc mở hộp.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const sua = (id: number, p: Partial<DongMangDi>) => { setLoi(null); setForm((f) => ({ ...f, [id]: { ...f[id], ...p } })); };

  async function luu() {
    if (!token || !moi) return;
    const gui = moi.viec.map((d) => ({ d, b: guiMangDi(d, form[d.viec_id]) }));
    const trong = gui.find((x) => !x.b);
    if (trong) { setLoi(`${trong.d.ten_viec} chưa có gì để mang đi.`); return; }
    setDangLuu(true);
    setLoi(null);
    try {
      onXong(await tgcApi.mangDi(token, gui.map((x) => x.b!)));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : String(e));
      setDangLuu(false);
    }
  }

  const coKho = !!moi && moi.viec.some((d) => d.vat_tu.length > 0 || (d.giay && !d.giay.ly_do));
  return (
    <Hop ten={moi ? `Mang đi cho ${moi.nha_ten}` : "Mang đi"} nut="Đã mang đi" loi={loi} khoa={!moi} dangLuu={dangLuu}
      onDong={onDong} onLuu={luu}>
      {loiNap ? <p className="lds-do" role="alert">{loiNap}</p> : !moi ? <p className="tgc-trong">Đang tải…</p> : (
        <>
          {moi.viec.map((d) => {
            const f = form[d.viec_id];
            const btp = d.ban_thanh_pham;
            return (
              <section key={d.viec_id} className="tgc-khoi-viec" aria-label={`Mang đi ${d.ten_viec}`}>
                <DauViec ten={d.ten_viec} lenh={d.lenh} />
                {(btp || d.vat_tu.length > 0) && (
                  <table className="tgc-bang tgc-bang--hop">
                    <tbody>
                      {btp?.ban_giao.map((b) => (
                        <tr key={b.ban_giao_id}>
                          <td>{b.nguon_ten ? `Hàng bước ${b.nguon_ten} giao sang` : "Hàng tổ trước giao sang"}</td>
                          <td className="n">{so(b.so_luong)} {nhanChang(b.don_vi)}</td>
                        </tr>
                      ))}
                      {btp?.go_tay && (
                        <tr>
                          <td>Hàng mang đi</td>
                          <td className="n">
                            <OSo value={f.slGo} hau={nhanChang(btp.don_vi)} nhan={`Số mang đi ${d.ten_viec}`}
                              onChange={(x) => sua(d.viec_id, { slGo: x })} />
                          </td>
                        </tr>
                      )}
                      {btp?.cho_buoc_truoc && <tr><td colSpan={2} className="tgc-mu">Tổ trước chưa giao thêm hàng sang.</td></tr>}
                      {d.vat_tu.map((v) => {
                        const id = v.lsx_cong_doan_vat_tu_id;
                        const dv = nhanDonVi(v.don_vi);
                        const xin = docSoVi(f.vatTu[id] ?? "") ?? 0;
                        const thieu = v.ton != null && xin > v.ton ? xin - v.ton : 0;
                        return (
                          <tr key={id}>
                            <td>
                              {v.ten ?? v.ma}
                              {v.kho_rong > 0 && <span className="tgc-u">Khổ {nhanKho(v.kho_rong, v.kho_dai)}</span>}
                              <span className="tgc-u">{moi.xem_ton ? `Kho còn ${so(v.ton ?? 0)} ${dv}` : "Kho xuất"}</span>
                              {v.da_giao > 0 && <span className="tgc-u">Đã mang đi {so(v.da_giao)} {dv}</span>}
                            </td>
                            <td className="n">
                              <OSo value={f.vatTu[id] ?? ""} hau={dv} nhan={`Kho xuất ${v.ten ?? v.ma}`}
                                onChange={(x) => sua(d.viec_id, { vatTu: { ...f.vatTu, [id]: x } })} />
                              {thieu > 0 && <span className="tgc-u tgc-canh">Kho thiếu {so(thieu)} {dv}</span>}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
                <GiayXuongCap d={d} f={f} xemTon={moi.xem_ton} onSua={(p) => sua(d.viec_id, p)} />
              </section>
            );
          })}
          {coKho && <p className="tgc-u">Kho nhận ngay đề nghị xuất cho phần kho xuất.</p>}
        </>
      )}
    </Hop>
  );
}
