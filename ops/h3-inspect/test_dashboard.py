"""Offline tests only. No sample records are bundled with generated pages."""
import csv
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

import build_dashboard as b


def dataset():
    return {"meta":{"gpu_name":"TEST DEVICE","fixture":True},"workflows":[
        {"id":"TEST-A","name":"示例一","group":"H3","status":"ok","nodes":[
            {"type":"Sampler","id":"1","mode":0,"reach":"output","scope":"root","params":{
                "seed":18446744073709551615,"steps":8,"enable":False,"zero":0,
                "comment":'=x,"x"\n</script><script>throw 42</script>',"list":[2, "hi"],"obj":{"inner":True}
            },"links":["steps"]},
            {"type":"Sampler","id":"1","scope":"inner","mode":4,"reach":"branch","params":{"steps":10}},
            {"type":"SaveVideo","id":"2","mode":0,"reach":"output","params":{}}
        ]},
        {"id":"TEST-B","name":"示例二","group":"插画","status":"ok","nodes":[
            {"type":"Sampler","id":"12","mode":0,"reach":"output","params":{"steps":8,"seed":9,"zero":0,"cfg":-2}},
            {"type":"SaveImage","id":"13","mode":0,"reach":"output","params":{}}
        ]},
        {"id":"TEST-C","name":"示例三","group":"声音","status":"ok","nodes":[
            {"type":"SaveAudio","id":"5","mode":2,"reach":"unknown","params":{"title":None}}
        ]},
        {"id":"TEST-EMPTY","name":"空表","group":"","status":"parse-failed","nodes":[]},
    ]}


# DOM stubs exercise only state and generated markup. No web engine or external code.
ENV = """
const assert=require("node:assert/strict"),elements={};
class Control{
 constructor(){this.value="";this.textContent="";this.innerHTML="";this.hidden=false;this.checked=false;this.dataset={};this.attrs={};this.events={};this.options=[]}
 addEventListener(name,fn){this.events[name]=fn}
 add(o){this.options.push(o)}
 setAttribute(k,v){this.attrs[k]=v}
 remove(){} scrollIntoView(){} showModal(){this.open=true} close(){this.open=false}
}
function find(id){return elements[id]??=new Control()}
const document={getElementById:find,events:{},addEventListener(k,fn){this.events[k]=fn},querySelectorAll(){return []}};
const matchMedia=()=>({matches:false});
class Option{constructor(text,value){this.text=text;this.value=value}}
find("snapshot").textContent=JSON.stringify(payload);
find("onlyDiff").checked=true;
function click(id,dataset={}){
 const button={id,dataset};
 document.events.click({target:{closest:()=>button}});
}
"""
TESTS = r"""
assert.equal(snap.device,'TEST DEVICE');
assert.equal(matches.length,4);
assert.equal(registry.length,13);
assert.equal(byType.get("Sampler").size,2);
assert.equal(matching({q:"",mode:'0'}).length,2);
assert.equal(matching({q:"",mode:'4'})[0].nodes.length,1);
assert.equal(matching({q:"",reach:'branch'})[0].nodes[0].scope,'inner');
assert.equal(matching({q:"",media:'音频'})[0].f.id,'TEST-C');
assert.equal(matching({q:"",family:'H3'})[0].f.id,'TEST-A');
assert.equal(matching({q:"示例一 18446744073709551615"})[0].nodes[0].type,'Sampler');
assert.equal(matching({q:"",status:'parse-failed'}).length,1);
assert.equal(matching({q:"not-found"}).length,0);
assert(!find("nodes").innerHTML.includes("<script>throw"));
assert(find("nodes").innerHTML.includes("18446744073709551615"));
click("pickPage");assert.equal(selected.size,8);
click("pin");assert.equal(a,0);
click("",{flow:"1"});assert.equal(current,1);
click("pair");assert(compare && a===0 && b===1);
assert(find("nodes").innerHTML.includes("有未解析项"));
const group=alignment(flows[0],flows[1],false,true).find(g=>g.x?.id==="1"&&g.y);
assert(group.lines.some(line=>line.key==="steps"));
assert(!group.lines.some(line=>line.key==="zero"));
assert(alignment(flows[0],flows[1],false,false).some(g=>g.x?.scope==="inner"&&!g.y));
click("swap");assert(a===1&&b===0);
click("browse");assert(!compare&&current===0);
click("",{same:"0"});assert(matches.length===2&&matches[0].nodes.length===2);
click("backFilter");assert(matches.length===4);
selected.add(registry.find(p=>p.key==="cfg").id);
const exported=csvText();click("clear");assert(selected.size===0);
click("",{flow:"3"});assert(find("nodes").innerHTML.includes("没有节点记录"));
process.stdout.write(exported);
"""


class TestDashboard(unittest.TestCase):
    def test_values(self):
        data=b.prepare(dataset())
        self.assertEqual([f["media"] for f in data['workflows']],["视频","图片","音频","其他 / 未识别"])
        params=data['workflows'][0]['nodes'][0]['params']
        self.assertEqual(params[0][2],"18446744073709551615")
        self.assertTrue(params[1][3])
        self.assertEqual(params[2][2],"false")
        self.assertEqual(params[3][2],"0")
        self.assertEqual(b.typed(None),("空值","null"))
        self.assertEqual(b.typed(""),("文本",""))


    def test_source_mapping_and_constants(self):
        source=dataset()
        source["meta"]={"gpu":["Fixture GPU, 1, fixture driver"]}
        raw=source["workflows"][0]
        raw.update(source=1,format="ui")
        node=raw["nodes"][0]
        node.update(mapping="runtime",registered=True,
                    links=["steps","cfg","switch","seed"],
                    linked_constants={"steps":0,"cfg":1.5,"switch":False,"hidden":True})
        page=b.prepare(source)
        self.assertIn("Fixture GPU",page["device"])
        flow=page["workflows"][0]
        self.assertEqual((flow["source"],flow["format"]),("1","ui"))
        item=flow["nodes"][0]
        self.assertTrue(item["registered"])
        self.assertEqual(item["mapping"],"runtime")
        fields={k:[*r] for k,*r in item["params"]}
        self.assertEqual(fields["steps"],["整数","0",True,True,"constant","整数","8"])
        self.assertEqual(fields["seed"],["","",True,True,"upstream","整数","18446744073709551615"])
        self.assertEqual(fields["cfg"],["小数","1.5",True,True,"constant",None,None])
        self.assertEqual(fields["switch"],["布尔","false",True,True,"constant",None,None])
        self.assertEqual(fields["hidden"],["布尔","true",False,True,"constant",None,None])

    def test_schema(self):
        self.assertEqual(b.prepare({"workflows":[]})["workflows"],[])
        for obj in ([],{},{"workflows":[{}]},{"workflows":[{"id":"1"},{"id":"1"}]},
                    {"workflows":[{"id":"1","nodes":[{"params":[123]}]}]}):
            with self.assertRaises(ValueError):
                b.prepare(obj)

    def test_escape_and_no_other_files(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temp:
            root=Path(temp)
            f=root/"fixture.json"
            out=root/"fixture.html"
            raw=json.dumps(dataset(),ensure_ascii=False).encode('utf-8-sig')
            f.write_bytes(raw)
            with redirect_stdout(io.StringIO()):
                b.generate(f,out)
            self.assertEqual(f.read_bytes(),raw)
            self.assertEqual({p.name for p in root.iterdir()},{f.name,out.name})
            doc=out.read_text()
            self.assertNotIn('<script>throw 42',doc)
            self.assertNotRegex(doc,r'<(?:script|link|img)\b[^>]+(?:src|href)="https?://')
            self.assertEqual(json.loads(re.search(r'id="snapshot">(.*?)</script>',doc,re.S)[1]),b.prepare(dataset()))

    @unittest.skipUnless(shutil.which("node"),"JS verification uses local Node")
    def test_js_and_csv(self):
        js=re.search('<script>(.*?)</script>', b.PAGE, re.S)[1]
        prep="const payload="+json.dumps(b.prepare(dataset()))+";\n"
        result=subprocess.run(['node','-'],input=(prep+ENV+js+TESTS).encode(),capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr.decode()[:700])
        self.assertTrue(result.stdout.startswith(b'\xef\xbb\xbf'))
        records=list(csv.DictReader(io.StringIO(result.stdout.decode('utf-8-sig'))))
        self.assertEqual(len(records),9)
        by_key={row["参数名"]:row["主栏值"] for row in records}
        self.assertEqual(by_key["seed"],"'18446744073709551615")
        self.assertEqual(by_key["cfg"],"-2")
        self.assertTrue(by_key["comment"].startswith("'=x,"))
        self.assertEqual(json.loads(by_key["list"]), [2,"hi"])
        self.assertEqual(json.loads(by_key["obj"]),{"inner":True})


if __name__=='__main__':
    unittest.main()
