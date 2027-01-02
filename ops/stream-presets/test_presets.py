# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline regression tests. Real Studio request handlers, no server, credentials or GPU."""
import asyncio
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import presets as p
from validate_comfy import payloads


def load(path):
    return json.loads(path.read_bytes())


class Presets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studio = p.studio_path(Path(os.environ["PRESETS_STUDIO"]) if os.getenv("PRESETS_STUDIO") else None)
        cls.modules = p.activate(cls.studio)

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name).resolve()
        self.out = self.base/"bundle"
        self.picture = self.base/"red.png"
        Image.new("RGB",(192,128),"red").save(self.picture)

    def build(self,*args):
        return p.generate(p.parse(["--out", str(self.out), "--studio", str(self.studio), *args]))

    def test_native_and_shortcut_roundtrip(self):
        data=self.build()
        self.assertFalse(data["submitted"])
        expected=5 if (self.studio/"examples/stream/07-rain-five.studio.json").is_file() else 4
        self.assertEqual(len(data["shots"]),expected)
        (self.base/"temp_inputs").mkdir()
        graphs=payloads(self.out,self.studio,self.base/"temp_inputs")
        self.assertEqual(len(graphs),expected)
        for row in data["shots"]:
            stem=row["stem"]
            req=load(self.out/(stem+".studio.json"))["request"]
            api=graphs[stem]
            canvas=load(self.out/(stem+".ui.json"))
            nodes={str(n["id"]):n for n in canvas["nodes"]}
            self.assertEqual(set(nodes),set(api))
            self.assertEqual(len(nodes),12)
            self.assertEqual(nodes["8"]["widgets_values"],[req["seed"],"fixed"])
            self.assertEqual(nodes["4"]["widgets_values"],[row["width"],row["height"],1,req["seconds"]])
            self.assertEqual(nodes["2"]["widgets_values"][0],api["2"]["inputs"]["text"])
            self.assertEqual(nodes["21"]["widgets_values"][0],req["image"])
            self.assertEqual(nodes["14"]["widgets_values"][0],api["14"]["inputs"]["filename_prefix"])
            self.assertEqual((req["steps"],req["guidance_video"],req["guidance_audio"]),(8,1,1))
            self.assertEqual(api["5"]["class_type"],"StudioPreviewEight")
            self.assertEqual(api["13"]["inputs"]["fps"],["4",1])
            self.assertFalse(any("h3" in n["type"].lower() for n in nodes.values()))
            rebuilt={}
            for lid,source,port,target,slot,_ in canvas["links"]:
                point=nodes[str(target)]["inputs"][slot]
                self.assertIn(lid,nodes[str(source)]["outputs"][port]["links"])
                self.assertEqual(lid,point["link"])
                rebuilt[str(target),point["name"]]=[str(source),port]
            self.assertEqual(rebuilt,{(key,name):v for key,n in api.items()
                                      for name,v in n["inputs"].items() if isinstance(v,list)})
            if stem.startswith(("wide-","rain-")):
                which="06-snow-five" if stem.startswith("wide-") else "07-rain-five"
                self.assertEqual(req,load(self.studio/"examples/stream"/(which+".studio.json"))["request"])

    def test_studio_handlers(self):
        # Import the real FastAPI handlers only inside a dedicated local test workspace.
        import subprocess
        self.build("--first-frame",str(self.picture),"--story","--prompt","小船靠岸。船身晃动。船停下。")
        env=dict(os.environ, MAGI_HOME=str(self.base/"private"), MAGI_EDITION="stream",
                 STUDIO_PORTAL="1", MAGI_READONLY="1", WEIGHTS_DIR=str(self.base/"models"),
                 HF_HUB_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
        script="""
import asyncio, json, shutil, sys
from pathlib import Path
from backend import app
for directory in map(Path, sys.argv[1:]):
    for img in (directory/'input').glob('*.png'):
        if not (app.INPUT/img.name).exists():
            shutil.copyfile(img,app.INPUT/img.name)
    for file in directory.glob('*.studio.json'):
        base=str(file).removesuffix('.studio.json')
        sub=app.Submission.model_validate_json(file.read_bytes())
        if app.validate_recipe(sub)!=json.loads(file.read_bytes()):raise ValueError('recipe')
        api=app.preview_graph(sub)['prompt']
        ref=json.loads(Path(base+'.api.json').read_bytes())['prompt']
        api['14']['inputs']['filename_prefix']=ref['14']['inputs']['filename_prefix']
        if api!=ref:raise ValueError('api')
        canvas=asyncio.run(app.to_editor(sub))['workflow']
        output=json.loads(Path(base+'.ui.json').read_bytes())
        canvas['id']=output['id']
        next(n for n in canvas['nodes'] if n['id']==14)['widgets_values'][0]=ref['14']['inputs']['filename_prefix']
        if canvas!=output:raise ValueError('ui')
"""
        extra=self.base/"more"
        p.generate(p.parse(["--out",str(extra),"--studio",str(self.studio)]))
        subprocess.run([sys.executable,"-B","-c",script,str(self.out),str(extra)],check=True,
                       cwd=self.studio,env=env,timeout=50)

    def test_independent_seeds(self):
        data=self.build("--preset","story","--variants","4","--seed","42","--shot","2")
        self.assertEqual([row["seed"] for row in data["shots"]],[46,47,48,49])
        text=load(self.out/"story-s02-v1.api.json")["prompt"]["2"]["inputs"]["text"]
        beats=json.loads(text)["dynamic_layer"]["timeline_segments"]
        self.assertEqual([b["segment_basic_info"]["timestamp_range"] for b in beats],
                         ["0.00s–1.50s","1.50s–3.50s","3.50s–5.00s"])

    def test_custom_frame_and_no_overwrite(self):
        folder=self.base/"input"
        folder.mkdir()
        Image.new("RGB",(128,192),"red").save(self.picture)
        shot=self.build("--first-frame",str(self.picture),"--prompt","纸舟轻轻摇晃。","--input-dir",str(folder))["shots"][0]
        self.assertEqual(shot["height"],896)
        self.assertRegex(shot["image"],"^[a-f0-9]{32}[.]png$")
        self.assertEqual((folder/shot["image"]).read_bytes(),(self.out/"input"/shot["image"]).read_bytes())
        with self.assertRaises(ValueError):
            self.build()
        (folder/shot["image"]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            p.publish_input(folder,shot["image"],b"unrelated")
        self.assertEqual((folder/shot["image"]).read_bytes(),b"changed")

    def test_damaged_workflow(self):
        self.build("--preset","wide")
        target=self.out/"wide-s01-v1.api.json"
        graph=load(target)
        graph["prompt"]["8"]["inputs"]["noise_seed"]=999
        target.write_text(json.dumps(graph))
        with self.assertRaises(ValueError):
            payloads(self.out,self.studio,self.base)

    def test_limits_and_sources(self):
        with self.assertRaises(ValueError):
            self.build("--preset","wide","--seconds","17")
        with self.assertRaises(ValueError):
            self.build("--preset","wide","--variants","2","--seed","9007199254740991")
        with self.assertRaises(ValueError):
            self.build("--first-frame","https://example.invalid/image.png","--prompt","示例")
        self.assertFalse(self.out.exists())
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (("--tail","a.mp4"),("--preset","next"),("--preset","kit","--story"),
                         ("--variants","5"),("--shot","0")):
                with self.assertRaises(SystemExit):
                    self.build(*args)

    def test_real_tail(self):
        src=self.studio.parent.parent/"evidence/rtxpro6000-stream/fox-silent.mp4"
        if not (src.is_file() and shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("Requires the local fox sample and FFmpeg")
        result=self.build("--tail",str(src),"--shot","2","--prompt","狐狸沿雪地向右走。")
        self.assertEqual(result["tail"],{"source_frames":61,"rgb_identical":True})
        row=result["shots"][0]
        self.assertEqual((row["seed"],row["width"],row["height"]),(46,896,512))
        with Image.open(self.out/"input"/row["image"]) as im:
            self.assertEqual(im.size,(896,512))


if __name__=="__main__":
    unittest.main()
