#!/usr/bin/env python3
"""
每周粮油市场周报生成器（输出 Markdown）。

聚合内容：
  1. 本周各品类价格收盘 / 周涨跌幅 / 振幅
  2. 与上周相比的波动放大/收敛
  3. 周内异常事件（来自 data/alerts.jsonl）
  4. 仓储侧概览（满仓预警数 / 在库率分布）
  5. 投资项目本周新动态（按 progress 启发式）
  6. 下周关注点（启发式总结）

输出： reports/weekly/week-YYYY-Www.md
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports" / "weekly"
PRICES_CSV = DATA / "grain_prices.csv"
WAREHOUSES_CSV = DATA / "warehouses.csv"
INVESTMENTS_CSV = DATA / "investments.csv"
ALERTS_JSONL = DATA / "alerts.jsonl"


def iso_week_window(d: date) -> tuple[date, date, str]:
    """返回 d 所在 ISO 周的 (周一, 周日, '2026-W19') 三元组。"""
    iso_year, iso_week, iso_dow = d.isocalendar()
    monday = d - timedelta(days=iso_dow - 1)
    sunday = monday + timedelta(days=6)
    return monday, sunday, f"{iso_year}-W{iso_week:02d}"


def load_prices_in(start: date, end: date) -> dict[str, list[tuple[str, float]]]:
    by_g: dict[str, list[tuple[str, float]]] = defaultdict(list)
    if not PRICES_CSV.exists():
        return by_g
    with PRICES_CSV.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                d = date.fromisoformat(r["date"])
            except (ValueError, KeyError):
                continue
            if start <= d <= end:
                by_g[r["grain"]].append((r["date"], float(r["price_yuan_per_ton"])))
    for g in by_g:
        by_g[g].sort(key=lambda x: x[0])
    return by_g


def last_close_before(target: date) -> dict[str, float]:
    """目标日期之前最近一日的收盘价（用作 WoW 基准）。"""
    last: dict[str, tuple[str, float]] = {}
    if not PRICES_CSV.exists():
        return {}
    with PRICES_CSV.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                d = date.fromisoformat(r["date"])
            except (ValueError, KeyError):
                continue
            if d >= target:
                continue
            g = r["grain"]
            cur = last.get(g)
            if cur is None or r["date"] > cur[0]:
                last[g] = (r["date"], float(r["price_yuan_per_ton"]))
    return {g: v[1] for g, v in last.items()}


def price_section(start: date, end: date) -> str:
    week_data = load_prices_in(start, end)
    prev_close = last_close_before(start)
    if not week_data:
        return "_本周无价格数据。_\n"

    rows = []
    for grain, series in sorted(week_data.items()):
        prices = [p for _, p in series]
        open_p = prices[0]
        close_p = prices[-1]
        high_p = max(prices)
        low_p = min(prices)
        wow_base = prev_close.get(grain, open_p)
        wow = (close_p - wow_base) / wow_base * 100 if wow_base else 0
        amp = (high_p - low_p) / open_p * 100 if open_p else 0
        rows.append((grain, open_p, close_p, high_p, low_p, wow, amp))

    lines = [
        "| 品类 | 周开盘 | 周收盘 | 最高 | 最低 | 周涨跌% | 振幅% |",
        "|------|-------:|-------:|-----:|-----:|-------:|------:|",
    ]
    for g, op, cp, hp, lp, wow, amp in rows:
        arrow = "↑" if wow > 0 else ("↓" if wow < 0 else "→")
        lines.append(
            f"| {g} | {op:.0f} | {cp:.0f} | {hp:.0f} | {lp:.0f} | "
            f"{arrow} {wow:+.2f} | {amp:.2f} |"
        )
    return "\n".join(lines) + "\n"


def alerts_section(start: date, end: date) -> str:
    if not ALERTS_JSONL.exists():
        return "_本周无累计告警记录。_\n"
    items = []
    with ALERTS_JSONL.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                a = json.loads(line)
            except json.JSONDecodeError:
                continue
            try:
                d = date.fromisoformat(a["date"])
            except (KeyError, ValueError):
                continue
            if start <= d <= end:
                items.append(a)
    if not items:
        return "_本周无异常波动告警。_\n"

    high = [a for a in items if a.get("severity") == "high"]
    med = [a for a in items if a.get("severity") == "medium"]
    parts = [f"本周共触发 **{len(items)}** 条告警（高 {len(high)} / 中 {len(med)}）。\n"]
    if high:
        parts.append("**高优告警明细：**")
        for a in high[:10]:
            parts.append(f"- {a['date']}　**{a['grain']}**　"
                         f"{a['price']} 元/吨　（{' / '.join(a.get('reasons', []))}）")
        parts.append("")
    if med and not high:
        parts.append("**中等告警样例：**")
        for a in med[:5]:
            parts.append(f"- {a['date']}　{a['grain']}　{a['price']} 元/吨")
        parts.append("")
    return "\n".join(parts) + "\n"


def warehouses_section() -> str:
    if not WAREHOUSES_CSV.exists():
        return "_未发现仓储数据。_\n"
    rows = list(csv.DictReader(WAREHOUSES_CSV.open(encoding="utf-8")))
    n = len(rows)
    cap = sum(float(r["capacity_ton"]) for r in rows)
    inv = sum(float(r["inventory_ton"]) for r in rows)
    util_avg = inv / cap if cap else 0
    by_status = defaultdict(int)
    for r in rows:
        by_status[r["status"]] += 1
    by_grain = defaultdict(float)
    for r in rows:
        by_grain[r["main_grain"]] += float(r["inventory_ton"])
    top_grains = sorted(by_grain.items(), key=lambda x: -x[1])[:5]

    lines = [
        f"- 网点数：**{n}**　总仓容：**{cap/1e4:.1f} 万吨**　总库存：**{inv/1e4:.1f} 万吨**　"
        f"平均在库率：**{util_avg*100:.1f}%**",
        f"- 状态分布：" + "　".join(f"{k} {v}" for k, v in by_status.items()),
        "- 库存品类 Top 5：" + "　".join(
            f"{g} {v/1e4:.1f}万吨" for g, v in top_grains
        ),
    ]
    return "\n".join(lines) + "\n"


def investments_section() -> str:
    if not INVESTMENTS_CSV.exists():
        return "_未发现投资项目数据。_\n"
    rows = list(csv.DictReader(INVESTMENTS_CSV.open(encoding="utf-8")))
    by_status = defaultdict(int)
    total_amt = 0.0
    for r in rows:
        by_status[r["status"]] += 1
        total_amt += float(r["amount_yi"])
    in_progress = [r for r in rows if r["status"] == "建设中"]
    in_progress.sort(key=lambda r: -int(r["progress_pct"]))
    lines = [
        f"- 项目总数：**{len(rows)}**　总投资：**{total_amt:.1f} 亿元**",
        f"- 状态分布：" + "　".join(f"{k} {v}" for k, v in by_status.items()),
        "",
        "**建设中项目进度 Top 5：**",
    ]
    for r in in_progress[:5]:
        lines.append(f"- [{r['progress_pct']}%] {r['name']}　{r['amount_yi']} 亿　"
                     f"预计 {r['expected_complete']} 完工")
    return "\n".join(lines) + "\n"


def outlook_section(start: date, end: date) -> str:
    """基于本周价格趋势 + 告警密度 给出启发式下周关注点。"""
    week = load_prices_in(start, end)
    prev = last_close_before(start)
    points = []
    for g, series in week.items():
        if not series:
            continue
        close = series[-1][1]
        base = prev.get(g, series[0][1])
        wow = (close - base) / base if base else 0
        prices = [p for _, p in series]
        amp = (max(prices) - min(prices)) / prices[0] if prices[0] else 0
        if wow >= 0.03:
            points.append(f"- **{g}** 周内累计上涨 {wow*100:+.2f}%，关注下周是否有回调；"
                          f"建库节奏可适度放缓。")
        elif wow <= -0.03:
            points.append(f"- **{g}** 周内累计下跌 {wow*100:+.2f}%，关注下周企稳信号；"
                          f"考虑择机增储。")
        elif amp >= 0.04:
            points.append(f"- **{g}** 周内振幅 {amp*100:.2f}% 偏大，方向尚不明朗；"
                          f"维持中性、控制单批量。")
    if not points:
        points.append("- 本周价格波动整体可控，下周维持现有节奏。")
    return "\n".join(points) + "\n"


def main(argv):
    target = date.fromisoformat(argv[0]) if argv else date.today()
    monday, sunday, week_id = iso_week_window(target)
    REPORTS.mkdir(parents=True, exist_ok=True)

    md = []
    md.append(f"# 粮油市场周报 · {week_id}")
    md.append(f"_周期：{monday.isoformat()} → {sunday.isoformat()}_  ")
    md.append(f"_生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}_\n")

    md.append("## 一、价格表现")
    md.append(price_section(monday, sunday))
    md.append("## 二、异常波动")
    md.append(alerts_section(monday, sunday))
    md.append("## 三、仓储侧概览")
    md.append(warehouses_section())
    md.append("## 四、投资项目")
    md.append(investments_section())
    md.append("## 五、下周关注点")
    md.append(outlook_section(monday, sunday))
    md.append("---")
    md.append("> 本周报由 `scripts/weekly_report.py` 自动生成。"
              "数据来源：`data/grain_prices.csv` · `data/warehouses.csv` · "
              "`data/investments.csv` · `data/alerts.jsonl`。")

    out = REPORTS / f"week-{week_id}.md"
    out.write_text("\n".join(md), encoding="utf-8")
    print(f"[weekly_report] {week_id} 周报 -> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
