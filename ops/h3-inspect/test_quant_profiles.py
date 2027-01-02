# SPDX-License-Identifier: MIT
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import desk
import quant_profiles as q
import fetch_h3 as f


class Profiles(unittest.TestCase):
    def test_twenty_choices_and_two_tasks(self):
        for t in ("i2v","r2v"):
            for b in q.BACKBONES:
                for e in q.ENCODERS:
                    plan=q.plan(t,b,e)
                    self.assertEqual(len(plan['files']),6)
                    self.assertEqual(plan['reference_pair'],(b,e)==('int8','nvfp4'))
                    self.assertEqual(len({x['path'] for x in plan['files']}),6)
                    with tempfile.TemporaryDirectory() as d:
                        args={"template":t,"backbone":b,"encoder":e}
                        stat=desk.dispatch({"action":"status",**args},Path(d))
                        self.assertEqual(stat["disk_bytes"],sum(x["bytes"]for x in plan['files']))
                        self.assertEqual({x["path"] for x in stat["models"]["items"]},
                                         {x["path"] for x in plan["files"]})
                    graph=desk.dispatch({"action":"build",**args})["workflow"]
                    paths=[r['path'] for r in plan['files']]
                    for group in ["diffusion_models","text_encoders"]:
                        name=next(k.split("/",1)[1]for k in paths if k.startswith(group+"/"))
                        cls="UNETLoader" if group=="diffusion_models" else "CLIPLoader"
                        nodes=graph["definitions"]["subgraphs"][0]["nodes"] if t=="i2v" else graph["nodes"]
                        n=next(node for node in nodes if node["type"]==cls)
                        self.assertEqual(n["widgets_values"][0],name)
                        self.assertEqual(n["properties"]["models"][0]["name"],name)
                        if t=="i2v":
                            outer=next(node for node in graph["nodes"] if node["id"]==105)
                            self.assertIn(name,outer["widgets_values"])
                    base=json.loads((q.HERE/"examples"/f"h3-{t}.api.json").read_bytes())
                    _,m=q.choose(t,b,e)
                    output=q.remap(base,m)
                    self.assertEqual(len(base["prompt"]),len(output["prompt"]))
                    for old,new in m.items():
                        self.assertIn(new.split("/",1)[1],json.dumps(output))
                    for row in plan['files']:
                        self.assertTrue(all(u.startswith("https://")for u in f.candidates(row,"mirrors")))

    def test_expected_disk(self):
        for k,expected in [(("int8","nvfp4"),42720628151),(("int8","int8"),54174827752),
                           (("int4","nvfp4"),33087785311),(("int4","int4"),32353149384)]:
            self.assertEqual(q.plan("i2v",*k)["total_bytes"],expected)

    def test_bad_choice(self):
        for args in [("wan","int8","nvfp4"),("i2v","../x","int4"),("r2v","int4","ordinary8b"),("i2v","int8",None)]:
            with self.assertRaises(ValueError):
                q.choose(*args)


class Reply:
    def __init__(self,data,start,end,size):
        self.data=data
        self.status_code=206
        self.url="https://test.invalid/model"
        self.headers={"Content-Range":f"bytes {start}-{end}/{size}"}
    def iter_content(self, _):
        yield self.data
    def __enter__(self):
        return self
    def __exit__(self,*args):
        pass


class Transfer(unittest.TestCase):
    def test_exact_size_and_range(self):
        for v in [Reply(b"x",1,1,2),Reply(b"xx",0,0,2),Reply(b"x",0,1,2),Reply(b"x",0,0,12)]:
            with self.assertRaises(ValueError):
                f.receive(v,io.BytesIO(),0,2)
        self.assertEqual(f.receive(Reply(b"x",1,1,2),io.BytesIO(),1,2),2)

    def test_resume_and_no_overwrite(self):
        from unittest.mock import Mock
        row={"path":"vae/demo.safetensors","bytes":4,"sha256":hashlib.sha256(b"test").hexdigest(),
             "url":"https://huggingface.co/example/item/resolve/"+("a"*40)+"/demo"}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            dst,temp,_,_=f.inspect_target(root,row)
            dst.parent.mkdir();temp.write_bytes(b"te")
            client=Mock()
            client.get.return_value=Reply(b"st",2,3,4)
            f.fetch_one(root,row,"hf",client)
            self.assertEqual(client.get.call_args.kwargs["headers"]["Range"],"bytes=2-3")
            self.assertEqual(dst.read_bytes(),b"test")
            f.fetch_one(root,row,"hf",client)
            self.assertEqual(client.get.call_count,1)
            dst.write_bytes(b"bad!")
            with self.assertRaises(ValueError):
                f.fetch_one(root,row,"hf",client)
            self.assertEqual(dst.read_bytes(),b"bad!")
            self.assertEqual(client.get.call_count,1)
