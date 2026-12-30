// Hộp NHẬN VỀ (spec 2026-12-24): số đạt, số hỏng của từng việc. Đủ số thì việc tự xong; thiếu thì chọn
// còn về tiếp hay không về nữa. Hộp CHỐT XONG (`chotXong`) là cùng hộp này khi hàng đã về hết, chỉ còn
// chốt việc. Mở được cả từ Việc của tổ bước sau (GiaCongChoVe).
import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { chuCon } from "../../lib/chuCon";
import {
  tgcApi, type TgcKetQua, type TgcNhanVeMoi, type TgcNhanVeViec, type TgcNhanVeViecIn, type TgcNoiVe,
} from "../../api/thueGiaCong";
import { useAuth } from "../../auth/useAuth";
import { ChonNgay } from "../../components/ChonNgay";
import { nhanKho } from "../../lib/khoGiay";
import { homNayVN } from "../../utils/ky";
import { nhanChang, nhanDonVi } from "../lsxBuoc";
import { chiaTheoNhanh } from "./chiaTheoNhanh";
import { DauViec, HangChon, Hop, OSo } from "./Hop";
import { docSoVi, hoiSauKhiNhan, NHAN_NOI_VE, oSo, so } from "./tgc";

/** Số sẽ ghi cho từng lệnh, đúng luật máy chủ (bằng nhau thì theo thứ tự cạnh `thu`). */
function chiaNhan<T extends { he_so_nhan: number; thu?: number }>(dat: number, ds: T[]) {
  const theo = [...ds].sort((a, b) => (a.thu ?? 0) - (b.thu ?? 0));
  const phan = chiaTheoNhanh(dat, theo.map((c) => c.he_so_nhan));
  return ds.map((c) => ({ c, nhan: phan[theo.indexOf(c)] }));
}

type Hoi = "thieu" | "to_truoc";
export type DongNhanVe = {
  dat: string;
  hong: string;
  noiVe: TgcNoiVe | null;
  dich: number | null;
  ngayKhach: string;
  /** Câu đã trả lời; đổi số làm đổi câu hỏi thì câu cũ hết hiệu lực. */
  tra: { hoi: Hoi; het: boolean } | null;
  traVe: Record<number, string>;
};

export function dongNhanMacDinh(d: TgcNhanVeViec, dienSan: boolean): DongNhanVe {
  const xacNhan = d.buoc_sau.filter((b) => b.xac_nhan_duoc);
  return {
    dat: dienSan ? oSo(d.con_lai) : "",
    hong: "",
    noiVe: d.noi_ve_hop_le.includes("kho") ? "kho" : d.noi_ve_hop_le.length === 1 ? d.noi_ve_hop_le[0] : null,
    dich: d.buoc_sau.length === 1 ? d.buoc_sau[0].cong_viec_id : xacNhan.length === 1 ? xacNhan[0].cong_viec_id : null,
    ngayKhach: homNayVN(),
    tra: null,
    traVe: {},
  };
}

/** Mọi thứ suy ra từ số đang gõ của một việc. */
export function tinhDong(d: TgcNhanVeViec, f: DongNhanVe, motViec: boolean, chotXong: boolean) {
  const dat = chotXong ? 0 : docSoVi(f.dat) ?? 0;
  const hong = chotXong ? 0 : docSoVi(f.hong) ?? 0;
  const lanNay = Math.round((dat + hong) * 1000) / 1000;
  const { thieu, hoi: canHoi } = hoiSauKhiNhan(d.con_lai, lanNay, d.het_la_xong);
  // Chưa gõ số nào: chỉ còn cách chốt phần thiếu là không về nữa, và chỉ hỏi khi mở một việc.
  const daCo = d.con_ngoai != null || d.da_dat + d.da_hong > 0;
  const hoi: Hoi | null = chotXong || !canHoi ? null : lanNay > 0 || (canHoi === "thieu" && motViec && daCo) ? canHoi : null;
  const het = hoi && f.tra?.hoi === hoi ? f.tra.het : null;
  const xong = chotXong || (lanNay > 0 && !hoi) || het === true;
  const ghi = chotXong || lanNay > 0 || het === true;
  const vuot = d.con_ngoai != null && lanNay > d.con_ngoai + 1e-9;
  let loi: string | null = null;
  const dv = nhanChang(d.don_vi);
  if (ghi && lanNay > 0) {
    if (d.ly_do_khong_nhan) loi = d.ly_do_khong_nhan;
    else if (vuot) loi = `${d.ten_viec} chỉ còn ${so(d.con_ngoai)} ${dv} ở ngoài.`;
    else if (!f.noiVe) loi = "Chọn nơi hàng về.";
    else if (f.noiVe === "xuong" && d.buoc_sau.length > 1 && f.dich == null) loi = "Chọn bước nhận hàng.";
    else if (f.noiVe === "khach" && !f.ngayKhach) loi = "Chọn ngày khách nhận.";
    else if (hoi && het == null) loi = hoi === "thieu" ? "Chọn phần thiếu còn về tiếp hay không về nữa." : "Chọn còn mang đi tiếp hay xong việc này.";
  }
  const vatDu = xong ? d.vat_tu_ngoai : [];
  const vatVuot = vatDu.find((m, i) => (docSoVi(f.traVe[i] ?? "") ?? 0) > m.con_ngoai + 1e-9);
  if (!loi && vatVuot) loi = `${vatVuot.ten} chỉ còn ${so(vatVuot.con_ngoai)} ${nhanDonVi(vatVuot.don_vi)} ở nhà gia công.`;
  return { dat, hong, lanNay, thieu, hoi, het, xong, ghi, vuot, loi, vatDu };
}

export function NhanVeHop({ viecIds, chotXong = false, onDong, onXong }: {
  viecIds: number[];
  chotXong?: boolean;
  onDong: () => void;
  onXong: (kq: TgcKetQua) => void;
}) {
  const { token } = useAuth();
  const [moi, setMoi] = useState<TgcNhanVeMoi | null>(null);
  const [form, setForm] = useState<Record<number, DongNhanVe>>({});
  const [loiNap, setLoiNap] = useState<string | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangLuu, setDangLuu] = useState(false);

  useEffect(() => {
    if (!token) return;
    let song = true;
    tgcApi.moiNhanVe(token, viecIds)
      .then((m) => {
        if (!song) return;
        setForm(Object.fromEntries(m.viec.map((d) => [d.viec_id, dongNhanMacDinh(d, m.viec.length === 1)])));
        setMoi(m);
      })
      .catch((e) => { if (song) setLoiNap(e instanceof ApiError ? e.message : String(e)); });
    return () => { song = false; };
    // Danh sách việc cố định từ lúc mở hộp.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const motViec = moi?.viec.length === 1;
  const tinh = (moi?.viec ?? []).map((d) => ({ d, f: form[d.viec_id], t: tinhDong(d, form[d.viec_id], motViec, chotXong) }));
  const sua = (id: number, p: Partial<DongNhanVe>) => { setLoi(null); setForm((f) => ({ ...f, [id]: { ...f[id], ...p } })); };

  async function luu() {
    if (!token || !moi) return;
    const ghi = tinh.filter((x) => x.t.ghi);
    if (ghi.length === 0) { setLoi("Gõ số đạt hoặc số hỏng."); return; }
    const sai = ghi.find((x) => x.t.loi);
    if (sai) { setLoi(sai.t.loi); return; }
    setDangLuu(true);
    setLoi(null);
    try {
      onXong(await tgcApi.nhanVe(token, ghi.map(({ d, f, t }): TgcNhanVeViecIn => ({
        viec_id: d.viec_id, phien_ban: d.phien_ban, sl_dat: t.dat, sl_hong: t.hong,
        noi_ve: t.lanNay > 0 ? f.noiVe : null,
        dich_cong_viec_id: t.lanNay > 0 && f.noiVe === "xuong" ? f.dich : null,
        ngay_khach_nhan: t.lanNay > 0 && f.noiVe === "khach" ? f.ngayKhach : null,
        khong_ve_nua: chotXong ? true : t.hoi ? t.het : null,
        tra_ve: t.vatDu.map((m, i) => ({
          hang_loai: m.hang_loai, hang_id: m.hang_id, kho_rong: m.kho_rong, kho_dai: m.kho_dai,
          so_luong: docSoVi(f.traVe[i] ?? "") ?? 0,
        })).filter((x) => x.so_luong > 0),
      }))));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : String(e));
      setDangLuu(false);
    }
  }

  const ten = chotXong ? "Chốt xong việc này" : moi ? `Nhận về từ ${moi.nha_ten}` : "Nhận về";
  return (
    <Hop ten={ten} nut={chotXong ? "Chốt xong" : "Nhận về"} loi={loi} khoa={!moi} dangLuu={dangLuu} onDong={onDong} onLuu={luu}>
      {loiNap ? <p className="lds-do" role="alert">{loiNap}</p> : !moi ? <p className="tgc-trong">Đang tải…</p> : tinh.map(({ d, f, t }) => {
        const dv = nhanChang(d.don_vi);
        const id = d.viec_id;
        const maLenh = d.lenh[0]?.lsx_ma ?? d.ten_viec;
        // Chỉ có một nơi về thì nói luôn, không bắt chọn.
        const noiCoDinh = d.noi_ve_hop_le.length > 1 ? null
          : f.noiVe === "xuong" && d.buoc_sau.length === 1 ? `Bước ${d.buoc_sau[0].ten}`
          : f.noiVe === "kho" && d.chia_theo_lenh.length === 0 ? "Kho thành phẩm" : null;
        return (
          <section key={id} className="tgc-khoi-viec" aria-label={`Nhận về ${d.ten_viec} ${maLenh}`}>
            <DauViec ten={d.ten_viec} lenh={d.lenh} />
            {chotXong ? (
              <dl className="tgc-hai">
                <div><dt>Số đặt</dt><dd>{so(d.sl_dat)} {dv}</dd></div>
                <div><dt>Đã nhận đạt</dt><dd>{so(d.da_dat)} {dv}</dd></div>
                {d.da_hong > 0 && <div><dt>Hỏng</dt><dd>{so(d.da_hong)} {dv}</dd></div>}
              </dl>
            ) : d.ly_do_khong_nhan ? <p className="tgc-f__canh">{d.ly_do_khong_nhan}</p> : (
              <>
                <dl className="tgc-hai">
                  <div className={t.vuot ? "tgc-canh" : undefined}>
                    <dt>{d.con_ngoai != null ? "Còn ở ngoài" : "Chưa về"}</dt>
                    <dd>{so(d.con_ngoai ?? d.con_lai)} {dv}</dd>
                  </div>
                  {noiCoDinh && <div><dt>Hàng về</dt><dd>{noiCoDinh}</dd></div>}
                </dl>
                <div className="tgc-f__hang2 tgc-f__hang2--so">
                  <div className="tgc-f__o">
                    <span className="tgc-f__nhan">Số đạt</span>
                    <OSo value={f.dat} hau={dv} nhan={`Số đạt ${maLenh}`} tuChon={motViec} onChange={(x) => sua(id, { dat: x })} />
                  </div>
                  <div className="tgc-f__o">
                    <span className="tgc-f__nhan">Số hỏng</span>
                    <OSo value={f.hong} hau={dv} nhan={`Số hỏng ${maLenh}`} onChange={(x) => sua(id, { hong: x })} />
                  </div>
                </div>
                {d.con_ngoai == null && t.lanNay > d.con_lai && (
                  <span className="tgc-u tgc-canh">Nhiều hơn số đặt {so(t.lanNay - d.con_lai)} {dv}. Vẫn lưu được.</span>
                )}

                {d.noi_ve_hop_le.length > 1 && (
                  <div className="tgc-f__o">
                    <span className="tgc-f__nhan">Hàng về đâu</span>
                    <HangChon ten={`noi-${id}`} nhan={`Hàng ${maLenh} về đâu`} dang={f.noiVe}
                      muc={d.noi_ve_hop_le.map((n) => ({ gia: n, chu: NHAN_NOI_VE[n] }))} onChon={(n) => sua(id, { noiVe: n })} />
                  </div>
                )}
                {f.noiVe === "xuong" && d.buoc_sau.length > 1 && (
                  <div className="tgc-f__o">
                    <span className="tgc-f__nhan">Bước nhận hàng</span>
                    <HangChon ten={`dich-${id}`} nhan={`Bước nhận hàng ${maLenh}`} dang={f.dich == null ? null : String(f.dich)}
                      muc={d.buoc_sau.map((b) => ({ gia: String(b.cong_viec_id), chu: b.ten }))} onChon={(b) => sua(id, { dich: Number(b) })} />
                  </div>
                )}
                {f.noiVe === "khach" && (
                  <div className="tgc-f__o">
                    <span className="tgc-f__nhan">Ngày khách nhận</span>
                    <ChonNgay value={f.ngayKhach} max={homNayVN()} required aria-label={`Ngày khách nhận ${maLenh}`}
                      onChange={(v) => sua(id, { ngayKhach: v })} />
                  </div>
                )}
                {d.chia_theo_lenh.length > 0 && (
                  <table className="tgc-bang tgc-bang--hop">
                    <thead><tr><th>Chia về lệnh</th><th className="n">Số {chuCon()} mỗi tờ</th><th className="n">Nhận</th></tr></thead>
                    <tbody>
                      {chiaNhan(t.dat, d.chia_theo_lenh).map(({ c, nhan }) => (
                        <tr key={c.lsx_id}>
                          <td>{c.lsx_ma}<span className="tgc-u">{c.buoc_nhan ? `Bước ${c.buoc_nhan}` : "Kho thành phẩm"}</span></td>
                          <td className="n">{so(c.so_con)}</td>
                          <td className="n">{so(nhan)} {nhanChang(c.don_vi)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </>
            )}
            {t.hoi && !t.vuot && (
              <div className="tgc-hoi">
                <span>{t.hoi === "thieu" ? `Còn thiếu ${so(t.thieu)} ${dv}` : "Hàng ở ngoài đã về hết, tổ trước còn đang làm"}</span>
                <HangChon<"tiep" | "het"> ten={`thieu-${id}`} nhan={`Phần còn lại của ${maLenh}`}
                  dang={t.het == null ? null : t.het ? "het" : "tiep"}
                  muc={[
                    ...(t.lanNay > 0 ? [{ gia: "tiep" as const, chu: t.hoi === "thieu" ? "Còn về tiếp" : "Còn mang đi tiếp" }] : []),
                    { gia: "het" as const, chu: t.hoi === "thieu" ? "Không về nữa, tính hụt" : "Xong việc này" },
                  ]}
                  onChon={(x) => sua(id, { tra: { hoi: t.hoi!, het: x === "het" } })} />
              </div>
            )}
            {t.vatDu.length > 0 && (
              <div className="tgc-khoi-vat">
                <table className="tgc-bang tgc-bang--hop">
                  <thead><tr><th>Vật tư trả về kho</th><th className="n">Trả về</th></tr></thead>
                  <tbody>
                    {t.vatDu.map((m, i) => (
                      <tr key={`${m.hang_loai}-${m.hang_id}-${m.kho_rong}-${m.kho_dai}`}>
                        <td>
                          {m.ten}
                          {m.kho_rong > 0 && <span className="tgc-u">Khổ {nhanKho(m.kho_rong, m.kho_dai)}</span>}
                          <span className="tgc-u">Nhà gia công đang giữ {so(m.con_ngoai)} {nhanDonVi(m.don_vi)}</span>
                        </td>
                        <td className="n">
                          <OSo value={f.traVe[i] ?? ""} hau={nhanDonVi(m.don_vi)} nhan={`Trả về ${m.ten}`}
                            onChange={(x) => sua(id, { traVe: { ...f.traVe, [i]: x } })} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <span className="tgc-u">Để trống là đã dùng hết.</span>
              </div>
            )}
          </section>
        );
      })}
    </Hop>
  );
}
