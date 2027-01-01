"""The experimental expert storage path remains an explicit, isolated mode."""

import hashlib
import json
import tarfile
from itertools import product
from pathlib import Path

import pytest

from backend.editor import editable
from backend.graph import Job, graph
from tools import int4_mode as s4


def test_lab_is_source_only():
    assert hashlib.sha256(s4.ARCHIVE.read_bytes()).hexdigest() == s4.CHECKSUM
    with tarfile.open(s4.ARCHIVE) as t:
        paths = []
        for member in t.getmembers():
            name = Path(member.name)
            assert member.isfile() and not name.is_absolute() and ".." not in name.parts
            assert name.parts[0] == s4.EDITION
            assert name.suffix not in (".key", ".so", ".safetensors", ".pt", ".bin", ".env")
            paths.append(member.name)
        assert len(paths) == 49
    assert sum(s4.SIZES) == s4.TOTAL


@pytest.mark.parametrize(
    "image,aspect,preset",
    list(product([None, "boat.png"], ["wide", "tall"], ["draft", "standard", "refine"])),
)
def test_int4_changes_only_loader(image, aspect, preset):
    job = Job(prompt="街灯映在水面上", image=image, preset=preset, aspect=aspect, seconds=2, seed=123)
    baseline = graph(job, "original", "int8")
    paged = s4.switch_graph(graph(job, "original", "int8"))
    assert baseline["1"]["class_type"] == "UNETLoader"
    assert paged["1"]["class_type"] == s4.NODE
    assert all(baseline[key] == v for key, v in paged.items() if key != "1")
    canvas = editable(job, paged, "int8")
    widgets = {n["id"]: n for n in canvas["nodes"]}
    assert widgets[1]["widgets_values"] == ["preview-g16", 4, 512]
    assert widgets[1]["type"] == s4.NODE and widgets[8]["widgets_values"][0] == 123
    if preset == "refine":
        assert widgets[15]["type"] == "UNETLoader"
    assert widgets[2]["widgets_values"][0] == job.prompt
    assert widgets[4]["widgets_values"][:2] == list(job.base_size())
    with pytest.raises(ValueError):
        s4.switch_graph(paged)


def test_bundle_marks(tmp_path, monkeypatch):
    folder = tmp_path / "bundle"
    folder.mkdir()
    (tmp_path / "state").mkdir()
    monkeypatch.setattr(s4, "SIZES", (6, 5, 4))
    monkeypatch.setenv("PREVIEW_S4_ROOT", str(folder))
    assert not s4.verified(tmp_path)
    for index, n in enumerate(s4.SIZES, 1):
        (folder / f"preview-routed-{index:05}-of-00003.s4store").write_bytes(bytes(n))
    manifest = folder / "s4store.json"
    manifest.write_text("{}")
    (tmp_path / "state/s4-verified.json").write_text(json.dumps(s4.snapshot(folder)))
    assert s4.verified(tmp_path)
    manifest.write_text('{"changed":true}')
    assert not s4.verified(tmp_path)


def test_disabled_outside_int8(monkeypatch):
    monkeypatch.setenv("STUDIO_INT4", "1")
    monkeypatch.setenv("MAGI_EDITION", "lite")
    assert not s4.enabled()
    monkeypatch.setenv("MAGI_EDITION", "int8")
    assert s4.enabled()
    monkeypatch.delenv("STUDIO_INT4")
    assert not s4.enabled()
