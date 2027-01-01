"""Optional, operator-enabled CPU paged INT4 storage for the Preview INT8 fork.

All conversions run on operator-owned local files. The original INT8 files
are read-only sources. No code is compiled or executed by an HTTP request.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "resources/s4-kit.tar.gz"
CHECKSUM = "8c2df7f3b0ba07516aeda3ca41fc4ad80907bcd658197ac6e1435e9120aea7a2"
EDITION = "magi2-preview-s4-g16-lab-0.1.1"
PLUGIN = "magi2_preview_s4"
NODE = "Magi2PreviewS4PagedLoader"
ORIGINAL = "magi2_preview_int8_convrot.safetensors.index.json"
TOTAL = 67985087852
SIZES = (24988461051, 24528940536, 18467686265)


def enabled():
    return os.environ.get("STUDIO_INT4") == "1" and os.environ.get("MAGI_EDITION") == "int8"


def switch_graph(prompt):
    current = prompt["1"]
    if current["class_type"] != "UNETLoader" or current["inputs"].get("unet_name") != ORIGINAL:
        raise ValueError("需要专用 Preview INT8 原始加载器")
    prompt["1"] = {
        "class_type": NODE,
        "inputs": {"s4_bundle": "preview-g16", "threads": 4, "token_chunk": 512},
    }
    return prompt


def switch_canvas(graph):
    node = next(n for n in graph["nodes"] if n["id"] == 1)
    if node["type"] != "UNETLoader" or node.get("widgets_values") != [ORIGINAL, "default"]:
        raise ValueError("非预期的 INT8 画布")
    node.update(
        type=NODE,
        widgets_values=["preview-g16", 4, 512],
        title="Preview · INT4 存储，逐头还原 INT8",
        properties={"Node name for S&R": NODE},
    )
    node["size"] = [max(node["size"][0], 365), max(node["size"][1], 150)]
    graph.setdefault("extra", {}).setdefault("studio", {})["storage"] = "int4-g16"
    return graph


def snapshot(root):
    manifest = root / "s4store.json"
    if not manifest.is_file() or manifest.is_symlink() or not 0 < manifest.stat().st_size < 16384:
        raise ValueError("无效 G16 索引")
    result = [hashlib.sha256(manifest.read_bytes()).hexdigest()]
    for i, size in enumerate(SIZES, 1):
        file = root / f"preview-routed-{i:05}-of-00003.s4store"
        if file.is_symlink() or not file.is_file() or file.stat().st_size != size:
            raise ValueError("缺少 G16 文件或大小错误")
        result.append([file.stat().st_size, file.stat().st_mtime_ns])
    return result


def verified(home):
    try:
        bundle = Path(os.environ["PREVIEW_S4_ROOT"])
        return snapshot(bundle) == json.loads((home / "state/s4-verified.json").read_text())
    except (KeyError, OSError, ValueError):
        return False


def check_module(home):
    """No extra modules are imported from the regular INT8 engine directory."""
    plugin = home / "engine-int8/custom_nodes" / PLUGIN
    proof = home / "state/s4-build.json"
    if not proof.is_file() or plugin.is_symlink():
        raise RuntimeError("先执行 ./studio int4 prepare 准备独立实验环境")
    expected = json.loads(proof.read_text())
    if expected.get("kit") != CHECKSUM or not expected.get("files"):
        raise RuntimeError("请重新准备 INT4 插件")
    if module_files(plugin) != expected["files"]:
        raise RuntimeError("独立 INT4 节点已改变，请使用单独的干净目录")
    return plugin


def module_files(plugin):
    result = {}
    for file in plugin.rglob("*"):
        if file.is_symlink():
            raise RuntimeError("实验插件目录不允许符号链接")
        if file.is_file() and "__pycache__" not in file.parts:
            result[str(file.relative_to(plugin))] = hashlib.sha256(file.read_bytes()).hexdigest()
    return result


def prepare(home, py):
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != CHECKSUM:
        raise ValueError("INT4 工具包校验失败")
    if (home / "state/process.json").exists():
        raise RuntimeError("实验工作区正在运行，请先正常停止")
    dest = home / "engine-int8"
    if dest.exists():
        check_module(home)
        print("INT4 实验环境已准备好")
        return
    if dest.is_symlink():
        raise ValueError("无效的实验目录")
    home.mkdir(parents=True, exist_ok=True)
    state = home / "state"
    state.mkdir(exist_ok=True)
    if (home / EDITION).exists():
        raise ValueError("上一次准备不完整，请为 INT4 选择干净的 STUDIO_INT4_HOME")
    with tempfile.TemporaryDirectory(dir=home, prefix=".build-") as path:
        folder = Path(path)
        with tarfile.open(ARCHIVE, "r:gz") as archive:
            if not all(entry.isfile() for entry in archive.getmembers()):
                raise ValueError("工具包中存在未预期的文件类型")
            archive.extractall(folder, filter="data")
        lab = folder / EDITION
        subprocess.run([py, "src/compile_cpu.py"], cwd=lab, check=True)
        stage = folder / "engine-int8"
        subprocess.run([py, "src/install_node.py", "--base", str(stage)], cwd=lab, check=True)
        info = module_files(stage / "custom_nodes" / PLUGIN)
        if "build/s4_native.so" not in info:
            raise ValueError("缺少本机 G16 库")
        shutil.copyfile(ROOT / "tools/studio_probe.py", stage / "custom_nodes/studio_probe.py")
        lab.rename(home / EDITION)
        stage.rename(dest)
        (state / "s4-build.json").write_text(json.dumps({"kit": CHECKSUM, "files": info}, sort_keys=True))
    print("INT4 实验引擎已安装。原始 INT8 环境未改变。")


def operate(action):
    home = Path(os.environ["MAGI_HOME"]).resolve()
    root = Path(os.environ["PREVIEW_S4_ROOT"]).resolve()
    models = Path(os.environ["WEIGHTS_DIR"]).resolve()
    py = sys.executable
    lab = home / EDITION
    if action == "prepare":
        return prepare(home, py)
    check_module(home)

    def script(name, *args):
        subprocess.run([py, "src/" + name + ".py", *map(str, args)], cwd=lab, check=True)

    if action == "profile":
        return script("preview_s4", "profile")
    if action == "pilot":
        return script(
            "preview_s4", "pilot", "--src", models / "diffusion_models", "--threads", 4, "--iterations", 3
        )
    if action in ("smoke-cpu", "smoke-gpu", "smoke-source", "smoke-packed"):
        checkpoint = {
            "smoke-source": ["--src", models / "diffusion_models"],
            "smoke-packed": ["--bundle", root],
        }.get(action, [])
        return script(
            "smoke",
            "--device",
            "cpu" if action == "smoke-cpu" else "cuda",
            "--tokens",
            128,
            "--token-chunk",
            64,
            "--tmp-dir",
            home,
            *checkpoint,
        )
    if action == "pack":
        if root.exists():
            raise ValueError("目标已存在。请用 ./studio int4 verify 校验，或换新输出目录")
        if shutil.disk_usage(root.parent).free < TOTAL + 3 * 2**30:
            raise RuntimeError("INT4 转换需要额外约 68 GB，再预留 3 GiB 空间")
        script(
            "preview_s4",
            "pack",
            "--src",
            models / "diffusion_models",
            "--out",
            root,
            "--group",
            16,
            "--mode",
            "fit",
            "--threads",
            4,
        )
    if action in ("pack", "verify"):
        start = snapshot(root)
        script("preview_s4", "verify", "--src", root)
        if start != snapshot(root):
            raise RuntimeError("核验期间文件发生改变")
        (home / "state/s4-verified.json").write_text(json.dumps(start))
        print("G16 verified · 67,985,087,852 bytes")
        return
    raise ValueError("不支持的 G16 命令")


if __name__ == "__main__":
    try:
        operate(sys.argv[1])
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
