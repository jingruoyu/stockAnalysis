---
name: stock-analysis
description: Assist users in analyzing stock and news data, and store the final data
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
- Persist analysis results to SQLite via MCP tool calls

## When to use me

- You need structured stock context (prices + news) for an external LLM to analyze
- You want a ready-made workflow description to drive orchestration
- You prefer data-only MCP tools without requiring LLM keys inside the tool

## Automated Analysis Workflow

## Purpose

- Fetch stock price and news context for LLM analysis.
- Support default stock lists from config.py when no symbol is provided.
- Persist analysis results to SQLite via MCP tool calls.

## Required behavior

- Always create a `run_id` via `create_run_id` and persist results with `save_analysis_result_to_sqlite`.
- Only pass news with `impact_score >= 0.5` to downstream steps.
- Prediction output must include 5-day daily movement ranges (D+1 to D+5).

## MCP tools

- `fetch_analysis_bundle()` for data collection
- `create_run_id` for batch run id
- `save_analysis_result_to_sqlite` for persistence (default db_path: `data/stock_analysis.db`)

## LLM prompts (reference)

News impact scoring (0-1):

```
You are a financial news analyst.
Evaluate the overall market impact of this news item.

News Title: {title}
News Summary: {summary}

Score the impact from 0 to 1:
0 = no meaningful market impact
1 = huge market-moving impact

Only return the number, nothing else.
```

News sentiment (per stock, -1 to 1):

```
You are a senior stock analyst.
Analyze this news sentiment for the SPECIFIC stock below.

Target Stock: {symbol}
Content:
{content}

Return ONLY a JSON object with keys:
- "sentiment_score" (-1 to 1)
- "reasoning" (brief)
- "affected_targets" (list of strings)

Do not include any other text.
```

5-day daily range prediction:

```
You are a stock market expert.

Stock Symbol: {symbol}

Historical Price Data (Last few days):
{price_history}

Recent News Analysis:
{news_analysis}

Based on the technical data (prices) and fundamental data (news sentiment), predict the daily movement range for the next 5 days.

Output format:
1. Analysis of current situation.
2. Prediction text summarizing the expected movement.
3. DAILY RANGE (next 5 days):
   - D+1: [e.g. +0.5% to +1.2%]
   - D+2: [e.g. -0.3% to +0.6%]
   - D+3: [e.g. -1.0% to +0.2%]
   - D+4: [e.g. +0.2% to +1.0%]
   - D+5: [e.g. -0.5% to +0.8%]
4. End with a concise "Trend: [Bullish/Bearish/Neutral]" line.
```
         "model_name": "your-llm"
