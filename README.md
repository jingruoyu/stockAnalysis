# Stock Analysis Agent

## 简介

该项目提供股票数据抓取与新闻聚合能力，供外部 LLM 进行后续分析。支持 MCP 工具化接入和 OpenCode Skill 发现。

## 数据源

- A 股：AkShare
- 美股/港股：yfinance

## 目录结构

- MCP 服务入口：mcp_server.py
- 业务代码：src/
- 配置：config.py
- Skill 描述：.opencode/skills/StockAnalysis/SKILL.md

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

- MCP 启动：
	```powershell
	python mcp_server.py
	```
- 直接生成数据包（CSV）：
	```powershell
	python main.py --date 2026-02-04 --fulltext
	```