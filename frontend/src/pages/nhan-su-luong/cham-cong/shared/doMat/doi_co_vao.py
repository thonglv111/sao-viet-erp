"""Đổi cỡ ảnh vào của YuNet (khoá 640×640) sang cỡ khác, không cần thư viện `onnx`.

Chỉ sửa phần KHAI KIỂU: dim đầu vào, bỏ shape khai sẵn của đầu ra và value_info. Trọng số và các phép
tính giữ nguyên từng byte.

    python doi_co_vao.py <yunet_640.onnx> <yunet_ra.onnx> <canh>
"""
import sys


def doc_varint(b, i):
    v = s = 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7F) << s
        s += 7
        if c < 128:
            return v, i


def ghi_varint(v):
    ra = bytearray()
    while v >= 128:
        ra.append(v & 0x7F | 0x80)
        v >>= 7
    ra.append(v)
    return bytes(ra)


def cac_truong(b):
    """[(số trường, kiểu dây, giá trị)] của một thông điệp protobuf."""
    i, ra = 0, []
    while i < len(b):
        khoa, i = doc_varint(b, i)
        so, kieu = khoa >> 3, khoa & 7
        if kieu == 0:
            v, i = doc_varint(b, i)
        elif kieu == 2:
            n, i = doc_varint(b, i)
            v, i = b[i:i + n], i + n
        elif kieu in (1, 5):
            n = 8 if kieu == 1 else 4
            v, i = b[i:i + n], i + n
        else:
            raise ValueError(f"kiểu dây lạ {kieu}")
        ra.append((so, kieu, v))
    return ra


def dong_goi(truong):
    ra = bytearray()
    for so, kieu, v in truong:
        ra += ghi_varint(so << 3 | kieu)
        if kieu == 0:
            ra += ghi_varint(v)
        elif kieu == 2:
            ra += ghi_varint(len(v)) + v
        else:
            ra += v
    return bytes(ra)


def sua(b, so_truong, ham):
    return dong_goi([(so, k, ham(v) if so == so_truong else v) for so, k, v in cac_truong(b)])


def doi(goc: bytes, canh: int) -> bytes:
    def doi_dim(dim):
        return dong_goi([(so, k, canh if so == 1 and v == 640 else v) for so, k, v in cac_truong(dim)])

    def dau_vao(vi):  # ValueInfoProto.type(2).tensor_type(1).shape(2).dim(1)
        return sua(vi, 2, lambda t: sua(t, 1, lambda tt: sua(tt, 2, lambda sh: sua(sh, 1, doi_dim))))

    def dau_ra(vi):  # giữ tên và kiểu phần tử, bỏ shape
        return sua(vi, 2, lambda t: sua(t, 1, lambda tt: dong_goi([f for f in cac_truong(tt) if f[0] != 2])))

    def do_thi(g):
        ra = []
        for so, k, v in cac_truong(g):
            if so == 13:  # value_info: shape trung gian tính cho 640
                continue
            if so == 11:
                v = dau_vao(v)
            elif so == 12:
                v = dau_ra(v)
            ra.append((so, k, v))
        return dong_goi(ra)

    return sua(goc, 7, do_thi)  # ModelProto.graph = 7


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        goc = f.read()
    with open(sys.argv[2], "wb") as f:
        f.write(doi(goc, int(sys.argv[3])))
