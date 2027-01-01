#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""將相容的本機 H.264 MP4 按指定順序無聲直拷拼接，核對每個封包與每幀畫面。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

MOV = ("-protocol_whitelist", "file", "-enable_drefs", "0", "-use_absolute_path", "0", "-f", "mov")
FFMPEG = ("ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", "-n")
FIELDS = (
    "codec_name", "codec_tag_string", "profile", "level", "width", "height", "pix_fmt",
    "field_order", "sample_aspect_ratio", "color_range", "color_space", "color_transfer",
    "color_primaries", "chroma_location", "has_b_frames", "extradata_hash",
    "r_frame_rate", "avg_frame_rate", "time_base",
)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def local_path(value, suffix, *, new=False):
    raw = os.fspath(value)
    check(not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw)
          and not raw.startswith(("//", "\\")) and not re.search(r"[\x00-\x1f\x7f]", raw),
          "僅接受本機檔案路徑，不能使用 URL、通訊協定或控制字元")
    path = Path(raw)
    check(path.suffix.lower() == suffix, f"需要 {suffix} 副檔名")
    check(not path.is_symlink(), f"不接受符號連結 {path.name}")
    if new:
        check(path.parent.is_dir(), f"請先建立輸出目錄 {path.parent}")
        check(not os.path.lexists(path), f"輸出已存在 {path.name}")
        return path.parent.resolve() / path.name
    check(path.is_file(), f"找不到一般檔案 {path.name}")
    return path.resolve()


def run(*args):
    # Arguments never pass through a shell. Relative concat names are generated internally.
    proc = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                          env={k: v for k, v in os.environ.items() if k != "FFREPORT"})
    if proc.returncode or proc.stderr.strip():
        detail = proc.stderr.decode("utf-8", "replace").strip()[:400]
        raise ValueError(f"{args[0]} 未通過檢查 {detail or proc.returncode}")
    return proc.stdout


def probe(path, fields, *options):
    return json.loads(run("ffprobe", "-v", "error", *MOV, *options, "-show_data_hash", "sha256",
                          "-show_entries", fields, "-of", "json", str(path)))


@dataclass
class Clip:
    settings: dict
    fps: Fraction
    tick: int
    first_dts: int
    packets: list[str]


def inspect(path, *, silent=False):
    fields = ",".join((*FIELDS, "codec_type", "start_pts", "duration_ts", "nb_frames"))
    streams = probe(path, f"stream={fields}:stream_disposition=attached_pic:stream_side_data=rotation")["streams"]
    videos = [s for s in streams if s["codec_type"] == "video"]
    check(len(videos) == 1 and (not silent or len(streams) == 1), f"{path.name} 的軌道數量不符")
    video = videos[0]
    check(video["codec_name"] == "h264" and video["codec_tag_string"] == "avc1"
          and video.get("extradata_hash") and not video.get("disposition", {}).get("attached_pic"),
          f"{path.name} 需要單一 H.264 avc1 視訊軌")
    check(not any(s.get("rotation", 0) for s in video.get("side_data_list", [])),
          f"{path.name} 有旋轉標記，請先統一方向")
    fps = Fraction(video["avg_frame_rate"])
    tb = Fraction(video["time_base"])
    check(tb.numerator == 1 and fps > 0 and Fraction(video["r_frame_rate"]) == fps,
          f"{path.name} 需要固定幀率與有效時間基")
    tick = 1 / (fps * tb)
    check(tick.denominator == 1 and video.get("start_pts") == 0,
          f"{path.name} 需要整數幀距且首幀時間為 0")
    tick = int(tick)
    packets = probe(path, "packet=pts,dts,duration,flags,data_hash", "-select_streams", "v:0")["packets"]
    n = len(packets)
    check(n and "K" in packets[0]["flags"] and n == int(video["nb_frames"])
          and video["duration_ts"] == n * tick, f"{path.name} 起始關鍵幀、幀數或時長不符")
    # Presentation order can differ from decode order when the encoder uses B-frames.
    first = packets[0]["dts"]
    check(sorted(p["pts"] for p in packets) == list(range(0, n * tick, tick))
          and all(p["dts"] == first + i * tick and p["duration"] == tick
                  for i, p in enumerate(packets)), f"{path.name} 存在變動幀距、重複幀時間或斷點")
    return Clip({k: video.get(k) for k in FIELDS}, fps, tick, first, [p["data_hash"] for p in packets])


def decoded(path, expected):
    # No frame duplication or dropping to compensate for muxer timing differences.
    data = run(*FFMPEG, *MOV, "-noautorotate", "-i", str(path), "-map", "0:v:0", "-an", "-sn",
               "-dn", "-fps_mode", "passthrough", "-f", "framehash", "-hash", "sha256", "pipe:1")
    hashes = [line.rsplit(b",", 1)[-1].strip() for line in data.splitlines()
              if line and not line.startswith(b"#")]
    check(len(hashes) == expected and all(re.fullmatch(b"[0-9a-fA-F]{64}", h) for h in hashes),
          f"{path.name} 解碼幀數或校驗值不符")
    return hashes


def compatible(reference, other, name):
    mismatch = [key for key in FIELDS if reference.settings[key] != other.settings[key]]
    if reference.first_dts != other.first_dts:
        mismatch.append("first_dts")
    check(not mismatch, f"{name} 與第一鏡不相容，請先統一 " + ", ".join(mismatch))


def publish(pairs):
    # Each staging directory is on its destination filesystem. link() fails atomically
    # if another writer creates the destination during validation.
    linked = []
    try:
        for staged, target in pairs:
            os.link(staged, target)
            linked.append((staged, target))
    except BaseException:
        for staged, target in reversed(linked):
            if target.exists() and os.path.samestat(staged.stat(), target.lstat()):
                target.unlink()
        raise


def export_tail(movie, count, png):
    source = (*MOV, "-i", str(movie), "-vf", f"select=eq(n\\,{count-1})")
    one = ("-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-frames:v", "1")
    run(*FFMPEG, *source, *one, "-c:v", "png", "-update", "1", "-f", "image2", str(png))
    check(png.is_file() and png.stat().st_size > 24, "尾幀匯出失敗")
    rgb = (*one, "-pix_fmt", "rgb24", "-f", "hash", "-hash", "sha256", "pipe:1")
    original = run(*FFMPEG, *source, *rgb)
    extracted = run(*FFMPEG, "-protocol_whitelist", "file", "-f", "image2", "-pattern_type",
                    "none", "-i", str(png), *rgb)
    check(original == extracted, "尾幀像素比對不符")


def tail_only(movie, output):
    source = local_path(movie, ".mp4")
    tail = local_path(output, ".png", new=True)
    count = len(inspect(source).packets)
    with tempfile.TemporaryDirectory(prefix=".assemble-", dir=tail.parent) as folder:
        png = Path(folder) / "last.png"
        export_tail(source, count, png)
        publish([(png, tail)])
    return dict(last_frame=tail.name, source_frames=count, rgb_identical=True)


def assemble(inputs, output, last_frame=None):
    check(len(inputs) >= 2, "至少需要兩支 MP4")
    sources = [local_path(x, ".mp4") for x in inputs]
    dest = local_path(output, ".mp4", new=True)
    tail = local_path(last_frame, ".png", new=True) if last_frame is not None else None
    check(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 ffmpeg 和 ffprobe")
    clips = [inspect(path) for path in sources]
    ref = clips[0]
    for path, clip in zip(sources, clips):
        compatible(ref, clip, path.name)
    scale = str(Fraction(ref.settings["time_base"]).denominator)
    copy = ("-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-map_metadata:s:v", "-1",
            "-map_chapters", "-1", "-c:v", "copy", "-avoid_negative_ts", "disabled",
            "-video_track_timescale", scale, "-movie_timescale", scale, "-f", "mp4")
    expected = []
    packet_hashes = []
    counts = [len(c.packets) for c in clips]
    with ExitStack() as stack:
        def private_dir(parent):
            return Path(stack.enter_context(tempfile.TemporaryDirectory(prefix=".assemble-", dir=parent)))

        stage = private_dir(dest.parent)
        lines = ["ffconcat version 1.0"]
        end_us = 0
        for i, (path, clip) in enumerate(zip(sources, clips)):
            # Strip each audio track first, so AAC padding or longer audio cannot delay the next shot.
            clean = stage / f"v{i:06d}.mp4"
            run(*FFMPEG, *MOV, "-i", str(path), *copy, str(clean))
            expected.extend(decoded(path, counts[i]))
            packet_hashes.extend(clip.packets)
            new_end = round(len(expected) * 1_000_000 / ref.fps)
            sec, usec = divmod(new_end - end_us, 1_000_000)
            lines.extend((f"file {clean.name}", f"duration {sec}.{usec:06d}"))
            end_us = new_end
        listing = stage / "cuts.ffconcat"
        listing.write_text("\n".join(lines) + "\n", encoding="ascii")
        joined = stage / "joined.mp4"
        run(*FFMPEG, "-protocol_whitelist", "file", "-f", "concat", "-safe", "1", "-auto_convert", "0",
            "-i", str(listing), *copy, "-movflags", "+faststart", str(joined))
        result = inspect(joined, silent=True)
        compatible(ref, result, "輸出影片")
        check(result.packets == packet_hashes, "H.264 封包或順序不符")
        check(decoded(joined, len(expected)) == expected, "輸出影像與原片逐幀比對不符")
        pairs = []
        if tail:
            png = private_dir(tail.parent) / "last.png"
            export_tail(joined, len(expected), png)
            pairs.append((png, tail))
        pairs.append((joined, dest))
        publish(pairs)
    return dict(output=dest.name, last_frame=tail.name if tail else None, source_frames=counts,
                frames=len(expected), fps=str(ref.fps), seconds=float(len(expected) / ref.fps),
                time_base=ref.settings["time_base"], frame_ticks=ref.tick, audio_tracks=0,
                packets_identical=True, decoded_frames_identical=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", metavar="SHOT.mp4", help="依剪輯順序列出原片")
    parser.add_argument("-o", "--out", "--output", dest="output", help="新 MP4 檔名")
    parser.add_argument("--last-frame", metavar="TAIL.png", help="另存最後一幀作為下一鏡參考")
    args = parser.parse_args()
    try:
        if args.output:
            result = assemble(args.inputs, args.output, args.last_frame)
        elif args.last_frame and len(args.inputs) == 1:
            result = tail_only(args.inputs[0], args.last_frame)
        else:
            parser.error("多鏡拼接需要 -o；單獨擷取尾幀請指定一支 MP4 和 --last-frame")
        print(json.dumps(result, ensure_ascii=False))
    except (KeyError, ValueError, OSError, ZeroDivisionError, subprocess.SubprocessError) as exc:
        sys.exit(f"未能完成，未覆寫原片。{exc}")


if __name__ == "__main__":
    main()
