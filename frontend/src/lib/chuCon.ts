/** Chữ gọi sản phẩm trên tờ in: "con", bản cài bật `chu_bat` (In Hà Phương) thì "bát". Cùng luật với
 *  `chu_con` ở `backend/app/phan_he.py`. Chỉ đổi CHỮ người dùng thấy; mã đơn vị `con`, tên trường giữ nguyên.
 *
 *  `PermissionsProvider` đặt cờ theo danh sách phân hệ của máy chủ, nên gọi hàm này LÚC VẼ, đừng gọi ở hằng
 *  đầu module (lúc ấy cờ chưa về). */
let bat = false;

export function datChuBat(giaTri: boolean): void {
  bat = giaTri;
}

export function chuCon(): string {
  return bat ? "bát" : "con";
}

/** Đầu câu, đầu cột. */
export function chuConHoa(): string {
  return bat ? "Bát" : "Con";
}
