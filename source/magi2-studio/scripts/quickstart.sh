#!/bin/bash
# Display the access code only when an operator is actively using a terminal.
set -euo pipefail
cd "$(dirname "$0")/.."
./studio start "$@"
if [[ -t 1 && -t 0 ]];then
    printf '\n本实例专属访问码（不要分享给他人）\n'
    ./studio key
fi
