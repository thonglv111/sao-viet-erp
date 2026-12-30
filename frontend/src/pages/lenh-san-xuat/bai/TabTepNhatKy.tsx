// Tệp đính kèm và nhật ký ở trang bài: mỗi lệnh một thẻ, ghi rõ của ai.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import {
  ApiError, api, type BaiGhep2Activity, type LsxActivity, type LsxDetail, type LsxDinhKem,
} from "../../../api/client";
import { lsxGhepApi } from "../../../api/lsxGhep";
import { DinhKemTep } from "../../../components/DinhKemTep";
import { EmptyState } from "../../../components/EmptyState";
import { Timeline } from "../../../components/Timeline";
import { ngayGio } from "../../keHoachSxShared";
import { DINH_KEM_MAX_BYTES } from "../../LsxDetailView";

/** Đầu thẻ của một lệnh trong bài: mã bấm được, kèm tên. */
export function DauLenh({ lenh, mau, onMo }: { lenh: LsxDetail; mau?: string; onMo: (id: number) => void }) {
  return (
    <div className="gb-khoi">
      {mau && <i style={{ background: mau }} />}
      <button type="button" className="khsx-xlink" onClick={() => onMo(lenh.id)}>{lenh.ma}</button>
      <span className="gb-khoi__ten">{lenh.ten}</span>
    </div>
  );
}

function The({ dau, children }: { dau: ReactNode; children: ReactNode }) {
  return (
    <div className="khsx-spec__card">
      <div className="khsx-spec__card-head">{dau}</div>
      <div className="khsx-spec__card-body">{children}</div>
    </div>
  );
}

export function TepCuaLenh({ lenh, token, canEdit, tick, onMo }: {
  lenh: LsxDetail; token: string; canEdit: boolean; tick: number; onMo: (id: number) => void;
}) {
  const [tep, setTep] = useState<LsxDinhKem[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const luot = useRef(0);
  const nap = useCallback(() => {
    const l = ++luot.current;
    setLoi(null);
    api.lsx.dinhKem(token, lenh.id)
      .then((r) => { if (l === luot.current) setTep(r.items); })
      .catch((e: unknown) => {
        if (l === luot.current) setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách tệp");
      });
  }, [token, lenh.id]);
  useEffect(() => nap(), [nap, tick]);
  return (
    <The dau={<DauLenh lenh={lenh} onMo={onMo} />}>
      <DinhKemTep
        items={tep}
        loiNap={loi}
        onNapLai={nap}
        canEdit={canEdit}
        maxBytes={DINH_KEM_MAX_BYTES}
        taiLen={async (file) => {
          const moi = await api.lsx.taiDinhKem(token, lenh.id, file);
          setTep((ds) => [moi, ...(ds ?? []).filter((x) => x.id !== moi.id)]);
        }}
        xoa={async (t) => {
          await api.lsx.xoaDinhKem(token, lenh.id, t.id);
          setTep((ds) => (ds ?? []).filter((x) => x.id !== t.id));
        }}
      />
    </The>
  );
}

const dangTai = <EmptyState trangThai="dang-tai" inline nhanTai="Đang tải nhật ký" />;

export function NhatKyBai({ baiId, ma, lenhs, token, onMo }: {
  baiId: number; ma: string; lenhs: LsxDetail[]; token: string; onMo: (id: number) => void;
}) {
  const [bai, setBai] = useState<BaiGhep2Activity[] | null>(null);
  useEffect(() => {
    lsxGhepApi.nhatKy(token, baiId).then((r) => setBai(r.items)).catch(() => setBai([]));
  }, [token, baiId, lenhs]);
  return (
    <>
      <The dau={<h4 className="khsx-spec__title">Bài {ma}</h4>}>
        {bai === null ? dangTai : (
          <Timeline
            emptyText="Chưa có hoạt động."
            items={bai.map((a) => ({ title: a.detail || a.action, meta: metaNhatKy(a.actor, a.at) }))}
          />
        )}
      </The>
      {lenhs.map((l) => <NhatKyLenh key={l.id} lenh={l} maBai={ma} token={token} onMo={onMo} />)}
    </>
  );
}

function NhatKyLenh({ lenh, maBai, token, onMo }: { lenh: LsxDetail; maBai: string; token: string; onMo: (id: number) => void }) {
  const [ds, setDs] = useState<LsxActivity[] | null>(null);
  useEffect(() => {
    api.lsx.activity(token, lenh.id).then((r) => setDs(r.items)).catch(() => setDs([]));
  }, [token, lenh]);
  return (
    <The dau={<DauLenh lenh={lenh} onMo={onMo} />}>
      {ds === null ? dangTai : (
        <Timeline
          emptyText="Chưa có hoạt động."
          // Việc của bài đã nằm ở thẻ trên, không kể lại ở từng lệnh.
          items={ds.filter((a) => !a.tieu_de.includes(maBai)).map((a) => ({
            title: a.tieu_de,
            tags: a.buoc ? [a.buoc, ...a.the] : a.the,
            meta: metaNhatKy(a.actor_name, a.at),
            tone: a.tone ?? undefined,
          }))}
        />
      )}
    </The>
  );
}

const metaNhatKy = (ai: string | null, luc: string | null) =>
  [ai, luc && `lúc ${ngayGio(luc)}`].filter(Boolean).join(" ");
