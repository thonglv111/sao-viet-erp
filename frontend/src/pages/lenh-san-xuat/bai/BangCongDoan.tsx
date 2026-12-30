// Bảng Công đoạn của bài: mỗi lệnh một cột, bước làm chung trải ngang. Tick "Làm chung" là chung từ In
// tới hết bước đó. Hộp sửa và ngăn bước dùng lại của bước chung và của bảng công đoạn lệnh.
import { useCallback, useMemo, useRef, useState } from "react";
import type {
  BaiGhepSoDo, BaiGhepSoDoBuocChung, KhuonChonDuoc, LsxDetail,
} from "../../../api/client";
import type { BaiTrongLenh } from "../../../api/lsxGhep";
import { mauNhanh } from "../../../components/BaiGhepDagCanvas";
import { ChipKhuon, chipKhuonTuDs } from "../../../components/ChipBuoc";
import { Icon } from "../../../components/Icons";
import { num } from "../../keHoachSxShared";
import { toEdit, type EditRow, type SoBai } from "../../lsxBuoc";
import { NutKhuon, dvNhan, type HopBuocLenh } from "../../LsxRoutingTable";
import type { DanhMucBuoc } from "../danhMucBuoc";
import { gopHang, type HangCongDoan } from "./bai";
import { HopBuocChung, khuonCuaBuoc, type HopMo } from "./HopBuocChung";
import { KhoiBuocLenh, type NhapLenh } from "./KhoiBuocLenh";
import { nhapTuBuoc, type NhapBuoc } from "./nhapBuoc";

const MA_CHUAN_BI = new Set(["CGC", "TGI", "TS"]);
const KHONG_SO: Record<string, SoBai> = {};

export function BangCongDoan({
  token, baiId, d, sd, daLuu, lenhs, danhMuc, canSua, du, nBuoc, suaBuoc, moChung, setMoChung,
  moRieng, onDaMoRieng, onNhap, onKhuonMoi, onTach, lanVe, mocDangTinh,
}: {
  token: string;
  baiId: number;
  /** Bản đang hiện: kết quả tính thử khi đang sửa được, còn lại là bản đã lưu. */
  d: BaiTrongLenh;
  sd: BaiGhepSoDo;
  /** step_key các bước chung đã ghi ở máy chủ: bước chỉ có ở bản tính thử thì chưa khai được. */
  daLuu: Set<string>;
  lenhs: LsxDetail[];
  danhMuc: DanhMucBuoc;
  canSua: boolean;
  /** Đủ số con thì mới có số lượng. */
  du: boolean;
  /** Đang tính thử: mốc làm chung vừa chọn, để ô tick đổi ngay không chờ máy chủ. */
  mocDangTinh: number | null;
  nBuoc: Record<string, NhapBuoc>;
  suaBuoc: (key: string, p: Partial<NhapBuoc>) => void;
  moChung: string | null;
  setMoChung: (key: string | null) => void;
  moRieng: { lsxId: number; id: number; lan: number } | null;
  onDaMoRieng: () => void;
  onNhap: (lsxId: number, v: NhapLenh | null) => void;
  onKhuonMoi: (lsxId: number, buocId: number, khuon: KhuonChonDuoc) => void;
  /** Tick (`true`) hay bỏ tick bước thứ `viTri` của đoạn làm chung. */
  onTach: (viTri: number, tick: boolean) => void;
  lanVe: number;
}) {
  const [rows, setRows] = useState<Record<number, EditRow[]>>({});
  const hop = useRef<Record<number, HopBuocLenh | null>>({});
  const onRows = useCallback((id: number, ds: EditRow[]) => setRows((cu) => ({ ...cu, [id]: ds })), []);
  const onHop = useCallback((id: number, h: HopBuocLenh | null) => { hop.current[id] = h; }, []);
  const [oMo, setOMo] = useState<HopMo | null>(null);
  const [khuon, setKhuon] = useState<Record<string, KhuonChonDuoc[] | "loi">>({});

  // Cột theo đúng thứ tự thành viên của bài, cùng màu với bảng quy cách.
  const maCd = new Map((danhMuc.congDoanRefs ?? []).map((c) => [c.id, c.ma ?? ""]));
  const cot = d.thanh_vien.flatMap((t, i) => {
    const l = lenhs.find((x) => x.id === t.lsx_id);
    if (!l) return [];
    // Cắt cuộn, tề giấy của lệnh trong bài là do bài quyết: bản tính thử đã bỏ thì thôi vẽ.
    const con = new Set(sd.nhanh.find((n) => n.lsx_id === l.id)?.buoc.map((b) => b.step_key));
    const daCo = new Set(l.cong_doans.map((c) => c.step_key));
    const buoc = (rows[l.id] ?? l.cong_doans.map(toEdit)).filter((r) => !(
      ["CGC", "TGI"].includes(maCd.get(r.cong_doan_id ?? 0) ?? "") && daCo.has(r.key) && !con.has(r.key)));
    return [{ l, mau: mauNhanh(i), buoc }];
  });
  const hang = gopHang(
    cot.map((c) => ({ lsxId: c.l.id, buoc: c.buoc.map((r) => ({ key: r.key, congDoanId: r.cong_doan_id })) })),
    sd.gop,
  );
  const tenCd = new Map((danhMuc.congDoanRefs ?? []).map((c) => [c.id, c.ten]));
  const soNode = new Map(sd.nhanh.flatMap((n) => n.buoc.map((b) => [b.step_key, b] as const)));
  const doan = d.doan_chung;
  // Số cho ngăn bước riêng: đúng số ô bảng đang ghi (tính thử khi đang gõ). Chưa có thì vắng.
  const soTheoLenh = useMemo(() => new Map(sd.nhanh.map((nh) => [nh.lsx_id, Object.fromEntries(
    nh.buoc.flatMap((b) => du && b.so_luong_vao != null && b.so_luong_ra != null && b.so_luong_vao > 0
      ? [[b.step_key, { vao: b.so_luong_vao, ra: b.so_luong_ra }]] : []),
  ) as Record<string, SoBai>])), [sd, du]);
  const iRaCon = doan.findIndex((x) => x.ra_con);
  const tickToi = iRaCon < 0 ? doan.length - 1 : iRaCon;
  const iMoc = doan.findIndex((x) => x.cong_doan_id === mocDangTinh);

  const deLen = (id: number): NonNullable<LsxDetail["bai_ghep"]>["buoc_bi_de"] => Object.fromEntries(
    sd.gop.flatMap((g) => g.thanh_vien.filter((t) => t.lsx_id === id).map((t) => [t.lsx_step_key, {
      gop_step_key: g.step_key, ten: g.ten, to_ten: g.to_ten, may_ten: g.may_ten,
      so_luong_vao: g.so_luong_vao, so_luong_ra: g.so_luong_ra, hao_hut: g.hao_hut,
    }])));

  // Ô chỉ ghi số RA cho gọn cột; bước đổi đơn vị thì rê chuột thấy cả số vào.
  const soLuong = (vao: number, ra: number, dvVao: string | null, dvRa: string | null) => (
    <span className="khsx-num" title={vao === ra && dvVao === dvRa ? undefined : `Vào ${num(vao)} ${dvNhan(dvVao)}`}>
      {num(ra)} {dvNhan(dvRa)}
    </span>
  );
  const cua = (g: BaiGhepSoDoBuocChung) => nBuoc[g.step_key] ?? nhapTuBuoc(g);
  const tenBoPhan = (g: BaiGhepSoDoBuocChung) => {
    const n = cua(g);
    return g.bo_phan_chon?.find((b) => b.id === n.department_id)?.ten
      ?? (n.department_id === g.department_id ? g.to_ten : null);
  };
  const boPhanLenh = (r: EditRow) => r.bo_phan_chon?.find((b) => b.id === r.department_id)?.ten ?? r.department_ten;

  function oChung(g: BaiGhepSoDoBuocChung, soLenh: number) {
    const n = cua(g);
    const luu = daLuu.has(g.step_key);
    const sua = canSua && luu;
    const khuonChon = n.khuon_be_ids
      .map((id) => khuonCuaBuoc(khuon, g).find((k) => k.id === id))
      .filter((k): k is KhuonChonDuoc => !!k);
    const thieuBp = g.loai_buoc !== "thue_ngoai" && !n.department_id;
    const moHop = (kieu: HopMo["kieu"], el: HTMLElement) => setOMo({ key: g.step_key, kieu, el, truoc: n });
    return (
      <span className="bi-hang">
        <button type="button" id={`gb-buoc-${g.step_key}`} className="khsx-rt__o bi-nho" disabled={!luu}
          onClick={() => setMoChung(g.step_key)}>
          Chạy một lần cho {soLenh} lệnh
        </button>
        {du && g.tren_giay && g.so_luong_vao > 0 && (
          soLuong(g.so_luong_vao, g.so_luong_ra, g.don_vi_vao, g.don_vi_ra)
        )}
        {g.loai_buoc === "thue_ngoai" && <span className="khsx-rt__chip khsx-rt__chip--ngoai">Gia công ngoài</span>}
        {thieuBp && (sua ? (
          <button type="button" id={`gb-bp-${g.step_key}`} className="bi-thieu"
            onClick={(e) => moHop("bp", e.currentTarget)}>
            Chọn bộ phận
          </button>
        ) : <span id={`gb-bp-${g.step_key}`} tabIndex={-1} className="khsx-muted">chưa có bộ phận</span>)}
        {g.requires_tooling && (sua ? (
          <span id={`gb-kh-${g.step_key}`}>
            <NutKhuon ds={khuonChon} buoc={g.ten} onMo={(e) => moHop("khuon", e.currentTarget)} />
          </span>
        ) : luu ? <ChipKhuon can_khuon khuon={chipKhuonTuDs(khuonChon)} /> : null)}
        {!luu && canSua && g.requires_tooling && (
          <span id={`gb-kh-${g.step_key}`} tabIndex={-1} className="khsx-muted">Lưu thay đổi rồi chọn khuôn</span>
        )}
        {n.vat_tus.length > 0 && (
          <button type="button" className="khsx-rt__vt" title={n.vat_tus.map((v) => v.ten).join("\n")}
            disabled={!luu} onClick={() => setMoChung(g.step_key)}>
            {n.vat_tus.length} vật tư
          </button>
        )}
        {luu && (canSua || n.ghi_chu) && (
          <button type="button" className={`khsx-rt__btn khsx-rt__ghi${n.ghi_chu ? " is-co" : ""}`}
            aria-label={n.ghi_chu ? `Ghi chú của ${g.ten}: ${n.ghi_chu}` : `Thêm ghi chú cho ${g.ten}`}
            title={n.ghi_chu || "Thêm ghi chú"} onClick={(e) => moHop("gc", e.currentTarget)}>
            <Icon name="edit" size={14} />
          </button>
        )}
      </span>
    );
  }

  function oRieng(lsxId: number, r: EditRow, ten: string, hienBp: boolean) {
    const node = soNode.get(r.key);
    const h = () => hop.current[lsxId];
    const coSo = du && node?.so_luong_vao != null && node.so_luong_ra != null && node.so_luong_vao > 0;
    const thieuBp = r.loai_buoc !== "thue_ngoai" && !r.department_id;
    return (
      <span className="bi-o-rieng">
        <span className="bi-hang">
          <button type="button" id={`gb-buoc-${r.key}`} className="khsx-rt__o bi-nho"
            aria-label={`Mở bước ${ten}`} onClick={() => h()?.moNgan(r.key)}>
            {coSo ? soLuong(node.so_luong_vao!, node.so_luong_ra!, node.don_vi_vao, node.don_vi_ra)
              : <span className="khsx-muted">Chi tiết</span>}
          </button>
          {r.loai_buoc === "thue_ngoai" && <span className="khsx-rt__chip khsx-rt__chip--ngoai">Gia công ngoài</span>}
          {thieuBp ? (canSua ? (
            <button type="button" id={`gb-bp-${r.key}`} className="bi-thieu"
              onClick={(e) => h()?.moO(r.key, "to", e.currentTarget)}>
              Chọn bộ phận
            </button>
          ) : <span className="khsx-muted">chưa có bộ phận</span>) : hienBp && r.loai_buoc !== "thue_ngoai" && (canSua ? (
            <button type="button" className="khsx-rt__o bi-nho khsx-muted" aria-label={`Đổi bộ phận làm của ${ten}`}
              onClick={(e) => h()?.moO(r.key, "to", e.currentTarget)}>
              {boPhanLenh(r)}
            </button>
          ) : <span className="khsx-muted">{boPhanLenh(r)}</span>)}
          {r.requires_tooling && (canSua ? (
            <span id={`gb-kh-${r.key}`}>
              <NutKhuon ds={r.khuons} buoc={ten} onMo={(e) => h()?.moO(r.key, "khuon", e.currentTarget)} />
            </span>
          ) : <ChipKhuon can_khuon khuon={chipKhuonTuDs(r.khuons)} />)}
          {r.vat_tus.length > 0 && (
            <button type="button" className="khsx-rt__vt" title={r.vat_tus.map((v) => v.vat_tu_ten).join("\n")}
              onClick={() => h()?.moNgan(r.key, "vat_tu")}>
              {r.vat_tus.length} vật tư
            </button>
          )}
        </span>
        <span className="bi-hang__nut">
          {(canSua || r.ghi_chu) && (
            <button type="button" className={`khsx-rt__btn khsx-rt__ghi${r.ghi_chu ? " is-co" : ""}`}
              aria-label={r.ghi_chu ? `Ghi chú của ${ten}: ${r.ghi_chu}` : `Thêm ghi chú cho ${ten}`}
              title={r.ghi_chu || "Thêm ghi chú"} disabled={!canSua}
              onClick={(e) => h()?.moO(r.key, "gc", e.currentTarget)}>
              <Icon name="edit" size={14} />
            </button>
          )}
          {canSua && (
            <button type="button" className="khsx-rt__btn" aria-haspopup="menu" aria-label={`Thao tác khác với ${ten}`}
              onClick={(e) => h()?.moO(r.key, "menu", e.currentTarget)}>
              <Icon name="more" size={14} />
            </button>
          )}
        </span>
      </span>
    );
  }

  function dong(x: HangCongDoan, i: number) {
    const g = x.chung ? sd.gop.find((v) => v.step_key === x.chung) : undefined;
    const buocCua = cot.map((c) => c.buoc.find((r) => r.key === x.o[c.l.id]));
    const dau = buocCua.find(Boolean)!;
    const cdId = g ? g.cong_doan_id : dau.cong_doan_id;
    const ten = g?.ten || (cdId != null && tenCd.get(cdId)) || dau?.ten || "chưa chọn công đoạn";
    const viTri = doan.findIndex((m) => m.buoc.some((k) => Object.values(x.o).includes(k)));
    const coTick = !!g || (viTri >= 0 && viTri <= tickToi);
    const khoaTick = !canSua || viTri <= 0;
    // Theo bước chung chứ không theo dòng đã lưu: bản tính thử có thể thêm bước lệnh chưa lưu.
    const caBai = !!g && cot.every((c) => x.o[c.l.id]);
    const boPhan = g ? [tenBoPhan(g)] : buocCua.flatMap((r) => (r && r.loai_buoc !== "thue_ngoai" ? [boPhanLenh(r)] : []));
    const motBoPhan = new Set(boPhan.filter(Boolean)).size === 1 ? boPhan.find(Boolean) : null;
    const moDau = () => {
      if (g) setMoChung(g.step_key);
      else {
        const c = cot.find((v) => x.o[v.l.id]);
        if (c) hop.current[c.l.id]?.moNgan(x.o[c.l.id]);
      }
    };
    return (
      <tr key={x.id}>
        <td className="bi-cd__stt khsx-num">{i + 1}</td>
        <td className="bi-cd__ten">
          <button type="button" className="khsx-rt__open" disabled={!!g && !daLuu.has(g.step_key)} onClick={moDau}>
            <span className="khsx-rt__ten">{ten}</span>
          </button>
          {cdId != null && MA_CHUAN_BI.has(maCd.get(cdId) ?? "") && (
            <span className="khsx-rt__chip khsx-rt__chip--cb">Chuẩn bị</span>
          )}
          {motBoPhan && (g && canSua && daLuu.has(g.step_key) ? (
            <button type="button" className="khsx-rt__o bi-cd__bp" aria-label={`Đổi bộ phận làm của ${ten}`}
              onClick={(e) => setOMo({ key: g.step_key, kieu: "bp", el: e.currentTarget, truoc: cua(g) })}>
              {motBoPhan}
            </button>
          ) : <small className="bi-cd__bp">{motBoPhan}</small>)}
        </td>
        <td className="bi-cd__tick">
          {coTick && (
            <input
              type="checkbox"
              checked={iMoc >= 0 && viTri >= 0 ? viTri <= iMoc : !!g}
              disabled={khoaTick}
              aria-label={`Làm chung bước ${ten}`}
              onChange={(e) => onTach(viTri, e.target.checked)}
            />
          )}
        </td>
        {caBai ? (
          <td className="bi-cd__o is-chung" colSpan={cot.length}>{oChung(g, cot.length)}</td>
        ) : cot.map((c, j) => {
          const r = buocCua[j];
          return (
            <td key={c.l.id} className={`bi-cd__o${g && x.o[c.l.id] ? " is-chung" : ""}`} data-lenh={c.l.ma}>
              {!(g ? x.o[c.l.id] : r) ? <span className="bi-cd__khong">Không làm</span>
                : g ? oChung(g, Object.keys(x.o).length)
                  : oRieng(c.l.id, r!, ten, !motBoPhan)}
            </td>
          );
        })}
      </tr>
    );
  }

  return (
    <>
      <div className="bi-khung" data-khong-the>
        <table className="bi-cd">
          <caption className="sr-only">Công đoạn của từng lệnh trong bài</caption>
          <thead>
            <tr>
              <th scope="col" className="bi-cd__stt"><span className="sr-only">Thứ tự</span></th>
              <th scope="col" className="bi-cd__ten">Công đoạn</th>
              <th scope="col" className="bi-cd__tick">Làm chung</th>
              {cot.map((c) => (
                <th key={c.l.id} scope="col" className="bi-cd__o">
                  <span className="bi-lenh"><i style={{ background: c.mau }} />{c.l.ma}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{hang.map(dong)}</tbody>
        </table>
      </div>

      {cot.map((c) => (
        <div key={c.l.id} className="bi-an">
          {c.buoc.length === 0 && canSua && (
            <button type="button" className="khsx-xlink" onClick={() => hop.current[c.l.id]?.them()}>
              Thêm công đoạn cho {c.l.ma}
            </button>
          )}
          <KhoiBuocLenh
            key={lanVe}
            lenh={c.l}
            token={token}
            danhMuc={danhMuc}
            canUpdate={canSua}
            mo={moRieng?.lsxId === c.l.id ? moRieng : null}
            onDaMo={onDaMoRieng}
            onNhap={onNhap}
            onKhuonMoi={onKhuonMoi}
            deLen={deLen(c.l.id)}
            so={soTheoLenh.get(c.l.id) ?? KHONG_SO}
            onRows={onRows}
            onHop={onHop}
          />
        </div>
      ))}

      <HopBuocChung
        token={token}
        baiId={baiId}
        gop={sd.gop}
        nhap={nBuoc}
        danhMuc={danhMuc}
        canUpdate={canSua}
        mo={moChung}
        setMo={setMoChung}
        onSua={suaBuoc}
        oMo={oMo}
        setOMo={setOMo}
        khuon={khuon}
        setKhuon={setKhuon}
      />
    </>
  );
}
