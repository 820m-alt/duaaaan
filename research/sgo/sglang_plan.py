#!/usr/bin/env python3
"""Print a local, single-GPU MAGI-2 Base INT4 plan. Never installs, downloads, or runs inference."""

import argparse
import json
import shlex
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
INDEX = json.loads((HERE / "checkpoints.json").read_text(encoding="utf-8"))
REV = INDEX["sglang"]
DEFAULT_ROOT = "/data/magi2-int4"
DEFAULT_PROMPT = (
    "A fixed close shot of a blue ceramic cup on a wood table. A stream of tea fills it, "
    "the last drop makes a ripple. Quiet pouring, no speech or music."
)
NOTICE = (
    "只產生本機離線推理範例，沒有下載、執行或啟動服務。"
    "下載或使用前請自行確認 MAGI Model Community License v1.0 及各組件條款。"
    "商用、受委託的商業測試、替第三方託管推理均需相應書面授權。"
)
PROFILES = {
    32: "RTX 5090 SM120 有上游單卡實測。32 GiB 顯存卡的峰值 27.75 GiB，主記憶體限額 32 GiB。",
    60: "按 32 GiB 的低顯存配置外推。沒有找到同條件單張 60 GB 實測，先核對實際晶片。",
    80: "保守沿用分層載入，不增加常駐層數。沒有找到同條件單張 80 GB 實測。A100 80 GB 不適用。",
}


def build(vram, sm, root=DEFAULT_ROOT, seed=17, prompt=DEFAULT_PROMPT):
    """Return structured data only. No subprocess execution or network activity."""
    if vram not in PROFILES:
        raise ValueError("此工具只提供單卡 32、60、80 GB 的分層規劃。")
    if sm not in (90, 120):
        raise ValueError("定版 GPTQ INT4 僅支援 SM90 或 SM120。SM80 A100 不能選此方案。")
    if not isinstance(seed, int) or not 0 <= seed <= 2**31 - 1:
        raise ValueError("種子須在 0 到 2147483647 之間。")
    if (
        prompt.startswith("-")
        or not prompt.strip()
        or any(c in prompt + root for c in ("\n", "\r", "\x00"))
    ):
        raise ValueError("請使用非空、單行且不以減號起首的提示詞，路徑中也不能含換行或 NUL。")
    base = PurePosixPath(root)
    if not base.is_absolute() or ".." in base.parts or base == PurePosixPath("/"):
        raise ValueError("請給獨立的 Linux 絕對路徑，例如 /data/magi2-int4。")
    target = base / "checkpoint"
    model = target / INDEX["model_root"]
    evidence = PROFILES[vram]
    if vram == 32 and sm == 90:
        evidence = "只有 RTX 5090 SM120 有 32 GiB 對照，其他受限配置須另驗證。"
    if sm == 90:
        evidence += " SM90 的專家前取不生效，參照 H200 無前取數據，建議先按 320 GiB 以上主記憶體規劃。"
    else:
        evidence += " SM120 可啟用專家前取，建議實體 RAM 至少 64 GiB 並使用本地 NVMe。"
    downloads = []
    for row in INDEX["repositories"]:
        downloads.append(
            [
                "hf",
                "download",
                row["repo"],
                *[i["file"] for i in row["files"]],
                "--revision",
                row["revision"],
                "--local-dir",
                str(target / row["local_dir"]),
            ]
        )
    generation = [
        "sglang",
        "generate",
        "--model-path",
        str(model),
        "--num-gpus",
        "1",
        "--ulysses-degree",
        "1",
        "--tp-size",
        "1",
        "--attention-backend",
        "fa",
        "--use-fsdp-inference",
        "false",
        "--warmup-mode",
        "off",
        "--component-residency",
        "all=component-offload",
        "text_encoder=layerwise-offload",
        "dit=layerwise-offload",
        "--dit-layerwise-resident-layers",
        "0",
        "--dit-offload-prefetch-size",
        "1",
        "--layerwise-prefetch-size",
        "experts=1" if sm == 120 else "experts=0",
        "--pin-cpu-memory",
        "false",
        "--disable-conditioning-cache",
        "--quality",
        "high",
        "--enable-cache-dit",
        "false",
        "--seed",
        str(seed),
        "--guidance-scale",
        "1",
        "--num-inference-steps",
        "16",
        "--width",
        "1280",
        "--height",
        "720",
        "--num-frames",
        "126",
        "--fps",
        "25",
        "--save-output",
        "--output-file-path",
        str(base / "out" / f"tea-{seed}.mp4"),
        "--prompt",
        prompt,
    ]
    return {
        "notice": NOTICE,
        "profile": {"vram_class_gb": vram, "compute_capability": sm, "evidence": evidence},
        "sglang_revision": REV,
        "checkpoint_bytes": INDEX["bytes"],
        "workspace": str(base),
        "checkpoint": str(model),
        "environment": {
            "CUDA_VISIBLE_DEVICES": "0",
            "PYTORCH_ALLOC_CONF": "expandable_segments:True",
            "SGLANG_MAGI2_BASE_TIER": "gptq_int4",
        },
        "download_examples": downloads,
        "offline_generation_example": generation,
    }


def examples(plan):
    """Render reviewable Bash text. Nothing here is executed by this module."""
    quote = shlex.quote
    cfg = plan["profile"]
    target = PurePosixPath(plan["workspace"])
    sm = cfg["compute_capability"]
    lines = [
        "# " + NOTICE,
        "# https://huggingface.co/sand-ai/MAGI-2/blob/main/LICENSE",
        "# " + cfg["evidence"],
        "# 下列文字僅供具備使用資格者逐段核對。實際執行會下載約 350.47 GB 並佔用 GPU。",
        "set -euo pipefail",
        "umask 077",
        f"ROOT={quote(str(target))}",
        f"MODEL_PATH={quote(plan['checkpoint'])}",
        'mkdir -p "$ROOT" "$ROOT/out" "$ROOT/tmp" "$ROOT/checkpoint"',
        'export HF_HOME="$ROOT/hf" TMPDIR="$ROOT/tmp" UV_CACHE_DIR="$ROOT/uv-cache"',
        'export TRITON_CACHE_DIR="$ROOT/triton" TORCHINDUCTOR_CACHE_DIR="$ROOT/inductor"',
        'cd "$ROOT"',
        "nvidia-smi --query-gpu=name,memory.total,memory.free,compute_cap --format=csv",
        'df -h "$ROOT"',
        "# 請確認是全新工作目錄、可用 SSD 容量、CUDA 13.4 驅動相容性、Git、uv、Cargo、FFmpeg 及 jq。",
        'if [[ ! -e "$ROOT/sglang" ]]; then',
        '  git clone --filter=blob:none --no-checkout https://github.com/sgl-project/sglang.git "$ROOT/sglang"',
        '  git -C "$ROOT/sglang" checkout --detach ' + REV,
        "fi",
        'cd "$ROOT/sglang"',
        'test "$(git rev-parse HEAD)" = ' + REV,
        "if [[ ! -e .venv/bin/python ]]; then uv venv --python 3.12; fi",
        "source .venv/bin/activate",
        'uv pip install -e "python[diffusion]" --prerelease=allow',
        "uv pip check",
        'uv pip freeze > "$ROOT/installed-versions.txt"',
        "command -v hf",
        "command -v sglang",
        "export CUDA_VISIBLE_DEVICES=0",
        "python - <<'CHECK_GPU'",
        "import torch, transformers",
        "print(torch.__version__, torch.version.cuda, transformers.__version__)",
        "assert torch.cuda.is_available(), 'No CUDA device'",
        f"assert torch.cuda.get_device_capability(0) == {divmod(sm, 10)!r}, 'Wrong GPU architecture'",
        "free, total = torch.cuda.mem_get_info(0)",
        "print('GPU GiB available / total', round(free / 2**30, 2), round(total / 2**30, 2))",
        "CHECK_GPU",
        "# 僅在確認授權及環境無誤後，逐條執行下列下載命令。",
    ]
    for i, argv in enumerate(plan["download_examples"]):
        lines.append(shlex.join(argv))
        if i == 0:
            lines.append('(cd "$MODEL_PATH/base" && sha256sum -c SHA256SUMS)')
    lines.extend(
        [
            "# 對照清單中的 SHA-256 後再進入本機推理。不另行下載 BF16 base。",
            'test -s "$MODEL_PATH/base/audio_latent_stats.safetensors"',
            'test -s "$MODEL_PATH/text_encoder/model.safetensors.index.json"',
            'test -s "$MODEL_PATH/turbo_vae/model.safetensors"',
            'test -s "$MODEL_PATH/vae/Wan2.2_VAE.pth"',
            'test -s "$MODEL_PATH/ear_vae/pretrained_weight/ear_vae_44k.pyt"',
            "# 本機一次性生成。請先核對已有檔案，防止覆蓋。",
            "test ! -e " + quote(plan["offline_generation_example"][-3]),
            'cd "$ROOT/out"',
            "unset SGLANG_MAGI2_SM103_FP8_MOE",
        ]
    )
    for key, value in plan["environment"].items():
        lines.append(f"export {key}={quote(value)}")
    lines.append(shlex.join(plan["offline_generation_example"]))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vram", choices=tuple(PROFILES), type=int, help="名義顯存級距，單位 GB")
    parser.add_argument("--sm", choices=(90, 120), type=int, help="由 compute_cap 9.0 或 12.0 換算")
    parser.add_argument("--root", default=DEFAULT_ROOT)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--format", choices=("summary", "json", "commands"), default="summary")
    args = parser.parse_args()
    if args.format == "summary":
        print(NOTICE)
        print(f"模型組件合計 {INDEX['bytes'] / 1e9:.2f} GB，建議預留 400–450 GB 本地 SSD。")
        for gb, line in PROFILES.items():
            if not args.vram or gb == args.vram:
                print(gb, "GB", line)
        print("範例只顯示命令：python3 sglang_plan.py --vram 32 --sm 120 --format commands")
        return
    if not args.vram or not args.sm:
        parser.error("必須同時提供 --vram 與 --sm，不能從顯存容量推斷 GPU 架構。")
    try:
        plan = build(args.vram, args.sm, args.root, args.seed, args.prompt)
    except ValueError as exc:
        parser.error(str(exc))
    print(examples(plan) if args.format == "commands" else json.dumps(plan, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
