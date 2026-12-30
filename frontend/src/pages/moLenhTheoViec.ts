/** Việc "Lập lệnh sản xuất" mở ra đâu: đúng một lệnh chưa Sẵn sàng thì mở lệnh đó, nhiều lệnh thì lọc danh sách
 *  theo đơn; không còn lệnh nào chưa Sẵn sàng thì việc còn lại là dòng chưa có lệnh. */
export type NoiMo = { kieu: "lenh"; id: number } | { kieu: "danh-sach" } | { kieu: "chua-co-lenh" };

export function moLenhTheoViec(lenh: { id: number; trang_thai: string }[]): NoiMo {
  const cho = lenh.filter((x) => x.trang_thai === "nhap" || x.trang_thai === "cho_bo_sung");
  if (cho.length === 1) return { kieu: "lenh", id: cho[0].id };
  return cho.length ? { kieu: "danh-sach" } : { kieu: "chua-co-lenh" };
}
