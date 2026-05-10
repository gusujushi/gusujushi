#!/usr/bin/env python3
"""
日度投资建议生成器。

打分模型（可解释、可追溯）：
  signal = 0.45 * 价格信号 + 0.35 * 宏观/地缘信号 + 0.20 * 库存信号
  价格信号：5 日均价 - 30 日均价（标准化），加权 z-score。
  宏观/地缘信号：来自 data/macro_factors.json 的因子 × 该品类暴露权重。
  库存信号：满仓预警占比（预警高 → 减少建库）。

输出动作分桶：
  signal >= +0.7   建议 增储/做多敞口
  +0.2 ~ +0.7      偏多观望
  -0.2 ~ +0.2      中性
  -0.7 ~ -0.2      偏空观望/暂缓建库
  <= -0.7          建议 减库存/对冲

输出： reports/daily/recommendations-YYYY-MM-DD.md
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
REPORTS = ROOT / "reports" / "daily"
PRICES_CSV = DATA / "grain_prices.csv"
WAREHOUSES_CSV = DATA / "warehouses.csv"
MACRO_JSON = DATA / "macro_factors.json"

W_PRICE = 0.45
W_MACRO = 0.35
W_INV = 0.20


def load_prices_until(target: date) -> dict[str, list[tuple[str, float]]]:
    by_g = defaultdict(list)
    with PRICES_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                d = date.fromisoformat(r["date"])
            except (ValueError, KeyError):
                continue
            if d <= target:
                by_g[r["grain"]].append((r["date"], float(r["price_yuan_per_ton"])))
    for g in by_g:
        by_g[g].sort(key=lambda x: x[0])
    return by_g


def price_signal(series: list[tuple[str, float]]) -> tuple[float, dict]:
    if len(series) < 30:
        return 0.0, {"note": "历史不足 30 日，价格信号置零"}
    prices = [p for _, p in series[-60:]]
    ma5 = statistics.fmean(prices[-5:])
    ma30 = statistics.fmean(prices[-30:])
    sd30 = statistics.pstdev(prices[-30:]) or 1e-9
    # 用 (MA5 - MA30) / sd30 作为短中期偏离度
    raw = (ma5 - ma30) / sd30
    # 使用 tanh 软压缩到 [-1,1]
    import math
    sig = math.tanh(raw / 1.5)
    return sig, {"ma5": round(ma5, 2), "ma30": round(ma30, 2),
                 "sd30": round(sd30, 2), "raw_z": round(raw, 2)}


def macro_signal(grain: str, macro: dict) -> tuple[float, dict]:
    factors = macro.get("factors", {})
    exposure = macro.get("grain_exposure", {}).get(grain, {})
    if not exposure:
        return 0.0, {"note": "无宏观暴露权重"}
    contributions = []
    score = 0.0
    weight_sum = 0.0
    for fname, w in exposure.items():
        f = factors.get(fname)
        if not f:
            continue
        contrib = float(f["score"]) * float(w)
        score += contrib
        weight_sum += float(w)
        contributions.append({
            "factor": fname,
            "score": f["score"],
            "weight": w,
            "contribution": round(contrib, 3),
            "note": f.get("note", ""),
        })
    if weight_sum == 0:
        return 0.0, {"note": "暴露权重之和为 0"}
    # 标准化到 [-1,1]：原始分布在 [-2,+2]，除以 2
    sig = max(-1.0, min(1.0, score / weight_sum / 2))
    return sig, {"breakdown": contributions, "weighted_avg": round(score / weight_sum, 3)}


def inventory_signal(warehouses: list[dict], grain: str) -> tuple[float, dict]:
    related = [w for w in warehouses
               if w["main_grain"] == grain or w.get("secondary_grain") == grain]
    if not related:
        return 0.0, {"note": "无关联仓储"}
    warn = sum(1 for w in related if w["status"] == "满仓预警")
    util_avg = statistics.fmean(float(w["utilization"]) for w in related)
    warn_ratio = warn / len(related)
    # 满仓预警越多 / 在库率越高 → 库存信号更负（不宜继续建库）
    sig = -1.0 * (warn_ratio * 0.6 + max(0, util_avg - 0.75) * 1.6)
    sig = max(-1.0, min(1.0, sig))
    return sig, {"related_warehouses": len(related),
                 "warn_count": warn,
                 "warn_ratio": round(warn_ratio, 2),
                 "util_avg": round(util_avg, 3)}


def bucket(sig: float) -> tuple[str, str, str]:
    if sig >= 0.7:
        return "增储", "🟢🟢", "建议加大建库节奏；锁定上游远期合约。"
    if sig >= 0.2:
        return "偏多观望", "🟢", "维持现有持仓，分批小幅增储。"
    if sig > -0.2:
        return "中性", "⚪", "维持现有节奏，关注下一交易日拐点。"
    if sig > -0.7:
        return "偏空观望", "🟡", "暂缓建库，加快出库节奏。"
    return "减库存/对冲", "🔴", "建议主动出库或对冲；规避追高。"


def render_md(target: date, results: list[dict], macro: dict) -> str:
    md = [f"# 投资建议清单 · {target.isoformat()}",
          f"_生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}_",
          ""]
    md.append("## 综合建议")
    md.append("| 品类 | 综合分 | 价格 | 宏观 | 库存 | 行动 | 备注 |")
    md.append("|------|------:|----:|----:|----:|------|------|")
    results.sort(key=lambda r: -r["signal"])
    for r in results:
        action, icon, _ = bucket(r["signal"])
        md.append(
            f"| {r['grain']} | **{r['signal']:+.2f}** | {r['price_signal']:+.2f} | "
            f"{r['macro_signal']:+.2f} | {r['inventory_signal']:+.2f} | "
            f"{icon} {action} | {r['headline_reason']} |"
        )
    md.append("")
    md.append("## 决策依据明细")
    for r in results:
        action, icon, advice = bucket(r["signal"])
        md.append(f"### {icon} {r['grain']}　综合 {r['signal']:+.2f} · {action}")
        md.append(f"**当前参考价**：{r['latest_price']} 元/吨（{r['latest_date']}）")
        md.append("")
        md.append(f"- **价格信号 {r['price_signal']:+.2f}** ："
                  f"5 日均价 {r['price_detail'].get('ma5','—')} vs "
                  f"30 日均价 {r['price_detail'].get('ma30','—')}，"
                  f"偏离度 {r['price_detail'].get('raw_z','—')}σ。")
        macro_lines = []
        for c in r["macro_detail"].get("breakdown", []):
            macro_lines.append(
                f"  - `{c['factor']}` 因子分 {c['score']:+.1f} × 权重 {c['weight']:.1f}"
                f" = {c['contribution']:+.2f}　_{c['note']}_"
            )
        md.append(f"- **宏观信号 {r['macro_signal']:+.2f}** ：")
        md += macro_lines or ["  - _无宏观暴露_"]
        md.append(f"- **库存信号 {r['inventory_signal']:+.2f}** ："
                  f"关联网点 {r['inventory_detail'].get('related_warehouses', 0)}，"
                  f"满仓预警 {r['inventory_detail'].get('warn_count', 0)} "
                  f"（{r['inventory_detail'].get('warn_ratio', 0)*100:.0f}%）"
                  f"，平均在库率 "
                  f"{r['inventory_detail'].get('util_avg', 0)*100:.1f}%。")
        md.append("")
        md.append(f"**操作建议**：{advice}")
        md.append("")
    md.append("---")
    md.append("> 本清单由 `scripts/daily_recommendations.py` 基于价格信号 + "
              "`data/macro_factors.json` 宏观因子 + 仓储状态自动生成。"
              "因子分由人工/LLM 维护，非投资建议。")
    return "\n".join(md) + "\n"


def main(argv):
    target = date.fromisoformat(argv[0]) if argv else date.today()
    REPORTS.mkdir(parents=True, exist_ok=True)

    macro = json.loads(MACRO_JSON.read_text(encoding="utf-8")) if MACRO_JSON.exists() else {}
    warehouses = list(csv.DictReader(WAREHOUSES_CSV.open(encoding="utf-8"))) \
        if WAREHOUSES_CSV.exists() else []
    by_g = load_prices_until(target)

    results = []
    for grain in ["粳稻", "中籼稻", "早籼稻", "晚籼稻", "小麦", "玉米", "大豆", "油菜籽"]:
        series = by_g.get(grain, [])
        if not series:
            continue
        latest_d, latest_p = series[-1]
        ps, pd_ = price_signal(series)
        ms, md_ = macro_signal(grain, macro)
        is_, id_ = inventory_signal(warehouses, grain)
        signal = W_PRICE * ps + W_MACRO * ms + W_INV * is_
        # 主导因素一句话
        contribs = {"价格": abs(W_PRICE * ps), "宏观": abs(W_MACRO * ms), "库存": abs(W_INV * is_)}
        dominant = max(contribs, key=contribs.get)
        sign = "↑" if signal > 0 else "↓"
        headline = f"{dominant}主导 {sign}"
        results.append({
            "grain": grain,
            "latest_date": latest_d,
            "latest_price": round(latest_p, 2),
            "price_signal": round(ps, 3),
            "macro_signal": round(ms, 3),
            "inventory_signal": round(is_, 3),
            "signal": round(signal, 3),
            "price_detail": pd_,
            "macro_detail": md_,
            "inventory_detail": id_,
            "headline_reason": headline,
        })

    out = REPORTS / f"recommendations-{target.isoformat()}.md"
    out.write_text(render_md(target, results, macro), encoding="utf-8")
    print(f"[daily_recommendations] {target} 建议清单 -> {out.relative_to(ROOT)}"
          f"  （{len(results)} 个品类）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
