// Kết quả KCS của bước đang chọn, bản gọn cho trang một lệnh (15/12/2026). Cùng dữ liệu và cùng luật với
// `ThsxKetQuaKcs` (tab KCS của Việc của tổ): chỉ lỗi tổ chịu, lỗi bắt ở bước sau gắn "Bắt ở …", mở ra là tổ
// đã xem. Khác ở cách bày: một dòng tóm tắt (tổng lỗi, KCS đạt, đã đề nghị nhập kho), mỗi lỗi một dòng, ảnh lỗi
// là ảnh nhỏ trong dòng, bấm mở hộp xem trước. Số tốt tổ ghi không nhắc lại vì đầu bước đã có "Đã làm".
// Chưa có lỗi và không phải công đoạn cuối thì không vẽ gì.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError, anhNho, api, type SxKcsCongViec } from "../../api/client";
import { useAuth } from "../../auth/useAuth";
import { XemTruoc } from "../../components/DinhKemTep";
import { ChipTT } from "../../components/LuoiDs";
import { Icon } from "../../components/Icons";
import type { TepXem } from "../../components/tepDinhKem";
import { loiCuaTo } from "../kcs/KcsLanKiemList";
import { num } from "../keHoachSxShared";
import { nhanChangLenh, nhanDonVi } from "../lsxBuoc";

function ngayNgan(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}/${m[2]}` : "";
}

function AnhNho({ ten, url, onXem }: { ten: string; url: string; onXem: () => void }) {
  const [hong, setHong] = useState(false);
  const src = anhNho(url);
  return (
    <button type="button" className="sxx-kq__anh" onClick={onXem} title={`Xem ảnh ${ten}`} aria-label={`Xem ảnh ${ten}`}>
      {src && !hong ? <img src={src} alt="" loading="lazy" onError={() => setHong(true)} /> : <Icon name="camera" size={14} />}
    </button>
  );
}

export function KcsCuaBuoc({ congViecId, kcsTick, donViTinh, onXem }: {
  congViecId: number;
  kcsTick?: number;
  donViTinh?: string | null;
  /** Có quyền xem lỗi KCS thì mở bước là ghi "tổ đã xem" cho mọi lỗi chưa xem. */
  onXem?: (loiIds: number[]) => void;
}) {
  const { token } = useAuth();
  const [data, setData] = useState<SxKcsCongViec | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [xem, setXem] = useState<TepXem | null>(null);
  const daGui = useRef(new Set<number>());

  useEffect(() => {
    if (!token) return;
    let alive = true;
    api.sanXuat.kcsCongViec(token, congViecId)
      .then((r) => { if (alive) { setData(r); setLoi(null); } })
      .catch((e) => { if (alive) setLoi(e instanceof ApiError ? e.message : "Không tải được lỗi KCS."); });
    return () => { alive = false; };
  }, [token, congViecId, kcsTick]);

  useEffect(() => {
    if (!data || data.cong_viec_id !== congViecId || !onXem) return;
    const ids = [...data.lan_kiem, ...(data.lan_kiem_buoc_sau ?? [])].flatMap((lk) => lk.loi)
      .filter((l) => !l.da_xem_luc && !daGui.current.has(l.id))
      .map((l) => l.id);
    if (ids.length === 0) return;
    ids.forEach((id) => daGui.current.add(id));
    onXem(ids);
  }, [data, congViecId, onXem]);

  if (loi) return <p className="sxx-kq__trong" role="alert">{loi}</p>;
  if (!data || data.cong_viec_id !== congViecId) return null;
  const dong = loiCuaTo(congViecId, data.lan_kiem, data.lan_kiem_buoc_sau);
  const cuoi = data.cuoi ?? null;
  if (dong.length === 0 && !cuoi) return null;

  const tong = dong.reduce((t, d) => t + d.l.so_luong, 0);
  const dv = new Set(dong.map((d) => d.l.don_vi ?? d.lk.don_vi));
  const nhanTong = dv.size === 1 ? `${num(tong)} ${nhanDonVi([...dv][0])}` : `${dong.length} lỗi`;
  const dvCuoi = cuoi ? nhanChangLenh(cuoi.don_vi, donViTinh) : "";

  return (
    <section className="sxx-kq" aria-label="Kết quả KCS">
      <div className="sxx-kq__dau">
        <h4>KCS</h4>
        {dong.length > 0 && <span><span className="sxx-mu">Lỗi</span><span className="sxx-do">{nhanTong}</span></span>}
        {cuoi && <span><span className="sxx-mu">Đạt</span>{num(cuoi.dat)} {dvCuoi}</span>}
        {cuoi && <span><span className="sxx-mu">Đã đề nghị nhập kho</span>{num(cuoi.da_de_nghi_kho)} {dvCuoi}</span>}
      </div>
      {dong.length > 0 && (
        <ul className="sxx-kq__ds">
          {dong.map(({ lk, l }) => (
            <li key={l.id} className="sxx-kq__loi">
              <span className="sxx-kq__mota">{l.mo_ta || "Lỗi"}</span>
              <span className="sxx-do">{num(l.so_luong)} {nhanDonVi(l.don_vi ?? lk.don_vi)}</span>
              {lk.cong_viec_id != null && lk.cong_viec_id !== congViecId && (
                <span className="sxx-kq__phu">Bắt ở {lk.cong_doan_ten ?? "công đoạn sau"}</span>
              )}
              <span className="sxx-kq__phu">{lk.nguoi_kiem ?? ""} {ngayNgan(lk.luc)}</span>
              {!l.da_xem_luc && <ChipTT mau="vang">chưa xem</ChipTT>}
              {l.anh.length > 0 && (
                <span className="sxx-kq__anhs">
                  {l.anh.map((a) => (
                    <AnhNho key={a.id} ten={a.file_name} url={a.file_url}
                      onXem={() => setXem({ ten_tep: a.file_name, file_url: a.file_url, content_type: a.file_type ?? null })} />
                  ))}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {xem && createPortal(<XemTruoc tep={xem} onDong={() => setXem(null)} />, document.body)}
    </section>
  );
}
