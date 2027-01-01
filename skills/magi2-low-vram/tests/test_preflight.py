"""Offline tests for the Preview preflight. Run with unittest discovery."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "preflight.py"
spec = importlib.util.spec_from_file_location("magi2_preflight", SCRIPT)
pf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)


def record(path, data, **more):
    return dict(path=path, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                refiner=False, **more)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.model = self.root / "weights"
        self.res = self.root / "resources"
        self.rec = record("clip.bin", b"good")
        self.adapter = record("loras/lora.pt", b"lora", file="lora.pt")
        save(self.res / "models-lite.json", [self.rec])
        save(self.res / "adapter.json", self.adapter)
        self.args = ["--studio", str(self.root), "--models", str(self.model)]
        self.target = self.model / "clip.bin"
        self.marker = self.model / "clip.bin.ok"
        env = patch.dict(os.environ, {"STUDIO_LEGACY_ROOT": ""})
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, *options, edition="lite", expected=1):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(pf.shutil, "which", return_value=None):
            rc = pf.main(self.args + ["--edition", edition, "--json", *options])
        self.assertEqual(rc, expected, out.getvalue())
        return json.loads(out.getvalue())

    def test_no_gpu_no_creation(self):
        r = self.invoke()
        self.assertEqual(r["gpus"], [])
        self.assertEqual(r["required_free_bytes"], 4 + 3 * pf.GIB)
        self.assertEqual(r["missing"], ["clip.bin"])
        self.assertFalse(self.model.exists())

    def test_size_or_invalid_marker_is_not_verification(self):
        self.model.mkdir()
        self.target.write_bytes(b"ok")
        self.assertEqual(self.invoke()["files"][0]["status"], "size_mismatch")
        self.target.write_bytes(b"good")
        self.marker.write_text("{", encoding="utf-8")
        self.assertEqual(self.invoke()["files"][0]["marker"], "stale")
        self.assertEqual(self.invoke("--verify", expected=0)["files"][0]["status"], "verified")
        self.assertEqual(self.marker.read_bytes(), b"{")
        self.marker.unlink()
        self.invoke("--verify", expected=0)
        self.assertFalse(self.marker.exists())

    def test_forged_marker_does_not_replace_digest(self):
        self.model.mkdir()
        self.target.write_bytes(b"fake")
        save(self.marker, [self.rec["sha256"], self.target.stat().st_mtime_ns])
        self.assertEqual(self.invoke(expected=0)["files"][0]["status"], "marked")
        self.assertEqual(self.invoke("--verify")["files"][0]["status"], "digest_mismatch")
        save(self.marker, [self.rec["sha256"], 0])
        self.assertEqual(self.invoke()["files"][0]["marker"], "stale")

    def test_sparse_resume_accounting(self):
        self.model.mkdir()
        part = self.model / "clip.bin.part"
        meta = self.model / "clip.bin.parts"
        # Exercise the same seek-based layout with a small unit, even on non-sparse disks.
        with patch.object(pf, "UNIT", 32):
            unit, size = 32, 79
            save(self.res / "models-lite.json", [dict(self.rec, bytes=size)])
            part.write_bytes(bytes(size))
            self.assertEqual(self.invoke()["resumable_bytes"], 0)
            info = dict(sha=self.rec["sha256"], unit=unit, starts=[0, 64, 64, 65, -32, True, "32", 96])
            save(meta, info)
            result = self.invoke()
            self.assertEqual(result["resumable_bytes"], 47)
            self.assertEqual(result["remaining_download_bytes"], 32)
            self.assertFalse(self.target.exists())
            part.write_bytes(bytes(size - 1))
            self.assertEqual(self.invoke()["resumable_bytes"], 32)
            for bad in [dict(info, sha="other"), dict(info, unit=8), {}, None]:
                save(meta, bad)
                self.assertEqual(self.invoke()["resumable_bytes"], 0)
            save(meta, info)
            self.target.write_bytes(b"broken")
            self.assertEqual(self.invoke()["resumable_bytes"], 0)

    def test_symlinked_partial_is_rejected(self):
        self.model.mkdir()
        dest = self.root / "other"
        dest.write_bytes(b"good")
        try:
            (self.model / "clip.bin.part").symlink_to(dest)
        except OSError:
            self.skipTest("symlinks unavailable")
        save(self.model / "clip.bin.parts", dict(sha=self.rec["sha256"], unit=pf.UNIT, starts=[0]))
        self.assertEqual(self.invoke()["resumable_bytes"], 0)
        self.target.symlink_to(dest)
        self.invoke("--verify", expected=0)
        self.assertFalse(self.marker.exists())

    def test_stream_uses_verified_embedded_adapter_only(self):
        adapter = self.res / "adapter/lora.pt"
        self.assertEqual(self.invoke(edition="stream")["count"], 2)
        adapter.parent.mkdir()
        adapter.write_bytes(b"fake")
        self.assertEqual(self.invoke(edition="stream")["adapter"]["embedded"], "invalid")
        adapter.write_bytes(b"lora")
        result = self.invoke(edition="stream")
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["adapter"]["embedded"], "verified")
        with patch.dict(os.environ, {"STUDIO_LEGACY_ROOT": str(self.model)}):
            self.assertEqual(self.invoke(edition="stream")["count"], 2)

    def test_all_editions_and_tiers(self):
        rows = [dict(self.rec, tier="text"), dict(self.rec, path="image", tier="image"),
                dict(self.rec, path="refiner", tier="refiner", refiner=True)]
        for file in set(pf.MANIFESTS.values()):
            save(self.res / file, rows)
        for edition in pf.MANIFESTS:
            n = 3 if edition == "stream" else 2
            self.assertEqual(self.invoke(edition=edition)["count"], n)
            self.assertEqual(self.invoke("--refiner", edition=edition)["count"], n + 1)
        self.assertEqual(self.invoke("--text-only", edition="int8")["count"], 1)
        self.assertIn("error", self.invoke("--text-only", expected=2))

    def test_bad_manifest(self):
        for rows in ([], [self.rec, self.rec], [dict(self.rec, path="../secret")],
                     [dict(self.rec, bytes=True)], [dict(self.rec, sha256="bad")]):
            save(self.res / "models-lite.json", rows)
            self.assertIn("error", self.invoke(expected=2))

    def test_gpus_are_separate(self):
        data = "0, RTX A, 32768, 32001, 600.1\n1, RTX B, 32768, 30000, 600.1\n"
        with patch.object(pf.shutil, "which", return_value="/bin/nvidia-smi"), \
                patch.object(pf.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, data)):
            devices, message = pf.gpus()
            self.assertFalse(message)
            self.assertEqual([g["free_mib"] for g in devices], [32001, 30000])
            self.assertEqual([g["total_mib"] for g in devices], [32768, 32768])

    def test_nested_cgroup(self):
        proc, cg = self.root / "proc", self.root / "cg"
        (proc / "self").mkdir(parents=True)
        (proc / "self/cgroup").write_text("0::/host/job\n")
        (proc / "meminfo").write_text("MemTotal: 65536 kB\nMemAvailable: 50000 kB\n")
        (cg / "host/job").mkdir(parents=True)
        (cg / "memory.max").write_text("max")
        (cg / "host/memory.max").write_text("38000")
        (cg / "host/memory.current").write_text("37000")
        (cg / "host/job/memory.max").write_text("35000")
        (cg / "host/job/memory.current").write_text("31000")
        info = pf.host_memory(proc, cg)
        self.assertEqual(info["physical_bytes"], 65536 * 1024)
        self.assertEqual(info["effective_limit_bytes"], 35000)
        self.assertEqual(info["cgroup_headroom_bytes"], 1000)


if __name__ == "__main__":
    unittest.main()
