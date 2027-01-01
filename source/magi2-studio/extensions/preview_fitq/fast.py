"""Fused, Preview-only inverse input rotation after FITQ's generic tile decoder."""
import torch
import triton
import triton.language as tl


@triton.jit
def _rebuild(q, scales, signs, out,
             WIDTH: tl.constexpr, ROT: tl.constexpr, DEPTH: tl.constexpr,
             UNIT: tl.constexpr, OFFSET: tl.constexpr, NORM: tl.constexpr):
    start = tl.program_id(0) * ROT
    index = start + tl.arange(0, ROT)
    cols = index % WIDTH
    scale = tl.load(scales + start // WIDTH).to(tl.float32)
    codes = tl.load(q + index).to(tl.float32)
    v = ((codes + OFFSET) * UNIT) * scale
    # Each butterfly moves the just-processed low bit to the highest position.
    # After DEPTH rounds the original bit order is restored.
    for _ in tl.static_range(DEPTH):
        lo, hi = tl.split(tl.reshape(v, (ROT // 2, 2)))
        pair = tl.join(lo + hi, lo - hi)
        v = tl.reshape(tl.permute(pair, (1, 0)), (ROT,))
    bits = tl.load(signs + cols // 32)
    negate = ((bits >> (cols % 32)) & 1) != 0
    tl.store(out + index, tl.where(negate, -v, v) * NORM)


def inverse(q, scales, signs, cfg, centre, *, dtype=torch.bfloat16):
    rows, width = q.shape
    rotation = int(cfg["rot_in"])
    if (q.dtype != torch.int8 or scales.dtype != torch.float32 or signs.dtype != torch.int32
            or rotation not in (256, 1024) or cfg["rot_out"] != 1 or width % rotation
            or signs.numel() != width // 32 or scales.numel() != rows
            or not all(t.is_contiguous() and t.device == q.device for t in (q, scales, signs))):
        raise ValueError("Unsupported Preview FITQ rotation")
    out = torch.empty((rows, width), dtype=dtype, device=q.device)
    _rebuild[(q.numel() // rotation,)](
        q, scales, signs, out, width, rotation, rotation.bit_length() - 1,
        float(cfg["unit"]), 128.0 - centre, rotation ** -0.5,
        num_warps=1 if rotation == 256 else 4,
    )
    return out
