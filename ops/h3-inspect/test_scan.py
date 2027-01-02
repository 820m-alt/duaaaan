# SPDX-License-Identifier: MIT
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import scan


class Inventory(unittest.TestCase):
    def test_network_opt_in(self):
        self.assertEqual(scan.info(None,"object_info"),{})

    def test_aliases(self):
        self.assertEqual(scan.extract({'prompt':{'12':{'class_type':'X','inputs':{'n':-4.5}}}},{} )[1][0]["params"],{"n":-4.5})
        self.assertEqual(scan.extract({'workflow':json.dumps({'nodes':[{'id':2,'type':'X'}]})},{})[0],'ui')

    def test_bundled_native(self):
        root=Path(__file__).resolve().parent/'templates'
        doc=scan.make([root])
        self.assertEqual(doc['meta']['status'],{'ok':2,'non-graph':1})
        self.assertEqual(doc['meta']['node_count'],85)
        self.assertTrue(any(any(n['scope']=='sub.1' for n in w['nodes']) for w in doc['workflows']))
        self.assertNotIn('mecha_dragon_lightning.png',json.dumps(doc))
        self.assertNotIn('https:',json.dumps(doc))

    def test_preserve_values_and_runtime_fields(self):
        schema={'X':{'input':{'required':{'a':['INT',{'control_after_generate':True}], 'b':['FLOAT']}},'output_node':True}}
        n={'nodes':[{'id':1,'type':'X','widgets_values':[18446744073709551615,'fixed',0]}]}
        row=scan.extract(n,schema)[1][0]
        self.assertEqual(row['params'],{'a':18446744073709551615,'control_after_generate':'fixed','b':0})
        self.assertEqual((row['reach'],row['mapping']),('output','runtime'))

    def test_links_and_modes(self):
        g={'nodes':[{'id':1,'type':'Up','mode':4},{'id':2,'type':'SaveVideo','inputs':[{'link':8,'name':'video'}]},
                    {'id':3,'type':'Up','mode':2}], 'links':[[8,1,0,2,0,'VIDEO']]}
        _,nodes=scan.extract(g,{})
        self.assertEqual([n['reach'] for n in nodes],['output','output','branch'])
        self.assertEqual(nodes[0]['mode'],4)
        self.assertEqual(nodes[1]['links'],['video'])
        self.assertEqual(nodes[2]['mode'],2)
        self.assertFalse(any('widgets_values' in n or 'outputs' in n for n in nodes))

    def test_linked_constant_does_not_replace_widget(self):
        g={"nodes":[{"id":1,"type":"PrimitiveInt","widgets_values":[0]},
                    {"id":2,"type":"X","inputs":[{"name":"width","link":3,"widget":{"name":"width"}}],"widgets_values":[512]}],"links":[[3,1,0,2,0]]}
        last=lambda:scan.extract(g,{})[1][-1]
        self.assertEqual(last()["params"],{"width":512})
        self.assertEqual(last()["linked_constants"],{"width":0})
        g["nodes"][0]["mode"]=4
        self.assertNotIn("linked_constants",last())
        g["nodes"][0].update(mode=0,inputs=[{"name":"custom","link":10}])
        self.assertNotIn("linked_constants",last())

    def test_extra_widget(self):
        def widgets(names):return [{"name":s,"widget":{"name":s}} for s in names]
        p,m=scan.parameters({"type":"X","widgets_values":[23,"fixed",8],"inputs":widgets(["seed","steps"])},{})
        self.assertEqual((p["steps"],p["control_after_generate"],m),(8,"fixed","graph-extra"))
        p,m=scan.parameters({"type":"ZealmanH3PickReferenceMedia","widgets_values":list(range(25)),"inputs":widgets([f"k{i}" for i in range(25)]+["media_files"])},{})
        self.assertEqual((p["k24"],m),(24,"graph-extra"))

    def test_stack_names_only(self):
        p,m=scan.parameters({"type":"ZealmanH3ModelLoader","widgets_values":{"lora_stack":[{"lora":"ok.safetensors"},{"lora":"https://x.invalid/no.safetensors"}]}},{})
        self.assertEqual(p["lora_files"],["ok.safetensors"])

    def test_unknown_is_indexed(self):
        params,source=scan.parameters({'type':'KSampler','widgets_values':[43,7.9,False]}, {})
        self.assertEqual((source,list(params.values())),('indexed',[43,7.9,False]))
        self.assertEqual(scan.parameters({'type':'BasicScheduler','widgets_values':['simple',10,1]}, {})[0]['steps'],10)

    def test_data_minimization(self):
        for text in ('https://test.invalid/abc','/root/dir/secret.gguf','sub/family.png','data:image/png;base64,123','test@example.org'):
            self.assertNotEqual(scan.clean(text,'user'),text)
        self.assertEqual(scan.clean('[{"name":"sub/test.safetensors","strength":0.55,"password":"bad"}]','lora_stack'),[{"name":"test.safetensors","strength":0.55}])
        p,_=scan.parameters({'type':'X','widgets_values':{'password':'password','api_key':123,'prompt':'short','width':896}}, {})
        self.assertEqual(list(p.values()),[scan.MASK,scan.MASK,scan.MASK,896])

    def test_errors_not_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            f=d/'a.json';f.write_text('bad')
            (d/'b.json').symlink_to(f)
            (d/'c.json').write_text('{}')
            doc=scan.make([d])
            self.assertEqual(doc['meta']['status'],{'parse-failed':1,'skipped-link':1,'non-graph':1})
            self.assertEqual(f.read_text(),'bad')
            self.assertEqual(doc['workflows'][0]['sha256'],hashlib.sha256(b'bad').hexdigest())


if __name__=='__main__':
    unittest.main()
