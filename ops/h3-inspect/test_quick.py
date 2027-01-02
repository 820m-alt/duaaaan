# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Offline tests of the 24 GB quick workflow, installation and guarded start."""
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import desk
import launch_h3 as launch


class QuickPage(unittest.TestCase):
    def test_assets_are_pinned(self):
        self.assertEqual(desk.asset('boat.png')[1], 'image/png')
        doc=json.loads(desk.asset('baseline.json')[0])['prompt']
        self.assertEqual(len(doc),41)
        self.assertEqual(doc['114']['inputs']['image'],'h3-boat.png')
        for k,v in {'105:111':5,'105:125':8,'105:126':True,'105:150':False,'105:162':False}.items():
            self.assertEqual(doc[k]['inputs']['value'],v)
        self.assertEqual(doc['105:15']['inputs']['noise_seed'],3021)
        self.assertEqual(doc['115']['inputs']['megapixels'],0.4)
        page=desk.asset("quick.html")[0].decode()
        self.assertIn(doc['105:104']['inputs']['prompt'],page)
        self.assertEqual(doc['105:104']['inputs']['prompt'],doc['105:156']['inputs']['prompt'])
        self.assertIn('id="render" disabled',page)
        refs=set(re.findall(r'\$\("([a-zA-Z0-9]+)"\)',desk.asset("quick.js")[0].decode()))
        ids=re.findall(r'id="([a-zA-Z0-9]+)"',page)
        self.assertEqual(len(ids),len(set(ids)))
        self.assertFalse(refs-set(ids))

    def test_quick_is_opt_in(self):
        req={'action':'status','template':'i2v'}
        with patch.dict(os.environ,{'H3_DESK_QUICK24':'1'}):
            self.assertFalse(desk.dispatch(req)['quick24'])
            self.assertTrue(desk.dispatch(req,registry=set())['quick24'])
        with patch.dict(os.environ,{'H3_DESK_QUICK24':'0'}):
            self.assertFalse(desk.dispatch(req,registry=set())['quick24'])
        with self.assertRaises(ValueError):
            desk.dispatch({'action':'generate'})

    def test_private_workspace_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            comfy=root/'engine'
            comfy.mkdir()
            (comfy/'main.py').touch()
            work=root/'new'
            launch.create(work,comfy)
            launch.verify(work)
            src=work/'custom_nodes'/launch.ADDON/'examples/h3-i2v.api.json'
            src.write_text('{}')
            with self.assertRaises(ValueError):
                launch.verify(work)

    def test_no_implicit_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            env={**os.environ,'H3_PYTHON':os.sys.executable,'H3_MODELS':str(root/'missing'),
                 'H3_HOME':str(root/'new'),'H3_COMFY':str(root/'comfy')}
            env.pop("H3_DESK_BINDINGS",None)
            r=subprocess.run(['bash',str(desk.HERE/'h3'),'start24'],env=env,capture_output=True)
            self.assertNotEqual(r.returncode,0)
            self.assertFalse(list(root.iterdir()))

    def test_opt_in_does_not_change_existing_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            env={**os.environ,'H3_MODELS':tmp,'H3_HOME':tmp,'H3_DESK_BINDINGS':'bindings.json'}
            r=subprocess.run(['bash',str(desk.HERE/'h3'),'start24'],env=env,capture_output=True)
            self.assertEqual(r.returncode,2)
            self.assertFalse(list(Path(tmp).iterdir()))


if __name__=="__main__":
    unittest.main()
