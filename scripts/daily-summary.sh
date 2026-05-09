#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${REPO_DIR:-$HOME/gusujushi}"
LOG_FILE="${LOG_FILE:-$HOME/daily-summary.log}"
SINCE="${SINCE:-1 day ago}"

cd "$REPO_DIR"

GIT_LOG="$(git log --since="$SINCE" --pretty=format:'%h %an %s' || true)"
GIT_DIFFSTAT="$(git diff --shortstat "@{$SINCE}" 2>/dev/null || true)"

PROMPT=$(cat <<EOF
请基于以下信息，用中文总结我今天在 gusujushi 仓库的工作成果。
要点：完成了什么、还在进行什么、遇到的问题、明天的下一步。控制在 200 字以内。

Git 日志（since "$SINCE"）：
$GIT_LOG

变更统计：
$GIT_DIFFSTAT
EOF
)

{
  printf '\n===== %s =====\n' "$(date -Iseconds)"
  claude -p "$PROMPT"
} >> "$LOG_FILE" 2>&1
