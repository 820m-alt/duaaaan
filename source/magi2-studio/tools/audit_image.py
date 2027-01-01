"""Read-only checks on a fresh AutoDL build instance. Never print secrets or modify files."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOS = {
    "ComfyUI": ("Comfy-Org/ComfyUI", "a277b5bf213e8a44fa34817b7770b54f86ef4cea"),
    "MAGI-2-preview": ("SandAI-org/MAGI-2-preview", "f68a0f9bbccbea56e0177a9bd912abc3b18ffe61"),
}
ED = {
    "fitq": ("neural-dreamer/comfyui-nd-magi2-offload", "6e1c64eff17e1cd631332336bbb72b6e6ab1a491"),
    "int8": (
        "hiddenswitch/forks-pip-and-uv-installable-ComfyUI",
        "bbd354d4a59212c8a725d03437cf9ea38a0f390e",
    ),
    "pro": ("Colnb83/comfyui-magi2-native", "dc3b74587ba03c28463e80ae0ef18a70d7445ba6"),
    "24g": ("neural-dreamer/comfyui-nd-magi2-offload","6e1c64eff17e1cd631332336bbb72b6e6ab1a491"),
    "stream": ("neural-dreamer/comfyui-nd-magi2-offload", "6e1c64eff17e1cd631332336bbb72b6e6ab1a491"),
    "lite": ("neural-dreamer/comfyui-nd-magi2-offload", "6e1c64eff17e1cd631332336bbb72b6e6ab1a491"),
}


def check_tree(edition):
    flags = []
    if edition == "fitq":
        for filename in (
            "bridge.py",
            "fast.py",
            "fitq_comfy/NOTICE",
            "fitq_comfy/LICENSE",
            "fitq_comfy/csrc/fitq_kernels_v2.cu",
        ):
            if not (ROOT / "extensions/preview_fitq" / filename).is_file():
                flags.append("缺少 FITQ 解码器文件 " + filename)
    if edition in ("stream","24g") and (ROOT / "resources/adapter/lora_v2_8nfe.pt").exists():
        import hashlib

        with (ROOT / "resources/adapter/lora_v2_8nfe.pt").open("rb") as fp:
            if (
                hashlib.file_digest(fp, "sha256").hexdigest()
                != "65e25c351713937f58d981e1a896ff8ebf6126b1f110046c0ffdc03a82d807cd"
            ):
                flags.append("适配器校验失败")
    for name in (
        "frontend/dist/index.html",
        "frontend/public/snowline.png",
        "backend/app.py",
        "licenses/Stability-AI-Community-License.txt",
        "NOTICE",
        "00-开始使用-MAGI-2.ipynb",
        "studio",
        "docs/commands-checklist.md",
        "docs/api-usage.md",
        "docs/credits.md",
        "docs/faq.md",
    ):
        if not (ROOT / name).is_file():
            flags.append("缺少 " + name)
    book = ROOT / "00-开始使用-MAGI-2.ipynb"
    if book.exists():
        for c in json.loads(book.read_text())["cells"]:
            if c["cell_type"] == "code":
                ast.parse("".join(c["source"]))
                if c["outputs"] or c["execution_count"] is not None:
                    flags.append("笔记本存在已执行内容")
    forbidden = {
        ".env",
        ".npmrc",
        "access.key",
        "studio.sqlite3",
        "studio.sqlite3-shm",
        "studio.sqlite3-wal",
        ".git-credentials",
        "config.json.secret",
        "id_rsa",
        "id_ed25519",
        "magi2studio.db",
    }
    for sub in ("runtime", "data", "weights", "models", "frontend/node_modules"):
        if (ROOT / sub).exists():
            flags.append(f"不应分发 {sub}")
    for d in (
        ROOT / "backend",
        ROOT / "tools",
        ROOT / "frontend/dist",
        ROOT / "resources",
        ROOT / "examples",
        ROOT / "docs",
        ROOT / "scripts",
    ):
        for p in d.rglob("*"):
            if not p.is_file():
                continue
            if p.name in forbidden or p.suffix.lower() in {
                ".sqlite3",
                ".db",
                ".ckpt",
                ".pth",
                ".safetensors",
                ".key",
                ".pem",
                ".part",
            }:
                flags.append("可疑文件 " + str(p.relative_to(ROOT)))
            elif p.suffix in {".md", ".sh", ".js", ".py", ".json", ".html", ".jsx"}:
                raw = p.read_bytes()
                if re.search(
                    rb"(?:-----BEGIN [A-Z ]{0,25}PRIVATE KEY-----|hf_[A-Za-z0-9]{25,}|gh[pousr]_[A-Za-z0-9]{25,}|sk-[A-Za-z0-9_\-]{32,}|ssh -p [0-9]+ root@|/home/[^/]+/Documents/)",
                    raw,
                ):
                    flags.append("复查敏感内容 " + str(p.relative_to(ROOT)))
    for case in (ROOT / "examples" / edition).glob("*.api.json"):
        g = json.loads(case.read_text())
        if "prompt" not in g or "14" not in g["prompt"]:
            flags.append("工作流无输出 " + case.name)
    return flags


def check_host(edition):
    flags = []
    base = ROOT.parent
    slug, rev = ED[edition]
    repos = dict(REPOS)
    if edition == "int8":
        repos.pop("ComfyUI")
        if not (ROOT / ".int8-venv/bin/comfyui").is_file():
            flags.append("未找到独立 INT8 引擎")
    if edition in ("stream","24g"):
        repos["MAGI-2-Preview-Distill"] = (
            "feifeibear/MAGI-2-Preview-Distill",
            "9a7c89b0109ef2983ded1a233b198205df4ec7f2",
        )
    if (
        edition == "fitq"
        and (base / "ComfyUI/custom_nodes/preview_fitq").resolve()
        != (ROOT / "extensions/preview_fitq").resolve()
    ):
        flags.append("FITQ 自定义节点链接缺失或不正确")
    repos["HiddenSwitch-ComfyUI" if edition == "int8" else slug.split("/")[1]] = slug, rev
    for name, (project, sha) in repos.items():
        folder = base / name
        if not (folder / ".git").is_dir():
            flags.append("缺少 Git 仓库 " + name)
            continue

        def git(*argv):
            return subprocess.check_output(["git", "-C", str(folder), *argv], text=True).strip()

        if git("rev-parse", "HEAD") != sha:
            flags.append("提交号不符 " + name)
        if git("remote", "get-url", "origin").removesuffix(".git") != "https://github.com/" + project:
            flags.append("复查仓库源 " + name)
        if git("status", "--porcelain", "--untracked-files=no"):
            flags.append("上游已修改 " + name)
    for rel in (
        ".bash_history",
        ".zsh_history",
        ".netrc",
        ".git-credentials",
        ".docker/config.json",
        ".cache/huggingface/token",
        ".config/huggingface/token",
        ".ssh/id_rsa",
        ".ssh/id_ed25519",
        ".python_history",
        ".ipython/profile_default/history.sqlite",
    ):
        if (base / rel).is_file() and (base / rel).stat().st_size > 0:
            flags.append("复查系统盘 " + rel)
    for f in (base / ".ssh").glob("authorized_keys*"):
        if re.search(
            r"(?m)^\s*(?!#).*?(?:ssh-rsa |ssh-ed25519 |ecdsa-sha2-)", f.read_text(errors="ignore")
        ):
            flags.append("复查系统盘 SSH 公钥 " + f.name)
    return flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", action="store_true")
    ap.add_argument(
        "--edition",
        choices=tuple(ED),
        default=(ROOT / "edition.txt").read_text().strip() if (ROOT / "edition.txt").exists() else "pro",
    )
    args = ap.parse_args()
    flags = check_tree(args.edition)
    if args.host:
        flags += check_host(args.edition)
    if flags:
        print("\n".join(flags))
        return 1
    print("PASS", args.edition, "项目发布清单" + ("及主机常见残留项" if args.host else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
