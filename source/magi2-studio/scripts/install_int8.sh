#!/usr/bin/env bash
# Called by setup_host.sh for a fresh INT8 installation only.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"
FORK=${1:?需要指定 HiddenSwitch 仓库}
test "$(git -C "$FORK" rev-parse HEAD)" = bbd354d4a59212c8a725d03437cf9ea38a0f390e
PY=${PYTHON:-python3}
ENGINE=${INT8_VENV:-$ROOT/.int8-venv}
WEB=${STUDIO_WEB_VENV:-$ROOT/.venv}
[[ "$ENGINE" = /* && "$ENGINE" != "/" && "$WEB" = /* && "$WEB" != "/" && "$(realpath -m "$ENGINE")" != "$(realpath -m "$WEB")" ]] || { echo "INT8 引擎需要独立的绝对路径" >&2;exit 2; }
if [[ ! -e "$ENGINE" ]];then
    "$PY" -m venv --system-site-packages "$ENGINE"
    echo 2.12.1 > "$ENGINE/.magi2-int8"
fi
[[ -f "$ENGINE/.magi2-int8" && "$(cat "$ENGINE/.magi2-int8")" == 2.12.1 ]] || { echo "请指定新的 INT8_VENV 目录" >&2;exit 2; }
if [[ ! -e "$WEB" ]]; then "$PY" -m venv "$WEB";fi
"$WEB/bin/python" -m pip install --no-cache-dir -r backend/requirements.txt av==18.1.1 numpy==2.2.6
"$WEB/bin/python" -m pip check
P=$ENGINE/bin/python
if ! "$P" -c 'import importlib.metadata as m;assert m.version("torch")=="2.12.1+cu130" and m.version("torchvision")=="0.27.1+cu130"' 2>/dev/null;then
    "$P" -m pip install --no-cache-dir 'torch==2.12.1+cu130' 'torchvision==0.27.1+cu130' --index-url https://download.pytorch.org/whl/cu130
fi
opts=()
if [[ "${PIP_NO_INDEX:-0}" = 1 ]];then opts+=(--no-build-isolation);fi
"$P" -m pip install --no-cache-dir "${opts[@]}" -r resources/int8-cu130.txt "$FORK"
"$P" -m pip check
"$P" -c 'import importlib.metadata as m,torch;assert m.version("comfyui")=="0.50.0.4" and hasattr(torch,"_grouped_mm"); print("INT8 ComfyUI",m.version("comfyui"),"torch",torch.__version__)'
