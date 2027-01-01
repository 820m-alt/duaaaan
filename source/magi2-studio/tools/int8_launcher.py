"""Run the pinned HiddenSwitch fork independently of both Studio and stock ComfyUI."""

import os
import shutil
from pathlib import Path


def environment(env):
    result = {k: v for k, v in env.items() if not k.startswith(("COMFYUI_", "MAGI2_"))}
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PYTORCH_ALLOC_CONF"):
        result.pop(key, None)
    result.update(
        OTEL_SDK_DISABLED="true",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        DO_NOT_TRACK="1",
    )
    if env.get("STUDIO_INT4") == "1":
        result.update(
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
            PREVIEW_S4_ENABLE_CUDA="1",
            PREVIEW_S4_IO="map",
        )
    return result


def arguments(root: Path, home: Path, models: Path, port: int, cpu: bool) -> list[str]:
    venv = Path(os.getenv("INT8_VENV", root / ".int8-venv")).expanduser().resolve()
    executable = venv / "bin/comfyui"
    if not executable.is_file():
        raise RuntimeError("缺少 INT8 专用 ComfyUI，请在独立环境运行 ./studio setup int8")
    base = home / "engine-int8"
    plugins = base / "custom_nodes"
    if base.is_symlink() or plugins.is_symlink():
        raise RuntimeError("INT8 节点目录不可为链接")
    plugins.mkdir(parents=True, exist_ok=True)
    probe = plugins / "studio_probe.py"
    original = root / "tools/studio_probe.py"
    permitted = {"studio_probe.py", "__pycache__"}
    use_int4 = os.getenv("STUDIO_INT4") == "1"
    if use_int4:
        from int4_mode import PLUGIN, check_module, verified

        check_module(home)
        if not cpu and not verified(home):
            raise RuntimeError("需要先执行 ./studio int4 pack 或 ./studio int4 verify")
        permitted.add(PLUGIN)
    if probe.is_symlink() or any(v.name not in permitted for v in plugins.iterdir()):
        raise RuntimeError("INT8 需要独立的自检节点目录，请使用新的 MAGI_HOME")
    if not probe.exists():
        shutil.copyfile(original, probe)
    if probe.read_bytes() != original.read_bytes():
        raise RuntimeError("INT8 自检节点内容已改变，请核对引擎目录")
    args = [
        str(executable),
        "serve",
        "--listen",
        "127.0.0.1",
        "--port",
        str(port),
        "--base-directory",
        str(base),
        "--models-directory",
        str(models),
        "--input-directory",
        str(home / "input"),
        "--output-directory",
        str(home / "output"),
        "--user-directory",
        str(home / "comfy"),
        "--temp-directory",
        str(home / "work"),
        "--offline",
        "--disable-known-models",
        "--disable-auto-launch",
        "--disable-metadata",
        "--disable-assets-autoscan",
        "--disable-manager-ui",
        "--whitelist-custom-nodes",
        "studio_probe.py",
    ]
    if use_int4:
        args += ["--whitelist-custom-nodes", PLUGIN, "--disable-pinned-memory"]
        return args + (["--cpu"] if cpu else ["--tensor-parallel-size", "1", "--reserve-vram", "3"])
    if cpu:
        return args + ["--cpu", "--disable-pinned-memory"]
    args += ["--guess-settings", "--tensor-parallel-size", "1", "--reserve-vram", "2"]
    if os.getenv("INT8_SAFE") == "1":
        args += ["--cache-none", "--disable-pinned-memory"]
    else:
        args += ["--max-pinned-memory", "8", "--pinned-memory-reserve", "16"]
    return args
