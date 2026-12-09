// Hộp "Bản app" của tab Máy chấm công (spec 05/12/2026, sửa 06/12 lần 2). Chỉ đọc: deploy staging tự build bản
// Android và tự nạp, không ai nhập gì ở đây. Chỉ người có ô cham_cong:approve_devices vào được tab này, máy chủ
// cũng đòi đúng ô đó ở GET /app-config.
import { useEffect, useState } from "react";
import { Check, Copy, FileArchive } from "lucide-react";
import { ApiError, api, type AppConfig } from "../../../../api/client";

function dungLuong(byte: number | null): string {
  if (!byte || byte <= 0) return "";
  const mb = byte / (1024 * 1024);
  return mb >= 10 ? `${Math.round(mb)} MB` : `${mb.toFixed(1).replace(".", ",")} MB`;
}

/** "14:20 06/12/2026" theo giờ máy người xem. */
function gioBuild(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const hai = (n: number) => String(n).padStart(2, "0");
  return `${hai(d.getHours())}:${hai(d.getMinutes())} ${hai(d.getDate())}/${hai(d.getMonth() + 1)}/${d.getFullYear()}`;
}

function loiChu(e: unknown, macDinh: string): string {
  return e instanceof ApiError || e instanceof Error ? e.message : macDinh;
}

/** Ô link chỉ đọc kèm nút Sao chép. */
function LinkChep({ link, nhan }: { link: string; nhan: string }) {
  const [daChep, setDaChep] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  async function saoChep() {
    try {
      await navigator.clipboard.writeText(link);
      setLoi(null);
      setDaChep(true);
      setTimeout(() => setDaChep(false), 2000);
    } catch {
      setLoi("Trình duyệt không cho sao chép, hãy chọn link rồi nhấn Ctrl+C.");
    }
  }
  return (
    <>
      <div className="cc-app-chep">
        <input
          className="input cc-app-o"
          readOnly
          value={link}
          aria-label={nhan}
          onFocus={(e) => e.currentTarget.select()}
        />
        <button type="button" className="btn btn--ghost cc-app-nut-chep" onClick={() => void saoChep()}>
          {daChep ? <Check size={14} /> : <Copy size={14} />}
          {daChep ? "Đã chép" : "Sao chép"}
        </button>
      </div>
      {loi && (
        <span className="cc-app-loi" role="alert">
          {loi}
        </span>
      )}
    </>
  );
}

export function CaiDatAppModal({ token, onClose }: { token: string; onClose: () => void }) {
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const linkTaiApp = `${window.location.origin}/#tai-app`;

  useEffect(() => {
    let huy = false;
    api.attendance
      .getAppConfig(token)
      .then((c) => !huy && setCfg(c))
      .catch((e: unknown) => !huy && setLoi(loiChu(e, "Không đọc được thông tin bản app.")));
    return () => {
      huy = true;
    };
  }, [token]);

  const coApk = !!cfg && !!cfg.apk_ten_tep && !!cfg.apk_phien_ban;
  const luc = gioBuild(cfg?.apk_luc ?? null);

  return (
    <div className="ns-modal" role="dialog" aria-modal="true" aria-label="Bản app">
      <div className="ns-modal__box cc-app-box">
        <header className="ns-modal__head">
          <h2 className="cc-app-tieude">Bản app</h2>
          <button className="ns-modal__x" onClick={onClose} aria-label="Đóng">
            ×
          </button>
        </header>
        <div className="ns-modal__body cc-app-body">
          {loi && (
            <div className="banner banner--error" role="alert">
              {loi}
            </div>
          )}
          {!cfg && !loi && <p className="cc-app-goi-y">Đang tải…</p>}
          {cfg && (
            <>
              <section className="cc-app-nhom" aria-label="Bản Android">
                <h3 className="cc-app-nhom__tieu">Bản Android</h3>
                {coApk ? (
                  <div className="cc-app-the">
                    <div className="cc-app-the__hang">
                      <FileArchive size={20} className="cc-app-the__icon" />
                      <div className="cc-app-the__chu">
                        <span className="cc-app-the__ten" title={cfg.apk_ten_tep ?? undefined}>
                          {cfg.apk_ten_tep}
                        </span>
                        <span className="cc-app-the-nho-hang">
                          <span className="cc-app-the-nho">Bản {cfg.apk_phien_ban}</span>
                          {cfg.apk_kich_thuoc ? <span className="cc-app-the-nho">{dungLuong(cfg.apk_kich_thuoc)}</span> : null}
                        </span>
                        {luc && <span className="cc-app-goi-y">Tự build lúc {luc}</span>}
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="cc-app-goi-y">Chưa có bản Android. Bản đầu tiên tự build ở lần deploy staging tới.</p>
                )}
              </section>

              <section className="cc-app-nhom" aria-label="Bản iPhone">
                <h3 className="cc-app-nhom__tieu">Bản iPhone</h3>
                {cfg.link_ios ? (
                  <LinkChep link={cfg.link_ios} nhan="Link TestFlight" />
                ) : (
                  <p className="cc-app-goi-y">
                    Chưa có bản iPhone. Cần tài khoản Apple Developer của công ty để đưa app lên TestFlight.
                  </p>
                )}
              </section>

              <section className="cc-app-nhom" aria-label="Link gửi nhân viên">
                <h3 className="cc-app-nhom__tieu">Link gửi nhân viên</h3>
                <LinkChep link={linkTaiApp} nhan="Link trang tải app" />
                <span className="cc-app-goi-y">Mở được khi chưa đăng nhập.</span>
              </section>
            </>
          )}
        </div>
        <footer className="ns-modal__foot cc-app-chan">
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Đóng
          </button>
        </footer>
      </div>
    </div>
  );
}
