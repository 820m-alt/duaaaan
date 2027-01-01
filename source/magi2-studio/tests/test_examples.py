import json
from pathlib import Path

import pytest

from backend.graph import Submission, graph
from tools.models import source_urls

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted((ROOT / "examples").glob("*/*.studio.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.parent.name + "-" + p.name.split(".")[0])
def test_production_example(path):
    edition = path.parent.name
    job = Submission.model_validate_json(path.read_text()).request
    stem = path.name.split(".")[0]
    wf = json.loads((path.parent / (stem + ".api.json")).read_text())["prompt"]
    expected = graph(job, "sample", edition)
    prefix = "PreviewStudio/INT8/" if edition == "int8" else "PreviewStudio/"
    if edition == "fitq":
        prefix = "PreviewFITQ/"
    if edition=="24g":prefix="ND24/"
    expected["14"]["inputs"]["filename_prefix"] = prefix + stem
    assert wf == expected
    ui = json.loads((path.parent / (stem + ".ui.json")).read_text())
    nodes = {str(x["id"]): x for x in ui["nodes"]}
    assert nodes.keys() == wf.keys()
    assert all(n["type"] == wf[k]["class_type"] for k, n in nodes.items())
    assert len(set(connection[0] for connection in ui["links"])) == len(ui["links"])
    for row in ui["links"]:
        link, source, slot, dest, pin, _ = row
        assert link in nodes[str(source)]["outputs"][slot]["links"]
        target = nodes[str(dest)]["inputs"][pin]
        assert target["link"] == link
        assert wf[str(dest)]["inputs"][target["name"]] == [str(source), slot]
    if job.image:
        assert (ROOT / "frontend/public" / job.image).is_file()
        assert nodes["21"]["widgets_values"][0] == job.image
    assert nodes["2"]["widgets_values"][0] == job.prompt
    assert nodes["8"]["widgets_values"][0] == job.seed
    if edition=="24g":
        assert nodes["5"]["type"]=="StudioPreviewRoute24" and nodes["5"]["widgets_values"][0]=="8-NFE"
        assert len(wf["5"]["inputs"])==6
    elif edition == "stream":
        assert "6" not in nodes and nodes["5"]["type"] == "StudioPreviewEight"
        assert job.steps == 8 and job.guidance_audio == job.guidance_video == 1
        assert wf["9"]["inputs"]["sigmas"] == ["5", 2]
    elif edition == "int8":
        assert nodes["6"]["widgets_values"] == ["flow_unipc", job.steps, 1.0]
        assert wf["1"]["inputs"]["unet_name"].endswith(".safetensors.index.json")
        assert wf["12"]["inputs"]["vae"] == ["26", 2]
        if "18" in nodes:
            assert nodes["18"]["widgets_values"] == ["flow_unipc", 5, 1.0]
    else:
        assert nodes["6"]["widgets_values"] == [job.steps, 7.0]
    if "18" in nodes and edition != "int8":
        refined = wf["18"]["inputs"]
        assert refined["shift"] == (5.0 if edition != "pro" else 7.0)
        assert nodes["18"]["widgets_values"] == [refined["steps"], refined["shift"]]
    assert nodes["4"]["widgets_values"][:2] == list(job.base_size())


def test_mirrors():
    lite = json.loads((ROOT / "resources/models-lite.json").read_text())
    for record in lite:
        for url in source_urls(record, "hf"):
            assert url.startswith("https://huggingface.co/")
        urls = source_urls(record, "cn")
        assert all(u.startswith("https://") for u in urls)
        if record.get("alternate"):
            assert len(urls) >= 2
        assert len(set(urls)) == len(urls)


def test_launcher_notebook():
    book = json.loads((ROOT / "00-开始使用-MAGI-2.ipynb").read_text())
    for cell in book["cells"]:
        if cell["cell_type"] == "code":
            compile("".join(cell["source"]), "first-run", "exec")
            assert not cell.get("outputs")
            assert cell["execution_count"] is None


def test_estimate_for_selected_subset(tmp_path):
    from tools.models import FILES, inventory

    subset = [f for f in FILES if f["path"].startswith("diffusion_models/")]
    assert inventory(tmp_path, files=subset)["count"] == 1
    assert inventory(tmp_path, True, files=subset)["count"] == 2


def test_stream_fox_preset_preserves_reference():
    examples = ROOT / "examples/stream"
    old = json.loads((examples / "05-image-standard.studio.json").read_text())["request"]
    new = json.loads((examples / "06-snow-five.studio.json").read_text())["request"]
    assert old["seconds"] == 10 and new["seconds"] == 5
    assert new == dict(old, seconds=5, name="8-NFE · 雪林 · 五秒首帧")
    assert new["image"] == "snowline.png" and new["seed"] == 42
    ui = json.loads((examples / "06-snow-five.ui.json").read_text())
    widgets = {str(n["id"]): n["widgets_values"] for n in ui["nodes"]}
    assert widgets["4"] == [896, 512, 1, 5]
    assert widgets["14"][0] == "PreviewStudio/06-snow-five"


def test_stream_rain_is_distinct_from_draft():
    examples = ROOT / "examples/stream"
    draft = json.loads((examples / "02-image-draft.studio.json").read_text())["request"]
    rain = json.loads((examples / "07-rain-five.studio.json").read_text())["request"]
    assert draft["seconds"] == 2 and draft["preset"] == "draft"
    assert rain["image"] == draft["image"] == "boat.png"
    assert rain["preset"] == "standard" and rain["seconds"] == 5 and rain["seed"] == 603
    ui = json.loads((examples / "07-rain-five.ui.json").read_text())
    widgets = {str(n["id"]): n["widgets_values"] for n in ui["nodes"]}
    assert widgets["4"] == [896, 512, 1, 5]
    assert widgets["14"][0] == "PreviewStudio/07-rain-five"
    assert rain["name"] == ui["extra"]["studio"]["name"]
