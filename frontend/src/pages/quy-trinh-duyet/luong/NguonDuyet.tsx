// Chọn "Người duyệt": một ô chọn các kiểu hay dùng, kiểu nào cần thêm gì thì hiện ngay dưới; kiểu hiếm
// nằm trong "Khác". Theo `approver-field.tsx` của qt-mold, thêm "chỉ người quản lý phòng của đơn" và
// "người đứng tên được tự duyệt".
import { useState } from "react";
import { X } from "lucide-react";

import { duyetApi, type NguoiChon } from "../../../api/duyet";
import { Select } from "../../../components/Select";
import type { ApproverSource } from "../../../lib/so-do-duyet/index.ts";
import { CongTac, useTai } from "../chung";
import { HaiLua, TruongBang, type NguCanh } from "./BangCauHinh";
import { phamVi } from "./chu";
import { OSo } from "./OSo";

/** Chọn nhiều người: tên đã chọn thành thẻ, thêm bằng ô tìm. */
export function ChonNhieuNguoi({ nc, ids, onDoi }: { nc: NguCanh; ids: readonly string[]; onDoi: (ids: string[]) => void }) {
  const [tim, setTim] = useState("");
  const ds = useTai<NguoiChon[]>(`nguoi:${tim}`, () => duyetApi.users(nc.token, tim));
  const danh = ds.data ?? [];
  return (
    <div className="qtl__nguoi">
      {ids.map((id) => (
        <span key={id} className="qtl__nguoi-the">
          {nc.ten.nguoi(id)}
          {!nc.chiXem && (
            <button type="button" aria-label={`Bỏ ${nc.ten.nguoi(id)}`} onClick={() => onDoi(ids.filter((x) => x !== id))}>
              <X size={14} />
            </button>
          )}
        </span>
      ))}
      {!nc.chiXem && ids.length < 50 && (
        <Select portal searchable onSearch={setTim} ariaLabel="Thêm người" placeholder="Thêm người" value=""
          options={danh.filter((n) => !ids.includes(n.id)).map((n) => ({ value: n.id, label: n.name, sub: n.unit ?? undefined }))}
          onChange={(id) => {
            const n = danh.find((x) => x.id === id);
            if (n) nc.nhoNguoi(n.id, n.name);
            onDoi([...ids, id]);
          }} />
      )}
    </div>
  );
}

const PHAM_VI = [
  { value: "all", label: "Mọi phòng", giai: "Người giữ vai ở phòng nào cũng duyệt được." },
  { value: "unit", label: "Phòng họ quản lý", giai: "Người giữ vai ở phòng của đơn hoặc phòng cấp trên mới duyệt." },
  { value: "ownUnit", label: "Đúng phòng mình", giai: "Chỉ người giữ vai ở đúng phòng của đơn, không tính phòng cấp trên hay cấp dưới." },
] as const;

type Kieu = "head1" | "up1" | "up2" | "role" | "user" | "field" | "other";

const TEN_KIEU: Record<Kieu, string> = {
  head1: "Trưởng đơn vị của người đứng tên",
  up1: "Cấp trên của trưởng đơn vị",
  up2: "Cấp trên nữa",
  role: "Người giữ vai trò",
  user: "Người cụ thể",
  field: "Người ghi trên chứng từ",
  other: "Khác",
};

function kieuCua(s: ApproverSource): Kieu {
  if (s.alsoRole !== undefined) return "other";
  if (s.kind === "head") return s.level === 1 ? "head1" : s.level === 2 ? "up1" : s.level === 3 ? "up2" : "other";
  if (s.kind === "role" || s.kind === "user" || s.kind === "field") return s.kind;
  return "other";
}

/** Đổi kiểu thì giữ nguyên ô "tự duyệt" đã chọn. */
function nguonMoi(kieu: Kieu, cu: ApproverSource): ApproverSource {
  const giu = cu.allowSelf ? { allowSelf: true } : {};
  switch (kieu) {
    case "head1": return { kind: "head", level: 1, ...giu };
    case "up1": return { kind: "head", level: 2, ...giu };
    case "up2": return { kind: "head", level: 3, ...giu };
    case "role": return { kind: "role", role: "", ...giu };
    case "user": return { kind: "user", userIds: [], ...giu };
    case "field": return { kind: "field", field: "", ...giu };
    case "other": return { kind: "headChain", ...giu };
  }
}

export function NguonDuyet({ nguon, nc, onDoi }: { nguon: ApproverSource; nc: NguCanh; onDoi: (s: ApproverSource) => void }) {
  const kieu = kieuCua(nguon);
  const pv = nguon.kind === "role" ? phamVi(nguon.scope) : null;
  const nguoiTrenPhieu = nc.truong.filter((t) => t.ref === "user");
  // Gom theo phòng, đúng thứ tự cây phòng; tìm được cả theo tên phòng.
  const thu = (ten?: string | null) => { const i = nc.phong.findIndex((p) => p.name === ten); return i < 0 ? nc.phong.length : i; };
  const vai = Object.entries(nc.giu)
    .sort(([, a], [, b]) => thu(a.unit) - thu(b.unit) || a.name.localeCompare(b.name, "vi"))
    .map(([id, v]) => ({ value: id, label: v.unit ? `${v.name} (${v.unit})` : v.name, group: v.unit ?? "Không thuộc phòng nào" }));
  const chon = (Object.keys(TEN_KIEU) as Kieu[]).filter((k) => k !== "field" || nguoiTrenPhieu.length > 0);
  return (
    <div className="qtl__nguon">
      <Select portal disabled={nc.chiXem} ariaLabel="Người duyệt" value={kieu}
        options={chon.map((k) => ({ value: k, label: TEN_KIEU[k] }))}
        onChange={(k) => { if (k !== kieu) onDoi(nguonMoi(k, nguon)); }} />
      {kieu === "other" && (
        <TruongBang nhan="Nguồn">
          <Select portal disabled={nc.chiXem} ariaLabel="Nguồn" value={nguon.kind}
            options={[
              ...(nguon.kind === "head" ? [{ value: "head" as const, label: `Trưởng đơn vị bậc ${nguon.level}` }] : []),
              { value: "headChain" as const, label: "Lần lượt các trưởng đơn vị" },
              { value: "unitHead" as const, label: "Trưởng một đơn vị cố định" },
              { value: "role" as const, label: "Người giữ vai trò" },
            ]}
            onChange={(k) => {
              if (k === nguon.kind) return;
              onDoi(k === "unitHead" ? { kind: "unitHead", unitId: "" }
                : k === "role" ? { kind: "role", role: "", alsoRole: "" } : { kind: "headChain" });
            }} />
        </TruongBang>
      )}
      {nguon.kind === "headChain" && (
        <>
          <div className="qtl__truong">
            <span>Số bậc đi lên</span>
            <OSo nhan="Số bậc đi lên" khoa={nc.chiXem} value={nguon.levels ?? null}
              onChange={(v) => {
                const { levels: _bo, ...con } = nguon;
                onDoi(v === null ? con : { ...con, levels: v });
              }} />
          </div>
          <div className="qtl__truong">
            <span>Dừng ở đơn vị</span>
            <Select portal searchable disabled={nc.chiXem} ariaLabel="Dừng ở đơn vị" value={nguon.stopAt ?? ""}
              options={[{ value: "", label: "Đi tới cấp cao nhất" }, ...nc.phong.map((p) => ({ value: p.id, label: p.name }))]}
              onChange={(v) => {
                const { stopAt: _bo, ...con } = nguon;
                onDoi(v ? { ...con, stopAt: v } : con);
              }} />
          </div>
        </>
      )}
      {nguon.kind === "unitHead" && (
        <Select portal searchable disabled={nc.chiXem} ariaLabel="Đơn vị" placeholder="Chọn đơn vị" value={nguon.unitId}
          options={nc.phong.map((p) => ({ value: p.id, label: p.name, sub: p.headName ?? "Chưa khai trưởng" }))}
          onChange={(v) => onDoi({ ...nguon, unitId: v })} />
      )}
      {nguon.kind === "role" && (
        <>
          <Select portal searchable disabled={nc.chiXem} ariaLabel="Vai trò" placeholder="Chọn vai trò" value={nguon.role}
            options={vai} onChange={(role) => onDoi({ ...nguon, role })} />
          <TruongBang nhan="Duyệt đơn của">
            <HaiLua<string> doc nhan="Duyệt đơn của" khoa={nc.chiXem} value={pv ?? ""} ds={PHAM_VI}
              onDoi={(v) => {
                const { scope: _bo, ...con } = nguon;
                onDoi(v === "unit" || v === "ownUnit" ? { ...con, scope: v } : con);
              }} />
            <span className="qtl__phu">
              {PHAM_VI.find((x) => x.value === pv)?.giai
                ?? "Phạm vi đang lưu màn này chưa nhận ra, được giữ nguyên tới khi bạn chọn một trong ba."}
            </span>
          </TruongBang>
        </>
      )}
      {nguon.kind === "user" && <ChonNhieuNguoi nc={nc} ids={nguon.userIds} onDoi={(userIds) => onDoi({ ...nguon, userIds })} />}
      {nguon.kind === "field" && (
        <Select portal disabled={nc.chiXem} ariaLabel="Ô trên chứng từ" placeholder="Chọn ô trên chứng từ" value={nguon.field}
          options={nguoiTrenPhieu.map((t) => ({ value: t.name, label: t.title }))}
          onChange={(field) => onDoi({ ...nguon, field })} />
      )}
      {kieu === "other" && (
        <TruongBang nhan="Chỉ người đồng thời giữ vai trò">
          <Select portal searchable disabled={nc.chiXem} ariaLabel="Chỉ người đồng thời giữ vai trò" value={nguon.alsoRole ?? ""}
            options={[{ value: "", label: "Bất kỳ vai trò nào" }, ...vai]}
            onChange={(v) => {
              const { alsoRole: _bo, ...con } = nguon;
              onDoi((v ? { ...con, alsoRole: v } : con) as ApproverSource);
            }} />
          <span className="qtl__phu">Không bắt buộc.</span>
        </TruongBang>
      )}
      <CongTac khoa={nc.chiXem} nhan="Cho duyệt chứng từ của chính mình" bat={Boolean(nguon.allowSelf)}
        onDoi={(v) => {
          const { allowSelf: _bo, ...con } = nguon;
          onDoi((v ? { ...con, allowSelf: true } : con) as ApproverSource);
        }} />
    </div>
  );
}
