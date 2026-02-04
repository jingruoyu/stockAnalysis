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
