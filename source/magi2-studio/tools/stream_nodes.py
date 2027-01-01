"""Preview 8-NFE adapter for the ND model patcher. The base checkpoint is never overwritten.
Schedule and grouped-layer convention adapted from feifeibear/MAGI-2-Preview-Distill (Apache-2.0).
For original notices see licenses/Distill-NOTICE.txt. This NVFP4 integration is experimental.
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

import torch

DIGEST = "65e25c351713937f58d981e1a896ff8ebf6126b1f110046c0ffdc03a82d807cd"
SIZE = 197150877
SIGMAS = (
    0.9998570084571838,
    0.9807354211807251,
    0.9543717503547668,
    0.922400951385498,
    0.87478107213974,
    0.8107281923294067,
    0.6997198462486267,
    0.5109485983848572,
    0.0,
)
LORA_NAME = "lora_v2_8nfe.pt"


def path_for_adapter():
    candidate = (
        Path(os.getenv("STUDIO_LEGACY_ROOT", Path(__file__).resolve().parents[1]))
        / "resources/adapter"
        / LORA_NAME
    )
    if candidate.is_file() and candidate.stat().st_size == SIZE:
        with candidate.open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() == DIGEST:
                return candidate
    base = Path(
        os.getenv("WEIGHTS_DIR", Path(os.getenv("MAGI_HOME", "/root/autodl-tmp/magi2")) / "models")
    )
    return base / "loras" / LORA_NAME


def checked_state(path):
    if not path.is_file() or path.stat().st_size != SIZE:
        raise FileNotFoundError("需要 Preview 8-NFE 专用适配器。请在 Stream 版运行 ./studio weights")
    with path.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != DIGEST:
            raise ValueError("8-NFE 适配器校验不符，已停止加载")
        fp.seek(0)
        checkpoint = torch.load(fp, weights_only=True, map_location="cpu")
    if (
        int(checkpoint["target_nfe"]) != 8
        or int(checkpoint["lora_rank"]) != 32
        or float(checkpoint["lora_alpha"]) != 32
        or len(checkpoint["state_dict"]) != 448
    ):
        raise ValueError("适配器结构或采样计划不匹配")
    return checkpoint["state_dict"]


def weights_for_patch(state, metadata):
    """Build 224 low-rank pairs. Repeat only B on packed grouped-linear output rows."""
    out = {}
    triples = 0
    for key, a in state.items():
        if not key.endswith(".lora_A"):
            continue
        stem = key[:-7]
        b = state[stem + ".lora_B"]
        name = "diffusion_model." + stem + ".weight"
        if name not in metadata:
            raise KeyError("找不到 Preview 参数 " + name)
        weight = metadata[name]
        if not weight.is_floating_point() or weight.ndim != 2:
            raise ValueError("仅允许修改非量化的线性层 " + name)
        if (
            a.ndim != 2
            or b.ndim != 2
            or a.shape[0] != 32
            or b.shape[1] != 32
            or a.shape[1] != weight.shape[1]
            or weight.shape[0] not in (b.shape[0], b.shape[0] * 3)
        ):
            raise ValueError("适配器尺寸不符 " + name)
        if not torch.isfinite(a).all().item() or not torch.isfinite(b).all().item():
            raise ValueError("适配器存在非有限数值")
        if weight.shape[0] != b.shape[0]:
            b = b.repeat(3, 1)
            triples += 1
        out[name] = (b, a, 32.0, None, None, None)
    if len(out) != 224 or triples != 8:
        raise ValueError(f"Preview 适配目标不完整 {len(out)}/224, {triples}/8")
    return out


def patch_model(model, path):
    from comfy.weight_adapter.lora import LoRAAdapter

    obj = model.model.diffusion_model
    if not hasattr(obj, "integer_timesteps"):
        raise ValueError("仅适用于 MAGI-2 Preview 基础网络")
    if getattr(model, "patches", {}):
        raise ValueError("请用原始 Preview 模型，不要重复合并或叠加其他 LoRA")
    state = checked_state(path)
    pairs = weights_for_patch(state, model.model.state_dict())
    patches = {key: LoRAAdapter(set(), pair) for key, pair in pairs.items()}
    patched = model.clone()
    attached = patched.add_patches(patches, 1.0)
    if len(attached) != 224 or set(attached) != set(patches):
        raise ValueError("模型未能挂载完整 224 层 LoRA")
    patched.add_object_patch("diffusion_model.integer_timesteps", False)
    logging.info("[MAGI Studio] verified 224 LoRA layers including eight grouped projections")
    return patched


@torch.no_grad()
def euler_8nfe(model, x, sigmas, extra_args=None, callback=None, disable=None, **kw):
    """Euler integration with 8 conditional calls, starting from unscaled joint noise."""
    import comfy.model_management

    if len(sigmas) != 9 or not torch.allclose(
        sigmas.float().cpu(), torch.tensor(SIGMAS, dtype=torch.float32), atol=1e-6, rtol=0
    ):
        raise ValueError("请使用配套的 8-NFE 采样时间表，不能更改步数或截断")
    extra_args = extra_args or {}
    s_in = x.new_ones(x.shape[0])
    # The stock FLOW sampler supplies sigma_0 * noise on an empty latent.
    x = x / sigmas[0]
    for i in range(8):
        comfy.model_management.throw_exception_if_processing_interrupted()
        denoised = model(x, sigmas[i] * s_in, **extra_args)
        if callback:
            callback({"x": x, "i": i, "sigma": sigmas[i], "sigma_hat": sigmas[i], "denoised": denoised})
        velocity = (x - denoised) / sigmas[i]
        x = x + (sigmas[i + 1] - sigmas[i]) * velocity
    return x


class StudioPreviewEight:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",), "positive": ("CONDITIONING",)}}

    RETURN_TYPES = ("GUIDER", "SAMPLER", "SIGMAS")
    RETURN_NAMES = ("guider", "euler_8nfe", "sigmas")
    FUNCTION = "assemble"
    CATEGORY = "Studio / Preview"
    DESCRIPTION = (
        "仅限 Preview 114B。验证 224 个增量层，使用单分支和固定 8-NFE 时间表。请连接空音画潜变量。"
    )

    def assemble(self, model, positive):
        import comfy.samplers
        from comfy_extras.nodes_custom_sampler import Guider_Basic

        patched = patch_model(model, path_for_adapter())
        guider = Guider_Basic(patched)
        guider.set_conds(positive)
        return guider, comfy.samplers.KSAMPLER(euler_8nfe), torch.tensor(SIGMAS, dtype=torch.float32)


def set_budget():
    value = os.getenv("MAGI24_LIMIT_GIB" if os.getenv("MAGI_EDITION")=="24g" else "STREAM_LIMIT_GIB")
    if value and os.getenv("MAGI_EDITION") in ("stream","24g") and torch.cuda.is_available():
        full = torch.cuda.get_device_properties(0).total_memory
        fraction = min(1.0, float(value) * 2**30 / full)
        if not 0 < fraction <= 1:
            raise ValueError("STREAM_LIMIT_GIB 不正确")
        torch.cuda.set_per_process_memory_fraction(fraction, 0)
        logging.warning(
            "Studio process allocator capped at %.2f GiB; external allocations remain separate.",
            full * fraction / 2**30,
        )


set_budget()

NODE_CLASS_MAPPINGS = {"StudioPreviewEight": StudioPreviewEight}
NODE_DISPLAY_NAME_MAPPINGS = {"StudioPreviewEight": "Studio · Preview 8-NFE 蒸馏（实验）"}
