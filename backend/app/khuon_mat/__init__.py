"""Tiến trình so khuôn mặt cho chấm công (spec 2026-12-08-cham-cong-khuon-mat-design).

Chạy riêng bằng `python -m app.khuon_mat.chay`. Tiến trình web không gọi gì trong gói này; OpenCV và
numpy chỉ được import BÊN TRONG hàm ở `mo_hinh.py` vì web và CI không cài hai thư viện đó.
"""
