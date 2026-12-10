// Ba việc nhân sự làm trên một ngày công (thu hồi, khôi phục, đổi ảnh đăng ký) và câu hỏi lại của từng việc.
// Dùng chung cho khung xem một ngày và màn ảnh theo người.
import { useEffect, useRef, useState } from "react";
import { api, type AnhMauKhuonMat, type AttendanceLog, type NgayChamCong } from "../../../../api/client";
import { gioPhut, khoaNgay, ngaySo, tenNguoiCua } from "../shared/ngayCong";
import { homNayVN } from "../../../../utils/ky";

export type Viec = { viec: "thu-hoi" } | { viec: "khoi-phuc" } | { viec: "mau"; luot: AttendanceLog };

const LY_DO_GOI_Y = ["Người khác chấm hộ", "Ảnh không phải nhân viên"];

export const tenLuot = (l: AttendanceLog) => `${l.check_type === "in" ? "Vào" : "Ra"} ${gioPhut(l.checked_at)}`;

/** "Hà thu hồi lúc 10:35 ngày 10/12/2026". */
export const chuThuHoi = (t: NonNullable<NgayChamCong["thu_hoi"]>) =>
  `${t.nguoi ? `${t.nguoi} thu hồi ` : ""}lúc ${gioPhut(t.luc)} ngày ${ngaySo(homNayVN(new Date(t.luc).getTime()))}`;

export function useViecNgayCong({
  token,
  ngay: n,
  onDoiNgay,
  onDoiMau,
}: {
  token: string;
  ngay: NgayChamCong | null;
  /** Ngày vừa thu hồi / khôi phục: nơi mở thay đúng dòng đó. */
  onDoiNgay: (moi: NgayChamCong) => void;
  /** Vừa đổi ảnh đăng ký: các lượt còn ảnh của người này đang được so lại. */
  onDoiMau: (employeeId: number, anh: AnhMauKhuonMat) => void;
}) {
  const [mo, setMo] = useState<Viec | null>(null);
  const [lyDo, setLyDo] = useState("");
  const [gui, setGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [canhBao, setCanhBao] = useState<string | null>(null);

  // Sang ngày khác thì bỏ ô đang mở, chữ đang gõ và lời báo của ngày cũ.
  const khoa = n ? khoaNgay(n) : null;
  useEffect(() => {
    setMo(null);
    setLyDo("");
    setLoi(null);
    setCanhBao(null);
  }, [khoa]);

  async function chay(viec: () => Promise<void>, loiMacDinh: string) {
    setGui(true);
    setLoi(null);
    try {
      await viec();
      setMo(null);
    } catch (e) {
      setLoi(e instanceof Error ? e.message : loiMacDinh);
    } finally {
      setGui(false);
    }
  }
  const thuHoi = () => {
    const chu = lyDo.trim();
    if (!n || !chu) return;
    void chay(async () => {
      onDoiNgay(await api.attendance.thuHoiNgay(token, n.employee_id, n.ngay, chu));
      setLyDo("");
    }, "Không thu hồi được.");
  };
  const khoiPhuc = () => {
    if (!n) return;
    void chay(async () => {
      onDoiNgay(await api.attendance.khoiPhucNgay(token, n.employee_id, n.ngay));
    }, "Không khôi phục được.");
  };
  const lamMau = (l: AttendanceLog) => {
    if (!n) return;
    void chay(async () => {
      const r = await api.attendance.lamAnhMau(token, l.id);
      setCanhBao(r.canh_bao);
      onDoiMau(n.employee_id, { anh_url: r.anh_url, updated_at: r.updated_at });
    }, "Không đổi được ảnh đăng ký.");
  };
  const dong = () => {
    setMo(null);
    setLoi(null);
  };

  return { mo, setMo, dong, lyDo, setLyDo, gui, loi, canhBao, thuHoi, khoiPhuc, lamMau };
}

/** Nội dung câu hỏi lại của việc đang mở. */
export function HoiViecNgay({ viec: v, ngay: n }: { viec: ReturnType<typeof useViecNgayCong>; ngay: NgayChamCong }) {
  const oLyDo = useRef<HTMLTextAreaElement>(null);
  const mo = v.mo;
  if (!mo) return null;
  const ten = tenNguoiCua(n);
  if (mo.viec === "thu-hoi") {
    return (
      <form
        className="cc-xn__hoi"
        onSubmit={(e) => {
          e.preventDefault();
          v.thuHoi();
        }}
      >
        <p>Ngày này sẽ tính là không chấm công.</p>
        <label>
          <span>Lý do thu hồi (bắt buộc)</span>
          <textarea ref={oLyDo} value={v.lyDo} onChange={(e) => v.setLyDo(e.target.value)} maxLength={300} rows={2}
            autoFocus />
        </label>
        <div className="cc-xn__duoi">
          <div className="cc-xn__goiy">
            {LY_DO_GOI_Y.map((g) => (
              <button
                key={g}
                type="button"
                className="cc-xn__goiy-nut"
                onClick={() => {
                  v.setLyDo(g);
                  oLyDo.current?.focus();
                }}
              >
                {g}
              </button>
            ))}
          </div>
          <div className="cc-xn__nut cc-xn__nut--phai">
            <button type="button" className="btn btn--ghost" onClick={v.dong} disabled={v.gui}>
              Thôi
            </button>
            <button type="submit" className="btn btn--danger" disabled={v.gui || !v.lyDo.trim()}>
              Xác nhận thu hồi
            </button>
          </div>
        </div>
      </form>
    );
  }
  return (
    <div className="cc-xn__hoi">
      <p>
        {mo.viec === "khoi-phuc"
          ? `Khôi phục công ngày ${ngaySo(n.ngay)} của ${ten}?`
          : `Dùng ảnh lượt ${tenLuot(mo.luot)} làm ảnh đăng ký? Các lượt còn ảnh của ${ten} sẽ được so lại.`}
      </p>
      <div className="cc-xn__nut">
        <button type="button" className="btn btn--ghost" onClick={v.dong} disabled={v.gui}>
          Thôi
        </button>
        <button type="button" className="btn btn--primary" disabled={v.gui}
          onClick={() => (mo.viec === "khoi-phuc" ? v.khoiPhuc() : v.lamMau(mo.luot))}>
          {mo.viec === "khoi-phuc" ? "Khôi phục" : "Đổi ảnh đăng ký"}
        </button>
      </div>
    </div>
  );
}
