#!/usr/bin/env bash
# Clean Linux x86-64 host or the official AutoDL PyTorch image.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
if [[ -x /root/miniconda3/bin/python ]]; then export PATH="/root/miniconda3/bin:$PATH"; fi
EDITION=${1:-${MAGI_EDITION:-pro}}
BASE=${INSTALL_PARENT:-$(dirname "$ROOT")}
COMFY_DIR=${COMFY_DIR:-$BASE/ComfyUI}
PY=${PYTHON:-python3}
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
if [[ ! -d "$BASE" ]]; then mkdir -p "$BASE"; fi
if [[ "$EDITION" == pro ]];then
    PACK=Colnb83/comfyui-magi2-native
    REF=dc3b74587ba03c28463e80ae0ef18a70d7445ba6
    OTHER=comfyui-nd-magi2-offload
elif [[ "$EDITION" == lite || "$EDITION" == stream || "$EDITION" == fitq ]];then
    PACK=neural-dreamer/comfyui-nd-magi2-offload
    REF=6e1c64eff17e1cd631332336bbb72b6e6ab1a491
    OTHER=comfyui-magi2-native
elif [[ "$EDITION" == int8 ]];then
    PACK=hiddenswitch/forks-pip-and-uv-installable-ComfyUI
    REF=bbd354d4a59212c8a725d03437cf9ea38a0f390e
    OTHER=unused
else
    echo "用法 ./studio setup pro|lite|stream|int8|fitq" >&2
    exit 2
fi
if [[ -f "$ROOT/edition.txt" && "$(cat "$ROOT/edition.txt")" != "$EDITION" ]];then
    echo '当前目录已经装有另一版本，请解压新副本并单独安装。' >&2
    exit 2
fi
if [[ -e "$COMFY_DIR/custom_nodes/$OTHER" || -L "$COMFY_DIR/custom_nodes/$OTHER" ]];then
    echo "检测到互斥的 $OTHER。请在新的父目录和独立 ComfyUI 中安装另一版本。"
    exit 2
fi
if [[ ! -f "$ROOT/frontend/dist/index.html" && "${STUDIO_UI_LATER:-0}" != 1 ]];then
    (cd frontend && npm ci && npm run build)
fi
"$PY" -c 'import platform,sys;assert sys.version_info[:2]==(3,12) and platform.machine()=="x86_64", "use Python 3.12 and Linux x86_64"'
checkout_repo(){
    local slug="$1" dst="$2" rev="$3"
    if [[ -d "$dst/.git" ]];then
        if [[ "$(git -C "$dst" rev-parse HEAD)" != "$rev" ]]; then
            echo "已有仓库版本不符，未作修改 $dst" >&2
            exit 2
        fi
    else
        if [[ -e "$dst" ]];then echo "该路径已有文件 $dst" >&2;exit 2;fi
        local stage
        stage=$(mktemp -d "$BASE/.studio-src.XXXXXXXX")
        git -C "$stage" init -q
        git -C "$stage" remote add origin "https://github.com/$slug.git"
        local pack="${STUDIO_GIT_CACHE:-$ROOT/vendor}/$rev.pack"
        if [[ -f "$pack" ]];then
            # A single shallow commit and precisely the objects reachable from its tree.
            git -C "$stage" index-pack --stdin < "$pack" >/dev/null
            printf '%s\n' "$rev" > "$stage/.git/shallow"
            git -C "$stage" fsck --no-dangling "$rev"
        else
            local delay
            for delay in 0 2 6;do
                sleep "$delay"
                git -C "$stage" fetch -q --depth=1 origin "$rev" && break
            done
        fi
        git -C "$stage" -c advice.detachedHead=false checkout -q --detach "$rev"
        test "$(git -C "$stage" rev-parse HEAD)" = "$rev"
        mv "$stage" "$dst"
    fi
    echo "$slug $(git -C "$dst" rev-parse HEAD)"
}
if [[ "$EDITION" == int8 ]];then
    checkout_repo "$PACK" "$BASE/HiddenSwitch-ComfyUI" "$REF"
    checkout_repo SandAI-org/MAGI-2-preview "$BASE/MAGI-2-preview" f68a0f9bbccbea56e0177a9bd912abc3b18ffe61
    bash "$ROOT/scripts/install_int8.sh" "$BASE/HiddenSwitch-ComfyUI"
    echo int8 > "$ROOT/edition.txt"
    echo "Studio INT8 安装完成，请先执行 ./studio weights --plan"
    exit 0
fi
checkout_repo Comfy-Org/ComfyUI "$COMFY_DIR" a277b5bf213e8a44fa34817b7770b54f86ef4cea
checkout_repo "$PACK" "$BASE/${PACK##*/}" "$REF"
checkout_repo SandAI-org/MAGI-2-preview "$BASE/MAGI-2-preview" f68a0f9bbccbea56e0177a9bd912abc3b18ffe61
if [[ ! -x .venv/bin/python ]];then
    "$PY" -m venv --system-site-packages .venv
fi
PY="$ROOT/.venv/bin/python"
if ! "$PY" -c 'import importlib.metadata as m;assert m.version("torch")=="2.12.1+cu130" and m.version("torchvision")=="0.27.1+cu130"' 2>/dev/null;then
    "$PY" -m pip install --no-cache-dir 'torch==2.12.1+cu130' 'torchvision==0.27.1+cu130' --index-url https://download.pytorch.org/whl/cu130
fi
"$PY" -m pip install --no-cache-dir -r backend/requirements.txt -r resources/runtime.txt \
    -r "$COMFY_DIR/requirements.txt" -r "$BASE/${PACK##*/}/requirements.txt"
"$PY" -c 'from transformers import Qwen3_5TextModel;import av,torch,triton,fastapi,torchvision;print("torch",torch.__version__,"triton",triton.__version__,"CUDA",torch.version.cuda);assert torch.version.cuda=="13.0"'
link="$COMFY_DIR/custom_nodes/${PACK##*/}"
if [[ ! -e "$link" && ! -L "$link" ]];then ln -s "$BASE/${PACK##*/}" "$link";fi
test "$(realpath "$link")" = "$(realpath "$BASE/${PACK##*/}")"
target="$COMFY_DIR/custom_nodes/studio_probe.py"
if [[ ! -e "$target" ]];then ln -s "$ROOT/tools/studio_probe.py" "$target";fi
cmp "$target" "$ROOT/tools/studio_probe.py"
if [[ "$EDITION" == fitq ]];then
    "$PY" tools/prepare_stream.py "$BASE/${PACK##*/}" "$ROOT"
    node="$COMFY_DIR/custom_nodes/preview_fitq"
    if [[ ! -e "$node" && ! -L "$node" ]];then ln -s "$ROOT/extensions/preview_fitq" "$node";fi
    test "$(realpath "$node")" = "$(realpath "$ROOT/extensions/preview_fitq")"
    test -f "$node/bridge.py"
fi
if [[ "$EDITION" == stream ]];then
    checkout_repo feifeibear/MAGI-2-Preview-Distill "$BASE/MAGI-2-Preview-Distill" 9a7c89b0109ef2983ded1a233b198205df4ec7f2
    "$PY" tools/prepare_stream.py "$BASE/${PACK##*/}" "$ROOT"
    node="$COMFY_DIR/custom_nodes/stream_nodes.py"
    if [[ ! -e "$node" ]];then ln -s "$ROOT/tools/stream_nodes.py" "$node";fi
    cmp "$node" "$ROOT/tools/stream_nodes.py"
fi
printf '%s\n' "$EDITION" > "$ROOT/edition.txt"
if [[ -f "$ROOT/00-开始使用-MAGI-2.ipynb" && ! -e "$BASE/00-开始使用-MAGI-2.ipynb" ]];then cp "$ROOT/00-开始使用-MAGI-2.ipynb" "$BASE/";fi
echo "Studio $EDITION 安装完成，模型需单独准备。运行 ./studio doctor 或 ./studio start"
