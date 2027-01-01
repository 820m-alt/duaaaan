#!/bin/bash
set -euo pipefail
export PATH=/root/miniconda3/bin:$PATH
export MAGI_EDITION=pro
D=/root/autodl-tmp/magi2; cd /root/magi2-studio
date +%s > "$D/mark.time";awk '/eth0:/{print $2}' /proc/net/dev > "$D/mark.bytes"
if ! grep -q INSTALL_OK "$D/logs/install.log";then
 nohup bash "$D/install.sh" < /dev/null >"$D/logs/install.log" 2>&1 & echo $! >"$D/install.pid"
fi
nohup python -u tools/models.py --workers 4 --refiner --only core --retries 20 < /dev/null >"$D/logs/fetch.log" 2>&1 & echo $! > "$D/fetch.pid"
