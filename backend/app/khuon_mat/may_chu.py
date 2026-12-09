"""So ngay lúc chụp: máy chủ HTTP NỘI BỘ trong tiến trình so mặt, chỉ backend gọi (không mở ra ngoài).

`POST /so?employee_id=<int>`, thân là byte JPEG, trả `{"ket_qua": ...}`. Chỉ đọc: không tạo ảnh mẫu,
không ghi lượt chấm (trừ việc tính nốt vector cho ảnh mẫu vừa đổi, như vòng hàng đợi vẫn làm).
Kết quả không bao giờ mang tên hay id của ai.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sys
import threading
from collections import OrderedDict
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.orm import Session

from ..models.attendance import MAT_DUNG, MAT_KHONG_DUNG
from . import xu_ly

log = logging.getLogger(__name__)

DIA_CHI = ("0.0.0.0", 8001)
THAN_TOI_DA = 300 * 1024
#: Quá bấy nhiêu lời gọi đang chờ thì trả 503 ngay: người chụp không đợi được lâu hơn.
SO_LOI_GOI_TOI_DA = 8
SO_NHO = 500


class KhoaUuTien:
    """Khoá một người một lúc; người "gấp" (lời gọi trực tiếp) được vào trước vòng hàng đợi."""

    def __init__(self) -> None:
        self._dieu_kien = threading.Condition()
        self._ban = False
        self.dang_cho_gap = 0

    @contextmanager
    def giu(self, gap: bool):
        with self._dieu_kien:
            if gap:
                self.dang_cho_gap += 1
            try:
                self._dieu_kien.wait_for(lambda: not self._ban and (gap or not self.dang_cho_gap))
            finally:
                if gap:
                    self.dang_cho_gap -= 1
            self._ban = True
        try:
            yield
        finally:
            with self._dieu_kien:
                self._ban = False
                self._dieu_kien.notify_all()


class BoDoc:
    """`doc_mat` dùng chung cho hai luồng: mô hình OpenCV không an toàn đa luồng nên mỗi lúc một ảnh,
    và nhớ kết quả theo nội dung ảnh để việc hàng đợi của ảnh vừa so ngay khỏi tính lại."""

    def __init__(self, doc_mat, so_nho: int = SO_NHO) -> None:
        self._doc_mat = doc_mat
        self._so_nho = so_nho
        self._nho: OrderedDict[bytes, object] = OrderedDict()
        self.khoa = KhoaUuTien()

    def __call__(self, jpeg: bytes):
        """Đường của vòng hàng đợi."""
        return self._doc(jpeg, gap=False)

    def truc_tiep(self, jpeg: bytes):
        """Đường của lời gọi lúc chụp: có người đang đợi."""
        return self._doc(jpeg, gap=True)

    def _doc(self, jpeg: bytes, *, gap: bool):
        dau = hashlib.sha256(jpeg).digest()
        ket_qua = self._nho.get(dau)
        if ket_qua is not None:
            return ket_qua
        with self.khoa.giu(gap):
            ket_qua = self._nho.get(dau)  # luồng kia vừa tính xong đúng ảnh này
            if ket_qua is None:
                ket_qua = self._doc_mat(jpeg)  # lỗi thì ném ra, không nhớ
                self._nho[dau] = ket_qua
                while len(self._nho) > self._so_nho:
                    self._nho.popitem(last=False)
        return ket_qua


def so_ngay(db: Session, employee_id: int, jpeg: bytes, doc_mat) -> str | None:
    """Ảnh vừa chụp nói được gì cho chính người chụp. None = không nói gì."""
    try:
        so = xu_ly.so_anh(db, employee_id, jpeg, doc_mat)
        db.commit()  # chỉ có vector của ảnh mẫu vừa đổi (nếu có) là được ghi
    except xu_ly.LoiKho:
        db.rollback()
        log.warning("Kho tệp không trả lời, không so ngay được", exc_info=True)
        return None
    kl = so.ket_luan
    if kl is None:
        return "khong_ro"
    if so.co_dong_mau and not so.co_vector_mau:
        return None  # ảnh mẫu nhân sự chọn không đọc được mặt
    if not so.co_dong_mau:
        return "chua_co_mau" if kl.lam_mau else None
    if kl.ket_qua == MAT_DUNG:
        return "dung"
    return "chua_khop" if kl.ket_qua == MAT_KHONG_DUNG else None


def _bo_tiep(so, cho: threading.BoundedSemaphore):
    class BoTiep(BaseHTTPRequestHandler):
        timeout = 5  # bên gọi ngừng gửi giữa chừng thì bỏ, không giữ luồng

        def do_POST(self):  # noqa: N802 — tên do http.server quy định
            do_dai = self.headers.get("Content-Length") or ""
            if not do_dai.isdigit():
                return self.send_error(411)
            if int(do_dai) > THAN_TOI_DA:
                return self.send_error(413)
            than = self.rfile.read(int(do_dai))
            duong = urlsplit(self.path)
            if duong.path != "/so":
                return self.send_error(404)
            try:
                employee_id = int(parse_qs(duong.query)["employee_id"][0])
            except (KeyError, ValueError):
                return self.send_error(400)
            if not cho.acquire(blocking=False):
                return self.send_error(503)
            try:
                ket_qua = so(employee_id, than)
            except Exception:  # noqa: BLE001 — database chết, ảnh lạ…: người chụp chỉ không thấy gì thêm
                log.exception("So ngay lỗi")
                ket_qua = None
            finally:
                cho.release()
            tra = json.dumps({"ket_qua": ket_qua}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(tra)))
            self.end_headers()
            self.wfile.write(tra)

        def log_message(self, dinh_dang, *args):
            log.debug(dinh_dang, *args)

    return BoTiep


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64  # mặc định 5: đầu ca nhiều worker gọi cùng lúc

    def handle_error(self, request, client_address):
        # Backend hết hạn chờ rồi bỏ đi là chuyện thường lúc đông, không phải lỗi.
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            log.debug("Bên gọi đã bỏ đi trước khi có kết quả")
        else:
            log.exception("Máy chủ so ngay lỗi khi phục vụ một lời gọi")


class MayChu:
    """Chạy ở luồng phụ. Chết thì tự dựng lại vòng phục vụ, không đụng vòng hàng đợi."""

    def __init__(self, so, dia_chi: tuple[str, int] = DIA_CHI) -> None:
        self._server = _Server(dia_chi, _bo_tiep(so, threading.BoundedSemaphore(SO_LOI_GOI_TOI_DA)))
        self._dong = threading.Event()
        self._luong: threading.Thread | None = None

    @property
    def cong(self) -> int:
        return self._server.server_address[1]

    def bat(self) -> None:
        self._luong = threading.Thread(target=self._phuc_vu, name="so-ngay", daemon=True)
        self._luong.start()

    def _phuc_vu(self) -> None:
        while not self._dong.is_set():
            try:
                self._server.serve_forever(poll_interval=0.2)
            except Exception:  # noqa: BLE001
                log.exception("Máy chủ so ngay lỗi, dựng lại sau 5 giây")
                self._dong.wait(5)

    def tat(self) -> None:
        self._dong.set()
        if self._luong is not None and self._luong.is_alive():
            # `shutdown` chờ vòng phục vụ thoát; vòng đó đang nghỉ sau lỗi thì không được treo ở đây.
            dung = threading.Thread(target=self._server.shutdown, daemon=True)
            dung.start()
            dung.join(5)
        self._server.server_close()
