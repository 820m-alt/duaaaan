#!/usr/bin/env bash
# AutoDL Art start command when an authenticated platform endpoint is configured.
set -euo pipefail
cd "$(dirname "$0")/.."
exec ./studio serve --web
