// Điều kiện tự viết của một nhánh: mỗi điều kiện là một câu (trường, phép so, giá trị), đủ cả mới vào nhánh.
// Theo `components/condition-sentences.tsx` của qt-mold: ô giá trị đi theo loại trường, "trong khoảng" lưu
// thành một "từ" và một "đến" trên cùng trường.
import { useState } from "react";
import { Plus, Trash2, X } from "lucide-react";

import { duyetApi, type MucDanhMuc, type TruongLoai } from "../../../api/duyet";
import { ChonNgay } from "../../../components/ChonNgay";
import { Select } from "../../../components/Select";
import { GRAPH_LIMITS, type ConditionOp, type FlowCondition } from "../../../lib/so-do-duyet/index.ts";
import { docSoTien } from "../../../utils/docSoTien";
import { CongTac, useTai } from "../chung";
import { homNay, laDanhMuc, laNgay, laSo, tenPhep } from "./chu";
import { ChonNhieuNguoi } from "./NguonDuyet";
import type { NguCanh } from "./BangCauHinh";
import { OSo } from "./OSo";

type Phep = ConditionOp | "between";

interface Hang { dau: number; dai: 1 | 2; khoang: boolean }

/** "Từ" đứng liền trước "đến" trên cùng một trường thì hiện thành một dòng "trong khoảng". */
function cacHang(ds: readonly FlowCondition[]): Hang[] {
  const ra: Hang[] = [];
  for (let i = 0; i < ds.length; i += 1) {
    const khoang = ds[i]!.op === "gte" && ds[i + 1]?.op === "lte" && ds[i + 1]?.field === ds[i]!.field;
    ra.push({ dau: i, dai: khoang ? 2 : 1, khoang });
    if (khoang) i += 1;
  }
  return ra;
}

const coThuTu = (t: TruongLoai | undefined) => laSo(t) || laNgay(t);

function phepCua(t: TruongLoai | undefined): Phep[] {
  if (!t) return ["eq", "ne"];
  if (coThuTu(t)) return ["gt", "gte", "lt", "lte", "between", "eq", "ne", "empty", "notEmpty"];
  if (t.kind === "boolean") return ["eq"];
  if (t.ref === "unit") return ["eq", "ne", "within", "empty", "notEmpty"];
  if (t.ref === "user" || t.options || laDanhMuc(t)) return ["eq", "ne", "in", "empty", "notEmpty"];
  return ["eq", "ne", "empty", "notEmpty"];
}

const phepDau = (t: TruongLoai | undefined): ConditionOp => {
  const cac = phepCua(t);
  return (cac.includes("gt") ? "gt" : cac[0]) as ConditionOp;
};

/** Giá trị ban đầu để trống thật, người cấu hình phải chọn; riêng ngày lấy hôm nay, có/không lấy "Có". */
function giaTriDau(t: TruongLoai | undefined, op: ConditionOp): FlowCondition["value"] {
  if (op === "empty" || op === "notEmpty") return undefined;
  if (t?.kind === "boolean") return "true";
  if (op === "in") return [];
  return laNgay(t) ? homNay() : "";
}

const cau = (field: string, op: ConditionOp, value: FlowCondition["value"]): FlowCondition =>
  ({ field, op, ...(value !== undefined ? { value } : {}) });

const danhSach = (v: FlowCondition["value"]): string[] =>
  (Array.isArray(v) ? v : v === undefined || v === "" ? [] : [v]).map(String);

const GOI_Y_TIEN = [10e6, 50e6, 100e6, 500e6];

/** Ô số; số tiền thì đọc thành chữ, và khi đặt điều kiện có mốc bấm nhanh. */
export function OTien({ value, onChange, khoa, nhan, tien, goiY }: {
  value: number | string | undefined;
  onChange: (v: number | string) => void;
  khoa: boolean;
  nhan: string;
  tien: boolean;
  goiY?: boolean;
}) {
  const so = typeof value === "number" ? value : null;
  return (
    <div className="qtl__tien">
      <OSo nhan={nhan} khoa={khoa} value={so} onChange={(v) => onChange(v ?? "")} />
      {tien && so !== null && so > 0 && Number.isInteger(so) && <span className="qtl__phu">{docSoTien(so)}</span>}
      {tien && goiY && !khoa && (
        <div className="qtl__seg">
          {GOI_Y_TIEN.map((m) => (
            <button key={m} type="button" aria-pressed={so === m} className={`seg${so === m ? " is-active" : ""}`}
              onClick={() => onChange(m)}>{m / 1e6} triệu</button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Khách hàng, nhà cung cấp…: tìm ở máy chủ, cái đã chọn thành thẻ. */
export function ChonDanhMuc({ nc, truong, ids, nhieu, onDoi }: {
  nc: NguCanh;
  truong: TruongLoai;
  ids: string[];
  nhieu: boolean;
  onDoi: (ids: string[]) => void;
}) {
  const [tim, setTim] = useState("");
  const ds = useTai<MucDanhMuc[]>(`dm:${nc.loai}:${truong.name}:${tim}`,
    () => duyetApi.options(nc.token, nc.loai, truong.name, { search: tim }));
  const thay = ds.data ?? [];
  return (
    <div className="qtl__nguoi">
      {ids.map((id) => (
        <span key={id} className="qtl__nguoi-the">
          {nc.ten.danhMuc(truong.name, id)}
          {!nc.chiXem && (
            <button type="button" aria-label={`Bỏ ${nc.ten.danhMuc(truong.name, id)}`}
              onClick={() => onDoi(ids.filter((x) => x !== id))}><X size={14} /></button>
          )}
        </span>
      ))}
      {!nc.chiXem && (nhieu || !ids.length) && (
        <Select portal searchable onSearch={setTim} ariaLabel={truong.title} placeholder={`Chọn ${truong.title.toLocaleLowerCase("vi")}`}
          value="" options={thay.filter((m) => !ids.includes(m.id)).map((m) => ({ value: m.id, label: m.name }))}
          onChange={(id) => {
            const m = thay.find((x) => x.id === id);
            if (m) nc.nhoMuc(truong.name, m.id, m.name);
            onDoi(nhieu ? [...ids, id] : [id]);
          }} />
      )}
    </div>
  );
}

export function DieuKien({ ds, nc, onDoi }: {
  ds: readonly FlowCondition[];
  nc: NguCanh;
  onDoi: (ds: FlowCondition[]) => void;
}) {
  const { truong, chiXem } = nc;
  const them = () => {
    const t = truong.find((x) => !ds.some((c) => c.field === x.name)) ?? truong[0]!;
    const op = phepDau(t);
    onDoi([...ds, cau(t.name, op, giaTriDau(t, op))]);
  };
  return (
    <div className="qtl__dk">
      {!ds.length && <p className="qtl__phu">Chưa có điều kiện, nhánh này nhận tất cả.</p>}
      {cacHang(ds).map((h) => {
        const c = ds[h.dau]!;
        const tren = h.khoang ? ds[h.dau + 1] : undefined;
        const t = truong.find((x) => x.name === c.field);
        const phep: Phep = h.khoang ? "between" : c.op;
        const thay = (...moi: FlowCondition[]) => onDoi([...ds.slice(0, h.dau), ...moi, ...ds.slice(h.dau + h.dai)]);
        const doiGiaTri = (v: FlowCondition["value"]) => thay(cau(c.field, c.op, v));
        const doiPhep = (op: Phep) => {
          if (op === "between") {
            const tu = Array.isArray(c.value) ? "" : c.value ?? "";
            thay(cau(c.field, "gte", tu), cau(c.field, "lte", laNgay(t) ? homNay() : ""));
            return;
          }
          let value: FlowCondition["value"];
          if (op === "empty" || op === "notEmpty") value = undefined;
          else if (op === "in") value = danhSach(c.value);
          else if (c.value === undefined) value = giaTriDau(t, op);
          else value = Array.isArray(c.value) ? c.value[0] ?? "" : c.value;
          thay(cau(c.field, op, value));
        };
        const moc = (o: FlowCondition, nhan: string, doi: (v: number | string) => void) => (laNgay(t)
          ? <ChonNgay required disabled={chiXem} aria-label={nhan} value={String(o.value ?? "")} onChange={doi} />
          : <OTien nhan={nhan} khoa={chiXem} tien={Boolean(t?.money)} goiY={!h.khoang}
              value={o.value as number | string | undefined} onChange={doi} />);

        let oGiaTri = null;
        if (phep !== "empty" && phep !== "notEmpty") {
          if (tren) {
            oGiaTri = (
              <div className="qtl__khoang">
                {moc(c, "Từ", (v) => thay(cau(c.field, "gte", v), tren))}
                <span className="qtl__phu">đến</span>
                {moc(tren, "Đến", (v) => thay(c, cau(c.field, "lte", v)))}
              </div>
            );
          } else if (t?.kind === "boolean") {
            const co = String(c.value) !== "false";
            oGiaTri = <CongTac khoa={chiXem} nhan={co ? "Có" : "Không"} bat={co} onDoi={(v) => doiGiaTri(String(v))} />;
          } else if (t?.ref === "user") {
            oGiaTri = <ChonNhieuNguoi nc={nc} ids={danhSach(c.value)}
              onDoi={(v) => doiGiaTri(c.op === "in" ? v : v.at(-1) ?? "")} />;
          } else if (t?.ref === "unit") {
            oGiaTri = <Select portal searchable disabled={chiXem} ariaLabel="Phòng" placeholder="Chọn phòng" value={String(c.value ?? "")}
              onChange={doiGiaTri} options={nc.phong.map((p) => ({ value: p.id, label: p.name }))} />;
          } else if (t && laDanhMuc(t)) {
            oGiaTri = <ChonDanhMuc nc={nc} truong={t} ids={danhSach(c.value)} nhieu={c.op === "in"}
              onDoi={(v) => doiGiaTri(c.op === "in" ? v : v[0] ?? "")} />;
          } else if (t?.options && c.op === "in") {
            const chon = danhSach(c.value);
            oGiaTri = (
              <div className="qtl__seg">
                {t.options.map((o) => {
                  const bat = chon.includes(o.value);
                  return (
                    <button key={o.value} type="button" disabled={chiXem} aria-pressed={bat} className={`seg${bat ? " is-active" : ""}`}
                      onClick={() => doiGiaTri(bat ? chon.filter((v) => v !== o.value) : [...chon, o.value])}>{o.title}</button>
                  );
                })}
              </div>
            );
          } else if (t?.options) {
            oGiaTri = <Select portal disabled={chiXem} ariaLabel="Giá trị" placeholder="Chọn giá trị" value={String(c.value ?? "")}
              onChange={doiGiaTri} options={t.options.map((o) => ({ value: o.value, label: o.title }))} />;
          } else if (coThuTu(t)) {
            oGiaTri = moc(c, "Giá trị", doiGiaTri);
          } else {
            oGiaTri = <input className="input" aria-label="Giá trị" disabled={chiXem} value={String(c.value ?? "")}
              onChange={(e) => doiGiaTri(e.target.value)} />;
          }
        }
        const cacPhep = phepCua(t);
        return (
          <div key={h.dau} className="qtl__dk-dong">
            {h.dau > 0 && <span className="qtl__va">và</span>}
            <div className="qtl__dk-hang">
              <Select portal searchable={truong.length > 8} disabled={chiXem} ariaLabel="Trường" value={c.field}
                options={truong.map((x) => ({ value: x.name, label: x.title }))}
                onChange={(field) => {
                  const moi = truong.find((x) => x.name === field);
                  const op = phepDau(moi);
                  thay(cau(field, op, giaTriDau(moi, op)));
                }} />
              {!chiXem && (
                <button type="button" className="qtl__nut-icon" aria-label="Bỏ điều kiện này" onClick={() => thay()}>
                  <Trash2 size={16} />
                </button>
              )}
            </div>
            <div className="qtl__dk-gia">
              {t?.kind !== "boolean" && (
                <Select portal disabled={chiXem} ariaLabel="Phép so" value={phep}
                  options={(cacPhep.includes(phep) ? cacPhep : [...cacPhep, phep]).map((op) => ({ value: op, label: tenPhep(op, t) }))}
                  onChange={doiPhep} />
              )}
              {oGiaTri}
            </div>
          </div>
        );
      })}
      {!chiXem && ds.length < GRAPH_LIMITS.conditions && truong.length > 0 && (
        <button type="button" className="qtl__nut-chu" onClick={them}><Plus size={15} />Thêm điều kiện</button>
      )}
    </div>
  );
}
