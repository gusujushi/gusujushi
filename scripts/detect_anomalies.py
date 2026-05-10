#!/usr/bin/env python3
"""
日度异常波动检测。

判定规则（任一触发即告警）：
  - 日环比涨/跌幅 > 2%
  - 周(5 个交易日) 涨/跌幅 > 4%
  - z-score 偏离过去 30 天分布 > 2.5

输出：
  - reports/daily/alerts-YYYY-MM-DD.md   人可读的当日告警摘要
  - data/alerts.jsonl                    机读的累积告警流（一行一个 JSON）

退出码：
  0  正常或仅有低优告警
  1  存在 high 级告警（cron/loop 可据此发提醒）
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports" / "daily"
PRICES_CSV = DATA / "grain_prices.csv"
ALERTS_JSONL = DATA / "alerts.jsonl"

DOD_THRESHOLD = 0.02   # 2%
WOW_THRESHOLD = 0.04   # 4%
Z_THRESHOLD = 2.5
WINDOW = 30


def load_prices() -> dict[str, list[tuple[str, float]]]:
    """returns {grain: [(date, price), ...]} sorted by date."""
    by_grain: dict[str, list[tuple[str, float]]] = defaultdict(list)
    with PRICES_CSV.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                by_grain[r["grain"]].append((r["date"], float(r["price_yuan_per_ton"])))
            except (ValueError, KeyError):
                continue
    for g in by_grain:
        by_grain[g].sort(key=lambda x: x[0])
    return by_grain


def severity(dod: float, wow: float, z: float) -> str:
    abs_dod, abs_wow, abs_z = abs(dod), abs(wow), abs(z)
    if abs_dod >= 0.04 or abs_wow >= 0.07 or abs_z >= 3.5:
        return "high"
    if abs_dod >= DOD_THRESHOLD or abs_wow >= WOW_THRESHOLD or abs_z >= Z_THRESHOLD:
        return "medium"
    return "low"


def analyze(by_grain: dict[str, list[tuple[str, float]]], target: str) -> list[dict]:
    out = []
    for grain, series in by_grain.items():
        # 找到 target 当日的索引
        idx = None
        for i, (d, _) in enumerate(series):
            if d == target:
                idx = i
                break
        if idx is None or idx < 1:
            continue
        today_p = series[idx][1]
        prev_p = series[idx - 1][1]
        dod = (today_p - prev_p) / prev_p if prev_p else 0
        # 周环比：5 个交易日前
        wow = 0.0
        if idx >= 5:
            wk_p = series[idx - 5][1]
            wow = (today_p - wk_p) / wk_p if wk_p else 0
        # z-score：过去 WINDOW 天（不含今日）
        window = [p for _, p in series[max(0, idx - WINDOW):idx]]
        z = 0.0
        if len(window) >= 10:
            mu = statistics.fmean(window)
            sd = statistics.pstdev(window) or 1e-9
            z = (today_p - mu) / sd
        sev = severity(dod, wow, z)
        if sev == "low":
            continue
        out.append({
            "date": target,
            "grain": grain,
            "price": round(today_p, 2),
            "prev_price": round(prev_p, 2),
            "dod_pct": round(dod * 100, 2),
            "wow_pct": round(wow * 100, 2),
            "z_score": round(z, 2),
            "severity": sev,
            "reasons": _reasons(dod, wow, z),
        })
    return out


def _reasons(dod, wow, z):
    out = []
    if abs(dod) >= DOD_THRESHOLD:
        out.append(f"日环比 {dod*100:+.2f}%")
    if abs(wow) >= WOW_THRESHOLD:
        out.append(f"周环比 {wow*100:+.2f}%")
    if abs(z) >= Z_THRESHOLD:
        out.append(f"z={z:+.2f}σ（30 日均值）")
    return out


def render_md(target: str, alerts: list[dict]) -> str:
    if not alerts:
        return f"# {target} 价格异常波动检查\n\n**无异常**：所有品类波动在正常区间内。\n"
    high = [a for a in alerts if a["severity"] == "high"]
    med = [a for a in alerts if a["severity"] == "medium"]

    def line(a):
        arrow = "↑" if a["dod_pct"] > 0 else "↓"
        return (f"- **{a['grain']}** {arrow} {a['price']} 元/吨 "
                f"（昨日 {a['prev_price']}）"
                f" — {' / '.join(a['reasons'])}")

    parts = [f"# {target} 价格异常波动检查", ""]
    if high:
        parts.append(f"## 🔴 高优告警（{len(high)}）")
        parts += [line(a) for a in high]
        parts.append("")
    if med:
        parts.append(f"## 🟡 中等告警（{len(med)}）")
        parts += [line(a) for a in med]
        parts.append("")
    parts.append("> 阈值：日环比 ±2%、周环比 ±4%、30 日 z-score ±2.5σ；")
    parts.append("> 高优阈值：日环比 ±4%、周环比 ±7%、z-score ±3.5σ。")
    return "\n".join(parts) + "\n"


def main(argv):
    target = argv[0] if argv else date.today().isoformat()
    REPORTS.mkdir(parents=True, exist_ok=True)
    by_grain = load_prices()
    alerts = analyze(by_grain, target)

    md = render_md(target, alerts)
    md_path = REPORTS / f"alerts-{target}.md"
    md_path.write_text(md, encoding="utf-8")

    if alerts:
        with ALERTS_JSONL.open("a", encoding="utf-8") as f:
            for a in alerts:
                a["_emitted_at"] = datetime.now().isoformat()
                f.write(json.dumps(a, ensure_ascii=False) + "\n")

    high = [a for a in alerts if a["severity"] == "high"]
    print(f"[detect_anomalies] {target} 共 {len(alerts)} 条告警 "
          f"(高 {len(high)})。报告 -> {md_path.relative_to(ROOT)}")
    return 1 if high else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
