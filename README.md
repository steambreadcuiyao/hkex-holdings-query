# hkex-holdings-query — 港股持仓与淡仓查询技能

通过港交所及证监会官方系统自动化查询港股 CCASS 持股纪录、DI 权益披露数据、SFC 淡仓申报数据、每日回购明细。

## 功能总览

| 功能 | 说明 | 数据源 |
|------|------|--------|
| CCASS 单日期持股查询 | 查询任意港股在指定日期的全部托管机构持股量和占比 → 输出 CSV | 港交所 CCASS |
| CCASS 多日期对比 | 对比两个日期的持股变化 Top N | 港交所 CCASS |
| DI 权益披露查询 | 查询大股东/机构的权益变动记录（借出/收回/增持/减持/衍生工具等），支持分段查询完整历史 | 港交所 DI |
| SFC 淡仓数据查询 | 下载全市场须申报淡仓 CSV（1200+ 股票），支持单日期查询和 TOP N 排序 | 香港证监会 |
| SFC 淡仓多期对比 | 按淡仓市值/股数变动排名，找出加仓/减仓最猛的股票，支持 3 期以上趋势分析 | 香港证监会 |
| SFC 淡仓占比计算 | 结合总股本计算淡仓占总股本百分比，识别被深度做空标的 | SFC + westock-data |
| 回购明细查询 | 查询任意港股指定区间的逐日回购记录（股数/价格区间/金额/方式），输出 Excel（月度汇总+明细），依赖 `scripts/buyback_report.py` | 港交所披露易每日回购报告 |

## 安装

### 1. 安装技能文件

将整个 `hkex-holdings-query/` 文件夹复制到 `~/.workbuddy/skills/` 目录下：

```bash
# macOS/Linux
cp -r hkex-holdings-query ~/.workbuddy/skills/

# Windows
xcopy /E hkex-holdings-query %USERPROFILE%\.workbuddy\skills\hkex-holdings-query\
```

### 2. 安装依赖

**agent-browser CLI**（CCASS/DI 功能必需，SFC 功能不需要）：
```bash
npm install -g @anthropic-ai/agent-browser
```

**agent-browser 技能**（CCASS/DI 功能必需，SFC 功能不需要）：
在 WorkBuddy 对话中输入：「帮我安装 agent-browser 技能」

**westock-data 技能**（SFC 淡仓占比计算推荐安装，用于获取总股本数据）：
在 WorkBuddy 对话中输入：「帮我安装 westock-data 技能」

**Python 3**（对比脚本需要）：
已安装即可，无需额外库。

### 3. 验证安装

在 WorkBuddy 中输入测试指令：
- 「查一下 01810 小米的 CCASS 持仓」— 测试 CCASS
- 「查询港股最新淡仓 TOP 5」— 测试 SFC

## 依赖关系

```
CCASS 单日期查询 ──→ agent-browser CLI + agent-browser 技能
CCASS 多日期对比 ──→ 同上 + Python 3 + scripts/ccass_compare.py
DI 权益披露     ──→ agent-browser CLI + agent-browser 技能
SFC 淡仓查询    ──→ 仅需 curl（无需浏览器，无需 Python）
SFC 淡仓对比    ──→ curl + Python 3
SFC 淡仓占比    ──→ curl + Python 3 + westock-data 技能
```

> **注意**：SFC 淡仓功能（D/E）仅需 `curl` 下载 CSV，**不需要 agent-browser**。即使未安装 agent-browser 也能正常使用。

## 前置条件

- 已安装 WorkBuddy
- CCASS/DI 功能需要 agent-browser 技能可用
- 网络可访问港交所网站（hkexnews.hk、di.hkex.com.hk）和证监会网站（sfc.hk）

## 目录结构

```
hkex-holdings-query/
├── SKILL.md                      # 技能主体（WorkBuddy 自动加载）
├── README.md                     # 本文件
├── scripts/
│   └── ccass_compare.py         # CCASS 多日期对比脚本
└── references/
    └── ccass_extraction.md      # CCASS 提取流程参考
```

## 使用示例

```
用户：查一下 01810 小米集团在 2026/05/20 的 CCASS 持仓
用户：对比 01810 在 2025/10/28 和 2026/05/20 的持股变化
用户：查一下贝莱德对 01810 的借出归还记录
用户：查询港股最新淡仓市值 TOP 20
用户：对比 05-08 和 05-15 两期淡仓变化最大的 30 只股票
用户：查一下万科企业目前的淡仓情况
用户：查询港股淡仓占比最高的 30 只股票
```

## 注意事项

- CCASS 查询免费，但仅限过去 12 个月内的工作日
- DI 系统单次查询不超过 365 天
- DI 系统跨段查询需要分段执行（每段需重启浏览器，等待 10 秒）
- SFC 淡仓数据每周五发布，通过 curl 直接下载 CSV（无需浏览器）
- SFC CSV 中股票代码不补零（如 `700`），与其他数据源对接需 `zfill(5)`
- 所有 SFC 对比输出强制包含中文股票名称和淡仓股份数列
- 生成文件默认保存在当前工作目录

---

有问题？在 WorkBuddy 中直接问即可。
