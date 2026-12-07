/** Ngăn CHI TIẾT một chứng từ bán — phương án A (07/12/2026, chủ dự án chọn), vỏ chung `NganPhai`.
 *
 *  Đầu ngăn: đường dẫn mang số hóa đơn, tiêu đề là tên khách, chip loại và trạng thái, nút Sửa (tên nút nói rõ
 *  sửa được gì) và menu Thao tác khác gồm Thay thế, Điều chỉnh (hộp thật, `HopSuaSai`), Hủy chứng từ (bắt lý do).
 *  Hai tab Chứng từ / Lịch sử. Tab Chứng từ: các số tiền chính, bảng hàng, công nợ theo đơn khi gộp từ hai đơn;
 *  cột phải là thông tin chứng từ và chứng từ liên quan. Lỗi 409 và 422 của máy chủ hiện nguyên câu ngay trong
 *  khung vừa bấm.
 *
 *  Đang sửa dở trong một hộp (hoặc đang gõ lý do hủy) thì Esc hay đóng ngăn hỏi "Bỏ phần đang sửa?". */
import { ChevronRight, CircleAlert } from "lucide-react";
import { useEffect, useState } from "react";

import {
  ApiError, api, type HoaDonBan, type HoaDonBanLichSu, type HoaDonBanLienKet, type HoaDonBanTrangThai,
} from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { ChipTT, CuonLuoi, rongLuoi, useCauHinhLuoi } from "../../../components/LuoiDs";
import { amountInWords } from "../../../utils/format";
import { Cum, TheNho } from "../shared/Cum";
import { NHAN_TIEN, ngay, tien, vietSo } from "../shared/dinhDang";
import { NganPhai } from "../shared/NganPhai";
import {
  BangDaHuy, Dong, DuongDanPhieu, KhungHuyPhieu, MenuThaoTac, useHuyPhieu, useTabNho,
  type MucMenu,
} from "../shared/NganPhieu";
import { TabLichSu, xepMoiNhat, type ViecLs } from "../shared/TabLichSu";
import { MAU_LOAI, MAU_TT } from "./BangHoaDonBan";
import { COT_HANG, type CotHang } from "./dongGhi";
import { HopDieuChinh, HopThayThe, KhungSuaChungTu } from "./HopSuaSai";
import { NHAN_LOAI, NHAN_TRANG_THAI } from "./loc";

export type QuyenNganHDB = { sua: boolean; huy: boolean; /** Quyền ghi chứng từ, cần cho Thay thế và Điều chỉnh. */ tao?: boolean };

type Hop = "sua" | "thay" | "dc" | null;

export function viecLichSu(ds: HoaDonBanLichSu[]): ViecLs[] {
  return xepMoiNhat(ds.map((l, i) => ({
    khoa: `${i}-${l.at ?? ""}`,
    moc: l.at ?? "",
    loai: /huy|cancel/i.test(l.action) ? "huy" as const : i === ds.length - 1 ? "lap" as const : "khac" as const,
    ten: l.nhan,
    chiTiet: (
      <Cum>
        {l.detail && <span>{l.detail}</span>}
        {l.nguoi && <span>{l.nguoi}</span>}
      </Cum>
    ),
  })));
}

export function NganChiTiet({
  dau, eventTick, quyen, len, xuong, onDong, onDoi, chuyenSang,
}: {
  /** Dòng của bảng — vẽ ngay, rồi ngăn tự nạp bản đầy đủ. */
  dau: HoaDonBan;
  eventTick: number;
  quyen: QuyenNganHDB;
  len?: () => void;
  xuong?: () => void;
  onDong: () => void;
  /** Chứng từ vừa đổi (điền số, hủy, thay thế, điều chỉnh) — trang nạp lại bảng và hàng chờ. */
  onDoi: () => void;
  /** Mở một chứng từ liên quan (hoặc chứng từ thay thế vừa ghi) ngay trong ngăn. */
  chuyenSang?: (hd: HoaDonBan) => void;
}) {
  const { token } = useAuth();
  const [hd, setHd] = useState<HoaDonBan>(dau);
  // Cảnh báo chỉ nằm trong câu trả lời của lần ghi: lượt nạp lại sau đó trả rỗng nên giữ riêng.
  const [canhBao, setCanhBao] = useState<string[]>(dau.canh_bao ?? []);
  const [daNap, setDaNap] = useState(false);
  const [loiNap, setLoiNap] = useState<string | null>(null);
  const [tab, setTab] = useTabNho("hoa-don-ban", "ct");
  const [lamMoi, setLamMoi] = useState(0);
  const [hop, setHop] = useState<Hop>(null);
  /** Hộp đang mở có phần sửa dở (do chính hộp báo lên). */
  const [hopDo, setHopDo] = useState(false);
  const id = dau.id;

  useEffect(() => {
    setHd(dau);
    setCanhBao(dau.canh_bao ?? []);
    setDaNap(false);
    setLoiNap(null);
    setHop(null);
    setHopDo(false);
    huy.datLai();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  useEffect(() => {
    if (!token) return;
    let conHieuLuc = true;
    api.hoaDonBan.chiTiet(token, id)
      .then((r) => {
        if (!conHieuLuc) return;
        setHd(r);
        setDaNap(true);
        setLoiNap(null);
      })
      .catch((e) => conHieuLuc && setLoiNap(e instanceof ApiError ? e.message : "Không tải được chứng từ."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, id, eventTick, lamMoi]);

  const thayDoi = () => {
    setLamMoi((n) => n + 1);
    onDoi();
  };

  const huy = useHuyPhieu(
    token ? (lyDo) => api.hoaDonBan.huy(token, id, lyDo) : null,
    (r: HoaDonBan) => {
      setHd(r);
      thayDoi();
    },
    "chứng từ",
  );

  const conHieuLuc = hd.status === "issued";
  const coTien = daNap || hd.amount_vnd !== 0;
  const viec = viecLichSu(hd.lich_su);
  const maPhieu = hd.invoice_number || `#${hd.id}`;
  // Tab nhớ từ bản cũ ("dong", "phan") cũng về tab Chứng từ.
  const tabHien = tab === "ls" ? "ls" : "ct";
  const laDieuChinh = hd.loai === "dieu_chinh";
  // Chưa có phiếu thu trỏ vào: không còn tiền thu thẳng, cũng không còn cọc cấn vào. Máy chủ vẫn chặn (409).
  const choSuaDong = conHieuLuc && !laDieuChinh && hd.lines.length > 0
    && hd.direct_received_amount === 0 && hd.deposit_offset_amount === 0 && hd.received_amount === 0;
  const nhanSua = !daNap ? "Sửa" : !hd.invoice_number ? "Điền số hóa đơn" : choSuaDong ? "Sửa" : "Sửa số hóa đơn";
  const choSaiHoaDon = !!quyen.tao && conHieuLuc && !laDieuChinh;
  const coLienKet = !!hd.thay_boi || hd.thay_cho.length > 0 || hd.dieu_chinh.length > 0 || hd.dieu_chinh_cho.length > 0;

  const saiXong = (r: HoaDonBan) => {
    setHop(null);
    if (chuyenSang) {
      onDoi();
      chuyenSang(r);
    } else {
      thayDoi();
    }
  };

  // Liên kết do máy chủ trả sẵn trong chi tiết; bấm thì dựng đầu tạm CHỈ từ dữ liệu của liên kết (không giữ tiền,
  // dòng hay trạng thái của chứng từ đang mở), ngăn tự nạp bản đầy đủ và trong lúc chờ chỉ hiện "Đang tải…".
  const nutLienKet = (l: HoaDonBanLienKet, status?: HoaDonBanTrangThai) => (
    <button key={l.id} type="button" className="lds-lk" disabled={!chuyenSang}
      onClick={() => chuyenSang?.({
        ...hd, id: l.id, ngay_chung_tu: l.ngay_chung_tu, status: status ?? "issued",
        invoice_symbol: null, invoice_number: l.so === "Không số" ? null : l.so, invoice_date: null, due_date: null,
        ghi_chu: null, amount_vnd: 0, tien_truoc_thue: 0, tien_thue: 0, received_amount: 0, remaining_amount: 0,
        direct_received_amount: 0, deposit_offset_amount: 0, created_by_name: null, cancelled_at: null,
        cancel_reason: null, lines: [], parts: [], lich_su: [], canh_bao: [],
        thay_boi: null, thay_cho: [], dieu_chinh: [], dieu_chinh_cho: [],
      })}>
      {l.so}
      {status && status !== "issued" && <TheNho>{NHAN_TRANG_THAI[status] ?? status}</TheNho>}
    </button>
  );

  const muc: MucMenu[] = [];
  if (choSaiHoaDon) {
    muc.push(
      {
        nhan: "Thay thế", khoa: !daNap,
        phu: daNap ? "Hóa đơn thật sai thông tin và đã phát hành lại" : "Đang tải chứng từ",
        onChon: () => {
          setTab("ct");
          huy.dong();
          setHop("thay");
        },
      },
      {
        nhan: "Điều chỉnh", khoa: !daNap,
        phu: daNap ? "Sai số lượng hay đơn giá, khách trả hàng hoặc được giảm giá" : "Đang tải chứng từ",
        onChon: () => {
          setTab("ct");
          huy.dong();
          setHop("dc");
        },
      },
    );
  }
  if (quyen.huy && conHieuLuc) {
    muc.push({
      nhan: "Hủy chứng từ", nguy: true,
      phu: "Chỉ khi ghi nhầm trong phần mềm này, cần nhập lý do",
      onChon: () => {
        setHop(null);
        huy.moKhung();
      },
    });
  }

  const dongLienKet = (nhan: string, ds: (HoaDonBanLienKet & { status?: HoaDonBanTrangThai })[]) => ds.length > 0 && (
    <>
      <dt>{nhan}</dt>
      {ds.map((l) => (
        <dd key={l.id}>
          {nutLienKet(l, l.status)}
          <span className="lds-mu">{ngay(l.ngay_chung_tu)}</span>
        </dd>
      ))}
    </>
  );

  // Đang mở hộp sửa thì bỏ cột phải, nhường cả bề ngang cho bảng đang sửa.
  const cotPhai = tabHien === "ct" && !hop ? (
    <div className="hdb-phai">
      <section className="hdb-the">
        <dl className="hdb-tt" aria-label="Thông tin chứng từ">
          <Dong nhan="Ngày chứng từ">{ngay(hd.ngay_chung_tu)}</Dong>
          <Dong nhan="Ký hiệu">{hd.invoice_symbol}</Dong>
          <Dong nhan="Số hóa đơn">{hd.invoice_number || <span className="lds-mu">Không số</span>}</Dong>
          <Dong nhan="Ngày hóa đơn">{hd.invoice_date ? ngay(hd.invoice_date) : null}</Dong>
          <Dong nhan="Hạn trả">{hd.due_date ? ngay(hd.due_date) : null}</Dong>
          <Dong nhan="Người lập">{hd.created_by_name}</Dong>
          <Dong nhan="Ghi chú">{hd.ghi_chu}</Dong>
        </dl>
      </section>
      {coLienKet && (
        <section className="hdb-the">
          <h4 className="hdb-the__ten">Chứng từ liên quan</h4>
          <dl className="hdb-lienket" aria-label="Chứng từ liên quan">
            {dongLienKet("Bị thay thế bởi", hd.thay_boi ? [hd.thay_boi] : [])}
            {dongLienKet("Thay cho", hd.thay_cho)}
            {dongLienKet("Điều chỉnh", hd.dieu_chinh)}
            {dongLienKet("Điều chỉnh cho", hd.dieu_chinh_cho)}
          </dl>
        </section>
      )}
    </div>
  ) : undefined;

  return (
    <NganPhai
      duongDan={hd.invoice_number
        ? <DuongDanPhieu loai="Hóa đơn bán" ma={hd.invoice_number} />
        : <>Hóa đơn bán<ChevronRight size={14} aria-hidden="true" />Không số</>}
      tieuDe={hd.customer_name}
      the={daNap || coTien ? (
        <>
          <ChipTT mau={MAU_LOAI[hd.loai] ?? "slate"}>{NHAN_LOAI[hd.loai] ?? hd.loai}</ChipTT>
          <ChipTT mau={MAU_TT[hd.status] ?? "xam"}>{NHAN_TRANG_THAI[hd.status] ?? hd.status}</ChipTT>
        </>
      ) : undefined}
      hanhDong={
        <>
          {quyen.sua && conHieuLuc && (
            <button type="button" className="kt-btn" onClick={() => {
              setTab("ct");
              huy.dong();
              setHop("sua");
            }}>
              {nhanSua}
            </button>
          )}
          {muc.length > 0 && <MenuThaoTac muc={muc} />}
        </>
      }
      tabs={[
        { id: "ct", nhan: "Chứng từ" },
        { id: "ls", nhan: "Lịch sử", dem: viec.length || undefined },
      ]}
      tab={tabHien}
      onTab={setTab}
      len={len}
      xuong={xuong}
      onDong={onDong}
      chanDong={() => huy.goDo() || hopDo}
      cauHoiBo={hopDo ? "Bỏ phần đang sửa?" : "Bỏ lý do hủy đang nhập?"}
      cot={cotPhai}
    >
      {hd.status === "cancelled" && <BangDaHuy moc={hd.cancelled_at} lyDo={hd.cancel_reason} />}
      {loiNap && !daNap && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loiNap}</p>}
      {canhBao.length > 0 && (
        <div className="hdb-canh" role="status">
          {canhBao.map((c) => <p key={c}>{c}</p>)}
        </div>
      )}
      {huy.mo && (
        <KhungHuyPhieu ma={maPhieu} huy={huy} ten="chứng từ"
          ghi="Các lượt đã tích trở lại hàng chờ Đã giao chưa ghi chứng từ, tiền đã thu về quỹ của đơn. Hóa đơn thật sai thì không hủy, dùng Thay thế hoặc Điều chỉnh." />
      )}
      {hop === "sua" && token && (
        <KhungSuaChungTu key={hd.id} hd={hd} token={token} choSuaDong={choSuaDong} onDo={setHopDo}
          onXong={(r) => {
            setHd(r);
            setCanhBao(r.canh_bao ?? []);
            setHop(null);
            thayDoi();
          }}
          onDong={() => setHop(null)} />
      )}
      {hop === "thay" && token && daNap && (
        <HopThayThe key={hd.id} hd={hd} token={token} onDo={setHopDo} onXong={saiXong} onDong={() => setHop(null)} />
      )}
      {hop === "dc" && token && daNap && (
        <HopDieuChinh key={hd.id} hd={hd} token={token} onDo={setHopDo} onXong={saiXong} onDong={() => setHop(null)} />
      )}

      {tabHien === "ct" && <TabChungTu hd={hd} daNap={daNap} />}
      {tabHien === "ls" && (daNap || hd.lich_su.length > 0
        ? (viec.length > 0 ? <TabLichSu viec={viec} /> : <p className="lds-mu">Chưa có việc nào được ghi.</p>)
        : <p className="lds-mu">Đang tải…</p>)}
    </NganPhai>
  );
}

const COT_PHAN: CotHang[] = [
  { key: "don", label: "Đơn", coDinh: true },
  { key: "phan", label: "Phần của đơn", w: 132, n: true },
  { key: "thu", label: "Đã thu", w: 120, n: true },
  { key: "no", label: "Còn nợ", w: 120, n: true },
];

/** Các số chính, bảng hàng, tổng thuế, rồi công nợ theo đơn (chỉ khi gộp từ hai đơn) và tiền thu. */
function TabChungTu({ hd, daNap }: { hd: HoaDonBan; daNap: boolean }) {
  const luoiHang = useCauHinhLuoi("ke-toan-hdb-xem");
  const luoiPhan = useCauHinhLuoi("ke-toan-hdb-xem-no");
  if (!daNap && hd.lines.length === 0) return <p className="lds-mu">Đang tải…</p>;
  const cot = luoiHang.rongHien(COT_HANG);
  const cotNo = luoiPhan.rongHien(COT_PHAN);
  const dieuChinh = hd.dieu_chinh.filter((d) => d.status === "issued").reduce((t, d) => t + d.tong, 0);
  // Chứng từ đã thay, đã hủy và chứng từ điều chỉnh không tự mang công nợ.
  const coNo = hd.status === "issued" && hd.loai !== "dieu_chinh";
  return (
    <div className="hdb-xem">
      <dl className="hdb-so">
        <div><dt>{NHAN_TIEN.tong}</dt><dd>{vietSo(hd.amount_vnd)}</dd></div>
        {dieuChinh !== 0 && <div><dt>Điều chỉnh</dt><dd>{vietSo(dieuChinh)}</dd></div>}
        {coNo && <div><dt>Đã thu</dt><dd>{vietSo(hd.received_amount)}</dd></div>}
        {coNo && <div><dt>Còn nợ</dt><dd className={hd.remaining_amount > 0 ? "hdb-so__no" : undefined}>{vietSo(hd.remaining_amount)}</dd></div>}
      </dl>

      <div className="lds-bang hdb-bang">
        <CuonLuoi>
          <table className="lds-g hdb-g" aria-label="Dòng hàng của chứng từ" style={{ minWidth: rongLuoi(cot, 220) }}>
            <colgroup>{cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}</colgroup>
            <thead>
              <tr>{cot.map((c) => <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{luoiHang.keo(c.key)}</th>)}</tr>
            </thead>
            <tbody>
              {hd.lines.map((l) => {
                const don = l.order_code ?? `#${l.order_id}`;
                const luot = l.kind === "khac" ? null : l.luot_ma;
                return (
                  <tr key={l.id}>
                    <td>
                      {l.kind === "khac" ? l.dien_giai : l.mo_ta_hang}
                      <span className="hdb-the-dong">
                        {l.kind === "khac" && <span className="lds-tag">Dòng khác</span>}
                        {luot && <span className="lds-tag">{luot}</span>}
                        {!luot?.startsWith(don) && <span className="lds-tag">{don}</span>}
                      </span>
                    </td>
                    <td className="n">{l.qty != null ? vietSo(l.qty) : ""}</td>
                    <td className="n">{l.don_gia != null ? vietSo(l.don_gia) : ""}</td>
                    <td className="n">{l.vat_pct}</td>
                    <td className="n">{vietSo(l.tien_truoc_thue + l.tien_thue)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </CuonLuoi>
      </div>

      <div className="hdb-duoi">
        <dl className="hdb-tong">
          <dt>{NHAN_TIEN.truocThue}</dt><dd>{vietSo(hd.tien_truoc_thue)}</dd>
          <dt>{NHAN_TIEN.thue}</dt><dd>{vietSo(hd.tien_thue)}</dd>
        </dl>
        {hd.amount_vnd > 0 && <p className="hdb-bangchu">{amountInWords(hd.amount_vnd)}</p>}
      </div>

      {hd.parts.length > 1 && (
        <>
          <h4 className="hdb-the__ten">Công nợ theo đơn</h4>
          <div className="lds-bang hdb-bang">
            <CuonLuoi>
              <table className="lds-g hdb-g" aria-label="Công nợ theo đơn" style={{ minWidth: rongLuoi(cotNo, 140) }}>
                <colgroup>{cotNo.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}</colgroup>
                <thead>
                  <tr>{cotNo.map((c) => <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{luoiPhan.keo(c.key)}</th>)}</tr>
                </thead>
                <tbody>
                  {hd.parts.map((p) => (
                    <tr key={p.id}>
                      <td>{p.order_code ?? `#${p.order_id}`}</td>
                      <td className="n">{vietSo(p.amount_vnd)}</td>
                      <td className="n">{coNo && p.da_thu != null ? vietSo(p.da_thu) : ""}</td>
                      <td className="n">{coNo && p.con_no != null ? vietSo(p.con_no) : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CuonLuoi>
          </div>
        </>
      )}

      {(hd.direct_received_amount > 0 || hd.deposit_offset_amount > 0) && (
        <dl className="hdb-tt">
          <Dong nhan="Thu thẳng vào chứng từ">{hd.direct_received_amount > 0 ? tien(hd.direct_received_amount) : null}</Dong>
          <Dong nhan="Cọc của đơn cấn vào">{hd.deposit_offset_amount > 0 ? tien(hd.deposit_offset_amount) : null}</Dong>
        </dl>
      )}
    </div>
  );
}
