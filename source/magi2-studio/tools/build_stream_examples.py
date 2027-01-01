"""Derive timed 8-NFE editor presets and API graphs from the known Lite UI contract."""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.graph import Job, graph  # noqa: E402


def run():
    lite = ROOT / "examples/lite"
    stream = ROOT / "examples/stream"
    stream.mkdir(exist_ok=True)
    for p in lite.glob("00-*.json"):
        shutil.copyfile(p, stream / p.name)
    standard = lite / "05-image-standard.studio.json"
    cases = [(item, item.name.split(".")[0]) for item in sorted(lite.glob("*.studio.json"))]
    cases.append((standard, "06-snow-five"))
    for path, name in cases:
        spec = json.loads(path.read_text())["request"]
        spec.update(steps=8, guidance_audio=1.0, guidance_video=1.0, name="8-NFE · " + spec["name"])
        if name == "06-snow-five":
            spec.update(seconds=5.0, name="8-NFE · 雪林 · 五秒首帧")
        job = Job.model_validate(spec)
        g = graph(job, "sample", "stream")
        g["14"]["inputs"]["filename_prefix"] = "PreviewStudio/" + name
        ui = json.loads((lite / (path.name.split(".")[0] + ".ui.json")).read_text())
        nodes = {str(row["id"]): row for row in ui["nodes"] if str(row["id"]) in g}
        if name == "06-snow-five":
            nodes["4"]["widgets_values"][-1] = 5
            nodes["14"]["widgets_values"][0] = "PreviewStudio/" + name
        new = nodes["5"]
        new.update(
            type="StudioPreviewEight",
            title="8-NFE · 蒸馏 LoRA + 单分支 Euler",
            size=[411, 161],
            inputs=[{"name": "model", "type": "MODEL"}, {"name": "positive", "type": "CONDITIONING"}],
            outputs=[
                {"name": x, "type": t, "slot_index": i}
                for i, (x, t) in enumerate(
                    (("guider", "GUIDER"), ("euler_8nfe", "SAMPLER"), ("sigmas", "SIGMAS"))
                )
            ],
            widgets_values=[],
            properties={"Node name for S&R": "StudioPreviewEight"},
        )
        new["pos"] = [1008, 552 if "7" not in nodes else 935]
        for row in nodes.values():
            for port in row.get("inputs", []):
                port["link"] = None
            for port in row.get("outputs", []):
                port["links"] = None
        links = []
        for key, row in nodes.items():
            for slot, inp in enumerate(row.get("inputs", [])):
                val = g[key]["inputs"].get(inp["name"])
                if not isinstance(val, list):
                    continue
                i = len(links) + 1
                src, output = val
                a = nodes[src]["outputs"][output]
                if a["links"] is None:
                    a["links"] = []
                a["links"].append(i)
                inp["link"] = i
                links.append(
                    [i, int(src), output, int(key), slot, inp["type"] if a["type"] == "*" else a["type"]]
                )
        ui.update(
            nodes=list(nodes.values()),
            links=links,
            last_link_id=len(links),
            last_node_id=max(map(int, nodes)),
        )
        ui["extra"]["studio"].update(
            name=job.name,
            edition="stream",
            adapter="feifeibear 8NFE v2 · unmodified weights, custom ComfyUI integration",
        )
        for suffix, obj in [
            ("api", {"prompt": g}),
            ("ui", ui),
            ("studio", {"request": job.model_dump()}),
        ]:
            (stream / f"{name}.{suffix}.json").write_text(
                json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
            )
        print(name, len(nodes), len(links))


if __name__ == "__main__":
    run()
