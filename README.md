# Stock Analysis Agent

## 简介

该项目提供股票数据抓取与新闻聚合能力，供外部 LLM 进行后续分析。支持 MCP 工具化接入和 OpenCode Skill 发现。

**🚀 新特性**: 完全自动化分析，无需用户交互，一键获取所有股票的股价和新闻数据！

## 数据源

- A 股：AkShare
- 美股/港股：yfinance
- Market News / Company News（可选）：Finnhub（需要本地 API Key）

## Finnhub API Key（仅本地配置）

- 在项目根目录创建 `secrets.json`（该文件已在 .gitignore 中忽略，不会提交）
- 参考模板：`secrets.example.json`

示例：
```json
{
	"finnhub_api_key": "YOUR_FINNHUB_API_KEY_HERE"
}
```

也可以用环境变量覆盖：`FINNHUB_API_KEY`。

## 新闻影响力打分（由调用 MCP 的 LLM 完成）

本项目的 MCP tools 只负责抓取与落库，不在代码中创建/调用任何 LLM。

- 影响力字段：`impact_score` / `impact_reasoning` / `model_name`
- 由调用这些 MCP tools 的外部 LLM 生成，再通过保存类工具写入 SQLite（如 `save_analysis_result_to_sqlite` / `save_sector_prediction` / `fetch_and_save_market_news`）。

## 目录结构

- MCP 服务入口：mcp_server.py
- 业务代码：src/
- 配置：config.py
- Skill 描述：.opencode/skills/StockAnalysis/SKILL.md
- Dashboard 前端：dashboard/client/
- Dashboard 后端：dashboard/server/

## MCP 配置

在 opencode.json 中启用 MCP：

```json
{
	"$schema": "https://opencode.ai/config.json",
	"mcp": {
		"stock-analysis": {
			"enabled": true,
			"command": ["python", "-u", "./mcp_server.py"],
			"type": "local"
		}
	},
	"permission": {
		"mcp": {
			"stock-analysis": "allow"
		}
	}
}
```

启动前设置环境变量：

- Windows PowerShell：
	```powershell
	setx OPENCODE_PROJECT_ROOT "D:\path\to\repo"
	```

## Skill 配置

Skill 文件路径：

- .opencode/skills/StockAnalysis/SKILL.md

确保 SKILL.md 的 frontmatter 合规（name/description/compatibility 等）。在 opencode.json 中允许 skill：

```json
{
	"permission": {
		"skill": {
			"stock-analysis": "allow"
		}
	}
}
```

## 运行说明

### 1. MCP 服务启动
```powershell
python mcp_server.py
```

### 2. 自动化分析（推荐）
```powershell
# 完整自动化分析（无需用户交互）
python auto_analysis.py

# 快速分析所有股票
python quick_analysis.py

# 分析特定股票
python quick_analysis.py --symbol AAPL

# 带市场概览的快速分析
python quick_analysis.py --overview

# 自定义时间范围
python quick_analysis.py --days 60 --news-days 5
```

### 3. 传统数据包生成
```powershell
python main.py --date 2026-02-04 --fulltext
```

## 自动化分析特性

### 🚀 无需用户交互
- 自动分析配置文件中的所有股票
- 无需每次询问市场选择
- 直接获取股价和新闻数据

### 📊 默认股票列表
- **A股**: 使用 AkShare 数据源
- **美股/港股**: 包括小米(1810.HK)、微软(MSFT)、快手(1024.HK)、京东(JD)、腾讯(0700.HK)、阿里巴巴(BABA)、美团(3690.HK)、拼多多(PDD)、谷歌(GOOGL)、亚马逊(AMZN)、苹果(AAPL)、英伟达(NVDA)、特斯拉(TSLA)

### 🎯 快速启动方式

#### 方式1: 一键批处理（Windows推荐）
```bash
# 双击运行，选择分析类型
run_analysis.bat
```

#### 方式2: 命令行快速分析
```bash
# 分析所有股票 + 市场概览
python quick_analysis.py --overview

# 分析特定股票
python quick_analysis.py --symbol 1810.HK --days 60

# 分析多只股票
python quick_analysis.py --symbol 1810.HK --symbol MSFT --symbol AAPL

# 完整自动化分析
python auto_analysis.py
```

#### 方式3: 传统数据包生成
```bash
python main.py --date 2026-02-04 --fulltext
```

### 📈 输出文件说明
- **auto_analysis.py**: 生成详细的 JSON 和 CSV 报告，包含完整分析
- **quick_analysis.py**: 生成精简的 JSON 文件，适合快速查看
- **run_analysis.bat**: Windows批处理脚本，提供交互式菜单
- 所有文件包含股价历史、新闻数据、市场分析

### 🔧 新特性
- **零配置启动**: 无需任何参数即可分析所有股票
- **多股票支持**: 同时分析多只指定股票
- **市场概览**: 自动生成市场活跃度排名
- **批处理支持**: Windows用户友好界面
- **编码优化**: 解决Windows控制台Unicode显示问题

## 新增 MCP 工具（扩展市场范围）

以下工具用于突破固定 `config.json` 股票/板块列表，自动发现更多机会：

- `discover_symbols_for_scan`
	- 功能：从 A 股、美股、港股实时行情中发现活跃标的（按成交活跃度和波动综合排序）
	- 关键参数：`max_symbols_per_market`（建议 30-120）

- `fetch_market_wide_bundle`
	- 功能：一键获取大范围分析包（动态股票池 + 历史价格 + 个股新闻 + 板块机会 + 市场新闻）
	- 关键参数：
		- `max_symbols_per_market`：每个市场抓取数量上限
		- `days`：价格历史天数
		- `news_days_lookback`：新闻回溯天数
		- `sector_top_n`：板块扫描深度
		- `include_sector_scan` / `include_market_news`：弱网环境可临时关闭，先拿到股票主数据

- `scan_sector_opportunities`
	- 功能：自动筛选潜在看涨和高波动板块（行业/概念）
	- 输出：`bullish`、`volatile` 两类候选列表和评分

- `fetch_market_news_broad`
	- 功能：跨类别抓取宏观/市场新闻（`general`/`forex`/`crypto`/`merger`）
	- 说明：依赖 Finnhub API Key（`secrets.json` 或环境变量）