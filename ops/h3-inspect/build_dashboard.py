#!/usr/bin/env python3
"""Create a self-contained Chinese workflow inspector from a filtered JSON snapshot.

    python3 -B build_dashboard.py snapshot.json --out workflows.html

The only input is the supplied local JSON. Use a share-safe snapshot. All included
metadata and parameter values can be read by anyone who receives the HTML file.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path


def text(value, default=""):
    if value is None or value == "":
        return default
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(", ", ": "), sort_keys=True)


def typed(value):
    """Use exact display strings, including for seeds beyond JavaScript's safe integers."""
    if value is None:
        kind = "空值"
    elif isinstance(value, bool):
        kind = "布尔"
    elif isinstance(value, int):
        kind = "整数"
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("浮点参数必须是有限值")
        kind = "小数"
    elif isinstance(value, str):
        kind = "文本"
    elif isinstance(value, list):
        kind = "数组"
    elif isinstance(value, dict):
        kind = "对象"
    else:
        raise ValueError("无法识别的参数类型")
    return kind, "null" if value is None else text(value)


def verify(condition, reason):
    if not condition:
        raise ValueError(reason)


H3 = re.compile(r"minimax[\s_.-]*h3|(?<![a-z0-9])h3(?![a-z0-9])", re.I)
VIDEO = re.compile(r"video|动画|動畫|影片|视频|視頻|视听|視聽|[itfr]2v[a]?\b|首尾帧|首尾幀", re.I)
IMAGE = re.compile(r"image|图片|圖片|圖像|图像|生图|生圖|文生图|写真|寫真|[ti]2i\b|摄影|繪畫|绘画", re.I)
AUDIO = re.compile(r"audio|sound|speech|voice|tts|音乐|音樂|音频|音訊|音效|语音|語音|配音", re.I)
MODEL = re.compile(r"model|unet|clip_name|lora|encoder|vae|checkpoint|ckpt|模型|权重|權重", re.I)
KEY = re.compile(
    r"model|unet|ckpt|checkpoint|clip|vae|lora|encoder|prompt|positive|negative|text|caption|width|height|"
    r"resolution|size|ratio|pixels|batch|length|duration|frame|fps|seconds|step|cfg|guidance|sampler|"
    r"scheduler|seed|shift|denoise|strength|weight|scale|quant|precision|dtype|cache|offload|turbo|"
    r"attention|device|control|switch|context|overlap|window|noise|speed|video|image|audio|format|"
    r"模型|权重|编码|提示|种子|采样|步数|宽度|高度|尺寸|分辨率|帧率|帧数|时长|强度|降噪|加速|精度|显存",
    re.I,
)


def classify(name, group, nodes):
    # A model marker and the output medium are independent. Keep the source group verbatim.
    clues = [name, group]
    for node in nodes:
        clues += [node["type"], node["module"]]
        clues += [p[2] for p in node["params"] if MODEL.search(p[0]) and p[1] == "文本"]
    h3 = bool(H3.search(" ".join(clues)))
    kinds = set()
    for node in nodes:
        label = node["type"]
        if re.search(r"save|export|combine|output|保存|输出|輸出", label, re.I):
            for pattern, media in ((VIDEO, "视频"), (AUDIO, "音频"), (IMAGE, "图片")):
                if pattern.search(label):
                    kinds.add(media)
    if re.search(r"声音类|音频类|音訊類", group):
        return "音频", h3
    if not kinds and re.search(r"提示词|提示詞|描述生成|反推", name):
        return "文本 / 提示词", h3
    for medium in ("视频", "音频", "图片"):
        if medium in kinds:
            return medium, h3
    for source in (name, group):
        for pattern, medium in ((VIDEO, "视频"), (AUDIO, "音频"), (IMAGE, "图片")):
            if pattern.search(source):
                return medium, h3
    return "其他 / 未识别", h3


def describe_meta(meta):
    display = []
    device = ""
    for key, value in meta.items():
        if value is None or value == "":
            continue
        if isinstance(value, dict):
            values = [(key + "." + k, text(v)) for k, v in value.items()]
        else:
            values = [(key, text(value))]
        for k, v in values:
            if not v:
                continue
            display.append([k, v])
            if not device and re.fullmatch(
                r"(?:hardware\.)?(?:gpu|device|cuda|显卡|設備|设备|顯卡)(?:[_. ]?(?:name|model|型号|型號))?", k, re.I
            ) and len(v) <= 90:
                device = v
    if isinstance(meta.get("gpu"), list):
        cards = []
        for gpu in meta["gpu"]:
            if isinstance(gpu, str):
                parts = [x.strip() for x in gpu.split(",")]
                if len(parts) == 3 and parts[1].isdigit():
                    cards.append(f"{parts[0]} · {int(parts[1]):,} MiB · 驱动 {parts[2]}")
                elif gpu:
                    cards.append(gpu)
            elif isinstance(gpu, dict) and gpu.get("name"):
                cards.append(text(gpu["name"]))
        device = " / ".join(cards)
    if not device and isinstance(meta.get("devices"), list):
        device = " / ".join(text(d["name"]) for d in meta["devices"] if isinstance(d, dict) and d.get("name"))
    return display, device


def parameters(params, constants, ports, mapping):
    """Keep direct constants distinct from connected widget defaults, even when values match."""
    rows = []
    for key in dict.fromkeys([*params, *constants]):
        linked = key in ports
        stored = typed(params[key]) if key in params else (None, None)
        if key in constants:
            kind, display = typed(constants[key])
            basis = "constant"
        elif linked:
            kind, display = "", ""
            basis = "upstream"
        else:
            kind, display = stored
            stored = (None, None)
            basis = "api" if mapping == "api" else "indexed" if mapping == "indexed" else "field"
        major = bool(KEY.search(key)) or basis == "constant"
        rows.append([key, kind, display, linked, major, basis, *stored])
    return rows


def prepare(data):
    verify(isinstance(data, dict) and isinstance(data.get("workflows"), list), "需要包含 workflows 数组的 JSON 对象")
    meta = data.get("meta") or {}
    verify(isinstance(meta, dict), "meta 应为对象")
    flows, seen = [], set()
    for i, f in enumerate(data["workflows"], 1):
        verify(isinstance(f, dict), f"第 {i} 条工作流不是对象")
        fid = text(f.get("id"))
        verify(fid and fid not in seen, f"第 {i} 条工作流的编号为空或重复")
        seen.add(fid)
        name, group = text(f.get("name"), fid), text(f.get("group"), "未分组")
        raw_nodes = f.get("nodes")
        if raw_nodes is None:
            raw_nodes = []
        verify(isinstance(raw_nodes, list), f"第 {i} 条工作流的 nodes 应为数组")
        nodes = []
        for j, raw in enumerate(raw_nodes, 1):
            context = f"第 {i} 条工作流的第 {j} 个节点"
            verify(isinstance(raw, dict), context + "不是对象")
            links = raw.get("links")
            params = raw.get("params")
            links = [] if links is None else links
            params = {} if params is None else params
            verify(isinstance(links, list) and isinstance(params, dict), context + "的 links 或 params 格式不符")
            ports = [text(port) for port in links]
            constants = raw.get("linked_constants")
            constants = {} if constants is None else constants
            verify(isinstance(constants, dict), context + "的 linked_constants 应为对象")
            mapping = text(raw.get("mapping"), "未记录")
            registered = raw.get("registered")
            verify(type(registered) in (bool, type(None)), context + "的 registered 应为布尔值")
            p = parameters(params, constants, ports, mapping)
            nodes.append(dict(id=text(raw.get("id"), "未记录"), scope=text(raw.get("scope"), "未记录"),
                              type=text(raw.get("type"), "未记录"), mode=text(raw.get("mode"), "未记录"),
                              reach=text(raw.get("reach"), "unknown"), module=text(raw.get("module")),
                              links=ports, params=p, mapping=mapping, registered=registered))
        media, h3 = classify(name, group, nodes)
        flows.append(dict(id=fid, name=name, group=group, status=text(f.get("status"), "未记录"),
                          sha256=text(f.get("sha256")), nodes=nodes, media=media, h3=h3,
                          source=text(f.get("source"), "未记录"), format=text(f.get("format"), "未记录"),
                          bytes=f.get("bytes") if type(f.get("bytes")) is int else None))
    summary, device = describe_meta(meta)
    return dict(meta=summary, device=device, workflows=flows)


PAGE = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; object-src 'none'">
<title>工作流参数浏览器 · ComfyUI</title>
<style>
:root{--bg:#f2f4f2;--panel:white;--ink:#172a2a;--muted:#536866;--light:#edf2f0;--line:#d9e1dd;--accent:#086957;--deep:#063e36;--tint:#e3f4ec;--warn:#945016;--sand:#fff2d9;--mono:ui-monospace,"SFMono-Regular",Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--bg);font:15px/1.55 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
body,html{min-width:0}h1,h2,h3,p{margin:0}h1,h2,h3{line-height:1.36}h1{font-size:23px;font-weight:660}h2{font-size:19px}h3{font-size:15px}
button,select,input{font:inherit;color:inherit;min-width:0}button,select,label.check,input[type=checkbox],summary{cursor:pointer}
button,select,input[type=search]{border:1px solid #cbd8d2;background:var(--panel);border-radius:8px;padding:7px 12px;line-height:1.4;min-height:37px;font-size:14px}
button{display:inline-flex;align-items:center;justify-content:center;gap:7px;font-weight:570}
button:hover:not(:disabled),select:hover{border-color:var(--accent);color:var(--accent);background:#f4faf6}
button:disabled{opacity:.47;cursor:default}button.primary{background:var(--accent);border-color:var(--accent);color:white}
button.primary:hover:not(:disabled){background:var(--deep);color:white}button.plain{border-color:transparent;background:transparent;color:var(--accent)}
button.compact{min-height:31px;padding:5px 9px;font-size:13px}input[type=checkbox]{width:17px;height:17px;flex:none;margin:1px 0;accent-color:var(--accent)}
:focus-visible{outline:3px solid #5fb39d;outline-offset:2px}
[hidden]{display:none!important}.break{overflow-wrap:anywhere;word-break:break-word}
header{background:#103c36;color:#fff}.wrap{width:min(1500px,100% - 54px);margin:0 auto}
.bar,.row,.actions,.nav,.filters,.controls,.where,.topline,.brand{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.bar,.row,.topline{justify-content:space-between}.bar{padding:21px 0 20px;gap:14px}
.brand{flex-wrap:nowrap;min-width:0;gap:14px}.symbol{width:44px;height:44px;flex:none;display:grid;place-items:center;border:1px solid #65a499;border-radius:12px;background:#1d5148}
.symbol svg{width:30px;height:30px}#totals{font-size:13px;color:#c5e1d8;margin-top:5px}#device{font-size:13px;color:#d9eee9;max-width:320px;overflow-wrap:anywhere}
header button{border-color:#46736a;background:#184c43;color:#f4fff9}
header button:hover:not(:disabled){background:#235e53;color:#fff;border-color:#8ac4b5}
header .export{background:#b8f0c9;border-color:#b8f0c9;color:#103931}
header .export:hover:not(:disabled){background:#d4f8de;color:#103931}
.tools{background:var(--panel);border-bottom:1px solid var(--line)}
.controls{padding:14px 0}.controls .search{flex:1 1 330px;position:relative}.search input{width:100%;padding-left:38px;min-height:41px;font-size:15px;background:#f6f8f6}
.search svg{position:absolute;left:12px;top:12px;height:18px;width:18px;stroke:#59706a;fill:none;stroke-width:2}
.filters{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px 12px;padding-bottom:16px}
.filters label:last-child{grid-column:span 2}
.saved{margin-top:5px;font-size:12px;color:var(--muted);min-width:0}
.saved .value{font-size:12px;color:var(--muted);margin-top:4px}
.value.unknown{font-family:inherit;color:var(--warn);font-size:13px}.tag.wire{background:#d9eeff;color:#225381}
.param>.record{min-width:0}.record .value{overflow-wrap:anywhere}.flow .meta.break{max-width:100%}
.param .kind{display:block;margin:3px 0}.diffcell .tag{margin-top:4px}
.source-detail{font-size:13px;color:var(--muted);margin-top:5px}
.filters label,.pick label{font-size:12px;font-weight:550;color:var(--muted);min-width:0}select{display:block;max-width:100%;width:100%;overflow:hidden;text-overflow:ellipsis}
.filters select,.pick select{margin-top:4px;color:var(--ink);font-weight:460}
.nav{gap:3px;background:#edf2ef;border-radius:9px;padding:3px;flex-wrap:nowrap}
.nav button{background:none;border:1px solid transparent;color:var(--muted);min-height:34px;padding:6px 14px}
.nav button[aria-pressed=true]{background:white;border:1px solid #dae6df;color:var(--accent);box-shadow:0 1px 2px #20352d10}
#filtersBtn[aria-expanded=true]{background:var(--tint);border-color:#b9dacc;color:var(--accent)}
#related{margin:0 0 12px;color:var(--deep);font-size:14px}
.workspace{display:grid;grid-template-columns:minmax(245px,26%) minmax(0,1fr);align-items:start;gap:18px;margin:18px 0}
.panel{min-width:0;background:var(--panel);border:1px solid var(--line);border-radius:13px;overflow:hidden}
aside{position:sticky;top:12px}
.railhead{padding:14px 15px 12px;border-bottom:1px solid var(--line)}#counts,.help,.muted{font-size:13px;color:var(--muted);line-height:1.6}#counts{margin-top:4px}
#list{max-height:calc(100vh - 318px);max-height:clamp(310px,100dvh - 318px,1160px);overflow:auto;overscroll-behavior:contain}
.flow{width:100%;align-items:flex-start;flex-direction:column;justify-content:flex-start;text-align:left;padding:13px 15px;gap:6px;border:0;border-bottom:1px solid #e8eeea;border-radius:0;font-weight:450}
.flow:last-child{border-bottom:0}.flow[aria-current=true]{background:#ecf7f1;box-shadow:inset 4px 0 var(--accent)}.flow[aria-current=true] strong{color:var(--deep)}
.flow strong{font-size:14px;line-height:1.5;overflow-wrap:anywhere;font-weight:610;max-width:100%}
.flow .row{width:100%;gap:6px}.flow .meta{font-size:12px;color:var(--muted);display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.tag,.id,.kind{display:inline-block;padding:3px 7px;border-radius:5px;font-size:12px;font-weight:540;line-height:1.5;overflow-wrap:anywhere;max-width:100%}
.tag,.id{color:#455b57;background:var(--light)}.id{font-family:var(--mono);white-space:normal}.tag.on{color:var(--accent);background:var(--tint)}.tag.flag{color:var(--warn);background:var(--sand)}.tag.pic{color:#4e568d;background:#edf0ff}.tag.audio{color:#84456b;background:#faebf5}
.kind{font-size:12px;font-weight:430;color:var(--muted);background:transparent;padding:0}
#titlearea{padding:19px 20px 15px;border-bottom:1px solid var(--line)}
.where{font-size:13px;color:var(--muted);margin:8px 0;gap:7px}#titlearea .row{align-items:flex-start}
#titlearea h2{overflow-wrap:anywhere;flex:1 1 240px}details.digest{font-size:12px;color:var(--muted);margin-top:5px}
.digest code{overflow-wrap:anywhere;display:block;padding:5px 0}
.pick{display:grid;align-items:end;grid-template-columns:minmax(0,1fr) max-content minmax(0,1fr);gap:10px;margin-bottom:11px}
.pick select{font-size:14px}.side{font-size:12px;letter-spacing:.02em;padding:2px 6px;border-radius:5px;background:#dbeee8;color:#115346}
.side.b{background:#e6eaf9;color:#34477d}
#viewbar{padding:10px 18px;background:#fbfcfb;border-bottom:1px solid var(--line)}
#viewbar .row{gap:7px}#viewbar .actions{gap:6px}
.check{display:inline-flex;align-items:center;gap:6px;font-size:13px;padding:4px}
#content{min-width:0}#nodes{padding:0 18px}
.node{border-bottom:1px solid var(--line);padding:14px 0}.node:last-child{border-bottom:0}
.nodehead{display:flex;align-items:flex-start;gap:12px;justify-content:space-between}
.nodehead strong,.comparehead strong{font:630 14px/1.5 var(--mono);color:#173e36;overflow-wrap:anywhere}
.nodehead button{flex:none}.nodehead .where{margin:5px 0 0;font-size:12px;gap:5px}
.ports{padding:6px 0;color:var(--muted);font-size:13px;overflow-wrap:anywhere}
.node .help{margin:7px 0 0}
.param,.diff{display:grid;align-items:flex-start;gap:12px;padding:10px 12px;background:#f6f8f6;border-bottom:1px solid #e1e8e5}
.param{grid-template-columns:20px minmax(112px,27%) minmax(0,1fr) 50px}
.param:last-child,.diff:last-child{border:0}.paramlist{border:1px solid #e4ebe6;border-radius:8px;overflow:hidden;margin-top:10px}
.key{font:500 13px/1.6 var(--mono);overflow-wrap:anywhere;min-width:0}
.value{font:430 13px/1.63 var(--mono);white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;min-width:0;max-height:15em;overflow:auto;color:#132d2a}
.value.bool,.value.num{color:#075e57}button.copy{font-size:12px;min-height:26px;border:1px solid #dce6e1;padding:2px 7px;background:white}
.diff,.comparehead{grid-template-columns:minmax(95px,20%) repeat(2,minmax(0,1fr))}
.comparehead{display:grid;gap:12px;padding:10px 12px;background:#f5f8f6;font-size:12px;color:var(--muted)}
.diff{background:white}.diff.changed{background:#fffcf1}.diffcell{display:flex;align-items:flex-start;gap:7px;min-width:0}
.diffcell .value{flex:1}.diffcell .kind{font-size:11px}.diffcell>div{flex:1;min-width:0}
.diffcell input{margin-top:3px}.comparehead>div{overflow-wrap:anywhere;min-width:0}
.empty{color:var(--muted);text-align:center;padding:31px 15px;font-size:14px;overflow-wrap:anywhere}
#pager{padding:14px 18px;border-top:1px solid var(--line);justify-content:center}#pageinfo{color:var(--muted);font-size:13px}
footer{padding:2px 0 24px;font-size:12px;color:var(--muted)}
dialog{width:min(730px,94vw);max-height:84vh;border:1px solid var(--line);padding:0;border-radius:14px;color:var(--ink);box-shadow:0 18px 80px #10292229}
dialog::backdrop{background:#12282155}dialog .topline{position:sticky;top:0;padding:14px 18px;background:white;border-bottom:1px solid var(--line)}
#modalBody{padding:14px 18px;overflow-wrap:anywhere}
#modalBody .row{padding:8px 0;border-bottom:1px solid var(--line);align-items:flex-start}#modalBody .row>div{min-width:0;flex:1}
#modalBody .value{max-height:180px;font-size:13px}#modalBody h3{font-size:14px;margin:8px 0}
#toast{position:fixed;z-index:8;bottom:24px;left:50%;transform:translateX(-50%);padding:10px 16px;border-radius:9px;color:white;background:#16473d;font-size:14px;box-shadow:0 6px 18px #0002;text-align:center}
@media(max-width:1050px){.wrap{width:calc(100% - 32px)}.filters{grid-template-columns:repeat(4,minmax(0,1fr))}.workspace{grid-template-columns:245px minmax(0,1fr);gap:12px}.bar{padding:17px 0}#device{max-width:220px}.actions{gap:6px}.tools .controls{gap:7px}}
@media(max-width:800px){
 .wrap{width:calc(100% - 24px)}.workspace{grid-template-columns:minmax(0,1fr);gap:11px;margin-top:12px}
 aside{position:static}#list{max-height:206px}.railhead{padding:10px 12px}#counts{margin-top:2px}
 .flow{padding:9px 12px;gap:4px}.flow strong{font-size:14px}.flow .meta{font-size:12px}
 .controls .search{flex-basis:100%}.controls{padding:11px 0}.filters{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.filters label:last-child{grid-column:1/-1}
 .bar{gap:10px;padding:15px 0}.brand{gap:10px}h1{font-size:20px}#totals{font-size:12px}
 #device{max-width:100%;width:100%;overflow-wrap:anywhere}
 header .actions{width:100%;gap:7px}header button{flex:1;white-space:nowrap}
 button{font-size:13px;min-height:36px;padding:6px 10px}.nav button{padding:6px 11px}
 h2{font-size:17px}#titlearea{padding:15px 13px 11px}#nodes{padding:0 11px}.node{padding:12px 0}
 #viewbar{padding:9px 10px}.param,.diff,.comparehead{gap:7px;padding:9px 8px}
 .param{grid-template-columns:19px minmax(0,1fr) 45px}.param .record{grid-column:2/-1}.param button.copy{grid-column:3;grid-row:1}
 .comparehead,.diff{grid-template-columns:repeat(2,minmax(0,1fr))}.diff>.key,.comparehead>strong{grid-column:1/-1}
 .diffcell{gap:5px;flex-direction:column}.value,.key{font-size:12px}.nodehead{gap:6px}
 .pick{grid-template-columns:1fr max-content 1fr;gap:5px}.pick select{font-size:13px}
 .pick select,.filters select,input[type=search]{font-size:16px}.pick label{min-width:0}
 .tag{font-size:11.5px}.where{gap:5px}.help{font-size:12px}
 .nodehead strong{font-size:13px}.nodehead button{font-size:12px}
}
@media(max-width:400px){.symbol{display:none}.nav button{padding:6px 8px}.controls .plain{padding:5px 6px}header button{padding:5px 7px}.param{gap:5px}.filters{grid-template-columns:1fr 1fr}.nodehead{flex-wrap:wrap}.pick{grid-template-columns:1fr max-content 1fr}}
</style>
</head>
<body>
<header>
 <div class="wrap bar">
  <div class="brand">
   <div class="symbol" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none" stroke="#c3f1dc" stroke-width="1.7"><rect x="3" y="4" width="9" height="8" rx="2"/><rect x="20" y="19" width="9" height="8" rx="2"/><path d="M12 8h8q4 0 4 4v7M20 23H9q-2 0-2-2V12"/><circle cx="16" cy="8" r="1" fill="#c3f1dc"/></svg></div>
   <div><h1>工作流参数浏览器</h1><p id="totals"></p></div>
  </div>
  <div id="device" hidden></div>
  <div class="actions">
   <button id="meta">采集信息</button><button id="selected">已选 0</button>
   <button id="export" class="export" disabled>导出 CSV</button>
  </div>
 </div>
</header>
<section class="tools">
 <div class="wrap">
  <div class="controls">
   <label class="search"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/></svg>
    <input type="search" id="q" autocomplete="off" placeholder="搜索工作流、节点、参数名或值" aria-label="搜索工作流、节点、参数名或值"></label>
   <button id="filtersBtn" aria-controls="filters" aria-expanded="true">筛选</button>
   <button id="reset" class="plain">重置</button>
   <div class="nav"><button id="browse" aria-pressed="true">参数浏览</button><button id="compare" aria-pressed="false">并排对照</button></div>
  </div>
  <div id="filters" class="filters">
   <label>来源<select id="source"></select></label>
   <label>原始类别<select id="group"></select></label>
   <label>媒体类型<select id="media"></select></label>
   <label>模型标记<select id="family"></select></label>
   <label>解析状态<select id="status"></select></label>
   <label>节点注册表<select id="registration"></select></label>
   <label>节点模式<select id="mode"></select></label>
   <label>节点路径<select id="reach"></select></label>
   <label>字段映射<select id="mapping"></select></label>
   <label>参数来源<select id="basis"></select></label>
   <label>节点类型<select id="type"></select></label>
  </div>
  <div id="related" hidden></div>
 </div>
</section>
<main class="wrap">
 <div class="workspace">
  <aside class="panel">
   <div class="railhead">
    <div class="row"><h3>工作流</h3><button class="plain compact" id="toggleList" aria-expanded="true" aria-controls="list">收起列表</button></div>
    <div id="counts" aria-live="polite"></div>
   </div>
   <div id="list" aria-label="工作流列表"></div>
  </aside>
  <section class="panel" id="content">
   <div id="titlearea"></div>
   <div id="viewbar">
    <div class="row">
     <div class="actions">
      <label class="check"><input type="checkbox" id="major">常用参数</label>
      <label class="check" id="onlyDiffLabel" hidden><input type="checkbox" id="onlyDiff" checked>差异与未解析</label>
      <button class="compact" id="pickPage">勾选本页</button>
      <button class="compact" id="pickView" hidden>勾选跨页参数</button><button class="compact plain" id="clear">取消全部</button>
     </div>
     <span class="muted" id="viewInfo"></span>
    </div>
   </div>
   <div id="nodes"></div>
   <div class="actions" id="pager" hidden><button id="prev">上一页</button><span id="pageinfo"></span><button id="next">下一页</button></div>
  </section>
 </div>
 <footer>媒体类型和 H3 标记根据名称与节点推断。解析状态、节点模式和路径均取自快照，不能证明模型已安装或任务已完成。仅展示快照保留的参数。</footer>
</main>
<dialog id="dialog"><div class="topline"><h2 id="dialogTitle"></h2><button id="close">关闭</button></div><div id="modalBody"></div></dialog>
<div role="status" id="toast" hidden></div>
<noscript>请允许本地 JavaScript 运行，以查看已内嵌的工作流参数快照。</noscript>
<script type="application/json" id="snapshot">@@SNAPSHOT@@</script>
<script>
"use strict";
const $=id=>document.getElementById(id), snap=JSON.parse($("snapshot").textContent);
$("snapshot").remove();
const flows=snap.workflows, registry=[], byType=new Map(), selected=new Set();
const esc=v=>String(v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const norm=s=>String(s).normalize("NFKC").toLowerCase(), count=n=>n.toLocaleString("zh-CN");
const reaches=new Map([["output","输出路径"],["branch","分支"],["unknown","未知"]]);
const modes=new Map([["0","常规"],["1","事件"],["2","禁用"],["3","触发"],["4","旁路"]]);
const modeName=m=>modes.has(m)?m+" · "+modes.get(m):m;
const sources=new Map([["1","原生 ComfyUI"],["2","快捷 API"]]);
const mappings=new Map([["runtime","节点定义"],["graph","画布字段"],["graph-extra","画布扩展字段"],["api","API 输入"],["named","具名控件"],["indexed","控件序号"],["none","无映射"]]);
const bases=new Map([["constant","直连常数"],["upstream","上游值未解析"],["field","控件记录"],["api","API 记录"],["indexed","按序号记录"]]);
const reachName=r=>reaches.get(r)||r;
const sourceName=s=>sources.get(s)||s;
const mappingName=m=>mappings.has(m)?m+" · "+mappings.get(m):m;
const reg=n=>n.registered===true?"已匹配":n.registered===false?"未匹配":"未记录";
const explain=p=>bases.get(p.basis)||"字段记录";
const family=f=>f.h3?"H3":"无 H3 标记";
const filterKeys=["source","group","media","family","status","registration","mode","reach","mapping","basis","type"], perPage=24;
const statuses=flows.filter(f=>f.status==="ok").length;
let nodeTotal=0,rawTotal=0,constTotal=0,unresolvedTotal=0;
for(const [i,f] of flows.entries()){
 f.idx=i;f.head=norm([f.id,f.name,f.group,f.media,f.status,f.sha256,family(f),sourceName(f.source),f.format].join(" "));
 f.nparams=0;f.raw=0;f.constants=0;f.unresolved=0;
 const ord=new Map();
 for(const [j,n] of f.nodes.entries()){
  n.idx=j;nodeTotal++;
  if(!byType.has(n.type))byType.set(n.type,new Set());
  byType.get(n.type).add(i);
  n.ord=(ord.get(n.type)||0)+1;ord.set(n.type,n.ord);
  n.pair=JSON.stringify([n.type,n.ord]);
  n.params=n.params.map(([key,kind,value,linked,major,basis,storedKind,storedValue])=>{
   if(basis!=="constant"||storedKind!==null){f.raw++;rawTotal++}
   if(basis==="constant"){f.constants++;constTotal++}
   if(basis==="upstream"){f.unresolved++;unresolvedTotal++}
   const item={key,kind,value,linked,major,basis,storedKind,storedValue,n,f,id:registry.length};
   registry.push(item);f.nparams++;return item;
  });
  n.index=norm([n.type,n.id,n.scope,n.module,modeName(n.mode),reachName(n.reach),mappingName(n.mapping),reg(n),...n.links,
                ...n.params.flatMap(p=>[p.key,p.value,p.storedValue,explain(p)])].join(" "));
 }
}
const allNodes=flows.flatMap(f=>f.nodes);
$("totals").textContent=[count(flows.length)+" 份工作流",count(nodeTotal)+" 个节点",count(rawTotal)+" 项原始字段",count(constTotal)+" 项直连常数"].join(" · ");
if(snap.device){$("device").textContent=snap.device;$("device").hidden=false}
$("compare").disabled=flows.length<2;
function fill(key,values,display=s=>s){
 const box=$(key);
 const tally=new Map();
 for(const v of values)tally.set(v,(tally.get(v)||0)+1);
 box.add(new Option("全部",""));
 const keys=[...tally.keys()].sort((a,b)=>a.localeCompare(b,"zh-CN",{numeric:true}));
 for(const v of keys){
  const label=key==="type"?v+" · "+byType.get(v).size+" 份":display(v)+" · "+tally.get(v);
  box.add(new Option(label,v));
 }
}
for(const key of ["group","media","status"])fill(key,flows.map(f=>f[key]));
fill("source",flows.map(f=>f.source),sourceName);
fill("registration",allNodes.map(reg));
fill("mapping",allNodes.map(n=>n.mapping),mappingName);
fill("basis",registry.map(p=>p.basis),key=>bases.get(key));
fill("family",flows.map(family));
fill("mode",allNodes.map(n=>n.mode),modeName);
fill("reach",allNodes.map(n=>n.reach),reachName);
fill("type",byType.keys());
const small=matchMedia("(max-width:800px)");
function toggleFilters(show){
 $("filters").hidden=!show;
 $("filtersBtn").setAttribute("aria-expanded",String(show));
}
function toggleList(show){
 $("list").hidden=!show;
 $("toggleList").setAttribute("aria-expanded",String(show));
 $("toggleList").textContent=show?"收起列表":"展开列表";
}
toggleFilters(!small.matches);
let current=flows.find(f=>f.nparams>0)?.idx??(flows.length?0:-1),a=-1,b=-1,compare=false,page=0,matches=[],visible=[],across=[],restore=null;
let timer;
function toast(msg){
 clearTimeout(timer);$("toast").textContent=msg;$("toast").hidden=false;
 timer=setTimeout(()=>$("toast").hidden=true,2500);
}
function filters(){return Object.fromEntries(["q",...filterKeys].map(k=>[k,$(k).value]))}
function applyFilters(values){
 for(const k of ["q",...filterKeys])$(k).value=values[k]||"";
}
function matching(s){
 const tokens=norm(s.q).trim().split(/\s+/).filter(Boolean);
 const result=[];
 for(const f of flows){
  if((s.source&&s.source!==f.source)||(s.group&&s.group!==f.group)||(s.media&&s.media!==f.media)||(s.status&&s.status!==f.status)||
     (s.family&&s.family!==family(f)))continue;
  const keys=tokens.filter(word=>!f.head.includes(word));
  const required=keys.length||s.mode||s.reach||s.type||s.mapping||s.registration||s.basis;
  const nodes=required?f.nodes.filter(n=>
   (!s.mode||n.mode===s.mode)&&(!s.type||n.type===s.type)&&(!s.reach||n.reach===s.reach)&&
   (!s.mapping||n.mapping===s.mapping)&&(!s.registration||reg(n)===s.registration)&&
   (!s.basis||n.params.some(p=>p.basis===s.basis))&&keys.every(k=>n.index.includes(k))):f.nodes;
  if(!required||nodes.length)result.push({f,nodes});
 }
 return result;
}
function tag(label,style=""){return '<span class="tag '+style+'">'+esc(label)+'</span>'}
function badge(f){
 return (f.h3?tag("H3","on"):"")+tag(f.media,f.media==="图片"?"pic":f.media==="音频"?"audio":"");
}
function list(){
 let total=0;
 const entries=matches.map(({f,nodes})=>{
  total+=nodes.length;
  const chosen=compare?b===f.idx:current===f.idx;
  const mark=f.idx===a?'<span class="side">A</span>':compare&&f.idx===b?'<span class="side b">B</span>':"";
  return '<button type="button" class="flow" data-flow="'+f.idx+'" aria-current="'+chosen+'">'+
    '<span class="row"><span class="meta"><span class="id">'+esc(f.id)+'</span>'+mark+'</span>'+
    '<span class="meta">'+badge(f)+'</span></span><strong>'+esc(f.name)+'</strong>'+
    '<span class="meta break">'+esc(sourceName(f.source))+' · '+esc(f.group)+' · '+nodes.length+(nodes.length!==f.nodes.length?'/'+f.nodes.length:'')+' 节点'+
    (f.status!=="ok"?tag(f.status,"flag"):"")+'</span></button>';
 }).join("");
 $("counts").textContent=count(matches.length)+" / "+count(flows.length)+" 份 · "+count(total)+" 节点"+(compare?" · 点选替换 B":"");
 $("list").innerHTML=entries||'<div class="empty">没有符合条件的工作流。</div>';
}
function sourceRef(n){
 return n?esc(n.scope)+" · #"+esc(n.id):"未匹配";
}
function connected(n){
 return n.links.length?'<div class="ports">连线输入　'+esc(n.links.join("、"))+'</div>':"";
}
function relation(n){
 return '<button class="compact" data-same="'+n.idx+'" title="在所有工作流中查找这种节点">同类节点 · '+byType.get(n.type).size+' 份</button>';
}
function box(p,who=""){
 visible.push(p.id);
 return '<input type="checkbox" data-param="'+p.id+'" aria-label="选择 '+esc(who+p.f.id+' '+p.n.type+' '+p.key)+'"'+(selected.has(p.id)?" checked":"")+'>';
}
function val(p){
 const label=p.value===""?"（空字符串）":esc(p.value);
 const cls=p.kind==="整数"||p.kind==="小数"?" num":p.kind==="布尔"?" bool":"";
 const body=p.basis==="upstream"?'<div class="value unknown">上游值未解析</div>':'<div class="value'+cls+'">'+label+'</div>';
 const saved=p.storedKind===null?"":'<details class="saved"><summary>查看原控件值（已连线）</summary>'+
  '<div class="value">'+(p.storedValue===""?"（空字符串）":esc(p.storedValue))+'</div><span class="kind">'+esc(p.storedKind)+'</span></details>';
 return '<div class="record">'+body+saved+'</div>';
}
function kind(p){
 const role=p.basis==="constant"?tag("直连常数","wire"):p.basis==="upstream"?tag("上游连线","flag"):
  p.basis==="indexed"?tag("按序号记录","flag"):"";
 return role+'<span class="kind">'+esc(p.kind||"未知")+'</span>';
}
function metadata(n){
 return tag(mappingName(n.mapping),n.mapping==="indexed"?"flag":"")+tag("注册表 "+reg(n));
}
function nodeHTML({n,params}){
 const rows=params.map(p=>'<div class="param">'+box(p)+'<div><div class="key">'+esc(p.key)+'</div>'+kind(p)+'</div>'+
       val(p)+(p.basis==="upstream"?"":'<button class="copy" data-copy="'+p.id+'">复制</button>')+'</div>').join("");
 return '<article class="node"><div class="nodehead"><div class="break"><strong>'+esc(n.type)+'</strong>'+
   '<div class="where">'+sourceRef(n)+tag(modeName(n.mode),n.mode==='0'?'':'flag')+tag(reachName(n.reach))+metadata(n)+
   (n.module?'<span class="break">'+esc(n.module)+'</span>':'')+'</div></div>'+relation(n)+'</div>'+
   connected(n)+(rows?'<div class="paramlist">'+rows+'</div>':'<p class="help">此节点没有保留可查看的参数。</p>')+'</article>';
}
function detailTitle(f){
 if(!f)return "";
 return '<div class="row"><h2>'+esc(f.name)+'</h2><div class="actions">'+
  '<button class="compact" id="pin"'+(flows.length<2?' disabled':'')+'>'+(a===f.idx?'取消固定 A':'固定为 A')+'</button>'+
  '<button class="compact primary" id="pair"'+(flows.length<2?' disabled':'')+'>'+(a>=0&&a!==f.idx?"与 A 对照":"选另一份对照")+'</button></div></div>'+
  '<div class="where"><span class="id">'+esc(f.id)+'</span>'+tag(sourceName(f.source)+" · "+f.format)+
  '<span class="break">'+esc(f.group)+'</span>'+badge(f)+
  tag("状态 "+f.status,f.status==="ok"?"":"flag")+count(f.nodes.length)+' 个节点 · '+count(f.raw)+' 个原始字段 · '+f.constants+' 个直连常数</div>'+
  (f.sha256?'<details class="digest"><summary>文件 SHA-256</summary><code>'+esc(f.sha256)+'</code></details>':'')+
  '<p class="help">同名输入已连线时，优先显示直连常数。其余连线标为未解析，原控件值可展开核对。节点模式和路径仍需结合画布确认。</p>';
}
function pairOptions(index){
 return flows.map(f=>'<option value="'+f.idx+'"'+(f.idx===index?' selected':'')+'>'+esc(f.id+" · "+sourceName(f.source)+" · "+f.name)+'</option>').join("");
}
function compareTitle(){
 return '<div class="pick"><label><span class="side">A</span> 对照基准<select id="left" aria-label="对照基准 A">'+pairOptions(a)+
   '</select></label><button id="swap" title="交换对照工作流" aria-label="交换对照工作流">⇄</button>'+
   '<label><span class="side b">B</span> 对照对象<select id="right" aria-label="对照对象 B">'+pairOptions(b)+'</select></label></div>'+
   '<p class="help break">A　'+esc(sourceName(flows[a].source)+" · "+flows[a].name)+'　·　B　'+esc(sourceName(flows[b].source)+" · "+flows[b].name)+'</p>'+
   '<p class="help">按节点类型与原始顺序配对。同名连线只比对直连常数，未解析项单列。顶部筛选只缩小候选列表。</p>'+
   ([a,b].some(i=>flows[i].status!=="ok")?'<p class="help">'+tag('至少一份状态不是 ok，请留意记录缺失','flag')+'</p>':'');
}
function alignment(left,right,major,diffs){
 const signatures=new Map();
 for(const [slot,flow] of [left,right].entries())for(const n of flow.nodes){
  if(!signatures.has(n.pair))signatures.set(n.pair,[null,null]);
  signatures.get(n.pair)[slot]=n;
 }
 const groups=[];
 for(const [x,y] of signatures.values()){
  let changed=!x||!y||x.mode!==y.mode||x.reach!==y.reach||x.module!==y.module||JSON.stringify(x.links)!==JSON.stringify(y.links);
  const keys=new Map();
  for(const [side,n] of [x,y].entries())if(n)for(const p of n.params){
   if(major&&!p.major)continue;
   if(!keys.has(p.key))keys.set(p.key,[null,null]);
   keys.get(p.key)[side]=p;
  }
  const lines=[];
  for(const [key,[l,r]] of keys){
   const reason=!l?"仅 B":!r?"仅 A":(l.basis==="upstream"||r.basis==="upstream")?"有未解析项":
    l.value!==r.value||l.kind!==r.kind?"值或类型不同":
    l.linked!==r.linked||(l.basis==="constant")!==(r.basis==="constant")?"来源不同":
    l.storedValue!==r.storedValue||l.storedKind!==r.storedKind?"常数相同，原控件不同":"";
   if(!diffs||reason)lines.push({key,l,r,different:Boolean(reason),reason});
  }
  if((major&&!keys.size)||(diffs&&!changed&&!lines.length))continue;
  groups.push({x,y,lines,changed,important:lines.some(k=>(k.l||k.r).major)});
 }
 return groups.sort((x,y)=>Number(y.important)-Number(x.important));
}
function cell(p,label){
 if(!p)return '<div class="muted">未记录</div>';
 return '<div class="diffcell">'+box(p,label)+'<div>'+val(p)+kind(p)+'</div></div>';
}
function compHeader(n,label){
 return '<div><b class="side '+(label==="B"?"b":"")+'">'+label+'</b> '+sourceRef(n)+
  (n?'<div>'+esc(modeName(n.mode))+' · '+esc(reachName(n.reach))+'</div>'+
  '<div>'+metadata(n)+'</div>'+(n.module?'<div>'+esc(n.module)+'</div>':'')+connected(n):'')+'</div>';
}
function compareHTML({x,y,lines,changed}){
 const ref=x||y;
 return '<article class="node"><div class="paramlist"><div class="comparehead"><strong>'+esc(ref.type)+' · '+ref.ord+
  (changed?'<br>'+tag(x&&y?"属性不同":x?"仅 A":"仅 B","flag"):"")+'</strong>'+compHeader(x,"A")+compHeader(y,"B")+'</div>'+
  lines.map(({key,l,r,different,reason})=>'<div class="diff'+(different?' changed':'')+'"><div class="key">'+esc(key)+
   (different?'<br>'+tag(reason,'flag'):'')+'</div>'+cell(l,"A ")+cell(r,"B ")+'</div>').join("")+
  (lines.length?"":'<div class="empty">没有符合条件的参数值，节点属性见上方。</div>')+'</div></article>';
}
function drawPanel(){
 const major=$("major").checked,diffs=$("onlyDiff").checked;
 const hit=matches.find(m=>m.f.idx===current);
 $("browse").setAttribute("aria-pressed",String(!compare));$("compare").setAttribute("aria-pressed",String(compare));
 $("onlyDiffLabel").hidden=!compare;
 $("titlearea").hidden=!compare&&!hit;
 $("titlearea").innerHTML=compare?compareTitle():detailTitle(hit?.f);
 const groups=compare?alignment(flows[a],flows[b],major,diffs):
  (hit?.nodes||[]).map(n=>({n,params:n.params.filter(p=>(!major||p.major)&&(!$("basis").value||p.basis===$("basis").value))}))
   .filter(g=>!major||g.params.length);
 const max=Math.max(1,Math.ceil(groups.length/perPage));
 across=max<=1?[]:groups.flatMap(g=>compare?
  g.lines.flatMap(({l,r})=>[l?.id,r?.id].filter(x=>x!==undefined)):g.params.map(p=>p.id));
 page=Math.min(Math.max(0,page),max-1);
 visible=[];
 let empty="没有符合条件的记录，请调整筛选。";
 if(!flows.length)empty="此快照没有工作流。";
 else if(!compare&&hit&&!hit.f.nodes.length)empty="这份工作流没有节点记录。请查看上方解析状态。";
 else if(major)empty="未找到匹配的常用参数，取消“常用参数”可浏览全部记录。";
 else if(compare&&diffs)empty="两边没有可见差异。取消“差异与未解析”可查看全部节点。";
 $("nodes").innerHTML=groups.slice(page*perPage,(page+1)*perPage).map(compare?compareHTML:nodeHTML).join("")||
    '<div class="empty">'+esc(empty)+'</div>';
 $("viewInfo").textContent=(compare?"节点组 ":"节点 ")+count(groups.length)+" · 本页 "+count(visible.length)+" 项参数";
 $("pager").hidden=max<=1;$("pageinfo").textContent=(page+1)+" / "+max+" 页";
 $("prev").disabled=page===0;$("next").disabled=page+1===max;
 updateSelected();
}
function updateSelected(){
 $("selected").textContent="已选 "+count(selected.size);
 $("export").disabled=$("clear").disabled=!selected.size;
 $("pickPage").disabled=!visible.length;
 $("pickView").hidden=!across.length;
 $("pickView").textContent=(across.every(id=>selected.has(id))?"取消跨页":"勾选跨页")+" · "+count(across.length)+" 项";
 $("pickView").title=compare?"当前对照的全部匹配项":"当前工作流的全部匹配项";
 $("pickPage").textContent=visible.length&&visible.every(x=>selected.has(x))?"取消本页":"勾选本页";
 document.querySelectorAll("[data-param]").forEach(n=>{n.checked=selected.has(Number(n.dataset.param))});
}
function draw(resetPage=true){
 if(resetPage)page=0;
 const s=filters();
 matches=matching(s);
 if(!matches.some(m=>m.f.idx===current))current=matches[0]?.f.idx??-1;
 const used=filterKeys.filter(k=>s[k]).length;
 $("filtersBtn").textContent="筛选"+(used?" · "+used:"");
 $("related").hidden=!restore;
 $("related").innerHTML=restore?'正在查看所有工作流的同类节点　<button class="plain compact" id="backFilter">返回此前筛选</button>':"";
 list();drawPanel();
}
function showCompare(){
 if(flows.length<2)return;
 if(a<0)a=current>=0?current:0;
 if(current>=0&&current!==a)b=current;
 if(b<0||b===a)b=matches.find(m=>m.f.idx!==a)?.f.idx??flows.find(f=>f.idx!==a).idx;
 compare=true;draw();
}
function crossType(idx){
 const name=flows[current]?.nodes[idx]?.type;
 if(!name)return;
 if(!restore)restore={filters:filters(),current,major:$("major").checked};
 applyFilters({type:name});$("major").checked=false;
 toggleFilters(true);toggleList(true);draw();$("list").scrollTop=0;
 $("related").scrollIntoView({block:"nearest"});
}
function csvField(value,numeric=false){
 let s=String(value);
 if((!numeric&&/^[\s\u0000-\u001f]*[=+@＝＋－＠\-]/u.test(s))||/^[\r\n\t]/.test(s)||/^[+-]?\d{16,}$/.test(s))s="'"+s;
 return '"'+s.replaceAll('"','""')+'"';
}
function csvText(){
 const head=["工作流编号","工作流名称","原始类别","媒体推断","模型标记","解析状态","工作流 SHA-256",
             "作用域","节点编号","节点类型","节点模式","路径","模块","参数名","值类型","主栏值","有同名连线","节点已连线输入",
             "来源编号","来源","文件格式","字段映射","注册表匹配","参数来源","直连常数","已连线原控件类型","已连线原控件值"];
 const rows=[head.map(x=>csvField(x)).join(",")];
 for(const id of [...selected].sort((a,b)=>a-b)){
  const p=registry[id],n=p.n,f=p.f;
  const values=[f.id,f.name,f.group,f.media,family(f),f.status,f.sha256,n.scope,n.id,n.type,n.mode,n.reach,n.module,
                p.key,p.kind,p.value,p.linked?"是":"否",JSON.stringify(n.links),
                f.source,sourceName(f.source),f.format,n.mapping,reg(n),explain(p),
                p.basis==="constant"?p.value:"",p.storedKind??"",p.storedValue??""];
  rows.push(values.map((value,i)=>csvField(value,([15,24].includes(i)&&["整数","小数"].includes(p.kind))||
      (i===26&&["整数","小数"].includes(p.storedKind)))).join(","));
 }
 return "\uFEFF"+rows.join("\r\n")+"\r\n";
}
function exportCSV(){
 if(!selected.size)return;
 const url=URL.createObjectURL(new Blob([csvText()],{type:"text/csv;charset=utf-8"}));
 const a=document.createElement("a");a.href=url;a.download="工作流参数-"+selected.size+"项.csv";
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
function modal(title,body){
 $("dialogTitle").textContent=title;$("modalBody").innerHTML=body;
 if(!$("dialog").open)$("dialog").showModal();
}
function showSelected(){
 const rows=[...selected].sort((a,b)=>a-b).map(id=>{
  const p=registry[id];return '<div class="row"><div class="break"><b>'+esc(p.f.id+" · "+p.n.type+" · "+p.key)+'</b>'+
   '<div class="muted">'+esc(sourceName(p.f.source))+" · "+sourceRef(p.n)+" · "+esc(explain(p))+'</div>'+val(p)+'</div><button class="compact" data-remove="'+id+'">移除</button></div>';
 });
 modal("已选 "+count(selected.size)+" 项",rows.length?
   '<p class="help">已选参数跨工作流、筛选和翻页保留。CSV 将直连常数和已连线原控件值分列。未解析的主栏值留空。公式前缀和超长整数会加文本保护。</p>'+
   '<div class="actions"><button class="primary compact" id="exportModal">导出 CSV</button></div>'+rows.join(""):
   '<p class="help">勾选参数左侧的方框，或使用“勾选本页”。</p>');
}
function showMeta(){
 let body='<p class="help">工作流状态为 ok 的有 '+count(statuses)+' 份，其余 '+count(flows.length-statuses)+' 份。媒体类型和 H3 标记是辅助分类。节点标签取自原文件，可能含子图的分支记录。</p>';
 body+='<p class="help">常用参数按字段名筛选模型、提示词、尺寸、步数、采样器、种子、引导、时长与精度等。runtime 表示按节点定义映射，indexed 仅按序号记录。注册表未匹配也可能来自子图或前端注释，不能直接断言缺少插件。</p>';
 body+='<p class="help">原始字段与直连常数可能同名，合并后共 '+count(registry.length)+' 行。已连线且无法定位直连常数的原控件有 '+count(unresolvedTotal)+' 项，只保留原值供核对。</p>';
 body+=snap.meta.length?snap.meta.map(([k,v])=>'<div class="row"><div><b>'+esc(k)+'</b><div class="value">'+esc(v)+'</div></div></div>').join(""):'<p class="empty">快照没有附加采集信息。</p>';
 modal("采集信息",body);
}
async function copy(id,button){
 try{await navigator.clipboard.writeText(registry[id].value);toast("已复制参数值")}
 catch{
  const range=document.createRange(),sel=window.getSelection();
  range.selectNodeContents(button.closest(".param").querySelector(".value"));sel.removeAllRanges();sel.addRange(range);
  toast("已选中显示内容，请手动复制");
 }
}
document.addEventListener("click",e=>{
 const btn=e.target.closest("button");if(!btn||btn.disabled)return;
 const d=btn.dataset;
 if(d.flow!==undefined){
  const idx=Number(d.flow);current=idx;
  if(compare){if(idx===a)[a,b]=[b,a];else b=idx}
  draw();
  if(small.matches){toggleList(false);$("content").scrollIntoView({block:"nearest"})}
  return;
 }
 if(d.copy!==undefined)return copy(Number(d.copy),btn);
 if(d.same!==undefined)return crossType(Number(d.same));
 if(d.remove!==undefined){selected.delete(Number(d.remove));updateSelected();showSelected();return}
 switch(btn.id){
  case "filtersBtn":toggleFilters($("filters").hidden);break;
  case "toggleList":toggleList($("list").hidden);break;
  case "reset":restore=null;applyFilters({});$("major").checked=false;toggleList(true);draw();break;
  case "backFilter":if(restore){applyFilters(restore.filters);current=restore.current;$("major").checked=restore.major;restore=null;draw()}break;
  case "pin":a=a===current?-1:current;b=-1;draw();break;
  case "pair":case "compare":if(!compare)showCompare();break;
  case "browse":if(compare){compare=false;current=b;draw()}break;
  case "swap":[a,b]=[b,a];draw();break;
  case "meta":showMeta();break;
  case "selected":showSelected();break;
  case "close":$("dialog").close();break;
  case "export":case "exportModal":exportCSV();break;
  case "clear":selected.clear();updateSelected();break;
  case "pickPage":case "pickView":{
   const keys=btn.id==="pickPage"?visible:across;
   const all=keys.every(id=>selected.has(id));
   keys.forEach(id=>all?selected.delete(id):selected.add(id));updateSelected();break;
  }
  case "prev":case "next":page+=btn.id==="prev"?-1:1;drawPanel();$("content").scrollIntoView({block:"start"});break;
 }
});
document.addEventListener("change",e=>{
 const node=e.target, id=node.id;
 if(node.dataset.param!==undefined){
  const k=Number(node.dataset.param);
  if(node.checked)selected.add(k);else selected.delete(k);
  updateSelected();return;
 }
 if(id==="left"||id==="right"){
  const k=Number(node.value);
  if(id==="left"){if(k===b)b=a;a=k}else{if(k===a)a=b;b=k}
  draw();return;
 }
 if(id==="major"||id==="onlyDiff"){page=0;drawPanel();return}
 if(filterKeys.includes(id)){toggleList(true);draw();$("list").scrollTop=0}
});
let debounce;
$("q").addEventListener("input",()=>{
 clearTimeout(debounce);
 debounce=setTimeout(()=>{toggleList(true);draw();$("list").scrollTop=0},120);
});
document.addEventListener("keydown",e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"&&!$("dialog").open){e.preventDefault();$("q").focus();$("q").select()}
});
draw();
</script>
</body></html>
'''


def generate(source, target):
    verify(source.is_file(), "请输入本机 JSON 文件路径")
    verify(target.suffix.lower() == ".html" and source.resolve() != target.resolve(), "输出应为独立的 HTML 文件")
    clean = prepare(json.loads(source.read_text(encoding="utf-8-sig")))
    payload = json.dumps(clean, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    page = PAGE.replace("@@SNAPSHOT@@", payload)
    target.write_text(page, encoding="utf-8")
    print(f"{target.name} · 工作流 {len(clean['workflows'])} · {target.stat().st_size:,} 字节")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="已过滤的参数快照 JSON")
    parser.add_argument("-o", "--out", type=Path, default=Path(__file__).resolve().parent / "工作流参数浏览器.html")
    args = parser.parse_args()
    try:
        generate(args.source, args.out)
    except (ValueError, TypeError, OSError) as exc:
        sys.exit(f"生成失败。{exc}")
