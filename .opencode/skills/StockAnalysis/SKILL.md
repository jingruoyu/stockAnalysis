---
name: stock-analysis
description: Data-only stock context fetcher for MCP agents (prices + news)
license: MIT
compatibility: opencode
metadata:
  audience: agents
  workflow: mcp
---

## What I do

- Provide step-by-step workflow docs for orchestrating stock analysis
- Fetch recent price history (AkShare for A-share; yfinance for US/HK)
- Fetch recent news (optionally scrape full text paragraphs)
- Bundle price + news payloads for downstream LLM reasoning (LLM runs outside)
- If no symbol is provided, use the default stock lists defined in config.py

## When to use me

- You need structured stock context (prices + news) for an external LLM to analyze
- You want a ready-made workflow description to drive orchestration
- You prefer data-only MCP tools without requiring LLM keys inside the tool

## Automated Analysis Workflow

This skill is designed for fully automated stock analysis:

1. **Default Stock Lists**: Uses predefined stock lists from config.py:
   - A-shares: Chinese domestic stocks (AkShare)
   - US/HK: International tech stocks like Xiaomi, MSFT, Kuaishou, JD, Tencent, Alibaba, etc.

2. **Data Fetching**: Automatically fetches:
   - 30-day price history (customizable)
   - Recent 3-day news coverage (customizable)
   - Market data for all configured stocks

3. **Direct Analysis**: When invoked with no symbol parameter, automatically analyzes all default stocks without requiring user input

4. **No User Prompts**: The workflow is designed to run autonomously - just call the analysis function and receive comprehensive market data

**Usage**: Simply call `fetch_analysis_bundle()` without parameters for automatic multi-stock analysis, or specify parameters for targeted analysis.
