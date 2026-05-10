#!/usr/bin/env bash
# 本地预览看板：因为浏览器对本地文件 fetch 有限制，必须通过 HTTP 打开
# 用法： bash scripts/serve.sh   然后打开 http://localhost:8765/dashboard/
set -euo pipefail
PORT="${PORT:-8765}"
cd "$(dirname "$0")/.."
echo "看板地址： http://localhost:${PORT}/dashboard/"
python3 -m http.server "$PORT"
