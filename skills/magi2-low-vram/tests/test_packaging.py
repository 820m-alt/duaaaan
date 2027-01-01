"""Build the public skill twice and exercise it away from the source tree."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[1]
STUDIO = SKILL.parent.parent / "source/magi2-studio"
BUILDER = SKILL / "scripts/build_zip.py"
CHECK = SKILL / "scripts/preflight.py"
MANIFESTS = {"models.json", "models-lite.json", "models-fitq.json",
             "models-int8.json", "adapter.json"}


class StandalonePackage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.models = self.root / "empty models"
        self.archive = self.root / "magi2-low-vram.zip"
        self.env = dict(os.environ, STUDIO_LEGACY_ROOT="", PATH=str(self.root))
        self.build(self.archive)

    def build(self, out):
        subprocess.run([sys.executable, "-B", str(BUILDER), "--out", str(out)],
                       check=True, cwd=self.root, env=self.env, capture_output=True)

    def invoke(self, script, *args, expected=1):
        cmd = [sys.executable, "-I", "-B", str(script), "--models", str(self.models), "--json", *args]
        result = subprocess.run(cmd, cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout[:300])
        self.assertFalse(self.models.exists())
        return json.loads(result.stdout)

    def test_reproducible_closed_file_list(self):
        second = self.root / "second.zip"
        self.build(second)
        self.assertEqual(self.archive.read_bytes(), second.read_bytes())
        expected = {"SKILL.md", "LICENSE", "agents/openai.yaml",
                    "scripts/preflight.py", "tests/test_preflight.py"}
        expected.update("resources/" + name for name in MANIFESTS)
        with ZipFile(self.archive) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.namelist(), ["magi2-low-vram/" + name for name in sorted(expected)])
            for name in MANIFESTS:
                member = "magi2-low-vram/resources/" + name
                self.assertEqual(archive.read(member), (STUDIO / "resources" / name).read_bytes())
            entry = archive.getinfo("magi2-low-vram/scripts/preflight.py")
            self.assertEqual((entry.external_attr >> 16) & 0o777, 0o755)

    def test_no_studio_required_inside_bundle(self):
        install = self.root / "independent copy"
        with ZipFile(self.archive) as archive:
            archive.extractall(install)
        cli = install / "magi2-low-vram/scripts/preflight.py"
        modes = [(name, flag) for name in ("pro", "stream", "lite", "int8", "fitq")
                 for flag in ([], ["--refiner"])]
        modes.append(("int8", ["--text-only"]))
        for edition, flags in modes:
            with self.subTest(edition=edition, flags=flags):
                argv = ["--edition", edition, *flags, "--verify"]
                original = self.invoke(CHECK, *argv)
                bundled = self.invoke(cli, *argv)
                for key in ("count", "bytes", "missing", "pending", "files", "required_free_bytes"):
                    self.assertEqual(bundled[key], original[key])
                if edition == "stream":
                    self.assertEqual(original["adapter"]["path"],
                                     str(STUDIO / "resources/adapter/lora_v2_8nfe.pt"))
                    self.assertTrue(Path(bundled["adapter"]["path"]).is_relative_to(install))
        # A mistyped real installation path must never silently select bundled manifests.
        invalid = self.invoke(cli, "--edition", "stream", "--studio", "absent", expected=2)
        self.assertIn("error", invalid)
        chosen = self.invoke(cli, "--edition", "stream", "--studio", str(STUDIO))
        self.assertEqual(chosen["adapter"]["path"], str(STUDIO / "resources/adapter/lora_v2_8nfe.pt"))


if __name__ == "__main__":
    unittest.main()
