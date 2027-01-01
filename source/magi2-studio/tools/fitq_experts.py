"""Test one Preview head end to end with synthetic tokens, no full model or network.

Reads two experts on CPU. With --gpu, expands the first complete bank on CUDA and
compares ND's actual Triton routing path to a small independent PyTorch reference.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from types import SimpleNamespace

import torch
from safetensors import safe_open

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions"))
from preview_fitq import bridge  # noqa: E402


def reference(x, probs, ids, w13, w2):
    # Original FITQ matrices are [expert,output,input]. Reconstruct each routed token.
    out = torch.zeros_like(x)
    for token in range(x.shape[0]):
        for rank in range(ids.shape[2]):
            expert = int(ids[0, token, rank])
            gate, up = (w13[expert].float() @ x[token, 0].float()).chunk(2)
            gate = gate.clamp(max=7)
            h = (gate * torch.sigmoid(1.702 * gate) * (up.clamp(-7, 7) + 1)).bfloat16()
            y = (w2[expert].float() @ h.float()) * probs[0, token, rank]
            out[token, 0] += y.bfloat16()
    return out


def inspect(checkpoint, nd, gpu=False):
    bridge.read_header(checkpoint)
    sys.path.insert(0, str(nd / "vendor/magi2"))
    from inference.flash_mh_moe import flash_mh_moe_fwd, flash_mh_moe_global_sort

    with safe_open(str(checkpoint), framework="pt", device="cpu") as f:
        pair = [bridge.Bank(f, "block.layers.2.mlp.heads.0." + tag) for tag in ("w13", "w2")]
    x = torch.randn((3, 1, 256), generator=torch.Generator().manual_seed(515)).mul_(0.2).bfloat16()
    ids = torch.tensor([[[0, 1], [1, 0], [0, 1]]], dtype=torch.int64)
    probs = torch.tensor([[[0.2, 0.8], [0.5, 0.5], [0.7, 0.3]]], dtype=torch.float32)
    gather, sorted_probs, offsets = flash_mh_moe_global_sort(probs, ids, 256)
    if list(offsets[:3]) != [0, 3, 6] or int(offsets[-1]) != 6:
        raise RuntimeError("Unexpected ND routing")
    direct = reference(x, probs, ids, *(b.expand("cpu", limit=2) for b in pair))
    if not torch.isfinite(direct).all() or direct.abs().max() <= 0:
        raise RuntimeError("Invalid CPU expert result")
    print("CPU routing and direct two-expert reference OK", tuple(direct.shape), flush=True)
    if not gpu:
        return
    device = torch.device("cuda:0")
    bridge.require_cuda(device)
    torch.cuda.reset_peak_memory_stats()
    m = SimpleNamespace(gate=x.to(device), _preview_fitq_banks=[pair], _preview_fitq_up=None)
    gate, up, down = [bridge._weight_slice(m, name, 0, 256) for name in ("W_gate", "W_up", "W_down")]
    result = flash_mh_moe_fwd(
        x=m.gate,
        gather_ids=gather.to(device),
        probs=sorted_probs.to(device),
        expert_offsets=offsets.to(device),
        W_gate=gate,
        W_up=up,
        W_down=down,
        head_offset=0,
        num_heads=1,
        out=torch.zeros_like(m.gate),
        deterministic=False,
    ).cpu()
    rel = float((result.float() - direct.float()).norm() / direct.float().norm())
    similarity = float(
        torch.cosine_similarity(result.flatten().double(), direct.flatten().double(), dim=0)
    )
    print(
        f"ND Triton on CUDA. Cosine {similarity:.8f}, relative L2 {rel:.8f}, "
        f"Torch peak {torch.cuda.max_memory_allocated() / 2**20:.1f} MiB",
        flush=True,
    )
    if not (rel < 0.03 and similarity > 0.999):
        raise RuntimeError("ND Triton expert result differs from CPU reference")
    print("One synthetic routed head passed. No video, full layer or denoising tested.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkpoint", type=Path)
    p.add_argument("--nd", type=Path, required=True)
    p.add_argument("--gpu", action="store_true", help="Run a single ND Triton head on cuda:0")
    args = p.parse_args()
    torch.set_num_threads(min(4, torch.get_num_threads()))
    with torch.inference_mode():
        inspect(args.checkpoint, args.nd.resolve(), args.gpu)
