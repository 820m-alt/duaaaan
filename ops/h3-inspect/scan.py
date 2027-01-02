#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and h3-inspect contributors
"""Inventory installed ComfyUI JSON workflows without executing or modifying them.

Only --port queries ComfyUI on this machine. Export a technical parameter index,
never a reusable graph. Free-form text, URLs and media inputs are omitted.
Review third-party names and private labels before sharing any report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

MASK = "[文本已略]"
SENSITIVE = re.compile(r"pass(?:word|wd)|secret|credential|api[ _-]?key|access[ _-]?key|auth(?:orization)?\b|cookie|session|private|webhook|email|url|address|path|header|endpoint|秘钥|密钥|密码|令牌|账号|(?:^|[_ -])token$", re.I)
PROSE = re.compile(r"prompt|negative|caption|subtitle|filename_prefix|save_prefix|script|voice_text|instruction|(?:^|_)text(?:$|_)|文本|提示词|备注|描述|表达式|expression", re.I)
RISK = re.compile(r"(?:https?|ftp|file|data):|@|[\x00-\x1f]|(?:^|[./])\.\.|/root/|/Users/|/home/|[A-Za-z]:[\\/]|\.seetacloud\.|(?:gh[pousr]_|github_pat_|sk-[a-z0-9]{12})|[a-z0-9]{36,}", re.I)
MODEL = re.compile(r"[\w .+()\[\]（）-]{1,168}\.(?:gguf|safetensors|pt|pth|bin|ckpt|onnx|torchscript|engine|sft|pkl|tflite)", re.I)
MODEL_TOKEN = re.compile(r"[^/\\:<>?%*]+\.(?:gguf|safetensors|pt|pth|bin|ckpt|onnx|engine|sft)$", re.I)
WIDGET = {"INT", "FLOAT", "BOOLEAN", "STRING", "COMBO", "NUMBER", "COLOR", "INT64", "IMAGEUPLOAD"}
SAFE_CHOICE = re.compile(r"^[a-zA-Z0-9_+.\-]{1,42}$|^(?:comfy kitchen attention|pytorch attention|sage attention|flash attention|default \(.*\)|same as input|no resize|keep aspect ratio|center crop|nearest exact|pixel perfect|\d+ [Gg][Bb])$", re.I)
BASE_FIELDS = {
    "UNETLoader": "unet_name weight_dtype", "CLIPLoader": "clip_name type device",
    "VAELoader": "vae_name", "RandomNoise": "noise_seed control_after_generate",
    "BasicScheduler": "scheduler steps denoise", "KSamplerSelect": "sampler_name",
    "KSampler": "seed control_after_generate steps cfg sampler_name scheduler denoise",
    "KSamplerAdvanced": "add_noise noise_seed control_after_generate steps cfg sampler_name scheduler start_at_step end_at_step return_with_leftover_noise",
    "LoraLoader": "lora_name strength_model strength_clip",
    "LoraLoaderModelOnly": "lora_name strength_model",
    "MiniMaxLowVRAMAttention": "head_chunks", "MiniMaxChunkFeedForward": "chunks seq_threshold",
    "H3SigmaRefiner": "extra_steps start_at_sigma end_at_sigma spacing",
    "ZealmanH3ModelLoader": "unet_name weight_dtype clip_name clip_device video_vae audio_vae attention lora_stack",
    "MiniMaxH3ImageToVideo": "prompt width height length",
    "EmptyMAGI2Latent": "width height batch_size seconds",
    "PrimitiveFloat": "value", "PrimitiveBoolean": "value", "PrimitiveInt": "value control_after_generate",
    "EmptyLatentImage": "width height batch_size", "CreateVideo": "fps audio_policy color_space bit_depth codec",
}
ROLES = re.compile(r"^(?:SaveVideo|SaveImage|PreviewImage|PreviewAudio|SaveAudio|ZealmanVideoOutput|VHS_VideoCombine|PreviewVideo|SaveAnimatedWEBP|SaveAnimatedPNG)$", re.I)


def label(value, fallback):
    text = str(value).strip()
    return fallback if not text or RISK.search(text) or SENSITIVE.search(text) or len(text)>160 else text


def clean(value, name="", choices=None, depth=0):
    """Only preserve scalar settings, technical selectors and model basenames."""
    if depth > 4 or SENSITIVE.search(name):
        return MASK
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) and abs(value) < 1e25 else MASK
    if isinstance(value, list):
        if len(value)>64:
            return MASK
        return [clean(v, name, None, depth+1) for v in value]
    if isinstance(value, dict):
        return {str(k):clean(v,str(k),None,depth+1) for k,v in value.items()
                if re.fullmatch(r"(?i)(?:lora(?:_name)?|model(?:_name)?|name|on|enabled|strength(?:_model|_clip)?|weight|alpha|scale|start|end|mode|value|width|height|fps|steps|cfg|seed|clip_name|unet_name|file|type|id|keyframes|position|percent|[0-9]{1,4})",str(k))} or MASK
    if not isinstance(value,str) or len(value)>20000 or PROSE.search(name):
        return MASK
    x=value.strip()
    if not x:
        return ""
    if x[:1] in "[{":
        try:
            return clean(json.loads(x),name,None,depth+1)
        except (ValueError, RecursionError):
            return MASK
    if RISK.search(x):
        return MASK
    base=x.replace(chr(92),"/").split("/")[-1]
    if MODEL.fullmatch(base) and not SENSITIVE.search(base):
        return base
    if re.search(r"(?i)\.(?:png|jpg|jpeg|webp|bmp|mp4|wav|mov|mp3|flac|mkv|gif|json|zip|txt|svg)$",x):
        return "[媒体或文件名已略]"
    if SENSITIVE.search(x):
        return MASK
    if re.fullmatch(r"[0-9eE., :+%x\-\[\]]{1,120}",x):
        return x
    if choices and len(x)<=72 and x in choices and not re.search(r"[/\\]|[<>]",x):
        return x
    if SAFE_CHOICE.fullmatch(x) and (not name.startswith("widget_") or x in
            ("euler","simple","beta","normal","fixed","increment","decrement","randomize","res_multistep","default","none","true","false","auto","cosine","linear","bicubic","lanczos")):
        return x
    return MASK


def widget_schema(spec):
    fields=[]; enums={}
    for group in ("required","optional"):
        part=spec.get("input",{}).get(group,{}) or {}
        order=spec.get("input_order",{}).get(group) or list(part)
        for k in order:
            e=part.get(k)
            if not isinstance(e,(list,tuple)) or not e:continue
            t=e[0]; cfg=e[1] if len(e)>1 and isinstance(e[1],dict) else {}
            if cfg.get("forceInput"):continue
            if not isinstance(t,list) and (not isinstance(t,str) or t not in WIDGET):continue
            fields.append(k)
            if isinstance(t,list):enums[k]=t
            elif isinstance(cfg.get("options"),list):enums[k]=cfg["options"]
            if cfg.get("control_after_generate"):fields.append("control_after_generate")
    return fields,enums


def parameters(n,spec,api=False):
    typ=n.get("type","")
    raw=n.get("widgets_values",[])
    mapped,enums=widget_schema(spec)
    chosen="indexed"
    if isinstance(raw,dict):
        pairs=list(raw.items())
        chosen="api" if api else "named"
    elif isinstance(raw,list):
        fixed=BASE_FIELDS.get(typ,"").split()
        names=[i.get("name","") for i in n.get("inputs",[]) or [] if isinstance(i,dict) and i.get("widget")]
        if not raw:
            return {}, "none"
        if len(mapped)==len(raw) and all(mapped):
            chosen="runtime";keys=mapped
        elif len(fixed)==len(raw):
            chosen="known";keys=fixed
        elif len(names)==len(raw) and all(names):
            chosen="graph";keys=names
        else:
            keys=[f"widget_{i}" for i in range(len(raw))]
            if typ=="ZealmanH3PickReferenceMedia" and len(raw)==25 and len(names)==26 and names[-1]=="media_files":
                names.pop()
            if len(raw)==len(names)+1:
                candidates=[i+1 for i,k in enumerate(names)
                            if k in ("seed","noise_seed","value") and
                            raw[i+1] in ("fixed","increment","decrement","randomize")]
                if len(candidates)==1:names.insert(candidates[0],"control_after_generate")
            if len(names)==len(raw) and all(names) and len(set(names))==len(names):
                chosen="graph-extra";keys=names
        pairs=list(zip(keys,raw))
    else:
        pairs=[("widget_0",raw)]
    out={}
    for i,(k,v) in enumerate(pairs):
        key=label(k,f"widget_{i}")
        if key in out:key=f"{key}_{i}"
        if SENSITIVE.search(str(k)) or re.search(r"(?i)note|annotation|^label|multiline|transcript",typ):
            out[key]=MASK
        else:
            out[key]=clean(v,str(k),enums.get(k))
    # Only use filtered names. Never mine free text for filenames.
    stack=out.get("lora_stack")
    if typ=="ZealmanH3ModelLoader" and isinstance(stack,list):
        out["lora_files"]=[s["lora"] for s in stack if isinstance(s,dict)
                           and isinstance(s.get("lora"),str) and MODEL.fullmatch(s["lora"])]
    return out,chosen


def node_id(v,default="-"):
    return str(v) if re.fullmatch(r"[a-zA-Z0-9_:.\-]{1,48}",str(v)) else default


def graph_nodes(graph,schema,scope="root",api=False):
    links={};items=[]; parents={}; data=[]; subcalls=set()
    if api:
        for ident,entry in graph.items():
            if not isinstance(entry,dict) or "class_type" not in entry:continue
            constants={}; upstream={}
            for k,v in entry.get("inputs",{}).items():
                if isinstance(v,list) and len(v)==2 and str(v[0]) in graph and isinstance(v[1],int):
                    upstream[k]=str(v[0])
                else: constants[k]=v
            items.append((dict(id=ident,type=entry['class_type'],widgets_values=constants),upstream))
    else:
        for link in graph.get("links",[]) or []:
            if isinstance(link,list) and len(link)>=3:links[str(link[0])]=str(link[1])
            elif isinstance(link,dict):links[str(link.get('id'))]=str(link.get("origin_id"))
        for n in graph["nodes"]:
            upstream={str(i.get("name","?")):links.get(str(i["link"]),"?") for i in n.get("inputs",[]) or []
                      if isinstance(i,dict) and i.get("link") is not None}
            items.append((n,upstream))
    # Constants are a separate observation, not a replacement of saved widgets.
    direct={}
    for node,inputs in items:
        if api or inputs or node.get("mode",0)!=0 or node.get("type") not in (
            "PrimitiveFloat","PrimitiveInt","PrimitiveBoolean","INTConstant",
            "FloatConstant","Int","Float","PrimitiveNode"):continue
        values=node.get("widgets_values")
        if isinstance(values,list) and values and isinstance(values[0],(int,float)) and clean(values[0])!=MASK:
            direct[str(node["id"])]=values[0]
    sinks=[]
    for n,upstream in items:
        typ=str(n.get("type","unknown"))
        ident=node_id(n.get('id'));info=schema.get(typ,{})
        params,basis=parameters(n,info,api)
        mode=n.get("mode",0)
        if type(mode)!=int:mode=-1
        parents[ident]=list(upstream.values())
        if mode==0 and (info.get("output_node") or ROLES.fullmatch(typ)):sinks.append(ident)
        data.append(dict(id=ident,scope=scope,type=label(typ,"[未命名节点]"),mode=mode,
                         params=params,links=[label(k,'input') for k in upstream],mapping=basis,
                         registered=typ in schema if schema else None,
                         module=label(info.get("python_module",""),"")))
        resolved={label(k,"input"):direct[v] for k,v in upstream.items()
                  if v in direct and not SENSITIVE.search(k) and not PROSE.search(k)}
        if resolved:data[-1]["linked_constants"]=resolved
    seen=set()
    while sinks:
        ident=sinks.pop()
        if ident in seen:continue
        seen.add(ident)
        sinks.extend(parents.get(ident,[]))
    for row in data:
        row["reach"]="unknown" if not seen or scope!="root" else ("output" if row["id"] in seen else "branch")
    return data


def extract(d,schema):
    if isinstance(d,dict) and isinstance(d.get('nodes'),list):
        rows=graph_nodes(d,schema)
        def walk(graph,parent):
            subs=(graph.get('definitions') or {}).get('subgraphs') or []
            for i,sub in enumerate(subs,1):
                path=f"{parent}.{i}"
                rows.extend(graph_nodes(sub,schema,path))
                walk(sub,path)
        walk(d,'sub')
        return 'ui',rows
    if isinstance(d,dict):
        api=d.get('prompt',d)
        if isinstance(api,dict) and any(isinstance(n,dict) and n.get("class_type") for n in api.values()):
            return 'api',graph_nodes(api,schema,api=True)
        for k in ('workflow','graph'):
            v=d.get(k)
            if isinstance(v,str):
                try:v=json.loads(v)
                except ValueError:continue
            if isinstance(v,dict) and (isinstance(v.get('nodes'),list) or 'prompt' in v):
                return extract(v,schema)
    return 'non-graph',[]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("redirect prohibited")


def info(port,route):
    if not port:return {}
    try:
        c=build_opener(ProxyHandler({}),NoRedirect())
        with c.open(f'http://127.0.0.1:{port}/'+route,timeout=45) as r:
            obj=json.load(r)
            return obj if isinstance(obj,dict) else {}
    except (OSError,ValueError):
        return {}


def inspect(root,schema):
    base=root.resolve(strict=True)
    if not base.is_dir():raise ValueError('not a directory')
    for f in sorted(base.rglob("*")):
        if f.suffix.lower()!='.json':continue
        rel=f.relative_to(base)
        row=dict(name=label(f.stem,'[名称已略]'),group=label(rel.parts[0],'其他') if len(rel.parts)>1 else '根目录',
                 status='unreadable',nodes=[])
        try:
            if f.is_symlink() or not f.is_file():row["status"]="skipped-link"
            elif f.stat().st_size>48*1024**2:row["status"]="too-large"
            else:
                raw=f.read_bytes()
                row.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
                fmt,nodes=extract(json.loads(raw.decode('utf-8-sig')),schema)
                row.update(format=fmt,status='ok' if nodes else fmt,nodes=nodes)
        except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,RecursionError):
            row['status']='parse-failed'
        yield row


def make(roots,port=None):
    system=info(port,"system_stats")
    schema=info(port,"object_info")
    meta=dict(utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),schema_count=len(schema),
              comfy_version=system.get("system",{}).get("comfyui_version",""),
              torch=system.get("system",{}).get("pytorch_version",""),
              devices=[dict(name=label(d.get("name",""),""),memory=d.get("vram_total")) for d in system.get("devices",[])])
    if port:
        try:
            g=subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total,driver_version",
                                       "--format=csv,noheader,nounits"],text=True,timeout=12)
            meta['gpu']=g.strip().splitlines()
        except (OSError,subprocess.SubprocessError):pass
    results=[]
    for i,folder in enumerate(roots,1):
        for row in inspect(folder,schema):
            row.update(id=f'W{len(results)+1:03}',source=i)
            results.append(row)
    meta['status']=dict(Counter(row['status'] for row in results))
    meta['node_count']=sum(len(r['nodes']) for r in results)
    meta['mode_counts']=dict(Counter(n['mode'] for r in results for n in r['nodes']))
    return dict(meta=meta,workflows=results)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',nargs='+',type=Path,help='trusted workflow directory')
    p.add_argument('--port',type=int,help='optional running local ComfyUI HTTP port')
    p.add_argument('--out',type=Path,required=True,help='new local JSON file outside input directories')
    a=p.parse_args()
    if a.port is not None and not 1<=a.port<=65535:p.error('invalid port')
    if any(a.out.resolve().is_relative_to(x.resolve()) for x in a.root):p.error('output must be outside scanned roots')
    if a.out.exists() or a.out.is_symlink():p.error('output already exists')
    result=make(a.root,a.port)
    with a.out.open("x",encoding="utf-8") as output:
        json.dump(result,output,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    print(json.dumps(result['meta'],ensure_ascii=False))
    return 0 if result['workflows'] and all(w['status']=='ok' for w in result['workflows']) else 1


if __name__=='__main__':
    sys.exit(main())
