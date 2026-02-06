# -*- coding: utf-8 -*-
import sys
sys.path.append('.')
from tools.stock_skill import save_analysis_result_to_sqlite

# MSFT analysis data
msft_data = {
    'symbol': 'MSFT',
    'market': 'us',
    'run_id': 1,
    'price_rows': [
        {'Date': '2026-02-02', 'Open': 430.24, 'High': 430.74, 'Low': 422.25, 'Close': 423.37, 'Volume': 42219900},
        {'Date': '2026-02-03', 'Open': 422.01, 'High': 422.05, 'Low': 408.56, 'Close': 411.21, 'Volume': 61424100},
        {'Date': '2026-02-04', 'Open': 411.0, 'High': 419.80, 'Low': 409.24, 'Close': 414.19, 'Volume': 45012400},
        {'Date': '2026-02-05', 'Open': 407.44, 'High': 408.30, 'Low': 392.32, 'Close': 393.67, 'Volume': 65999900}
    ],
    'news': [
        {
            'title': 'Amazon plans $200B AI spending surge',
            'summary': 'Amazon Q4 earnings',
            'publish_time': '2026-02-04 17:30:54',
            'url': 'https://finance.yahoo.com/news/amazon-ai-spending',
            'source': 'yfinance',
            'impact_score': 0.8,
            'impact_reasoning': 'AI spending concerns affecting tech stocks'
        },
        {
            'title': 'Microsoft stock down 28% from highs',
            'summary': 'Is Microsoft stock attractive after AI investment concerns?',
            'publish_time': '2026-02-06 03:06:00',
            'url': 'https://finance.yahoo.com/news/msft-down-28',
            'source': 'yfinance',
            'impact_score': 0.9,
            'impact_reasoning': 'Direct impact on MSFT stock price due to AI concerns'
        }
    ],
    'news_sentiments': [
        {'news_index': 0, 'sentiment_score': -0.6, 'reasoning': 'Negative sentiment from Amazon AI spending'},
        {'news_index': 1, 'sentiment_score': -0.7, 'reasoning': 'Negative sentiment from MSFT stock decline'}
    ],
    'prediction': {
        'trend_label': 'Decline then stabilize',
        'predicted_range': [
            {'date': '2026-02-06', 'low': 385, 'high': 405},
            {'date': '2026-02-07', 'low': 390, 'high': 410},
            {'date': '2026-02-08', 'low': 395, 'high': 415}
        ],
        'prediction_text': 'MSFT down 28% on AI investment concerns. Short-term pressure continues but may stabilize in 390-410 range as market adjusts expectations. RSI 29.06 oversold, MACD negative expanding.',
        'model_name': 'analyst_judgment'
    }
}

print(f"Saving {msft_data['symbol']} data...")
result = save_analysis_result_to_sqlite(**msft_data)
print(f"Result: {result}")
