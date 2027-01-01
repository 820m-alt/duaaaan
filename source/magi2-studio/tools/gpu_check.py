"""Exercise the installed MAGI-2 NVFP4 kernel on a synthetic tensor. No model weights."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def main():
    import av
    import torch
    import triton

    if not torch.cuda.is_available():
        sys.exit("此检查需要 NVIDIA GPU。下载阶段可用 ./studio doctor")
    edition = os.environ["MAGI_EDITION"]
    base = Path(os.environ["COMFY_DIR"]) / "custom_nodes"
    pack = base / (
        "comfyui-nd-magi2-offload" if edition in ("lite", "stream", "fitq","24g") else "comfyui-magi2-native"
    )
    sys.path.insert(0, str(pack.resolve()))
    import fork_env

    if edition in ("stream", "fitq","24g"):
        os.environ["MAGI2_FORK_DIR"] = str(
            Path(os.getenv("STUDIO_LEGACY_ROOT", Path(__file__).resolve().parents[1])) / "stream_runtime"
        )
    repo = Path(fork_env.prepare_fork_import())
    from inference.common.magi2_config import load_config
    from inference.flash_mh_moe.nvfp4 import (
        nvfp4_dequant_experts,
        nvfp4_dequant_reference,
        nvfp4_quantize_experts,
        pack_device_layout,
    )
    from inference.model.magi2_preview import Transformer
    from inference.pipeline.audio_decoder import SAAudioFeatureExtractor
    from transformers import Qwen3_5TextModel

    assert SAAudioFeatureExtractor and Qwen3_5TextModel
    print("设备", torch.cuda.get_device_name(), "架构", torch.cuda.get_device_capability())
    print("PyTorch", torch.__version__, "Triton", triton.__version__, "PyAV", av.__version__)
    torch.manual_seed(123)
    w = torch.randn((4, 256, 128), device="cuda", dtype=torch.bfloat16)
    code, scale, per = nvfp4_quantize_experts(w)
    q, b = pack_device_layout(code, scale)
    output = nvfp4_dequant_experts(q, b, per)
    expected = nvfp4_dequant_reference(q, b, per)
    torch.cuda.synchronize()
    torch.testing.assert_close(output, expected, atol=0, rtol=0)
    print("NVFP4 PASS", tuple(output.shape))
    with torch.device("meta"):
        model = Transformer(
            load_config(str(repo / "configs/local/1gpu_preview.json")).arch_config, ep_size=1
        )
    print(
        "Transformer 结构加载通过", len(model.state_dict()), "项。仅检查算子与结构，未执行完整模型推理。"
    )

    if edition == "fitq":
        root = Path(__file__).resolve().parents[1]
        home = Path(os.environ["MAGI_HOME"])
        os.environ.update(FITQ_CACHE_DIR=str(home / "cache/fitq"), FITQ_USE_CTYPES="1")
        sys.path.insert(0, str(root / "extensions"))
        from fitq_check import test_file
        from preview_fitq import bridge

        bridge.require_cuda(torch.device("cuda:0"))
        path = Path(os.getenv("WEIGHTS_DIR", home / "models")) / "diffusion_models" / bridge.FILENAME
        if not path.exists():
            print("FITQ CUDA JIT PASS。需先使用 ./studio weights 下载模型，再做逐头校验。")
            return
        test_file(path, True, True)

    if edition in ("stream","24g"):
        from stream_nodes import SIGMAS, checked_state, path_for_adapter, weights_for_patch

        path = path_for_adapter()
        if not path.exists():
            sys.exit("算子通过，但缺少 8-NFE 适配器。请核对路径或使用 ./studio weights --only adapter")
        root = (
            Path(os.getenv("STUDIO_LEGACY_ROOT", Path(__file__).resolve().parents[1])).parent
            / "MAGI-2-Preview-Distill"
        )
        if root.is_dir():
            sys.path.insert(0, str(root))
            from magi2_distill.sigmas import get_8nfe_sigmas

            assert tuple(get_8nfe_sigmas()) == SIGMAS
        count = len(
            weights_for_patch(
                checked_state(path), {"diffusion_model." + k: v for k, v in model.state_dict().items()}
            )
        )
        print("STREAM_LORA_PASS", count, "兼容层，固定 8 次单分支采样，未生成视频。")


if __name__ == "__main__":
    root = Path(os.environ["MAGI_HOME"]) / "cache"
    os.environ.update(
        {
            "TRITON_CACHE_DIR": str(root / "triton"),
            "TORCHINDUCTOR_CACHE_DIR": str(root / "inductor"),
            "HF_HUB_OFFLINE": "1",
            "XDG_CACHE_HOME": str(root),
        }
    )
    main()
