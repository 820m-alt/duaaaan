# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Read-only tests of the pinned Comfy-Org canvases. No GPU, HTTP or queued tasks."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import builder


HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("H3_TEST_ROOT", HERE / "templates")).resolve()
if (ROOT / "templates").is_dir():
    ROOT /= "templates"
OPTIONS = {
    "image": "镜头 01.png", "prompt": "清晨，薄雾散开。\n镜头缓慢右移。",
    "duration": 7.5, "seed": 0, "turbo": True, "context_windows": True,
    "context_length": 107, "context_overlap": 56, "aspect": "9:16", "megapixels": 0.75,
}


def source(template):
    return ROOT / f"video_minimax_h3_{template}.json"


def original(template):
    return json.loads(source(template).read_bytes())


def nodes(graph):
    return {item["id"]: item for item in graph["nodes"]}


def check_graph(test, graph):
    """Verify forward and reverse endpoints, including subgraph input/output boundaries."""
    by_id = nodes(graph)
    test.assertEqual(len(graph["nodes"]), len(by_id))
    links = set()
    routes = set()
    for edge in graph["links"]:
        if isinstance(edge, dict):
            lid, src, op, dest, ip = (edge[k] for k in ("id", "origin_id", "origin_slot",
                                                       "target_id", "target_slot"))
        else:
            lid, src, op, dest, ip, _ = edge
        test.assertNotIn(lid, links)
        links.add(lid)
        if src in by_id:
            output = by_id[src]["outputs"][op]
            test.assertIn(lid, output["links"])
        else:
            test.assertEqual(graph["inputNode"]["id"], src)
            output = graph["inputs"][op]
            test.assertIn(lid, output["linkIds"])
        if dest in by_id:
            target = by_id[dest]["inputs"][ip]
            test.assertEqual(target["link"], lid)
        else:
            test.assertEqual(graph["outputNode"]["id"], dest)
            target = graph["outputs"][ip]
            test.assertIn(lid, target["linkIds"])
        routes.add((src, output["name"], dest, target["name"]))
    for node in by_id.values():
        test.assertFalse(node.get("properties", {}).get("proxyWidgets"))
        test.assertEqual(list(node.get("widgets_values_named", {}).values()), node.get("widgets_values", []))
        for port in node.get("inputs", []):
            if port.get("link") is not None:
                test.assertIn(port["link"], links)
        for port in node.get("outputs", []):
            test.assertTrue(set(port.get("links") or []) <= links)
    return routes


class Builder(unittest.TestCase):
    def test_identity_and_isolation(self):
        for template, expected in builder.DIGESTS.items():
            with self.subTest(template=template):
                g = builder.build(template, {}, ROOT)
                self.assertEqual(g, original(template))
                g["nodes"].clear()
                self.assertEqual(builder.build(template, {}, ROOT.parent), original(template))
                with patch.object(builder, "HERE", ROOT.parent):
                    self.assertEqual(builder.build(template, {}), original(template))
                self.assertEqual(hashlib.sha256(source(template).read_bytes()).hexdigest(), expected)

    def test_i2v_promoted_widgets(self):
        g = builder.build("i2v", OPTIONS, ROOT)
        top = nodes(g)
        self.assertEqual(top[114]["widgets_values"], [OPTIONS["image"], "image"])
        self.assertEqual(top[115]["widgets_values"], ["9:16 (Portrait Widescreen)", 0.75, 32])
        sub = g["definitions"]["subgraphs"][0]
        self.assertEqual(top[105]["type"], sub["id"])
        values = top[105]["widgets_values"]
        self.assertEqual([values[i] for i in (0, 3, 4, 9, 12, 16, 17, 18)],
                         [OPTIONS["prompt"], 7.5, 0, True, 8, True, 107, 56])
        self.assertEqual(values[1:3], [1344, 768])  # Linked defaults are unchanged.
        self.assertFalse(values[13])  # No inadvertent upscale switch.
        i = nodes(sub)
        self.assertEqual(i[15]["widgets_values"], [1, "fixed"])
        self.assertEqual(i[111]["widgets_values"], [2])  # Hidden, driven by value_1.
        self.assertEqual(i[125]["widgets_values"][0], 6)  # Effective turbo_steps comes from 105.
        edges = check_graph(self, g)
        self.assertTrue({(114, "IMAGE", 105, "first_frame"), (115, "width", 105, "width"),
                         (115, "height", 105, "height"), (105, "VIDEO", 92, "video")} <= edges)
        self.assertIsNone(top[105]["inputs"][1]["link"])  # No invented last-frame link.
        inside = check_graph(self, sub)
        self.assertTrue({
            (-10, "prompt", 104, "prompt"), (-10, "prompt", 156, "prompt"),
            (-10, "value_1", 111, "value"), (111, "FLOAT", 107, "values.a"),
            (107, "INT", 104, "length"), (-10, "noise_seed", 15, "noise_seed"),
            (-10, "value", 126, "value"), (126, "BOOLEAN", 122, "switch"),
            (126, "BOOLEAN", 123, "switch"), (-10, "value_2", 125, "value"),
            (125, "INT", 123, "on_true"), (124, "INT", 123, "on_false"),
            (123, "output", 9, "steps"), (-10, "value_3", 150, "value"),
            (150, "BOOLEAN", 152, "switch"), (-10, "context_length", 151, "context_length"),
            (-10, "context_overlap", 151, "context_overlap"),
        } <= inside)
        self.assertEqual(len(inside), 86)

    def test_r2v_uses_connected_sources(self):
        opts = dict(OPTIONS, image2="道具.webp")
        g = builder.build("r2v", opts, ROOT)
        n = nodes(g)
        for node, expected in {137: opts["image"], 139: opts["image2"], 138: opts["prompt"],
                               132: 7.5, 146: True, 150: True, 143: 20, 144: 4, 162: False}.items():
            self.assertEqual(n[node]["widgets_values"][0], expected)
        self.assertEqual(n[115]["widgets_values"], ["9:16 (Portrait Widescreen)", 0.75, 32])
        self.assertEqual(n[129]["widgets_values"], [0, "fixed"])
        self.assertEqual(n[151]["widgets_values"][:2], [107, 56])
        self.assertEqual(n[136], nodes(original("r2v"))[136])
        edges = check_graph(self, g)
        self.assertEqual(len(edges), 56)
        self.assertTrue({
            (137, "IMAGE", 136, "ref_images.ref_image_0"), (139, "IMAGE", 136, "ref_images.ref_image_1"),
            (138, "STRING", 136, "prompt"), (115, "width", 136, "width"), (115, "height", 136, "height"),
            (132, "FLOAT", 131, "values.a"), (131, "INT", 136, "length"), (129, "NOISE", 125, "noise"),
            (146, "BOOLEAN", 141, "switch"), (146, "BOOLEAN", 142, "switch"),
            (144, "INT", 142, "on_true"), (143, "INT", 142, "on_false"),
            (142, "output", 124, "steps"), (150, "BOOLEAN", 152, "switch"),
            (130, "VIDEO", 92, "video"),
        } <= edges)

    def test_only_requested_widgets_change(self):
        for template in ("i2v", "r2v"):
            for key, value in OPTIONS.items():
                with self.subTest(template=template, field=key):
                    g = builder.build(template, {key: value}, ROOT)
                    ref = original(template)
                    before = [ref] + ref.get("definitions", {}).get("subgraphs", [])
                    after = [g] + g.get("definitions", {}).get("subgraphs", [])
                    changed = []
                    for old, new in zip(before, after):
                        check_graph(self, new)
                        for item in new["nodes"]:
                            orig = nodes(old)[item["id"]]
                            for name, updated in item.get("widgets_values_named", {}).items():
                                if orig["widgets_values_named"][name] != updated:
                                    changed.append((item["id"], name))
                            for field in ("widgets_values", "widgets_values_named"):
                                if field in orig:
                                    item[field] = orig[field]
                    self.assertEqual(g, ref)
                    self.assertEqual(len(changed), 2 if key == "seed" else 1)

    def test_rejects_incompatible_settings(self):
        for options in (None, [], {"bad": 1}, {"seed": True}, {"seed": -1}, {"seed": 2**53},
                        {"duration": 3.5}, {"duration": float("nan")}, {"duration": 16}, {"turbo": 1},
                        {"context_windows": "yes"}, {"context_length": 64}, {"context_overlap": 124},
                        {"context_length": 22}, {"context_overlap": 0}, {"megapixels": 0},
                        {"aspect": "bogus"}, {"image2": "unconnected.png"}, {"image": "../private.png"},
                        {"image": "https://example.invalid/a.png"}, {"image": "x.png [output]"},
                        {"image": "a.exe"}, {"prompt": "  "}, {"prompt": "bad\x00text"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                builder.build("i2v", options, ROOT)
        with self.assertRaises(ValueError):
            builder.build("../i2v", {}, ROOT)

    def test_modified_template_rejected(self):
        with tempfile.TemporaryDirectory(dir=HERE) as directory:
            path = Path(directory) / source("i2v").name
            graph = original("i2v")
            nodes(graph)[105]["properties"]["proxyWidgets"] = [["111", "value"]]
            path.write_text(json.dumps(graph), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "模板版本"):
                builder.build("i2v", {"duration": 6}, directory)


if __name__ == "__main__":
    unittest.main()
