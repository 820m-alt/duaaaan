"""Read-only sizing helper for ND MAGI-2 Preview. Does not start, stop, or charge anything.
Use profile(vram_gib, conservative=False) from the launcher *before* importing ComfyUI.
All thresholds and MAGI2_VRAM strings match neural-dreamer 6e1c64ef.
"""

import argparse
import json
import math

# upper bound, ND key, head mode, attention cutoff
TIERS = (
    (9.5, "8 GB", 1, 8192),
    (13.5, "12 GB", 1, 12288),
    (20.0, "16 GB", 1, 16384),
    (28.0, "24 GB", 0, 32768),
    (40.0, "32 GB", 0, 65536),
    (math.inf, "48 GB", 0, 131072),
)


def profile(vram_gib, conservative=False, distilled=False):
    """vram_gib is physical memory or dedicated quota, not free bytes. Nominal 8 GB can report 7.x."""
    total = float(vram_gib)
    if not math.isfinite(total) or total < 7:
        raise ValueError("Below the experimental 8 GB class or invalid device")
    desired = min(total, 16.0) if conservative else total
    _, label, heads, tokens = next(row for row in TIERS if desired <= row[0])
    env = {"MAGI2_LAYER_OFFLOAD": "1", "MAGI2_VRAM": label, "MAGI2_REFINER_LOWMEM": "1"}
    if distilled:
        env["MAGI2_COMFY_EXACT_TIMESTEP"] = "1"
    # Use native CUDA allocator for reproducible memory pressure and allocator-usage stats.
    # ComfyUI otherwise forces cudaMallocAsync on cu130. Do not use --disable-mmap.
    args = ["--disable-dynamic-vram", "--disable-cuda-malloc"]
    if total <= 20 or conservative:
        env["MAGI2_EMPTY_CACHE"] = "1"
    if total <= 13.5:
        args.append("--cpu-vae")  # Stock video VAE only, not MAGI's audio decoder.
    if total <= 40 or conservative:
        env.update(
            MAGI2_REFINER_LOWMEM_HEADS="4" if total <= 20 else "8",
            MAGI2_REFINER_LOWMEM_TOKENS="4096" if total <= 20 else "8192",
        )
    if total <= 20 or conservative:
        env["MAGI2_REFINER_TIGHT"] = "1"  # avoid recommending long refinement on these tiers.
    return {
        "vram_gib": total,
        "nd_profile": label,
        "env": env,
        "comfy_args": args,
        "moe": "one_head" if heads else "whole_layer",
        "attention_chunk_tokens": tokens,
        "experimental": total <= 13.5,
        "first_check": {
            "preset": "draft",
            "seconds": 2.0,
            "steps": 8,
            "guidance_video": 1.0 if distilled else 5.0,
            "guidance_audio": 1.0 if distilled else 7.0,
        },
        "note": "Flags alone do not activate an adapter. Distilled runs require matching LoRA, Euler, and exact 9-knot schedule.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gib", type=float, nargs="+", help="Device memory in GiB")
    p.add_argument(
        "--conservative",
        action="store_true",
        help="Emergency mode. Uses one-head MoE and tighter refiner",
    )
    p.add_argument(
        "--distilled", action="store_true", help="Turn on continuous MAGI timestep for 8-NFE graph"
    )
    args = p.parse_args()
    print(
        json.dumps(
            [profile(v, args.conservative, args.distilled) for v in args.gib],
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
