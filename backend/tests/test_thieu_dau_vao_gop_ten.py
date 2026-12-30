"""Cổng "chưa nhận hàng từ công đoạn trước": cùng công đoạn ở nhiều lệnh thì nói tên MỘT lần."""
from __future__ import annotations

from types import SimpleNamespace

from app.services.san_xuat import dau_vao


class _Db:
    def __init__(self, lenh):
        self._lenh = lenh

    def get(self, _model, id_):
        return self._lenh.get(id_)


class _Repo:
    def __init__(self, lenh):
        self.db = _Db(lenh)

    def ban_giao_toi_dich(self, _cv_id):
        return []


def _cv(id_, ten, lsx_id):
    return SimpleNamespace(id=id_, ten_cong_doan=ten, lsx_id=lsx_id)


def _chay(monkeypatch, nhom):
    monkeypatch.setattr(dau_vao, "_nhom_truoc_truc_tiep", lambda repo, cv: nhom)
    monkeypatch.setattr(dau_vao, "cung_to_cung_lsx", lambda a, b: False)
    return dau_vao.thieu_dau_vao(_Repo({1: SimpleNamespace(ma="LSX26-0008"),
                                        2: SimpleNamespace(ma="LSX26-0009")}), SimpleNamespace(id=99))


def test_cung_cong_doan_hai_lenh_noi_ten_mot_lan_kem_ma_lenh(monkeypatch):
    kq = _chay(monkeypatch, [[_cv(10, "Ghi kẽm CTP", 1)], [_cv(11, "Ghi kẽm CTP", 2)]])
    assert kq == ["Ghi kẽm CTP của LSX26-0008 và LSX26-0009"]


def test_mot_lenh_giu_nguyen_ten_cong_doan(monkeypatch):
    kq = _chay(monkeypatch, [[_cv(10, "In offset", 1)], [_cv(11, "Ghi kẽm CTP", 1)]])
    assert kq == ["In offset", "Ghi kẽm CTP"]
