"""Verify the INT8 fork stays isolated and the workflow and downloader agree."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from backend.graph import Job, graph, probe_graph
from backend.int8_graph import timing
from backend.runtime import Worker
from backend.store import Jobs
from tools import int8_launcher, models

ROOT = Path(__file__).resolve().parents[1]
ENCODER = "vae/magi2_wan2.2_vae_fp32.safetensors"


@pytest.fixture
def manifest(monkeypatch):
    files = json.loads((ROOT / "resources/models-int8.json").read_text())
    monkeypatch.setattr(models, "FILES", files)
    return files


@pytest.mark.parametrize("image", [None, "boat.png"])
@pytest.mark.parametrize("preset", ["draft", "standard", "refine"])
def test_budget(image, preset, manifest, tmp_path):
    job = Job(prompt="水面", image=image, preset=preset, seconds=2, seed=1)
    needed = models.job_inventory(tmp_path, job, "int8")
    extra = 2818780225 if image else 0
    assert needed["bytes"] == 148760249498 + extra + (6797335679 if preset == "refine" else 0)
    assert (ENCODER in needed["missing"]) == bool(image)
    data = graph(job, "id", "int8")
    assert data["5"]["class_type"] == "LTXVDualCFGGuider"
    assert data["1"]["inputs"]["unet_name"].endswith(".index.json")
    assert not any(d["class_type"].startswith("MAGI2") for d in data.values())
    assert all(f["path"] in needed["missing"] for f in manifest if f["tier"] == "text")
    assert ("27" in data) == bool(image)
    assert ("20" in data) == (preset == "refine")


def test_index(manifest):
    index = (ROOT / "resources/int8-index.json").read_bytes()
    names = set(json.loads(index)["weight_map"].values())
    assert len(names) == 3
    assert names == {Path(f["file"]).name for f in manifest if "00003.safetensors" in f["file"]}
    record = next(f for f in manifest if f["path"].endswith(".index.json"))
    assert hashlib.sha256(index).hexdigest() == record["sha256"]
    assert all(len(f["sha256"]) == 64 and len(f["revision"]) == 40 for f in manifest)
    audio = next(f for f in manifest if f["path"].startswith("checkpoints/"))
    assert models.source_urls(audio, "cn")[0].startswith("https://www.modelscope.cn/")


def test_int8_isolated_factory(tmp_path, monkeypatch):
    monkeypatch.delenv("INT8_VENV", raising=False)
    tool = tmp_path / ".int8-venv/bin/comfyui"
    tool.parent.mkdir(parents=True)
    tool.touch()
    source = tmp_path / "tools/studio_probe.py"
    source.parent.mkdir()
    source.write_text("# test")
    home = tmp_path / "data"
    args = int8_launcher.arguments(tmp_path, home, tmp_path / "weights", 18342, False)
    assert args[:2] == [str(tool), "serve"]
    assert "--guess-settings" in args and "--offline" in args
    assert "--disable-dynamic-vram" not in args and "--disable-known-models" in args
    assert "--tensor-parallel-size" in args
    assert args[args.index("--listen") + 1] == "127.0.0.1"
    monkeypatch.setenv("INT8_SAFE", "1")
    args = int8_launcher.arguments(tmp_path, home, tmp_path / "weights", 18342, False)
    assert "--disable-pinned-memory" in args and "--cache-none" in args
    dest = home / "engine-int8/custom_nodes"
    (dest / "external.py").touch()
    with pytest.raises(RuntimeError):
        int8_launcher.arguments(tmp_path, home, tmp_path / "weights", 18342, False)
    assert (dest / "external.py").is_file()
    env = int8_launcher.environment(dict(PYTHONPATH="x", MAGI2_FORK_DIR="x", COMFYUI_INPUT_DIRECTORY="x"))
    assert (
        "PYTHONPATH" not in env and "MAGI2_FORK_DIR" not in env and "COMFYUI_INPUT_DIRECTORY" not in env
    )


def test_int8_worker_and_validation(tmp_path):
    async def init():
        db = Jobs(tmp_path / "test.db")
        w = Worker(db, "http://127.0.0.1:8188", tmp_path, edition="int8")
        try:
            assert w.client.build_request("GET", "/system_stats").url.path == "/api/system_stats"
            assert w.stages["1"] != "加载 NVFP4 模型"
            assert w.client.build_request("GET", w.url + "/api/queue").url.path == "/api/queue"
        finally:
            await w.client.aclose()

    asyncio.run(init())
    p = probe_graph("test", "int8")
    assert p["4"]["class_type"] == "EmptyMagi2Latent"
    assert p["51"]["class_type"] == "StudioAVProbe"
    assert timing(2)["video_frames"] == 25
    assert timing(8)["video_seconds"] == 7.76
    assert timing(10, True)["video_frames"] == 249
    with pytest.raises(ValueError):
        graph(Job(prompt="检查路径"), "../invalid", "int8")


def test_text_mode_cli(tmp_path):
    result = subprocess.run(
        [sys.executable, "tools/models.py", "--only", "text", "--plan", "--root", str(tmp_path)],
        env={**os.environ, "MAGI_EDITION": "int8"},
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    )
    assert json.loads(result.stdout)["bytes"] == 148760249498
    assert not list(tmp_path.iterdir())
