// Ngăn của một dòng "Tôi đã gửi": đơn đã qua ai, bị trả thì vì sao, mở chứng từ.
import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";

import type { VongTrenDuong } from "../../api/duyet";
import { hopThuApi, type ChungTuCuaTin, type DongBang } from "../../api/hopThu";
import type { NavParams } from "../../components/AppShell";
import { DaiQuaAi, oTuVong } from "../../components/duyet/DaiQuaAi";
import { DaiTraLai } from "../../components/duyet/DaiTraLai";
import { chuQuyet } from "../../components/duyet/duongDi";
import { EmptyState } from "../../components/EmptyState";
import { ChipTT } from "../../components/LuoiDs";
import { money } from "../../utils/format";
import { TINH_TRANG_GUI } from "./chu";

export function NganGui({ token, dong, onMo }: {
  token: string;
  dong: DongBang;
  onMo: (nav: string, params?: NavParams) => void;
}) {
  const [du, setDu] = useState<{ chung: ChungTuCuaTin; vong: VongTrenDuong | null } | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [lan, setLan] = useState(0);

  useEffect(() => {
    let song = true;
    setLoi(null);
    (async () => {
      const chung = await hopThuApi.chungTuDaGui(token, dong.runId!);
      const duong = await hopThuApi.duongDi(token, chung.type, chung.recordId).catch(() => null);
      if (song) setDu({ chung, vong: duong?.rounds.find((v) => v.runId === chung.runId) ?? null });
    })().catch((e: unknown) => {
      if (song) setLoi(e instanceof Error ? e.message : "Không mở được đơn này.");
    });
    return () => { song = false; };
  }, [token, dong.runId, dong.status, lan]);

  if (loi) return <EmptyState trangThai="loi" tieuDeLoi="Không mở được đơn này" loi={loi} onThuLai={() => setLan(lan + 1)} />;
  if (!du) return <EmptyState trangThai="dang-tai" />;
  const mo = du.chung.open;
  const facts = du.chung.facts ?? [];
  const tt = TINH_TRANG_GUI[dong.status];
  // Đơn xin hủy bị từ chối nghĩa là đơn gốc còn nguyên.
  const chuTT = dong.status === "rejected" ? (chuQuyet(dong.type).tuChoi ?? tt?.chu) : tt?.chu;

  return (
    <div className="ht-doc">
      <div className="ht-doc__than">
        <div className="ht-doc__dau">
          <div className="ht-doc__ten">
            <h2>{dong.typeTitle}</h2>
            {tt && <span><ChipTT mau={tt.mau}>{chuTT}</ChipTT></span>}
            <span className="ht-doc__ma ht-doc__ma--chu">{dong.number}</span>
            {dong.party && dong.party !== dong.submitter?.name && <span className="ht-doc__doitac">{dong.party}</span>}
          </div>
          {dong.amount !== null && <p className="ht-doc__tien">{money(dong.amount)}</p>}
        </div>
        {du.vong && (
          <DaiTraLai duong={{ rounds: [du.vong], work: [], pending: [], next: [] }} dong={du.chung.lines}
            tuChoi={dong.type} />
        )}
        {du.vong && <DaiQuaAi o={oTuVong(du.vong, new Date(), dong.type)} />}
        {facts.length > 0 && (
          <dl className="ht-doc__dukien">
            {facts.map((f) => (
              <div key={f.label}>
                <dt>{f.label}</dt>
                <dd className={f.tone ? `is-${f.tone}` : undefined}>{f.value}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
      {mo && (
        <div className="ht-doc__day">
          <button type="button" className="btn btn--accent" onClick={() => onMo(mo.nav, mo.params as NavParams)}>
            <ExternalLink size={16} aria-hidden="true" />Mở chứng từ
          </button>
        </div>
      )}
    </div>
  );
}
