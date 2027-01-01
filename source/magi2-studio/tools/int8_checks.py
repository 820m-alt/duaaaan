"""Offline validation for the dedicated HiddenSwitch ComfyUI process."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ["MAGI_HOME"])
sys.path.insert(0, str(ROOT))
for key, path in (
    ("XDG_CACHE_HOME", "cache"),
    ("HF_HOME", "cache/hf"),
    ("TRITON_CACHE_DIR", "cache/triton"),
):
    os.environ[key] = str(HOME / path)
os.environ["DO_NOT_TRACK"] = "1"


def operator_test():
    """Test an actual signed INT8 matrix multiply and import the installed MAGI-2 code."""
    import torch
    from comfy.ldm.magi2.model import MultiHeadMoE

    if not torch.cuda.is_available():
        sys.exit("此项要求 NVIDIA GPU，无卡时可使用 ./studio weights --plan")
    torch.manual_seed(17)
    left = torch.randint(-90, 90, (128, 128), dtype=torch.int8)
    right = torch.randint(-90, 90, (128, 64), dtype=torch.int8)
    expected = left.int() @ right.int()
    got = torch._int_mm(left.cuda(), right.cuda()).cpu()
    torch.testing.assert_close(expected, got, atol=0, rtol=0)
    assert hasattr(torch, "_grouped_mm") and MultiHeadMoE
    print(torch.cuda.get_device_name(), torch.__version__, version("comfyui"))
    print("INT8 GEMM PASS · 已导入 MAGI-2 MoE。未加载实际权重，尚未测试完整 ConvRot 推理。")


async def validate(base):
    from comfy.cli_args import default_configuration
    from comfy.cmd.execution import validate_prompt
    from comfy.component_model.workflow_convert import convert_ui_to_api
    from comfy.execution_context import context_configuration
    from comfy.nodes_context import get_nodes

    from backend.graph import Job, graph, probe_graph
    from backend.int8_graph import REQUIRED_NODES
    from tools.models import FILES

    cfg = default_configuration()
    cfg.cpu, cfg.offline = True, True
    cfg.disable_partner_nodes = cfg.disable_known_models = True
    cfg.disable_all_custom_nodes = False
    for attr, path in {
        "base": "",
        "input": "input",
        "output": "output",
        "user": "user",
        "temp": "temp",
    }.items():
        (base / path).mkdir(parents=True, exist_ok=True)
        setattr(cfg, attr + "_directory", str(base / path))
    (base / "custom_nodes").mkdir()
    shutil.copyfile(ROOT / "tools/studio_probe.py", base / "custom_nodes/studio_probe.py")
    for row in FILES:
        target = base / "models" / row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.name.endswith(".index.json"):
            index = ROOT / "resources/int8-index.json"
            assert hashlib.sha256(index.read_bytes()).hexdigest() == row["sha256"]
            shutil.copyfile(index, target)
        else:
            target.touch()
    for name in ("boat.png", "tea.png", "snowline.png"):
        shutil.copyfile(ROOT / "frontend/public" / name, base / "input" / name)
    with context_configuration(cfg):
        installed = get_nodes().NODE_CLASS_MAPPINGS
        assert all(name in installed for name in REQUIRED_NODES)
        prompts = [probe_graph("test", "int8")]
        for preset in ("draft", "standard", "refine"):
            for aspect in ("wide", "tall"):
                for image in (None, "snowline.png"):
                    job = Job(
                        prompt="雪林", image=image, preset=preset, aspect=aspect, seconds=2, seed=42
                    )
                    prompts.append(graph(job, "test", "int8"))
        count = 0
        for src in sorted((ROOT / "examples/int8").glob("*.ui.json")):
            raw = json.loads(src.read_text())
            ui_graph = convert_ui_to_api(raw, preserve_unknown_nodes=False)
            api_graph = json.loads(src.with_name(src.name.replace(".ui.", ".api.")).read_text())["prompt"]
            assert ui_graph.keys() == api_graph.keys()
            for k, v in api_graph.items():
                assert (
                    ui_graph[k]["inputs"] == v["inputs"] and ui_graph[k]["class_type"] == v["class_type"]
                )
            prompts.append(ui_graph)
            count += 1
        assert count == 6
        for i, g in enumerate(prompts):
            result = await validate_prompt(uuid.uuid4().hex, g)
            if not result.valid or result.node_errors or set(result.good_output_node_ids) != {"14"}:
                raise RuntimeError(str((i, result.error, result.node_errors))[:900])
        print(
            f"VALID INT8 {version('comfyui')} · {len(prompts)} graphs, including {count} UI round trips · virtual weights, no inference"
        )


if __name__ == "__main__":
    task = sys.argv[1]
    sys.argv[:] = sys.argv[:1]
    assert version("comfyui") == "0.50.0.4"
    if task == "gpu-check":
        operator_test()
    elif task == "validate":
        here = Path.cwd()
        with tempfile.TemporaryDirectory(prefix="studio-int8-") as tmp:
            try:
                os.chdir(tmp)
                asyncio.run(validate(Path(tmp)))
            finally:
                os.chdir(here)
    else:
        sys.exit("仅支持 validate 或 gpu-check")
