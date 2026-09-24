---
name: hkex-holdings-query
name_zh: 港股持仓与淡仓查询（CCASS + DI权益披露 + SFC淡仓申报）
description: Query Hong Kong stock holdings and short positions via HKEX and SFC official systems — CCASS shareholding records (single-date + multi-date comparison), DI disclosure of interests (multi-period aggregation), SFC aggregated reportable short positions (single-date download + multi-date comparison with top-N change analysis), and per-stock daily share buyback details from HKEX Share Repurchases Reports (date-range query, Excel export).
description_zh: 通过港交所与香港证监会官方系统查询港股持仓与淡仓数据。支持 CCASS 持股查询（单日期+多日期对比）、DI 权益披露（分段聚合统计）、SFC 淡仓申报数据下载与多期对比分析（按总市值/股数排名，计算变动金额与百分比），以及港股回购明细查询（披露易每日回购报告 SRRPT，按日期区间导出单只股票全部回购记录为 Excel）。
agent_created: true
read_when:
  - 用户查询某只港股在 CCASS 的持仓情况
  - 用户要查询某只港股不同日期的持仓变化
  - 用户要查询某只港股的权益披露（大股东/机构借出收回等）
  - 用户提到 CCASS、DI、权益披露、持股纪录、港交所持仓
  - 用户查询港股淡仓/空仓情况、未平仓空仓、SFC淡仓申报、指明股份合计须申报淡仓
  - 用户要对比不同日期的港股淡仓变化
  - 用户查询某只港股的回购记录/回购明细/回购金额（如"小米回购了多少"）
  - 用户要统计某港股一段时间内的回购天数、股数、金额、价格区间
allowed-tools: Bash(agent-browser:*)
---

# 港股持仓与淡仓查询技能（CCASS + 港股通/北向资金 + DI权益披露 + SFC淡仓申报 + 回购明细）

## 环境自检（安装后首次使用前强制执行）

本技能依赖以下组件，每次加载时先执行环境检查，缺失项自动安装：

### 依赖清单

| 依赖 | 类型 | 检查方式 | 自动安装方式 |
|------|------|---------|-------------|
| `agent-browser` CLI | 命令行工具 | `which agent-browser` | `npm install -g @anthropic-ai/agent-browser` |
| `agent-browser` 技能 | WorkBuddy 技能 | `ls ~/.workbuddy/skills/agent-browser/SKILL.md` | 通过 `find-skills` 搜索安装 |
| `hk-short-selling-analysis` 技能 | WorkBuddy 技能（推荐） | `ls ~/.workbuddy/skills/hk-short-selling-analysis/SKILL.md` | 通过 `find-skills` 搜索安装 |

### 自检流程

```bash
# 1. 检查 agent-browser CLI
if ! which agent-browser > /dev/null 2>&1; then
    echo "[MISSING] agent-browser CLI — 开始安装..."
    npm install -g @anthropic-ai/agent-browser
else
    echo "[OK] agent-browser CLI: $(which agent-browser)"
fi

# 2. 检查 agent-browser 技能
if [ ! -f ~/.workbuddy/skills/agent-browser/SKILL.md ]; then
    echo "[MISSING] agent-browser 技能 — 请通过 find-skills 安装"
else
    echo "[OK] agent-browser 技能已安装"
fi

# 3. 检查 hk-short-selling-analysis 技能（推荐但非必需）
if [ ! -f ~/.workbuddy/skills/hk-short-selling-analysis/SKILL.md ]; then
    echo "[WARN] hk-short-selling-analysis 技能未安装（推荐安装，用于淡仓分析联动）"
else
    echo "[OK] hk-short-selling-analysis 技能已安装"
fi
```

### 自检结果处理规则

| 结果 | 处理方式 |
|------|---------|
| agent-browser CLI 缺失 | **阻塞**：必须先安装才能继续，自动执行 `npm install -g` |
| agent-browser 技能缺失 | **阻塞**：必须先加载 `find-skills` 搜索安装 |
| hk-short-selling-analysis 缺失 | **警告**：不影响核心功能，告知用户可选安装，不要中断流程 |

---

## 概述

本技能覆盖港股持仓与淡仓三大官方数据源：

| 系统 | 用途 | 网址 | 查询方式 |
|------|------|------|---------|
| CCASS 持股纪录查询 | 查询券商/托管机构在指定日期的实际持仓量及百分比 | https://www3.hkexnews.hk/sdw/search/searchsdw_c.aspx | agent-browser 浏览器自动化 |
| DI 权益披露系统 | 查询大股东/机构的权益变动事件（增持/减持/借出/收回/衍生工具等） | https://di.hkex.com.hk/di/ | agent-browser 浏览器自动化 |
| SFC 淡仓申报 | 查询全市场指明股份的合计须申报淡仓（股数+市值），每周更新 | https://sc.sfc.hk/TuniS/www.sfc.hk/TC/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares | curl 直接下载 CSV（无需浏览器） |

> **SFC 淡仓数据特点**：每周五发布一次，包含所有需申报的港股淡仓合计数据（约 1200 条记录），数据格式为 CSV。页面同时提供各期 PDF/CSV 下载链接。

---

## 功能 A：CCASS 持股查询（单日期）

### 适用场景

- 查询某只股票在某日各 CCASS 参与者的完整持股量和百分比
- 输出 CSV 文件（只保存 CSV，不生成 HTML 报告）

### 已验证操作流程

**关键教训**：港交所 CCASS 页面是 ASP.NET WebForms，`agent-browser fill` 对日期控件无效，`click` 搜索按钮可能不触发 postback。必须用 `eval` 直接操作 DOM。

#### 步骤 1：打开页面并提交查询

```bash
agent-browser open "https://www3.hkexnews.hk/sdw/search/searchsdw_c.aspx"
agent-browser wait --load networkidle

# 用 JS 直接设置表单值并触发 ASP.NET postback
agent-browser eval "document.querySelector('input[name=\"txtShareholdingDate\"]').value = '2025/09/30'; document.querySelector('input[name=\"txtStockCode\"]').value = '01810'; __doPostBack('btnSearch','')"
agent-browser wait --load networkidle
```

#### 步骤 2：分 4 批提取全部参与者数据

CCASS 结果表通常 400+ 行，单次 `eval` 返回数据可能截断。分 4 批提取，管道分隔：

```bash
# 批次 1：第 1-100 条
agent-browser eval "var t=document.querySelectorAll('table');var p=[];for(var i=0;i<t.length;i++){var r=t[i].querySelectorAll('tr');if(r.length>10){for(var j=1;j<=100&&j<r.length;j++){var c=r[j].querySelectorAll('td');if(c.length>=5)p.push(c[0].innerText.trim()+'|'+c[1].innerText.trim()+'|'+c[3].innerText.trim()+'|'+c[4].innerText.trim());}break;}}p.join('\n')"

# 批次 2：第 101-200 条
agent-browser eval "var t=document.querySelectorAll('table');var p=[];for(var i=0;i<t.length;i++){var r=t[i].querySelectorAll('tr');if(r.length>10){for(var j=101;j<=200&&j<r.length;j++){var c=r[j].querySelectorAll('td');if(c.length>=5)p.push(c[0].innerText.trim()+'|'+c[1].innerText.trim()+'|'+c[3].innerText.trim()+'|'+c[4].innerText.trim());}break;}}p.join('\n')"

# 批次 3：第 201-300 条
agent-browser eval "var t=document.querySelectorAll('table');var p=[];for(var i=0;i<t.length;i++){var r=t[i].querySelectorAll('tr');if(r.length>10){for(var j=201;j<=300&&j<r.length;j++){var c=r[j].querySelectorAll('td');if(c.length>=5)p.push(c[0].innerText.trim()+'|'+c[1].innerText.trim()+'|'+c[3].innerText.trim()+'|'+c[4].innerText.trim());}break;}}p.join('\n')"

# 批次 4：第 301+ 条
agent-browser eval "var t=document.querySelectorAll('table');var p=[];for(var i=0;i<t.length;i++){var r=t[i].querySelectorAll('tr');if(r.length>10){for(var j=301;j<r.length;j++){var c=r[j].querySelectorAll('td');if(c.length>=5)p.push(c[0].innerText.trim()+'|'+c[1].innerText.trim()+'|'+c[3].innerText.trim()+'|'+c[4].innerText.trim());}break;}}p.join('\n')"
```

> **注意**：`eval` 中不能用 `return` 语句，直接用表达式或 `JSON.stringify()`。管道 `|` 分隔是因为参与者名称不含该字符。

#### 步骤 3：合并数据并生成 CSV

将 4 批输出合并，解析管道分隔行，写入 CSV：

```python
import csv

batches = [batch1, batch2, batch3, batch4]  # 替换为实际输出

participants = []
for batch in batches:
    if not batch:
        continue
    for line in batch.strip().split('\n'):
        parts = line.strip().split('|')
        if len(parts) >= 4:
            participants.append([parts[0], parts[1], parts[2], parts[3]])

filename = f'{stock_code}_CCASS_{date}.csv'
with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['排名', '参与者编号', '参与者名称', '持股量', '占已发行股份%'])
    for i, p in enumerate(participants, 1):
        w.writerow([i, p[0], p[1], p[2], p[3]])
```

#### 步骤 4：关闭浏览器

```bash
agent-browser close
```

#### 步骤 5：输出摘要

查询完成后，输出：
1. 汇总数据：CCASS 总持股、参与者数量、占已发行股份%
2. Top 10 托管行表格
3. 关键发现（如港股通合计、互联网券商分布等）

### 输出规范

- **只保存 CSV 文件**，不生成 HTML 报告
- 文件命名：`{股票代码}_CCASS_{日期}.csv`（如 `01810_CCASS_20250930.csv`）
- 同时交付 CSV 文件给用户

---

## 功能 B：CCASS 多日期对比分析

### 适用场景

- 对比同一股票在两个日期的持股结构变化
- 列出持股量变化 Top N 和占比变化 Top N

### 操作流程

#### 步骤 1：分别查询两个日期的数据

按照功能 A 的流程，分别查询日期 A 和日期 B，生成两个 CSV 文件。

#### 步骤 2：运行对比分析脚本

```bash
python scripts/ccass_compare.py {csv_a} {csv_b} --top 10 --label1 "{日期A}" --label2 "{日期B}"
```

脚本输出：
- 总体变化概况（参与者数、总持股变化）
- 持股量变化 Top 10（按绝对值降序）
- 占比变化 Top 10（按绝对值降序，单位 pp）

#### 步骤 3：（可选）输出完整变化明细

```bash
python scripts/ccass_compare.py {csv_a} {csv_b} --top 10 --output changes.csv
```

### 手动对比（不用脚本）

如果没有对比脚本，用 Python 直接处理：

```python
import csv

def load_csv(path):
    data = {}
    with open(path, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            code = row['参与者编号']
            data[code] = {
                'name': row['参与者名称'],
                'shares': int(row['持股量'].replace(',','').replace('"','')),
                'pct': float(row['占已发行股份%'].replace('%','').replace('"',''))
            }
    return data

old = load_csv('01810_CCASS_20250930.csv')
new = load_csv('01810_CCASS_20260520.csv')

all_codes = set(old.keys()) | set(new.keys())
changes = []
for code in all_codes:
    o = old.get(code, {'name': '', 'shares': 0, 'pct': 0})
    n = new.get(code, {'name': o['name'], 'shares': 0, 'pct': 0})
    name = n['name'] or o['name']
    changes.append((code, name, n['shares'] - o['shares'], round(n['pct'] - o['pct'], 4)))

# 按持股量变化排序
by_shares = sorted(changes, key=lambda x: abs(x[2]), reverse=True)
# 按占比变化排序
by_pct = sorted(changes, key=lambda x: abs(x[3]), reverse=True)
```

### 输出规范

对比分析输出必需包含 `<analysis>` 和 `<summary>` 标签，内容包括：
1. 总体变化表（总持股、参与者数变化）
2. 持股量变化 Top N 表格
3. 占比变化 Top N 表格
4. 核心发现要点

### 注意事项

- CCASS 查询范围：过去 12 个月内任意工作日（免费在线）
- 如遇周日或公众假期，自动显示最近工作日数据
- **沪深股通（北向资金）持股不在此系统显示**
- 超过 12 个月的历史数据需书面申请：psh@hkex.com.hk（最多 7 年，收费）

---

## 功能 C：DI 权益披露系统

### 适用场景

- 查询大股东或机构投资者在一段时期内的所有权益变动记录
- 按任意代码类型统计（借出、收回、增持、减持、衍生工具等）
- 计算净变动量、累计持仓变化、分类汇总等

### URL 构造规则

```
https://di.hkex.com.hk/di/NSSrchCorpList.aspx?sa1=cl&scsd={开始日期}&sced={结束日期}&sc={股票代码}&src=MAIN&lang=ZH&g_lang=zh-HK
```

参数说明：

| 参数 | 说明 | 示例 |
|------|------|------|
| `scsd` | 查询开始日期 | `25/05/2025`（格式：DD/MM/YYYY） |
| `sced` | 查询结束日期 | `25/05/2026` |
| `sc` | 股票代码（4位，含前导0） | `01810` |
| 其余参数 | 固定不变 | `sa1=cl&src=MAIN&lang=ZH&g_lang=zh-HK` |

> **重要**：系统限制单次查询**起止日期不超过 1 年（365 天）**。

### 分段查询策略（处理"所有"/"全部"/"截止到XX"的情况）

当用户没有给出明确起止日期，或要查询超过1年的数据时，必须自动分段查询。

> **⚠️ 关键限制：DI 系统 Session 缓存**
>
> DI 系统通过 URL 中的 `sid` 参数维护会话状态。**同一个 sid 只能查询一个时间段**。如果在同一浏览器 session 中切换时间段（即用同样的 sid 查不同的 scsd/sced），后续查询会返回空数据。
>
> 因此分段查询时：
> - **每查完一段，必须 `agent-browser close` 并等待至少 10 秒再开启新 session**
> - 或者：**如果只需要最近一年数据，优先告知用户当前只能完成一段（最近一年），询问是否需要继续查更早年份**
> - 完整历史（如 2018-2026，6-7段）需 ~30 分钟（每段 3-5 分钟查询 + 10 秒间隔）
>
> **推荐策略**：先查最近一段（最新数据最常用），完成分析后告知用户已覆盖的时间范围，询问是否需要继续查更早年份。

#### 分段规则

```python
from datetime import date, timedelta

def split_query_periods(start_date: date, end_date: date) -> list:
    """将长时间段拆分为不超过365天的区间列表"""
    periods = []
    current = start_date
    while current < end_date:
        period_end = min(current + timedelta(days=364), end_date)
        periods.append((current, period_end))
        current = period_end + timedelta(days=1)
    return periods

# 当用户说"截止到XXXX年XX月XX日"或"所有"时：
# - 起始日期：默认 2020-01-01（如股票更早上市则相应调整）
# - 结束日期：用户指定日期，或今日
```

#### 分段查询示例（2020-01-01 至 2026-05-25，共多段）

```
第1段：scsd=01/01/2020&sced=31/12/2020
第2段：scsd=01/01/2021&sced=31/12/2021
第3段：scsd=01/01/2022&sced=31/12/2022
第4段：scsd=01/01/2023&sced=31/12/2023
第5段：scsd=01/01/2024&sced=31/12/2024
第6段：scsd=01/01/2025&sced=25/05/2026
```

### 操作流程

#### 步骤 1：打开查询页面（每段循环）

```bash
agent-browser open "https://di.hkex.com.hk/di/NSSrchCorpList.aspx?sa1=cl&scsd=25/05/2025&sced=25/05/2026&sc=01810&src=MAIN&lang=ZH&g_lang=zh-HK"
agent-browser wait --load networkidle
agent-browser snapshot -i
```

#### 步骤 2：选择"所有披露權益通知"

页面加载后会显示通知类型选项，需要进入「所有披露權益通知」列表。

**方法 A（推荐 — 直接 URL 导航）**：从当前页面提取链接 href，用 `agent-browser open` 直接跳转：

```bash
# 从 snapshot -i 中找到「所有披露權益通知」的 ref，或直接用 eval 提取 href：
agent-browser eval "var as=document.querySelectorAll('a');for(var i=0;i<as.length;i++){if(as[i].textContent.indexOf('所有披露')>=0){as[i].href}}"

# 拿到 href 后用 open 直接跳转（se2=an&sid=...&corpn=...）
agent-browser open "https://di.hkex.com.hk/di/NSAllFormList.aspx?sa2=an&sid=208656&corpn=...&sd=..."
agent-browser wait --load networkidle
agent-browser snapshot
```

**方法 B（备选 — click）**：如果 click 可用，也可尝试：

```bash
agent-browser click @e_all_notices    # 注意 ref 每次页面加载会变化
agent-browser wait --load networkidle
agent-browser snapshot
```

> **推荐方法 A**：click 在某些 DI 页面可能不触发跳转（ASP.NET postback 问题），直接 URL 导航更可靠。

#### 步骤 3：提取通知列表

页面显示权益变动通知列表，字段包括：

| 字段 | 说明 |
|------|------|
| 通知日期 | 披露日期 |
| 申报人 | 大股东/机构名称 |
| 地位代码 | 申报人身份（见地位代码表） |
| 披露理由代码 | 变动类型代码（见下方完整代码表） |
| 股份数目 | 本次变动的股份数量 |
| 变动后持股 | 变动后总持股量 |

```bash
agent-browser snapshot   # 读取列表内容
```

> **分页处理**：DI 系统的 NSAllFormList.aspx 分页通过 URL 参数控制，**不要用 click**（click 不触发翻页）。直接用 URL 加 `&pg=N` 参数跳转：
> ```bash
> # 第1页（默认）
> agent-browser open "https://di.hkex.com.hk/di/NSAllFormList.aspx?...&pg=1"
> # 第2页
> agent-browser open "https://di.hkex.com.hk/di/NSAllFormList.aspx?...&pg=2"
> # 第3页
> agent-browser open "https://di.hkex.com.hk/di/NSAllFormList.aspx?...&pg=3"
> agent-browser wait --load networkidle
> agent-browser snapshot
> ```
>
> 如果不知道总页数，可以在 page 1 的 snapshot 中找到最后一个页码数字，或直接用 eval 检查：
> ```bash
> agent-browser eval "var links=document.querySelectorAll('a');var max=1;for(var i=0;i<links.length;i++){var t=links[i].textContent.trim();var n=parseInt(t);if(n>max)max=n;}max"
> ```

#### 步骤 4：合并多段数据并统计分析

```python
import pandas as pd
from datetime import datetime

# all_records: [(日期, 申报人, 地位代码, 披露代码, 股数, 变动后持股), ...]
df = pd.DataFrame(all_records, columns=['日期', '申报人', '地位代码', '披露代码', '股数', '变动后持股'])
df['日期'] = pd.to_datetime(df['日期'])
df = df.sort_values('日期').drop_duplicates()  # 去重（分段边界可能重叠）

# -------------------------------------------------------
# 通用统计函数：按披露代码分组汇总
# -------------------------------------------------------
def analyze_by_codes(df, institution_name=None, codes=None, date_from=None, date_to=None):
    """
    按指定条件统计权益变动。
    
    参数：
      institution_name: 机构名称关键词（None=不过滤）
      codes: 要统计的披露代码列表（None=统计全部）
      date_from / date_to: 日期范围过滤（None=不限）
    
    返回：
      summary_df: 按代码分组的汇总表
      detail_df: 过滤后的明细表
    """
    result = df.copy()
    
    if institution_name:
        result = result[result['申报人'].str.contains(institution_name, na=False)]
    if codes:
        result = result[result['披露代码'].isin(codes)]
    if date_from:
        result = result[result['日期'] >= pd.to_datetime(date_from)]
    if date_to:
        result = result[result['日期'] <= pd.to_datetime(date_to)]
    
    summary = result.groupby('披露代码').agg(
        记录数=('股数', 'count'),
        总股数=('股数', 'sum')
    ).reset_index()
    
    # 附加代码说明
    summary['说明'] = summary['披露代码'].map(DI_CODE_DESC)
    
    return summary, result.sort_values('日期', ascending=False)


# -------------------------------------------------------
# 常用场景快捷统计
# -------------------------------------------------------
def analyze_lending(df, institution_name):
    """统计借出/收回（1313/1314）"""
    target = df[df['申报人'].str.contains(institution_name, na=False)]
    lent     = target[target['披露代码'] == '1313(L)']['股数'].sum()
    returned = target[target['披露代码'] == '1314(L)']['股数'].sum()
    net      = lent - returned
    return {'总借出': lent, '总收回': returned, '净借出': net, '记录数': len(target)}

def analyze_long_position_change(df, institution_name):
    """统计好仓变化（买入1101/1001 vs 卖出1201/1202）"""
    target = df[df['申报人'].str.contains(institution_name, na=False)]
    buy_codes  = [c for c in target['披露代码'].unique() if c.startswith('11') or c.startswith('10')]
    sell_codes = [c for c in target['披露代码'].unique() if c.startswith('12')]
    bought = target[target['披露代码'].isin(buy_codes)]['股数'].sum()
    sold   = target[target['披露代码'].isin(sell_codes)]['股数'].sum()
    return {'总买入': bought, '总卖出': sold, '净增持': bought - sold}

def analyze_short_position_change(df, institution_name):
    """统计淡仓变化（借入1402 vs 归还1502）"""
    target = df[df['申报人'].str.contains(institution_name, na=False)]
    borrowed = target[target['披露代码'] == '1402(S)']['股数'].sum()
    returned = target[target['披露代码'] == '1502(S)']['股数'].sum()
    return {'总借入': borrowed, '总归还': returned, '净淡仓': borrowed - returned}
```

---

## 功能 D：SFC 淡仓数据查询（单日期）

### 适用场景

- 查询港股最新一期（或指定日期）全市场须申报淡仓数据
- 获取每只股票的淡仓股数、淡仓市值（港元）
- 筛选特定股票或排序分析后保存 CSV

### SFC CSV 下载 URL 构造规则

```
# 最新数据页面（列表页）
https://sc.sfc.hk/TuniS/www.sfc.hk/TC/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares

# CSV 直接下载地址（格式固定）
https://www.sfc.hk/-/media/EN/pdf/spr/{YYYY}/{MM}/{DD}/Short_Position_Reporting_Aggregated_Data_{YYYYMMDD}.csv
```

**URL 参数说明**：

| 部分 | 说明 | 示例 |
|------|------|------|
| `{YYYY}` | 年份（4位） | `2026` |
| `{MM}` | 月份（2位，前导零） | `05` |
| `{DD}` | 日期（2位，前导零） | `15` |
| `{YYYYMMDD}` | 日期紧凑格式 | `20260515` |

> **数据发布日期规律**：SFC 淡仓数据通常**每周五**发布。可通过列表页确认最新可用日期。

### 操作流程

#### 步骤 1：确定查询日期

```python
# 场景 A：用户未指定日期 → 查询最新
# 先访问列表页，找到最新的 CSV 链接日期
# 或直接根据当前日期推算最近的周五

# 场景 B：用户指定了日期 → 直接构造 URL
target_date = "2026/05/15"  # 用户指定
```

#### 步骤 2：下载 CSV

```bash
# 用 curl 直接下载（无需浏览器）
curl -s -o "sfc_short_positions_{YYYYMMDD}.csv" \
  "https://www.sfc.hk/-/media/EN/pdf/spr/{YYYY}/{MM}/{DD}/Short_Position_Reporting_Aggregated_Data_{YYYYMMDD}.csv"

# 验证下载
wc -l "sfc_short_positions_{YYYYMMDD}.csv"
```

如果直接 CSV 下载失败（日期可能不是发布日期），先访问列表页确认日期：

```bash
# 方法1：用 WebFetch 抓取页面获取最新 CSV 链接
# 方法2：用 agent-browser 打开页面，点击"连结至最新的CSV档案"

agent-browser open "https://sc.sfc.hk/TuniS/www.sfc.hk/TC/Regulatory-functions/Market/Short-position-reporting/Aggregated-reportable-short-positions-of-specified-shares"
agent-browser wait --load networkidle
agent-browser snapshot

# 从 snapshot 中找到最新的 CSV 链接并点击/提取 URL
```

#### 步骤 3：数据验证与统计

```python
import csv

# ⚠️ 强制规则：SFC CSV 使用英文名，输出时必须转换为中文名。
# 映射表覆盖常见港股，未知代码自动回退为英文名。
SFC_CN_NAMES = {
    '1': '长和', '2': '中电控股', '3': '香港中华煤气', '4': '九龙仓集团', '5': '汇丰控股',
    '6': '电能实业', '8': '电讯盈科', '10': '恒隆集团', '11': '恒生银行', '12': '恒基地产',
    '13': '和黄医药', '14': '希慎兴业', '16': '新鸿基地产', '17': '新世界发展', '19': '太古股份公司A',
    '23': '东亚银行', '27': '银河娱乐', '66': '港铁公司', '83': '信和置业', '101': '恒隆地产',
    '175': '吉利汽车', '241': '阿里健康', '267': '中信股份', '268': '金蝶国际', '270': '粤海投资',
    '285': '比亚迪电子', '288': '万洲国际', '291': '华润啤酒', '316': '东方海外国际', '322': '康师傅控股',
    '386': '中国石油化工股份', '388': '香港交易所', '390': '中国中铁', '489': '东风集团股份', '669': '创科实业',
    '688': '中国海外发展', '700': '腾讯控股', '762': '中国联通', '788': '中国铁塔', '823': '领展房产基金',
    '857': '中国石油股份', '868': '信义光能', '881': '中升控股', '883': '中国海洋石油', '914': '海螺水泥',
    '939': '建设银行', '941': '中国移动', '960': '龙湖集团', '992': '联想集团', '998': '中信银行',
    '1024': '快手-W', '1044': '恒安国际', '1088': '中国神华', '1093': '石药集团', '1109': '华润置地',
    '1113': '长实集团', '1171': '兖矿能源', '1177': '中国生物制药', '1186': '中国铁建', '1193': '华润燃气',
    '1211': '比亚迪股份', '1288': '农业银行', '1299': '友邦保险', '1336': '新华保险', '1339': '中国人保',
    '1347': '华虹半导体', '1378': '中国宏桥', '1398': '工商银行', '1658': '邮储银行', '1766': '中国中车',
    '1772': '赣锋锂业', '1800': '中国交通建设', '1810': '小米集团-W', '1816': '中广核电力', '1833': '平安好医生',
    '1876': '百威亚太', '1898': '中煤能源', '1919': '中远海控', '1928': '金沙中国有限公司', '1929': '周大福',
    '1958': '北京汽车', '1988': '民生银行', '1997': '九龙仓置业', '2007': '碧桂园', '2013': '微盟集团',
    '2015': '理想汽车-W', '2018': '瑞声科技', '2020': '安踏体育', '2196': '复星医药', '2202': '万科企业',
    '2318': '中国平安', '2319': '蒙牛乳业', '2328': '中国财险', '2331': '李宁', '2333': '长城汽车',
    '2338': '潍柴动力', '2357': '中航科工', '2359': '药明康德', '2382': '舜宇光学科技', '2388': '中银香港',
    '2600': '中国铝业', '2601': '中国太保', '2618': '京东物流', '2628': '中国人寿', '2688': '新奥能源',
    '2800': '盈富基金', '2822': '南方A50', '2823': 'iShares安硕A50', '2828': '恒生中国企业', '2899': '紫金矿业',
    '3033': '南方恒生科技', '3067': '安硕恒生科技', '3088': '华夏恒生科技', '3110': 'GX恒生高股息率',
    '3188': '华夏沪深三百', '3226': '南方科创板50', '3328': '交通银行', '3333': '中国恒大', '3606': '福耀玻璃',
    '3690': '美团-W', '3750': '宁德时代', '3800': '协鑫科技', '3968': '招商银行', '3988': '中国银行',
    '3993': '洛阳钼业', '6030': '中信证券', '6060': '众安在线', '6098': '碧桂园服务', '6186': '中国飞鹤',
    '6618': '京东健康', '6690': '海尔智家', '6823': '香港电讯-SS', '6862': '海底捞', '6881': '中国银河',
    '6988': '乐享集团', '7226': 'XL二南方恒科', '7500': 'FI二南方恒指', '7552': 'XI二南方恒科',
    '9618': '京东集团-SW', '9626': '哔哩哔哩-W', '9633': '农夫山泉', '9660': '地平线机器人-W',
    '9688': '再鼎医药', '9698': '万国数据-SW', '9863': '零跑汽车', '9868': '小鹏汽车-W',
    '9888': '百度集团-SW', '9898': '微博-SW', '9961': '携程集团-S', '9988': '阿里巴巴-W',
    '9992': '泡泡玛特', '9999': '网易-S',
}

def _sfc_cn_name(code, en_name):
    """取中文名，未知代码回退英文名"""
    return SFC_CN_NAMES.get(code, en_name)

def load_sfc_csv(filepath):
    """加载 SFC 淡仓 CSV 并返回统计数据（含中文名）"""
    data = {}
    total = 0
    nonzero = 0
    max_name = ''
    max_hkd = 0
    
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            code = row['Stock Code']
            en_name = row['Stock Name']
            cn_name = SFC_CN_NAMES.get(code, en_name)
            shares = int(row['Aggregated Reportable Short Positions (Shares)'])
            hkd = int(row['Aggregated Reportable Short Positions (HK$)'])
            
            data[code] = {'name': cn_name, 'en_name': en_name, 'shares': shares, 'hkd': hkd}
            
            if hkd > 0:
                nonzero += 1
            if hkd > max_hkd:
                max_hkd = hkd
                max_name = cn_name
    
    return data, {
        'total': total,
        'nonzero': nonzero,
        'zero': total - nonzero,
        'max_name': max_name,
        'max_hkd': max_hkd
    }

# 使用示例
data, stats = load_sfc_csv('sfc_short_positions_20260515.csv')
print(f"总记录: {stats['total']}, 有淡仓: {stats['nonzero']}, 零淡仓: {stats['zero']}")
```

#### 步骤 4：输出摘要

查询完成后输出：
1. 数据日期、总记录数、有淡仓/零淡仓记录数
2. TOP 10 淡仓市值排名（股票代码+名称+市值）
3. TOP 10 淡仓股数排名（股票代码+名称+股数）

### 输出规范

- CSV 文件命名：`sfc_short_positions_{YYYYMMDD}.csv`（如 `sfc_short_positions_20260515.csv`）
- 文件保留原始 CSV 格式（5 列：Date, Stock Code, Stock Name, Shares, HK$）
- 同时交付 CSV 文件给用户

---

## 功能 E：SFC 淡仓多日期对比分析

### 适用场景

- 对比两期（或更多期）全市场淡仓变化
- 找出淡仓市值/股数变化最大的股票
- 按指定排名（TOP N）输出变化明细

### 操作流程

#### 步骤 1：下载两期 CSV

分别下载日期 A 和日期 B 的 CSV 文件（按功能 D 流程）。

```bash
# 下载上期数据
curl -s -o "sfc_short_positions_{date_prev}.csv" \
  "https://www.sfc.hk/-/media/EN/pdf/spr/{YYYY}/{MM}/{DD}/Short_Position_Reporting_Aggregated_Data_{date_prev}.csv"

# 下载本期数据
curl -s -o "sfc_short_positions_{date_curr}.csv" \
  "https://www.sfc.hk/-/media/EN/pdf/spr/{YYYY}/{MM}/{DD}/Short_Position_Reporting_Aggregated_Data_{date_curr}.csv"
```

#### 步骤 2：运行对比分析

```python
import csv

def load_sfc_data(filepath):
    """加载 SFC 淡仓数据，返回 {stock_code: {name, en_name, shares, hkd}}（name=中文名）"""
    data = {}
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row['Stock Code']
            en_name = row['Stock Name']
            data[code] = {
                'name': SFC_CN_NAMES.get(code, en_name),
                'en_name': en_name,
                'shares': int(row['Aggregated Reportable Short Positions (Shares)']),
                'hkd': int(row['Aggregated Reportable Short Positions (HK$)'])
            }
    return data

def compare_sfc(prev_file, curr_file, top_n=10):
    """对比两期 SFC 淡仓数据"""
    prev = load_sfc_data(prev_file)
    curr = load_sfc_data(curr_file)
    
    # 1. 总体统计
    prev_total_hkd = sum(p['hkd'] for p in prev.values())
    curr_total_hkd = sum(c['hkd'] for c in curr.values())
    
    print(f"全市场淡仓总市值: {prev_total_hkd:,.0f} → {curr_total_hkd:,.0f}")
    print(f"变动: {curr_total_hkd - prev_total_hkd:+,.0f} "
          f"({(curr_total_hkd - prev_total_hkd) / prev_total_hkd * 100:+.1f}%)")
    
    # 2. 逐股对比
    all_codes = set(prev.keys()) | set(curr.keys())
    changes = []
    for code in all_codes:
        p = prev.get(code, {'name': '', 'shares': 0, 'hkd': 0})
        c = curr.get(code, {'name': '', 'shares': 0, 'hkd': 0})
        name = c['name'] or p['name'] or SFC_CN_NAMES.get(code, '')
        
        hkd_change = c['hkd'] - p['hkd']
        shares_change = c['shares'] - p['shares']
        pct_change = (hkd_change / p['hkd'] * 100) if p['hkd'] > 0 else (float('inf') if c['hkd'] > 0 else 0)
        
        changes.append({
            'code': code,
            'name': name,
            'curr_hkd': c['hkd'],
            'prev_hkd': p['hkd'],
            'curr_shares': c['shares'],
            'prev_shares': p['shares'],
            'hkd_change': hkd_change,
            'shares_change': shares_change,
            'pct_change': pct_change,
            'direction': '↑' if hkd_change > 0 else ('↓' if hkd_change < 0 else '→')
        })
    
    # 3. 按市值变动绝对值排序
    by_hkd = sorted(changes, key=lambda x: abs(x['hkd_change']), reverse=True)[:top_n]
    # 按股数变动绝对值排序
    by_shares = sorted(changes, key=lambda x: abs(x['shares_change']), reverse=True)[:top_n]
    # 按变动百分比排序（有意义的基准）
    by_pct = sorted(
        [c for c in changes if abs(c['pct_change']) < 10000],
        key=lambda x: abs(x['pct_change']), reverse=True
    )[:top_n]
    
    # 4. 输出表格（⚠️ 必须包含淡仓股份数列）
    print(f"\n{'='*120}")
    print(f"淡仓市值变动 TOP {top_n}")
    print(f"{'='*120}")
    print(f"{'代码':<6} {'股票名称':<22} {'本期股份':>14} {'上期股份':>14} {'股份变动':>14} "
          f"{'本期市值':>14} {'市值变动额':>14} {'变动%':>8}")
    print(f"{'-'*120}")
    for c in by_hkd:
        sign = '+' if c['hkd_change'] > 0 else ''
        pct_str = f"{c['pct_change']:+.1f}%" if abs(c['pct_change']) < float('inf') else 'NEW'
        print(f"{c['code']:<6} {c['name']:<22} {c['curr_shares']:>14,} {c['prev_shares']:>14,} "
              f"{c['direction']} {sign}{c['shares_change']:>11,} "
              f"{c['curr_hkd']:>14,} {c['direction']} {sign}{c['hkd_change']:>11,} {pct_str:>7}")
    
    # 5. 同时输出按当前市值排名的 TOP N 对比（⚠️ 必须包含淡仓股份数列）
    print(f"\n{'='*120}")
    print(f"当前淡仓市值 TOP {top_n} 对比")
    print(f"{'='*120}")
    top_by_curr = sorted(changes, key=lambda x: x['curr_hkd'], reverse=True)[:top_n]
    print(f"{'排名':<4} {'代码':<6} {'股票名称':<22} {'本期股份':>14} {'上期股份':>14} {'股份变动':>14} "
          f"{'本期市值':>14} {'市值变动额':>14} {'变动%':>8}")
    print(f"{'-'*120}")
    for i, c in enumerate(top_by_curr, 1):
        sign = '+' if c['hkd_change'] > 0 else ''
        pct_str = f"{c['pct_change']:+.1f}%" if abs(c['pct_change']) < float('inf') else 'NEW'
        print(f"{i:<4} {c['code']:<6} {c['name']:<22} {c['curr_shares']:>14,} {c['prev_shares']:>14,} "
              f"{c['direction']} {sign}{c['shares_change']:>11,} "
              f"{c['curr_hkd']:>14,} {c['direction']} {sign}{c['hkd_change']:>11,} {pct_str:>7}")
    
    return changes, by_hkd, top_by_curr

# 使用示例
changes, by_hkd, top_by_curr = compare_sfc(
    'sfc_short_positions_20260508.csv',
    'sfc_short_positions_20260515.csv',
    top_n=5
)
```

### 输出规范

对比分析输出应包含：
1. **总体概况**：全市场淡仓总市值变化、有淡仓股票数量变化
2. **当前淡仓 TOP N 对比表**：按本期市值排名，每只股票**必须包含以下列**：排名、代码、**中文名称**、**淡仓股份数（本期+上期+变动）**、淡仓市值（本期+上期+变动）、变动百分比、方向箭头
3. **淡仓变动 TOP N**：按变动绝对值排名，同上格式（含股份数列、中文名称）
4. **核心发现要点**：哪些股票空头加仓/减仓最猛、整体市场情绪方向

> ⚠️ **强制规则**：
> - 股票名称**必须显示中文名**（使用内置 `SFC_CN_NAMES` 映射表，未知代码回退英文名）
> - 所有 SFC 对比输出表格**必须包含淡仓股份数列**（本期股份数、上期股份数、股份变动），不可省略。

### 多日期趋势分析（3期以上）

当用户要求查看一段时间的趋势时：

```python
def multi_period_trend(market_data, code=None, metric='hkd'):
    """
    分析多期淡仓趋势。
    
    参数:
      market_data: {date_str: data_dict} - 多期数据
      code: 股票代码（None=全市场）
      metric: 'hkd' | 'shares'
    """
    dates = sorted(market_data.keys())
    values = []
    for date in dates:
        if code:
            v = market_data[date].get(code, {}).get(metric, 0)
        else:
            v = sum(d.get(metric, 0) for d in market_data[date].values())
        values.append(v)
    
    for i in range(len(dates)):
        change = values[i] - values[i-1] if i > 0 else 0
        pct = (change / values[i-1] * 100) if i > 0 and values[i-1] > 0 else 0
        print(f"{dates[i]}: {values[i]:,.0f}  "
              f"({'变动: ' + format(change, '+,.0f') if i > 0 else '初始值'})"
              + (f" ({pct:+.1f}%)" if i > 0 else ""))
```

---

## 功能 F：港股通（互联互通）持股查询

### 适用场景

- 查询某只股票在某日港股通（沪+深）合计持股量及占已发行股份百分比（功能 F1）
- 对比同一股票在两个日期（或一段时期）的港股通持股变化（功能 F2）
- 全市场筛选：找出两日之间港股通持仓变化满足阈值条件的股票（功能 F3）

### 关键信息

**页面 URL**：
```
https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=hk
```

参数 `t=hk` 表示港股通方向（南向资金，内地→港股）。另有北向对应页面（`t=sh` / `t=sz`）。

**页面结构**：
- 与 CCASS 页面同属 ASP.NET WebForms，必须用 `eval` 操作 DOM
- 日期输入框：`#txtShareholdingDate`（格式：YYYY/MM/DD）
- 搜索按钮：`btnSearch`，用 `__doPostBack('btnSearch','')` 触发
- 数据表格：每行 4 列（股份代號、名稱、於中央結算系統的持股量、佔已發行股份/單位百分比）
- 全市场约 900+ 只港股通标的，页面加载后一次性展示全部

**核心区别 vs CCASS**：
| | CCASS | 港股通 |
|------|------|------|
| 数据粒度 | 按参与者（券商/托管行）逐条，每只股票 400+ 行 | 按股票汇总，每只股票 1 行 |
| 查询方式 | 必须输入股票代码 + 日期 | 默认展示全市场，无需股票代码 |
| 数据含义 | 所有托管行的持仓分布 | 内地投资者通过港股通的合计持仓 |

---

### 功能 F1：港股通单日期查询

#### 步骤 1：打开页面并设置日期

```bash
agent-browser open "https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=hk"
agent-browser wait --load networkidle

# 设置日期并触发搜索
agent-browser eval "document.querySelector('#txtShareholdingDate').value='2026/07/02';__doPostBack('btnSearch','')"
agent-browser wait --load networkidle
```

#### 步骤 2：提取指定股票数据

**方式 A（只查一只股票 — 推荐）**：直接搜索目标股票代码所在行

```bash
agent-browser eval "var rows=document.querySelectorAll('table tr');var result='';for(var i=0;i<rows.length;i++){var cells=rows[i].querySelectorAll('td');if(cells.length>=4&&cells[0].innerText.trim()==='01810'){result=cells[0].innerText.trim()+'|'+cells[1].innerText.trim()+'|'+cells[2].innerText.trim()+'|'+cells[3].innerText.trim();break;}}result||'NOT_FOUND'"
```

输出格式：`1810|小米集團－Ｗ|5,156,424,593|19.99%`

**方式 B（提取全市场数据 — 用于后续对比/筛选）**：分 5 批提取全部股票

```bash
# 批次 1：第 1-200 条
agent-browser eval "var rows=document.querySelectorAll('table tr');var p=[];for(var i=0;i<rows.length;i++){var cells=rows[i].querySelectorAll('td');if(cells.length>=4&&i<200){var code=cells[0].innerText.trim();var name=cells[1].innerText.trim();var shares=cells[2].innerText.trim();var pct=cells[3].innerText.trim();if(/^\\d/.test(code))p.push(code+'|'+name+'|'+shares+'|'+pct)}}p.join('\n')"

# 批次 2：第 200-399 条
agent-browser eval "var rows=document.querySelectorAll('table tr');var p=[];for(var i=200;i<rows.length&&i<400;i++){var cells=rows[i].querySelectorAll('td');if(cells.length>=4){var code=cells[0].innerText.trim();var name=cells[1].innerText.trim();var shares=cells[2].innerText.trim();var pct=cells[3].innerText.trim();if(/^\\d/.test(code))p.push(code+'|'+name+'|'+shares+'|'+pct)}}p.join('\n')"

# 继续批次 3 (400-599)、批次 4 (600-799)、批次 5 (800+)
# 索引递增，逻辑同上
```

> **注意**：`eval` 中 `\d` 需双反斜杠转义为 `\\d`。

#### 步骤 3：输出结果

对于单只股票查询，输出表格：
- 股份代號、名称、港股通持股量、占已发行股份%

---

### 功能 F2：港股通多日期对比

#### 操作流程

1. 按功能 F1 方式 A 分别查询日期 A 和日期 B 的持股数据
2. 对比两期股数和占比变化

```python
# 在查询完两期数据后，用 Python 计算变化
date_a = '2026/05/01'
date_b = '2026/07/02'

# data_a = "1810|小米集團－Ｗ|5,418,224,080|20.89%"
# data_b = "1810|小米集團－Ｗ|5,156,424,593|19.99%"

parts_a = data_a.strip().split('|')
parts_b = data_b.strip().split('|')

shares_a = int(parts_a[2].replace(',', ''))
shares_b = int(parts_b[2].replace(',', ''))
pct_a = float(parts_a[3].replace('%', ''))
pct_b = float(parts_b[3].replace('%', ''))

change_shares = shares_b - shares_a
change_pct = round(pct_b - pct_a, 2)

print(f"港股通持股变化（{date_a} → {date_b}）：")
print(f"  持股量: {shares_a:,} → {shares_b:,}  ({change_shares:+,})")
print(f"  占比:   {pct_a}% → {pct_b}%  ({change_pct:+.2f}pp)")
```

#### 输出规范

输出简洁表格，包含：
- 日期、持股量、占比、较上期变动（股数）、占比变动（百分点）

---

### 功能 F3：全市场港股通持仓变化筛选

#### 适用场景

- 找出港股通在某段时间内增持/减持最多的股票
- 筛选港股通持股比例变化超过某个阈值的股票
- 全市场扫描港股通资金流向

#### 操作流程

**步骤 1**：分别查询起始日期和结束日期的全市场数据

按功能 F1 方式 B，分 5 批提取两个日期的全量数据。

**步骤 2**：用 Python 进行交叉对比和筛选

```python
def parse_stock_connect(line):
    """解析管道分隔的港股通数据行，返回 (code, name, shares_int, pct_float)"""
    parts = line.strip().split('|')
    if len(parts) < 4:
        return None
    code = parts[0].strip()
    name = parts[1].strip()
    shares = int(parts[2].replace(',', ''))
    pct = float(parts[3].replace('%', ''))
    return (code, name, shares, pct)

def build_dict(batches):
    """将多批数据合并为 {code: {name, shares, pct}} 字典"""
    data = {}
    for batch in batches:
        if not batch:
            continue
        for line in batch.strip().split('\n'):
            parsed = parse_stock_connect(line)
            if parsed and parsed[0]:
                code, name, shares, pct = parsed
                data[code] = {'name': name, 'shares': shares, 'pct': pct}
    return data

def screen_changes(data_old, data_new, min_shares_change=None, min_pct_change=None, top_n=None):
    """
    筛选港股通持仓变化满足条件的股票。
    
    参数:
      data_old, data_new: build_dict() 输出的两个日期数据
      min_shares_change: 最小持股量变动（股数，正=增持，负=减持，取绝对值比较）
      min_pct_change: 最小占比变动（百分点，取绝对值比较）
      top_n: 返回变化最大的前 N 只股票（按股数变动绝对值排序）
    
    返回: 按变动绝对值降序排列的变化列表
    """
    all_codes = set(data_old.keys()) | set(data_new.keys())
    changes = []
    
    for code in all_codes:
        old = data_old.get(code, {'name': '', 'shares': 0, 'pct': 0})
        new = data_new.get(code, {'name': '', 'shares': 0, 'pct': 0})
        name = new['name'] or old['name']
        
        shares_change = new['shares'] - old['shares']
        pct_change = round(new['pct'] - old['pct'], 2)
        
        direction = '↑' if shares_change > 0 else ('↓' if shares_change < 0 else '→')
        
        passes = True
        if min_shares_change is not None and abs(shares_change) < min_shares_change:
            passes = False
        if min_pct_change is not None and abs(pct_change) < min_pct_change:
            passes = False
        
        if passes:
            changes.append({
                'code': code,
                'name': name,
                'old_shares': old['shares'],
                'new_shares': new['shares'],
                'old_pct': old['pct'],
                'new_pct': new['pct'],
                'shares_change': shares_change,
                'pct_change': pct_change,
                'direction': direction,
            })
    
    # 按股数变动绝对值降序
    changes.sort(key=lambda x: abs(x['shares_change']), reverse=True)
    
    if top_n:
        changes = changes[:top_n]
    
    return changes

# ---------- 使用示例 ----------

# 合并多批数据
data_old = build_dict([batch1_old, batch2_old, batch3_old, batch4_old, batch5_old])
data_new = build_dict([batch1_new, batch2_new, batch3_new, batch4_new, batch5_new])

# 示例1：找出减持超过 5000 万股的股票（TOP 15）
top_reduce = screen_changes(data_old, data_new, min_shares_change=50000000, top_n=15)
# 只取减持的
top_reduce = [c for c in top_reduce if c['shares_change'] < 0]

# 示例2：找出占比变化超过 1 个百分点的股票
top_pct = screen_changes(data_old, data_new, min_pct_change=1.0, top_n=20)

# 示例3：找出增持最多的 10 只股票
top_buy = screen_changes(data_old, data_new, top_n=10)
top_buy = [c for c in top_buy if c['shares_change'] > 0]

# 输出格式
print(f"{'代码':<8} {'名称':<22} {'上期股数':>14} {'本期股数':>14} {'股数变动':>14} {'上期占比':>8} {'本期占比':>8} {'占比变动':>8}")
print("-" * 110)
for c in top_reduce:
    sign = '+' if c['shares_change'] > 0 else ''
    print(f"{c['code']:<8} {c['name']:<22} {c['old_shares']:>14,} {c['new_shares']:>14,} "
          f"{c['direction']} {sign}{c['shares_change']:>11,} "
          f"{c['old_pct']:>7.2f}% {c['new_pct']:>7.2f}% {sign}{c['pct_change']:>+7.2f}pp")
```

#### 输出规范

筛选结果输出表格包含：
- 排名（按变动绝对值）、代码、名称、上期股数、本期股数、股数变动、上期占比、本期占比、占比变动、方向箭头

#### 性能提示

- 全市场数据约 900+ 只股票，分 5 批提取（每批约 200 行），两期共 ~10 次 eval 调用
- 每次切换日期需触发 `__doPostBack` 并等待 `networkidle`
- 整体耗时约 1-2 分钟（视网络速度）

---

## 功能 G：A股通（北向資金）持股查詢

### 适用场景

- 查询某只A股在某季度末外资通过沪股通/深股通的持股量及占比（功能 G1）
- 对比同一A股在两个季度末的北向资金持股变化（功能 G2）
- 全市场筛选：找出北向资金在某季度增持/减持超过阈值的A股（功能 G3）

### 关键信息

**页面 URL**：
```
# 沪股通（北向 → 沪市A股 + 沪市ETF）
https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=sh

# 深股通（北向 → 深市A股 + 深市ETF）
https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=sz
```

**与港股通（t=hk）的关键差异**：

| 维度 | 港股通 t=hk（南向） | A股通 t=sh/t=sz（北向） |
|------|---------------------|--------------------------|
| 资金方向 | 内地资金 → 港股 | 外资 → A股（沪市/深市） |
| 数据频率 | 每日更新 | ⚠️ 每季度更新（自 2024/08/19 起，每季度第五个交易日公布） |
| 典型最新日期 | 最近交易日 | 最近季度末（如 2026/03/31） |
| 百分比列名 | 佔已發行股份/單位百分比 | 佔於[上交/深交]所上市及交易的證券總數的百分比 |
| 股票代码 | 港股代码 1~5 位（不补零） | CCASS内部代码，非A股实际代码（60xxxx/00xxxx/30xxxx） |
| 数据量 | ~900 行 | t=sh ~1900 行, t=sz ~2150 行 |
| 页面标题 H2 | 滬港通及深港通 | 滬股通 / 深股通 |
| ETF | 含港股ETF | 含沪市ETF / 深市ETF（分别排在各自表格前列） |

**季度更新机制详解**：

2024年8月19日起，港交所取消北向资金每日披露，改为**每季度第五个交易日公布上季度末数据**。时间线推算：

| 季度 | 数据截止日 | 首个交易日 | 第5个交易日约 | 备注 |
|------|-----------|-----------|--------------|------|
| Q1 | 3/31 | 4月第1个交易日 | **~4月第5个交易日** | |
| Q2 | 6/30 | 7月第1个交易日 | **~7月第5个交易日** | |
| Q3 | 9/30 | 10月第1个交易日 | **~10月第5个交易日** | 如遇内地国庆长假则大幅顺延（约10月中旬） |
| Q4 | 12/31 | 次年1月第1个交易日 | **~次年1月第5个交易日** | 跨年 |

> **实际操作提示**：
> - 判断当前最新可用日期：打开 `t=sh` 或 `t=sz` 页面，检查 `#txtShareholdingDate` 的默认 value 即可（如 `2026/03/31` 代表 Q1 为最新）。
> - 临近下个季度公布日时（如 7 月初），旧季度数据仍可用，新季度数据需等待第 5 个交易日。
> - Q3 公布日因内地国庆长假（10/1-10/7），实际公布日通常在 10 月中旬，是全年最晚的季度公布日。

**CCASS 内部代码映射规则**：

在 `t=sh` 和 `t=sz` 页面中，股票代码使用的是港交所中央结算系统内部代码，**不是** A 股的实际交易代码。通过实测验证的映射规则如下：

| 市场 | A股实际代码段 | CCASS内部代码模式 | 示例 |
|------|-------------|-------------------|------|
| **沪市** | 600xxx ~ 603xxx | `9` + 后4位 | 601398(工商銀行) → 91398 |
| **沪市** | 688xxx（科创板） | `30` + 序号（从001起） | 688001(華興源創) → 30001 |
| **深市** | 000xxx | `70` + 后3位 | 000538(雲南白藥) → 70538 |
| **深市** | 002xxx | `72` + 后3位 | 002594(比亞迪) → 72594 |
| **深市** | 003xxx | `73` + 后3位 | 003816(中國廣核) → 73816 |
| **深市** | 300xxx（创业板） | `77` + 后3位 | 300001(特銳德) → 77001 |
| **深市** | ETF | `31xxx` | 各ETF各有独立编码 |

> **实际使用建议**：查询时通过股票**名称**识别目标股票（名称列显示完整中文名称），无需手动计算CCASS内部代码。对于编程式批量映射，可以建立完整的代码对照表。

**页面结构**：
- 与 CCASS / 港股通 页面同属 ASP.NET WebForms，必须用 `eval` 操作 DOM
- 日期输入框：`#txtShareholdingDate`（格式：YYYY/MM/DD）
- 搜索按钮：`btnSearch`，用 `__doPostBack('btnSearch','')` 触发
- 数据表格：每行 4 列（股份代號、名稱、於中央結算系統的持股量、佔於[上交/深交]所上市及交易的證券總數的百分比）
- `t=sh` 全市场约 1907 只标的（含科创板 + 沪市 ETF）
- `t=sz` 全市场约 2150 只标的（含主板 + 中小板 + 创业板 + 深市 ETF）

---

### 功能 G1：A股通单日期查询

#### 步骤 1：打开页面并设置日期

```bash
# 沪股通（上海A股）
agent-browser open "https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=sh"
agent-browser wait --load networkidle

# 设置日期并触发搜索（格式与 t=hk 完全一致）
agent-browser eval "document.querySelector('#txtShareholdingDate').value='2026/03/31';__doPostBack('btnSearch','')"
agent-browser wait --load networkidle
```

```bash
# 深股通（深圳A股）
agent-browser open "https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=sz"
agent-browser wait --load networkidle

agent-browser eval "document.querySelector('#txtShareholdingDate').value='2026/03/31';__doPostBack('btnSearch','')"
agent-browser wait --load networkidle
```

#### 步骤 2：提取指定股票数据

**方式 A（按名称搜索单只股票 — 推荐）**：由于代码是CCASS内部码，按名称匹配：

```bash
# 示例：在 t=sh 中查找"工商銀行"（601398）
agent-browser eval "var rows=document.querySelectorAll('table tr');var result='';for(var i=0;i<rows.length;i++){var cells=rows[i].querySelectorAll('td');if(cells.length>=4&&cells[1].innerText.trim().indexOf('工商銀行')>=0){result=cells[0].innerText.trim()+'|'+cells[1].innerText.trim()+'|'+cells[2].innerText.trim()+'|'+cells[3].innerText.trim();break;}}result||'NOT_FOUND'"
```

输出格式：`91398|工商銀行|1,513,077,034|0.56%`

**方式 B（提取全市场数据 — 用于后续对比/筛选）**：分 7 批提取全部股票（每批 ~300 行）：

```bash
# t=sh: ~1907 行，分 7 批
# 批次 1：第 1-300 条
agent-browser eval "var rows=document.querySelectorAll('table tr');var p=[];for(var i=0;i<rows.length&&p.length<300;i++){var cells=rows[i].querySelectorAll('td');if(cells.length>=4){var code=cells[0].innerText.trim();var name=cells[1].innerText.trim();var shares=cells[2].innerText.trim();var pct=cells[3].innerText.trim();if(/^\\d/.test(code))p.push(code+'|'+name+'|'+shares+'|'+pct)}}p.join('\n')"

# 批次 2：第 301-600 条
agent-browser eval "var rows=document.querySelectorAll('table tr');var p=[];var idx=0;for(var i=0;i<rows.length&&p.length<300;i++){var cells=rows[i].querySelectorAll('td');if(cells.length>=4){var code=cells[0].innerText.trim();if(/^\\d/.test(code)){idx++;if(idx>300)p.push(code+'|'+cells[1].innerText.trim()+'|'+cells[2].innerText.trim()+'|'+cells[3].innerText.trim())}}}p.join('\n')"

# 批次 3：第 601-900 条
# 批次 4：第 901-1200 条
# 批次 5：第 1201-1500 条
# 批次 6：第 1501-1800 条
# 批次 7：第 1801+ 条（余数）
# 索引递增，逻辑同上，仅调整 idx>N 的 N 值
```

> **t=sz 同理**：~2150 行，分 8 批（每批 ~300 行），逻辑完全一致。

> **注意**：`eval` 中 `\d` 需双反斜杠转义为 `\\d`。

#### 步骤 3：输出结果

对于单只股票查询，输出表格：
- CCASS内部代码、名称、外资持股量、占交易所上市证券总数%

---

### 功能 G2：A股通多日期/多季度对比

#### 操作流程

1. 按功能 G1 方式 A 分别查询两期（如 Q4 2025 → Q1 2026）的持股数据
2. 对比两期股数和占比变化

```python
# 在查询完两期数据后，用 Python 计算变化
date_a = '2025/12/31'  # Q4 2025 季度末
date_b = '2026/03/31'  # Q1 2026 季度末

# data_a = "91398|工商銀行|1,512,000,000|0.56%"
# data_b = "91398|工商銀行|1,513,077,034|0.56%"

parts_a = data_a.strip().split('|')
parts_b = data_b.strip().split('|')

shares_a = int(parts_a[2].replace(',', ''))
shares_b = int(parts_b[2].replace(',', ''))
pct_a = float(parts_a[3].replace('%', ''))
pct_b = float(parts_b[3].replace('%', ''))

change_shares = shares_b - shares_a
change_pct = round(pct_b - pct_a, 2)

print(f"北向资金持股变化（{date_a} → {date_b}）：")
print(f"  名称:    {parts_a[1]}")
print(f"  持股量:  {shares_a:,} → {shares_b:,}  ({change_shares:+,})")
print(f"  占比:    {pct_a}% → {pct_b}%  ({change_pct:+.2f}pp)")
```

#### 输出规范

输出简洁表格，包含：
- 日期、代码、名称、持股量、占比、较上期变动（股数）、占比变动（百分点）

---

### 功能 G3：全市场A股通持仓变化筛选

#### 适用场景

- 找出北向资金在某季度增持/减持最多的A股
- 筛选外资持股比例变化超过某个阈值的A股
- 全市场扫描北向资金流向

#### 操作流程

**步骤 1**：分别查询两期的全市场数据

按功能 G1 方式 B，分批提取 t=sh 和/或 t=sz 的两个日期的全量数据。

**步骤 2**：用 Python 进行交叉对比和筛选

`build_dict()` 和 `screen_changes()` 函数与功能 F3 中港股通的函数完全一致，可直接复用。

```python
# ---------- 使用示例 ----------

# t=sh 数据（沪股通）
data_sh_old = build_dict([sh_batch1_old, sh_batch2_old, ..., sh_batch7_old])
data_sh_new = build_dict([sh_batch1_new, sh_batch2_new, ..., sh_batch7_new])

# t=sz 数据（深股通）
data_sz_old = build_dict([sz_batch1_old, sz_batch2_old, ..., sz_batch8_old])
data_sz_new = build_dict([sz_batch1_new, sz_batch2_new, ..., sz_batch8_new])

# 示例1：沪股通减持超过 1000 万股的股票（TOP 10）
top_sh_reduce = screen_changes(data_sh_old, data_sh_new, min_shares_change=10000000, top_n=10)
top_sh_reduce = [c for c in top_sh_reduce if c['shares_change'] < 0]

# 示例2：深股通占比变化超过 1 个百分点的股票
top_sz_pct = screen_changes(data_sz_old, data_sz_new, min_pct_change=1.0, top_n=20)

# 示例3：合并沪深两市场，找出北向增持最多的 15 只A股
all_old = {**data_sh_old, **data_sz_old}
all_new = {**data_sh_new, **data_sz_new}
top_buy = screen_changes(all_old, all_new, top_n=15)
top_buy = [c for c in top_buy if c['shares_change'] > 0]

# 输出格式
print(f"{'代码':<8} {'名称':<22} {'上期股数':>14} {'本期股数':>14} {'股数变动':>14} {'上期占比':>8} {'本期占比':>8} {'占比变动':>8}")
print("-" * 110)
for c in top_buy:
    sign = '+' if c['shares_change'] > 0 else ''
    print(f"{c['code']:<8} {c['name']:<22} {c['old_shares']:>14,} {c['new_shares']:>14,} "
          f"{c['direction']} {sign}{c['shares_change']:>11,} "
          f"{c['old_pct']:>7.2f}% {c['new_pct']:>7.2f}% {sign}{c['pct_change']:>+7.2f}pp")
```

#### 输出规范

筛选结果输出表格包含：
- 排名（按变动绝对值）、代码、名称、上期股数、本期股数、股数变动、上期占比、本期占比、占比变动、方向箭头

#### 性能提示

- `t=sh` 全市场约 1907 行，分 7 批提取（每批 ~300 行）
- `t=sz` 全市场约 2150 行，分 8 批提取（每批 ~300 行）
- 两期合计 ~30 次 eval 调用（沪深各 15 批）
- 每次切换日期需触发 `__doPostBack` 并等待 `networkidle`
- 整体耗时约 3-5 分钟（视网络速度）
- 建议按需选择单市场（sh 或 sz），减少等待时间

---



### 一、好仓（Long Position）变动代码

| 代码 | 含义 |
|------|------|
| **100系 — 首次取得须具报权益** | |
| `1001(L)` | 买入股份（首次取得） |
| `1002(L)` | 获给予股份（首次取得） |
| `1003(L)` | 成为股本衍生工具持有人（首次取得，需选子类） |
| `10031(L)` | 有权购入相关股份 |
| `10032(L)` | 有责任购入相关股份 |
| `10033(L)` | 股价高于某水平时，有权向另一人收取款项 |
| `10034(L)` | 股价低于某水平时，有责任向另一人支付款项 |
| `10035(L)` | 以上10031~10034的组合 |
| `1004(L)` | 取得股份保证权益（首次取得） |
| `1005(L)` | 继承股份（首次取得） |
| `1006(L)` | 成为持股信托受益人（首次取得） |
| `1007(L)` | 以合资格借出人身份执行保证权利（首次取得） |
| `1009(L)` | 互换相同相关股份文书并订立协议（首次取得） |
| `1010(L)` | 先旧后新配售中以承配人身份获配（首次取得） |
| `1011(L)` | 先旧后新配售后获发行新股份（首次取得） |
| `1012(L)` | 成为一致行动集团成员或成员增持（首次取得） |
| `1013(L)` | 其他事件（须在补充资料说明，首次取得） |
| **110系 — 好仓百分比上升** | |
| `1101(L)` | 买入股份 |
| `1102(L)` | 获给予股份 |
| `1103(L)` | 成为股本衍生工具持有人（需选子类） |
| `11031(L)` | 有权购入相关股份 |
| `11032(L)` | 有责任购入相关股份 |
| `11033(L)` | 股价高于某水平时有权收取款项 |
| `11034(L)` | 股价低于某水平时有责任支付款项 |
| `11035(L)` | 以上11031~11034的组合 |
| `1104(L)` | 取得股份保证权益 |
| `1105(L)` | 继承股份 |
| `1106(L)` | 成为持股信托受益人 |
| `1107(L)` | 以合资格借出人身份执行保证权利 |
| `1109(L)` | 互换相同相关股份文书并订立协议 |
| `1110(L)` | 先旧后新配售中以承配人身份获配 |
| `1111(L)` | 先旧后新配售后获发行新股份 |
| `1112(L)` | 成为一致行动集团成员或成员增持 |
| `1113(L)` | 其他事件（须在补充资料说明） |
| **120系 — 好仓百分比下降** | |
| `1201(L)` | 完成出售股份 |
| `1202(L)` | 将股份馈赠他人 |
| `1203(L)` | 交付衍生工具下须交付的股份或款项 |
| `1204(L)` | 衍生工具未行使便已到期或被注销（需选子类） |
| `12041(L)` | 有权购入的衍生工具到期/注销 |
| `12042(L)` | 有责任购入的衍生工具到期/注销 |
| `12043(L)` | 股价高时有权收款的衍生工具到期/注销 |
| `12044(L)` | 股价低时有责任付款的衍生工具到期/注销 |
| `12045(L)` | 以上12041~12044的组合到期/注销 |
| `1205(L)` | 不再持有股份保证权益 |
| `1206(L)` | 未接纳或已出售供股权利 |
| `1208(L)` | 互换相同相关股份文书并订立协议（持仓减少） |
| `1209(L)` | 先旧后新配售中向承配人配售股份 |
| `1210(L)` | 先旧后新配售中新股份已发行 |
| `1211(L)` | 退出一致行动集团或成员处置股份 |
| `1213(L)` | 其他事件（须在补充资料说明，持仓减少） |
| **130系 — 好仓性质改变** | |
| `1301(L)` | 股份已交付，且先前未就购入作出披露 |
| `1302(L)` | 已订立出售协议，但无须在4个交易日内交付 |
| `1303(L)` | 已行使衍生工具下购买股份的权利 |
| `1304(L)` | 衍生工具下的购买权利已针对申报人行使 |
| `1305(L)` | 已向非合资格借出人提供股份保证 |
| `1306(L)` | 向非合资格借出人提供的保证已解除 |
| `1307(L)` | 执行保证权益步骤（申报人非合资格借出人） |
| `1308(L)` | 已针对申报人执行保证权益步骤 |
| `1309(L)` | 遗嘱受益人，遗嘱执行人已将股份转移 |
| `1310(L)` | 信托受益人，受托人已将股份转移 |
| `1311(L)` | 已向同意借入股份的人交付股份 |
| `1312(L)` | 借出的股份已交还 |
| **`1313(L)`** | **已根据证券借贷协议借出股份 ★常用** |
| **`1314(L)`** | **已收回证券借贷协议下的股份 ★常用** |
| `1315(L)` | 已就继续持有的股份作出信托声明 |
| `1316(L)` | 其他事件（须在补充资料说明，性质改变） |

### 二、淡仓（Short Position）变动代码

| 代码 | 含义 |
|------|------|
| **140系 — 首次持有1%以上淡仓或淡仓百分比上升** | |
| `1401(S)` | 成为股本衍生工具持有人（需选子类） |
| `14011(S)` | 有权要求另一人交出相关股份 |
| `14012(S)` | 有责任交付相关股份 |
| `14013(S)` | 股价低于某水平时有权收取款项 |
| `14014(S)` | 股价高于某水平时有责任支付款项 |
| `14015(S)` | 以上14011~14014的组合 |
| **`1402(S)`** | **已根据证券借贷协议借入股份 ★常用** |
| `1403(S)` | 其他事件（须在补充资料说明） |
| **150系 — 淡仓百分比下降** | |
| `1501(S)` | 衍生工具未行使便已到期或被注销（需选子类） |
| `15011(S)` | 有权要求交出股份的衍生工具到期/注销 |
| `15012(S)` | 有责任交付股份的衍生工具到期/注销 |
| `15013(S)` | 股价低时有权收款的衍生工具到期/注销 |
| `15014(S)` | 股价高时有责任付款的衍生工具到期/注销 |
| `15015(S)` | 以上15011~15014的组合到期/注销 |
| **`1502(S)`** | **已交还证券借贷协议下的借入股份 ★常用** |
| `1503(S)` | 其他事件（须在补充资料说明，淡仓减少） |

### 三、核准借出代理人（Approved Lending Agent）代码

| 代码 | 含义 |
|------|------|
| `1601(P)` | 核准借出代理人自行通知（好仓百分比变化） |
| `16011(P)` | 可供借出股份中好仓百分比被视为上升 |
| `16012(P)` | 可供借出股份中好仓百分比被视为下降 |
| `1602(P)` | 控制核准借出代理人的人作出通知 |
| `16021(P)` | 代理人可供借出股份中好仓百分比被视为上升 |
| `16022(P)` | 代理人可供借出股份中好仓百分比被视为下降 |

### 四、杂项代码

| 代码 | 含义 |
|------|------|
| `1701` | 法团上市，或某类股份上市 |
| `1702` | 为移除旧资料而存档（须在补充资料注明） |
| `1703` | 因披露界线改变而存档 |
| `1704` | 不再持有须具报权益而存档 |
| `1710` | 自愿披露（须在补充资料说明） |
| `1711` | 其他（须在补充资料说明） |

### 五、申报人地位代码

| 代码 | 含义 |
|------|------|
| `2101` | 实益拥有人 |
| `2102` | 投资经理 |
| `2103` | 与另一人共同持有权益 |
| `2104` | 代理人 |
| `2105` | 包销商 |
| `2106` | 持有股份保证权益的人 |
| `2201` | 所控制法团的权益 |
| `2301` | 受托人 |
| `2302` | 保管人（获豁免保管人权益除外） |
| `2303` | 存放人 |
| `2304` | 遗嘱执行人或遗产管理人 |
| `2305` | 信托受益人（酌情权益除外） |
| `2306` | 代名人（被动受托人除外） |
| `2307` | 可影响受托人酌情权的信托成立人 |
| `2401` | 一致行动人士（买入协议一方） |
| `2402` | 提供贷款或保证以买入股份的人 |
| `2501` | 其他（须在补充资料说明） |
| `2502` | 核准借出代理人 |

### 六、代码说明字典（Python 用）

```python
DI_CODE_DESC = {
    # 好仓首次取得（100系）
    '1001(L)': '买入股份（首次取得）',
    '1002(L)': '获给予股份（首次取得）',
    '1004(L)': '取得股份保证权益（首次取得）',
    '1005(L)': '继承股份（首次取得）',
    '1006(L)': '成为持股信托受益人（首次取得）',
    '1007(L)': '执行合资格借出人保证权利（首次取得）',
    '1010(L)': '先旧后新配售承配人获配（首次取得）',
    '1011(L)': '先旧后新配售后获发行新股（首次取得）',
    '1012(L)': '成为一致行动集团成员（首次取得）',
    '1013(L)': '其他事件（首次取得）',
    # 好仓上升（110系）
    '1101(L)': '买入股份',
    '1102(L)': '获给予股份',
    '1104(L)': '取得股份保证权益',
    '1105(L)': '继承股份',
    '1106(L)': '成为持股信托受益人',
    '1107(L)': '执行合资格借出人保证权利',
    '1110(L)': '先旧后新配售承配人获配',
    '1111(L)': '先旧后新配售后获发行新股',
    '1112(L)': '成为一致行动集团成员或成员增持',
    '1113(L)': '其他事件（持仓上升）',
    # 好仓下降（120系）
    '1201(L)': '完成出售股份',
    '1202(L)': '将股份馈赠他人',
    '1203(L)': '交付衍生工具下须交付的股份或款项',
    '1205(L)': '不再持有股份保证权益',
    '1206(L)': '未接纳或已出售供股权利',
    '1209(L)': '先旧后新配售中向承配人配售股份',
    '1210(L)': '先旧后新配售中新股份已发行',
    '1211(L)': '退出一致行动集团或成员处置股份',
    '1213(L)': '其他事件（持仓下降）',
    # 好仓性质改变（130系）
    '1301(L)': '股份已交付（先前未披露购入）',
    '1302(L)': '已订立出售协议（无须4日内交付）',
    '1303(L)': '已行使衍生工具购买权利',
    '1304(L)': '衍生工具购买权利已针对申报人行使',
    '1305(L)': '已向非合资格借出人提供股份保证',
    '1306(L)': '向非合资格借出人的股份保证已解除',
    '1311(L)': '已向借入方交付股份',
    '1312(L)': '借出的股份已交还',
    '1313(L)': '已根据证券借贷协议借出股份',
    '1314(L)': '已收回证券借贷协议下的股份',
    '1315(L)': '已就持有股份作出信托声明',
    '1316(L)': '其他事件（性质改变）',
    # 淡仓上升（140系）
    '1401(S)': '成为股本衍生工具持有人（淡仓增加）',
    '1402(S)': '已根据证券借贷协议借入股份',
    '1403(S)': '其他事件（淡仓增加）',
    # 淡仓下降（150系）
    '1501(S)': '衍生工具未行使便到期或注销（淡仓减少）',
    '1502(S)': '已交还证券借贷协议下的借入股份',
    '1503(S)': '其他事件（淡仓减少）',
    # 核准借出代理人（160系）
    '16011(P)': '核准借出代理人：可借出股份好仓百分比上升',
    '16012(P)': '核准借出代理人：可借出股份好仓百分比下降',
    '16021(P)': '控制方：代理人可借出股份好仓百分比上升',
    '16022(P)': '控制方：代理人可借出股份好仓百分比下降',
    # 杂项（170系）
    '1701': '法团或某类股份上市',
    '1702': '移除旧资料存档',
    '1703': '因披露界线改变存档',
    '1704': '不再持有须具报权益存档',
    '1710': '自愿披露',
    '1711': '其他',
}
```

---

## 功能 H：每日回购报告查询（全市场 → 单只股票明细）

> 2026-09 实战验证（小米集团 01810 全年回购统计）。数据源为**港交所披露易 Share Repurchases Reports**——回购的法定一手数据源，所有第三方（富途/东财/新闻）的回购数据都是它的转手版。

### 数据源与 URL 模式

每个交易日，交易所发布一份**全市场**回购汇总报告（所有公司的当日回购明细）：

```
https://www3.hkexnews.hk/reports/sharerepur/documents/SRRPT{yyyymmdd}.xls
例: https://www3.hkexnews.hk/reports/sharerepur/documents/SRRPT20260923.xls
```

- 真 OLE2 .xls 格式（xlrd 解析），约 44KB/份，仅工作日存在（假期 404）
- 列结构（表头行以 `Company` 开头，约第 5 行）:
  `Company | Stock code | Sec. type | Trading date | Number of shares | Repurchase price(最高) | Lowest price | Aggregate price paid | Method of repurchase`
- 老查询界面 `www3.hkexnews.hk/reports/sharerepur/sbn.asp` 是按年/月/日的日历表单，**无需模拟其 JS 提交**——直接拼 XLS 直链即可（该 URL 模式藏在页面 JS 的 `CheckReportExists` 函数里：`./documents/SRRPT{y}{m}{d}.xls` 与 `./documents/{y}{m}{d}.pdf` 双备份）

### 脚本用法

```bash
python scripts/buyback_report.py --code 01810 --from 2026-01-01 --to 2026-09-24 \
    --out buyback.xlsx [--json buyback.json] [--workers 8]
```

- 枚举区间内工作日 → 并发下载（默认 8 线程，404 自动跳过假期）→ xlrd 解析 → 过滤代码 → 输出 Excel（月度汇总 + 逐日明细）与可选 JSON
- 依赖 xlrd、openpyxl，脚本缺库自动安装（注意：xlrd 在 pypi 官方源可用，部分镜像缺货）
- `--code` 传 4 位或 5 位均可（内部自动补零）

### 口径与坑（重要）

1. **报告日 ≠ 交易日**：SRRPT{D}.xls 的 `Trading date` 通常为 D 或 D-1（跨年/跨月记录）。按月统计时以 `trading_date` 归组，否则年末会串月
2. **接口发现方法论**：披露易首页菜单是 JS 渲染，curl 抓 HTML 拿不到链接——用 Playwright 渲染后 `page.evaluate` 收集 `<a>` 的 href 是通用解法；进入老 ASP 页面后，**逆向页面 JS 函数**（如本例的 `CheckReportExists`）往往直接暴露文件 URL 模式，比模拟表单提交更稳
3. 每日报告覆盖全市场，单只股票查询是"下载全量 → 本地过滤"，无法按股票服务端过滤
4. 假期日返回 404（文件不存在）属正常，按工作日枚举 + 404 跳过即可，无需维护港交所假期表
5. 回购方式字段：`Exchange`（交易所）与 `Off-exchange`（场外）——统计时注意场外回购价格区间意义有限

### 快速参考：2026-09 实测样本（小米集团 01810）

1-9 月共 102 天回购、4.02 亿股、123.66 亿港元，区间 21.34-39.32；Q2 越跌越买（6 月低点 21.34 当月回购 7,593 万股）、Q3 缩量。


## 附录：DI 披露代码完整对照表

### 一、好仓（Long Position）变动代码

| 代码 | 含义 |
|------|------|
| **100系 — 首次取得须具报权益** | |
| `1001(L)` | 买入股份（首次取得） |
| `1002(L)` | 获给予股份（首次取得） |
| `1003(L)` | 成为股本衍生工具持有人（首次取得，需选子类） |
| `10031(L)` | 有权购入相关股份 |
| `10032(L)` | 有责任购入相关股份 |
| `10033(L)` | 股价高于某水平时，有权向另一人收取款项 |
| `10034(L)` | 股价低于某水平时，有责任向另一人支付款项 |
| `10035(L)` | 以上10031~10034的组合 |
| `1004(L)` | 取得股份保证权益（首次取得） |
| `1005(L)` | 继承股份（首次取得） |
| `1006(L)` | 成为持股信托受益人（首次取得） |
| `1007(L)` | 以合资格借出人身份执行保证权利（首次取得） |
| `1009(L)` | 互换相同相关股份文书并订立协议（首次取得） |
| `1010(L)` | 先旧后新配售中以承配人身份获配（首次取得） |
| `1011(L)` | 先旧后新配售后获发行新股份（首次取得） |
| `1012(L)` | 成为一致行动集团成员或成员增持（首次取得） |
| `1013(L)` | 其他事件（须在补充资料说明，首次取得） |
| **110系 — 好仓百分比上升** | |
| `1101(L)` | 买入股份 |
| `1102(L)` | 获给予股份 |
| `1103(L)` | 成为股本衍生工具持有人（需选子类） |
| `11031(L)` | 有权购入相关股份 |
| `11032(L)` | 有责任购入相关股份 |
| `11033(L)` | 股价高于某水平时有权收取款项 |
| `11034(L)` | 股价低于某水平时有责任支付款项 |
| `11035(L)` | 以上11031~11034的组合 |
| `1104(L)` | 取得股份保证权益 |
| `1105(L)` | 继承股份 |
| `1106(L)` | 成为持股信托受益人 |
| `1107(L)` | 以合资格借出人身份执行保证权利 |
| `1109(L)` | 互换相同相关股份文书并订立协议 |
| `1110(L)` | 先旧后新配售中以承配人身份获配 |
| `1111(L)` | 先旧后新配售后获发行新股份 |
| `1112(L)` | 成为一致行动集团成员或成员增持 |
| `1113(L)` | 其他事件（须在补充资料说明） |
| **120系 — 好仓百分比下降** | |
| `1201(L)` | 完成出售股份 |
| `1202(L)` | 将股份馈赠他人 |
| `1203(L)` | 交付衍生工具下须交付的股份或款项 |
| `1204(L)` | 衍生工具未行使便已到期或被注销（需选子类） |
| `12041(L)` | 有权购入的衍生工具到期/注销 |
| `12042(L)` | 有责任购入的衍生工具到期/注销 |
| `12043(L)` | 股价高时有权收款的衍生工具到期/注销 |
| `12044(L)` | 股价低时有责任付款的衍生工具到期/注销 |
| `12045(L)` | 以上12041~12044的组合到期/注销 |
| `1205(L)` | 不再持有股份保证权益 |
| `1206(L)` | 未接纳或已出售供股权利 |
| `1208(L)` | 互换相同相关股份文书并订立协议（持仓减少） |
| `1209(L)` | 先旧后新配售中向承配人配售股份 |
| `1210(L)` | 先旧后新配售中新股份已发行 |
| `1211(L)` | 退出一致行动集团或成员处置股份 |
| `1213(L)` | 其他事件（须在补充资料说明，持仓减少） |
| **130系 — 好仓性质改变** | |
| `1301(L)` | 股份已交付，且先前未就购入作出披露 |
| `1302(L)` | 已订立出售协议，但无须在4个交易日内交付 |
| `1303(L)` | 已行使衍生工具下购买股份的权利 |
| `1304(L)` | 衍生工具下的购买权利已针对申报人行使 |
| `1305(L)` | 已向非合资格借出人提供股份保证 |
| `1306(L)` | 向非合资格借出人提供的保证已解除 |
| `1307(L)` | 执行保证权益步骤（申报人非合资格借出人） |
| `1308(L)` | 已针对申报人执行保证权益步骤 |
| `1309(L)` | 遗嘱受益人，遗嘱执行人已将股份转移 |
| `1310(L)` | 信托受益人，受托人已将股份转移 |
| `1311(L)` | 已向同意借入股份的人交付股份 |
| `1312(L)` | 借出的股份已交还 |
| **`1313(L)`** | **已根据证券借贷协议借出股份 ★常用** |
| **`1314(L)`** | **已收回证券借贷协议下的股份 ★常用** |
| `1315(L)` | 已就继续持有的股份作出信托声明 |
| `1316(L)` | 其他事件（须在补充资料说明，性质改变） |

### 二、淡仓（Short Position）变动代码

| 代码 | 含义 |
|------|------|
| **140系 — 首次持有1%以上淡仓或淡仓百分比上升** | |
| `1401(S)` | 成为股本衍生工具持有人（需选子类） |
| `14011(S)` | 有权要求另一人交出相关股份 |
| `14012(S)` | 有责任交付相关股份 |
| `14013(S)` | 股价低于某水平时有权收取款项 |
| `14014(S)` | 股价高于某水平时有责任支付款项 |
| `14015(S)` | 以上14011~14014的组合 |
| **`1402(S)`** | **已根据证券借贷协议借入股份 ★常用** |
| `1403(S)` | 其他事件（须在补充资料说明） |
| **150系 — 淡仓百分比下降** | |
| `1501(S)` | 衍生工具未行使便已到期或被注销（需选子类） |
| `15011(S)` | 有权要求交出股份的衍生工具到期/注销 |
| `15012(S)` | 有责任交付股份的衍生工具到期/注销 |
| `15013(S)` | 股价低时有权收款的衍生工具到期/注销 |
| `15014(S)` | 股价高时有责任付款的衍生工具到期/注销 |
| `15015(S)` | 以上15011~15014的组合到期/注销 |
| **`1502(S)`** | **已交还证券借贷协议下的借入股份 ★常用** |
| `1503(S)` | 其他事件（须在补充资料说明，淡仓减少） |

### 三、核准借出代理人（Approved Lending Agent）代码

| 代码 | 含义 |
|------|------|
| `1601(P)` | 核准借出代理人自行通知（好仓百分比变化） |
| `16011(P)` | 可供借出股份中好仓百分比被视为上升 |
| `16012(P)` | 可供借出股份中好仓百分比被视为下降 |
| `1602(P)` | 控制核准借出代理人的人作出通知 |
| `16021(P)` | 代理人可供借出股份中好仓百分比被视为上升 |
| `16022(P)` | 代理人可供借出股份中好仓百分比被视为下降 |

### 四、杂项代码

| 代码 | 含义 |
|------|------|
| `1701` | 法团上市，或某类股份上市 |
| `1702` | 为移除旧资料而存档（须在补充资料注明） |
| `1703` | 因披露界线改变而存档 |
| `1704` | 不再持有须具报权益而存档 |
| `1710` | 自愿披露（须在补充资料说明） |
| `1711` | 其他（须在补充资料说明） |

### 五、申报人地位代码

| 代码 | 含义 |
|------|------|
| `2101` | 实益拥有人 |
| `2102` | 投资经理 |
| `2103` | 与另一人共同持有权益 |
| `2104` | 代理人 |
| `2105` | 包销商 |
| `2106` | 持有股份保证权益的人 |
| `2201` | 所控制法团的权益 |
| `2301` | 受托人 |
| `2302` | 保管人（获豁免保管人权益除外） |
| `2303` | 存放人 |
| `2304` | 遗嘱执行人或遗产管理人 |
| `2305` | 信托受益人（酌情权益除外） |
| `2306` | 代名人（被动受托人除外） |
| `2307` | 可影响受托人酌情权的信托成立人 |
| `2401` | 一致行动人士（买入协议一方） |
| `2402` | 提供贷款或保证以买入股份的人 |
| `2501` | 其他（须在补充资料说明） |
| `2502` | 核准借出代理人 |

### 六、代码说明字典（Python 用）

```python
DI_CODE_DESC = {
    # 好仓首次取得（100系）
    '1001(L)': '买入股份（首次取得）',
    '1002(L)': '获给予股份（首次取得）',
    '1004(L)': '取得股份保证权益（首次取得）',
    '1005(L)': '继承股份（首次取得）',
    '1006(L)': '成为持股信托受益人（首次取得）',
    '1007(L)': '执行合资格借出人保证权利（首次取得）',
    '1010(L)': '先旧后新配售承配人获配（首次取得）',
    '1011(L)': '先旧后新配售后获发行新股（首次取得）',
    '1012(L)': '成为一致行动集团成员（首次取得）',
    '1013(L)': '其他事件（首次取得）',
    # 好仓上升（110系）
    '1101(L)': '买入股份',
    '1102(L)': '获给予股份',
    '1104(L)': '取得股份保证权益',
    '1105(L)': '继承股份',
    '1106(L)': '成为持股信托受益人',
    '1107(L)': '执行合资格借出人保证权利',
    '1110(L)': '先旧后新配售承配人获配',
    '1111(L)': '先旧后新配售后获发行新股',
    '1112(L)': '成为一致行动集团成员或成员增持',
    '1113(L)': '其他事件（持仓上升）',
    # 好仓下降（120系）
    '1201(L)': '完成出售股份',
    '1202(L)': '将股份馈赠他人',
    '1203(L)': '交付衍生工具下须交付的股份或款项',
    '1205(L)': '不再持有股份保证权益',
    '1206(L)': '未接纳或已出售供股权利',
    '1209(L)': '先旧后新配售中向承配人配售股份',
    '1210(L)': '先旧后新配售中新股份已发行',
    '1211(L)': '退出一致行动集团或成员处置股份',
    '1213(L)': '其他事件（持仓下降）',
    # 好仓性质改变（130系）
    '1301(L)': '股份已交付（先前未披露购入）',
    '1302(L)': '已订立出售协议（无须4日内交付）',
    '1303(L)': '已行使衍生工具购买权利',
    '1304(L)': '衍生工具购买权利已针对申报人行使',
    '1305(L)': '已向非合资格借出人提供股份保证',
    '1306(L)': '向非合资格借出人的股份保证已解除',
    '1311(L)': '已向借入方交付股份',
    '1312(L)': '借出的股份已交还',
    '1313(L)': '已根据证券借贷协议借出股份',
    '1314(L)': '已收回证券借贷协议下的股份',
    '1315(L)': '已就持有股份作出信托声明',
    '1316(L)': '其他事件（性质改变）',
    # 淡仓上升（140系）
    '1401(S)': '成为股本衍生工具持有人（淡仓增加）',
    '1402(S)': '已根据证券借贷协议借入股份',
    '1403(S)': '其他事件（淡仓增加）',
    # 淡仓下降（150系）
    '1501(S)': '衍生工具未行使便到期或注销（淡仓减少）',
    '1502(S)': '已交还证券借贷协议下的借入股份',
    '1503(S)': '其他事件（淡仓减少）',
    # 核准借出代理人（160系）
    '16011(P)': '核准借出代理人：可借出股份好仓百分比上升',
    '16012(P)': '核准借出代理人：可借出股份好仓百分比下降',
    '16021(P)': '控制方：代理人可借出股份好仓百分比上升',
    '16022(P)': '控制方：代理人可借出股份好仓百分比下降',
    # 杂项（170系）
    '1701': '法团或某类股份上市',
    '1702': '移除旧资料存档',
    '1703': '因披露界线改变存档',
    '1704': '不再持有须具报权益存档',
    '1710': '自愿披露',
    '1711': '其他',
}
```

---

## 完整工作流示例

### 示例1：统计贝莱德对小米（01810）所有借出/收回记录

```
用户请求：查询贝莱德对小米截止到2026年5月25日的所有借出和收回情况

执行步骤：
1. 确定分段：2020-01-01 到 2026-05-25（超过1年，需分段）
2. 分6段查询 DI 系统
3. 每段选择"所有披露權益通知"，提取全部记录
4. 合并去重，筛选代码 1313(L) 和 1314(L)
5. 调用 analyze_lending(df, 'BlackRock')
6. 以表格形式呈现明细，按日期倒序排列
```

### 示例2：统计某机构的全类型权益变动汇总

```
用户请求：统计贝莱德在2025年对小米的所有权益变动类型分布

执行步骤：
1. 查询 DI 系统 2025-01-01 至 2025-12-31（单段，不超过1年）
2. 合并提取全部记录
3. 调用 analyze_by_codes(df, institution_name='BlackRock')
4. 按披露代码分组汇总，附加中文说明
5. 输出分类统计表
```

### 示例3：比对小米在CCASS不同日期的持仓变化

```
用户请求：查询小米01810在20250930和20260520的持仓，列出变化Top10

执行步骤：
1. 按功能A流程，查询 2025/09/30 数据 → 生成 CSV
2. 按功能A流程，查询 2026/05/20 数据 → 生成 CSV
3. 运行对比脚本：python scripts/ccass_compare.py 01810_CCASS_20250930.csv 01810_CCASS_20260520.csv --top 10
4. 输出持股量变化 Top 10 和占比变化 Top 10
5. 以 <analysis> + <summary> 格式呈现分析结论
```

### 示例4：查询最新港股全市场淡仓 TOP5 及变化

```
用户请求：查询最新港股未平仓空仓市值前五，和上一期对比变化

执行步骤：
1. 访问 SFC 列表页确认最新日期 → 本期 2026/05/15，上期 2026/05/08
2. curl 下载两期 CSV（无需浏览器）
3. 运行功能 E 的 compare_sfc() 函数
4. 输出当前淡仓市值 TOP 5 对比表（含变动金额、变动%）
5. 附核心发现：空头加仓/减仓方向
```

### 示例5：追踪某只股票近期淡仓趋势

```
用户请求：查询腾讯（0700）最近4周淡仓变化趋势

执行步骤：
1. 确定近4周发布日期（每周五）：2026/04/24, 05/01, 05/08, 05/15
2. 批量下载4期 CSV
3. 用 multi_period_trend() 提取腾讯在各期的淡仓数据
4. 输出趋势表 + 方向箭头
5. 分析淡仓变化是否与股价走势相关
```

### 示例6：港股通查询 — 单股票多日期对比

```
用户请求：查询小米集团（01810）2026/05/01 到 2026/07/01 港股通持股变化

执行步骤：
1. 打开 mutualmarket_c.aspx?t=hk
2. eval 设置日期 2026/05/01，__doPostBack 搜索，eval 提取 1810 行
3. eval 设置日期 2026/07/01，__doPostBack 搜索，eval 提取 1810 行
4. 计算两期股数、占比变化
5. 输出：日期、持股量、占比、变动量、变动百分点
```

### 示例7：港股通全市场筛选 — 找出减持最多的股票

```
用户请求：找出港股通 5 月到 7 月减持超过 1 亿股的股票

执行步骤：
1. 查询 2026/05/01 全市场数据（分 5 批提取）
2. 查询 2026/07/01 全市场数据（分 5 批提取）
3. 用 screen_changes() 交叉对比，min_shares_change=100000000
4. 筛选 shares_change < 0（减持方向）
5. 按减持量降序输出 TOP N 表格
```

### 示例8：A股通查询 — 单股票季度对比

```
用户请求：查询贵州茅台 Q4 2025 到 Q1 2026 北向资金持股变化

执行步骤：
1. 打开 mutualmarket_c.aspx?t=sh（沪股通）
2. eval 设置日期 2025/12/31，__doPostBack 搜索，eval 按名称搜索"貴州茅台"
3. eval 设置日期 2026/03/31，__doPostBack 搜索，eval 按名称搜索"貴州茅台"
4. 计算两期股数、占比变化
5. 输出：日期、代码、名称、持股量、占比、变动量、变动百分点
```

### 示例9：A股通全市场筛选 — 北向资金大幅增持

```
用户请求：找出 Q1 2026 北向资金通过沪股通增持超过 5000 万股的A股

执行步骤：
1. 查询 2025/12/31 t=sh 全市场数据（分 7 批提取）
2. 查询 2026/03/31 t=sh 全市场数据（分 7 批提取）
3. 用 screen_changes() 交叉对比，min_shares_change=50000000
4. 筛选 shares_change > 0（增持方向）
5. 按增持量降序输出 TOP N 表格
```

### 示例10：A股通沪深合并 — 全市场北向资金流向

```
用户请求：查询 Q1 2026 北向资金在沪深两市增持最多的 20 只A股

执行步骤：
1. 分别查询 t=sh 和 t=sz 的 2025/12/31 全市场数据（共 15 批）
2. 分别查询 t=sh 和 t=sz 的 2026/03/31 全市场数据（共 15 批）
3. 合并沪深两市场数据，用 screen_changes() 交叉对比
4. 筛选 shares_change > 0，取前 20
5. 按增持量降序输出，标注每只股票属于沪市还是深市
```

---

## 注意事项

### 通用
1. **agent-browser 元素 ref 每次页面加载后会变化**，每次操作前必须先执行 `snapshot -i` 获取最新 ref
2. **Python 路径（Windows）**：Windows 上执行 Python 脚本需用完整路径，如 `C:/Python314/python.exe`，`python3` 命令不可用

### CCASS 相关
3. **CCASS 表单操作**：ASP.NET WebForms 页面不能用 `agent-browser fill`，必须用 `eval` 直接 JS 操作 DOM 值，用 `__doPostBack('btnSearch','')` 触发搜索
4. **CCASS 数据提取**：结果表 400+ 行，分 4 批（每批 ~100 行）用 `eval` 管道分隔提取；`eval` 中不能用 `return`，直接返回表达式
5. **CCASS 输出**：只生成 CSV，不生成 HTML 报告
6. **CCASS 查询范围**：过去 12 个月内任意工作日（免费在线），超过 12 个月需书面申请
7. **沪深股通**：CCASS 系统不显示北向资金持股

### 港股通相关
8. **港股通页面操作**：同属 ASP.NET WebForms，`#txtShareholdingDate` 日期控件 + `__doPostBack('btnSearch','')` 触发搜索，与 CCASS 操作模式一致
9. **默认全市场展示**：无需输入股票代码，页面加载后展示所有港股通标的（约 900+ 只），可通过 eval 遍历行筛选目标股票
10. **数据格式**：每只股票 1 行 4 列（代码、名称、持股量、占比），远少于 CCASS 参与者行数
11. **全量提取分批**：全市场提取时分 5 批（每批约 200 行），eval 中正则 `\\d` 需双反斜杠转义
12. **方向参数**：URL 中 `t=hk` 为港股通（南向），另有 `t=sh`（沪股通）和 `t=sz`（深股通）可查询北向资金
13. **港股通 vs CCASS 数据关系**：CCASS 中的港股通参与者（B01901/B01902 等）持股合计应与港股通页面数据一致，但 CCASS 按券商分列、港股通页面汇总计算
14. **北向资金**：如需查询外资通过沪股通/深股通持有 A 股数据，使用 `?t=sh` 或 `?t=sz`（当前技能以港股通为主）

### A股通（北向资金）相关
15. **数据更新频率**：⚠️ 自 2024/08/19 起，北向资金由每日改为**每季度第五个交易日公布上季度末数据**。可用最新日期一般为最近季度末（如 2026/03/31）。Q3 数据受内地国庆长假影响公布大幅延后（约 10 月中旬）。判断最新可用日期：打开页面检查 `#txtShareholdingDate` 的默认 value 即可
16. **代码体系**：页面显示的「股份代號」是港交所中央结算系统内部代码，NOT A股实际交易代码。**查询单只股票时通过名称列匹配**，而非代码
17. **代码映射规律**：沪市 600xxx→9+后4位；沪市科创板 688xxx→30+序号；深市 000xxx→70+后3位；深市 002xxx→72+后3位；深市 300xxx（创业板）→77+后3位；ETF→31xxx
18. **百分比分母不同**：港股通分母是「已发行总股份」；A股通分母是「在交易所上市及交易的证券总数」，可能不包含公司行动后的最新变化，仅供参考
19. **数据量更大**：`t=sh` ~1907 行（分 7 批，每批 ~300 行），`t=sz` ~2150 行（分 8 批，每批 ~300 行）。建议按需只查单个市场，批量全查耗时约 3-5 分钟
20. **按名称搜索的局限性**：同名可能匹配到多个结果（如不同ETF名称相似），建议先做全量提取再用精确匹配
21. **沪深数据分离**：沪股通和深股通是两个独立的查询页面，数据不互通。需要沪深合并分析时，分别提取后合并

### DI 相关
22. **DI 系统分页**：NSAllFormList.aspx 的分页必须通过 URL `&pg=N` 参数跳转，click 页码链接无效
23. **DI 系统 Session 限制**：URL 中的 `sid` 参数绑定时间段，同一 session 内切换查询日期会返回空数据。跨段查询必须先 `agent-browser close`，等待 10 秒后重新 `open`
24. **数据去重**：分段查询时相邻段的边界日期可能有重复记录，合并时需 `drop_duplicates()`
25. **日期格式**：DI 系统 URL 中日期格式为 `DD/MM/YYYY`
26. **DI 系统默认语言**：URL 中 `lang=ZH&g_lang=zh-HK` 为中文界面
27. **DI「所有披露權益通知」导航**：优先用 eval 提取链接 href + `agent-browser open` 直接跳转，ASP.NET click 可能不触发
28. **代码后缀含义**：`(L)` = 好仓/多仓，`(S)` = 淡仓/空仓，`(P)` = 借贷池/核准借出代理人
29. **130系代码特殊性**：130系是"性质改变"，持仓总量未必变化

### SFC 淡仓相关
30. **数据更新频率**：SFC 淡仓数据**每周五**发布（通常），可通过列表页确认最新可用日期
31. **无需浏览器**：SFC CSV 可直接通过 curl 下载，不需要 agent-browser
32. **数据字段**：每行含 Date、Stock Code、Stock Name、Short Positions (Shares)、Short Positions (HK$) 共 5 列
33. **日期格式**：CSV 内日期为 `DD/MM/YYYY`，文件路径日期为 `YYYYMMDD`
34. **空值处理**：部分股票淡仓为 0（被纳入指定股份但无法被做空或无人做空），对比分析时需注意除零
35. **人民币柜台**：CSV 末尾有以 `8xxxx` 开头的股票代码，为人民币交易柜台，淡仓量通常极小
36. **数据量**：每期约 1200 条记录，其中约 750 条有非零淡仓
37. **代码格式**：SFC CSV 中的 Stock Code 为不补零格式（如 `700` 而非 `00700`），与 westock-data / 其他数据源对接时需补齐为 5 位（`.zfill(5)`）
38. ⚠️ **输出强制要求**：股票名称**必须显示中文名**（使用内置 `SFC_CN_NAMES` 映射表，未知代码回退英文名）；所有 SFC 对比结果表格**必须包含淡仓股份数列**（本期股份数、上期股份数、股份变动），不可仅有市值列

## 参考资源

- **CCASS 提取详细流程**：见 [references/ccass_extraction.md](references/ccass_extraction.md)
- **港股通/互联互通查询页（南向）**：https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=hk
- **A股通/互联互通查询页（北向·沪）**：https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=sh
- **A股通/互联互通查询页（北向·深）**：https://www3.hkexnews.hk/sdw/search/mutualmarket_c.aspx?t=sz
- **对比分析脚本**：`python scripts/ccass_compare.py <csv1> <csv2> --top N`
- **DI 披露代码完整对照表**：见下方附录

---

## 踩坑经验

（以下由 AI 在实际调用中自动积累，请不要手动删除）

### 港股通 mutualmarket_c.aspx

- **日期输入框 ID**：`#txtShareholdingDate`（id 选择器），而非 CCASS 页面的 `input[name="txtShareholdingDate"]`（name 选择器）。两个页面字段名相同但选择方式略有差异，直接用 `document.querySelector('#txtShareholdingDate')` 更可靠。
- **无需输入股票代码**：页面默认加载全市场所有港股通标的，省去了 CCASS 必须输入代码的步骤，查询单只股票直接遍历表格行即可。
- **数据量适中**：全市场 ~900 行，分 5 批（每批 ~200 行）即可完整提取，无需像 CCASS 那样分 4 批提取 400+ 参与者。
- **eval 中正则转义**：在 agent-browser eval 的字符串参数中，`\d` 需写为 `\\d`（双反斜杠），否则 JS 端接收到的会是字面 `\d` 而非正则字符类。

### A股通（北向资金）mutualmarket_c.aspx?t=sh / t=sz

- **页面标题**：`t=sh` 和 `t=sz` 共用页面标题「滬股通及深股通持股紀錄按日查詢」，通过 H2 区分：`t=sh` 为「滬股通」，`t=sz` 为「深股通」。
- **数据频率**：⚠️ 自 2024/08/19 起北向资金改为季度披露。当前最新可用日期为最近季度末（2026/03/31）。尝试设置其他日期（如 2026/06/30）可能返回空数据或默认日期数据。
- **操作完全复用**：`#txtShareholdingDate` + `__doPostBack('btnSearch','')` 与港股通完全一致。日期格式、eval 提取逻辑、管道分隔格式全部相同。唯一差异是数据量和百分比列名。
- **CCASS 内部代码**：页面显示的代码（如 91398、70538）不是 A 股实际交易代码。查询单只股票时**按名称匹配**，不要按代码搜索（实际代码无法直接查询到）。
- **名称搜索注意事项**：使用 `indexOf()` 做模糊匹配时，注意部分 ETF 和股票名称可能包含相同的公司名（如「芯片ETF」和「芯片股份」），精确匹配时可使用 `===` 全等比较。
- **数据量差异**：`t=sh` ~1907 行、`t=sz` ~2150 行，分别需要 7/8 批提取（每批 ~300 行）。比港股通（~900 行/5 批）多了不少，耗时也更长。
- **页面加载默认日期**：打开页面后默认显示最新可用季度末日期，无需手动设置（除非要查询特定历史季度）。检查 `#txtShareholdingDate` 的 value 即可确认当前日期。
- **ETF 排列**：`t=sz` 页面中 ETF 排在表格最前面（约前 50 行），股票数据在 ETF 之后。`t=sh` 同样 ETF 在前。如需分离 ETF 和个股，可在提取后按代码前缀过滤（`t=sh`: 30xxx 为 科创板/ETF 混合，需要名称判断；`t=sz`: 31xxx 为 ETF）。

