"""Offline checks for a local Preview file. No download, upload or server."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extensions"))
import torch
from preview_fitq import bridge
from safetensors import safe_open


def metrics(a, b):
    a = a.float().flatten()
    b = b.float().flatten()
    similarity = torch.cosine_similarity(a.double(), b.double(), dim=0).item()
    relative = (a - b).norm().item() / max(b.norm().item(), 1e-12)
    print(f"cosine {similarity:.8f}    relative L2 {relative:.8f}", flush=True)
    if not (similarity > 0.9999 and relative < 0.005):
        raise ValueError("GPU decode does not agree with the CPU reference")


def test_file(path, gpu=False, full_head=False):
    print("PREVIEW_FITQ_FAST", os.getenv("PREVIEW_FITQ_FAST", "0"), flush=True)
    header = bridge.read_header(path)
    print("Pinned Preview header matched.", len(header) - 1, "tensors.", flush=True)
    if gpu:
        device = torch.device("cuda:0")
        print("Verifying CUDA runtime", flush=True)
        bridge.require_cuda(device)
        print(torch.cuda.get_device_name(device), torch.__version__, flush=True)
    with safe_open(str(path), framework="pt", device="cpu") as r:
        banks = []
        for i in bridge.LAYERS:
            for h in bridge.HEADS:
                for tag in ("w13", "w2"):
                    bank = bridge.Bank(r, f"block.layers.{i}.mlp.heads.{h}.{tag}")
                    if i == 2 and h == 0:
                        banks.append(bank)
        dense = [
            k.removesuffix(".comfy_quant")
            for k in r.keys()
            if k.endswith(".comfy_quant") and ".heads." not in k
        ]
        for stem in dense:
            bridge._descriptor(r, stem, expert=False)
        if len(dense) != 216:
            raise RuntimeError("Unexpected dense count")
        print("Checked 864 expert descriptors and 216 dense descriptors", flush=True)
        for tag, bank in zip(("w13", "w2"), banks):
            ref = bank.expand("cpu", limit=2)
            if not torch.isfinite(ref).all() or ref.abs().max() <= 0:
                raise ValueError(f"Invalid output for {tag}")
            print(tag, tuple(ref.shape), ref.dtype, flush=True)
            if gpu:
                metrics(bank.expand(device, limit=2).cpu(), ref)
        stem = "block.layers.2.mlp.shared_gate_up_proj"
        cfg = bridge._descriptor(r, stem, expert=False)
        args = (
            r.get_tensor(stem + ".weight")[:8],
            r.get_tensor(stem + ".weight_scale")[:128],
            r.get_tensor(stem + ".weight_sign_in"),
            cfg,
        )
        ref = bridge.decode_matrix(*args, "cpu")
        print("dense", tuple(ref.shape), ref.dtype, flush=True)
        if gpu:
            metrics(bridge.decode_matrix(*args, device).cpu(), ref)
        if full_head and gpu:
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
            start = time.monotonic()
            lhs = [a.transpose(1, 2).contiguous() for a in banks[0].expand(device).chunk(2, 1)]
            rhs = banks[1].expand(device).transpose(1, 2).contiguous()
            torch.cuda.synchronize()
            print(
                f"One head on GPU took {time.monotonic() - start:.3f}s. "
                f"Torch peak {torch.cuda.max_memory_allocated() / 2**20:.1f} MiB "
                f"for {[tuple(t.shape) for t in (*lhs, rhs)]}",
                flush=True,
            )
    print("OK. Decoding check only. No denoising, image or audio generation.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkpoint", type=Path)
    p.add_argument("--gpu", action="store_true", help="Also compare actual CUDA kernels to CPU reference")
    p.add_argument("--head", action="store_true", help="With --gpu, time all 256 experts of one head")
    args = p.parse_args()
    torch.set_num_threads(min(4, torch.get_num_threads()))
    with torch.inference_mode():
        test_file(args.checkpoint, args.gpu, args.head)
