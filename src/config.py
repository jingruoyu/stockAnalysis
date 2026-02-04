"""Compatibility shim. Config has moved to project root."""

from config import (  # noqa: F401
    OPENAI_API_KEY,
    MODEL_NAME,
    STOCKS_A_SHARE,
    STOCKS_US_HK,
)
