// Đơn của một việc "Lập đơn hàng bán": đơn nháp đang dở (của mình hay của người giữ việc trước) thì mở lại,
// chưa có thì lập từ báo giá. Máy chủ chỉ cho một đơn mỗi báo giá: lập hỏng mà việc đã có đơn nháp nghĩa là
// chỗ khác (thẻ khác, người khác) vừa lập xong.
import { api } from "../../api/client";
import { viecDuocGiaoApi, type ViecDuocGiao } from "../../api/viecDuocGiao";

const nhapCua = (v: ViecDuocGiao) => (v.item.summary as { drafts?: { id: number }[] }).drafts?.[0]?.id;

export async function donCuaViec(token: string, viec: ViecDuocGiao): Promise<{ id: number; moi: boolean }> {
  const nhap = nhapCua(viec);
  if (nhap) return { id: nhap, moi: false };
  try {
    const don = await api.orders.create(token, { quotation_id: viec.item.source.id });
    return { id: don.id, moi: true };
  } catch (e) {
    const vua = await viecDuocGiaoApi.xem(token, viec.item.id).then(nhapCua, () => undefined);
    if (vua) return { id: vua, moi: false };
    throw e;
  }
}
