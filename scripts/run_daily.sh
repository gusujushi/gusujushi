#!/usr/bin/env bash
# 每日工作流：抓价 → 检测异常 → 生成投资建议
# 用法： bash scripts/run_daily.sh
#       通过 /loop 调度时只需在 prompt 中说 "执行 scripts/run_daily.sh"
set -euo pipefail
cd "$(dirname "$0")/.."

echo "===== $(date -Iseconds) 每日流程开始 ====="
python3 scripts/fetch_prices.py
set +e
python3 scripts/detect_anomalies.py
ANOMALY_EXIT=$?
set -e
python3 scripts/daily_recommendations.py

echo "===== 每日流程结束 (anomaly_exit=$ANOMALY_EXIT) ====="
# 透传异常退出码：=1 表示存在高优告警
exit "$ANOMALY_EXIT"
