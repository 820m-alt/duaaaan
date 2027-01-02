# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Local contract tests for H3 benchmark profiles, timing and SaveVideo paths."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import benchmark_h3 as b


EXAMPLES = Path(__file__).resolve().parent / "examples"


class ProfileTests(unittest.TestCase):
    def test_real_graphs_and_exact_overrides(self):
        for template, encoder, seed, count in (
            ("i2v", "105:13", "105:15", 41),
            ("r2v", "128", "129", 39),
        ):
            path = EXAMPLES / f"h3-{template}.api.json"
            before = path.read_bytes()
            original = json.loads(before)
            prompt = original["prompt"]
            self.assertEqual(len(prompt), count)
            self.assertEqual(prompt["92"]["class_type"], "SaveVideo")
            self.assertEqual(prompt[encoder]["class_type"], "CLIPLoader")
            self.assertEqual(prompt[encoder]["inputs"]["device"], "default")
            self.assertEqual(prompt["115"]["class_type"], "ResolutionSelector")
            self.assertEqual(prompt["115"]["inputs"]["megapixels"], 0.4)
            self.assertEqual(prompt[seed]["class_type"], "RandomNoise")
            self.assertEqual(b.profile(template), original)
            for cpu in (False, True):
                for mp in (0.2, 0.4):
                    with self.subTest(template=template, cpu=cpu, megapixels=mp):
                        expected = json.loads(before)
                        if cpu:
                            expected["prompt"][encoder]["inputs"]["device"] = "cpu"
                        expected["prompt"]["115"]["inputs"]["megapixels"] = mp
                        actual = b.profile(template, encoder_cpu=cpu, megapixels=mp)
                        # Includes the separate I2V ImageScaleToTotalPixels and every link.
                        self.assertEqual(actual, expected)
            self.assertEqual(b.profile(template), original)
            self.assertEqual(path.read_bytes(), before)

    def test_reject_invalid_parameters(self):
        for template in ("", "t2v", "../i2v", "h3-i2v.api.json"):
            with self.subTest(template=template), self.assertRaises(ValueError):
                b.profile(template)
        for cpu in (1, "false", None):
            with self.subTest(cpu=cpu), self.assertRaises(ValueError):
                b.profile("r2v", encoder_cpu=cpu)
        for mp in (0, -0.2, 0.3, 0.5, "0.4", True, None, float("nan"), float("inf")):
            with self.subTest(megapixels=mp), self.assertRaises(ValueError):
                b.profile("i2v", megapixels=mp)


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.start = ["execution_start", {"timestamp": 1000}]
        self.cached = ["execution_cached", {"nodes": ["a"]}]
        self.done = ["execution_success", {"timestamp": 3100}]

    def test_time_and_cached_nodes(self):
        self.assertEqual(
            b.summarize([self.start, self.cached, self.done]),
            {"engine_s": 2.1, "cached_nodes": ["a"]},
        )
        self.assertEqual(
            b.summarize([self.start, ["execution_cached", {"nodes": []}], self.done]),
            {"engine_s": 2.1, "cached_nodes": []},
        )

    def test_missing_or_out_of_order(self):
        cases = (
            [],
            [self.cached, self.done],
            [self.start, self.done],
            [self.start, self.cached],
            [self.done, self.cached, self.start],
            [self.start, self.cached, ["execution_success", {"timestamp": 900}]],
            [["execution_start", {}], self.cached, self.done],
            [self.start, self.cached, ["execution_success", {}]],
        )
        for events in cases:
            with self.subTest(events=events), self.assertRaises(ValueError):
                b.summarize(events)

    def test_error_and_interruption_override_success(self):
        for event in ("execution_error", "execution_interrupted"):
            with self.subTest(event=event), self.assertRaises(ValueError):
                b.summarize([self.start, self.cached, [event, {"timestamp": 1800}], self.done])


class LocateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.base = self.root / "output"
        self.video = self.base / "video"
        self.video.mkdir(parents=True)
        self.clip = self.video / "MiniMax_H3_00001_.mp4"
        self.clip.write_bytes(b"fixture for path validation only")
        self.entry = {"type": "output", "filename": self.clip.name, "subfolder": "video"}

    def outputs(self, **changes):
        return {"92": {"images": [{**self.entry, **changes}]}}

    def test_single_save_video_in_either_container(self):
        for key in ("images", "gifs"):
            with self.subTest(key=key):
                path = b.locate(self.base, {"92": {key: [self.entry]}})
                self.assertEqual(path, self.clip)

    def test_wrong_node_count_kind_or_extension(self):
        other = self.video / "other.mp4"
        other.write_bytes(b"second output")
        second = dict(self.entry, filename=other.name)
        self.clip.with_suffix(".png").write_bytes(b"not mp4")
        (self.video / "folder.mp4").mkdir()
        for outputs in (
            {},
            {"91": {"images": [self.entry]}},
            {"92": {"images": []}},
            {"92": {"images": [self.entry, second]}},
            {"92": {"images": [self.entry], "gifs": [second]}},
            self.outputs(type="input"),
            self.outputs(type="temp"),
            self.outputs(filename="missing.mp4"),
            self.outputs(filename="folder.mp4"),
            self.outputs(filename=self.clip.with_suffix(".png").name),
        ):
            with self.subTest(outputs=outputs), self.assertRaises(ValueError):
                b.locate(self.base, outputs)

    def test_traversal_and_absolute_names_even_if_the_target_exists(self):
        outside = self.root / self.clip.name
        outside.write_bytes(b"outside workspace")
        for kwargs in (
            {"filename": str(self.clip)},
            {"subfolder": str(self.video)},
            {"filename": str(outside)},
            {"subfolder": ".."},
            {"subfolder": "video/../.."},
            {"filename": "../../" + self.clip.name},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                b.locate(self.base, self.outputs(**kwargs))

    def test_symlink_file_and_parent(self):
        outside = self.root / self.clip.name
        outside.write_bytes(b"outside workspace")
        try:
            (self.video / "local-link.mp4").symlink_to(self.clip)
            (self.video / "outside-link.mp4").symlink_to(outside)
            (self.base / "local-dir").symlink_to(self.video, target_is_directory=True)
            (self.base / "outside-dir").symlink_to(self.root, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"Cannot create symlink fixtures: {exc}")
        for kwargs in (
            {"filename": "local-link.mp4"},
            {"filename": "outside-link.mp4"},
            {"subfolder": "local-dir"},
            {"subfolder": "outside-dir"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                b.locate(self.base, self.outputs(**kwargs))


if __name__ == "__main__":
    unittest.main()
