// Bản công đoạn đang sửa của một lệnh con trong trang bài, dùng đúng hộp sửa và ngăn bước của trang lệnh.
// Dòng của bảng do bảng Công đoạn của bài vẽ. Không tự lưu: bản đang sửa đẩy lên trang bài, một nút lưu gửi tất cả.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api, type KhuonChonDuoc, type KhuonMoiInput, type LsxDetail, type LsxPhuThuocOption, type LsxXemTruocRoutingRow,
} from "../../../api/client";
import { LsxRoutingTable, type HopBuocLenh, type NhapCongDoan } from "../../LsxRoutingTable";
import { donViChuoi, type EditRow, type SoBai } from "../../lsxBuoc";
import type { DanhMucBuoc } from "../danhMucBuoc";

export interface NhapLenh {
  congDoan: NhapCongDoan | null;
  soLuongDat: number | null;
}

export function KhoiBuocLenh({
  lenh, token, danhMuc, canUpdate, mo, onDaMo, onNhap, onKhuonMoi, deLen, so, onRows, onHop,
}: {
  /** Bước đang chạy chung theo bản đang hiện (có thể chưa lưu). */
  deLen: NonNullable<LsxDetail["bai_ghep"]>["buoc_bi_de"];
  onRows: (lsxId: number, rows: EditRow[]) => void;
  /** Số vào–ra theo bài của từng bước, đúng số bảng đang hiện (bước chưa đủ số thì vắng). */
  so: Record<string, SoBai>;
  onHop: (lsxId: number, hop: HopBuocLenh | null) => void;
  lenh: LsxDetail;
  token: string;
  danhMuc: DanhMucBuoc;
  canUpdate: boolean;
  /** Bấm ở danh sách còn thiếu: mở ngăn của bước này. */
  mo: { id: number; lan: number } | null;
  onDaMo: () => void;
  onNhap: (lsxId: number, nhap: NhapLenh | null) => void;
  /** Vừa làm khuôn mới cho một bước, máy chủ đã gắn xong. */
  onKhuonMoi: (lsxId: number, buocId: number, khuon: KhuonChonDuoc) => void;
}) {
  const id = lenh.id;
  const [khuonRefs, setKhuonRefs] = useState<KhuonChonDuoc[] | null>(null);
  const [phuThuoc, setPhuThuoc] = useState<LsxPhuThuocOption[]>([]);
  const [congDoan, setCongDoan] = useState<NhapCongDoan | null>(null);
  const [soLuongDat, setSoLuongDat] = useState<number | null>(null);

  const napKhuon = useCallback(() => {
    api.lsx.khuonChonDuoc(token, id).then(setKhuonRefs).catch(() => setKhuonRefs(null));
  }, [token, id]);
  // Chỉ ngăn bước mới cần hai danh sách này: mở ngăn mới tải, bài nhiều lệnh khỏi gọi thừa.
  const moNgan = useCallback(() => {
    napKhuon();
    api.lsx.phuThuocOptions(token, id).then(setPhuThuoc).catch(() => setPhuThuoc([]));
  }, [napKhuon, token, id]);

  // Bản mới về (đã lưu hoặc tải lại) thì bỏ số đang gõ dở.
  const vuaTaoKhuon = useRef(false);
  useEffect(() => {
    if (vuaTaoKhuon.current) vuaTaoKhuon.current = false;
    else setSoLuongDat(null);
  }, [lenh.so_luong_dat, lenh.cong_doans]);
  useEffect(() => {
    const doiSl = soLuongDat != null && soLuongDat !== Number(lenh.so_luong_dat) ? soLuongDat : null;
    onNhap(id, congDoan || doiSl != null ? { congDoan, soLuongDat: doiSl } : null);
  }, [onNhap, id, congDoan, soLuongDat, lenh.so_luong_dat]);

  // `an` giữ nguyên danh tính: đổi theo số của bài là bảng ẩn đẩy `rows` lên lại, lặp vô tận.
  const an = useMemo(() => ({
    onRows: (rows: EditRow[]) => onRows(id, rows),
    dieuKhien: (h: HopBuocLenh | null) => onHop(id, h),
  }), [id, onRows, onHop]);
  const trongBai = useMemo(() => ({ onNhap: setCongDoan, an, so }), [an, so]);
  const baiGhep = useMemo(
    () => lenh.bai_ghep && { ...lenh.bai_ghep, buoc_bi_de: deLen }, [lenh.bai_ghep, deLen]);
  const xemTruocBuoc = useCallback(
    (key: string, dang: Parameters<typeof api.lsx.xemTruocBuoc>[3]) => api.lsx.xemTruocBuoc(token, id, key, dang),
    [token, id]);
  const xemTruocRouting = useCallback(
    (rows: LsxXemTruocRoutingRow[]) => api.lsx.xemTruocRouting(token, id, rows).then((r) => r.cong_doans), [token, id]);
  const macDinhBuoc = useCallback((cd: number) => api.lsx.macDinhBuoc(token, id, cd), [token, id]);
  // Phụ thuộc cả `lenh`: lưu xong số vào ra đổi thì ngăn đang mở hỏi lại lượng gợi ý.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const napGoiY = useCallback((buoc: number) => api.lsx.goiYVatTuBuoc(token, id, buoc), [token, lenh]);
  const taoKhuon = useCallback(async (v: KhuonMoiInput) => {
    const khuon = await api.lsx.khuonMoi(token, id, v);
    napKhuon();
    vuaTaoKhuon.current = true;
    onKhuonMoi(id, v.buoc_id, khuon);
    return khuon;
  }, [token, id, napKhuon, onKhuonMoi]);

  const qc = (lenh.quy_cach_json ?? {}) as Record<string, unknown>;
  return (
    <LsxRoutingTable
      trongBai={trongBai}
      giayId={Number(qc.giay_id) || null}
      songId={Number(qc.song_id) || null}
      congDoans={lenh.cong_doans}
      soLuongDat={soLuongDat ?? lenh.so_luong_dat}
      soKemLenh={Number(qc.so_kem) || 0}
      leadTime={lenh.lead_time}
      baiGhep={baiGhep}
      {...danhMuc}
      khuonRefs={khuonRefs}
      tenSanPham={lenh.ten}
      tenKhach={lenh.customer_name ?? ""}
      onTaoKhuon={taoKhuon}
      phuThuocRefs={phuThuoc}
      canUpdate={canUpdate}
      giuCho={false}
      saving={false}
      onSave={khongLam}
      onPatchLsx={(p) => p.so_luong_dat != null && setSoLuongDat(p.so_luong_dat)}
      onMacDinhBuoc={macDinhBuoc}
      napGoiY={napGoiY}
      onXemTruocBuoc={xemTruocBuoc}
      onXemTruocRouting={xemTruocRouting}
      onDirtyChange={khongLam}
      dvChuoi={donViChuoi(lenh, lenh.don_vi_tinh)}
      yeuCauMo={mo}
      onDaMo={onDaMo}
      onMoNgan={moNgan}
    />
  );
}

const khongLam = () => {};
