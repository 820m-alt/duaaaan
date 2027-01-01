#!/usr/bin/env python3
"""Validate the emitted commands with the Python standard library. No installation or inference."""

import argparse
import ast
import shlex
from pathlib import Path

from sglang_plan import INDEX, REV, build, examples

SUPPORTED = {
    "--model-path": str,
    "--num-gpus": int,
    "--ulysses-degree": int,
    "--tp-size": int,
    "--attention-backend": str,
    "--use-fsdp-inference": bool,
    "--warmup-mode": str,
    "--component-residency": list,
    "--dit-layerwise-resident-layers": float,
    "--dit-offload-prefetch-size": float,
    "--layerwise-prefetch-size": str,
    "--pin-cpu-memory": bool,
    "--disable-conditioning-cache": None,
    "--quality": str,
    "--enable-cache-dit": bool,
    "--seed": int,
    "--guidance-scale": float,
    "--num-inference-steps": int,
    "--width": int,
    "--height": int,
    "--num-frames": int,
    "--fps": int,
    "--save-output": None,
    "--output-file-path": str,
    "--prompt": str,
}
SOURCES = [
    "python/sglang/multimodal_gen/runtime/server_args/server_args.py",
    "python/sglang/multimodal_gen/configs/sample/sampling_params.py",
    "python/sglang/multimodal_gen/runtime/entrypoints/cli/generate.py",
]


def declarations(root):
    seen = {}
    for src in SOURCES:
        file = root / src
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or not call.args:
                continue
            first = call.args[0]
            if not isinstance(first, ast.Constant) or first.value not in SUPPORTED:
                continue
            flag = first.value
            config = {k.arg: ast.unparse(k.value) for k in call.keywords}
            if config.get("action") == "StoreBoolean":
                assert SUPPORTED[flag] is bool
            elif config.get("action") == "'store_true'":
                assert SUPPORTED[flag] is None
            elif flag == "--component-residency":
                assert config.get("nargs") == "'+'" and config["type"] == "str"
            else:
                assert config["type"] == SUPPORTED[flag].__name__, (flag, config)
            seen[flag] = (src, first.lineno)
    assert set(seen) == set(SUPPORTED), set(SUPPORTED) - set(seen)
    return seen


def check():
    assert INDEX["sglang"] == REV
    assert INDEX["bytes"] == 350469924146
    assert len(INDEX["repositories"]) == 6
    files = []
    for repo in INDEX["repositories"]:
        assert len(repo["revision"]) == 40 and int(repo["revision"], 16)
        assert repo["bytes"] == sum(f["bytes"] for f in repo["files"])
        for item in repo["files"]:
            target = Path(repo["local_dir"]) / item["file"]
            assert not target.is_absolute() and ".." not in target.parts
            files.append(str(target))
    assert len(files) == len(set(files)) == 77
    assert sum(str(f).endswith(".safetensors") and "/base/" in f for f in files) == 42
    assert "v1/MAGI-2-int4/base/audio_latent_stats.safetensors" in files
    assert not any("base/model-00001-of-00041" in f for f in files)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for flag, value in SUPPORTED.items():
        if value is None:
            parser.add_argument(flag, action="store_true", required=True)
        elif value is bool:
            parser.add_argument(flag, choices=["false", "true"], required=True)
        elif value is list:
            parser.add_argument(flag, nargs="+", required=True)
        else:
            parser.add_argument(flag, type=value, required=True)
    for cap in (32, 60, 80):
        for sm in (90, 120):
            cfg = build(cap, sm, root="/data/active projects/shot A", prompt="A cup's reflection.")
            plan = examples(cfg)
            assert "sglang serve" not in plan and "0.0.0.0" not in plan
            lines = plan.splitlines()
            assert lines[-1].startswith("sglang generate ")
            args = shlex.split(lines[-1])
            assert args == cfg["offline_generation_example"]
            opts = parser.parse_args(args[2:])
            assert opts.num_frames == 126 and (opts.num_frames - 2) % 4 == 0 and opts.fps == 25
            assert opts.width == 1280 and opts.height == 720 and opts.num_inference_steps == 16
            assert opts.num_gpus == opts.ulysses_degree == opts.tp_size == opts.guidance_scale == 1
            assert opts.use_fsdp_inference == opts.enable_cache_dit == opts.pin_cpu_memory == "false"
            assert opts.quality == "high" and opts.warmup_mode == "off" and opts.attention_backend == "fa"
            assert opts.dit_layerwise_resident_layers == 0 and opts.dit_offload_prefetch_size == 1
            assert opts.component_residency == [
                "all=component-offload",
                "text_encoder=layerwise-offload",
                "dit=layerwise-offload",
            ]
            assert opts.layerwise_prefetch_size == ("experts=1" if sm == 120 else "experts=0")
            assert opts.disable_conditioning_cache and opts.save_output
            assert all(shlex.split(shlex.join(v)) == v for v in cfg["download_examples"])
            assert len(cfg["download_examples"]) == 6
    for vram, sm in [(8, 120), (80, 80), (60, 89), (32, 100)]:
        try:
            build(vram, sm)
        except ValueError:
            continue
        raise AssertionError((vram, sm))
    print("PASS: 25 options, 6 profile combinations, 4 unsupported configurations, 77 unique files.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--sglang-source", type=Path, help="Optional local SGLang source tree for AST-only validation"
    )
    opt = ap.parse_args()
    check()
    if opt.sglang_source:
        result = declarations(opt.sglang_source)
        for flag, (src, line) in sorted(result.items()):
            print(flag, src, line)
