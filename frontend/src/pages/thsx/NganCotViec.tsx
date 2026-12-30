// Cột phải ngăn Việc của tổ (mẫu `viec-cua-to-mot-man.html`): Dặn dò, Người và máy, Quy cách, Tệp của
// lệnh. Mọi mặt GHI (giao / rút thợ, khuôn) đi qua callback của ngăn.
import { useEffect, useMemo, useRef, useState } from "react";
import type { SxNhanVienChon, SxWorkItemChiTiet } from "../../api/client";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icons";
import { MucInHang } from "../../components/MucIn";
import { chuKichThuoc } from "../../lib/loaiKhuon";
import { ngayGio } from "../keHoachSxShared";
import { dongQuyCach } from "../ThsxQuyCach";
import { phutChayText, slText } from "../thsxShared";
import { ThsxTepLenh } from "../ThsxTepLenh";
import { chuaCoKeHoach } from "./NganSanLuong";
import { AnhNguoi, ChonNguoiGiao, MayVaHong } from "./ThsxCotPhai";
import "../ke-hoach-sx.css";

/** Khuôn của việc được làm gì — đúng cổng máy chủ: khuôn còn trong kho thì xin xuất bằng quyền Kho,
 *  không thì tích nhận bằng Thực hiện lệnh; khuôn lấy từ kho thì trả cũng bằng quyền Kho. */
/** Bài ghép: máy chủ ghép tên nhiều khách bằng dấu chấm giữa — ngăn bày mỗi khách một mẩu. */
export const tachKhach = (s: string | null | undefined) => (s ? s.split(" · ") : []);

export function khuonCuaViec(chiTiet: SxWorkItemChiTiet, canAssign: boolean, coYeuCauXuat: boolean) {
  const cv = chiTiet.cong_viec;
  const coQuyenKho = !!chiTiet.quyen?.warehouse;
  const trongKho = cv.khuons.some((k) => k.trong_kho);
  return {
    ma: cv.khuons.map((k) => k.ma).filter(Boolean).join(" "),
    trongKho,
    choXuat: cv.khuon_yeu_cau?.loai === "XUAT",
    duocXinXuat: trongKho && coQuyenKho && coYeuCauXuat,
    duocNhan: !trongKho && canAssign,
    duocTra: cv.khuon_tra_can_kho ? coQuyenKho : canAssign,
    tenNut: trongKho ? "Yêu cầu xuất khuôn" : cv.khuons.length > 1 ? "Đã nhận đủ khuôn" : "Đã nhận khuôn",
  };
}

export function NganCotViec({
  chiTiet, candidates, ungVienHomNay, onMoChonNguoi, busy, canAssign, chuaGiaoChoToi, giaoOpen, setGiaoOpen,
  khuonOVuong, onGiao, onRut, onNhanKhuon, onTraKhuon, onYeuCauXuatKhuon, dinhKemDem, hep,
}: {
  chiTiet: SxWorkItemChiTiet;
  candidates: SxNhanVienChon[];
  ungVienHomNay: string | null;
  onMoChonNguoi?: () => void;
  busy: boolean;
  canAssign: boolean;
  chuaGiaoChoToi: boolean;
  giaoOpen: boolean;
  setGiaoOpen: (v: boolean) => void;
  /** Khung "chưa bắt đầu được" đã có nút xử lý khuôn — thẻ này không lặp nút. */
  khuonOVuong: boolean;
  onGiao: (employeeId: number) => void;
  onRut: (phanCongId: number) => void;
  onNhanKhuon: () => void;
  onTraKhuon: () => void;
  onYeuCauXuatKhuon?: () => void;
  dinhKemDem?: Record<number, number>;
  /** Điện thoại: đầu ngăn ẩn tên khách nên thẻ Người và máy ghi lại. */
  hep: boolean;
}) {
  const cv = chiTiet.cong_viec;
  const tt = chiTiet.trang_thai ?? cv.trang_thai;
  const done = tt === "completed";
  const canGiao = canAssign && !done;
  const roster = useMemo(() => (chiTiet.phan_cong ?? []).filter((p) => p.trang_thai === "active"), [chiTiet]);
  const activeIds = useMemo(() => new Set(roster.map((p) => p.employee_id)), [roster]);
  const khuon = khuonCuaViec(chiTiet, canAssign, !!onYeuCauXuatKhuon);
  const [moQc, setMoQc] = useState(false);

  // Ô chọn người đóng khi bấm ra ngoài hoặc Esc.
  const giaoRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!giaoOpen) return;
    const ngoai = (e: MouseEvent) => { if (!giaoRef.current?.contains(e.target as Node)) setGiaoOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setGiaoOpen(false); } };
    document.addEventListener("mousedown", ngoai);
    document.addEventListener("keydown", esc, true);
    return () => { document.removeEventListener("mousedown", ngoai); document.removeEventListener("keydown", esc, true); };
  }, [giaoOpen, setGiaoOpen]);

  const dan: { nhan: string; chu: string; boi?: string }[] = [];
  if (cv.ghi_chu?.trim()) dan.push({ nhan: "Dặn ở bước này", chu: cv.ghi_chu });
  if (cv.quy_cach?.ghi_chu_ky_thuat?.trim()) dan.push({ nhan: "Kỹ thuật dặn", chu: cv.quy_cach.ghi_chu_ky_thuat });
  const kh = chiTiet.ghi_chu_ke_hoach;
  if (kh?.noi_dung?.trim()) {
    dan.push({
      nhan: "Kế hoạch dặn", chu: kh.noi_dung,
      boi: `${kh.nguoi ?? "Không rõ người ghi"}${kh.luc ? ` ghi lúc ${ngayGio(kh.luc)}` : ""}`,
    });
  }

  // Quy cách: bốn dòng người đứng máy cần trước, thiếu dòng nào thì lấy dòng kế cho đủ bốn.
  const qc = cv.quy_cach;
  const moiDong = qc ? dongQuyCach(qc) : [];
  const uuTien = ["giay", "kho_in", "so_con", "kho_tp"];
  const gon = [
    ...uuTien.flatMap((k) => moiDong.filter(([key]) => key === k)),
    ...moiDong.filter(([key]) => !uuTien.includes(key)),
  ].slice(0, 4);
  const phutChay = phutChayText(cv);
  const duKien = [
    cv.du_kien_bat_dau && `${cv.du_kien_ket_thuc ? "" : "từ "}${ngayGio(cv.du_kien_bat_dau)}`,
    cv.du_kien_ket_thuc && `đến ${ngayGio(cv.du_kien_ket_thuc)}`,
  ].filter(Boolean).join(" ");
  const dongKeHoach: [string, string, string][] = [
    ...(chuaCoKeHoach(cv) ? [] : [["khoi_luong", "Khối lượng", slText(cv)] as [string, string, string]]),
    ["du_kien", "Dự kiến", duKien || "—"],
    ...(phutChay ? [["chay_may", "Chạy máy", phutChay] as [string, string, string]] : []),
  ];
  const dongHien = moQc ? [...moiDong, ...dongKeHoach] : gon;

  return (
    <aside className="nv-phai" aria-label="Thông tin việc">
      <section className="nv-the nv-k-dando" aria-label="Dặn dò">
        <div className="nv-the__dau"><h3 className="nv-the__h">Dặn dò</h3></div>
        {dan.length === 0 ? <p className="nv-trong">Không có</p> : (
          <div className="nv-dando">
            {dan.map((d) => (
              <div key={d.nhan}>
                <span className="nv-mo">{d.nhan}</span>
                <p>{d.chu}</p>
                {d.boi && <span className="nv-mo">{d.boi}</span>}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="nv-the nv-k-viec" aria-label="Người và máy">
        <div className="nv-the__dau"><h3 className="nv-the__h">Người và máy</h3></div>
        <dl className="nv-kv">
          <dt>Thợ</dt>
          <dd>
            <div ref={giaoRef} className="nv-tho">
              {roster.length === 0 && <span className="nv-mo">Chưa giao ai</span>}
              {roster.map((p) => (
                <div key={p.id} className="nv-tho__dong">
                  <AnhNguoi ten={p.ho_ten} url={p.avatar_url} size={22} />
                  <span>{p.ho_ten}</span>
                  {canGiao && (
                    <button type="button" className="nv-x" onClick={() => onRut(p.id)} disabled={busy}
                      title="Rút khỏi công việc" aria-label={`Rút ${p.ho_ten} khỏi công việc`}>
                      <Icon name="x" size={12} />
                    </button>
                  )}
                </div>
              ))}
              {canGiao && (
                <button type="button" className="nv-lk" disabled={busy} aria-expanded={giaoOpen}
                  onClick={() => { if (!giaoOpen) onMoChonNguoi?.(); setGiaoOpen(!giaoOpen); }}>
                  {roster.length ? "Giao thêm người" : "Giao người"}
                </button>
              )}
              {canGiao && giaoOpen && (
                <ChonNguoiGiao candidates={candidates} dangGiao={activeIds} ungVienHomNay={ungVienHomNay}
                  dangChay={tt === "running"} onChon={(id) => { onGiao(id); setGiaoOpen(false); }} />
              )}
            </div>
          </dd>

          {cv.may && (
            <>
              <dt>Máy</dt>
              <dd><MayVaHong may={cv.may} hong={chiTiet.bao_hong_may} /></dd>
            </>
          )}

          {cv.khuons.length > 0 && (
            <>
              <dt>{cv.khuons.length > 1 ? "Các khuôn" : "Khuôn"}</dt>
              <dd className="nv-khuon">
                {cv.khuons.map((k, i) => (
                  <div key={k.ma ?? i}>
                    <span>{k.ma}</span>
                    {k.ten && <small>{k.ten}</small>}
                    {chuKichThuoc(k.dai_cm, k.rong_cm) && <small>{chuKichThuoc(k.dai_cm, k.rong_cm)}</small>}
                    {k.dang_o && <small>Đang ở {k.dang_o}</small>}
                  </div>
                ))}
                <span className={cv.khuon_da_nhan ? "nv-xong" : "nv-canh"}>
                  {cv.khuon_da_tra ? "Đã trả khuôn."
                    : cv.khuon_yeu_cau?.loai === "XUAT" ? `Đã gửi yêu cầu xuất khuôn ${cv.khuon_yeu_cau.ma}, chờ kho xuất.`
                      : cv.khuon_yeu_cau ? `Đã gửi yêu cầu nhập lại khuôn ${cv.khuon_yeu_cau.ma}, chờ kho nhập.`
                        : cv.khuon_da_nhan ? "Đã nhận khuôn"
                          : khuon.trongKho ? "Đang ở kho khuôn" : "Chưa nhận khuôn"}
                </span>
                {/* Đang chạy / đã xong mà chưa tích nhận, lại thiếu quyền: nói ra, đừng để dòng trống trơn. */}
                {tt !== "released" && tt !== "paused" && !cv.khuon_da_nhan && !khuon.choXuat && !khuon.duocXinXuat && !khuon.duocNhan && (
                  <small>
                    {khuon.trongKho ? "Cần quyền Kho ở tổ này mới yêu cầu xuất được"
                      : chuaGiaoChoToi ? "Việc chưa giao cho bạn, quyền của bạn ở tổ này là “Của tôi”"
                        : "Cần quyền Thực hiện lệnh ở tổ này mới xác nhận được"}
                  </small>
                )}
                {!khuonOVuong && !cv.khuon_da_nhan && !khuon.choXuat && (khuon.duocXinXuat || khuon.duocNhan) && (
                  <Button variant="secondary" disabled={busy}
                    onClick={khuon.duocXinXuat ? onYeuCauXuatKhuon : onNhanKhuon}>
                    {khuon.tenNut}
                  </Button>
                )}
                {cv.khuon_da_nhan && !cv.khuon_da_tra && done && khuon.duocTra && (
                  <button type="button" className="nv-lk" onClick={onTraKhuon} disabled={busy}>Trả khuôn</button>
                )}
              </dd>
            </>
          )}

          {hep && cv.khach_hang && (
            <>
              <dt>Khách</dt>
              <dd>{tachKhach(cv.khach_hang).map((k) => <span key={k} className="nv-khach">{k}</span>)}</dd>
            </>
          )}
        </dl>
      </section>

      <section className="nv-the nv-k-qc" aria-label="Quy cách">
          <div className="nv-the__dau"><h3 className="nv-the__h">Quy cách</h3></div>
          {dongHien.length > 0 && (
            <dl className="nv-kv">
              {dongHien.map(([k, nhan, chu]) => (
                <div key={k} className="nv-kv__cap">
                  <dt>{nhan}</dt>
                  <dd>{chu.split("\n").map((d) => <span key={d} className="nv-dong">{d}</span>)}</dd>
                </div>
              ))}
            </dl>
          )}
          {moQc && (qc?.muc_a?.length || qc?.muc_b?.length) ? (
            <div className="khsx-kv khsx-kv--span thsx-muc nv-muc">
              <span className="khsx-kv__key">Mực in</span>
              <MucInHang mucA={qc.muc_a ?? []} mucB={qc.muc_b ?? []}
                quyCachIn={qc.cach_in ?? (qc.muc_b?.length ? "hai_mat" : "mot_mat")} disabled onChange={() => {}} />
            </div>
          ) : null}
          <div className="nv-the__chan">
            <button type="button" className="nv-lk" aria-expanded={moQc} onClick={() => setMoQc((o) => !o)}>
              {moQc ? "Thu gọn" : "Xem đủ thông số"}
            </button>
          </div>
        </section>

      <section className="nv-the nv-k-tep">
        <ThsxTepLenh congViecId={cv.id} dinhKemDem={dinhKemDem} />
      </section>
    </aside>
  );
}
