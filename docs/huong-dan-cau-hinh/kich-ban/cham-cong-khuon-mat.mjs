// Mục Chấm công kèm ảnh khuôn mặt: 3e-chup, 3e-chup-xong (điện thoại), 3e-nhat-ky, 3e-mot-ngay,
// 3e-thu-hoi, 3e-theo-nguoi, 3e-ho-so. Chụp 23/12/2026.
// Chạy trong thư mục này, dùng khung chụp của cuốn Kế hoạch SX:
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs cham-cong-khuon-mat.mjs ../hinh
// CHỈ chạy trên dữ liệu mẫu có ảnh mặt là HÌNH VẼ, không chụp ảnh nhân viên thật vào tài liệu.
// Biến môi trường: ANH_MAT tệp JPEG vuông (hình vẽ) giả làm camera cho hai ảnh điện thoại, NV mã nhân
// viên mở hồ sơ, PHAN = "chup" | "nhat-ky" | "ho-so" để chụp từng phần. Không lượt chấm nào được gửi.
import { readFileSync } from "fs";

const { ANH_MAT, NV = "NV019", PHAN } = process.env;
const lam = (p) => !PHAN || PHAN === p;

export default async ({ page, chup, khoanh, mo }) => {
  page.setDefaultTimeout(8000);
  const an = () => page.addStyleTag({ content: "[data-sonner-toaster],.hover-tip{display:none!important}" }).catch(() => {});
  const hopThoai = page.getByRole("dialog").last();
  const khungHop = () => hopThoai.locator("xpath=./div").last().boundingBox();

  if (lam("chup") && ANH_MAT) {
    const anh = `data:image/jpeg;base64,${readFileSync(ANH_MAT).toString("base64")}`;
    await page.context().grantPermissions(["geolocation"]);
    await page.context().setGeolocation({ latitude: 10.7769, longitude: 106.7009, accuracy: 12 });
    // Camera giả: vẽ hình mẫu lên canvas rồi phát thành luồng video.
    await page.addInitScript((src) => {
      navigator.mediaDevices.getUserMedia = async () => {
        const im = new Image();
        im.src = src;
        await im.decode();
        const c = document.createElement("canvas");
        c.width = c.height = 640;
        const v = c.getContext("2d");
        setInterval(() => v.drawImage(im, 0, 0, 640, 640), 60);
        return c.captureStream(15);
      };
    }, anh);
    await page.route("**/api/attendance/me/so-mat", (r) => r.fulfill({
      json: { ket_qua: "dung" },
      headers: { "access-control-allow-origin": new URL(page.url()).origin, "access-control-allow-credentials": "true", "access-control-allow-headers": "authorization,content-type" },
    }));
    await page.setViewportSize({ width: 390, height: 780 });
    await mo("cham-cong");
    await an();
    await page.waitForTimeout(1500);
    await page.getByRole("button", { name: /CHẤM (VÀO|RA)/i }).first().click();
    await page.getByRole("button", { name: "Chụp", exact: true }).waitFor();
    await page.waitForTimeout(3000);
    await chup("3e-chup");
    await page.getByRole("button", { name: "Chụp", exact: true }).click();
    await page.locator(".cm__nut--chinh").filter({ hasText: "Chấm công" }).waitFor();
    await page.waitForTimeout(1200);
    await chup("3e-chup-xong");
  }

  if (lam("nhat-ky")) {
    await page.setViewportSize({ width: 1440, height: 1060 });
    await mo("cham-cong");
    await an();
    await page.getByText("Nhật ký chấm công", { exact: true }).first().click();
    const dong = page.locator("tbody tr").filter({ hasText: "Nghi mặt giả" }).first();
    await dong.waitFor();
    await page.waitForTimeout(2000);
    const loiTat = page.locator(".cc-loitat").first();
    await khoanh([
      { loc: loiTat, so: 1 },
      { loc: dong, so: 2, pad: 0 },
    ]);
    const b = await loiTat.boundingBox();
    await chup("3e-nhat-ky", { x: 246, y: b.y - 116, width: 1194, height: 1060 - b.y + 116 });

    await dong.click();
    await page.waitForTimeout(1800);
    const d = await khungHop();
    await khoanh([
      { loc: hopThoai.getByText("Ảnh đăng ký", { exact: true }).first(), so: 1 },
      { loc: hopThoai.getByText("Nghi mặt giả").first(), so: 2 },
      { loc: hopThoai.getByText("Dùng làm ảnh đăng ký").first(), so: 3 },
      { loc: hopThoai.getByRole("button", { name: "Xem cả tháng" }), so: 4 },
      { loc: hopThoai.getByRole("button", { name: "Thu hồi" }), so: 5 },
    ]);
    await chup("3e-mot-ngay", d);
    await hopThoai.getByRole("button", { name: "Thu hồi" }).click();
    await page.waitForTimeout(800);
    await chup("3e-thu-hoi", await khungHop());
    // Mở lại màn từ đầu, không xác nhận thu hồi.
    await mo("cham-cong");
    await an();
    await page.getByText("Nhật ký chấm công", { exact: true }).first().click();
    await page.locator("tbody tr").filter({ hasText: NV }).first().click();
    await page.getByRole("button", { name: "Xem cả tháng" }).last().click();
    await page.waitForTimeout(2500);
    // Ngày có đủ Vào và Ra: dòng thứ hai của danh sách ngày.
    await page.getByRole("button").filter({ hasText: "→" }).first().click();
    await page.waitForTimeout(1200);
    const q = await page.getByText("Quay lại nhật ký").boundingBox();
    await chup("3e-theo-nguoi", { x: 246, y: q.y - 22, width: 1194, height: 620 });
  }

  if (lam("ho-so")) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mo("nhan-su");
    await an();
    await page.getByPlaceholder(/Tìm/).first().fill(NV);
    await page.waitForTimeout(1500);
    await page.locator("tbody tr").filter({ hasText: NV }).first().click();
    await page.getByText("Khuôn mặt", { exact: true }).first().click();
    await page.waitForTimeout(1500);
    await chup("3e-ho-so", { x: 360, y: 0, width: 1080, height: 520 });
  }
};
