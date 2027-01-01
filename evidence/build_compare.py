#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Build an offline comparison from local Studio + ComfyUI evidence, using ffprobe.

Example: python3 build_compare.py --out compare.html
The fourth group is included automatically only when both reports and the clip exist.
Use --with-4090 to require the non-D card, --only-three for a baseline regression.
Use --with-pro6000 to require a measured, uncapped RTX PRO 6000 as group E.
Supply --rate rtxpro6000-stream=PRICE for its hourly quote. Without a quote it stays blank.
The default comparison remains unchanged; existing --add rtxpro6000-stream also works.
No report or clip is fetched. All write operations stay beside this generator by default.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import math
import re
import subprocess
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
GITHUB = "https://github.com/820m-alt/duaaaan"
DEFAULTS = ("rtx4090d-stream", "rtx5090-stream", "rtx3090-stream")
EXPECTED = {"width": 896, "height": 512, "fps": 12.5, "frames": 61, "video_s": 4.88, "video": "h264"}
PARAMS = {"image": "snowline.png", "preset": "standard", "seed": 42, "steps": 8, "seconds": 5}
LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
FOURTH = "rtx4090-stream"
FIFTH = "rtxpro6000-stream"
PRO_NAME = "RTX PRO 6000 Blackwell Server Edition"
PRO_SHORT = "RTX PRO 6000"
RATES = {"rtx4090d-stream": 1.88, "rtx5090-stream": 2.98, "rtx3090-stream": 1.48, FOURTH: 2.08}
# The slot letter is not a model suffix. In particular, slot D is the non-D 4090.
CARDS = {"rtx4090d-stream": ("RTX 4090 D", 24), "rtx5090-stream": ("RTX 5090", 32),
         "rtx3090-stream": ("RTX 3090", 24), FOURTH: ("RTX 4090", 24),
         FIFTH: (PRO_NAME, 96)}
NEEDED = ("studio.json", "comfyui.json", "fox-silent.mp4")


def choose_devices(root, extra, require_fourth, only_three, require_fifth=False):
    """Leave incomplete sets off the page. An explicit request must never fall back."""
    if only_three and (require_fourth or require_fifth or extra):
        raise ValueError("--only-three cannot be combined with extra devices")
    selected = list(DEFAULTS)
    missing = [name for name in NEEDED if not (root / FOURTH / name).is_file()]
    fifth = require_fifth or FIFTH in extra
    if missing and (require_fourth or FOURTH in extra or fifth):
        raise ValueError(f"{FOURTH} needs actual evidence: " + ", ".join(missing))
    if not missing and not only_three:
        selected.append(FOURTH)
    if fifth:
        missing = [name for name in NEEDED if not (root / FIFTH / name).is_file()]
        if missing:
            raise ValueError(f"{FIFTH} needs actual uncapped evidence: " + ", ".join(missing))
        selected.append(FIFTH)
    selected.extend(name for name in extra if name not in (FOURTH, FIFTH))
    validate(extra.count(FOURTH) <= 1 and extra.count(FIFTH) <= 1 and len(selected) <= len(LABELS)
             and len(selected) == len(set(selected)), "Duplicate or excess groups")
    return selected


def validate(condition, why):
    if not condition:
        raise ValueError(why)


def hourly_rates(devices, quotes):
    """Rates are keyed by evidence directory, never positional or inferred from benchmarks."""
    rates = RATES.copy()
    changed = set()
    for quote in quotes:
        key, sep, val = quote.partition("=")
        validate(sep and key in devices and key not in changed, f"Unknown or repeated rate: {key}")
        validate(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", val), f"Invalid hourly rate: {key}")
        value = float(val)
        validate(math.isfinite(value) and value >= 0, f"Invalid hourly rate: {key}")
        rates[key] = value
        changed.add(key)
    return rates


def clip_info(path):
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov", "-count_frames", "-of", "json",
        "-show_entries", "stream=codec_type,codec_name,width,height,nb_frames,nb_read_frames,avg_frame_rate,duration,start_time",
        str(path),
    ]))["streams"]
    validate(len(info) == 1 and info[0]["codec_type"] == "video", f"{path}: expected silent MP4")
    stream = info[0]
    validate(int(stream["nb_read_frames"]) == int(stream["nb_frames"]), f"{path}: incomplete video")
    return dict(video=stream["codec_name"], width=stream["width"], height=stream["height"],
                fps=float(Fraction(stream["avg_frame_rate"])), video_s=float(stream["duration"]),
                frames=int(stream["nb_frames"])), float(stream["start_time"])


def read_device(root, slug, rate, index):
    validate(re.fullmatch(r"[a-z0-9-]+-stream", slug), "Invalid evidence directory")
    folder = root / slug
    validate(not folder.is_symlink() and all((folder / name).is_file()
             and not (folder / name).is_symlink() for name in NEEDED), f"{slug}: incomplete local evidence")
    movie = folder / "fox-silent.mp4"
    media, first = clip_info(movie)
    validate(media == EXPECTED and first == 0, f"{movie}: timeline differs from the other clips")
    runs = []
    settings = None
    for file, interface in (("studio", "Studio"), ("comfyui", "ComfyUI")):
        report = json.loads((folder / (file + ".json")).read_text(encoding="utf-8"))
        audit = report["cache_audit"]
        validate(report["edition"] == "stream" and report["interface"] == interface,
                 f"{slug}/{file}: wrong interface or edition")
        validate(report["allocator_limit_gib"] is None, f"{slug}: simulated VRAM limit")
        if slug == FIFTH:
            validate(report["gpu"] == "NVIDIA " + PRO_NAME and report["storage_mode"] == "stream",
                     f"{slug}/{file}: expected an RTX PRO 6000 Blackwell Server Edition Stream run")
            validate(report["params"].get("aspect") == "wide"
                     and report["params"].get("guidance_video") == 1
                     and report["params"].get("guidance_audio") == 1,
                     f"{slug}/{file}: unexpected orientation or guidance")
        validate(report["sample_interval_s"] == 0.5 and report["require_no_cache"]
                 and audit["accepted"] is True and audit["cached_nodes"] == []
                 and audit.get("cached_generation_nodes", []) == [], f"{slug}: cache or sampling mismatch")
        validate(all(report["media"].get(k) == v for k, v in EXPECTED.items()), f"{slug}: media mismatch")
        validate(all(report["params"].get(k) == v for k, v in PARAMS.items()), f"{slug}: recipe mismatch")
        run_settings = tuple(report[k] for k in ("gpu", "driver", "total_device_mib", "host_ram_limit_mib"))
        validate(settings in (None, run_settings), f"{slug}: hardware differs between submissions")
        settings = run_settings
        duration = audit["engine_duration_s"]
        validate(all(type(n) in (int, float) and math.isfinite(n) and n > 0 for n in (
            duration, report["wall_to_poll_s"], report["total_device_mib"], report["host_ram_limit_mib"],
            report["peak_device_used_mib"], report["host_peak_anon_mib"], report["gpu_samples"],
            report["host_peak_with_cache_mib"]
        )), f"{slug}: missing measurement")
        v = re.fullmatch(r"1\.1\.0-rc\.(\d+)", report["version"])
        runs.append(dict(label="快捷台" if file == "studio" else "原生 API",
                         version=("RC" + v.group(1)) if v else report["version"],
                         seconds=duration, wall=report["wall_to_poll_s"], peak=report["peak_device_used_mib"],
                         ram=report["host_peak_anon_mib"], count=report["gpu_samples"], file=file,
                         with_cache=report["host_peak_with_cache_mib"]))
    gpu, driver, total, ram = settings
    label = gpu.removeprefix("NVIDIA GeForce ").removeprefix("NVIDIA ")
    if slug in CARDS:
        expected_label, expected_gb = CARDS[slug]
        validate(label.replace(" ", "") == expected_label.replace(" ", "")
                 and round(total / 1024) == expected_gb, f"{slug}: unexpected GPU {label} or capacity")
        label = expected_label
    video = movie.read_bytes()
    return dict(slug=slug, id=LABELS[index], label=label, capacity=round(total / 1024), driver=driver,
                mem=ram / 1024, runs=runs, rate=rate, sha256=hashlib.sha256(video).hexdigest(),
                data=base64.b64encode(video).decode("ascii"))


def card(record, i):
    esc = html.escape
    rate = "" if record["rate"] is None else f'{record["rate"]:.2f}'
    source = f"{GITHUB}/blob/main/evidence/{record['slug']}/"
    rows = []
    support = " · Ampere 相容層" if record["slug"] == "rtx3090-stream" else ""
    variant = "（非 D）" if record["slug"] == FOURTH else ""
    title = PRO_SHORT if record["slug"] == FIFTH else record["label"]
    if record["slug"] == FIFTH:
        support = "<br>Blackwell Server Edition · 未設分配器上限"
    for run in record["runs"]:
        rows.append(f"""
          <tr>
            <th scope="row"><a href="{source}{run['file']}.json" target="_blank" rel="noopener noreferrer"
              aria-label="{esc(record['label'])} {run['label']} 原始報告">{run['label']} ↗</a>
              <small>{esc(run['version'])}</small></th>
            <td>{run['seconds']:.3f}<small>輪詢 {run['wall']:.3f}</small></td>
            <td>{run['peak']:,}<small>{run['count']:,} 次取樣</small></td>
            <td>{run['ram']:,}<small>含快取 {run['with_cache']:,}</small></td>
            <td><output data-seconds="{run['seconds']}" for="rate{i}">—</output></td>
          </tr>""")
    return f"""
    <article class="data" data-i="{i}">
      <div class="data-top">
        <div><h3><b class="mark c{i}">{record['id']}</b>{esc(title)}{variant}<span>{record['capacity']} GB</span></h3>
          <p>主存上限 {record['mem']:g} GiB · 驅動 {esc(str(record['driver']))}{support}</p></div>
        <label class="rate">每小時（元）<input type="number" inputmode="decimal" step="0.01" min="0"
                 id="rate{i}" aria-label="{esc(record['label'])} 每小時人民幣" value="{rate}" placeholder="輸入"></label>
      </div>
      <table>
        <thead><tr><th>入口</th><th>引擎 <small>秒</small></th><th>顯存峰值 <small>MiB</small></th>
            <th>主存匿名峰值 <small>MiB</small></th><th>估值 <small>元</small></th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
      <a class="save" id="save{i}" download="MAGI2-{record['slug']}-fox-silent.mp4">
        <svg viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>
        儲存 {esc(title)} 無聲 MP4
      </a>
    </article>"""


TEMPLATE = r'''<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src blob:; img-src data:; base-uri 'none'; form-action 'none'">
<title>實機試片比較 · MAGI-2 Preview</title>
<style>
:root{color-scheme:dark;--bg:#101416;--surface:#191e21;--line:#343c40;--ink:#f2f5f3;--muted:#aab5bc;--a:#ffc286;--b:#83e0cc;--focus:#fff3bd;--mono:ui-monospace,"SFMono-Regular",Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"PingFang TC","Microsoft JhengHei","Noto Sans TC",sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1170px,100% - 60px);margin:auto;padding:32px 0 24px}
h1,h2,h3,p{margin:0}h1,h2,h3{font-weight:650;line-height:1.3}h1{font-size:clamp(26px,3.2vw,38px);letter-spacing:.01em}
h2{font-size:21px}h3{font-size:19px;display:flex;align-items:center;gap:9px;flex-wrap:wrap}h3 span{font-size:14px;color:var(--muted);font-weight:500}
a{color:inherit;text-underline-offset:4px;text-decoration-color:#6a777b}a:hover{color:var(--a)}
button,input,select{font:inherit;color:inherit}button,select,input[type=range]{cursor:pointer;touch-action:manipulation}
button,select,.save{background:#252d31;border:1px solid transparent;border-radius:7px;display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:39px;padding:0 13px;white-space:nowrap;font-size:14px;font-weight:600}
button:hover:not(:disabled),.save:hover{background:#364145;color:white}button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:2px solid var(--focus);outline-offset:3px}svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linejoin:round;stroke-linecap:round;flex:none}
header,.line,.tools,.data-top,.caption,footer{display:flex;justify-content:space-between;align-items:center;gap:13px}
header{margin-bottom:20px;align-items:flex-end}.eyebrow{color:var(--b);font:600 12px/1.5 var(--mono);letter-spacing:.09em;margin:0 0 6px}
.lead{margin-top:8px;color:#bfcacf;font-size:14px;letter-spacing:.01em}
.switch{display:flex;background:#181e21;border:1px solid var(--line);padding:3px;border-radius:9px;gap:3px;flex:none}.switch button{background:none;color:var(--muted);min-height:33px;font-size:13px}
.switch button[aria-pressed=true],.switch button[aria-pressed=true]:hover{background:#354046;color:var(--ink)}
.c0{--color:var(--a)}.c1{--color:var(--b)}.c2{--color:#bcbbff}.c3{--color:#8fceff}.mark{display:inline-grid;place-items:center;width:23px;height:23px;color:#112124;background:var(--color,var(--b));font:750 13px var(--mono);border-radius:5px}
.pickers{justify-content:flex-start;display:flex;gap:18px;margin:0 0 12px}.pickers label{display:flex;gap:8px;align-items:center}
.pickers select{border-color:var(--line);min-height:42px;padding:0 9px}
.pickers span{white-space:nowrap;font-size:13px;color:var(--muted)}
#swap{border:1px solid var(--line);background:none;padding:0 9px}#swap:hover{background:#364145}
.data[data-side]{border-color:var(--color);box-shadow:inset 0 2px 0 var(--color)}
[data-side="left"] h3:after,[data-side="right"] h3:after{font-size:11px;font-weight:500;color:var(--color)}
[data-side="left"] h3:after{content:"左側"}[data-side="right"] h3:after{content:"右側"}
td output{overflow-wrap:anywhere}
[hidden]{display:none!important}
.stage{--split:50%;display:grid;position:relative;grid-template-columns:1fr 1fr;gap:6px;overflow:hidden;isolation:isolate;border-radius:11px;background:#080a0b}
.pane{position:relative;min-width:0;aspect-ratio:7/4}
video{display:block;width:100%;height:100%;object-fit:contain;background:#080a0b;pointer-events:none}
.badge{position:absolute;top:13px;left:13px;display:flex;align-items:center;gap:8px;background:#081013d9;font-size:13px;font-weight:620;color:white;border-radius:6px;padding:5px 9px 5px 5px;pointer-events:none;z-index:3}
.badge.right{left:calc(50% + 16px)}
.stage.wipe{display:block;aspect-ratio:7/4;max-width:900px;margin:auto}
.wipe .pane{position:absolute;inset:0}.wipe .first{z-index:1;clip-path:inset(0 calc(100% - var(--split)) 0 0)}
.wipe .right{left:auto;right:13px}
.divider,.mask{display:none}.wipe .divider{display:grid;position:absolute;left:var(--split);top:0;bottom:0;place-items:center;width:2px;background:#fff;box-shadow:0 0 7px #0006;pointer-events:none;z-index:2;transform:translateX(-50%)}
.handle{position:absolute;display:grid;place-items:center;width:34px;height:34px;background:#fff;color:#10191c;border-radius:50%;box-shadow:0 2px 12px #0007}
.wipe .mask{display:block;position:absolute;inset:0;opacity:0;width:100%;height:100%;margin:0;z-index:4;cursor:ew-resize;touch-action:pan-y}
.mask:focus-visible+.divider .handle{outline:3px solid var(--a);outline-offset:2px}
.tools{background:var(--surface);border-radius:10px;padding:10px 12px;margin-top:8px;gap:16px}
.transport{display:flex;align-items:center;gap:5px}
#play{background:var(--b);color:#0f2a25;min-width:105px}#play:hover:not(:disabled){background:#acf1df;color:#0d2623}
.step{width:40px;padding:0;background:transparent}.step svg{width:20px;height:20px}
#timeline{flex:1;min-width:0;margin:0;accent-color:var(--b);height:35px}
#stamp{font:500 13px var(--mono);white-space:nowrap;color:#d3dedf;text-align:right}
.caption{font-size:13px;color:var(--muted);margin-top:10px}
#notice{color:var(--a);margin:8px 0}
.line{margin:29px 0 13px;align-items:baseline}.line p{font-size:13px;color:var(--muted)}
.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.data{background:var(--surface);border-radius:12px;padding:18px;border:1px solid #2d3639;min-width:0}
.data-top{margin-bottom:15px}.data-top p{font-size:13px;color:var(--muted);margin-top:6px}
.rate{font-size:12px;color:var(--muted);text-align:right;white-space:nowrap}
.rate input{color:var(--ink);border:1px solid #49565b;background:#101619;border-radius:6px;width:88px;font:600 16px/1.3 var(--mono);text-align:right;padding:6px;display:block;margin:4px 0 0 auto}
.rate input:focus{border-color:var(--b)}
table{width:100%;border-collapse:collapse;font-size:14px;text-align:right;line-height:1.45}
th{font-size:13px;font-weight:500}tr th:first-child{text-align:left}
thead{color:var(--muted);font-weight:400}th,td{padding:8px 0;border-bottom:1px solid var(--line);vertical-align:top}
tbody th,td{font-size:15px}small{font-size:12px;color:var(--muted)}
td small,tbody small{display:block;margin-top:2px;font-size:11.5px}
tbody th a{text-decoration:none;white-space:nowrap}tbody th a:hover{text-decoration:underline}
td output{color:var(--ink);font-weight:680}
.save{margin-top:14px;min-height:36px;width:100%;background:transparent;border-color:#465459;text-decoration:none;font-size:13px}
.footnotes{display:grid;grid-template-columns:1fr 1fr;gap:28px;margin:18px 0 22px;font-size:13px;color:var(--muted)}
.footnotes b{font-weight:630;color:var(--ink)}footer{padding-top:15px;border-top:1px solid var(--line);font-size:12px;color:var(--muted);flex-wrap:wrap}
footer nav{display:flex;gap:15px;flex-wrap:wrap}footer a{white-space:nowrap}
@media(min-width:1090px){
 .groups-3 .cards{grid-template-columns:repeat(3,minmax(0,1fr))}
 .data{padding:14px}.data-top{gap:6px}h3{font-size:17px;gap:6px}
 .data-top p{font-size:12px}.rate{font-size:11px}.rate input{width:80px}
 thead small{display:block}tbody th,td{font-size:14px}
}
@media(min-width:881px){
 .groups-4 .cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
 .groups-4 th+th,.groups-4 td{padding-left:7px}
 .groups-4 .data{padding:18px}
 .groups-4 .data-top{min-height:56px}
 .groups-4 table{font-variant-numeric:tabular-nums}
}
@media(min-width:1090px){
 .groups-4 thead small{display:inline}
 .groups-4 tbody th,.groups-4 td{font-size:15px}
 .groups-4 td small{font-size:12px}
}
@media(min-width:881px) and (max-width:990px){.groups-4 .data{padding:12px}.groups-4 td small{font-size:10px}}
@media(min-width:881px) and (max-width:1089px){.data:last-child:nth-child(odd){grid-column:1/-1}}
@media(max-width:1050px){main{width:calc(100% - 36px)}.data{padding:14px}thead small{display:block}.cards{gap:10px}.rate input{width:79px}.data-top p{font-size:12px}h3{font-size:17px}}
@media(max-width:880px){
 .cards,.footnotes{grid-template-columns:1fr}.footnotes{gap:9px}.line{align-items:flex-start;flex-direction:column;gap:6px}
 .eyebrow{font-size:11px}.tools{gap:9px}#stamp{font-size:12px}.data{padding:16px}
 thead small{display:inline}
}
@media(max-width:680px){
 main{width:calc(100% - 28px);padding:20px 0}header{flex-direction:column;align-items:flex-start;gap:12px;margin-bottom:12px}
 .lead{font-size:13px;line-height:1.7}.switch{width:100%}.switch button{flex:1;min-height:36px}.stage{gap:3px}
 .badge,.wipe .badge{font-size:11px;gap:5px;left:6px;top:6px;padding:3px 6px 3px 3px}
 .badge.right{left:calc(50% + 7px)}.wipe .badge.right{left:auto;right:6px}
 .badge .mark{width:17px;height:17px;font-size:11px}
 .tools{display:grid;grid-template-columns:auto 1fr;padding:7px 8px;gap:2px}
 #play{min-width:80px;padding:0 7px;font-size:13px;gap:4px}.step{width:34px}.transport{gap:0}
 #timeline{grid-row:2;grid-column:1/-1;width:100%;height:27px}
 #stamp{font-size:11px;white-space:normal;line-height:1.6}
 .line{margin:21px 0 10px}.caption{font-size:12px}.rate{font-size:11px}
 .data{padding:12px}.data-top{gap:5px}.data-top p{font-size:11.5px}h3{font-size:16px;gap:6px}h3 span{font-size:12px}
 th,td,tbody th{font-size:12px}thead small{display:block}td small,tbody small{font-size:10px}
 .pickers{gap:7px;align-items:flex-end}.pickers label{flex:1;flex-direction:column;align-items:stretch;gap:3px;min-width:0}
 .pickers select{width:100%;min-width:0;font-size:13px;padding:4px 3px}
 #swap{min-height:42px;min-width:42px;padding:0}.pickers span{font-size:12px}
 .data-top{align-items:flex-start}td output{font-size:12px}
}
@media(max-width:365px){.data{padding:9px}table{font-size:11px}th,td,tbody th{font-size:11px}.rate input{width:68px}td small{font-size:9px}.data-top p{max-width:166px}}
</style>
</head>
<body><main class="groups-@@COUNT@@">
<header>
 <div><p class="eyebrow">MAGI-2 PREVIEW　/　114B · STREAM 8-NFE</p>
  <h1>實機試片比較 <span style="font-size:.5em;color:var(--muted);white-space:nowrap">@@COUNT@@ 張顯卡</span></h1>
  <p class="lead">雪林赤狐 · 同一首幀 · 種子 42　｜　896 × 512 · 12.5 fps · 目標 5 秒，成片 4.88 秒</p>
 </div>
 <div class="switch" aria-label="檢視方式">
  <button id="pair" aria-pressed="true"><svg viewBox="0 0 24 24"><rect x="3" y="5" width="7" height="14" rx="1"/><rect x="14" y="5" width="7" height="14" rx="1"/></svg>左右並排</button>
  <button id="wipe" aria-pressed="false"><svg viewBox="0 0 24 24"><path d="M12 3v18M8 6H3v12h5m8-12h5v12h-5"/></svg>拖曳對比</button>
 </div>
</header>
<div id="pickers" class="pickers" hidden>
 <label><span>左側</span><select id="left" aria-label="左側顯卡"></select></label>
 <button id="swap" title="交換左右影片，保留當前幀" aria-label="交換左右影片">
  <svg viewBox="0 0 24 24"><path d="M3 7h18m-5-5 5 5-5 5M21 17H3m5 5-5-5 5-5"/></svg>
 </button>
 <label><span>右側</span><select id="right" aria-label="右側顯卡"></select></label>
</div>
<div class="stage" id="stage">
 <div class="pane first"><video muted playsinline preload="auto"></video></div>
 <div class="pane"><video muted playsinline preload="auto"></video></div>
 <span class="badge"></span><span class="badge right"></span>
 <input id="split" class="mask" type="range" min="0" max="100" step=".5" value="50" aria-label="拖曳分界線，調整左右影像範圍">
 <div class="divider"><div class="handle"><svg viewBox="0 0 24 24"><path d="M3 12h18M8 7l-5 5 5 5m8-10 5 5-5 5"/></svg></div></div>
</div>
<div class="tools">
 <div class="transport">
  <button id="play" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><path id="playicon" d="M6 4l13 8-13 8z" fill="currentColor"/></svg><span id="playtext">同步播放</span></button>
  <button id="prev" class="step" title="上一幀（←）" aria-label="上一幀" disabled><svg viewBox="0 0 24 24"><path d="M5 5v14m14-14L9 12l10 7z"/></svg></button>
  <button id="next" class="step" title="下一幀（→）" aria-label="下一幀" disabled><svg viewBox="0 0 24 24"><path d="M19 5v14M5 5l10 7-10 7z"/></svg></button>
 </div>
 <input id="timeline" type="range" min="0" max="60" step="1" value="0" aria-label="同步逐幀定位" disabled>
 <output id="stamp" for="timeline">01 / 61 幀　0.00 / 4.88 秒</output>
</div>
<noscript>請用可執行 JavaScript 的本機瀏覽器開啟此檔，才能播放及下載內嵌試片。</noscript>
<p id="notice" role="status" hidden></p>
<p class="caption">僅比較快捷台無聲畫面。切換顯卡會暫停並保留同一幀。先前試片曾出現非預期人聲，狐狸回頭動作也不明顯。</p>
<div class="line">
 <h2>兩個入口的單次記錄</h2><p>時租可編輯，估值以人民幣計算。點選入口可連到原始報告。</p>
</div>
<div class="cards">@@CARDS@@</div>
<div class="footnotes">
 <p><b>讀數範圍</b>　引擎時間取自 ComfyUI 執行事件。輪詢時間從提交算到收到完成訊息。每 0.5 秒取樣整張卡的顯存，可能漏掉短暫尖峰或包含其他程序。主存列分別顯示匿名頁與含快取的峰值，兩者不可相加。</p>
 <p><b>比較限制</b>　此表每個入口採用一筆記錄。@@BASELINES@@版本、硬體和預熱狀態不同，無法據此判定速度優劣。未測正式版 482B。</p>
 <p style="grid-column:1/-1"><b>估值</b>　每小時單價 × 引擎秒數 ÷ 3,600。只計該次引擎時段，未含準備、開機或儲存費。預填單價僅供試算，實際費用以帳單為準。</p>
</div>
<footer><span>Powered by Stability AI　·　試片及計算可離線使用</span>
<nav><a href="https://github.com/820m-alt/duaaaan/blob/main/NOTICE.md" target="_blank" rel="noopener noreferrer">授權聲明</a>
<a href="https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/docs/credits.md" target="_blank" rel="noopener noreferrer">模型與元件</a>
<a href="https://github.com/820m-alt/duaaaan/blob/main/source/magi2-studio/licenses/Stability-AI-Community-License.txt" target="_blank" rel="noopener noreferrer">音訊授權</a></nav></footer>
</main>
<script type="application/json" id="data">@@DATA@@</script>
<script>
"use strict";
const el=id=>document.getElementById(id), rows=JSON.parse(el("data").textContent);
const videos=[...document.querySelectorAll("video")], tags=[...document.querySelectorAll(".badge")];
const picks=[el("left"),el("right")], fps=12.5, frames=61, last=frames-1, duration=frames/fps;
const timeline=el("timeline"), play=el("play"), prev=el("prev"), next=el("next");
let frame=0,active=false,run=0,raf=0,ready=false,chosen=[0,1];
const cache=new Map();
function localFile(i){
 if(!cache.has(i)){
  const bytes=Uint8Array.from(atob(rows[i].data),c=>c.charCodeAt(0));
  cache.set(i,URL.createObjectURL(new Blob([bytes],{type:"video/mp4"})));
  rows[i].data="";
 }
 return cache.get(i);
}
function notice(text){el("notice").textContent=text;el("notice").hidden=!text}
function mark(n){
 frame=Math.max(0,Math.min(last,n));
 timeline.value=frame;
 timeline.setAttribute("aria-valuetext","第 "+(frame+1)+" 幀，共 "+frames+" 幀");
 el("stamp").textContent=String(frame+1).padStart(2,"0")+" / 61 幀　"+(frame/fps).toFixed(2)+" / "+duration.toFixed(2)+" 秒";
 prev.disabled=!ready||frame===0;
 next.disabled=!ready||frame===last;
 timeline.disabled=!ready;
 play.disabled=!ready;
}
function state(playing){
 active=playing;
 el("playtext").textContent=playing?"同步暫停":"同步播放";
 el("playicon").setAttribute("d",playing?"M5 4h4v16H5zM15 4h4v16h-4z":"M6 4l13 8-13 8z");
}
function stop(){
 run++;
 cancelAnimationFrame(raf);
 state(false);
 videos.forEach(v=>v.pause());
}
function locate(index){
 stop();
 mark(index);
 // Seek within a frame, away from rounded time boundaries.
 for(const v of videos)if(v.readyState>=1)v.currentTime=(frame+.25)/fps;
}
function tick(){
 if(!active)return;
 const [a,b]=videos;
 if(a.ended||b.ended||a.currentTime>=duration){locate(last);return}
 if(!a.seeking&&!b.seeking&&Math.abs(a.currentTime-b.currentTime)>.7/fps)b.currentTime=a.currentTime;
 const current=Math.min(last,Math.floor(a.currentTime*fps+1e-6));
 if(current!==frame)mark(current);
 raf=requestAnimationFrame(tick);
}
function toggle(){
 if(!ready)return;
 if(active){locate(frame);return}
 if(frame===last)locate(0);
 notice("");
 const thisRun=++run;
 state(true);
 Promise.all(videos.map(v=>v.play())).then(()=>{
  if(thisRun===run)tick();
 }).catch(()=>{
  if(thisRun!==run)return;
  locate(frame);
  notice("瀏覽器未能同步播放。請再次按播放，或分別儲存檔案後查看。");
 });
}
function view(wipe){
 el("stage").classList.toggle("wipe",wipe);
 el("pair").setAttribute("aria-pressed",String(!wipe));
 el("wipe").setAttribute("aria-pressed",String(wipe));
}
function readyForPair(){
 if(!ready&&videos.every((clip,slot)=>clip.readyState>=1&&clip.currentSrc===localFile(chosen[slot]))){
  ready=true;
  locate(frame);
 }
}
function selectPair(){
 stop();
 ready=false;
 notice("");
 mark(frame);
 rows.forEach((row,i)=>{
  const card=el("rate"+i).closest("article");
  card.classList.add("c"+i);
  if(chosen.includes(i))card.dataset.side=chosen[0]===i?"left":"right";
  else delete card.dataset.side;
 });
 videos.forEach((video,slot)=>{
  const index=chosen[slot],row=rows[index],label=tags[slot],symbol=document.createElement("b");
  symbol.className="mark c"+index;symbol.textContent=row.id;
  label.replaceChildren(symbol,document.createTextNode(row.label));
  picks[slot].value=String(index);
  video.setAttribute("aria-label",row.label+" 無聲試片");
  video.muted=true;
  const url=localFile(index);
  if(video.src!==url){video.src=url;video.load()}
 });
 readyForPair();
}
for(const v of videos){
 v.addEventListener("loadedmetadata",readyForPair);
 v.addEventListener("ended",()=>{if(active)locate(last)});
 v.addEventListener("error",()=>{
  stop();ready=false;mark(frame);
  notice("無法解碼此 MP4。請用支援 H.264 的本機瀏覽器開啟，或直接儲存試片。");
 });
}
for(const [i,row] of rows.entries()){
 const input=el("rate"+i);
 const outputs=input.closest("article").querySelectorAll("output");
 function estimate(){
  const rate=input.valueAsNumber;
  const valid=Number.isFinite(rate)&&rate>=0;
  for(const out of outputs){
   const amount=rate*Number(out.dataset.seconds)/3600;
   out.textContent=valid&&Number.isFinite(amount)?"¥"+amount.toFixed(3):"—";
  }
 }
 input.addEventListener("input",estimate);estimate();
 for(const pick of picks)pick.add(new Option(row.label,i));
 el("save"+i).href=localFile(i);
}
el("swap").addEventListener("click",()=>{chosen.reverse();selectPair()});
el("data").remove();
el("pickers").hidden=rows.length<3;
picks.forEach((picker,side)=>picker.addEventListener("change",()=>{
 const other=1-side;
 if(chosen[other]===Number(picker.value))chosen[other]=chosen[side];
 chosen[side]=Number(picker.value);selectPair();
}));
play.addEventListener("click",toggle);
prev.addEventListener("click",()=>locate(frame-1));
next.addEventListener("click",()=>locate(frame+1));
timeline.addEventListener("input",()=>locate(Number(timeline.value)));
el("pair").addEventListener("click",()=>view(false));
el("wipe").addEventListener("click",()=>view(true));
el("split").addEventListener("input",e=>el("stage").style.setProperty("--split",e.target.value+"%"));
document.addEventListener("keydown",e=>{
 if(!ready||e.ctrlKey||e.metaKey||e.altKey||e.target.closest("input,select,button,a"))return;
 if(e.code==="Space")toggle();
 else if(e.key==="ArrowLeft")locate(frame-1);
 else if(e.key==="ArrowRight")locate(frame+1);
 else return;
 e.preventDefault();
});
document.addEventListener("visibilitychange",()=>{if(document.hidden&&active)locate(frame)});
window.addEventListener("pagehide",e=>{stop();if(!e.persisted)for(const url of cache.values())URL.revokeObjectURL(url)});
view(matchMedia("(max-width:680px)").matches);
selectPair();
</script>
</body></html>
'''


PRO_STYLE = """
.c4{--color:#f9b5cf}
@media(min-width:881px){
 .groups-5 .cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
 .groups-5 th+th,.groups-5 td{padding-left:7px}
 .groups-5 .data{padding:18px}
 .groups-5 .data-top{min-height:56px}
 .groups-5 table{font-variant-numeric:tabular-nums}
 .groups-5 .data[data-i="4"]{grid-column:1/-1;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 48px;align-items:center}
 .groups-5 .data[data-i="4"] table{grid-column:2;grid-row:1/3}
 .groups-5 .data[data-i="4"] .data-top{margin-bottom:0}
 .groups-5 .data[data-i="4"] .save{margin-top:0}
}
@media(min-width:1090px){
 .groups-5 thead small{display:inline}
 .groups-5 tbody th,.groups-5 td{font-size:15px}
 .groups-5 td small{font-size:12px}
}
@media(min-width:881px) and (max-width:990px){
 .groups-5 .data{padding:12px}
 .groups-5 td small{font-size:10px}
 .groups-5 .data[data-i="4"]{column-gap:32px}
}
@media(max-width:420px){
 .groups-5 .badge{font-size:10px;padding-right:4px}
 .groups-5 .pickers select{font-size:12px}
}
"""


def comparison_template(pro=False):
    """Keep legacy HTML byte-compatible. Shorten only the on-screen badge and option names."""
    if not pro:
        return TEMPLATE
    return (TEMPLATE.replace("</style>", PRO_STYLE + "</style>")
            .replace("document.createTextNode(row.label)", "document.createTextNode(row.shortLabel||row.label)")
            .replace("new Option(row.label,i)", "new Option(row.shortLabel||row.label,i)")
            .replace("預填單價僅供試算", "未填時租時不估價。預填單價僅供試算"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=HERE)
    parser.add_argument("--add", action="append", default=[], metavar="EVIDENCE_FOLDER")
    parser.add_argument("--rate", action="append", default=[], metavar="FOLDER=YUAN_PER_HOUR")
    parser.add_argument("--out", type=Path, default=HERE / "MAGI2-實機試片比較.html")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--with-4090", action="store_true", help="Require measured RTX 4090 non-D evidence")
    mode.add_argument("--only-three", action="store_true", help="Regression with 4090 D / 5090 / 3090 only")
    parser.add_argument("--with-pro6000", action="store_true", help="Require the real, uncapped 96 GB group")
    args = parser.parse_args()
    require_fifth = args.with_pro6000 or any(value.startswith(FIFTH + "=") for value in args.rate)
    devices = choose_devices(args.evidence, args.add, args.with_4090, args.only_three, require_fifth)
    rates = hourly_rates(devices, args.rate)
    groups = [read_device(args.evidence, slug, rates.get(slug), i) for i, slug in enumerate(devices)]
    cards = "".join(card(g, i) for i, g in enumerate(groups))
    fields = [{k: g[k] for k in ("id", "label", "sha256", "data")} for g in groups]
    if FIFTH in devices:
        fields[devices.index(FIFTH)]["shortLabel"] = PRO_SHORT
    data = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    page = comparison_template(FIFTH in devices).replace("@@CARDS@@", cards).replace("@@DATA@@", data)
    notes = []
    for g in groups:
        a, b = (run["version"] for run in g["runs"])
        label = g["label"].removeprefix("RTX ")
        if g["slug"] == FOURTH:
            label += "（非 D）"
        elif g["slug"] == FIFTH:
            label = PRO_SHORT
        line = (f"{label} 兩次都用 {a}" if a == b
                else f"{label} 的快捷台用 {a}，原生 API 用 {b}")
        notes.append(line + ("，另有 Ampere 相容層" if g["slug"] == "rtx3090-stream" else ""))
    page = page.replace("@@COUNT@@", str(len(groups))).replace("@@BASELINES@@", html.escape("。".join(notes) + "。"))
    args.out.write_text(page, encoding="utf-8")
    print(args.out.name, args.out.stat().st_size, "bytes")
    for g in groups:
        print(g["id"], g["label"], g["rate"], [run["seconds"] for run in g["runs"]], g["sha256"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Comparison not generated: {exc}") from exc
