// Hộp ĐẶT NHÀ (spec 2026-12-24): chọn nhà gia công, hẹn về, đơn giá từng việc rồi đặt luôn, không có
// nháp. Số lượng lấy theo lệnh; đơn giá điền sẵn theo lần trước cùng nhà, cùng tên việc. Việc trọn gói
// chọn ai lo giấy. Hộp SỬA GIÁ, HẸN VỀ của việc đã đặt cũng ở đây.
import { useEffect, useMemo, useState } from "react";
import { ApiError } from "../../api/client";
import { tgcApi, type TgcKetQua, type TgcViec } from "../../api/thueGiaCong";
import { useAuth } from "../../auth/useAuth";
import { ChonNgay } from "../../components/ChonNgay";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { congNgay, homNayVN } from "../../utils/ky";
import { nhanChang } from "../lsxBuoc";
import { ChonNhaGiaCong } from "./ChonNhaGiaCong";
import { HangChon, Hop, OSo } from "./Hop";
import { docSoVi, oSo, so, tamTinh, tien } from "./tgc";

function OHenVe({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const nay = homNayVN();
  return (
    <div className="tgc-f__o">
      <span className="tgc-f__nhan">Hẹn về (không bắt buộc)</span>
      <ChonNgay value={value} onChange={onChange} min={nay} aria-label="Ngày hẹn về" />
      <div className="tgc-nhanh">
        {[3, 5, 7].map((n) => (
          <button key={n} type="button" onClick={() => onChange(congNgay(nay, n))}>{`+${n} ngày`}</button>
        ))}
      </div>
    </div>
  );
}

type Dong = { gia: string; goiY: number | null; capGiay: boolean; sl: string };

export function DatNhaHop({ viecs, canTach, onDong, onXong, onTach }: {
  viecs: TgcViec[];
  canTach: boolean;
  onDong: () => void;
  onXong: (kq: TgcKetQua) => void;
  /** Đã tách một việc thành nhiều việc theo bước. */
  onTach: (soViec: number) => void;
}) {
  const { token } = useAuth();
  const [nhaId, setNhaId] = useState<number | null>(null);
  const [hen, setHen] = useState("");
  const [dong, setDong] = useState<Record<number, Dong>>(() =>
    Object.fromEntries(viecs.map((v) => [v.viec_id, { gia: "", goiY: null, capGiay: v.xuong_cap_giay, sl: "" }])));
  const [dangLuu, setDangLuu] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [tach, setTach] = useState<TgcViec | null>(null);
  const [tachLoi, setTachLoi] = useState<string | null>(null);

  const sua = (id: number, p: Partial<Dong>) => { setLoi(null); setDong((d) => ({ ...d, [id]: { ...d[id], ...p } })); };
  const soLuong = (v: TgcViec) => v.so_luong ?? docSoVi(dong[v.viec_id].sl) ?? 0;

  const tong = viecs.reduce((s, v) => s + tamTinh(soLuong(v), docSoVi(dong[v.viec_id].gia)), 0);

  // Đổi nhà thì tra lại giá lần trước: ô trống điền luôn, ô còn nguyên giá gợi ý cũ thì đổi theo, ô đã
  // gõ tay chỉ hiện gợi ý.
  const tenViecs = useMemo(() => [...new Set(viecs.map((v) => v.ten_viec))], [viecs]);
  useEffect(() => {
    if (!token || nhaId == null) return;
    let song = true;
    Promise.all(tenViecs.map((t) => tgcApi.goiYDonGia(token, nhaId, t).then((r) => [t, r.don_gia] as const)))
      .then((cap) => {
        if (!song) return;
        const m = new Map(cap);
        setDong((ds) => Object.fromEntries(viecs.map((v) => {
          const d = ds[v.viec_id];
          const g = m.get(v.ten_viec) ?? null;
          const theoGoiY = d.gia === "" || d.gia === oSo(d.goiY);
          return [v.viec_id, { ...d, goiY: g, gia: theoGoiY ? oSo(g) : d.gia }];
        })));
      })
      .catch(() => {});
    return () => { song = false; };
  }, [token, nhaId, tenViecs, viecs]);

  async function luu() {
    if (!token) return;
    if (nhaId == null) { setLoi("Chọn nhà gia công."); return; }
    const thieuSo = viecs.find((v) => soLuong(v) <= 0);
    if (thieuSo) { setLoi(`Gõ số lượng cho ${thieuSo.ten_viec}.`); return; }
    setDangLuu(true);
    setLoi(null);
    try {
      onXong(await tgcApi.datNha(token, {
        nha_cung_cap_id: nhaId, ngay_hen_ve: hen || null,
        viec: viecs.map((v) => ({
          viec_id: v.viec_id, phien_ban: v.phien_ban, don_gia: docSoVi(dong[v.viec_id].gia) ?? 0,
          ...(v.kieu === "tron_goi" ? { xuong_cap_giay: dong[v.viec_id].capGiay } : {}),
          ...(v.so_luong == null ? { sl_dat: soLuong(v) } : {}),
        })),
      }));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : String(e));
      setDangLuu(false);
    }
  }

  async function tachBuoc() {
    if (!token || !tach) return;
    setDangLuu(true);
    setTachLoi(null);
    try {
      onTach((await tgcApi.tachTheoBuoc(token, tach.viec_id, tach.phien_ban)).length);
    } catch (e) {
      setTachLoi(e instanceof ApiError ? e.message : String(e));
      setDangLuu(false);
    }
  }

  return (
    <>
      <Hop ten={viecs.length > 1 ? `Đặt nhà cho ${viecs.length} việc` : "Đặt nhà gia công"} nut="Đặt nhà"
        loi={loi} dangLuu={dangLuu} coHopTren={tach != null} onDong={onDong} onLuu={luu}>
        <div className="tgc-f__hang2">
          <div className="tgc-f__o">
            <span className="tgc-f__nhan">Nhà gia công</span>
            <ChonNhaGiaCong token={token} value={nhaId} tuChon onChange={(id) => { setLoi(null); setNhaId(id); }} />
          </div>
          <OHenVe value={hen} onChange={setHen} />
        </div>
        <table className="tgc-bang tgc-bang--hop tgc-bang--dat">
          <thead><tr><th>Việc</th><th className="n">Số lượng</th><th className="n">Đơn giá</th></tr></thead>
          <tbody>
            {viecs.map((v) => {
              const d = dong[v.viec_id];
              const dv = nhanChang(v.don_vi);
              return (
                <tr key={v.viec_id}>
                  <td>
                    {v.ten_viec}
                    <span className="tgc-u tgc-u--cach" title={v.bai_ghep_ma ? undefined : v.lenh[0]?.mat_hang}>
                      <span>{v.bai_ghep_ma ?? v.lenh[0]?.lsx_ma}</span>
                      {!v.bai_ghep_ma && <span>{v.lenh[0]?.mat_hang}</span>}
                    </span>
                    {canTach && v.so_buoc > 1 && (
                      <button type="button" className="tgc-lien-ket" onClick={() => { setTachLoi(null); setTach(v); }}>
                        {`Đặt riêng ${v.so_buoc} bước`}
                      </button>
                    )}
                  </td>
                  <td className="n">
                    {v.so_luong != null ? `${so(v.so_luong)} ${dv}` : (
                      <OSo value={d.sl} hau={dv} nhan={`Số lượng ${v.ten_viec}`} onChange={(x) => sua(v.viec_id, { sl: x })} />
                    )}
                  </td>
                  <td className="n">
                    <OSo value={d.gia} hau={`đ/${dv}`} nhan={`Đơn giá ${v.ten_viec} ${v.lenh[0]?.lsx_ma ?? ""}`}
                      onChange={(x) => sua(v.viec_id, { gia: x })} />
                    {d.goiY != null && (docSoVi(d.gia) === d.goiY
                      ? <span className="tgc-u">Giá lần trước</span>
                      : (
                        <button type="button" className="tgc-lien-ket" onClick={() => sua(v.viec_id, { gia: oSo(d.goiY) })}>
                          {`Lần trước ${so(d.goiY)} đ`}
                        </button>
                      ))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {viecs.filter((v) => v.kieu === "tron_goi").map((v) => {
          const ma = v.lenh[0]?.lsx_ma ?? v.ten_viec;
          return (
            <div key={v.viec_id} className="tgc-f__o">
              <span className="tgc-f__nhan">{`Giấy cho ${ma}`}</span>
              <HangChon ten={`giay-${v.viec_id}`} nhan={`Ai lo giấy cho ${ma}`}
                muc={[{ gia: "nha", chu: "Nhà gia công tự lo" }, { gia: "xuong", chu: "Xưởng cấp giấy" }]}
                dang={dong[v.viec_id].capGiay ? "xuong" : "nha"} onChon={(g) => sua(v.viec_id, { capGiay: g === "xuong" })} />
            </div>
          );
        })}
        <div className="tgc-hop__tong">
          <span className="tgc-mu">Tạm tính</span>
          {tong > 0 ? <span>{tien(tong)}</span> : <span className="tgc-mu">Chưa có giá</span>}
        </div>
      </Hop>
      <ConfirmDialog open={tach != null} title={`Tách “${tach?.ten_viec ?? ""}” theo bước?`}
        message="Mỗi bước thành một dòng riêng, đặt được cho nhà khác nhau. Tách xong không gộp lại được."
        confirmLabel="Tách theo bước" busy={dangLuu} error={tachLoi} onConfirm={tachBuoc} onCancel={() => setTach(null)} />
    </>
  );
}

export function SuaViecHop({ viec, onDong, onXong }: { viec: TgcViec; onDong: () => void; onXong: () => void }) {
  const { token } = useAuth();
  const [gia, setGia] = useState(oSo(viec.don_gia));
  const [hen, setHen] = useState(viec.ngay_hen_ve ?? "");
  const [dangLuu, setDangLuu] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const dv = nhanChang(viec.don_vi);

  async function luu() {
    if (!token) return;
    setDangLuu(true);
    setLoi(null);
    try {
      await tgcApi.suaViec(token, viec.viec_id, { phien_ban: viec.phien_ban, don_gia: docSoVi(gia) ?? 0, ngay_hen_ve: hen || null });
      onXong();
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : String(e));
      setDangLuu(false);
    }
  }

  return (
    <Hop ten="Sửa giá, hẹn về" nut="Lưu" loi={loi} dangLuu={dangLuu} onDong={onDong} onLuu={luu}>
      <div className="tgc-f__hang2">
        <div className="tgc-f__o">
          <span className="tgc-f__nhan">Đơn giá</span>
          <OSo value={gia} hau={`đ/${dv}`} nhan="Đơn giá" onChange={setGia} />
          {viec.so_luong != null && (
            <span className="tgc-u">{`${so(viec.so_luong)} ${dv} thành ${tien(tamTinh(viec.so_luong, docSoVi(gia)))}`}</span>
          )}
        </div>
        <OHenVe value={hen} onChange={setHen} />
      </div>
    </Hop>
  );
}
