#!/usr/bin/env python3
"""Check local MP4 dimensions, timing and whether audio samples are nonzero.

Does not call an inference service or modify media.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from array import array
from fractions import Fraction
from pathlib import Path


def measure(path, size="540p", portrait=False, fps=12.5, seconds=5.0):
    path = Path(path).resolve()
    if path.suffix.lower() != ".mp4" or not path.is_file():
        raise ValueError("请选择已有的本地 MP4 文件")
    base = ["-v", "error", "-protocol_whitelist", "file,pipe", "-f", "mp4"]
    query = [
        "ffprobe",
        *base,
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(path),
    ]
    info = json.loads(
        subprocess.run(query, check=True, timeout=90, capture_output=True).stdout
    )
    streams = info.get("streams", [])
    picture = next((s for s in streams if s["codec_type"] == "video"), None)
    sound = next((s for s in streams if s["codec_type"] == "audio"), None)
    if picture is None or sound is None:
        raise ValueError("缺少视频或音频流")
    width, height = {"540p": (896, 512), "720p": (1280, 720)}[size]
    if portrait:
        width, height = height, width
    rate = float(Fraction(picture["avg_frame_rate"]))
    whole = float(info["format"]["duration"])
    vdur = float(picture.get("duration") or whole)
    adur = float(sound.get("duration") or whole)
    issues = []
    if (picture["width"], picture["height"]) != (width, height):
        issues.append("画幅与目标不一致")
    if not math.isclose(rate, fps, abs_tol=0.025):
        issues.append("帧率与目标不一致")
    # Allow the VAE's 4-frame rounding, and container timebase rounding.
    tolerance = 4.0 / fps + 0.04
    if abs(vdur - seconds) > tolerance or abs(adur - seconds) > tolerance:
        issues.append("音轨或画面时长偏差大于此预设的容差")
    if abs(vdur - adur) > tolerance:
        issues.append("音画轨时长差异较大")
    if int(sound["channels"]) != 2:
        issues.append("没有检测到双声道")
    if int(sound["sample_rate"]) != 44100:
        issues.append("采样率与 44.1 kHz 目标不符")
    # Decode both streams, inspect signed PCM without retaining any media on disk.
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-xerror",
            *base,
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-f",
            "null",
            "-",
        ],
        check=True,
        timeout=300,
        capture_output=True,
    )
    pcm = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-xerror",
            *base,
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-vn",
            "-t",
            str(min(31, seconds + 1)),
            "-f",
            "s16le",
            "-c:a",
            "pcm_s16le",
            "pipe:1",
        ],
        check=True,
        timeout=90,
        capture_output=True,
    ).stdout
    waves = array("h", pcm)
    if sys.byteorder != "little":
        waves.byteswap()
    peak = max((abs(value) for value in waves), default=0)
    rms = math.sqrt(sum(v * v for v in waves) / max(1, len(waves)))
    if peak == 0:
        issues.append("音轨为空或所有样本都是静音")
    elif rms < 4:
        issues.append("音量非常低，请人工试听")
    return {
        "file": path.name,
        "video": picture["codec_name"],
        "audio": sound["codec_name"],
        "width": picture["width"],
        "height": picture["height"],
        "fps": round(rate, 4),
        "video_seconds": round(vdur, 4),
        "audio_seconds": round(adur, 4),
        "channels": int(sound["channels"]),
        "sample_rate": int(sound["sample_rate"]),
        "peak_pcm16": peak,
        "rms_dbfs": round(20 * math.log10(rms / 32768), 2) if rms else None,
        "tolerance_s": round(tolerance, 3),
        "issues": issues,
        "note": "技术检查不能判断内容准确性、口型或视听事件是否同步，仍需人工回放。",
    }


def main():
    p = argparse.ArgumentParser(
        description="仅解析本地 MP4，核对音轨、画幅、帧率和时长。"
    )
    p.add_argument("path", type=Path)
    p.add_argument("--size", choices=("540p", "720p"), default="540p")
    p.add_argument("--portrait", action="store_true")
    p.add_argument("--fps", type=float, choices=(12.5, 25), default=12.5)
    p.add_argument("--seconds", type=float, default=5.0)
    a = p.parse_args()
    try:
        if not 1 <= a.seconds <= 30:
            raise ValueError("检查器面向 1 至 30 秒的本地视频")
        report = measure(a.path, a.size, a.portrait, a.fps, a.seconds)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int(bool(report["issues"]))
    except (
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        ZeroDivisionError,
    ) as e:
        print("文件检查失败", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
