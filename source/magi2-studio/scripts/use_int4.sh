#!/usr/bin/env bash
# Use a separate data directory and the INT8 installation. No cloud control API.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
if [[ "${MAGI_EDITION:-}" != int8 ]];then echo 'INT4 实验功能仅适用于已安装的 INT8 专用环境。' >&2;exit 2;fi
BASE=${MAGI_HOME:?expected base MAGI_HOME}
export STUDIO_INT4=1
export PREVIEW_S4_ROOT="${PREVIEW_S4_ROOT:-$BASE/preview-g16}"
export WEIGHTS_DIR="${WEIGHTS_DIR:-$BASE/models}"
export MAGI_HOME="${STUDIO_INT4_HOME:-$BASE/studio-int4}"
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 OTEL_SDK_DISABLED=true
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
PY="${INT8_VENV:-$ROOT/.int8-venv}/bin/python"
test -x "$PY" || { echo '未安装 INT8 专用引擎。' >&2;exit 2; }
case "${1:-help}" in
  prepare|pack|verify|pilot|profile|smoke-cpu|smoke-gpu|smoke-source|smoke-packed)
    [[ "$#" = 1 ]] || exit 2
    exec "$PY" tools/int4_mode.py "$1";;
  start|serve|doctor|key|status|run|probe|history|get|save|wait|cancel|stop|weights)
    exec ./studio "$@";;
  *)
    printf '%s\n' '实验性 INT4 储存模式，依赖独立的 INT8 安装。使用 ./studio int4 子命令' \
      'prepare  本机编译及安装独立插件' 'profile  估算分片大小' \
      'smoke-cpu / smoke-gpu / smoke-source / smoke-packed  测试一个头' \
      'pilot / pack / verify  局部转换计时、完整另存、全量核验' \
      'start / key / status / run / probe / history / stop  操作独立工作区' \
      '请阅读 docs/int4.md。请勿与原有 INT8 同时占用 GPU。';;
esac
