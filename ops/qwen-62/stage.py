#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2027 820m-alt and contributors
"""Create a separate Preview-only ND node with a 62-block Qwen text path.
No checkpoint surgery, no changes to the original installation. See README.md.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import hashlib
import json
import os
import shutil
import tempfile

PACK = "comfyui-nd-magi2-offload"
LOADER = "nvfp4_qwen.py"
PIN = "6e1c64eff17e1cd631332336bbb72b6e6ab1a491"
HF_SHA = "cf085792cb59e5bdf9b88a3d20bd353892289d054662a9c2b662221b97caefba"
WEIGHTS_SHA = "129a58cb29b8f89ea8bc64daf508d8e45d0b7b8dd9a0363bc7d7a99e0834be96"
PINS = {
    "assets/qwen35/config.json": {"db5c35e31ef630b3ef98764c005785d4df079b4b816d2ba9a8c3b656ae690d78"},
    "assets/qwen35/tokenizer.json": {"ab9bb5518649e876e12f412c37db2de9edfac106bb78d0a6c5b22b12d796f848"},
    "assets/qwen35/tokenizer_config.json": {"1e897e2f72269e4489a9bc3978aa718a2b17f62a09892693d664656b44f71e3a"},
    "assets/qwen35/vocab.json": {"ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003"},
    "nodes_model.py": {"a19d0321fc037a316d7f113fcd31c4a94032eaa76c47aabcbf9d7f435b9e202f"},
    LOADER: {"2d45bc7e3b12c7a7568638a7d7b7ab5e5c1a8fa19ed92bde5f35ff8f47248be2",
             "1228ae333c46b71af7137e1bf83b26351b973c5f64257a3f69bbd4fcde7ee152"},
    "vendor/magi2/inference/model/qwen35.py": {
        "b1f7481b865d8cdba58bbf5f96d742fdd50603f743424b9f2acf39e4cc9133fc",
        "7799ca2358cad6afed9775ac5f7c28fc6e957dece3318c2df5fe35583234e387"},
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(pack):
    for name, digests in PINS.items():
        f = pack/name
        need(f.is_file() and not f.is_symlink() and sha(f) in digests, "不匹配的 ND 文件 " + name)
    cfg = json.loads((pack/"assets/qwen35/config.json").read_bytes())["text_config"]
    need(cfg["hidden_size"] == 5120 and cfg["num_hidden_layers"] == 64, "仅适配原版 64 层 Qwen3.5-27B")
    for name in ("LICENSE", "NOTICE", "assets/qwen35/tokenizer.json"):
        need((pack/name).is_file(), "缺少 " + name)


def replace_once(text, old, new):
    need(text.count(old) == 1, "ND 源码与固定版本不一致")
    return text.replace(old, new)


def patch(source):
    modified = replace_once(source,
        "def load_nvfp4_text_model(weights: str, tokenizer_dir: str):",
        "def load_nvfp4_text_model(weights: str, tokenizer_dir: str, *, stop_at_62: bool = False):")
    modified = replace_once(modified, "        model = Qwen3_5TextModel(text_config)\n", '''
        model = Qwen3_5TextModel(text_config)
        if stop_at_62:
            # Preview consumes decoder 62 before the language tower's final norm.
            # Trim meta modules before reading any tensors. Retain the first 62
            # entries of the original hybrid attention schedule without reindexing.
            import hashlib
            import inspect
            from pathlib import Path
            with Path(inspect.getfile(Qwen3_5TextModel)).open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != "__TRANSFORMERS_SHA__":
                    raise RuntimeError("Qwen 62 requires the verified Transformers 5.13.1 implementation")
            if (len(model.layers) != 64 or text_config.hidden_size != 5120
                    or text_config.num_hidden_layers != 64
                    or len(text_config.layer_types) != 64):
                raise RuntimeError("Expected the fixed 64-block 5120-wide text encoder")
            model.layers = model.layers[:62]
            model.norm = nn.Identity()
            # Keep config.num_hidden_layers at 64. The pinned implementation iterates
            # the supplied ModuleList. This preserves RoPE and original layer types.
            model._magi62 = True
'''.replace("__TRANSFORMERS_SHA__", HF_SHA))
    modified = replace_once(modified,
        "    model = load_nvfp4_text_model(weights, tok_dir)\n",
        '''    direct = os.getenv("MAGI_PREVIEW_TAP62") == "1"
    if direct and skip_layer != 2:
        raise ValueError("The 62-block path is only defined for MAGI-2 Preview skip_layer=2")
    model = load_nvfp4_text_model(weights, tok_dir, stop_at_62=direct)
    if direct:
        def only_last_hidden_state(module, args, kwargs):
            kwargs.update(use_cache=False, output_hidden_states=False, return_dict=True)
            return args, kwargs
        model.register_forward_pre_hook(only_last_hidden_state, with_kwargs=True)
        skip_layer = 0
        log.info("[MAGI-2 Preview] Qwen 62/64; pre-norm output; no all-layer history")
''')
    modified = ("# MODIFIED by 820m-alt: optional MAGI-2 Preview text feature at block 62.\\n"
                "# Upstream neural-dreamer " + PIN + ", Apache-2.0; see accompanying NOTICE.\\n").replace("\\n", "\n") + modified
    compile(modified, LOADER, "exec")
    return modified


def stage(source, dest):
    source = source.expanduser().resolve(strict=True)
    dest = dest.expanduser().absolute()
    need(not os.path.lexists(dest), "仅接受新目录，不覆盖旧版本")
    dest = dest.parent.resolve(strict=True)/dest.name
    need(not dest.is_relative_to(source) and not source.is_relative_to(dest), "请将新工作区放在源码目录外")
    validate(source)
    original = source/LOADER
    new = patch(original.read_text())
    def ignore(folder, names):
        return [n for n in names if n.startswith(".") or n == "__pycache__" or
                (Path(folder)/n).is_symlink() or (Path(folder)/n).suffix.lower() in
                {".log", ".pt", ".pth", ".gguf", ".safetensors", ".bin", ".db", ".sqlite", ".pyc"}]
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".magi62-") as t:
        node = Path(t)/PACK
        shutil.copytree(source, node, ignore=ignore)
        validate(node)
        (node/LOADER).write_text(new)
        record = dict(nd=PIN, mode="optional", modified=LOADER, before=sha(original),
                      after=sha(node/LOADER), required_transformers_file=HF_SHA)
        (node/"MAGI_PREVIEW_62.json").write_text(json.dumps(record,indent=2)+"\n")
        need(not os.path.lexists(dest), "目标已存在")
        node.rename(dest)
    return record


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    os.umask(0o077)
    print(json.dumps(stage(a.source,a.out),indent=2))


if __name__ == "__main__":
    main()
