"""Mã Giấy và Vật tư khác không bao giờ trùng nhau (14/12/2026).

Hai bảng `giay_nguyen` và `vat_tu_in_an` unique riêng, nhưng kho / mua hàng / tính giá hiện mã mà không
hiện loại ⇒ mã trùng chéo là nhầm hàng. Luật: bỏ khoảng trắng đầu cuối, không phân biệt hoa thường,
tra chéo hai bảng, ở mọi đường tạo hoặc đổi mã (form, sửa, nhân bản, nhập Excel, nhập MISA).
"""
from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook

ADMIN = {"username": "admin", "password": "admin123"}
GIAY = "/api/vat-lieu-kho/giay"
VAT_TU = "/api/vat-lieu-kho/vat-tu-in-an"


def _h(client) -> dict[str, str]:
    t = client.post("/api/auth/login", json=ADMIN).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def _tao(client, h, url, ma, ten="Hàng thử"):
    return client.post(url, json={"ma": ma, "ten": ten}, headers=h)


def test_tao_chan_trung_hoa_thuong_va_khoang_trang_cung_bang(client):
    h = _h(client)
    assert _tao(client, h, GIAY, "  gt-01 ", "Giấy một").status_code in (200, 201)
    for ma in ("GT-01", "gt-01", "  Gt-01  "):
        r = _tao(client, h, GIAY, ma)
        assert r.status_code == 409, (ma, r.text)
        assert "Giấy" in r.json()["detail"] and "Giấy một" in r.json()["detail"]


def test_tao_chan_trung_cheo_giay_va_vat_tu_khac(client):
    h = _h(client)
    assert _tao(client, h, GIAY, "X-CHEO", "Giấy chéo").status_code in (200, 201)
    r = _tao(client, h, VAT_TU, "x-cheo", "Mực chéo")
    assert r.status_code == 409, r.text
    assert "Giấy" in r.json()["detail"] and "Giấy chéo" in r.json()["detail"]

    assert _tao(client, h, VAT_TU, "V-CHEO", "Mực chéo").status_code in (200, 201)
    r = _tao(client, h, GIAY, " v-cheo", "Giấy lấn")
    assert r.status_code == 409, r.text
    assert "Vật tư khác" in r.json()["detail"] and "Mực chéo" in r.json()["detail"]


def test_sua_doi_ma_sang_ma_cua_loai_kia_bi_chan_con_giu_ma_cu_thi_khong(client):
    h = _h(client)
    g = _tao(client, h, GIAY, "G-SUA", "Giấy sửa").json()
    _tao(client, h, VAT_TU, "V-SUA", "Mực sửa")
    r = client.put(f"{GIAY}/{g['id']}", json={"ma": "v-sua", "ten": "Giấy sửa"}, headers=h)
    assert r.status_code == 409 and "Vật tư khác" in r.json()["detail"], r.text
    # Giữ nguyên mã (đổi hoa thường của CHÍNH nó) và đổi tên: được.
    r = client.put(f"{GIAY}/{g['id']}", json={"ma": "g-sua", "ten": "Giấy đã đổi tên"}, headers=h)
    assert r.status_code == 200, r.text


def test_nhan_ban_ne_ma_cua_ca_hai_bang(client):
    h = _h(client)
    g = _tao(client, h, GIAY, "N-1", "Giấy gốc").json()
    # Ai đó đã chiếm sẵn `N-1-COPY` ở bảng vật tư: bản sao giấy phải né sang -COPY2.
    _tao(client, h, VAT_TU, "N-1-COPY", "Mực giữ chỗ")
    r = client.post(f"{GIAY}/{g['id']}/clone", headers=h)
    assert r.status_code in (200, 201), r.text
    assert r.json()["ma"] == "N-1-COPY2"


def test_nhap_misa_khong_phan_biet_hoa_thuong(client):
    h = _h(client)

    def file(dong):
        wb = Workbook()
        ws = wb.active
        ws.append(["TỔNG HỢP TỒN KHO"])
        ws.append(["Từ ngày 01/01/2026 đến ngày 30/11/2026"])
        ws.append([None, "Mã hàng", "Tên hàng", "ĐVT", "Loại hàng"])
        ws.append([])
        ws.append(["Tên kho : Kho NVL (%d )" % len(dong)])
        for d in dong:
            ws.append([None, *d])
        ws.append([None, f"Số dòng = {len(dong)}"])
        b = BytesIO()
        wb.save(b)
        return b.getvalue()

    def nhap(dong):
        return client.post("/api/misa/vat-tu?mode=commit", headers=h, files={"file": (
            "f.xlsx", file(dong), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})

    # Tạo một giấy, rồi file MISA ghi cùng mã khác hoa thường ở loại Vật tư khác ⇒ báo lỗi, không tạo.
    assert _tao(client, h, GIAY, "MS-1", "Giấy MISA").status_code in (200, 201)
    kq = nhap([["ms-1", "Mực trùng mã", "Kg", "Vật tư khác"]])
    assert kq.status_code == 200, kq.text
    kq = kq.json()
    assert kq["hop_le"] is False and "Giấy" in kq["loi"][0]["ly_do"], kq
    # Hai dòng cùng mã khác hoa thường trong MỘT file là một mã (gộp, không đẻ hai dòng).
    kq = nhap([["MS-2", "Hàng hai", "Kg", "Vật tư khác"], ["ms-2", "Hàng hai", "Kg", "Vật tư khác"]]).json()
    assert (kq["hop_le"], kq["tao_moi"]) == (True, 1), kq


def test_nhap_excel_danh_muc_chan_trung_cheo_va_hoa_thuong(client):
    from openpyxl import load_workbook

    h = _h(client)
    assert _tao(client, h, VAT_TU, "EX-1", "Mực Excel").status_code in (200, 201)

    mau = client.get(f"{GIAY}/mau-excel", headers=h)
    assert mau.status_code == 200, mau.text
    wb = load_workbook(BytesIO(mau.content))
    ws = wb[[n for n in wb.sheetnames if not n.startswith("_")][0]]
    tieu_de = [c.value for c in ws[1]]
    dong = [None] * len(tieu_de)
    dong[tieu_de.index("Mã")] = " ex-1 "      # mã của một Vật tư khác, khác hoa thường, dính khoảng trắng
    dong[tieu_de.index("Tên")] = "Giấy lấn mã"
    ws.append(dong)
    b = BytesIO()
    wb.save(b)
    r = client.post(f"{GIAY}/import-excel", headers=h, files={"file": (
        "f.xlsx", b.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code in (200, 422), r.text
    assert "Vật tư khác" in r.text and "Mực Excel" in r.text, r.text
