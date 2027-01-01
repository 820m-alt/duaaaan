# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Check trusted HTML generated in this checkout. Runs its comparison JS with Node."""
import base64
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from build_compare import TEMPLATE

HERE = Path(__file__).resolve().parent
root = HERE
page = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'MAGI2-實機試片比較.html'
doc = page.read_text()
bank = re.search(r'<script type="application/json" id="data">(.*?)</script>',doc).group(1)
rows = json.loads(bank)
cards = re.findall(r'<article class="data" data-i="[0-9]">(.*?)</article>',doc,re.S)
values = re.findall(r'id="rate[0-9]".+?value="(.*?)"',doc)
devices = [('RTX 4090 D','rtx4090d-stream','1.88'),('RTX 5090','rtx5090-stream','2.98'),
           ('RTX 3090','rtx3090-stream','1.48'),('RTX 4090','rtx4090-stream','2.08')]
assert len(rows) in (3,4) and len(rows) == len(cards) == len(values)
assert all(t not in doc for t in ('@@CARDS@@','@@DATA@@','@@COUNT@@','@@BASELINES@@'))
assert f'class="groups-{len(rows)}"' in doc
assert not re.search(r'<(?:video|script|img|link)\b[^>]*(?:src|href)="https?://',doc)
seconds=[]
for i,(row,card,rate) in enumerate(zip(rows,cards,values,strict=True)):
    label,slug,quote=devices[i]
    assert row['label']==label and row['id']=='ABCD'[i] and rate==quote
    assert f'download="MAGI2-{slug}-fox-silent.mp4"' in card
    raw=base64.b64decode(row['data'],validate=True)
    folder=root/slug
    movie=folder/'fox-silent.mp4'
    assert movie.read_bytes()==raw and hashlib.sha256(raw).hexdigest()==row["sha256"]
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file',
          '-count_frames','-show_streams','-of','json',str(movie)]))['streams']
    assert len(probe)==1 and probe[0]['codec_name']=='h264' and int(probe[0]['nb_read_frames'])==61
    frames=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file',
          '-show_entries','frame=best_effort_timestamp_time','-of','json',str(movie)]))['frames']
    assert [float(f['best_effort_timestamp_time']) for f in frames]==[f/12.5 for f in range(61)]
    secs=[]
    for stem in ('studio','comfyui'):
        r=json.loads((folder/(stem+'.json')).read_text())
        assert r['gpu'].replace(' ','').endswith(label.replace(' ',''))
        assert r['sample_interval_s']==0.5 and r['cache_audit']['cached_nodes']==[]
        secs.append(r['cache_audit']['engine_duration_s'])
        for key in ('host_peak_anon_mib','host_peak_with_cache_mib','gpu_samples','peak_device_used_mib'):
            assert f'{r[key]:,}' in card
    assert [float(t) for t in re.findall('data-seconds="([0-9.]+)"',card)]==secs
    seconds.append(secs)
    print(label,rate,secs,'PASS')
runtime = re.search(r'<script>(.*?)</script>', TEMPLATE, re.S).group(1)
if re.findall(r'<script>(.*?)</script>', doc, re.S) != [runtime]:
    raise ValueError("Rebuild compare.html from this checkout. Its comparison script differs.")
subprocess.run(['node','--check'],input=runtime,text=True,check=True)
# Play and pause methods below are stubs for transport state, not a browser or a playback claim.
setup = """
const assert=require('node:assert/strict');
class Stub {
 constructor(){
   this.events={};this.style={setProperty:()=>{}};this.dataset={};this.classList={add(){},toggle(){}};
   this.playing=false;this.currentTime=0;this.readyState=0;this.currentSrc='';this.src='';
 }
 addEventListener(name,cb){this.events[name]=cb}
 click(){this.events.click()}
 remove(){} add(){} setAttribute(){} replaceChildren(){}
 load(){this.currentSrc=this.src;this.readyState=1}
 pause(){this.playing=false}
 play(){this.playing=true;return Promise.resolve()}
 closest(){return this.parent}
 querySelectorAll(){return this.outputs}
}
const nodes={},vlist=[new Stub(),new Stub()],badges=[new Stub(),new Stub()];
const document={
 getElementById(id){return nodes[id]??=new Stub()},
 querySelectorAll(q){return q==='video'?vlist:badges},
 createElement(){return new Stub()},createTextNode(t){return t},addEventListener(){},
};
const window={addEventListener(){}},Option=function(){},matchMedia=()=>({matches:false});
const requestAnimationFrame=()=>1,cancelAnimationFrame=()=>{};
const find=document.getElementById;
find("data").textContent=JSON.stringify(seed.rows);
seed.rates.forEach((value,i)=>{
 const rate=find("rate"+i);rate.valueAsNumber=Number(value);rate.parent=new Stub();
 rate.parent.outputs=seed.seconds[i].map(start=>({dataset:{seconds:String(start)}}));
});
"""
checks = """
assert.equal(ready,true);
assert.deepEqual(chosen,[0,1]);
assert.equal(el("play").disabled,false);
el("next").click();assert.equal(frame,1);
el("prev").click();assert.equal(frame,0);
timeline.value=41;timeline.events.input();assert.equal(frame,41);
for(let x=0;x<rows.length;x++)for(let y=0;y<rows.length;y++)if(x!==y){
 picks[0].value=String(x);picks[0].events.change();
 picks[1].value=String(y);picks[1].events.change();
 assert.deepEqual(chosen,[x,y]);assert.equal(ready,true);assert.equal(frame,41);
 assert.equal(videos[0].currentTime,videos[1].currentTime);
 assert.equal(videos[0].src,el("save"+x).href);assert.equal(videos[1].src,el("save"+y).href);
 el("swap").click();assert.deepEqual(chosen,[y,x]);assert.equal(frame,41);
 el("play").click();assert(videos.every(v=>v.playing));el("play").click();assert(videos.every(v=>!v.playing));
}
for(let i=0;i<rows.length;i++){
 const f=el("rate"+i),out=f.parent.outputs;
 for(let j=0;j<out.length;j++)assert.equal(out[j].textContent,"¥"+(seed.rates[i]*seed.seconds[i][j]/3600).toFixed(3));
 f.valueAsNumber=3.6;f.events.input();assert.equal(out[0].textContent,"¥"+(seed.seconds[i][0]/1000).toFixed(3));
 f.valueAsNumber=-1;f.events.input();assert.equal(out[0].textContent,"—");
}
console.log("JS transport state and editable rates PASS for",rows.length*(rows.length-1),"ordered pairs");
"""
program="const seed="+json.dumps(dict(rows=rows,rates=values,seconds=seconds))+";\n"+setup+runtime+checks
subprocess.run(['node','-'],input=program,text=True,check=True)
