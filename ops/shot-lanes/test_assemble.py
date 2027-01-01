# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Run with python3 -B -m unittest discover -s ops/shot-lanes -p test_assemble.py."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import assemble


class Guards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_local_only_no_control_characters(self):
        for value in ("https://host/movie.mp4", "file:/tmp/input.mp4", "concat:one.mp4|two.mp4",
                      "//server/share/name.mp4", r"\\server\share\a.mp4", "a.mp4\nfile b.mp4",
                      "bad\rname.mp4", "bad\0.mp4", "audio.m4a"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                assemble.local_path(value, ".mp4", new=True)
        with self.assertRaises(ValueError):
            assemble.assemble([], self.root / "out.mp4")

    def test_no_overwrite_or_symlink(self):
        src = self.root / "source.mp4"
        src.write_bytes(b"original")
        tail = self.root / "tail.png"
        tail.write_bytes(b"keep")
        for out, png in ((src, None), (self.root / "joined.mp4", tail)):
            with self.assertRaises(ValueError):
                assemble.assemble([src, src], out, png)
        self.assertEqual(src.read_bytes(), b"original")
        self.assertEqual(tail.read_bytes(), b"keep")
        alias = self.root / "link.mp4"
        alias.symlink_to(src)
        with self.assertRaises(ValueError):
            assemble.local_path(alias, ".mp4")
        dangling = self.root / "broken.mp4"
        dangling.symlink_to(self.root / "missing")
        with self.assertRaises(ValueError):
            assemble.local_path(dangling, ".mp4", new=True)

    def test_publish_rolls_back_only_its_own_output(self):
        one, two, new, existing = [self.root / n for n in ("a", "b", "tail.png", "joined.mp4")]
        one.write_bytes(b"new tail")
        two.write_bytes(b"new movie")
        existing.write_bytes(b"concurrent writer")
        with self.assertRaises(FileExistsError):
            assemble.publish([(one, new), (two, existing)])
        self.assertFalse(new.exists())
        self.assertEqual(existing.read_bytes(), b"concurrent writer")

    def test_nonuniform_pts_or_dts_rejected(self):
        info = dict(codec_type="video", codec_name="h264", codec_tag_string="avc1", extradata_hash="x",
                    time_base="1/12800", avg_frame_rate="25/2", r_frame_rate="25/2",
                    start_pts=0, duration_ts=2048, nb_frames="2")
        first = dict(flags="K", pts=0, dts=0, duration=1024, data_hash="first")
        for field in ("pts", "dts", "duration"):
            second = dict(flags="", pts=1024, dts=1024, duration=1024, data_hash="second")
            second[field] += 1
            with patch.object(assemble, "probe", side_effect=[
                {"streams": [info]}, {"packets": [first, second]},
            ]), self.assertRaisesRegex(ValueError, "幀距"):
                assemble.inspect(self.root / "uneven.mp4")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class Movies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        encoders = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True)
        if "libx264 " not in encoders:
            raise unittest.SkipTest("libx264 required to create the small test fixtures")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.a = cls.root / "鏡頭 'A'  [1] ; $.mp4"
        cls.b = cls.root / "第二鏡.mp4"
        cls.create(cls.a, "red", audio=True)
        cls.create(cls.b, "blue")

    @staticmethod
    def create(path, color, audio=False, size="64x48", rate="25/2", scale="12800", codec="libx264"):
        args = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
                f"color=c={color}:s={size}:r={rate}:d=0.4"]
        if audio:
            # Four times longer than the video. Direct concat of these containers would leave a gap.
            args += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=1.6", "-c:a", "aac"]
        subprocess.run([*args, "-c:v", codec, "-pix_fmt", "yuv420p", "-video_track_timescale",
                        scale, "-metadata", "comment=private test note", str(path)], check=True)

    def test_copy_ignores_audio_length_and_preserves_order_and_tail(self):
        dest, png = self.root / "剪輯.mp4", self.root / "參考.png"
        originals = [p.read_bytes() for p in (self.a, self.b)]
        result = subprocess.run([sys.executable, "-B", str(Path(assemble.__file__).resolve()),
                                 str(self.a), str(self.b), "-o", str(dest), "--last-frame", str(png)],
                                check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["source_frames"], [5, 5])
        self.assertEqual((data["frames"], data["seconds"], data["frame_ticks"]), (10, 0.8, 1024))
        self.assertEqual(data["audio_tracks"], 0)
        self.assertNotIn(b"private test note", dest.read_bytes())
        self.assertEqual(originals, [p.read_bytes() for p in (self.a, self.b)])
        self.assertEqual(assemble.decoded(dest, 10), assemble.decoded(self.a, 5) + assemble.decoded(self.b, 5))
        self.assertEqual(assemble.inspect(dest, silent=True).packets,
                         assemble.inspect(self.a).packets + assemble.inspect(self.b).packets)
        rgb = ("-map", "0:v:0", "-an", "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1")
        last = assemble.run(*assemble.FFMPEG, "-i", str(self.b), "-vf", r"select=eq(n\,4)", *rgb)
        self.assertEqual(len(last), 64 * 48 * 3)
        self.assertEqual(last, assemble.run(*assemble.FFMPEG, "-i", str(png), *rgb))

    def test_extract_tail_without_assembly(self):
        path = self.root / "single.png"
        result = assemble.tail_only(self.a, path)
        self.assertTrue(result["rgb_identical"])
        self.assertEqual(result["source_frames"], 5)
        self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            assemble.tail_only(self.a, path)

    def test_incompatible_inputs_rejected(self):
        for key, value in (("size", "80x48"), ("rate", "25"), ("scale", "25600"), ("codec", "mpeg4")):
            path = self.root / (key + ".mp4")
            self.create(path, "green", **{key: value})
            dest = self.root / ("fail-" + key + ".mp4")
            with self.subTest(case=key), self.assertRaises(ValueError):
                assemble.assemble([self.a, path], dest)
            self.assertFalse(dest.exists())

    def test_failed_decoded_verification_cleans_staging_files(self):
        out = self.root / "bad.mp4"
        png = self.root / "bad.png"
        original = assemble.decoded

        def mismatch(path, count):
            hashes = original(path, count)
            if path.name == "joined.mp4":
                hashes[0] = b"mismatch"
            return hashes

        with patch.object(assemble, "decoded", mismatch), self.assertRaisesRegex(ValueError, "逐幀"):
            assemble.assemble([self.a, self.b], out, png)
        self.assertFalse(out.exists())
        self.assertFalse(png.exists())
        self.assertEqual(list(self.root.glob(".assemble-*")), [])


if __name__ == "__main__":
    unittest.main()
