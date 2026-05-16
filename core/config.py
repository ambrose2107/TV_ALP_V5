import os
from dotenv import load_dotenv
load_dotenv()

class Config:
    # Alpaca
    ALPACA_API_KEY     = os.environ.get("ALPACA_API_KEY", "")
    ALPACA_SECRET_KEY  = os.environ.get("ALPACA_SECRET_KEY", "")
    ALPACA_MODE        = os.environ.get("ALPACA_MODE", "paper")
    ALPACA_BASE_URL    = ("https://paper-api.alpaca.markets"
                          if ALPACA_MODE != "live"
                          else "https://api.alpaca.markets")

    # Auth
    APP_SECRET_KEY     = os.environ.get("APP_SECRET_KEY", "change-me")
    DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "admin")
    WEBHOOK_SECRET     = os.environ.get("WEBHOOK_SECRET", "my_secret_123")

    # Anthropic (for AI research — you already have this)
    ANTHROPIC_API_KEY  = os.environ.get("ANTHROPIC_API_KEY", "")

    # Risk controls
    MAX_POSITION_SIZE   = int(os.environ.get("MAX_POSITION_SIZE", 10))
    DAILY_LOSS_LIMIT    = float(os.environ.get("DAILY_LOSS_LIMIT", 500))
    MAX_OPEN_POSITIONS  = int(os.environ.get("MAX_OPEN_POSITIONS", 5))
    KILL_SWITCH         = os.environ.get("KILL_SWITCH", "false").lower() == "true"

    # DB
    DB_PATH = os.environ.get("DB_PATH", "trading_bot.db")
