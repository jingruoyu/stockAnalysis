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

## LLM Prompts (Reference)

### News Impact Scoring (0 to 1)

```
You are a financial news analyst. Evaluate the potential impact of the following news on the stock market or specific stocks.

News Title: {title}
News Summary: {summary}

Give a score from 0 to 1, where 0 is irrelevant/no impact, and 1 is huge market-moving impact.
Only return the number, nothing else.
```

### News Sentiment Analysis (-1 to 1)

```
You are a senior stock analyst. Read the following news content and analyze its impact.

Content:
{content}

Tasks:
1. Identify the affected stock sectors or specific stocks.
2. Determine if the news is positive (bullish) or negative (bearish).
3. Assign a sentiment score from -1 (Extremely Negative) to 1 (Extremely Positive).

Output format explanation:
Return ONLY a JSON object with keys: "affected_targets" (list of strings), "sentiment_score" (float), "reasoning" (brief string).
```

### 3-Day Trend Prediction

```
You are a stock market expert.

Stock Symbol: {symbol}

Historical Price Data (Last few days):
{price_history}

Recent News Analysis:
{news_analysis}

Based on the technical data (prices) and fundamental data (news sentiment), predict the trend for the next 3 days.

Output format:
1. Analysis of current situation.
2. Prediction text summarizing the expected movement.
3. PREDICTED MOVEMENT RANGE: [e.g. +1.5% to +3.0% or -2% to 0%] (Must include this line)
4. End with a concise "Trend: [Bullish/Bearish/Neutral]" line.
```
