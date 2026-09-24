#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
港股回购明细查询 —— 基于 HKEX 披露易每日回购报告（SRRPT{date}.xls）
用法:
  python buyback_report.py --code 01810 [--from 2026-01-01] [--to 2026-09-24] [--out buyback.xlsx]
说明:
  - 数据源: 港交所披露易 Share Repurchases Reports（法定一手数据，逐日全市场汇总）
    URL 模式: https://www3.hkexnews.hk/reports/sharerepur/documents/SRRPT{yyyymmdd}.xls
  - 每个交易日一份 XLS（真 OLE2 格式），含当日全市场所有公司的回购明细:
    Company / Stock code / Sec. type / Trading date / Shares / Price / Lowest / Aggregate / Method
  - 本脚本枚举区间内工作日（周六日），假期日文件为 404 自动跳过
  - 依赖: xlrd（解析 .xls）、openpyxl（输出 Excel）——缺失时自动安装
输出:
  - Excel: 月度汇总 sheet + 逐日明细 sheet
  - JSON:  原始记录（--json 指定路径）
"""
import argparse, datetime, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

BASE = "https://www3.hkexnews.hk/reports/sharerepur/documents/SRRPT{}.xls"
PY = sys.executable

def ensure_deps():
    for mod in ("xlrd", "openpyxl"):
        try:
            __import__(mod)
        except ImportError:
            print(f"[install] {mod} ...")
            subprocess.run([PY, "-m", "pip", "install", mod, "-i",
                            "https://pypi.org/simple", "--timeout", "120"], check=True)

def workdays(start: datetime.date, end: datetime.date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += datetime.timedelta(days=1)

def fetch(dt: datetime.date, tmpdir: str):
    fn = os.path.join(tmpdir, f"SRRPT{dt:%Y%m%d}.xls")
    if os.path.exists(fn) and os.path.getsize(fn) > 5000:
        return fn, True
    r = subprocess.run(["curl", "-s", "-m", "30", BASE.format(dt.strftime("%Y%m%d")),
                        "-o", fn, "-w", "%{http_code}"], capture_output=True, text=True, timeout=45)
    good = r.stdout.strip() == "200" and os.path.exists(fn) and os.path.getsize(fn) > 5000
    if not good and os.path.exists(fn):
        os.remove(fn)
    return fn, good

def parse_report(fn: str, code: str):
    """解析单份日报，返回该股票的回购记录列表。code 为 4 位字符串如 01810。"""
    import xlrd
    wb = xlrd.open_workbook(fn)
    sh = wb.sheet_by_index(0)
    header_row = None
    for r in range(min(10, sh.nrows)):
        if str(sh.cell_value(r, 0)).strip() == "Company":
            header_row = r
            break
    if header_row is None:
        return []
    out = []
    for r in range(header_row + 1, sh.nrows):
        sc = str(sh.cell_value(r, 1)).strip()
        if sc in (code, code.lstrip("0")):
            out.append({
                "file_date": os.path.basename(fn)[5:13],          # 报告日期 yyyymmdd
                "company":   str(sh.cell_value(r, 0)).strip(),
                "sec_type":  str(sh.cell_value(r, 2)).strip(),
                "trading_date": str(sh.cell_value(r, 3)).strip(),  # yyyy/mm/dd
                "shares":    str(sh.cell_value(r, 4)).strip(),
                "price":     str(sh.cell_value(r, 5)).strip(),     # 最高回购价
                "low":       str(sh.cell_value(r, 6)).strip(),     # 最低回购价
                "amount":    str(sh.cell_value(r, 7)).strip(),     # 总金额 HKD
                "method":    str(sh.cell_value(r, 8)).strip(),     # Exchange / Off-exchange
            })
    return out

def to_excel(rows, out_path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from collections import defaultdict
    wb = Workbook()
    ws = wb.active
    ws.title = "月度汇总"
    ws.append(["月份", "回购天数", "回购股数", "金额(HKD)", "最低价(HKD)", "最高价(HKD)"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="185FA5")
    bm = defaultdict(lambda: {"days": 0, "shares": 0, "amount": 0.0, "low": 1e18, "high": 0.0})
    for r in rows:
        m = r["trading_date"][:7].replace("/", "-")
        b = bm[m]
        b["days"] += 1
        b["shares"] += int(r["shares"].replace(",", ""))
        b["amount"] += float(r["amount"].replace("HKD", "").replace(",", ""))
        b["low"] = min(b["low"], float(r["low"].replace("HKD", "").replace(",", "")))
        b["high"] = max(b["high"], float(r["price"].replace("HKD", "").replace(",", "")))
    for m in sorted(bm):
        b = bm[m]
        ws.append([m, b["days"], b["shares"], b["amount"], b["low"], b["high"]])
    tr = sum(int(r["shares"].replace(",", "")) for r in rows)
    ta = sum(float(r["amount"].replace("HKD", "").replace(",", "")) for r in rows)
    ws.append(["合计", len(rows), tr, ta,
               min(float(r["low"].replace("HKD", "").replace(",", "")) for r in rows),
               max(float(r["price"].replace("HKD", "").replace(",", "")) for r in rows)])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for i, w in enumerate([12, 10, 14, 18, 12, 12], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2, min_col=3, max_col=6):
        for c in row:
            c.number_format = "#,##0.00"
    ws2 = wb.create_sheet("回购明细")
    ws2.append(["交易日期", "股数", "最高回购价(HKD)", "最低回购价(HKD)", "金额(HKD)", "方式", "报告日"])
    for c in ws2[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="185FA5")
    for r in sorted(rows, key=lambda x: x["trading_date"]):
        ws2.append([r["trading_date"], int(r["shares"].replace(",", "")),
                    float(r["price"].replace("HKD", "").replace(",", "")),
                    float(r["low"].replace("HKD", "").replace(",", "")),
                    float(r["amount"].replace("HKD", "").replace(",", "")),
                    r["method"], r["file_date"]])
    for i, w in enumerate([12, 14, 16, 16, 18, 14, 12], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    for row in ws2.iter_rows(min_row=2, min_col=2, max_col=5):
        for c in row:
            c.number_format = "#,##0.00"
    wb.save(out_path)

def main():
    ap = argparse.ArgumentParser(description="港股回购明细查询（HKEX 每日回购报告）")
    ap.add_argument("--code", required=True, help="4 位股票代码，如 01810")
    ap.add_argument("--from", dest="date_from", required=True, help="起始日期 YYYY-MM-DD")
    ap.add_argument("--to", dest="date_to", required=True, help="结束日期 YYYY-MM-DD")
    ap.add_argument("--out", default="buyback_report.xlsx", help="输出 Excel 路径")
    ap.add_argument("--json", dest="json_out", default=None, help="同时输出 JSON 路径（可选）")
    ap.add_argument("--workers", type=int, default=8, help="并发下载数")
    a = ap.parse_args()

    ensure_deps()
    code = a.code.zfill(5) if len(a.code) == 4 else a.code
    d0 = datetime.date.fromisoformat(a.date_from)
    d1 = datetime.date.fromisoformat(a.date_to)
    tmpdir = os.path.join(os.path.dirname(os.path.abspath(a.out)), "sbb_tmp")
    os.makedirs(tmpdir, exist_ok=True)

    days = list(workdays(d0, d1))
    print(f"[i] 候选交易日: {len(days)} ({d0} ~ {d1})")

    ok, miss = [], []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for fn, good in ex.map(lambda d: fetch(d, tmpdir), days):
            (ok if good else miss).append(fn)
    print(f"[i] 下载成功: {len(ok)}, 无报告(假期): {len(miss)}")

    records = []
    for fn in sorted(ok):
        try:
            records.extend(parse_report(fn, code))
        except Exception as e:
            print(f"[WARN] 解析失败 {fn}: {e}")
    print(f"[i] {a.code} 回购记录: {len(records)} 条")

    tr = sum(int(r["shares"].replace(",", "")) for r in records if r["shares"])
    ta = sum(float(r["amount"].replace("HKD", "").replace(",", "")) for r in records if r["amount"])
    print(f"[i] 总股数: {tr:,} | 总金额: HKD {ta:,.0f}")

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=1)
        print(f"[i] JSON -> {a.json_out}")
    to_excel(records, a.out)
    print(f"[i] Excel -> {a.out}")

if __name__ == "__main__":
    main()
