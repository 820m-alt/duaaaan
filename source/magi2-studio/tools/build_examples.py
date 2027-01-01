"""Create Studio presets and annotated ComfyUI workflows; uses Apache-2.0 upstream examples."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.graph import Job, graph, probe_graph  # noqa: E402

TITLES = {
    1: "加载 Preview NVFP4",
    2: "正向描述与首帧条件",
    3: "默认反向提示",
    4: "画布与时长",
    5: "画面和声音引导",
    6: "采样步数",
    7: "UniPC 采样器",
    8: "固定种子",
    9: "音画联合采样",
    10: "Wan 2.2 视频编解码",
    11: "解码画面",
    12: "解码音频",
    13: "音画合成 · 跟随上游帧率",
    14: "保存 MP4",
    15: "加载精修模型",
    16: "精修尺寸与种子",
    17: "精修引导",
    18: "精修采样计划",
    19: "禁用额外噪声",
    20: "精修采样",
    21: "选择首帧",
    22: "释放基础模型",
}
# Align generator stages so the most frequently edited controls are visible together.
POS = {
    21: [60, 120],
    10: [60, 600],
    1: [60, 840],
    2: [534, 120],
    3: [534, 632],
    4: [1008, 120],
    6: [1008, 368],
    7: [1008, 558],
    8: [1008, 738],
    5: [1008, 939],
    9: [1482, 478],
    12: [1956, 741],
    11: [1956, 329],
    13: [2430, 388],
    14: [2904, 370],
    15: [1956, 969],
    16: [1956, 168],
    17: [2430, 970],
    18: [2430, 735],
    19: [2430, 510],
    20: [2904, 390],
}
RPOS = {22: [1482, 790], 11: [3378, 324], 12: [3378, 668], 13: [3852, 370], 14: [4326, 370]}
FOX = "清晨的雪松林中，一只赤狐向右缓步前行。低机位镜头平稳跟随，阳光照亮它背上的绒毛。它停下脚步，抖动耳朵，慢慢回头。近处是轻柔的踩雪声，远处有松涛，无配乐，无旁白。"
TEA = "竖屏微距，温热的茶汤缓缓落入青瓷杯。镜头轻推，杯沿升起细细的蒸汽，水流逐渐停止。能听见清晰的倒茶声，最后一滴落入杯中，无配乐。"
BOAT = "夜雨中的街角，一只红色纸船在积水上轻轻摇晃。路灯在波纹中拉成暖色光带，镜头贴近水面平移。自然的雨声和远处轮胎压过湿地的声音，无旁白，无配乐。"


def build(edition, pack):
    target = ROOT / "examples" / edition
    target.mkdir(parents=True, exist_ok=True)
    cases = [
        (
            "01-text-draft",
            Job(name="雪林 · 文生试跑", prompt=FOX, seed=42, seconds=2 if edition == "lite" else 10),
        ),
        (
            "02-image-draft",
            Job(
                name="纸舟 · 图生试跑",
                prompt=BOAT,
                image="boat.png",
                seed=603,
                seconds=2 if edition == "lite" else 10,
            ),
        ),
        (
            "03-portrait",
            Job(
                name="茶汤 · 竖屏",
                prompt=TEA,
                preset="standard",
                aspect="tall",
                image="tea.png",
                seed=120,
            ),
        ),
        ("04-refine", Job(name="雪林 · 精修", prompt=FOX, preset="refine", seed=42)),
        (
            "05-image-standard",
            Job(name="雪林 · 图生", prompt=FOX, preset="standard", image="snowline.png", seed=42),
        ),
    ]
    for name, j in cases:
        g = graph(j, "example-" + name, edition)
        g["14"]["inputs"]["filename_prefix"] = "PreviewStudio/" + name
        generated = {"prompt": g}
        base = "magi2_model" + ("_1080p" if j.preset == "refine" else "_i2v" if j.image else "") + ".json"
        ui = json.loads((pack / "workflows" / base).read_text())
        if edition == "lite" and j.preset == "refine":
            for n in ui["nodes"]:
                if n["type"] == "MAGI2UnloadModel" and n["id"] == 21:
                    n["id"] = 22
            for link in ui["links"]:
                for k in (1, 3):
                    if link[k] == 21:
                        link[k] = 22
            ui["last_node_id"] = 22
        assert {str(n["id"]) for n in ui["nodes"]} == set(g)
        for n in ui["nodes"]:
            k = n["id"]
            n["pos"] = ((POS | RPOS)[k]) if j.preset == "refine" else POS[k]
            n["title"] = TITLES[k]
            n["color"] = "#26342a" if k in (2, 4, 6, 8, 21) else "#232937"
            n["bgcolor"] = "#171b23"
            inp = g[str(k)]["inputs"]
            assert n["type"] == g[str(k)]["class_type"]
            if k in (2, 3):
                n["widgets_values"] = [
                    inp["text"],
                    inp["kind"],
                    inp.get("text_encoder", ""),
                    *j.base_size(),
                    inp.get("text_encoder_device", "cpu"),
                ]
                if edition == "lite":
                    n["widgets_values"].append(False)
                n["size"] = [408, 427 if k == 2 else 302]
            elif k == 4:
                n["widgets_values"] = [*j.base_size(), 1] + ([j.seconds] if edition == "lite" else [])
            elif k == 5 and edition == "lite":
                n["widgets_values"] = [5.0, 7.0, 0.0, False]
            elif k == 6:
                n["widgets_values"] = [j.steps, 7.0]
            elif k == 18:
                n["widgets_values"] = [inp["steps"], inp["shift"]]
            elif k == 8:
                n["widgets_values"] = [j.seed, "fixed"]
            elif k == 10:
                n["widgets_values"] = [inp["vae_name"]]
            elif k == 12:
                n["widgets_values"] = [inp.get("audio_vae", "")]
            elif k == 13:
                n["widgets_values"] = [
                    25.0 if j.preset == "refine" else 12.5,
                    "auto",
                    "sRGB",
                    "auto",
                    "none",
                ]
            elif k == 14:
                n["widgets_values"] = [inp["filename_prefix"], "mp4", "auto"]
                n["size"] = [412, 360]
            elif k == 16:
                n["widgets_values"] = [*j.size(), j.seed, "fixed", 220]
            elif k == 21:
                n["widgets_values"] = [j.image]
                n["size"] = [411, 377]
        ui["extra"]["studio"] = {
            "name": j.name,
            "edition": edition,
            "changes": "Layout, titles, assets, presets, file names and controls updated by Studio. Based on "
            + pack.name
            + "/workflows/"
            + base
            + " (Apache-2.0)",
        }
        for suffix, body in [("api", generated), ("ui", ui), ("studio", {"request": j.model_dump()})]:
            (target / (name + "." + suffix + ".json")).write_text(
                json.dumps(body, ensure_ascii=False, indent=2) + "\n"
            )
    print(edition, "5 presets in 3 formats")


def diagnostic(edition):
    target = ROOT / "examples" / edition
    base = json.loads((target / "01-text-draft.ui.json").read_text())
    n = {x["id"]: x for x in base["nodes"]}
    start = n[4]
    start.update(
        pos=[50, 180],
        order=0,
        title="01 · MAGI 音画潜变量 · 保持默认",
        widgets_values=[480, 272, 1] + ([10.0] if edition == "lite" else []),
    )
    start["outputs"][0]["links"] = [1]
    start["outputs"][1]["links"] = [3]
    signal = {
        "id": 51,
        "type": "StudioAVProbe",
        "pos": [496, 190],
        "size": [295, 118],
        "flags": {},
        "order": 1,
        "mode": 0,
        "inputs": [{"name": "latent", "type": "LATENT", "link": 1}],
        "outputs": [
            {"name": "IMAGE", "type": "IMAGE", "links": [2], "slot_index": 0},
            {"name": "AUDIO", "type": "AUDIO", "links": [4], "slot_index": 1},
        ],
        "properties": {"Node name for S&R": "StudioAVProbe"},
        "widgets_values": [],
        "title": "02 · 色条与静音轨 · 无需模型",
        "color": "#26342a",
        "bgcolor": "#171b23",
    }
    merge = n[13]
    merge.update(id=52, pos=[865, 164], size=[330, 268], order=2, title="03 · 音画封装")
    for inp in merge["inputs"]:
        inp["link"] = {"images": 2, "fps": 3, "audio": 4}[inp["name"]]
    merge["outputs"][0]["links"] = [5]
    save = n[14]
    save.update(
        pos=[1260, 118],
        size=[420, 415],
        order=3,
        title="04 · 运行后应出现两秒色条",
        widgets_values=["PreviewStudio/check", "mp4", "auto"],
    )
    save["inputs"][0]["link"] = 5
    base.update(
        last_node_id=52,
        last_link_id=5,
        nodes=[start, signal, merge, save],
        links=[
            [1, 4, 0, 51, 0, "LATENT"],
            [2, 51, 0, 52, 0, "IMAGE"],
            [3, 4, 1, 52, 1, "FLOAT"],
            [4, 51, 1, 52, 2, "AUDIO"],
            [5, 52, 0, 14, 0, "VIDEO"],
        ],
    )
    base["extra"]["studio"]["name"] = "环境自检 · 色条"
    api = probe_graph("probe", edition)
    api["52"]["inputs"]["fps"] = ["4", 1]
    api["14"]["inputs"]["filename_prefix"] = "PreviewStudio/check"
    for kind, body in [("ui", base), ("api", {"prompt": api})]:
        (target / f"00-environment.{kind}.json").write_text(
            json.dumps(body, ensure_ascii=False, indent=2) + "\n"
        )


if __name__ == "__main__":
    build(sys.argv[1], Path(sys.argv[2]))
    diagnostic(sys.argv[1])
