import json
from itertools import product
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.graph import Job, Submission, graph
from tools.models import ROOT


@pytest.mark.parametrize(
    "edition,aspect,preset,image",
    list(
        product(
            ("pro", "lite"), ("wide", "tall"), ("draft", "standard", "refine"), (None, "snowline.png")
        )
    ),
)
def test_graph_contract(edition, aspect, preset, image):
    job = Job(
        prompt="  雪林  ",
        image=image,
        steps=19,
        aspect=aspect,
        preset=preset,
        seed=0,
        negative="水印",
        guidance_video=4.1,
        guidance_audio=6.25,
        seconds=10 if edition == "pro" else 5.0,
    )
    g = graph(job, "qa", edition)
    assert "prompt" not in g and g["2"]["inputs"]["text"] == "雪林"
    assert g["3"]["inputs"]["kind"] == "prompt" and g["3"]["inputs"]["text"] == "水印"
    assert g["5"]["inputs"]["video_cfg"] == 4.1 and g["5"]["inputs"]["audio_cfg"] == 6.25
    assert g["8"]["inputs"]["noise_seed"] == 0
    assert g["6"]["inputs"]["steps"] == 19
    w, h = job.base_size()
    assert (g["4"]["inputs"]["width"], g["4"]["inputs"]["height"]) == (w, h)
    assert (w > h) == (aspect == "wide")
    assert ("21" in g) == bool(image)
    if image:
        assert g["2"]["inputs"]["image"] == ["21", 0]
        assert g["2"]["inputs"]["width"] == w
        assert g["21"]["inputs"]["image"] == image
    if preset == "refine":
        assert g["18"]["inputs"]["steps"] == 5
        assert g["16"]["inputs"]["seed"] == 0
        assert (g["16"]["inputs"]["width"], g["16"]["inputs"]["height"]) == job.size()
        assert g["11"]["inputs"]["samples"] == ["20", 0]
        assert g["13"]["inputs"]["fps"] == ["16", 1]
    else:
        assert "18" not in g and "16" not in g
    assert g["12"]["inputs"]["samples"] == (
        ["22", 0] if edition == "lite" and preset == "refine" else ["9", 0]
    ) and g["13"]["inputs"]["audio"] == ["12", 0]
    if edition == "lite":
        assert g["5"]["inputs"]["verbose"] is False
        assert g["4"]["inputs"]["seconds"] == 5.0
        assert "ckpt_root" not in g["2"]["inputs"]
        assert "text_encoder" in g["2"]["inputs"] and "audio_vae" in g["12"]["inputs"]
    else:
        assert g["2"]["inputs"]["text_encoder_device"] == "gpu (low RAM)"
    for row in g.values():
        for arg in row["inputs"].values():
            if isinstance(arg, list):
                assert arg[0] in g and len(arg) == 2 and isinstance(arg[1], int)


@pytest.mark.parametrize(
    "values",
    [
        {"prompt": " "},
        {"seed": -1},
        {"seed": 2**53},
        {"steps": False},
        {"steps": 0},
        {"steps": 999},
        {"seconds": 0.1},
        {"seconds": 10.5},
        {"guidance_video": float("nan")},
        {"guidance_audio": -1},
        {"image": "/root/x"},
        {"image": "../danger.png"},
        {"image": "evil.exe"},
        {"engine": "wan22"},
        {"width": 5120},
        {"preset": "1080p"},
        {"prompt": "x" * 5001},
    ],
)
def test_malformed(values):
    with pytest.raises(ValidationError):
        Job(**({"prompt": "hello"} | values))


def test_overrides():
    with pytest.raises(ValidationError):
        Submission(workflow={"run": "anything"})
    with pytest.raises(ValueError):
        graph(Job(prompt="light", seconds=5), "id")
    assert graph(Job(prompt="light"), "id")["3"]["inputs"]["kind"] == "default negative prompt"
    assert graph(Job(prompt="c", encoder="cpu"), "id")["3"]["inputs"]["text_encoder_device"] == "cpu"


def test_catalog():
    expected = {
        "models.json": (135088386849, 148573030737, 25),
        "models-lite.json": (94338479424, 107823123312, 5),
    }
    for filename, (base, total, count) in expected.items():
        rows = json.loads((ROOT / "resources" / filename).read_text())
        assert sum(x["bytes"] for x in rows) == total
        assert sum(x["bytes"] for x in rows if not x["refiner"]) == base
        assert len(set(x["path"] for x in rows)) == len(rows) == count
        for r in rows:
            assert len(r["revision"]) == 40 and len(r["sha256"]) == 64 and int(r["sha256"], 16)
            assert not Path(r["path"]).is_absolute() and ".." not in Path(r["path"]).parts


def test_storyboard_uses_timeline():
    job = Job(
        prompt="boat", seconds=5, image="boat.png", story={"beats": ["起", "承", "合"], "ambience": "雨"}
    )
    g = graph(job, "example", "lite")
    body = json.loads(g["2"]["inputs"]["text"])
    assert body["global_layer"]["audio_baseline"]["ambience"] == "雨"
    assert body["global_layer"]["description"] == "boat"
    points = body["dynamic_layer"]["timeline_segments"]
    assert points[1]["segment_basic_info"] == {
        "timestamp_range": "1.50s–3.50s",
        "segment_description": "承",
    }
    assert g["2"]["inputs"]["image"] == ["21", 0]
    assert g["3"]["inputs"]["kind"] == "default negative prompt"
    for bad in (["x", "y"], ["x", "y", ""], ["x", "y", " " * 100], ["x", "y", "z" * 321]):
        with pytest.raises(ValidationError):
            Job(prompt="boat", story={"beats": bad})
