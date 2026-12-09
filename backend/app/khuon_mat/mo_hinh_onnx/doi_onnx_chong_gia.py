"""Dựng lại `chong_gia_resnet50.onnx` từ trọng số gốc. Chỉ để tái lập; app và CI không chạy tệp này.

Cần một venv riêng có torch, torchvision, onnx (xem `NGUON.md`):

    python doi_onnx_chong_gia.py full_resnet50.pth chong_gia_resnet50.onnx
"""
from __future__ import annotations

import sys


def main(tep_pth: str, tep_onnx: str) -> None:
    import onnx
    import torch
    import torchvision

    # `.pth` là pickle: `weights_only=True` để tệp không chạy được mã. Báo lỗi thì dừng, đừng tắt.
    goc = torch.load(tep_pth, map_location="cpu", weights_only=True)
    mang = torchvision.models.resnet50(num_classes=2)
    mang.load_state_dict({ten.removeprefix("module."): v for ten, v in goc["state_dict"].items()}, strict=True)
    mang.eval()
    torch.onnx.export(mang, torch.randn(1, 3, 224, 224), tep_onnx, opset_version=12,
                      input_names=["input"], output_names=["output"], dynamo=False)
    onnx.checker.check_model(onnx.load(tep_onnx))


if __name__ == "__main__":
    main(*sys.argv[1:3])
