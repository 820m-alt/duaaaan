#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""One Stream workspace per physical card, no model parallelism or automatic startup."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ACTIONS = ("plan", "start", "status", "probe", "history", "key", "stop")
UUID = re.compile(r"GPU-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


def device_uuid(index, listing):
    cards = {}
    for item in listing.strip().splitlines():
        slot, uuid, name, total = [part.strip() for part in item.split(",")]
        if not slot.isdecimal() or not UUID.fullmatch(uuid) or not total.isdecimal():
            raise ValueError("Invalid NVIDIA device listing")
        if int(slot) in cards or uuid.lower() in {row[0].lower() for row in cards.values()}:
            raise ValueError("Ambiguous device listing")
        cards[int(slot)] = (uuid, name, int(total))
    if index not in cards:
        raise ValueError("No such nvidia-smi index")
    specs = {c[1:] for c in cards.values()}
    if len(specs) != 1 or not 28 * 1024 < cards[index][2] <= 40 * 1024:
        raise ValueError("Only identical 32 GB class GPUs are covered by this experiment")
    return cards[index][0]


def settings(index, root, weights):
    if not 0 <= index <= 63:
        raise ValueError("Choose an nvidia-smi index from 0 to 63")
    home = (Path(root).resolve() / f"gpu-{index}")
    weights = Path(weights).resolve()
    if home.is_symlink() or home.is_relative_to(weights) or weights.is_relative_to(home):
        raise ValueError("Keep a separate real workspace outside the shared model directory")
    return dict(MAGI_EDITION="stream", MAGI_HOME=str(home), WEIGHTS_DIR=str(weights),
                MAGI_READONLY="1", PORT=str(16006 + index), COMFY_PORT=str(18188 + index))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gpu", type=int, help="physical index reported by nvidia-smi")
    parser.add_argument("action", nargs="?", choices=ACTIONS, default="plan")
    parser.add_argument("--studio", type=Path, default=Path.cwd())
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    args = parser.parse_args()
    changes = settings(args.gpu, args.work, args.models)
    if args.action == "plan":
        print(json.dumps(changes, indent=2, ensure_ascii=False))
        return
    studio = args.studio.resolve(strict=True)
    if (studio/"edition.txt").read_text().strip() != "stream":
        raise ValueError("Expected an installed Stream workspace")
    env = {**os.environ, **changes}
    if args.action == "start":
        if "CUDA_VISIBLE_DEVICES" in env or "HIP_VISIBLE_DEVICES" in env:
            raise ValueError("Device mask already set. Use the original assigned environment directly.")
        if any(env.get(k) for k in ("STUDIO_PORTAL", "MAGI_LOCAL", "STUDIO_LEGACY_ROOT",
                                     "STUDIO_WEB_VENV", "STREAM_LIMIT_GIB")):
            raise ValueError("Use a regular Stream installation without runtime overrides")
        listing = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,uuid,name,memory.total",
             "--format=csv,noheader,nounits"], text=True, timeout=12)
        env["CUDA_VISIBLE_DEVICES"] = device_uuid(args.gpu, listing)
        # Confirm visibility in the actual Python environment before launching either service.
        subprocess.run([str(studio/".venv/bin/python"), "-c",
                        "import torch,sys; sys.exit(int(not torch.cuda.is_available() or torch.cuda.device_count()!=1))"],
                       cwd=studio, env=env, check=True, timeout=90)
        if not Path(env["WEIGHTS_DIR"]).is_dir():
            raise ValueError("No shared model directory")
        plan = subprocess.check_output(["./studio", "weights", "--plan"],
                                       cwd=studio, env=env, text=True, timeout=90)
        data = json.loads(plan)
        if data["missing_bytes"] or data["unverified"]:
            raise ValueError("Stop and verify the shared model set in one workspace first")
    if args.action in ("status", "probe", "history", "stop"):
        details = json.loads((Path(env["MAGI_HOME"])/"state/process.json").read_text())
        pid = int(details["pid"])
        if (pid < 2 or details["edition"] != "stream" or details["port"] != int(env["PORT"])
                or details.get("web")):
            raise ValueError("The running workspace does not match this lane")
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        if os.fsencode(studio/"tools/cli.py") not in cmdline or b"serve" not in cmdline:
            raise ValueError("No matching local Studio service")
    if args.action == "key" and not sys.stdout.isatty():
        raise ValueError("Only view the access code inside a private terminal")
    command = [str(studio/"studio"), args.action]
    if args.action == "probe":
        command.append("--wait")
    os.chdir(studio)
    os.execve(command[0], command, env)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        sys.exit(f"Stream workspace: {exc}")
