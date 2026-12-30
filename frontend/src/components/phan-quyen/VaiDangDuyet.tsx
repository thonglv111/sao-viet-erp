// Khối chỉ đọc ở trang vai: các bước duyệt mà vai này là nguồn, theo bản luồng đang chạy.
// Sửa ai duyệt thì sang Quy trình duyệt; ở đây không có ô tích nào.
import { useEffect, useState } from "react";
import { api, type VaiDuyet } from "../../api/client";
import "./vai-dang-duyet.css";

export function VaiDangDuyet({ token, vaiId, onMo }: {
  token: string | null;
  vaiId: number;
  /** Không truyền khi người xem không được mở màn Quy trình duyệt: dòng chỉ để đọc. */
  onMo?: (loai: string) => void;
}) {
  const [du, setDu] = useState<VaiDuyet | null>(null);
  const [loi, setLoi] = useState(false);

  useEffect(() => {
    let bo = false;
    setDu(null);
    setLoi(false);
    if (!token) return;
    api.rbac
      .vaiDuyet(token, vaiId)
      .then((d) => !bo && setDu(d))
      .catch(() => !bo && setLoi(true));
    return () => {
      bo = true;
    };
  }, [token, vaiId]);

  return (
    <section className="vdd">
      <p className="eyebrow depts__matrix-label">Vai này đang duyệt</p>
      {loi && <p className="vdd__chu" role="alert">Không tải được các bước duyệt của vai.</p>}
      {du && du.dong.length === 0 && <p className="vdd__chu">Vai này chưa duyệt bước nào.</p>}
      {du && du.dong.length > 0 && (
        <ul className="vdd__ds">
          {du.dong.map((d, i) => {
            const noiDung = (
              <>
                <span className="vdd__loai">{d.tenLoai}</span>
                <span className="vdd__buoc">{d.buoc}</span>
              </>
            );
            return (
              <li key={`${d.loai}-${i}`}>
                {onMo ? (
                  <button type="button" className="vdd__dong vdd__dong--mo" onClick={() => onMo(d.loai)}>
                    {noiDung}
                  </button>
                ) : (
                  <div className="vdd__dong">{noiDung}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {du?.coTruongNguoiGui && (
        <p className="vdd__chu">Chưa tính các bước do trưởng đơn vị của người gửi duyệt.</p>
      )}
    </section>
  );
}
