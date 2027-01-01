#!/bin/bash
set -eu
D=/root/autodl-tmp/magi2;cd "$D"
export PATH=/root/miniconda3/bin:$PATH PYTHONDONTWRITEBYTECODE=1
if ! grep -q '完成  ' logs/fetch.log;then bash "$D/resume.sh";fi
if ! grep -q LITE_EXTRAS_VERIFIED logs/lite.log;then
 nohup python3 -u "$D/lite-assets.py" < /dev/null > "$D/logs/lite.log" 2>&1 & echo $! > "$D/lite.pid"
fi
if ! grep -qs INT8_AUX_READY logs/int8.log;then
 nohup python3 -u "$D/int8-assets.py" < /dev/null > "$D/logs/int8.log" 2>&1 & echo $! > "$D/int8.pid"
fi
if ! grep -qs FITQ_PREVIEW_READY logs/fitq.log;then
 nohup python3 -Bu "$D/fitq-assets.py" </dev/null >"$D/logs/fitq.log" 2>&1 & echo $! >"$D/fitq.pid"
fi
