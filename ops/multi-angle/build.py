#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright 2027 820m-alt and contributors
"""用本地 JSON 清单生成 MAGI-2 对照片库。媒体和链接相对于输出 HTML。"""
from __future__ import annotations

import argparse
import html
import json
import math
from pathlib import Path
from urllib.parse import unquote, urlsplit


def relative_url(value, field, suffix=None):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 必须是非空相对路径")
    value = value.strip()
    for candidate in (value, unquote(value)):
        parsed = urlsplit(candidate)
        if (parsed.scheme or parsed.netloc or not parsed.path or candidate.startswith(("/", "\\"))
                or "\\" in candidate or any(ord(c) < 32 or ord(c) == 127 for c in candidate)):
            raise ValueError(f"{field} 仅支持相对于输出 HTML 的路径")
    if suffix and not parsed.path.lower().endswith(suffix):
        raise ValueError(f"{field} 需要 {suffix} 文件")
    return value


def read_data(filename):
    data = json.loads(filename.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("clips"), list) or not data["clips"]:
        raise ValueError("请至少提供一个 clips 条目")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError("请提供标题 title")
    if not isinstance(data.get("subtitle", ""), str):
        raise ValueError("subtitle 应为文字")
    result = dict(silent=data.get("silent") is True, title=data["title"].strip(), subtitle=data.get("subtitle", "").strip(), clips=[])
    ids = set()
    for n, clip in enumerate(data["clips"], 1):
        if not isinstance(clip, dict):
            raise ValueError(f"第 {n} 条样片格式错误")
        row = {}
        for key in ("id", "title", "device", "seed", "dimensions", "time", "peak", "prompt", "note"):
            val = clip.get(key)
            if val is None:
                val = ""
            if type(val) not in (int, float, str) or (isinstance(val, float) and not math.isfinite(val)):
                raise ValueError(f"第 {n} 条样片的 {key} 应为文字或数字")
            # Preserve large seed values without JavaScript number rounding.
            row[key] = str(val) if key == "prompt" else str(val).strip()
        if not row["id"] or row["id"] in ids or not row["title"]:
            raise ValueError(f"第 {n} 条样片缺少标题、编号或编号重复")
        ids.add(row["id"])
        row["source"] = relative_url(clip.get("source"), "source", ".mp4")
        for key in ("poster", "workflow", "ref", "image"):
            row[key] = relative_url(clip[key], key, ".webp" if key == "poster" else None) if clip.get(key) else ""
        if clip.get("canvas") is not None:
            graph = clip["canvas"]
            if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list):
                raise ValueError("画布必须是完整的 MAGI-2 Stream UI JSON")
            raw = graph["nodes"]
            if len(raw) != 12 or not all(isinstance(n, dict) and type(n.get("id")) == int for n in raw):
                raise ValueError("请提供标准的 12 节点 Stream UI 画布")
            nodes = {x["id"]: x for x in raw}
            extra = graph.get("extra")
            studio = extra.get("studio") if isinstance(extra,dict) else None
            if not isinstance(studio,dict) or studio.get("edition") != "stream":
                raise ValueError("画布缺少 Stream 元信息")
            sizes = {1:2,2:7,4:4,5:0,8:2,9:0,10:1,11:0,12:1,13:5,14:3,21:1}
            if (nodes.keys()!=sizes.keys() or any(not isinstance(n.get("widgets_values"),list)
                    or len(n["widgets_values"])!=sizes[k] for k,n in nodes.items())):
                raise ValueError("不匹配的节点参数或重复编号")
            if (not isinstance(nodes[21]["widgets_values"][0],str)
                    or nodes[2]["widgets_values"][3:5]!=[896,512]
                    or nodes[4]["widgets_values"]!=[896,512,1,5]):
                raise ValueError("复用仅支持标准 896×512 五秒画布")
            for key, kind in {2:"MAGI2TextEncode",4:"EmptyMAGI2Latent",5:"StudioPreviewEight",
                              8:"RandomNoise",14:"SaveVideo",21:"LoadImage",1:"UNETLoader",
                              9:"SamplerCustomAdvanced",10:"VAELoader",11:"VAEDecode",
                              12:"MAGI2AudioDecode",13:"CreateVideo"}.items():
                node = nodes.get(key, {})
                if node.get("type") != kind or not isinstance(node.get("widgets_values"), list):
                    raise ValueError("画布缺少 " + kind)
            if (not row["image"].endswith("/" + nodes[21]["widgets_values"][0]) or
                    nodes[2]["widgets_values"][0] != row["prompt"] or
                    str(nodes[8]["widgets_values"][0]) != row["seed"]):
                raise ValueError("样片首图、提示词或种子与画布不符")
            row["canvas"] = graph
        result["clips"].append(row)
    return result


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>__PAGE_TITLE__</title>
<style>
:root{--bg:#101214;--panel:#191c1f;--line:#33383d;--fg:#f0f2f4;--muted:#a2abb3;--a:#b9e4ce;--b:#ffce97;--mono:ui-monospace,"SFMono-Regular",Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 system-ui,"PingFang SC","Microsoft YaHei",sans-serif}
button,select,input,a{font:inherit;color:inherit}
button,select,a.link{display:inline-flex;align-items:center;justify-content:center;gap:7px;border:1px solid var(--line);background:transparent;padding:8px 13px;border-radius:8px;cursor:pointer;text-decoration:none;line-height:1.35;font-size:14px}
button:hover:not(:disabled),a.link:hover,select:hover{border-color:#68727b;background:#ffffff08}
button:disabled,select:disabled{opacity:.42;cursor:default}
button:focus-visible,a:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--a);outline-offset:4px}
select{background:#1b1f22;min-width:0}
option{background:var(--panel)}
button svg,a svg,.brand svg{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
[hidden]{display:none!important}
.wrap{width:min(1480px,94vw);margin:auto;padding-bottom:32px}
.mast,.brand,.bar,.head,.choices,.pair,.metafoot,.rows,.actions,.mode,.selectSide,.railtitle{display:flex;align-items:center}
.mast,.head,.bar,.railtitle,.metafoot{justify-content:space-between;gap:18px}
.mast{padding:23px 0 19px;border-bottom:1px solid var(--line);font-size:12px;letter-spacing:.1em;color:var(--muted)}
.brand{gap:11px;font:600 15px var(--mono);letter-spacing:.09em;color:var(--fg)}
.brand svg{width:29px;height:24px;color:var(--a)}
.brand small{font:13px system-ui;color:var(--muted);letter-spacing:.08em}
.head{padding:30px 0 25px;align-items:flex-end}
h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,3.1vw,42px);font-weight:600;line-height:1.2;letter-spacing:-.025em;overflow-wrap:anywhere}
.head p{color:var(--muted);margin-top:9px;max-width:78ch}
.mode,.selectSide{padding:3px;border-radius:10px;background:#080a0c;gap:3px;flex:none}
.mode button,.selectSide button{border-color:transparent;color:var(--muted);font-size:13px;white-space:nowrap}
.mode button[aria-pressed=true],.selectSide button[aria-pressed=true]{color:#101616;background:var(--a)}
.selectSide button[data-side="1"][aria-pressed=true]{background:var(--b)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.single .grid{grid-template-columns:minmax(0,1fr)}
.single .grid>[data-side="1"]{display:none}
.view,.details{--accent:var(--a);min-width:0}
[data-side="1"]{--accent:var(--b)}
.choices{gap:10px;margin:0 0 10px}
.letter{font:600 13px var(--mono);border-radius:6px;background:var(--accent);color:#192122;display:inline-grid;place-items:center;width:27px;height:27px;flex:none}
.choices select{font-size:15px;flex:1;background:var(--panel);max-width:100%;height:40px}
.frame{position:relative;aspect-ratio:16/9;background:#050608;border:1px solid var(--line);overflow:hidden;border-radius:12px;display:flex;justify-content:center;align-items:center}
.single .frame{height:min(65vh,53vw);aspect-ratio:auto}
video{width:100%;height:100%;object-fit:contain;display:block;cursor:pointer}
.err{position:absolute;inset:0;background:#15181b;display:grid;place-content:center;text-align:center;padding:16px;color:var(--muted);font-size:14px}
.metafoot{font-size:13px;color:var(--muted);padding:8px 1px;gap:8px;flex-wrap:wrap}
.metafoot a{color:var(--accent);text-decoration:none}
.metafoot a:hover{text-decoration:underline}
.transport{border:1px solid var(--line);border-radius:12px;padding:11px 17px 14px;margin-top:6px;background:var(--panel)}
.scrub{display:flex;align-items:center;gap:14px}
output,.mono{font:13px var(--mono);font-variant-numeric:tabular-nums}
.scrub output{min-width:5em;text-align:center}
.scrub input{flex:1;min-width:30px}
input[type=range]{accent-color:var(--a);height:22px;cursor:pointer;margin:0}
.bar{margin-top:9px;flex-wrap:wrap;gap:10px}
.pair,.actions,.rows{gap:8px;flex-wrap:wrap}
.pair button{min-height:35px}
.pair .primary{background:var(--a);border-color:var(--a);min-width:98px;color:#132019;font-weight:600}
.pair .primary:hover:not(:disabled){background:#dcf5e7}
.muted,#hint{font-size:13px;color:var(--muted)}
#volume{width:90px}
.details{padding:19px 20px;border:1px solid var(--line);border-radius:12px;background:#16191c}
.specs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:0 0 20px;gap:10px;padding-bottom:16px;border-bottom:1px solid var(--line)}
dt{color:var(--muted);font-size:12px}
dd{margin:4px 0 0;font:500 14px/1.45 var(--mono);overflow-wrap:anywhere}
.details h3,.railtitle h2{font-size:16px;font-weight:600}
.details h3{display:flex;align-items:center;gap:9px}
.actions{gap:8px;margin-top:18px}
.actions a:first-child{color:var(--accent)}
.prompt{white-space:pre-wrap;font-size:14px;color:#d7dade;line-height:1.85;margin-top:12px;overflow-wrap:anywhere}
.note{border-left:2px solid var(--accent);padding-left:12px;font-size:13px;color:#b7c0c6;margin-top:15px}
.railtitle{margin:24px 0 12px}
.railtitle .muted{margin-left:12px;font-weight:400}
.rail{display:flex;gap:12px;overflow:auto;padding:4px 2px 14px;scroll-snap-type:x proximity;scrollbar-color:#42494d transparent;scrollbar-width:thin}
.thumb{position:relative;display:block;padding:0;overflow:hidden;flex:0 0 clamp(144px,16vw,220px);text-align:left;scroll-snap-align:start}
.thumb .still{width:100%;aspect-ratio:16/9;background:#242a2e;display:grid;place-items:center;color:#adb6bc;font:20px var(--mono)}
.still img{height:100%;width:100%;object-fit:cover;grid-area:1/1}
.still span{grid-area:1/1}
.thumb b{position:absolute;top:8px;right:8px;width:22px;height:22px;display:grid;place-items:center;background:var(--accent);font:600 12px var(--mono);color:#101415;border-radius:5px}
.thumb[data-side]{border-color:var(--accent,var(--a))}
.thumb[data-side="0"]{--accent:var(--a)}
.thumb .caption{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:9px 11px;cursor:pointer}
.compare{margin-top:18px}
footer{border-top:1px solid var(--line);padding-top:18px;margin-top:24px;color:var(--muted);font-size:12px}
#toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);padding:10px 18px;border:1px solid var(--line);border-radius:10px;background:#21332b;color:var(--a);box-shadow:0 8px 36px #0005}
@media(max-width:880px){.head{flex-wrap:wrap;align-items:flex-start;gap:13px}.grid{gap:10px}.specs{grid-template-columns:1fr 1fr}.details{padding:15px}.bar{gap:9px}#hint{order:3;width:100%}.choices{gap:7px}.choices select{font-size:14px}}
@media(max-width:640px){.wrap{width:92vw}.mast{padding:16px 0}.head{padding:20px 0 15px}.grid{grid-template-columns:minmax(0,1fr)}.frame,.single .frame{height:auto;aspect-ratio:16/9}.choices select{height:34px;padding:5px 8px}.choices{margin-bottom:6px}.transport{padding:10px}.scrub{gap:5px}.scrub output{min-width:4.5em;font-size:12px}.pair,.actions{gap:6px}.pair button,.pair select,.actions a{padding:7px 10px}#volume{width:73px}.railtitle .muted{display:none}.railtitle{margin-top:16px}.details{padding:15px}.metafoot{padding:4px 0}.specs{display:flex;flex-wrap:wrap;justify-content:space-between}.details h3{font-size:15px}.brand small{display:none}.head p{font-size:14px}}
dialog{background:#181c1e;border:1px solid #51595f;border-radius:16px;width:min(620px,93vw);padding:23px;color:var(--fg)}
dialog::backdrop{background:#050608be;backdrop-filter:blur(6px)}
dialog h2{margin:0}dialog label{display:block;color:#ccd1d4;font-size:14px}
dialog .options{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:15px 0}
dialog textarea,dialog input,dialog select{width:100%;background:var(--bg);color:var(--fg);border:1px solid var(--line);font:inherit;padding:10px;border-radius:8px;margin-top:6px}
dialog textarea{min-height:116px;resize:vertical}
dialog p{font-size:13px;color:var(--muted)}dialog .actions,.details .actions{flex-wrap:wrap}
button.remix{background:#b9e4ce;color:#14231d}
</style>
</head>
<body>
<svg aria-hidden="true" width="0" height="0" style="position:absolute">
<symbol id="playI" viewBox="0 0 24 24"><path d="M6 4l14 8-14 8z" fill="currentColor"/></symbol>
<symbol id="pauseI" viewBox="0 0 24 24"><path d="M8 5v14m8-14v14" stroke-width="4"/></symbol>
<symbol id="backI" viewBox="0 0 24 24"><path d="M11 5L3 12l8 7zM21 5l-8 7 8 7z"/></symbol>
<symbol id="nextI" viewBox="0 0 24 24"><path d="M3 5l8 7-8 7zM13 5l8 7-8 7z"/></symbol>
<symbol id="mutedI" viewBox="0 0 24 24"><path d="M3 9v6h4l5 4V5L7 9zm13 1l5 5m0-5l-5 5"/></symbol>
<symbol id="soundI" viewBox="0 0 24 24"><path d="M3 9v6h4l5 4V5L7 9zM16 9q3 3 0 6m3-9q6 6 0 12"/></symbol>
<symbol id="arrowI" viewBox="0 0 24 24"><path d="M6 18L18 6m-10 0h10v10"/></symbol>
<symbol id="copyI" viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M15 5V4H4v11h1"/></symbol>
</svg>
<main class="wrap" id="app">
<header class="mast">
 <div class="brand"><svg viewBox="0 0 28 24" aria-hidden="true"><path d="M2 20V4l12 12L26 4v16M8 20v-4m12 4v-4"/></svg>MAGI-2 <small>双片对照</small></div>
 <span id="count"></span>
</header>
<section class="head">
 <div><h1 id="title"></h1><p id="subtitle"></p></div>
 <div class="mode" role="group" aria-label="观看方式">
  <button id="single">单片</button><button id="dual">双片同步</button>
 </div>
</section>
<div class="grid" id="views"></div>
<section class="transport" aria-label="播放控制">
 <div class="scrub"><output id="now">00:00.0</output><input type="range" id="seek" min="0" max="1" step="0.01" value="0" aria-label="播放进度" disabled><output id="total">--:--.-</output></div>
 <div class="bar">
  <div class="pair">
   <button id="back" aria-label="后退一秒" title="后退一秒" disabled><svg><use href="#backI"/></svg></button>
   <button id="play" class="primary" disabled><svg><use href="#playI"/></svg><span>播放</span></button>
   <button id="next" aria-label="快进一秒" title="快进一秒" disabled><svg><use href="#nextI"/></svg></button>
   <select id="speed" aria-label="播放速度"><option value=".25">0.25×</option><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="1.5">1.5×</option><option value="2">2×</option></select>
  </div>
  <span id="hint" role="status"></span>
  <div class="pair">
   <select id="audio" aria-label="选择声音来源"><option value="0">听 A</option><option value="1">听 B</option></select>
   <button id="mute" aria-label="取消静音"><svg><use href="#mutedI"/></svg></button>
   <input type="range" id="volume" min="0" max="1" value="0" step=".01" aria-label="音量">
  </div>
 </div>
</section>
<section id="library">
 <div class="railtitle">
  <h2>选择镜头<span class="muted">点击缩略图替换所选位置</span></h2>
  <div class="selectSide" id="dest" role="group" aria-label="替换位置">
   <button data-side="0" aria-pressed="true">换 A</button><button data-side="1" aria-pressed="false">换 B</button>
  </div>
 </div>
 <div class="rail" id="rail"></div>
</section>
<div class="grid compare" id="details"></div>
<footer>空格播放或暂停，左右方向键移动一秒。默认静音，可选择一侧试听。无声版不含音轨。画布与报告随所选样片切换。</footer>
</main>
<template id="screen">
 <section class="view">
  <div class="choices"><span class="letter"></span><select></select></div>
  <div class="frame">
   <video muted playsinline preload="metadata"></video>
   <div class="err" hidden>无法播放这条样片<br>请核对相对路径及浏览器的 MP4 支持。</div>
  </div>
  <div class="metafoot"><span class="device"></span><button class="remix" hidden>复用镜头</button><a target="_blank" rel="noopener noreferrer">打开视频 ↗</a></div>
 </section>
</template>
<template id="info">
 <article class="details">
  <dl class="specs"><div><dt>画面尺寸</dt><dd></dd></div><div><dt>种子</dt><dd></dd></div><div><dt>推理耗时</dt><dd></dd></div><div><dt>显存峰值</dt><dd></dd></div></dl>
  <div class="bar"><h3><span class="letter"></span>提示词</h3><button class="copy"><svg><use href="#copyI"/></svg>复制提示词</button></div>
  <p class="prompt"></p><p class="note"></p>
  <div class="actions">
   <a class="link workflow" target="_blank" rel="noopener noreferrer">打开画布文件<svg><use href="#arrowI"/></svg></a>
   <a class="link ref" target="_blank" rel="noopener noreferrer">查看报告<svg><use href="#arrowI"/></svg></a>
  </div>
 </article>
</template>
<dialog id="remixer">
 <form id="edit">
 <div class="bar"><h2 id="shot"></h2><button type="button" id="dismiss">关闭</button></div>
 <p>改好后下载画布，把首帧放进工作区 input，再把 JSON 拖到 ComfyUI。可在 21 号节点换自己的图片。</p>
 <label>镜头与声音<textarea id="words" maxlength="5000" required></textarea></label>
 <div class="options">
 <label>画幅与时长<select id="size"><option value="full">896 × 512 · 5 秒</option><option value="draft">480 × 272 · 2 秒草稿</option></select></label>
 <label>固定种子<input id="seed" type="number" min="0" max="9007199254740991" required step="1"></label>
 </div>
 <div class="actions"><button type="submit" class="remix">下载新画布</button><a class="link" id="getImage" download>下载首帧</a><button type="button" id="resetShot">还原示例</button></div>
 <p>本页只生成 JSON。每镜草稿暂存在当前页面，刷新或关闭页面前请下载保存。运行仍需安装 MAGI-2 Preview 节点和权重。</p>
 </form>
</dialog>
<div id="toast" role="status" hidden></div>
<noscript>请在浏览器中启用 JavaScript 以使用样片对照。</noscript>
<script type="application/json" id="data">__CLIP_DATA__</script>
<script>
"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("data").textContent), clips=data.clips;
if(data.silent){
 $("audio").closest(".pair").hidden=true;
 document.querySelector("footer").textContent="空格播放或暂停，左右方向键移动一秒。本页为无声副本，报告中的音频数据来自原始文件。";
}
const slots=[], selected=[0,Math.min(1,clips.length-1)], letters=["A","B"], thumbs=[];
let dual=clips.length>1, side=0, playing=false, generation=0, animation=0, previousVolume=.65, timer;
const active=()=>dual?slots:slots.slice(0,1);
const format=t=>Number.isFinite(t)?String(Math.floor(t/60)).padStart(2,"0")+":"+String(Math.floor(t%60)).padStart(2,"0")+"."+Math.floor(t*10)%10:"--:--.-";
const durationLimit=()=>Math.min(...active().map(e=>e.video.duration));
const ready=()=>active().every(e=>!e.video.error && e.video.readyState>=1 && e.video.duration>0 && Number.isFinite(e.video.duration));
function notify(message){
 clearTimeout(timer);$("toast").textContent=message;$("toast").hidden=false;
 timer=setTimeout(()=>$("toast").hidden=true,2800);
}
async function copy(text){
 try {await navigator.clipboard.writeText(text);notify("提示词已复制");return;} catch(_){}
 const area=document.createElement("textarea");area.value=text;area.style.cssText="position:fixed;top:0;left:-3000px";document.body.append(area);area.select();
 let ok=false;try{ok=document.execCommand("copy");}catch(_){}area.remove();
 notify(ok?"提示词已复制":"浏览器未允许复制，请手动选中提示词。");
}
function draw(){
 const pos=ready()?Math.min(durationLimit(),slots[0].video.currentTime):0;
 $("now").textContent=format(pos);$("seek").value=String(pos);
}
function controls(){
 const ok=ready();
 for(const id of ["back","next","play","seek"])$(id).disabled=!ok;
 $("seek").max=ok?String(durationLimit()):"1";
 $("total").textContent=ok?format(durationLimit()):"--:--.-";
 $("play").querySelector("span").textContent=playing?"暂停":(dual?"同步播放":"播放");
 $("play").querySelector("use").setAttribute("href",playing?"#pauseI":"#playI");
 $("hint").textContent=active().some(e=>e.video.error)?"请更换样片或改为单片":!ok?"正在读取视频":dual?"按较短片段的时长对齐":"单片播放";
 draw();
}
function pause(){
 playing=false;generation++;cancelAnimationFrame(animation);
 for(const {video} of slots) video.pause();
 controls();
}
function seek(t){
 if(!ready())return;
 const pos=Math.max(0,Math.min(t,durationLimit()));
 for(const {video} of active())video.currentTime=pos;
 draw();
}
function tick(){
 if(!playing)return;
 const a=slots[0].video,b=slots[1].video;
 if(a.currentTime>=durationLimit() || active().some(e=>e.video.ended)){finish();return;}
 if(dual && !a.seeking && !b.seeking && Math.abs(b.currentTime-a.currentTime)>.085)b.currentTime=a.currentTime;
 draw();animation=requestAnimationFrame(tick);
}
function finish(){
 if(!playing)return;
 pause();seek(durationLimit());
}
async function toggle(){
 if(playing){pause();return;}
 if(!ready())return;
 const t=slots[0].video.currentTime;
 seek(t>=durationLimit()-.025?0:t);
 const key=++generation;playing=true;controls();
 try{
  await Promise.all(active().map(e=>e.video.play()));
  if(key===generation && playing)tick();
 }catch(_){
  if(key===generation){pause();notify("播放被中断，请检查视频或重试。");}
 }
}
function audio(){
 const volume=Number($("volume").value), channel=dual?Number($("audio").value):0;
 if(volume>0)previousVolume=volume;
 slots.forEach(({video},i)=>{
  video.muted=i!==channel||volume===0;
  try{video.volume=volume;}catch(_){}
 });
 $("mute").querySelector("use").setAttribute("href",volume?"#soundI":"#mutedI");
 $("mute").setAttribute("aria-label",volume?"静音":"取消静音");
}
function refreshRail(){
 thumbs.forEach((b,i)=>{
  const assigned=selected[0]===i?0:dual&&selected[1]===i?1:-1;
  const badge=b.querySelector("b");badge.hidden=assigned===-1;
  if(assigned>=0){b.dataset.side=String(assigned);badge.textContent=letters[assigned];}
  else delete b.dataset.side;
 });
 $("dest").querySelectorAll("button").forEach((b,i)=>b.setAttribute("aria-pressed",String(side===i)));
}
let editing=null;
const drafts=new Map();
function startEdit(i){
 pause();editing=clips[selected[i]];
 $("shot").textContent=editing.title;
 $("getImage").href=editing.image;
 $("getImage").download=editing.image.split("/").pop();
 restore();
 const saved=drafts.get(editing.id);
 if(saved){$("words").value=saved.text;$("size").value=saved.size;$("seed").value=saved.seed;}
 $("remixer").showModal();
}
function restore(){
 $("words").value=editing.prompt;$("seed").value=editing.seed;$("size").value="full";
 $("words").setCustomValidity("");
}
$("remixer").addEventListener("close",()=>{
 if(editing)drafts.set(editing.id,{text:$("words").value,size:$("size").value,seed:$("seed").value});
});
$("dismiss").onclick=()=>$("remixer").close();
$("resetShot").onclick=restore;
$("words").oninput=()=>$("words").setCustomValidity("");
$("edit").onsubmit=e=>{
 e.preventDefault();
 const text=$("words").value.trim(),seed=$("seed").valueAsNumber;
 if(!text){$("words").setCustomValidity("请填写提示词");$("words").reportValidity();return;}
 if(!Number.isSafeInteger(seed)||seed<0)return;
 const [w,h,s]=$("size").value==="full"?[896,512,5]:[480,272,2];
 const g=JSON.parse(JSON.stringify(editing.canvas));
 const v=id=>g.nodes.find(n=>n.id===id).widgets_values;
 v(2)[0]=text;v(2).splice(3,2,w,h);v(4).splice(0,4,w,h,1,s);v(8).splice(0,2,seed,"fixed");
 v(14)[0]="PreviewStudio/shot-"+seed;
 if(crypto.randomUUID)g.id=crypto.randomUUID();else delete g.id;
 g.extra.studio.name=editing.title+" · 自定义";
 const blob=new Blob([JSON.stringify(g,null,2)],{type:"application/json"});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="magi-"+seed+".ui.json";
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),15000);
};
function setSlot(i){
 const {screen,info,video,picker}=slots[i], c=clips[selected[i]];
 screen.querySelector(".remix").hidden=!c.canvas;
 picker.value=String(selected[i]);
 screen.querySelector(".err").hidden=true;
 video.setAttribute("aria-label",letters[i]+" · "+c.title);
 if(c.poster)video.poster=c.poster;else video.removeAttribute("poster");
 video.src=c.source;video.load();video.playbackRate=Number($("speed").value);
 screen.querySelector(".device").textContent=c.device||"设备未标注";
 screen.querySelector("a").href=c.source;
 info.querySelectorAll("dd").forEach((dd,j)=>dd.textContent=c[["dimensions","seed","time","peak"][j]]||"—");
 info.querySelector(".prompt").textContent=c.prompt||"未附提示词";
 info.querySelector(".copy").disabled=!c.prompt;
 info.querySelector(".note").textContent=c.note;
 info.querySelector(".note").hidden=!c.note;
 for(const key of ["workflow","ref"]){
  const a=info.querySelector("."+key);a.hidden=!c[key];
  if(c[key])a.href=c[key];else a.removeAttribute("href");
 }
}
function choose(i,index){
 if(selected[i]===index)return;
 pause();
 const other=1-i;
 if(dual && selected[other]===index){selected[other]=selected[i];setSlot(other);}
 else if(slots[other].video.readyState>=1)slots[other].video.currentTime=0;
 selected[i]=index;setSlot(i);side=i;audio();controls();refreshRail();
}
function mode(pair){
 pause();dual=pair&&clips.length>1;side=0;
 $("app").classList.toggle("single",!dual);
 $("dual").disabled=clips.length<2;
 $("dual").setAttribute("aria-pressed",String(dual));$("single").setAttribute("aria-pressed",String(!dual));
 $("audio").hidden=!dual;$("audio").value="0";$("dest").hidden=!dual;
 if(dual && selected[0]===selected[1]){
  selected[1]=(selected[0]+1)%clips.length;
  setSlot(1);
 }
 if(ready())seek(0);
 audio();controls();refreshRail();
}
$("title").textContent=data.title;$("subtitle").textContent=data.subtitle;
$("count").textContent=String(clips.length).padStart(2,"0")+" 条样片";
for(let i=0;i<2;i++){
 const screen=$("screen").content.firstElementChild.cloneNode(true), info=$("info").content.firstElementChild.cloneNode(true);
 [screen,info].forEach(el=>{el.dataset.side=String(i);el.querySelector(".letter").textContent=letters[i];});
 $("views").append(screen);$("details").append(info);
 const video=screen.querySelector("video"), picker=screen.querySelector("select");
 slots.push({screen,info,video,picker});
 picker.setAttribute("aria-label","为 "+letters[i]+" 选择镜头");
 clips.forEach((c,j)=>picker.add(new Option(c.title+(c.device?" · "+c.device:""),String(j))));
 screen.querySelector(".remix").onclick=()=>startEdit(i);
 picker.onchange=()=>choose(i,Number(picker.value));
 info.querySelector(".copy").onclick=()=>copy(clips[selected[i]].prompt);
 video.onclick=toggle;video.onended=()=>{if(dual||i===0)finish();};
 video.onloadedmetadata=()=>{video.playbackRate=Number($("speed").value);controls();};
 video.ondurationchange=controls;
 video.onerror=()=>{if(!video.error)return;screen.querySelector(".err").hidden=false;if(dual||i===0)pause();};
}
clips.forEach((clip,index)=>{
 const btn=document.createElement("button"),still=document.createElement("span"),num=document.createElement("span"),name=document.createElement("span"),badge=document.createElement("b");
 btn.className="thumb";btn.title=clip.title;btn.setAttribute("aria-label","选择镜头 "+clip.title);
 still.className="still";num.textContent=String(index+1).padStart(2,"0");still.append(num);
 if(clip.poster){
  const img=document.createElement("img");img.alt="";img.loading="lazy";img.onerror=()=>img.remove();img.src=clip.poster;still.append(img);
 }
 name.className="caption";name.textContent=clip.title;btn.append(still,name,badge);btn.onclick=()=>choose(side,index);
 $("rail").append(btn);thumbs.push(btn);
});
$("library").hidden=clips.length===1;
$("dest").querySelectorAll("button").forEach((btn,i)=>btn.onclick=()=>{side=i;refreshRail();});
$("single").onclick=()=>mode(false);$("dual").onclick=()=>mode(true);
$("play").onclick=toggle;$("seek").oninput=e=>seek(Number(e.target.value));
$("back").onclick=()=>seek(slots[0].video.currentTime-1);$("next").onclick=()=>seek(slots[0].video.currentTime+1);
$("speed").onchange=e=>slots.forEach(({video})=>video.playbackRate=Number(e.target.value));
$("audio").onchange=audio;$("volume").oninput=audio;
$("mute").onclick=()=>{$("volume").value=Number($("volume").value)?"0":String(previousVolume);audio();};
document.addEventListener("keydown",e=>{
 if($("remixer").open||e.altKey||e.metaKey||e.ctrlKey||e.target.closest("input,select,button,a")||!ready())return;
 if(e.code==="Space"){e.preventDefault();toggle();}
 else if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();seek(slots[0].video.currentTime+(e.key==="ArrowRight"?1:-1));}
});
document.addEventListener("visibilitychange",()=>{if(document.hidden&&playing)pause();});
setSlot(0);if(dual)setSlot(1);mode(dual);
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--data", type=Path, required=True, help="UTF-8 JSON 样片清单")
    parser.add_argument("--out", type=Path, required=True, help="新建 HTML 文件")
    args = parser.parse_args()
    try:
        data = read_data(args.data)
        # Escape script termination and special characters in user-supplied strings.
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
        page = PAGE.replace("__CLIP_DATA__", payload, 1).replace("__PAGE_TITLE__", html.escape(data["title"]), 1)
        with args.out.open("x", encoding="utf-8") as f:
            f.write(page)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(f"已生成 {args.out}，共 {len(data['clips'])} 条样片。")


if __name__ == "__main__":
    main()
