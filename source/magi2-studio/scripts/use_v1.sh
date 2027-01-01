#!/usr/bin/env bash
# Reuse a stock Studio v1 cloud image without writing to its program or environments.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
OLD=${STUDIO_LEGACY_ROOT:-/root/magi2-studio}
[[ -f "$OLD/edition.txt" && -x "$OLD/.venv/bin/python" ]] || { echo '未找到原版 Studio，请用源码安装或从社区镜像创建实例。' >&2;exit 2; }
OLD=$(cd "$OLD" && pwd -P)
[[ "$ROOT" != "$OLD" ]] || { echo '请将升级包解压到独立目录，原版仍可直接运行 ./studio。' >&2;exit 2; }
export MAGI_EDITION=$(cat "$OLD/edition.txt")
case "$MAGI_EDITION" in
  pro|lite|stream) ;;
  *) echo '此兼容入口只支持云端 Pro、Lite、Stream v1。' >&2;exit 2;;
esac
export STUDIO_LEGACY_ROOT="$OLD" STUDIO_WEB_VENV="$OLD/.venv"
export COMFY_DIR="${COMFY_DIR:-$(dirname "$OLD")/ComfyUI}"
[[ -f "$COMFY_DIR/main.py" ]] || { echo '未找到原版 ComfyUI，请核对 COMFY_DIR。' >&2;exit 2; }
export MAGI_HOME="${MAGI_HOME:-/root/autodl-tmp/magi2}"
export PYTHONDONTWRITEBYTECODE=1
if [[ "${1:-}" == setup ]];then echo '此升级包复用原有依赖，无需重新安装。' >&2; exit 2; fi
cd "$ROOT"
if [[ $# == 0 ]];then
  exec bash scripts/quickstart.sh
fi
exec ./studio "$@"
