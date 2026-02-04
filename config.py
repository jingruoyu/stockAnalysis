import os
from dotenv import load_dotenv

load_dotenv()

# Configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-3.5-turbo")

# Example lists of stocks to monitor
# A-shares (symbol format for akshare usually involves specific exchange codes, but here we just list codes)
STOCKS_A_SHARE = []  # Keeping specific A-shares empty for now as user requested mostly US/HK internet stocks

# US/HK shares (yfinance format)
# Includes: Xiaomi(1810.HK), MSFT, Kuaishou(1024.HK), JD, Alibaba(BABA), Meituan(3690.HK), PDD
STOCKS_US_HK = [
    "1810.HK",  # Xiaomi
    "MSFT",     # Microsoft
    "1024.HK",  # Kuaishou
    "JD",       # JD.com
    "0700.HK",  # Tencent
    "BABA",     # Alibaba
    "3690.HK",  # Meituan
    "PDD",      # PDD Holdings
    "GOOGL",   # Alphabet
    "AMZN",    # Amazon
    "AAPL",    # Apple
    "NVDA",    # NVIDIA
    "TSLA",    # Tesla
]

