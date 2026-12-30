"""Ba API nuôi trang chi tiết bài: số câu SQL không chạy theo số lệnh, chưa đủ số con thì không ra số
giấy, giờ nhật ký trả giống nhật ký lệnh."""
from __future__ import annotations

from datetime import datetime

from tests.test_duong_nong import _dem, _login
from tests.test_ghep_bai_bu_hao import _bai, _so_buoc
from tests.test_ghep_bai_dong_bo import _luu
from tests.test_ghep_bai_trong_lenh import API, _ghep, _lsx, _nen, _ok


def _so_cau(client, h, url) -> int:
    client.get(url, headers=h)    # hâm: đệm danh mục đơn vị
    return _dem(lambda: _ok(client.get(url, headers=h)))[1]


def test_so_cau_sql_khong_tang_theo_so_lenh(client):
    ids = _nen()
    h = _login(client, "gb_lam")
    lenh = [_lsx(ids, i) for i in range(1, 9)]
    so = {}
    for n, phan in ((2, lenh[:2]), (6, lenh[2:])):
        bai = _ok(_ghep(client, h, phan))
        _luu(client, h, bai["id"], so_con=[{"lsx_id": i, "so_con_tren_to": 4} for i in phan])
        so[n] = {duoi: _so_cau(client, h, f"{API}/{bai['id']}{duoi}")
                 for duoi in ("", "/so-do", "/vat-tu-hieu-luc")}
    assert so[2] == so[6], so


def test_chua_du_so_con_thi_khong_ra_so_giay(client):
    _, h, (a, b), bai = _bai(client)
    assert bai["so_to"]["to_nguyen_can"] == 200

    # Bỏ trống MỘT lệnh thôi cũng là chưa đủ: số giấy tính theo lệnh còn lại là số sai.
    bai = _luu(client, h, bai["id"], so_con=[{"lsx_id": b, "so_con_tren_to": 0}])
    st = bai["so_to"]
    assert (st["so_to_tot"], st["tong_to"], st["to_nguyen_can"]) == (0, 0, 0)
    assert st["hao_de_xuat"] == 150, "gợi ý bù hao vẫn hiện"
    assert set(_so_buoc(bai["id"]).values()) == {(0, 0, 0)}
    vt = _ok(client.get(f"{API}/{bai['id']}/vat-tu-hieu-luc", headers=h))
    assert [x for x in vt["items"] if x["hang_loai"] == "giay"] == []

    bai = _luu(client, h, bai["id"], so_con=[{"lsx_id": b, "so_con_tren_to": 4}])
    assert bai["so_to"]["to_nguyen_can"] == 200


def test_gio_nhat_ky_co_mui_gio_nhu_nhat_ky_lenh(client):
    _, h, (a, _), bai = _bai(client)
    cua_bai = _ok(client.get(f"{API}/{bai['id']}/activity", headers=h))["items"]
    cua_lenh = _ok(client.get(f"/api/lsx/{a}/activity", headers=h))["items"]
    for x in cua_bai + cua_lenh:
        gio = datetime.fromisoformat(x["at"].replace("Z", "+00:00"))
        assert gio.utcoffset() is not None, x
