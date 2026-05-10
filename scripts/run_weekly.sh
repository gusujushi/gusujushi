#!/usr/bin/env bash
# 每周工作流：先确保当日数据就绪，再生成周报
set -euo pipefail
cd "$(dirname "$0")/.."

echo "===== $(date -Iseconds) 每周流程开始 ====="
python3 scripts/fetch_prices.py || true
python3 scripts/detect_anomalies.py || true
python3 scripts/weekly_report.py
echo "===== 每周流程结束 ====="
