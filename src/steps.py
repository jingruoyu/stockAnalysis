# Agent skill description for the multi-step stock analysis workflow.

SKILL_STEPS = [
    {
        "step": 1,
        "name": "fetch_news",
        "description": "Collect recent news for the target symbol (supports A-share via AkShare, US/HK via yfinance)."
    },
    {
        "step": 2,
        "name": "score_news",
        "description": "Score news impact 0-10 using LLM (to be done by caller). Filter by threshold before deep read."
    },
    {
        "step": 3,
        "name": "read_news_fulltext",
        "description": "For high-impact news, pull full content (simple HTML paragraph scrape) for further LLM sentiment analysis."
    },
    {
        "step": 4,
        "name": "price_history",
        "description": "Fetch recent price history (AkShare for A-share, yfinance for US/HK) for technical context."
    },
    {
        "step": 5,
        "name": "llm_sentiment_and_trend",
        "description": "Caller uses LLM to combine news sentiment + price data to predict 3-day trend and movement range."
    },
    {
        "step": 6,
        "name": "optional_backtest",
        "description": "Fetch future prices relative to a historical date for backtesting accuracy (performed by caller/host)."
    },
]
