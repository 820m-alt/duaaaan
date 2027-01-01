"""Offline companion compatibility check against ND Preview and ComfyUI.

No parameter data are materialized. Reads headers, builds torch meta modules and checks
the packed / unpacked dimensions for Native ND and ComfyUI. No downloads or servers.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def header(path, size):
    if path.stat().st_size != size:
        raise ValueError(f"Unexpected file length for {path.name}")
    with path.open("rb") as f:
        (n,) = struct.unpack("<Q", f.read(8))
        if not 0 < n <= 4 * 1024**2:
            raise ValueError(f"Unexpected header length for {path.name}")
        data = json.loads(f.read(n))
    if max(t["data_offsets"][1] for k, t in data.items() if k != "__metadata__") + 8 + n != size:
        raise ValueError(f"Invalid tensor span in {path.name}")
    return data


def check_shapes(reference, actual, label):
    missing = set(reference) - set(actual)
    extra = set(actual) - set(reference)
    bad = [
        k
        for k in set(reference).intersection(actual)
        if tuple(reference[k].shape) != tuple(actual[k]["shape"])
    ]
    if missing or extra or bad:
        raise ValueError(
            f"{label} incompatible, missing {len(missing)} extra {len(extra)} shape {len(bad)}"
        )
    print(label, len(reference), "shapes matched.", flush=True)


def check_all(comfy_dir, nd_dir, headers):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    sys.path.insert(0, str(comfy_dir))
    sys.argv = ["main.py", "--cpu", "--offline", "--disable-dynamic-vram"]
    import comfy.options

    comfy.options.enable_args_parsing()
    import comfy.ldm.wan.vae2_2
    import comfy.sd
    import torch
    import transformers
    from transformers import AutoConfig, Qwen3_5TextModel

    print("CPU check with", torch.__version__, "and Transformers", transformers.__version__, flush=True)
    spec = importlib.util.spec_from_file_location("offline_nd_preview", nd_dir / "__init__.py")
    nd = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = nd
    spec.loader.exec_module(nd)
    nd.magi2_comfy_model.prepare_fork_import()
    from inference.model.sa_audio_vae import create_model_from_config
    from inference.pipeline.audio_decoder import _STABLE_AUDIO_OPEN_VAE
    from offline_nd_preview.nvfp4_qwen import _PREFIX, bundled_tokenizer_dir

    video = headers["wan2.2_vae.safetensors"]
    video = {k: v for k, v in video.items() if k != "__metadata__"}
    with torch.device("meta"):
        vae = comfy.ldm.wan.vae2_2.WanVAE(
            dim=160,
            z_dim=48,
            dim_mult=[1, 2, 4, 4],
            num_res_blocks=2,
            attn_scales=[],
            temperal_downsample=[False, True, True],
            dropout=0.0,
        )
    check_shapes(vae.state_dict(), video, "Wan 2.2")
    audio = headers["stable-audio-open-1_magi2-preview_audio_vae.safetensors"]
    sub = "pretransform.model."
    audio = {k.removeprefix(sub): v for k, v in audio.items() if k.startswith(sub)}
    with torch.device("meta"):
        vae = create_model_from_config(_STABLE_AUDIO_OPEN_VAE)
    check_shapes(vae.state_dict(), audio, "Stable Audio Open pretransform")

    data = headers["qwen3.5-27b-magi2-preview-nvfp4.safetensors"]
    if data["__metadata__"]["quant_algo"] != "NVFP4":
        raise ValueError("Unexpected Qwen storage")
    root = Path(bundled_tokenizer_dir())
    if not (root / "tokenizer.json").is_file():
        raise ValueError("Missing ND tokenizer")
    cfg = AutoConfig.from_pretrained(str(root), local_files_only=True).text_config
    cfg.use_cache = False
    if cfg.hidden_size != 5120:
        raise ValueError("Qwen text dimension must be 5120 for Preview.")
    with torch.device("meta"):
        text = Qwen3_5TextModel(cfg)
    used, replaced = {"__metadata__"}, set()
    for name, mod in text.named_modules():
        if not isinstance(mod, torch.nn.Linear):
            continue
        stem = _PREFIX + name
        row = data[stem + ".weight"]
        if row["dtype"] != "U8":
            continue
        n, k = mod.out_features, mod.in_features
        for ext, dtype, shape in (
            (".weight", "U8", [n, k // 2]),
            (".weight_scale", "F8_E4M3", [n, k // 16]),
            (".weight_scale_2", "F32", []),
            (".input_scale", "F32", []),
        ):
            key = stem + ext
            if data[key]["dtype"] != dtype or data[key]["shape"] != shape:
                raise ValueError(f"Wrong NVFP4 tensor at {key}")
            used.add(key)
        replaced.add(stem + ".weight")
    for name, par in text.named_parameters():
        key = _PREFIX + name
        if key in replaced:
            continue
        if list(par.shape) != data[key]["shape"]:
            raise ValueError(f"Unexpected Qwen shape for {key}")
        used.add(key)
    if len(replaced) != 496 or set(data) != used:
        raise ValueError(
            f"Qwen mismatch, {len(replaced)} packed layers, {len(set(data) - used)} unused tensors"
        )
    print(
        "Qwen 3.5 NVFP4", len(replaced), "packed linears,", len(used) - 1, "tensors matched.", flush=True
    )

    ref = headers.get("magi2_refiner.safetensors")
    if ref is not None:
        m = nd.magi2_comfy_model
        cfg = m.MAGI2RefinerConfig({"image_model": m.REFINER_IMAGE_MODEL})
        cfg.set_inference_dtype(torch.bfloat16, None)
        model = cfg.get_model({}, device=torch.device("cpu"))
        check_shapes(
            model.diffusion_model.state_dict(),
            {k: v for k, v in ref.items() if k != "__metadata__"},
            "Optional ND refiner",
        )
    print("Companion header checks passed. No inference.", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models", type=Path, required=True)
    p.add_argument("--comfy", type=Path, required=True)
    p.add_argument("--nd", type=Path, required=True)
    args = p.parse_args()
    loaded = {}
    for row in json.loads((ROOT / "resources/models-fitq.json").read_text()):
        path = args.models / row["path"]
        if path.name.startswith("magi2_preview_fitq2_") or (row["refiner"] and not path.exists()):
            continue
        loaded[path.name] = header(path, row["bytes"])
    check_all(args.comfy.resolve(), args.nd.resolve(), loaded)
