/** Ngăn CHI TIẾT một hóa đơn mua — cùng khuôn với ngăn xem Hóa đơn bán (phương án A, 07/12/2026), vỏ `NganPhai`.
 *
 *  Đầu ngăn: đường dẫn mang số hóa đơn, tiêu đề là tên nhà cung cấp, chip trạng thái (thêm chip Lệch khi lệch
 *  thật), nút Sửa (mở ngăn ghi ở chế độ sửa) và menu Thao tác khác có Hủy hóa đơn (bắt lý do; ghi sai thì HỦY
 *  chứ không xoá). Hai tab Hóa đơn / Lịch sử. Tab Hóa đơn: tổng thanh toán trên hóa đơn, bảng hàng cùng bộ cột
 *  với màn ghi, tiền trước thuế và tiền thuế; chỉ khi lệch mới ghi số máy cộng và phần chênh dưới đúng dòng tiền
 *  bị lệch. Cột phải: thẻ thông tin hóa đơn và thẻ File hóa đơn (đính, xem, xoá có hỏi lại).
 *  Lỗi 409 và 422 của máy chủ hiện nguyên câu ngay trong khung vừa bấm.
 *
 *  Không có "đã trả, còn nợ": máy chủ không trả sẵn cho cả hóa đơn, nợ tiền hàng sinh từ đợt giao. */
import { CircleAlert, Paperclip, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  ApiError, anhNho, api, assetUrl, type HoaDonMua, type HoaDonMuaLichSu,
} from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { ChipTT, useCauHinhLuoi } from "../../../components/LuoiDs";
import { tenDonVi, useNapTenDonVi } from "../../tenDonVi";
import { Cum } from "../shared/Cum";
import { NHAN_TIEN, ngay, vietSo } from "../shared/dinhDang";
import { NganPhai } from "../shared/NganPhai";
import {
  BangDaHuy, Dong, DuongDanPhieu, KhungHuyPhieu, MenuThaoTac, useHuyPhieu, useTabNho,
} from "../shared/NganPhieu";
import { TabLichSu, xepMoiNhat, type ViecLs } from "../shared/TabLichSu";
import { BangXem, SoChinh, TongThue } from "../shared/xemHoaDon";
import { MAU_TT } from "./BangHoaDonMua";
import { COT_MUA } from "./dongGhi";
import { NHAN_TRANG_THAI } from "./loc";

export type QuyenNganHDM = { sua: boolean; huy: boolean };

const TOI_DA_TEP = 10 * 1024 * 1024;

export function viecLichSu(ds: HoaDonMuaLichSu[]): ViecLs[] {
  return xepMoiNhat(ds.map((l, i) => ({
    khoa: `${i}-${l.created_at}`,
    moc: l.created_at,
    loai: /huy|cancel/i.test(l.action) ? "huy" as const : /create|tao/i.test(l.action) ? "lap" as const : "khac" as const,
    ten: l.nhan,
    chiTiet: (
      <Cum>
        {l.detail && <span>{l.detail}</span>}
        {l.actor_name && <span>{l.actor_name}</span>}
      </Cum>
    ),
  })));
}

export function NganChiTiet({
  dau, eventTick, quyen, len, xuong, onDong, onDoi, onSua,
}: {
  /** Dòng của bảng, hoặc bản đầy đủ vừa lưu — vẽ ngay, rồi ngăn tự nạp bản đầy đủ. */
  dau: HoaDonMua;
  eventTick: number;
  quyen: QuyenNganHDM;
  len?: () => void;
  xuong?: () => void;
  onDong: () => void;
  /** Hóa đơn vừa đổi (hủy, đính file) — trang nạp lại bảng. */
  onDoi: () => void;
  /** Mở ngăn ghi ở chế độ sửa, với bản đã nạp đủ dòng. */
  onSua: (hd: HoaDonMua) => void;
}) {
  const { token } = useAuth();
  useNapTenDonVi();
  const [hd, setHd] = useState<HoaDonMua>(dau);
  const [daNap, setDaNap] = useState(false);
  const [loiNap, setLoiNap] = useState<string | null>(null);
  const [tab, setTab] = useTabNho("hoa-don-mua", "hd");
  const [lamMoi, setLamMoi] = useState(0);
  const id = dau.id;

  useEffect(() => {
    setHd(dau);
    setDaNap(false);
    setLoiNap(null);
    huy.datLai();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  // Vừa lưu xong (trang đưa bản đầy đủ xuống): lấy luôn, đỡ chờ lượt nạp.
  useEffect(() => {
    if (dau.lines) {
      setHd(dau);
      setDaNap(true);
    }
  }, [dau]);

  useEffect(() => {
    if (!token) return;
    let conHieuLuc = true;
    api.hoaDonMua.chiTiet(token, id)
      .then((r) => {
        if (!conHieuLuc) return;
        setHd(r);
        setDaNap(true);
        setLoiNap(null);
      })
      .catch((e) => conHieuLuc && setLoiNap(e instanceof ApiError ? e.message : "Không tải được hóa đơn."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, id, eventTick, lamMoi]);

  const thayDoi = () => {
    setLamMoi((n) => n + 1);
    onDoi();
  };

  const huy = useHuyPhieu(
    token ? (lyDo) => api.hoaDonMua.huy(token, id, lyDo) : null,
    (r: HoaDonMua) => {
      setHd(r);
      thayDoi();
    },
    "hóa đơn",
  );

  const conHieuLuc = hd.status === "issued";
  const viec = viecLichSu(hd.lich_su ?? []);
  const ma = hd.invoice_symbol ? `${hd.invoice_symbol} ${hd.invoice_number}` : hd.invoice_number;
  // Tab nhớ từ bản cũ ("dong", "doi_chieu") cũng về tab Hóa đơn.
  const tabHien = tab === "ls" ? "ls" : "hd";

  const cotPhai = tabHien === "hd" ? (
    <div className="hdb-phai">
      <section className="hdb-the">
        <dl className="hdb-tt" aria-label="Thông tin hóa đơn">
          <Dong nhan="Ký hiệu">{hd.invoice_symbol}</Dong>
          <Dong nhan="Số hóa đơn">{hd.invoice_number}</Dong>
          <Dong nhan="Ngày hóa đơn">{ngay(hd.invoice_date)}</Dong>
          <Dong nhan="Hạn trả">{hd.due_date ? ngay(hd.due_date) : null}</Dong>
          <Dong nhan="Người ghi">{hd.created_by_name}</Dong>
          <Dong nhan="Ghi chú">{hd.note}</Dong>
        </dl>
      </section>
      <TheFile hd={hd} duocSua={quyen.sua && conHieuLuc} token={token}
        onDoi={(r) => {
          setHd(r);
          thayDoi();
        }} />
    </div>
  ) : undefined;

  return (
    <NganPhai
      duongDan={<DuongDanPhieu loai="Hóa đơn mua" ma={hd.invoice_number} />}
      tieuDe={hd.supplier_name}
      the={
        <>
          <ChipTT mau={MAU_TT[hd.status] ?? "xam"}>{NHAN_TRANG_THAI[hd.status] ?? hd.status}</ChipTT>
          {hd.lech && <ChipTT mau="cam">Lệch</ChipTT>}
        </>
      }
      hanhDong={
        <>
          {quyen.sua && conHieuLuc && daNap && (
            <button type="button" className="kt-btn" onClick={() => {
              huy.dong();
              onSua(hd);
            }}>
              Sửa
            </button>
          )}
          {quyen.huy && conHieuLuc && (
            <MenuThaoTac muc={[{
              nhan: "Hủy hóa đơn",
              phu: "Chỉ khi ghi nhầm trong phần mềm này, cần nhập lý do",
              nguy: true,
              onChon: () => huy.moKhung(),
            }]} />
          )}
        </>
      }
      tabs={[
        { id: "hd", nhan: "Hóa đơn" },
        { id: "ls", nhan: "Lịch sử", dem: viec.length || undefined },
      ]}
      tab={tabHien}
      onTab={setTab}
      len={len}
      xuong={xuong}
      onDong={onDong}
      chanDong={() => huy.goDo()}
      cauHoiBo="Bỏ lý do hủy đang nhập?"
      cot={cotPhai}
    >
      {hd.status === "cancelled" && <BangDaHuy moc={hd.cancelled_at} lyDo={hd.cancel_reason} />}
      {loiNap && !daNap && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loiNap}</p>}
      {huy.mo && (
        <KhungHuyPhieu ma={ma} huy={huy} ten="hóa đơn"
          ghi="Các dòng đợt giao trở lại chưa ghi hóa đơn, hạn trả của các đợt tính lại, dòng dịch vụ thôi sinh nợ. Đã có phiếu chi thì hủy phiếu chi trước." />
      )}

      {tabHien === "hd" && <TabHoaDon hd={hd} daNap={daNap} />}
      {tabHien === "ls" && (daNap || viec.length > 0
        ? (viec.length > 0 ? <TabLichSu viec={viec} /> : <p className="lds-mu">Chưa có việc nào được ghi.</p>)
        : <p className="lds-mu">Đang tải…</p>)}
    </NganPhai>
  );
}

/** Số máy cộng và phần chênh, chỉ hiện dưới đúng dòng tiền bị lệch (dung sai 1đ như máy chủ). */
function ChenhMay({ go, may }: { go: number; may: number }) {
  const chenh = go - may;
  if (Math.abs(chenh) <= 1) return null;
  return (
    <div className="hdm-doi">
      <span>Máy cộng {vietSo(may)}</span>
      <span className="hdm-chenh">{chenh > 0 ? "Cao hơn" : "Thấp hơn"} {vietSo(Math.abs(chenh))}</span>
    </div>
  );
}

function TabHoaDon({ hd, daNap }: { hd: HoaDonMua; daNap: boolean }) {
  const luoi = useCauHinhLuoi("ke-toan-hdm-xem");
  const lines = hd.lines ?? [];
  if (!daNap && lines.length === 0) return <p className="lds-mu">Đang tải…</p>;
  const dc = hd.doi_chieu;
  return (
    <div className="hdb-xem">
      <SoChinh muc={[{ nhan: NHAN_TIEN.tong, so: hd.tong_go }]} />

      <BangXem nhan="Dòng của hóa đơn" cot={luoi.rongHien(COT_MUA)} keo={luoi.keo} rong={220}>
        {lines.map((l) => (
          <tr key={l.id}>
            <td>
              {l.kind === "hang" ? l.item_name : l.dien_giai}
              <span className="hdb-the-dong">
                {l.kind === "hang" ? (
                  <>
                    <span className="lds-tag">{l.phieu_ma}</span>
                    {l.dot_seq != null && <span className="lds-tag">{`Đợt ${l.dot_seq}`}</span>}
                  </>
                ) : <span className="lds-tag">Dịch vụ</span>}
              </span>
            </td>
            <td className="n">{`${vietSo(l.qty)}${l.unit ? ` ${tenDonVi(l.unit) ?? l.unit}` : ""}`}</td>
            <td className="n">{vietSo(l.don_gia)}</td>
            <td className="n">{l.vat_pct}</td>
            <td className="n">{vietSo(l.tien_truoc_thue + l.tien_thue)}</td>
          </tr>
        ))}
      </BangXem>

      <TongThue truoc={hd.tien_truoc_thue_go} thue={hd.tien_thue_go} tong={hd.tong_go}
        sauTruoc={<ChenhMay go={dc.tien_truoc_thue_go} may={dc.tien_truoc_thue_dong} />}
        sauThue={<ChenhMay go={dc.tien_thue_go} may={dc.tien_thue_dong} />}>
        {Math.abs(dc.tong_go - dc.tong_dong) > 1 && (
          <>
            <dt>{NHAN_TIEN.tong}</dt><dd>{vietSo(dc.tong_go)}</dd>
            <ChenhMay go={dc.tong_go} may={dc.tong_dong} />
          </>
        )}
      </TongThue>
    </div>
  );
}

function TheFile({ hd, duocSua, token, onDoi }: {
  hd: HoaDonMua; duocSua: boolean; token: string | null; onDoi: (r: HoaDonMua) => void;
}) {
  const files = hd.files ?? [];
  const o = useRef<HTMLInputElement | null>(null);
  const [dang, setDang] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  /** File đang hỏi "Xoá file …?" trước khi xoá thật. */
  const [hoiXoa, setHoiXoa] = useState<{ id: number; ten: string } | null>(null);

  async function them(ds: FileList | null) {
    if (!ds?.length || !token) return;
    setDang(true);
    setLoi(null);
    let moi: HoaDonMua | null = null;
    try {
      for (const f of Array.from(ds)) {
        if (!(f.type.startsWith("image/") || f.type === "application/pdf")) {
          setLoi(`"${f.name}": chỉ nhận ảnh hoặc PDF.`);
          continue;
        }
        if (f.size > TOI_DA_TEP) {
          setLoi(`"${f.name}": vượt quá 10 MB.`);
          continue;
        }
        moi = await api.hoaDonMua.dinhKem(token, hd.id, f);
      }
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : "Không đính được file.");
    } finally {
      setDang(false);
      if (moi) onDoi(moi);
    }
  }

  async function xoa(fileId: number) {
    if (!token) return;
    setDang(true);
    setLoi(null);
    try {
      onDoi(await api.hoaDonMua.xoaDinhKem(token, hd.id, fileId));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : "Không xoá được file.");
    } finally {
      setDang(false);
    }
  }

  return (
    <>
      <section className="hdb-the hdm-file" aria-label="File hóa đơn">
        <h4 className="hdb-the__ten">File hóa đơn</h4>
        {files.length === 0 && <p className="lds-mu">Chưa đính file nào.</p>}
        {files.length > 0 && (
          <ul className="hdm-file__ds">
            {files.map((f) => (
              <li key={f.id}>
                <a href={assetUrl(f.file_url) ?? "#"} target="_blank" rel="noreferrer" title={f.file_name}>
                  {(f.file_type ?? "").startsWith("image/")
                    ? <img src={anhNho(f.file_url) ?? ""} alt={f.file_name} />
                    : <Paperclip size={18} aria-hidden="true" />}
                  <span>{f.file_name}</span>
                </a>
                {duocSua && (
                  <button type="button" className="kt-ic" aria-label={`Xoá ${f.file_name}`} title="Xoá file" disabled={dang}
                    onClick={() => setHoiXoa({ id: f.id, ten: f.file_name })}>
                    <Trash2 size={15} aria-hidden="true" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {duocSua && (
          <div className="hdb-them">
            <input type="file" hidden multiple accept="image/*,application/pdf" ref={o} aria-label="Chọn file hóa đơn"
              onChange={(e) => {
                void them(e.target.files);
                e.target.value = "";
              }} />
            <button type="button" className="kt-btn kt-btn--nho" disabled={dang} onClick={() => o.current?.click()}>
              {dang ? "Đang tải lên…" : "Đính file"}
            </button>
            <span className="lds-mu">Ảnh hoặc PDF, tối đa 10 MB mỗi file.</span>
          </div>
        )}
        {loi && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loi}</p>}
      </section>
      <ConfirmDialog open={hoiXoa != null} title={`Xoá file ${hoiXoa?.ten ?? ""}?`} message="File bị gỡ khỏi hóa đơn và không khôi phục được."
        confirmLabel="Xoá file" danger busy={dang}
        onCancel={() => setHoiXoa(null)}
        onConfirm={() => {
          const f = hoiXoa;
          setHoiXoa(null);
          if (f) void xoa(f.id);
        }} />
    </>
  );
}
