# Stock Analysis Agent

## 简介

该项目提供股票数据抓取与新闻聚合能力，供外部 LLM 进行后续分析。支持 MCP 工具化接入和 OpenCode Skill 发现。

**🚀 新特性**: 完全自动化分析，无需用户交互，一键获取所有股票的股价和新闻数据！

## 数据源

- A 股：AkShare
- 美股/港股：yfinance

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