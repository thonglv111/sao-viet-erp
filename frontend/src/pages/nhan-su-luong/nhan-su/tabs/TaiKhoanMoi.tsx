// Bản cài tắt phân hệ lương: gõ tài khoản ngân hàng MỚI cho nhân viên. Máy chủ chỉ nói đã có số hay chưa,
// không trả số đang có; ô để trống là giữ nguyên.
import { useEffect, useState, type FormEvent } from "react";
import { CreditCard } from "lucide-react";
import { api, type TaiKhoanCoChua } from "../../../../api/client";
import { Button } from "../../../../components/Button";
import { Field } from "../components/form-fields";
import { errMsg } from "../shared/helpers";

const nhac = (co: boolean, ten: string) =>
  co ? `Đã có ${ten}. Để trống là giữ nguyên.` : `Chưa có ${ten}.`;

export function TaiKhoanMoi({ token, employeeId }: { token: string; employeeId: number }) {
  const [co, setCo] = useState<TaiKhoanCoChua | null>(null);
  const [so, setSo] = useState("");
  const [nganHang, setNganHang] = useState("");
  const [busy, setBusy] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [daLuu, setDaLuu] = useState(false);

  useEffect(() => {
    let song = true;
    api.employees.taiKhoan(token, employeeId).then(
      (kq) => song && setCo(kq),
      (e) => song && setLoi(errMsg(e)),
    );
    return () => {
      song = false;
    };
  }, [token, employeeId]);

  async function luu(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setLoi(null);
    try {
      setCo(await api.employees.doiTaiKhoan(token, employeeId, { bank_account: so, bank_name: nganHang }));
      setSo("");
      setNganHang("");
      setDaLuu(true);
    } catch (err) {
      setLoi(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  const go = (dat: (v: string) => void) => (v: string) => {
    dat(v);
    setDaLuu(false);
  };

  return (
    <form className="ns-info-card ns2-taikhoan" onSubmit={luu}>
      <h4 className="ns-info-card__title">
        <CreditCard size={14} /> Tài khoản ngân hàng
      </h4>
      {loi && <div className="banner banner--error">{loi}</div>}
      {co && (
        <>
          <div className="ns-grid">
            <Field label="Số tài khoản mới" hint={nhac(co.co_so_tai_khoan, "số tài khoản")}>
              <input value={so} maxLength={30} autoComplete="off" onChange={(e) => go(setSo)(e.target.value)} />
            </Field>
            <Field label="Ngân hàng mới" hint={nhac(co.co_ngan_hang, "tên ngân hàng")}>
              <input value={nganHang} maxLength={100} autoComplete="off"
                onChange={(e) => go(setNganHang)(e.target.value)} />
            </Field>
          </div>
          <div className="ns2-editfoot">
            {daLuu && <span role="status">Đã lưu.</span>}
            <Button variant="accent" type="submit" loading={busy} disabled={!so.trim() && !nganHang.trim()}>
              {busy ? "Đang lưu…" : "Lưu tài khoản"}
            </Button>
          </div>
        </>
      )}
    </form>
  );
}
