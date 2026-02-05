import json
import os
import logging

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"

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

# Load config once on module import
_config_data = load_config()

# Expose variables for backward compatibility
STOCKS_A_SHARE = _config_data.get("stocks_a_share", [])
STOCKS_US_HK = _config_data.get("stocks_us_hk", [])
FOCUS_SECTORS = _config_data.get("focus_sectors", [])
