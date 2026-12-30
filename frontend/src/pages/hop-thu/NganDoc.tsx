// Phần đọc bên phải (và trong ngăn khi màn hẹp): một việc duyệt hoặc một tin. Theo `approval-drawer.tsx` và
// `pane-bodies.tsx` của qt-mold: tiêu đề, mã, tiền lớn, hạn, dải đã qua ai, bảng dòng hàng, dữ kiện; đáy là
// thanh quyết.
import { useCallback, useEffect, useState } from "react";
import { Clock, ExternalLink, Mail, MailOpen, Trash2 } from "lucide-react";

import type { VongDuyet, VongTrenDuong } from "../../api/duyet";
import { duyetViecApi, type ChiTietViec } from "../../api/duyetViec";
import { hopThuApi, type ChungTuCuaTin, type Dong, type DongTin, type DongViec } from "../../api/hopThu";
import { DaiQuaAi, oTuVong } from "../../components/duyet/DaiQuaAi";
import { DaiTraLai } from "../../components/duyet/DaiTraLai";
import { TomTatChungTu } from "../../components/duyet/TomTatChungTu";
import { ThanhQuyet } from "../../components/duyet/ThanhQuyet";
import { EmptyState } from "../../components/EmptyState";
import { navCuaKenh } from "../../lib/thongBaoMan";
import { money } from "../../utils/format";
import type { NavParams } from "../../components/AppShell";
import { chuTrangThaiViec, chuDoiDoc, chuHan, gio, tenNgay } from "./chu";

type MoMan = (nav: string, params?: NavParams) => void;

interface Du {
  viec: ChiTietViec;
  vong: VongDuyet | null;
  dong: { id: string; ten: string }[];
}

export function NganViec({
  token,
  dong,
  phien,
  coViecKe,
  onDuyet,
  onThayDoi,
  onMo,
  onDoiDoc,
}: {
  token: string;
  dong: Pick<DongViec, "taskId" | "amount" | "dueAt" | "overdue"> & { unread?: boolean };
  /** Đổi số này là đọc lại (có người vừa quyết, hoặc vừa lỗi). */
  phien: number;
  coViecKe: boolean;
  onDuyet: (sangViecKe: boolean) => void;
  onThayDoi: () => void;
  onMo: MoMan;
  /** Có thì chân ngăn có nút đảo đọc và chưa đọc. */
  onDoiDoc?: () => void;
}) {
  const [du, setDu] = useState<Du | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [lai, setLai] = useState(0);
  const { taskId } = dong;

  useEffect(() => {
    let song = true;
    setLoi(null);
    (async () => {
      const viec = await duyetViecApi.chiTiet(token, taskId);
      // Dải người và dòng hàng là phần thêm: hỏng thì vẫn đọc và quyết được.
      const [vongs, hang] = await Promise.all([
        hopThuApi.tienTrinh(token, viec.type, viec.recordId).catch(() => [] as VongDuyet[]),
        viec.actions.reject ? hopThuApi.dongHang(token, taskId).then((r) => r.items).catch(() => []) : [],
      ]);
      if (song) setDu({ viec, vong: vongs.find((v) => v.runId === viec.runId) ?? vongs[0] ?? null, dong: hang });
    })().catch((e: unknown) => {
      if (song) setLoi(e instanceof Error ? e.message : "Không mở được việc này.");
    });
    return () => { song = false; };
  }, [token, taskId, phien, lai]);

  const thu = useCallback(() => setLai((n) => n + 1), []);
  // Đang hiện việc cũ trong lúc đọc việc mới thì không để bấm nhầm.
  if (loi) return <EmptyState trangThai="loi" tieuDeLoi="Không mở được việc này" loi={loi} onThuLai={thu} />;
  if (!du || du.viec.taskId !== taskId) return <EmptyState trangThai="dang-tai" />;

  const { viec } = du;
  const tom = viec.summary;
  const mo = tom.open;
  const trangThai = viec.status !== "pending" ? chuTrangThaiViec(viec.status, viec.type, viec.level?.returnTo) : null;
  const han = !trangThai ? chuHan(dong) : null;
  const tieuDe = trangThai
    ? viec.typeTitle
    : `${viec.typeTitle} ${viec.kind === "consult" ? "chờ bạn cho ý kiến" : "chờ bạn duyệt"}`;
  const moChungTu = mo ? () => onMo(mo.nav, mo.params as NavParams) : null;

  return (
    <div className="ht-doc">
      <div className="ht-doc__than">
        <div className="ht-doc__dau">
          <div className="ht-doc__ten">
            <h2>{tieuDe}</h2>
            {viec.number &&
              (moChungTu ? (
                <button type="button" className="ht-doc__ma" onClick={moChungTu}>{viec.number}</button>
              ) : (
                <span className="ht-doc__ma ht-doc__ma--chu">{viec.number}</span>
              ))}
            {tom.party && tom.party !== viec.submitter?.name && <span className="ht-doc__doitac">{tom.party}</span>}
          </div>
          {dong.amount !== null && <p className="ht-doc__tien">{money(dong.amount)}</p>}
        </div>
        {(han || trangThai || viec.delegatedFrom || viec.addedBy) && (
          <div className="ht-doc__nhan">
            {trangThai && <span className={`ht-chip ht-chip--${trangThai.sac}`}>{trangThai.chu}</span>}
            {han && (
              <span className={`ht-chip ht-chip--${dong.overdue ? "do" : "vang"}`}>
                <Clock size={12} aria-hidden="true" />
                {han}
              </span>
            )}
            {viec.delegatedFrom && <span className="ht-doc__ghi">Bạn duyệt thay {viec.delegatedFrom.name}</span>}
            {viec.addedBy && <span className="ht-doc__ghi">{viec.addedBy.name} thêm bạn vào duyệt</span>}
          </div>
        )}
        {du.vong && <DaiQuaAi o={oTuVong(du.vong, new Date(), viec.type)} />}
        {viec.comment && trangThai && (
          <dl className="ht-doc__kien">
            <dt>Ý kiến của bạn</dt>
            <dd>{viec.comment}</dd>
          </dl>
        )}
        <TomTatChungTu tom={tom} daNoi={[viec.typeTitle, dong.amount === null ? null : money(dong.amount)]} />
      </div>
      <ThanhQuyet
        token={token}
        viec={viec}
        dong={du.dong}
        coViecKe={coViecKe}
        onDuyet={onDuyet}
        onThayDoi={() => { thu(); onThayDoi(); }}
        truoc={
          moChungTu || onDoiDoc ? (
            <>
              {moChungTu && (
                <button
                  type="button"
                  className={`btn btn--secondary${viec.number ? " ht-doc__mo" : ""}`}
                  title="Mở chứng từ"
                  onClick={moChungTu}
                >
                  <ExternalLink size={16} aria-hidden="true" /><span className="ht-chu-mo">Mở chứng từ</span>
                </button>
              )}
              {onDoiDoc && <NutDoiDoc chuaDoc={!!dong.unread} onClick={onDoiDoc} />}
            </>
          ) : undefined
        }
      />
    </div>
  );
}

function NutDoiDoc({ chuaDoc, onClick }: { chuaDoc: boolean; onClick: () => void }) {
  const Hinh = chuaDoc ? MailOpen : Mail;
  return (
    <button type="button" className="btn btn--secondary" title={chuDoiDoc({ unread: chuaDoc })} onClick={onClick}>
      <Hinh size={16} aria-hidden="true" /><span className="ht-chu-doc">{chuDoiDoc({ unread: chuaDoc })}</span>
    </button>
  );
}

/** Tin kết quả duyệt (`services/duyet/thong_bao.py`): mở ra thấy chứng từ nào, bị trả thì ai trả và vì sao. */
const TIN_KET_QUA = new Set(["duyet_ket_qua", "duyet_ket_qua_duyet", "duyet_ket_qua_tra", "duyet_ket_qua_tu_choi"]);

/** Mã tin mới nhất trong một dòng gộp: lượt nó nói tới là lượt mới nhất. */
const tinMoiNhat = (ids: readonly string[]) =>
  String(Math.max(...ids.filter((i) => i.startsWith("moi:")).map((i) => Number(i.slice(4)))));

/** Dòng có chứng từ để đi thẳng tới (`timChungTu` sẽ tìm được đích), xét được ngay không cần gọi máy chủ. */
export function coDich(d: Dong): boolean {
  if (d.kind === "task") return true;
  if (d.event && TIN_KET_QUA.has(d.event)) return true;
  return !!d.target.kenh && navCuaKenh(d.target.kenh, d.target.params) !== null;
}

/** Màn và tham số của chứng từ mà một dòng nói tới; không có đích thì null. */
export async function timChungTu(token: string, d: Dong): Promise<{ nav: string; params: NavParams } | null> {
  let mo: { nav: string; params: Record<string, unknown> } | null = null;
  if (d.kind === "task") mo = (await duyetViecApi.chiTiet(token, d.taskId)).summary.open ?? null;
  else {
    if (d.event && TIN_KET_QUA.has(d.event)) mo = (await hopThuApi.chungTu(token, tinMoiNhat(d.noticeIds))).open;
    const nav = d.target.kenh ? navCuaKenh(d.target.kenh, d.target.params) : null;
    if (!mo && nav) mo = { nav, params: d.target.params };
  }
  return mo ? { nav: mo.nav, params: mo.params as NavParams } : null;
}

export function NganTin({ token, dong, onMo, onXoa, onDoiDoc }: {
  token: string; dong: DongTin; onMo: MoMan; onXoa: () => void; onDoiDoc: () => void;
}) {
  const nav = dong.target.kenh ? navCuaKenh(dong.target.kenh, dong.target.params) : null;
  const tinId = dong.event && TIN_KET_QUA.has(dong.event) ? tinMoiNhat(dong.noticeIds) : null;
  const [ct, setCt] = useState<{ tin: string; chung: ChungTuCuaTin; vong: VongTrenDuong | null } | null>(null);

  useEffect(() => {
    if (!tinId) return;
    let song = true;
    (async () => {
      const chung = await hopThuApi.chungTu(token, tinId);
      const duong = await hopThuApi.duongDi(token, chung.type, chung.recordId).catch(() => null);
      if (song) setCt({ tin: tinId, chung, vong: duong?.rounds.find((v) => v.runId === chung.runId) ?? null });
    })().catch(() => {
      // Chứng từ không còn: tin vẫn đọc được như một dòng chữ.
    });
    return () => { song = false; };
  }, [token, tinId]);

  const co = ct && ct.tin === tinId ? ct : null;
  const mo = co?.chung.open ?? null;
  return (
    <div className="ht-doc">
      <div className="ht-doc__than">
        <div className="ht-doc__ten">
          <span className="ht-doc__ghi">{tenNgay(dong.day)} lúc {gio(dong.at)}</span>
          <h2>{dong.title}</h2>
          {dong.sub && <span className="ht-doc__doitac">{dong.sub}</span>}
          {dong.count > 1 && <span className="ht-doc__ghi">Đã gửi {dong.count} lần trong ngày</span>}
        </div>
        {co?.vong && (
          <DaiTraLai duong={{ rounds: [co.vong], work: [], pending: [], next: [] }} dong={co.chung.lines}
            tuChoi={co.chung.type} />
        )}
      </div>
      <div className="ht-doc__day">
        <button type="button" className="btn btn--secondary" onClick={onXoa}>
          <Trash2 size={16} aria-hidden="true" />Xoá
        </button>
        <NutDoiDoc chuaDoc={dong.unread} onClick={onDoiDoc} />
        {mo && (
          <button type="button" className="btn btn--accent" onClick={() => onMo(mo.nav, mo.params as NavParams)}>
            <ExternalLink size={16} aria-hidden="true" />Mở chứng từ
          </button>
        )}
        {!mo && nav && (
          <button type="button" className="btn btn--accent" onClick={() => onMo(nav, dong.target.params as NavParams)}>
            <ExternalLink size={16} aria-hidden="true" />
            {dong.target.params.quyTrinhLoai ? "Mở Quy trình duyệt" : dong.target.params.workItem ? "Mở việc" : Object.keys(dong.target.params).length ? "Mở chứng từ" : "Mở trang liên quan"}
          </button>
        )}
      </div>
    </div>
  );
}
