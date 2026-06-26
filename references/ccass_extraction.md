# CCASS 持股数据提取与对比 — 已验证工作流

## 关键教训

| 问题 | 解决方案 |
|------|---------|
| `agent-browser fill` 对 ASP.NET 日期控件无效 | 使用 `agent-browser eval` 直接 JS 赋值 |
| `agent-browser click` 搜索按钮可能不触发 postback | 使用 `eval` 调用 `__doPostBack('btnSearch','')` |
| 单次 `eval` 返回数据超限（大表 400+ 行） | 分 4 批提取（每批 ~100 行），管道分隔 |
| `eval` 中不能使用 `return` 语句 | 直接用表达式或 `JSON.stringify()` |
| 不需要生成 HTML 报告 | 只输出 CSV 文件 |

## 完整提取流程

### 1. 打开页面并填充表单

```bash
agent-browser open "https://www3.hkexnews.hk/sdw/search/searchsdw_c.aspx"
agent-browser wait --load networkidle
```

```bash
agent-browser eval "document.querySelector('input[name=\"txtShareholdingDate\"]').value = '2025/09/30'; document.querySelector('input[name=\"txtStockCode\"]').value = '01810'; __doPostBack('btnSearch','')"
agent-browser wait --load networkidle
```

### 2. 分 4 批提取数据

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

### 3. 生成 CSV

```python
import csv

batches = [batch1_output, batch2_output, batch3_output, batch4_output]

participants = []
for batch in batches:
    for line in batch.strip().split('\n'):
        parts = line.strip().split('|')
        if len(parts) >= 4:
            participants.append([parts[0], parts[1], parts[2], parts[3]])

with open('STOCK_CODE_CCASS_YYYYMMDD.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['排名', '参与者编号', '参与者名称', '持股量', '占已发行股份%'])
    for i, p in enumerate(participants, 1):
        w.writerow([i, p[0], p[1], p[2], p[3]])
```

### 4. 关闭浏览器

```bash
agent-browser close
```

## 数据格式

CSV 列：
- 排名：整数序号
- 参与者编号：如 C00019
- 参与者名称：如 香港上海匯豐銀行有限公司
- 持股量：带逗号的数字字符串
- 占已发行股份%：百分比字符串（含%号）
