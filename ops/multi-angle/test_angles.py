# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Offline tests. Set ANGLES_STUDIO to a local Studio root with the original 06 templates."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

import angles


def image_bytes(level, animated=False):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    rows = (b"\x00" + bytes([level, 90, 110]) * 32) * 24
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 32, 24, 8, 2, 0, 0, 0))
            + (chunk(b"acTL", struct.pack(">II", 1, 0)) if animated else b"")
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Angles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studio = angles.studio_path(os.getenv("ANGLES_STUDIO"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "exports"
        self.inputs = self.root / "input"
        self.inputs.mkdir()

    def generate(self, *options):
        args = angles.parse(["--out", str(self.out), "--studio", str(self.studio), *map(str, options)])
        return angles.generate(args)

    def check_triplets(self, index):
        self.assertEqual(index, json.loads((self.out / "index.json").read_bytes()))
        self.assertFalse(index["submitted"])
        self.assertEqual(index["base_steps"], 8)
        source = angles.templates(self.studio)
        self.assertEqual(len(list(self.out.glob("*.json"))), 3 * len(index["shots"]) + 1)
        for row in index["shots"]:
            def load(kind):
                return json.loads((self.out / f"{row['stem']}.{kind}.json").read_bytes())

            ui, graph, req = load("ui"), load("api")["prompt"], load("studio")["request"]
            nodes = {str(n["id"]): n for n in ui["nodes"]}
            controls = {key: n["widgets_values"] for key, n in nodes.items()}
            self.assertEqual(ui["links"], source["ui"]["links"])
            self.assertEqual({k: n["type"] for k, n in nodes.items()}, angles.NODES)
            self.assertEqual({k: n["class_type"] for k, n in graph.items()}, angles.NODES)
            self.assertEqual((req["steps"], req["guidance_video"], req["guidance_audio"]), (8, 1, 1))
            self.assertEqual(req["aspect"], "wide")
            self.assertEqual(req["name"], ui["extra"]["studio"]["name"])
            self.assertEqual(req["prompt"], controls["2"][0])
            self.assertEqual(req["prompt"], graph["2"]["inputs"]["text"])
            self.assertEqual(req["seed"], graph["8"]["inputs"]["noise_seed"])
            self.assertEqual(controls["8"], [row["seed"], "fixed"])
            self.assertEqual(req["image"], graph["21"]["inputs"]["image"])
            self.assertEqual(controls["21"], [row["image"]])
            self.assertEqual(req["image"], row["image"])
            self.assertEqual(req["seconds"], row["target_seconds"])
            expected = [row["width"], row["height"]]
            self.assertEqual(controls["2"][3:5], expected)
            self.assertEqual(controls["4"], expected + [1, req["seconds"]])
            for key in ("2", "4"):
                self.assertEqual([graph[key]["inputs"][field] for field in ("width", "height")], expected)
            self.assertEqual(graph["4"]["inputs"]["seconds"], req["seconds"])
            self.assertEqual(graph["14"]["inputs"]["filename_prefix"], "PreviewStudio/" + row["stem"])
            self.assertEqual(controls["14"][0], graph["14"]["inputs"]["filename_prefix"])
            for key in ("1", "5", "9", "10", "11", "12", "13"):
                self.assertEqual(graph[key], source["api"]["prompt"][key])
            frame = (self.out / "input" / req["image"]).read_bytes()
            self.assertEqual(hashlib.sha256(frame).hexdigest(), row["image_sha256"])

    def test_one_image_four_moves(self):
        index = self.generate("--subject", "赤狐")
        self.check_triplets(index)
        self.assertEqual(index["unique_images"], 1)
        self.assertEqual([r["seed"] for r in index["shots"]], [3160, 3161, 3162, 3163])
        self.assertEqual(list((self.out / "input").iterdir()), [self.out / "input/snowline.png"])
        prompts = set()
        for shot in index["shots"]:
            req = json.loads((self.out / (shot["stem"] + ".studio.json")).read_bytes())["request"]
            self.assertEqual((req["seconds"], req["preset"]), (5.0, "standard"))
            self.assertIn("赤狐", req["prompt"])
            prompts.add(req["prompt"])
        self.assertEqual(len(prompts), 4)

    def test_explicit_builtins_and_draft(self):
        index = self.generate("--images", "tea.png", "boat.png", "--seed", 0, "--draft")
        self.check_triplets(index)
        self.assertEqual([s["image"] for s in index["shots"]], ["tea.png", "boat.png"])
        self.assertEqual([s["seed"] for s in index["shots"]], [0, 1])
        for s in index["shots"]:
            self.assertEqual((s["width"], s["height"], s["target_seconds"]), (480, 272, 2))
            req = json.loads((self.out / (s["stem"] + ".studio.json")).read_bytes())["request"]
            self.assertEqual(req["preset"], "draft")

    def test_directory_sorted_hashed_and_read_only(self):
        first, second = image_bytes(40), image_bytes(90)
        (self.inputs / "02-左侧.png").write_bytes(second)
        (self.inputs / "01-正面.png").write_bytes(first)
        (self.inputs / "ignore.txt").write_text("ignored")
        index = self.generate("--images", self.inputs, "--prompts", "正面轻推。", "侧面停稳。", "--seconds", 4.5)
        self.check_triplets(index)
        self.assertEqual(index["unique_images"], 2)
        self.assertEqual(index["shots"][0]["target_seconds"], 4.5)
        for i, data in enumerate((first, second)):
            self.assertEqual(index["shots"][i]["image"], hashlib.sha256(data).hexdigest()[:32] + ".png")
        self.assertEqual((self.inputs / "01-正面.png").read_bytes(), first)
        self.assertEqual(len(list(self.inputs.iterdir())), 3)
        self.assertNotIn(str(self.inputs), (self.out / "index.json").read_text(encoding="utf-8"))

    def test_existing_workspace_filename_and_multiple_prompts(self):
        name = "a" * 32 + ".png"
        (self.inputs / name).write_bytes(image_bytes(81))
        index = self.generate("--input-dir", self.inputs, "--images", name, "--prompts", "轻推。", "向左平移。")
        self.check_triplets(index)
        self.assertEqual([s["image"] for s in index["shots"]], [name, name])
        self.assertEqual(list(self.inputs.iterdir()), [self.inputs / name])

    def test_limits_and_no_overwrite(self):
        for args in (("--seconds", "1.2"), ("--seconds", "nan"), ("--seconds", "11"),
                     ("--seed", "-1"), ("--seed", str(angles.MAX_SEED)), ("--prompts", " "),
                     ("--images", self.inputs), ("--images", "missing.png"),
                     ("--images", "snowline.png", "boat.png", "--prompts", "一个提示"),
                     ("--images", *(["boat.png"] * 5))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.generate(*args)
            self.assertFalse(self.out.exists())
        self.out.mkdir()
        old = self.out / "angle-01.api.json"
        old.write_bytes(b"old")
        with self.assertRaises(ValueError):
            self.generate()
        self.assertEqual(old.read_bytes(), b"old")

    def test_corrupt_animated_or_linked_png(self):
        path = self.inputs / "first.png"
        for data in (b"not a PNG", image_bytes(3)[:-2], image_bytes(20, animated=True)):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                self.generate("--images", path)
            self.assertFalse(self.out.exists())
        path.write_bytes(image_bytes(12))
        link = self.inputs / "link.png"
        link.symlink_to(path)
        with self.assertRaises(ValueError):
            self.generate("--images", link)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
