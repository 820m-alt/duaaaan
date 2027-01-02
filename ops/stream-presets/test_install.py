# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline installer tests. No service, model files, or GPU."""
from __future__ import annotations

import contextlib
from hashlib import sha256
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install


class Installer(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name).resolve()
        self.home, self.pack = self.base/"home", self.base/"pack"
        self.home.mkdir()
        digests = {}
        for name in install.FILES:
            file = self.pack/name
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_bytes(name.encode())
            digests[name] = sha256(name.encode()).hexdigest()
        active = patch.dict(install.FILES, digests)
        active.start()
        self.addCleanup(active.stop)

    def test_explicit_existing_home(self):
        for args in ([],["--pack",str(self.pack)],["--home",str(self.home)],
                     ["--home","","--pack",str(self.pack)]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                install.main(args)
        with self.assertRaises(ValueError):
            install.install(self.base/"absent",self.pack)
        self.assertFalse((self.base/"absent").exists())

    def test_dry_run(self):
        self.assertEqual(len(install.install(self.home,self.pack,True)),10)
        self.assertFalse(list(self.home.iterdir()))

    def test_identity_and_no_other_data(self):
        (self.pack/"demo/extra.ui.json").write_bytes(b"unknown")
        (self.pack/"demo/private.api.json").write_bytes(b"private")
        (self.pack/"demo/input/extra.png").write_bytes(b"unknown")
        image=self.home/"input/boat.png"
        image.parent.mkdir()
        image.write_bytes((self.pack/"demo/input/boat.png").read_bytes())
        old=image.stat().st_mtime_ns
        self.assertEqual(len(install.install(self.home,self.pack)),9)
        self.assertEqual(old,image.stat().st_mtime_ns)
        self.assertEqual(len(list((self.home/install.CANVASES).glob("*.ui.json"))),6)
        self.assertEqual(len(list((self.home/"input").glob("*.png"))),4)
        stamps={p:p.stat().st_mtime_ns for p in self.home.rglob("*") if p.is_file()}
        self.assertEqual(len(stamps),10)
        self.assertEqual(install.install(self.home,self.pack),[])
        self.assertEqual(stamps,{p:p.stat().st_mtime_ns for p in stamps})

    def test_collision_checked_before_copy(self):
        conflict=self.home/install.CANVASES/"next-s02-v1.ui.json"
        conflict.parent.mkdir(parents=True)
        conflict.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            install.install(self.home,self.pack)
        self.assertFalse((self.home/"input").exists())
        self.assertEqual(conflict.read_bytes(),b"keep")

    def test_damaged_pack(self):
        (self.pack/"demo/wide-s01-v1.ui.json").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            install.install(self.home,self.pack)
        self.assertFalse(list(self.home.iterdir()))

    def test_links_and_overlapping_paths(self):
        for dest in (self.pack,self.pack/"demo",Path("/")):
            with self.assertRaises(ValueError):
                install.install(dest,self.pack)
        (self.home/"comfy").symlink_to(self.base,target_is_directory=True)
        with self.assertRaises(ValueError):
            install.install(self.home,self.pack)
        self.assertFalse((self.base/"default").exists())
        (self.home/"comfy").unlink()
        (self.home/"input").mkdir()
        (self.home/"input/tea.png").symlink_to(self.base/"not-there")
        with self.assertRaises(ValueError):
            install.install(self.home,self.pack)
        self.assertFalse((self.base/"not-there").exists())

    def test_source_link(self):
        image=self.pack/"demo/input/boat.png"
        (self.base/"real.png").write_bytes(image.read_bytes())
        image.unlink()
        image.symlink_to(self.base/"real.png")
        with self.assertRaises(ValueError):
            install.install(self.home,self.pack)

    def test_race_rolls_back_new_files(self):
        # A file created by another writer between the plan and copy must survive.
        original=Path.open
        def conflict(path,mode,*args,**kw):
            if mode=="xb" and path.name=="tea.png":
                path.write_bytes(b"someone else")
            return original(path,mode,*args,**kw)
        with patch.object(Path,"open",conflict), self.assertRaises(FileExistsError):
            install.install(self.home,self.pack)
        self.assertEqual((self.home/"input/tea.png").read_bytes(),b"someone else")
        self.assertFalse((self.home/"input/boat.png").exists())


if __name__ == "__main__":
    unittest.main()
