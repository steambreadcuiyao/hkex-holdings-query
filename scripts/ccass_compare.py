#!/usr/bin/env python3
"""CCASS 持股记录多日期对比分析脚本。

用法:
  python ccass_compare.py <csv1> <csv2> [--top N] [--output FILE]

  csv1, csv2: 两个日期的 CCASS 完整 CSV 文件
  --top N:     输出变化排名前 N 名（默认 10）
  --output:    输出 CSV 文件路径（默认 stdout 打印摘要）

CSV 格式要求: 排名,参与者编号,参与者名称,持股量,占已发行股份%
"""

import csv
import sys
import argparse
from io import StringIO


def parse_shares(s):
    """解析持股量字符串为整数"""
    return int(s.replace(",", "").replace('"', ""))


def parse_pct(s):
    """解析百分比字符串为浮点数"""
    return float(s.replace("%", "").replace('"', ""))


def load_ccass_csv(filepath):
    """加载 CCASS CSV 文件，返回 {参与者编号: {name, shares, pct}}"""
    data = {}
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row["参与者编号"]
            data[code] = {
                "name": row["参与者名称"],
                "shares": parse_shares(row["持股量"]),
                "pct": parse_pct(row["占已发行股份%"]),
            }
    return data


def compare(data1, data2, label1="日期1", label2="日期2", top=10):
    """对比两个日期的 CCASS 数据，输出变化分析。"""
    all_codes = set(data1.keys()) | set(data2.keys())

    changes = []
    for code in all_codes:
        d1 = data1.get(code)
        d2 = data2.get(code)

        name = d1["name"] if d1 else d2["name"]
        shares1 = d1["shares"] if d1 else 0
        shares2 = d2["shares"] if d2 else 0
        pct1 = d1["pct"] if d1 else 0.0
        pct2 = d2["pct"] if d2 else 0.0

        delta_shares = shares2 - shares1
        delta_pct = round(pct2 - pct1, 4)

        status = "new" if not d1 else ("removed" if not d2 else "existing")

        changes.append({
            "code": code,
            "name": name,
            "shares1": shares1,
            "shares2": shares2,
            "delta_shares": delta_shares,
            "pct1": pct1,
            "pct2": pct2,
            "delta_pct": delta_pct,
            "status": status,
        })

    # 排序：持股量变化绝对值降序
    by_shares = sorted(changes, key=lambda x: abs(x["delta_shares"]), reverse=True)
    by_pct = sorted(changes, key=lambda x: abs(x["delta_pct"]), reverse=True)

    # 汇总
    total1 = sum(d["shares"] for d in data1.values())
    total2 = sum(d["shares"] for d in data2.values())
    n1, n2 = len(data1), len(data2)

    return {
        "summary": {
            "label1": label1, "label2": label2,
            "total1": total1, "total2": total2,
            "delta_total": total2 - total1,
            "n1": n1, "n2": n2,
            "delta_n": n2 - n1,
        },
        "top_share_changes": by_shares[:top],
        "top_pct_changes": by_pct[:top],
        "all_changes": changes,
    }


def format_number(n):
    """格式化大数，亿以上用亿，万以上用万"""
    abs_n = abs(n)
    sign = "-" if n < 0 else ""
    if abs_n >= 100_000_000:
        return f"{sign}{abs_n/100_000_000:.2f}亿"
    elif abs_n >= 10_000:
        return f"{sign}{abs_n/10_000:.2f}万"
    else:
        return f"{n:,}"


def print_report(result, top=10):
    """打印对比分析报告"""
    s = result["summary"]
    print(f"\n{'='*60}")
    print(f"  CCASS 持股对比分析: {s['label1']} → {s['label2']}")
    print(f"{'='*60}")
    print(f"  参与者: {s['n1']} → {s['n2']} ({s['delta_n']:+d})")
    print(f"  CCASS总持股: {s['total1']:,.0f} → {s['total2']:,.0f}")
    print(f"  总变化: {format_number(s['delta_total'])} 股")
    print()

    print(f"--- 持股量变化 Top {top} ---")
    print(f"{'排名':<5} {'参与者名称':<30} {'旧持股':>12} {'新持股':>12} {'变化':>12}")
    print("-" * 75)
    for i, c in enumerate(result["top_share_changes"], 1):
        arrow = "↑" if c["delta_shares"] > 0 else ("↓" if c["delta_shares"] < 0 else "→")
        name = c["name"][:28]
        print(f"  {arrow} {i:<3} {name:<30} {format_number(c['shares1']):>12} {format_number(c['shares2']):>12} {format_number(c['delta_shares']):>12}")
    print()

    print(f"--- 占比变化 Top {top} ---")
    print(f"{'排名':<5} {'参与者名称':<30} {'旧占比':>8} {'新占比':>8} {'变化':>10}")
    print("-" * 65)
    for i, c in enumerate(result["top_pct_changes"], 1):
        arrow = "↑" if c["delta_pct"] > 0 else ("↓" if c["delta_pct"] < 0 else "→")
        name = c["name"][:28]
        print(f"  {arrow} {i:<3} {name:<30} {c['pct1']:>7.2f}% {c['pct2']:>7.2f}% {c['delta_pct']:>+9.2f}pp")
    print()


def write_csv(result, filepath):
    """输出完整变化明细 CSV"""
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "参与者编号", "参与者名称", "状态",
            "旧持股量", "新持股量", "持股变化",
            "旧占比%", "新占比%", "占比变化pp",
        ])
        for c in result["all_changes"]:
            status_map = {"new": "新增", "removed": "退出", "existing": "存续"}
            writer.writerow([
                c["code"], c["name"], status_map.get(c["status"], c["status"]),
                c["shares1"], c["shares2"], c["delta_shares"],
                c["pct1"], c["pct2"], c["delta_pct"],
            ])
    print(f"完整变化明细已保存至: {filepath}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CCASS 持股对比分析")
    parser.add_argument("csv1", help="第一个日期的 CSV 文件")
    parser.add_argument("csv2", help="第二个日期的 CSV 文件")
    parser.add_argument("--top", type=int, default=10, help="输出 Top N 变化（默认 10）")
    parser.add_argument("--output", "-o", help="输出完整变化明细 CSV")
    parser.add_argument("--label1", default="日期1", help="第一个日期的标签")
    parser.add_argument("--label2", default="日期2", help="第二个日期的标签")
    args = parser.parse_args()

    data1 = load_ccass_csv(args.csv1)
    data2 = load_ccass_csv(args.csv2)
    result = compare(data1, data2, args.label1, args.label2, args.top)
    print_report(result, args.top)

    if args.output:
        write_csv(result, args.output)
