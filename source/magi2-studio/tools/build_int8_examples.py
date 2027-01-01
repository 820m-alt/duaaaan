"""Convert the dedicated Studio INT8 prompt graph to editable HiddenSwitch workflow JSON.

Offline emitter. Supply the original Studio root for Job validation and the five
bundled recipes; the generator itself imports neither ComfyUI nor torch.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCHEMA = json.loads((HERE / "int8_sockets.json").read_text())
FORK = "bbd354d4a59212c8a725d03437cf9ea38a0f390e"
TITLES = {
    1: "INT8 主模型 · 选择分片索引",
    2: "镜头描述",
    3: "反向描述",
    4: "画面尺寸与时长",
    5: "画面与声音引导",
    6: "预览步数",
    7: "UniPC Flow",
    8: "固定种子",
    9: "音画联合采样",
    10: "Turbo 视频解码器",
    11: "解码视频",
    12: "解码音频",
    13: "音画合成",
    14: "保存 MP4",
    15: "INT8 精修模型",
    16: "精修尺寸",
    17: "精修引导",
    18: "精修步数",
    19: "精修种子",
    20: "精修采样",
    21: "选择首帧图片",
    25: "Qwen 3.5 · INT8 文本",
    26: "Stable Audio · 音频检查点",
    27: "FP32 首帧编码器",
    51: "色条与静音轨 · 无需模型",
    52: "封装自检片段",
}
LAYOUT = {
    1: (0, 55),
    25: (0, 290),
    27: (0, 530),
    21: (0, 717),
    3: (1, 50),
    2: (1, 360),
    4: (1, 830),
    6: (2, 55),
    5: (2, 302),
    7: (2, 590),
    8: (2, 760),
    9: (3, 322),
    10: (3, 850),
    26: (3, 1080),
    11: (4, 440),
    12: (4, 720),
    13: (5, 440),
    14: (6, 366),
}
REFINE = {
    15: (3, 599),
    16: (4, 275),
    17: (4, 530),
    18: (4, 788),
    19: (4, 1040),
    20: (5, 415),
    10: (5, 743),
    26: (5, 956),
    11: (6, 404),
    12: (6, 758),
    13: (7, 448),
    14: (8, 360),
}
PROBE = {4: (0, 100), 51: (1, 110), 52: (2, 80), 14: (3, 75)}
HEIGHTS = {
    1: 141,
    25: 154,
    27: 125,
    21: 390,
    3: 239,
    2: 390,
    4: 188,
    6: 161,
    5: 207,
    7: 112,
    8: 130,
    9: 204,
    10: 117,
    26: 154,
    11: 124,
    12: 124,
    13: 238,
    14: 410,
    15: 143,
    16: 146,
    17: 168,
    18: 157,
    19: 129,
    20: 204,
    51: 117,
    52: 241,
}
CASES = (
    "01-text-draft",
    "02-image-draft",
    "03-portrait",
    "04-refine",
    "05-image-standard",
)


def ordered_keys(graph):
    done = []
    pending = sorted(graph, key=int)
    while pending:
        available = [
            key
            for key in pending
            if all(not isinstance(v, list) or v[0] in done for v in graph[key]["inputs"].values())
        ]
        if not available:
            raise ValueError("存在环或连接指向未知节点")
        for key in available:
            pending.remove(key)
            done.append(key)
    return done


def to_ui(graph, title="MAGI-2 Preview INT8"):
    """Compile a bare INT8 API graph. No ND/Colnb83 socket types are accepted."""
    probe = "51" in graph
    refine = "20" in graph
    positions = PROBE if probe else (LAYOUT | REFINE if refine else LAYOUT)
    nodes = []
    links = []
    indices = defaultdict(list)
    for order, key in enumerate(ordered_keys(graph)):
        i = int(key)
        data = graph[key]
        kind = data["class_type"]
        actual = data["inputs"]
        schema = SCHEMA[kind]
        expected_keys = set(schema["input"])
        if kind == "SaveVideo":
            expected_keys.add("format.codec")
        if set(actual) != expected_keys:
            raise ValueError(f"节点 {key} 输入不一致 {set(actual) ^ expected_keys}")
        sockets = []
        widgets = []
        for name, typ in schema["input"].items():
            value = actual[name]
            if isinstance(value, list):
                prev, slot = value
                output_type = SCHEMA[graph[prev]["class_type"]]["output"][slot]
                if typ != output_type:
                    raise ValueError(f"{key}.{name} 要求 {typ}，收到 {output_type}")
                link_id = len(links) + 1
                links.append([link_id, int(prev), slot, i, len(sockets), typ])
                indices[int(prev), slot].append(link_id)
                sockets.append({"name": name, "type": typ, "link": link_id})
            else:
                widgets.append(value)
                if kind == "SaveVideo" and name == "format":
                    widgets.append(actual["format.codec"])
                if kind == "RandomNoise" and name == "noise_seed":
                    widgets.append("fixed")
                if kind == "LoadImage" and name == "image":
                    widgets.append("image")
        x, y = positions[i]
        editable = i in (2, 4, 6, 8, 16, 18, 21) and not probe
        title_node = TITLES[i]
        if i == 2 and kind == "Magi2ImageToVideo":
            title_node = "首帧与描述 · 尺寸同下方"
        if probe and i == 4:
            title_node = "自检 · 保持默认参数"
        if probe and i == 14:
            title_node = "运行后查看 2 秒测试色条"
        nodes.append(
            {
                "id": i,
                "type": kind,
                "title": title_node,
                "pos": [45 + x * 424, y],
                "size": [368, HEIGHTS[i]],
                "flags": {},
                "order": order,
                "mode": 0,
                "inputs": sockets,
                "outputs": [
                    {"name": label, "type": value, "links": None, "slot_index": j}
                    for j, (label, value) in enumerate(zip(schema["name"], schema["output"], strict=True))
                ],
                "properties": {"Node name for S&R": kind},
                "widgets_values": widgets,
                "color": "#274636" if editable else "#2b394a",
                "bgcolor": "#141d26",
            }
        )
    for n in nodes:
        for port in n["outputs"]:
            port["links"] = indices[n["id"], port["slot_index"]] or None
    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, "magi2-int8/" + title))
    return {
        "id": uid,
        "revision": 0,
        "last_node_id": max(map(int, graph)),
        "last_link_id": len(links),
        "nodes": nodes,
        "links": links,
        "groups": [],
        "config": {},
        "extra": {
            "ds": {
                "scale": 0.76 if probe else 0.34 if refine else 0.42,
                "offset": [35, 35],
            },
            "studio": {
                "name": title,
                "edition": "int8",
                "source": f"HiddenSwitch ComfyUI {FORK}, GPL-3.0-or-later",
                "changes": "Studio Job mapping, node IDs, portrait mode, templates, editable Chinese layout and diagnostics.",
            },
        },
        "version": 0.4,
    }


def generate(studio_dir: Path, dest: Path):
    sys.path.insert(0, str(studio_dir))
    from backend.graph import Job

    sys.path.insert(0, str(ROOT / "backend"))
    import int8_graph

    dest.mkdir(parents=True, exist_ok=True)

    def write(name, payload):
        (dest / name).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    def store(slug, title, graph):
        graph["14"]["inputs"]["filename_prefix"] = "PreviewStudio/INT8/" + slug
        write(slug + ".api.json", {"prompt": graph})
        write(slug + ".ui.json", to_ui(graph, title))

    for slug in CASES:
        raw = json.loads((studio_dir / "examples/lite" / (slug + ".studio.json")).read_text())["request"]
        job = Job.model_validate(raw)
        write(slug + ".studio.json", {"request": job.model_dump()})
        store(slug, job.name or slug, int8_graph.graph(job, "example-" + slug))
    store(
        "00-environment",
        "INT8 环境自检 · 色条",
        int8_graph.probe_graph("example-probe"),
    )
    print("INT8 · 5 个生成预设 + 1 个免模型自检，输出", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio-dir", type=Path, default=ROOT)
    parser.add_argument("--dest", type=Path, default=ROOT / "examples/int8")
    args = parser.parse_args()
    generate(args.studio_dir.resolve(), args.dest.resolve())
