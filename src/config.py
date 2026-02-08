import json
import os
import logging

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"
SECRETS_FILE = "secrets.json"

def load_config():
    """Load configuration from JSON file."""
    # Look for config.json in the project root (one level up from src)
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config_path = os.path.join(root_dir, CONFIG_FILE)
    
    default_config = {
        "stocks_a_share": [],
        "stocks_us_hk": [],
        "focus_sectors": []
    }

    if not os.path.exists(config_path):
        logger.warning(f"Config file {CONFIG_FILE} not found. Using empty defaults.")
        return default_config

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Failed to load config file: {e}. Using empty defaults.")
        return default_config


def load_secrets() -> dict:
    """Load local-only secrets from secrets.json in project root.

    This file should be gitignored and configured per-machine.
    Environment variables always override file values.
    """
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    secrets_path = os.path.join(root_dir, SECRETS_FILE)
    if not os.path.exists(secrets_path):
        return {}
    try:
        with open(secrets_path, "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception as e:
        logger.error(f"Failed to load secrets file: {e}. Ignoring secrets.json.")
        return {}

# Load config once on module import
_config_data = load_config()
_secrets_data = load_secrets()

# Expose variables for backward compatibility
STOCKS_A_SHARE = _config_data.get("stocks_a_share", [])
STOCKS_US_HK = _config_data.get("stocks_us_hk", [])
FOCUS_SECTORS = _config_data.get("focus_sectors", [])

# Secrets
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY") or _secrets_data.get("finnhub_api_key")
