// Tab Ủy quyền: mọi ủy quyền duyệt, đặt ủy quyền hộ, thu hồi, và "Thay hẳn một người". Theo
// `delegations.tsx` và `replace-approver.tsx` của qt-mold.
import { useState } from "react";
import { ArrowRight, Plus, UserCheck } from "lucide-react";

import { duyetApi, type Delegation, type FlowRow, type NguoiChon, type NguoiKhoa, type ThayNguoiXemTruoc } from "../../api/duyet";
import { useAuth } from "../../auth/useAuth";
import { ChonNgay } from "../../components/ChonNgay";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { EmptyState } from "../../components/EmptyState";
import { phatToast } from "../../lib/toastNoi";
import { NganPhai } from "../ke-toan/shared/NganPhai";
import { ChonNguoi } from "./ChonNguoi";
import { Chip, CongTac, useTai, type SacChip } from "./chung";
import { taoMoTa, type TenGoi } from "./luong/chu";
import { nhanhBao, taiTenDanhMuc } from "./luong/duongChay";
import "../ke-toan/ke-toan.css";

const TRANG_THAI: Record<Delegation["state"], { ten: string; sac: SacChip }> = {
  active: { ten: "Đang hiệu lực", sac: "la" },
  scheduled: { ten: "Sắp tới", sac: "xanh" },
  ended: { ten: "Đã kết thúc", sac: "xam" },
  cancelled: { ten: "Đã thu hồi", sac: "do" },
};

const hai = (n: number) => String(n).padStart(2, "0");
const ngay = (iso: string) => {
  const d = new Date(iso);
  return `${hai(d.getDate())}/${hai(d.getMonth() + 1)}/${d.getFullYear()}`;
};
const loiCua = (e: unknown, khac: string) => (e instanceof Error && e.message ? e.message : khac);

/** Xem trước thay người, mỗi bước kèm tên nhánh nó nằm trên để hai bước trùng tên vẫn phân biệt được. */
type XemThay = ThayNguoiXemTruoc & { nhanh: Record<string, string> };

async function xemThay(token: string, tu: string): Promise<XemThay> {
  const kq = await duyetApi.replacePreview(token, tu);
  const nhanh: Record<string, string> = {};
  await Promise.all([...new Set(kq.steps.map((s) => s.type))].map(async (loai) => {
    const [flow, truong, giu, phong] = await Promise.all([
      duyetApi.flow(token, loai), duyetApi.fields(token, loai), duyetApi.roleHolders(token, loai), duyetApi.units(token),
    ]);
    const muc = await taiTenDanhMuc(token, loai, flow.graph, truong);
    const ten: TenGoi = {
      nguoi: (x) => flow.refs.users[x] ?? "Người đã nghỉ",
      vai: (x) => giu[x]?.name ?? "vai trò không còn",
      phong: (x) => phong.find((p) => p.id === x)?.name ?? flow.refs.units[x] ?? "đơn vị không còn",
      danhMuc: (f, x) => muc[`${f}:${x}`] ?? "mục đã xóa",
    };
    const moTa = taoMoTa(flow.graph, truong, ten, giu);
    for (const s of kq.steps.filter((x) => x.type === loai)) {
      nhanh[`${loai}:${s.node}`] = nhanhBao(flow.graph, s.node).map(({ re, i }) => {
        const n = flow.graph.nodes.find((x) => x.id === re);
        return n?.kind === "condition" || n?.kind === "parallel" ? moTa.nhanh(n, i) : "";
      }).filter(Boolean).join(" rồi ");
    }
  })).catch(() => {});
  return { ...kq, nhanh };
}

export function UyQuyen({ suaDuoc }: { suaDuoc: boolean }) {
  const token = useAuth().token!;
  const [caHet, setCaHet] = useState(false);
  const [nguoi, setNguoi] = useState<NguoiChon | null>(null);
  const [luot, setLuot] = useState(0);
  const [dat, setDat] = useState(false);
  const [thay, setThay] = useState<{ tu: NguoiChon | null } | null>(null);
  const [thuHoi, setThuHoi] = useState<Delegation | null>(null);
  const tai = useTai<Delegation[]>(`uq:${caHet}:${luot}`, () => duyetApi.delegations(token, caHet));
  const loai = useTai<FlowRow[]>("loai", () => duyetApi.types(token));
  // Người đã khóa tài khoản mà còn đứng tên trong luồng: gợi ý thay (chỉ người sửa được mới đọc được).
  const khoa = useTai<NguoiKhoa[]>(suaDuoc ? `khoa:${luot}` : null, () => duyetApi.lockedApprovers(token));
  const lai = () => setLuot((n) => n + 1);

  const tenLoai = (k: string) => loai.data?.find((l) => l.type === k)?.title ?? k;
  const ds = (tai.data ?? []).filter((d) => !nguoi || d.fromUserId === nguoi.id || d.toUserId === nguoi.id);
  const khoaDau = khoa.data?.[0];

  const huy = async () => {
    const d = thuHoi!;
    setThuHoi(null);
    try {
      await duyetApi.cancelDelegation(token, d.id);
      phatToast("Đã thu hồi ủy quyền.", "ok");
      lai();
    } catch (e) {
      phatToast(loiCua(e, "Không thu hồi được. Thử lại."), "warn");
    }
  };

  return (
    <div className="qtd__bang-khoi">
      <div className="qtd__thanh">
        <div className="qtd__chon-nguoi">
          <ChonNguoi token={token} nhan="Lọc theo người" goiY="Mọi người" value={nguoi} onChange={setNguoi} />
        </div>
        {nguoi && <button type="button" className="qtd__link" onClick={() => setNguoi(null)}>Mọi người</button>}
        <CongTac nhan="Hiện cả ủy quyền đã hết, đã thu hồi" bat={caHet} onDoi={setCaHet} />
        {suaDuoc && (
          <div className="qtd__phai">
            <button type="button" className="btn btn--secondary" onClick={() => setThay({ tu: null })}>Thay hẳn một người</button>
            <button type="button" className="btn btn--primary" onClick={() => setDat(true)}>
              <Plus size={16} aria-hidden="true" />Đặt ủy quyền hộ
            </button>
          </div>
        )}
      </div>

      {khoaDau && (
        <div className="qtd__goi-y">
          <span>{khoaDau.name} đã khóa tài khoản nhưng vẫn đứng tên duyệt.</span>
          <button type="button" className="btn btn--secondary" onClick={() => setThay({ tu: { id: khoaDau.userId, name: khoaDau.name } })}>
            Thay người này
          </button>
        </div>
      )}

      {tai.loi ? <EmptyState trangThai="loi" loi={tai.loi} onThuLai={tai.nap} />
        : !tai.data ? <EmptyState trangThai="dang-tai" nhanTai="Đang tải ủy quyền" />
          : !ds.length ? (
            <EmptyState title={nguoi ? "Chưa có ủy quyền nào của người này" : "Chưa có ủy quyền nào đang hiệu lực"}
              sub="Đặt ủy quyền khi người duyệt vắng mặt để việc chuyển cho người khác." />
          ) : (
            <div className="qtd__khung" data-khong-the="">
              <table className="qtd__bang qtd__bang--the">
                <thead>
                  <tr><th>Người vắng mặt</th><th>Người duyệt thay</th><th style={{ width: 220 }}>Thời gian</th><th>Phạm vi</th><th style={{ width: 130 }}>Trạng thái</th>{suaDuoc && <th style={{ width: 110 }} />}</tr>
                </thead>
                <tbody>
                  {ds.map((d) => (
                    <tr key={d.id}>
                      <td data-nhan="Người vắng mặt">{d.fromName ?? "Người đã nghỉ"}</td>
                      <td data-nhan="Người duyệt thay">{d.toName ?? "Người đã nghỉ"}</td>
                      <td data-nhan="Thời gian">
                        <span className="qtd__khoang">{ngay(d.startsAt)}<ArrowRight size={14} aria-label="đến" />{ngay(d.endsAt)}</span>
                      </td>
                      <td data-nhan="Phạm vi">
                        <span className="qtd__pham-vi">
                          {d.types ? d.types.map((k) => <span key={k} className="qtd__the">{tenLoai(k)}</span>) : "Mọi loại chứng từ"}
                        </span>
                      </td>
                      <td data-nhan="Trạng thái"><Chip sac={TRANG_THAI[d.state].sac} cham>{TRANG_THAI[d.state].ten}</Chip></td>
                      {suaDuoc && (
                        <td className="qtd__o-nut">
                          {(d.state === "active" || d.state === "scheduled") && (
                            <button type="button" className="btn btn--secondary" onClick={() => setThuHoi(d)}>Thu hồi</button>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

      {dat && <DatUyQuyen token={token} loai={loai.data ?? []} onDong={() => setDat(false)} onXong={() => { setDat(false); lai(); }} />}
      {thay && <ThayNguoi token={token} tuSan={thay.tu} tenLoai={tenLoai} onDong={() => setThay(null)} onXong={() => { setThay(null); lai(); }} />}
      <ConfirmDialog open={Boolean(thuHoi)} title="Thu hồi ủy quyền?" danger confirmLabel="Thu hồi" cancelLabel="Giữ lại"
        message={thuHoi ? `${thuHoi.toName ?? "Người nhận"} sẽ không duyệt thay ${thuHoi.fromName ?? "người này"} nữa.` : ""}
        onConfirm={() => void huy()} onCancel={() => setThuHoi(null)} />
    </div>
  );
}

function DatUyQuyen({ token, loai, onDong, onXong }: {
  token: string;
  loai: readonly FlowRow[];
  onDong: () => void;
  onXong: () => void;
}) {
  const [tu, setTu] = useState<NguoiChon | null>(null);
  const [den, setDen] = useState<NguoiChon | null>(null);
  const [tuNgay, setTuNgay] = useState("");
  const [denNgay, setDenNgay] = useState("");
  const [chon, setChon] = useState<string[] | null>(null);
  const [chuyen, setChuyen] = useState(true);
  const [dang, setDang] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const nguocNgay = Boolean(tuNgay && denNgay && denNgay < tuNgay);
  const du = Boolean(tu && den && tuNgay && denNgay && !nguocNgay && (chon === null || chon.length));

  const luu = async () => {
    if (!du || dang) return;
    setDang(true);
    setLoi(null);
    try {
      await duyetApi.addDelegation(token, {
        fromUserId: tu!.id, toUserId: den!.id, startsAt: `${tuNgay}T00:00:00+07:00`, endsAt: `${denNgay}T23:59:59+07:00`,
        types: chon, moveExisting: chuyen,
      });
      phatToast("Đã đặt ủy quyền.", "ok");
      onXong();
    } catch (e) {
      setLoi(loiCua(e, "Không đặt được ủy quyền. Thử lại."));
      setDang(false);
    }
  };

  return (
    <NganPhai tieuDe="Đặt ủy quyền hộ" onDong={onDong} chanDong={() => Boolean(tu || den || tuNgay || denNgay)}
      cauHoiBo="Bỏ ủy quyền đang nhập?"
      chan={(
        <>
          <button type="button" className="btn btn--secondary" onClick={onDong}>Hủy</button>
          <button type="button" className="btn btn--primary" disabled={!du || dang} onClick={() => void luu()}>
            {dang ? "Đang lưu…" : "Đặt ủy quyền"}
          </button>
        </>
      )}>
      <div className="qtd__form qtd__form--hep">
        <div className="qtd__o-form"><span>Người vắng mặt</span>
          <ChonNguoi token={token} nhan="Người vắng mặt" value={tu} onChange={setTu} bo={den?.id} />
        </div>
        <div className="qtd__o-form"><span>Người duyệt thay</span>
          <ChonNguoi token={token} nhan="Người duyệt thay" value={den} onChange={setDen} bo={tu?.id} />
        </div>
        <div className="qtd__hai-o">
          <div className="qtd__o-form"><span>Từ ngày</span><ChonNgay aria-label="Từ ngày" value={tuNgay} onChange={setTuNgay} /></div>
          <div className="qtd__o-form"><span>Đến hết ngày</span><ChonNgay aria-label="Đến hết ngày" value={denNgay} min={tuNgay || undefined} onChange={setDenNgay} /></div>
        </div>
        {nguocNgay && <p className="qtd__loi">Ngày kết thúc phải sau ngày bắt đầu.</p>}
        <fieldset className="qtd__chon-loai">
          <legend>Loại chứng từ</legend>
          <label><input type="checkbox" checked={chon === null} onChange={(e) => setChon(e.target.checked ? null : [])} />Mọi loại chứng từ</label>
          {chon !== null && loai.map((l) => (
            <label key={l.type}>
              <input type="checkbox" checked={chon.includes(l.type)}
                onChange={(e) => setChon(e.target.checked ? [...chon, l.type] : chon.filter((x) => x !== l.type))} />
              {l.title}
            </label>
          ))}
          {chon !== null && !chon.length && <p className="qtd__loi">Chọn ít nhất một loại.</p>}
        </fieldset>
        <label className="qtd__tich"><input type="checkbox" checked={chuyen} onChange={(e) => setChuyen(e.target.checked)} />Chuyển cả việc đang chờ duyệt</label>
        {loi && <p className="qtd__loi" role="alert">{loi}</p>}
      </div>
    </NganPhai>
  );
}

function ThayNguoi({ token, tuSan, tenLoai, onDong, onXong }: {
  token: string;
  tuSan: NguoiChon | null;
  tenLoai: (k: string) => string;
  onDong: () => void;
  onXong: () => void;
}) {
  const [tu, setTu] = useState<NguoiChon | null>(tuSan);
  const [den, setDen] = useState<NguoiChon | null>(null);
  const [chuyen, setChuyen] = useState(true);
  const [hoi, setHoi] = useState(false);
  const [dang, setDang] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const xem = useTai<XemThay>(tu ? `thay:${tu.id}` : null, () => xemThay(token, tu!.id));
  const kq = xem.data;
  const soBuoc = kq?.steps.length ?? 0;
  const soViec = kq?.tasks ?? 0;
  const chuyenViec = chuyen ? soViec : 0;
  const du = Boolean(tu && den && kq && (soBuoc > 0 || chuyenViec > 0));
  const seLam = [soBuoc > 0 && `Thay ở ${soBuoc} bước`, chuyenViec > 0 && `chuyển ${chuyenViec} việc`]
    .filter(Boolean).join(" và ") || "Thay người";

  const thay = async () => {
    setHoi(false);
    setDang(true);
    setLoi(null);
    try {
      const xong = await duyetApi.replaceApprover(token, { fromUserId: tu!.id, toUserId: den!.id, moveOpen: chuyen });
      const lam = [xong.steps > 0 && `ở ${xong.steps} bước`, xong.moved > 0 && `chuyển ${xong.moved} việc`].filter(Boolean).join(" và ");
      phatToast(`Đã thay ${tu!.name} bằng ${den!.name}${lam ? ` ${lam}` : ""}.`
        + (xong.kept ? ` Còn ${xong.kept} việc không chuyển được.` : ""), xong.kept ? "warn" : "ok");
      onXong();
    } catch (e) {
      setLoi(loiCua(e, "Không thay được. Thử lại."));
      setDang(false);
    }
  };

  return (
    <NganPhai tieuDe="Thay hẳn một người" onDong={onDong}
      chan={(
        <>
          <button type="button" className="btn btn--secondary" onClick={onDong}>Hủy</button>
          <button type="button" className="btn btn--primary" disabled={!du || dang} onClick={() => setHoi(true)}>
            {dang ? "Đang thay…" : seLam.charAt(0).toUpperCase() + seLam.slice(1)}
          </button>
        </>
      )}>
      <div className="qtd__form qtd__form--hep">
        <p className="qtd__mo">Dùng khi một người nghỉ việc hay đổi việc: thay tên trong mọi luồng duyệt.</p>
        <div className="qtd__o-form"><span>Người được thay</span>
          <ChonNguoi token={token} nhan="Người được thay" value={tu} onChange={setTu} bo={den?.id} />
        </div>
        {tu && (
          <section className="qtd__xem-truoc" aria-label="Sẽ đổi ở đâu">
            <h3>Sẽ đổi ở đâu</h3>
            {xem.loi ? <p className="qtd__loi">{xem.loi}</p>
              : !kq ? <p className="qtd__mo">Đang xem…</p>
                : (
                  <>
                    {soBuoc ? (
                      [...new Set(kq.steps.map((s) => s.type))].map((loai) => (
                        <div key={loai} className="qtd__nhom-buoc">
                          <h4>{tenLoai(loai)}</h4>
                          <ul>
                            {kq.steps.filter((s) => s.type === loai).map((s) => {
                              const nhanh = kq.nhanh[`${loai}:${s.node}`];
                              return (
                                <li key={s.node}>
                                  <UserCheck size={16} aria-hidden="true" />
                                  <span>{s.title || "Bước chưa đặt tên"}{nhanh && <span className="qtd__mo">Nhánh {nhanh}</span>}</span>
                                </li>
                              );
                            })}
                          </ul>
                        </div>
                      ))
                    ) : <p className="qtd__mo">{tu.name} không đứng tên trong bước nào.</p>}
                    <p>{soViec ? `${soViec} việc đang chờ ${tu.name} duyệt, thuộc ${kq.taskTypes.length} loại chứng từ.` : "Không có việc nào đang chờ."}</p>
                  </>
                )}
          </section>
        )}
        <div className="qtd__o-form"><span>Người thay</span>
          <ChonNguoi token={token} nhan="Người thay" value={den} onChange={setDen} bo={tu?.id} truoc={kq?.peers} />
          {Boolean(kq?.peers.length) && <small className="qtd__mo">Người đang giữ việc duyệt cùng loại được xếp đầu danh sách.</small>}
        </div>
        {soViec > 0 && (
          <label className="qtd__tich">
            <input type="checkbox" checked={chuyen} onChange={(e) => setChuyen(e.target.checked)} />
            Chuyển cả {soViec} việc đang chờ
          </label>
        )}
        <p className="qtd__mo">Mỗi luồng bị đổi ra một bản mới. Chứng từ đã gửi vẫn đi luồng cũ.</p>
        {loi && <p className="qtd__loi" role="alert">{loi}</p>}
      </div>
      <ConfirmDialog open={hoi} title={`Thay ${tu?.name ?? ""} bằng ${den?.name ?? ""}?`} confirmLabel="Thay" cancelLabel="Xem lại"
        message={`${seLam.charAt(0).toUpperCase() + seLam.slice(1)}. Không hoàn tác bằng một nút được.`}
        onConfirm={() => void thay()} onCancel={() => setHoi(false)} />
    </NganPhai>
  );
}
