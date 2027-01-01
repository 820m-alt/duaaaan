"""Emit or submit one of the five provided native ComfyUI graphs to loopback."""

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

from models import MODELS, ROOT, items

PRESETS = {
    "probe": ("00-latent-only", None),
    "check": ("00-load-check", "text"),
    "text": ("01-text", "text"),
    "image": ("02-image", "image"),
    "refine": ("03-image-refiner", "refiner"),
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=PRESETS)
    p.add_argument("--prompt")
    p.add_argument("--seed", type=int)
    p.add_argument("--image", help="INT8_HOME/input 下的文件名")
    p.add_argument(
        "--submit",
        action="store_true",
        help="实际提交到本机的独立 ComfyUI。默认只打印请求体",
    )
    args = p.parse_args()
    name, tier = PRESETS[args.task]
    if tier is None and any(
        x is not None for x in [args.prompt, args.image, args.seed]
    ):
        p.error("probe 不能指定提示词、种子或图片")
    body = json.loads((ROOT / "workflows" / (name + ".api.json")).read_text())
    graph = body["prompt"]
    if args.prompt is not None:
        if not args.prompt.strip() or len(args.prompt) > 5000:
            p.error("描述需为 1 至 5000 字符")
        graph["5"]["inputs"]["prompt" if tier in ("image", "refiner") else "text"] = (
            args.prompt
        )
    if args.seed is not None:
        if not 0 <= args.seed < 2**53 - 1:
            p.error("种子范围为 0 到 9007199254740990")
        graph["13"]["inputs"]["noise_seed"] = args.seed
        if "43" in graph:
            graph["43"]["inputs"]["noise_seed"] = args.seed + 1
    if args.image:
        if tier not in ("image", "refiner"):
            p.error("仅 image 或 refine 支持首帧")
        if Path(args.image).name != args.image or Path(
            args.image
        ).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            p.error("请指定 input 下的单个静态图片文件名")
        graph["9"]["inputs"]["image"] = args.image
    if not args.submit:
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return
    if tier in ("image", "refiner"):
        pic = MODELS.parent / "input" / graph["9"]["inputs"]["image"]
        if not pic.is_file() or pic.is_symlink():
            sys.exit("请先把首帧复制到 " + str(pic))
    for row in items(tier) if tier else []:
        path = MODELS / row["path"]
        if not path.is_file() or path.stat().st_size != row["bytes"]:
            sys.exit(
                "缺少模型或大小不符，请执行 ./int8 verify "
                + tier
                + " 检查 "
                + row["path"]
            )
    import requests

    port = int(os.getenv("INT8_PORT", "8198"))
    if not 1024 <= port <= 65535:
        sys.exit("端口超出范围")
    url = f"http://127.0.0.1:{port}"
    with requests.Session() as s:
        s.trust_env = False
        r = s.get(
            url + "/api/object_info/EmptyMagi2Latent", timeout=15, allow_redirects=False
        )
        if r.status_code != 200 or "EmptyMagi2Latent" not in r.json():
            sys.exit("本地服务未注册本分支的 EmptyMagi2Latent 节点")
        uid = str(uuid.uuid4())
        print(
            f"prompt_id={uid}，如网络中断请先检查队列，避免重复提交。",
            file=sys.stderr,
            flush=True,
        )
        r = s.post(
            url + "/api/prompt",
            json={**body, "prompt_id": uid},
            timeout=60,
            allow_redirects=False,
        )
        if r.status_code != 200:
            sys.exit(r.text[:800])
        print(json.dumps(r.json(), ensure_ascii=False))


if __name__ == "__main__":
    main()
