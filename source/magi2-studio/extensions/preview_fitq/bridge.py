"""Private adapter from one Preview FITQ file to ND's Preview MODEL and guider.

The only executable model architecture comes from the ND Preview node pack.
The private codec subpackage contains only generic FITQ arithmetic and kernels.
This module never downloads a checkpoint or writes a converted model.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import types
import weakref
from pathlib import Path

import torch
from safetensors import safe_open

from .fitq_comfy import cuda_rt
from .fitq_comfy.ops import fitq_dequantize

FILENAME = "magi2_preview_fitq2_ultra.safetensors"
FILE_BYTES = 35_409_247_244
HEADER_BYTES = 613_456
HEADER_SHA256 = "0e563d197fcaceb136aab0f6fbf9ed5ec8af00bb170791e06fbe4a14ecce57c4"
LAYERS = range(2, 38)
HEADS = range(12)
EXPERTS = 256
BASE = "block.layers."
log = logging.getLogger(__name__)


def read_header(path, *, header_only=False):
    """Pin identity before accepting any tensor. Full LFS SHA is checked by the downloader."""
    path = Path(path)
    if not header_only and path.stat().st_size != FILE_BYTES:
        raise ValueError(f"Wrong checkpoint size. Expected {FILE_BYTES} bytes for {FILENAME}")
    with path.open("rb") as f:
        header = f.read(HEADER_BYTES)
    if hashlib.sha256(header).hexdigest() != HEADER_SHA256:
        raise ValueError("Unrecognized checkpoint header. Use the pinned Preview FITQ Ultra file.")
    meta = json.loads(header[8:])
    cfg = meta["__metadata__"]
    if (cfg["variant"], cfg["layout"]) != ("preview", "unified_single_file"):
        raise ValueError("This adapter accepts only the unified MAGI-2 Preview checkpoint.")
    return meta


def _nd():
    """Use the already registered ND node, independent of ComfyUI's custom module name."""
    import nodes
    node = nodes.NODE_CLASS_MAPPINGS.get("MAGI2TextEncode")
    name = getattr(node, "__module__", "").rpartition(".")[0] + ".magi2_comfy_model"
    module = sys.modules.get(name)
    if module is None or not hasattr(module, "MAGI2PreviewConfig") or not hasattr(module, "MAGI2ModelPatcher"):
        raise RuntimeError("Install the pinned ND Preview offload pack 6e1c64ef and restart ComfyUI.")
    return module


def preview_skeleton(module):
    config = module.MAGI2PreviewConfig({"image_model": module.IMAGE_MODEL})
    config.set_inference_dtype(torch.bfloat16, None)
    model = config.get_model({}, device=torch.device("cpu"))
    if os.getenv("MAGI2_LAYER_OFFLOAD") != "1":
        raise RuntimeError("Preview FITQ requires MAGI2_LAYER_OFFLOAD=1 before ComfyUI starts.")
    return model


def require_cuda(device):
    device = torch.device(device)
    if device.type != "cuda" or torch.version.cuda is None or not torch.cuda.is_available():
        raise RuntimeError("Preview FITQ generation requires NVIDIA CUDA.")
    if torch.cuda.get_device_capability(device) < (8, 0):
        raise RuntimeError("Preview FITQ requires an SM80 or newer NVIDIA GPU.")
    # Fail during startup rather than silently expanding many GB on the CPU.
    with torch.cuda.device(device):
        for check in (cuda_rt.is_inference_runtime_available, cuda_rt.is_v2_inference_runtime_available):
            if not check(device):
                details = getattr(cuda_rt, "_DEVICE_RUNTIME_STATUS", {})
                raise RuntimeError(f"FITQ CUDA JIT unavailable. Check NVRTC, drivers, FITQ_CACHE_DIR. {details}")


def _source_key(name):
    for old, new in (
        (".mlp.up_gate_proj.", ".mlp.gate_up_proj."),
        (".mlp.shared_expert_fc1.", ".mlp.shared_gate_up_proj."),
        (".mlp.shared_expert_fc2.", ".mlp.shared_down_proj."),
        (".mlp.modality_specific_shared_expert_fc1.", ".mlp.modality_gate_up_proj."),
        (".mlp.modality_specific_shared_expert_fc2.", ".mlp.modality_down_proj."),
        (".mlp.moe_mlp.gate", ".mlp.moe_mlp.router.weight"),
        (".mlp.moe_mlp.router.expert_bias_ema", ".mlp.moe_mlp.router.expert_bias"),
    ):
        name = name.replace(old, new)
    return name


def _descriptor(reader, prefix, *, expert):
    cfg = json.loads(bytes(reader.get_tensor(prefix + ".comfy_quant").tolist()))
    if (cfg["format"], cfg["version"], cfg["code"], cfg["rot_out"]) != (
        "fitq2", "2.0", "fq2" if expert else "fq4", 1
    ):
        raise ValueError(f"Unexpected FITQ descriptor at {prefix}")
    if expert:
        dims = (cfg["num_experts"], cfg["out_features"], cfg["in_features"], cfg["rot_in"])
        if cfg["kind"] != "mhl_moe_bank" or dims != (
            (256, 2560, 256, 256) if prefix.endswith(".w13") else (256, 256, 1280, 256)
        ):
            raise ValueError(f"Unexpected expert layout at {prefix}")
    return cfg


def decode_matrix(packed, scales, signs, cfg, device):
    """One dense matrix, or flattened experts sharing one input sign pattern."""
    words = packed.reshape(-1, packed.shape[-1]).to(device)
    rows = scales.reshape(-1).to(device)
    signs = signs.to(device)
    if words.is_cuda and os.getenv("PREVIEW_FITQ_FAST", "0") == "1":
        from .fast import inverse
        from .fitq_comfy.spec import CODE_SPECS
        spec = CODE_SPECS[cfg["code"]]
        n, k = rows.numel(), words.shape[1] // spec.W * 16
        # Largest physical bank is 655,360 × 256. Decode that one head only.
        q = cuda_rt.dequant_s8(spec, words, n, k)
        return inverse(q, rows, signs, cfg, spec.centre)
    return fitq_dequantize(
        words, rows, cfg["code"], cfg["unit"], cfg["rot_in"], cfg["rot_out"],
        signs, None, torch.bfloat16,
    )


class Bank:
    def __init__(self, reader, prefix):
        self.cfg = _descriptor(reader, prefix, expert=True)
        self.packed = reader.get_tensor(prefix + ".streams")
        self.scales = reader.get_tensor(prefix + ".s_row")
        self.signs = reader.get_tensor(prefix + ".sign_in")

    def expand(self, device, limit=EXPERTS):
        n = self.cfg["out_features"]
        k = self.cfg["in_features"]
        w = decode_matrix(self.packed[:limit], self.scales[:limit], self.signs, self.cfg, device)
        return w.view(limit, n, k)


def _weight_slice(self, name, start, end):
    if start % EXPERTS or end != start + EXPERTS:
        raise ValueError("Preview FITQ consumes exactly one full bank per head.")
    head = start // EXPERTS
    pair = self._preview_fitq_banks[head]
    if name == "W_gate":
        gate, up = pair[0].expand(self.gate.device).chunk(2, dim=1)
        self._preview_fitq_up = (head, up.transpose(1, 2).contiguous())
        return gate.transpose(1, 2).contiguous()
    if name == "W_up":
        cached = self._preview_fitq_up
        self._preview_fitq_up = None
        if cached is None or cached[0] != head:
            raise RuntimeError("ND Preview changed its expert order.")
        return cached[1]
    if name == "W_down":
        return pair[1].expand(self.gate.device).transpose(1, 2).contiguous()
    raise ValueError(name)


def _flash(self, x_heads, topk_probs, topk_indices):
    from inference.model.magi2_preview import _mh_moe_global_sort
    ids, probs, offsets = _mh_moe_global_sort(
        topk_probs=topk_probs, topk_indices=topk_indices, num_experts=self.num_experts
    )
    try:
        return self._flash_forward_by_head(x_heads, ids, probs, offsets)
    finally:
        self._preview_fitq_up = None


def bind_banks(denoiser, reader):
    from inference.model.magi2_preview import _magi2_moe_registry
    for layer_id in LAYERS:
        moe = denoiser.block.layers[layer_id].mlp.moe_mlp
        if (moe.num_heads, moe.num_experts, moe.ep_size) != (12, 256, 1):
            raise ValueError(f"Unexpected ND Preview expert shape at layer {layer_id}")
        # Only remove this new instance's empty NVFP4 placeholders.
        for key in ("W_gate", "W_up", "W_down"):
            for ext in ("", "_bscale", "_scale"):
                if not getattr(moe, key + ext).is_meta:
                    raise ValueError("Refuse to replace materialized weights.")
                delattr(moe, key + ext)
        moe._preview_fitq_banks = [
            tuple(Bank(reader, f"{BASE}{layer_id}.mlp.heads.{head}.{tag}") for tag in ("w13", "w2"))
            for head in HEADS
        ]
        moe._preview_fitq_up = None
        moe._flash_forward = types.MethodType(_flash, moe)
        moe._expert_weight_slice = types.MethodType(_weight_slice, moe)
        # ND's registry retains every custom-op key. Keep its lookup stable without pinning a
        # discarded graph's mmap. Only this freshly allocated Preview instance is changed.
        if _magi2_moe_registry[moe._moe_key] is not moe:
            raise RuntimeError("ND Preview MoE registry mismatch.")
        _magi2_moe_registry[moe._moe_key] = weakref.proxy(moe)


def dense_state(denoiser, reader, device, *, check_interrupt=None):
    state = {}
    count = 0
    for target, meta in denoiser.state_dict().items():
        key = _source_key(target)
        src = reader.get_tensor(key)
        if src.dtype == torch.int32:
            if check_interrupt:
                check_interrupt()
            stem = key.removesuffix(".weight")
            cfg = _descriptor(reader, stem, expert=False)
            src = decode_matrix(
                src, reader.get_tensor(key + "_scale"), reader.get_tensor(key + "_sign_in"),
                cfg, device
            ).cpu()
            count += 1
        if target.endswith(".attention.sinks"):
            src = src.unsqueeze(0)
        if tuple(src.shape) != tuple(meta.shape):
            raise ValueError(f"Shape mismatch at {target}, got {tuple(src.shape)}, expected {tuple(meta.shape)}")
        state[target] = src
    if count != 216 or len(state) != 1263:
        raise ValueError(f"Unexpected Preview dense layout ({count} quantized, {len(state)} total).")
    return state


def load_preview(path, device, module, check_interrupt=None):
    read_header(path)
    require_cuda(device)
    model = preview_skeleton(module)
    denoiser = model.diffusion_model
    with safe_open(str(path), framework="pt", device="cpu") as reader:
        bind_banks(denoiser, reader)
        state = dense_state(denoiser, reader, device, check_interrupt=check_interrupt)
    model.load_model_weights(state)
    denoiser.requires_grad_(False)
    model.eval()
    # Free-RAM reload of this file must never hand it to the stock NVFP4 loader.
    patcher = module.MAGI2ModelPatcher(
        model, load_device=device, offload_device=torch.device("cpu")
    )
    log.info("MAGI-2 Preview FITQ ready. 36 layers × 12 heads, streamed one head at a time.")
    return patcher


class PreviewFITQLoader:
    RETURN_TYPES = ("MODEL",)
    FUNCTION = "load"
    CATEGORY = "MAGI-2/Preview"
    DESCRIPTION = "Pinned MAGI-2 Preview FITQ Ultra. Use the ND Preview text encoder and guider."

    @classmethod
    def INPUT_TYPES(cls):
        import folder_paths
        names = [name for name in folder_paths.get_filename_list("diffusion_models") if name == FILENAME]
        return {"required": {"weights": (names or ["(install Preview FITQ Ultra first)"],)}}

    def load(self, weights):
        if weights != FILENAME:
            raise ValueError("Choose the pinned MAGI-2 Preview FITQ Ultra checkpoint.")
        import folder_paths
        import comfy.model_management as mm
        path = folder_paths.get_full_path_or_raise("diffusion_models", weights)
        return (load_preview(path, mm.get_torch_device(), _nd(), mm.throw_exception_if_processing_interrupted),)
