// Trang TẢI APP công khai — mở bằng "#tai-app", KHÔNG cần đăng nhập (điện thoại chưa có app thì cũng chưa có phiên).
// Đứng riêng ngoài AppShell theo khuôn `#s=` của PublicScanPage. Chỉ đọc /api/attendance/app-info
// (phiên bản, dung lượng, link iPhone), không lộ dữ liệu nội bộ nào. Khổ điện thoại 375 px làm trước.
import { useEffect, useState, type ReactNode } from "react";
import { ApiError, api, assetUrl, type AppInfo } from "../api/client";
import logoUrl from "../assets/sao-viet-nhat-logo-mark.png";
import "./tai-app.css";

const URL_TESTFLIGHT = "https://apps.apple.com/app/testflight/id899247664";

/** Đang mở link "#tai-app" (không phân biệt hoa thường, cho phép thêm tham số phía sau). */
export function laTrangTaiApp(): boolean {
  return /^#tai-app(?:[/?&].*)?$/i.test(window.location.hash);
}

export type NenTang = "android" | "ios" | "khac";

/** Nhận Android hay iPhone theo User-Agent; máy tính thì "khac" và hiện cả hai. */
export function nenTangTheoUA(ua: string): NenTang {
  if (/iPhone|iPad|iPod/i.test(ua)) return "ios";
  if (/Android/i.test(ua)) return "android";
  return "khac";
}

function fmtDungLuong(byte: number | null): string {
  if (!byte || byte <= 0) return "";
  const mb = byte / (1024 * 1024);
  return mb >= 10 ? `${Math.round(mb)} MB` : `${mb.toFixed(1).replace(".", ",")} MB`;
}

/** `onTat`: máy chủ trả 404 (phân hệ app điện thoại tắt, vd production) thì báo lên App để rơi về luồng thường. */
export function TaiAppPage({ onTat }: { onTat?: () => void } = {}) {
  const [info, setInfo] = useState<AppInfo | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const nenTang = nenTangTheoUA(navigator.userAgent);
  const [moKia, setMoKia] = useState(false);

  useEffect(() => {
    let huy = false;
    api.attendance
      .appInfo()
      .then((r) => !huy && setInfo(r))
      .catch((e: unknown) => {
        if (huy) return;
        if (e instanceof ApiError && e.status === 404) onTat?.();
        else setLoi(e instanceof ApiError ? e.message : "Không đọc được thông tin app.");
      });
    return () => {
      huy = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const khoiAndroid = (
    <section className="taiapp__card" key="android" data-nen-tang="android">
      <h2 className="taiapp__h2">Điện thoại Android</h2>
      {!info ? null : info.co_apk ? (
        <>
          <a className="taiapp__nut" href={assetUrl("/api/attendance/app/android.apk") ?? "#"}>
            Tải app Android
          </a>
          <div className="taiapp__the-hang">
            <span className="taiapp__the">Bản {info.apk_phien_ban}</span>
            {info.apk_kich_thuoc ? <span className="taiapp__the">{fmtDungLuong(info.apk_kich_thuoc)}</span> : null}
          </div>
          <ol className="taiapp__buoc">
            <li>Mở tệp vừa tải về (trong thông báo của trình duyệt hoặc ứng dụng Tệp, mục Tải xuống).</li>
            <li>Nếu máy hỏi, bấm Cài đặt rồi bật "Cho phép cài ứng dụng không rõ nguồn" cho trình duyệt đang dùng.</li>
            <li>Quay lại bấm Cài đặt, mở app và đăng nhập bằng tài khoản của bạn.</li>
          </ol>
        </>
      ) : (
        <p className="taiapp__trong">Chưa có bản Android.</p>
      )}
    </section>
  );

  const khoiIos = (
    <section className="taiapp__card" key="ios" data-nen-tang="ios">
      <h2 className="taiapp__h2">iPhone</h2>
      {!info ? null : info.link_ios ? (
        <>
          <a className="taiapp__nut" href={URL_TESTFLIGHT}>
            Cài TestFlight
          </a>
          <a className="taiapp__nut taiapp__nut--phu" href={info.link_ios}>
            Mở link mời
          </a>
          <ol className="taiapp__buoc">
            <li>Cài TestFlight từ App Store (bỏ qua nếu máy đã có).</li>
            <li>Bấm Mở link mời, chọn Chấp nhận rồi Cài đặt.</li>
            <li>Mở app và đăng nhập bằng tài khoản của bạn.</li>
          </ol>
        </>
      ) : (
        <p className="taiapp__trong">Chưa có bản iPhone.</p>
      )}
    </section>
  );

  // Nhận ra nền tảng: thẻ của máy này đứng đầu và đầy đủ, nền tảng kia thu thành một dòng bấm để mở.
  // Máy tính (không nhận ra) thì hiện cả hai.
  let khoi: ReactNode;
  if (nenTang === "khac") {
    khoi = [khoiAndroid, khoiIos];
  } else {
    const chinh = nenTang === "ios" ? khoiIos : khoiAndroid;
    const kia = nenTang === "ios" ? khoiAndroid : khoiIos;
    khoi = (
      <>
        {chinh}
        {moKia ? (
          kia
        ) : (
          <button type="button" className="taiapp__mo" onClick={() => setMoKia(true)}>
            {nenTang === "ios" ? "Dùng Android? Xem cách cài" : "Dùng iPhone? Xem cách cài"}
          </button>
        )}
      </>
    );
  }

  return (
    <div className="taiapp">
      <header className="taiapp__brand">
        <img className="taiapp__logo" src={logoUrl} alt="" width={30} height={30} />
        <span className="taiapp__brand-text">Sao Việt Nhật</span>
      </header>
      <main className="taiapp__main">
        <div className="taiapp__head">
          <h1 className="taiapp__h1">Tải app</h1>
          <p className="taiapp__sub">
            Cài app trên điện thoại để dùng phần mềm và chấm công.
          </p>
        </div>
        {loi && (
          <div className="taiapp__loi" role="alert">
            {loi}
          </div>
        )}
        {!info && !loi && <p className="taiapp__trong">Đang tải thông tin…</p>}
        {(info || loi) && khoi}
      </main>
    </div>
  );
}
