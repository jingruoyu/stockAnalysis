from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain
from src.config import OPENAI_API_KEY, OPENAI_BASE_URL, MODEL_NAME

# NOTE: This module is retained for reference, but MCP/server paths no longer instantiate LLMs.
# Callers should build LLMs explicitly and inject them; we avoid default construction when unavailable.

DEFAULT_MODEL = MODEL_NAME or "gemini-2.0-pro-exp-02-05"

def build_llm(api_key=None, model=None, base_url=None, force_external_key=False):
    key = api_key if force_external_key else (api_key or OPENAI_API_KEY)
    mdl = model or DEFAULT_MODEL
    if not key:
        raise ValueError("API key is required for Gemini. Provide via caller context.")
    return ChatGoogleGenerativeAI(api_key=key, model=mdl, temperature=0.2)

# Do not eagerly instantiate; callers decide.
DEFAULT_LLM = None


def _ensure_llm(llm_instance):
    if llm_instance is None:
        raise ValueError("LLM client not initialized. Provide api_key/model and pass llm_instance explicitly.")
    return llm_instance

def get_news_impact_score(title, summary, llm_instance=None):
    """
    Step 2: Score news impact (0-10) based on title and summary.
    """
    prompt_template = """
    You are a financial news analyst. Evaluate the potential impact of the following news on the stock market or specific stocks.
    
    News Title: {title}
    News Summary: {summary}
    
    Give a score from 0 to 10, where 0 is irrelevant/no impact, and 10 is huge market-moving impact.
    Only return the number, nothing else.
    """
    
    prompt = PromptTemplate(template=prompt_template, input_variables=["title", "summary"])
    llm_client = _ensure_llm(llm_instance or DEFAULT_LLM)
    chain = prompt | llm_client
    
    try:
        result = chain.invoke({"title": title, "summary": summary})
        # Handle the case where result might be a message object or string depending on langchain version
        content = result.content if hasattr(result, 'content') else str(result)
        score = float(content.strip())
        return score
    except Exception as e:
        print(f"Error scoring news: {e}")
        return 0

def analyze_news_sentiment(content, llm_instance=None):
    """
    Step 3: Analyze full news content for sentiment impact (-1 to 1).
    Returns a dictionary or JSON-like string with affected sectors and score.
    """
    prompt_template = """
    You are a senior stock analyst. Read the following news content and analyze its impact.
    
    Content:
    {content}
    
    Tasks:
    1. Identify the affected stock sectors or specific stocks.
    2. Determine if the news is positive (bullish) or negative (bearish).
    3. Assign a sentiment score from -1 (Extremely Negative) to 1 (Extremely Positive).
    
    Output format explanation:
    Return ONLY a JSON object with keys: "affected_targets" (list of strings), "sentiment_score" (float), "reasoning" (brief string).
    """
    
    prompt = PromptTemplate(template=prompt_template, input_variables=["content"])
    llm_client = _ensure_llm(llm_instance or DEFAULT_LLM)
    chain = prompt | llm_client
    
    try:
        result = chain.invoke({"content": content})
        content_text = result.content if hasattr(result, 'content') else str(result)
        # In a real app, we'd use an OutputParser, but for simplicity we rely on LLM following instructions
        return content_text
    except Exception as e:
        print(f"Error analyzing sentiment: {e}")
        return "{}"

def predict_stock_trend(symbol, price_history_str, news_analysis, llm_instance=None):
    """
    Step 4: Predict 3-day trend.
    """
    prompt_template = """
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
    """
    
    prompt = PromptTemplate(template=prompt_template, input_variables=["symbol", "price_history", "news_analysis"])
    llm_client = _ensure_llm(llm_instance or DEFAULT_LLM)
    chain = prompt | llm_client
    
    try:
        result = chain.invoke({
            "symbol": symbol,
            "price_history": price_history_str,
            "news_analysis": news_analysis
        })
        return result.content if hasattr(result, 'content') else str(result)
    except Exception as e:
        print(f"Error predicting trend: {e}")
        return "Prediction failed."
