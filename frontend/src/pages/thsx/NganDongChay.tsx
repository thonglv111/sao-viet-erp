// Khối "Nhận từ | Tổ mình | Giao sang" của ngăn Việc của tổ (mẫu `viec-cua-to-mot-man.html`).
// Mọi nguồn vào và nơi giao tới đều hiện (tuyến rẽ nhánh, bước tách nhiều lần chạy). Số là số thật
// đang chờ nhận / đã nhận / đã giao, không suy từ vị trí hàng trên tuyến (28/12/2026).
import { useState, type Ref } from "react";
import type { SxBanGiao, SxWorkItemChiTiet } from "../../api/client";
import { useTat } from "../../auth/permissions";
import { Button } from "../../components/Button";
import { num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import {
  BanGiaoBang, BanGiaoForm, BanGiaoRow, choBenNhan, noiChangSau, type ThsxExec,
} from "../ThsxExecPanels";
import { GiaCongChoVe } from "../thue-gia-cong/GiaCongChoVe";
import { viTriHang } from "../thsxTuyen";
import { oDuoi } from "./DaiHangToiDau";

const TT_BUOC: Record<string, string> = { completed: "Đã xong", running: "Đang chạy", paused: "Tạm dừng" };

const lanChay = (so: number, tong: number) => (tong > 1 ? `lần ${so} trên ${tong}` : null);

export function NganDongChay({ chiTiet, busy, exec, tenTo, moSanNhan = false, khoiRef }: {
  chiTiet: SxWorkItemChiTiet; busy: boolean; exec: ThsxExec; tenTo?: string;
  /** Mở sẵn bảng lần nhận — vào ngăn từ dấu "có bàn giao chờ nhận". */
  moSanNhan?: boolean;
  khoiRef?: Ref<HTMLElement>;
}) {
  const boKcs = useTat()("kcs");
  const cv = chiTiet.cong_viec;
  const den = chiTiet.ban_giao_den ?? [];
  const di = chiTiet.ban_giao_di ?? [];
  const truoc = chiTiet.cong_doan_truoc ?? [];
  const chang = chiTiet.ban_giao_chang_sau ?? [];
  const buocCuoi = chang.length === 0;
  const nhapKho = buocCuoi ? chiTiet.nhap_kho : null;
  const canXacNhan = !!chiTiet.quyen?.confirm_output;
  const canThucHien = !!chiTiet.quyen?.run_order;

  const [moNhan, setMoNhan] = useState(moSanNhan);
  const [moGiao, setMoGiao] = useState(false);
  const [moBuoc, setMoBuoc] = useState(false);
  const [formGiao, setFormGiao] = useState(false);
  // Gửi kho xong mà số mới chưa về thì nút vẫn khoá, khỏi bấm lần hai theo số cũ.
  const [daGui, setDaGui] = useState<SxWorkItemChiTiet["nhap_kho"]>(null);

  const dvCua = (ma: string | null | undefined) => (ma ? ` ${nhanChangLenh(ma, cv.don_vi_tinh)}` : "");
  const voiDv = (n: number, ma: string | null | undefined) => `${num(n)}${dvCua(ma)}`;
  const tong = (ds: SxBanGiao[]) => ds.reduce((s, g) => s + g.so_luong, 0);

  const dvRa = chiTiet.san_luong.don_vi ?? cv.don_vi_ra ?? null;
  const choNhan = den.filter(choBenNhan);
  const daNhan = den.filter((g) => !choBenNhan(g));
  const choSau = di.filter(choBenNhan);
  const sauNhan = di.filter((g) => !choBenNhan(g));
  const conLai = Math.max(0, chiTiet.san_luong.tong_tot - chiTiet.san_luong.da_giao);
  const dauLenh = truoc.length === 0;
  // Bài ghép toả ra: các lệnh nhận cùng một lô tờ, cộng lại là đếm trùng — ghi số theo từng nơi nhận.
  const theoNoiNhan = !!chiTiet.chia_sang_lenh;
  const soCuaNoi = (id: number) => {
    const cua = di.filter((g) => g.doi_tac_cong_viec_id === id);
    const cho = cua.filter(choBenNhan);
    const xong = cua.filter((g) => !choBenNhan(g));
    return (
      <>
        {cho.length > 0 && <span className="nv-canh">{voiDv(tong(cho), cho[0].don_vi)} chờ tổ sau nhận</span>}
        {xong.length > 0 && <span className="nv-xong">Đã nhận {voiDv(tong(xong), xong[0].don_vi)}</span>}
      </>
    );
  };

  const dai = chiTiet.routing ?? [];
  const viTri = viTriHang(dai, cv.id, cv.step_key);
  const duoi = oDuoi(chiTiet.dai_duoi, (d) => nhanChangLenh(d, cv.don_vi_tinh));
  const toMinh = (viTri ? dai[viTri.m - 1]?.to_ten : null) ?? tenTo;

  const guiKho = async () => {
    if (!nhapKho) return;
    if (await exec.guiNhapKho(cv.id, `Đã gửi nhập kho ${voiDv(nhapKho.con_gui, dvRa)}.`)) setDaGui(nhapKho);
  };

  return (
    <section className="nv-the nv-k-day" aria-label="Nhận và giao" ref={khoiRef}>
      <div className="nv-day">
        <div className="nv-o">
          <span className="nv-mo">Nhận từ</span>
          {dauLenh ? (
            <div className="nv-o__muc">
              <span>Kho</span>
              <span className="nv-mo">Vật tư theo phiếu xuất</span>
            </div>
          ) : truoc.map((c) => (
            <div key={c.cong_viec_id} className="nv-o__muc">
              <span>{c.ten_cong_doan}</span>
              {lanChay(c.phan_doan_so, c.phan_doan_tong) && <span className="nv-mo">{lanChay(c.phan_doan_so, c.phan_doan_tong)}</span>}
              {c.to_ten && <span className="nv-mo">{c.to_ten}</span>}
              {c.cung_to && <span className="nv-mo">Cùng tổ, không cần giao nhận</span>}
            </div>
          ))}
          <div className="nv-o__duoi">
            {canXacNhan && choNhan.map((g) => (
              <Button key={g.id} variant="secondary" disabled={busy}
                onClick={() => void exec.xacNhanBanGiao(g.id, g.version)}>
                {g.trang_thai === "confirmed" ? "Xác nhận lại" : "Nhận"} {voiDv(g.so_luong, g.don_vi)}
              </Button>
            ))}
            {!canXacNhan && choNhan.length > 0 && (
              <>
                <span className="nv-canh">{voiDv(tong(choNhan), choNhan[0].don_vi)} chờ tổ mình nhận</span>
                <span className="nv-mo">Xác nhận nhận hàng cần quyền Xác nhận sản lượng của tổ.</span>
              </>
            )}
            {den.length > 0 ? (
              <button type="button" className="nv-lk" aria-expanded={moNhan} onClick={() => setMoNhan((o) => !o)}>
                {daNhan.length > 0 ? `Đã nhận ${voiDv(tong(daNhan), daNhan[0].don_vi)}` : "Xem lần giao"}
              </button>
            ) : dauLenh ? (
              cv.nhan != null && cv.nhan > 0 && <span className="nv-mo">Đã nhận {voiDv(cv.nhan, cv.don_vi_vao)}</span>
            ) : truoc.some((c) => !c.cung_to) && <span className="nv-mo">Chưa có lần giao nào</span>}
          </div>
        </div>

        <div className="nv-o nv-o--minh">
          <span className="nv-mo">Tổ mình</span>
          <div className="nv-o__muc">
            <span>{cv.ten_cong_doan}</span>
            {toMinh && <span className="nv-mo">{toMinh}</span>}
          </div>
          <div className="nv-o__duoi">
            {viTri && (
              <button type="button" className="nv-lk" aria-expanded={moBuoc} onClick={() => setMoBuoc((o) => !o)}>
                Bước {viTri.m} trên {viTri.tong}, {moBuoc ? "thu gọn" : "xem tất cả"}
              </button>
            )}
          </div>
        </div>

        <div className="nv-o">
          <span className="nv-mo">{buocCuoi ? "Gửi về" : "Giao sang"}</span>
          {buocCuoi ? (
            <div className="nv-o__muc">
              {nhapKho || !boKcs ? <span>Kho thành phẩm</span> : <span>Không giao tiếp</span>}
              <span className="nv-mo">
                {nhapKho || boKcs ? "Bước cuối của lệnh" : "Đề nghị nhập kho ở tab KCS"}
              </span>
            </div>
          ) : chang.map((c) => (
            <div key={c.cong_viec_id} className="nv-o__muc">
              <span>{c.ten_cong_doan}</span>
              {c.lsx_ma && <span className="nv-mo">{c.lsx_ma}</span>}
              {lanChay(c.phan_doan_so, c.phan_doan_tong) && <span className="nv-mo">{lanChay(c.phan_doan_so, c.phan_doan_tong)}</span>}
              {noiChangSau(c) && <span className="nv-mo">{noiChangSau(c)}</span>}
              {theoNoiNhan && soCuaNoi(c.cong_viec_id)}
            </div>
          ))}
          <div className="nv-o__duoi">
            {nhapKho && (
              <>
                {nhapKho.con_gui > 0 && (canThucHien ? (
                  <Button variant="secondary" disabled={busy || daGui === nhapKho} onClick={() => void guiKho()}>
                    Gửi kho {voiDv(nhapKho.con_gui, dvRa)}
                  </Button>
                ) : <span className="nv-canh">{voiDv(nhapKho.con_gui, dvRa)} chưa gửi kho</span>)}
                {nhapKho.da_gui > 0 ? (
                  <>
                    <span>Đã gửi kho {voiDv(nhapKho.da_gui, dvRa)}</span>
                    <span className="nv-xong">Kho đã nhận {voiDv(nhapKho.da_nhan, dvRa)}</span>
                  </>
                ) : nhapKho.con_gui <= 0 && <span className="nv-mo">Chưa có hàng gửi kho</span>}
              </>
            )}
            {!buocCuoi && (
              <>
                {conLai > 0 && (canXacNhan ? (
                  <Button variant="secondary" disabled={busy} aria-haspopup="dialog" onClick={() => setFormGiao(true)}>
                    Giao {voiDv(conLai, dvRa)}
                  </Button>
                ) : <span className="nv-canh">{voiDv(conLai, dvRa)} chưa giao</span>)}
                {theoNoiNhan && di.length > 0 && (
                  <button type="button" className="nv-lk" aria-expanded={moGiao} onClick={() => setMoGiao((o) => !o)}>
                    Xem lần giao
                  </button>
                )}
                {!theoNoiNhan && choSau.length > 0 && (
                  <button type="button" className="nv-lk nv-canh" aria-expanded={moGiao} onClick={() => setMoGiao((o) => !o)}>
                    {voiDv(tong(choSau), choSau[0].don_vi)} chờ tổ sau nhận
                  </button>
                )}
                {!theoNoiNhan && sauNhan.length > 0 && (
                  <button type="button" className="nv-lk nv-xong" aria-expanded={moGiao} onClick={() => setMoGiao((o) => !o)}>
                    Đã nhận {voiDv(tong(sauNhan), sauNhan[0].don_vi)}
                  </button>
                )}
                {di.length === 0 && conLai <= 0 && <span className="nv-mo">Chưa giao</span>}
              </>
            )}
          </div>
        </div>
      </div>

      <GiaCongChoVe truoc={truoc} />

      {moNhan && den.length > 0 && (
        <div className="nv-bang">
          <h3 className="nv-bang__h">Các lần nhận</h3>
          <BanGiaoBang phia="den">
            {[...choNhan, ...daNhan].map((g) => (
              <BanGiaoRow key={g.id} g={g} phia="den" dvt={cv.don_vi_tinh} canAssign={false} busy={busy} exec={exec} />
            ))}
          </BanGiaoBang>
        </div>
      )}
      {moGiao && di.length > 0 && (
        <div className="nv-bang">
          <h3 className="nv-bang__h">Các lần giao</h3>
          <BanGiaoBang phia="di">
            {di.map((g) => (
              <BanGiaoRow key={g.id} g={g} phia="di" dvt={cv.don_vi_tinh} canAssign={canXacNhan} busy={busy} exec={exec}
                batches={chiTiet.san_luong.batches} conLai={conLai} />
            ))}
          </BanGiaoBang>
        </div>
      )}
      {moBuoc && (
        <ol className="nv-buoc" aria-label="Các bước của lệnh">
          {dai.map((o, i) => (
            <li key={`${o.thu_tu}-${o.step_key ?? i}`} className={viTri && i + 1 === viTri.m ? "is-minh" : undefined}
              aria-current={viTri && i + 1 === viTri.m ? "step" : undefined}>
              <span className="nv-mo">{i + 1}</span>
              <span>{o.ten_cong_doan}{o.thue_ngoai && <span className="nv-mo nv-buoc__ngoai">Thuê ngoài</span>}</span>
              <span className="nv-mo nv-buoc__to">{o.to_ten}</span>
              <span className={o.trang_thai === "completed" ? "nv-xong" : TT_BUOC[o.trang_thai] ? undefined : "nv-mo"}>
                {TT_BUOC[o.trang_thai] ?? "Chưa bắt đầu"}
              </span>
            </li>
          ))}
          {duoi && (
            <li className="nv-buoc__duoi">
              <span />
              <span>{duoi.ten}</span>
              <span className="nv-buoc__to" />
              <span className="nv-mo">{duoi.so.map((s) => <span key={s}>{s}</span>)}</span>
            </li>
          )}
        </ol>
      )}

      {formGiao && !buocCuoi && (
        <BanGiaoForm chiTiet={chiTiet} conLai={conLai} busy={busy} onXong={() => setFormGiao(false)} exec={exec} />
      )}
    </section>
  );
}
