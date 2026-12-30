// Nút Duyệt trên một dòng danh sách mà bước đó còn phải gõ: mở đúng hộp Duyệt của chứng từ.
import { useEffect, useRef, useState } from "react";

import { ApiError } from "../../api/client";
import { duyetViecApi, type ChiTietViec } from "../../api/duyetViec";
import { phatToast } from "../../lib/toastNoi";
import { ThanhQuyet } from "./ThanhQuyet";

export function HopDuyetMot({ token, taskId, onDong, onDuyet }: {
  token: string;
  taskId: string | null;
  onDong: () => void;
  onDuyet?: () => void;
}) {
  const [viec, setViec] = useState<ChiTietViec | null>(null);
  const dong = useRef(onDong);
  dong.current = onDong;
  useEffect(() => {
    setViec(null);
    if (!taskId) return;
    let bo = false;
    duyetViecApi.chiTiet(token, taskId)
      .then((v) => { if (!bo) setViec(v); })
      .catch((e) => {
        if (bo) return;
        phatToast(e instanceof ApiError ? e.message : "Chưa mở được. Thử lại.", "warn");
        dong.current();
      });
    return () => { bo = true; };
  }, [token, taskId]);
  if (!viec || viec.taskId !== taskId) return null;
  return (
    <ThanhQuyet token={token} viec={viec} chiHop={{ onDong }}
      onDuyet={() => { onDuyet?.(); onDong(); }} />
  );
}
