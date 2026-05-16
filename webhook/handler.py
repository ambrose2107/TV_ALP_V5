"""Signal processing — validates webhook payload and routes to Alpaca."""
from core.config import Config
from core.database import log_webhook
from core.logger import get_logger
from brokers.alpaca_adapter import place_order, close_position, close_all_positions

log = get_logger(__name__)

REQUIRED_FIELDS = {"secret", "symbol", "action", "quantity"}

def process_signal(payload: dict) -> dict:
    # Auth
    if payload.get("secret") != Config.WEBHOOK_SECRET:
        log_webhook(payload, "rejected", "bad secret")
        return {"status": "error", "message": "Unauthorized"}

    missing = REQUIRED_FIELDS - set(payload.keys())
    if missing:
        log_webhook(payload, "rejected", f"missing fields: {missing}")
        return {"status": "error", "message": f"Missing: {missing}"}

    symbol     = payload["symbol"].upper()
    action     = payload["action"].lower()
    quantity   = float(payload.get("quantity", 1))
    order_type = payload.get("order_type", "market")
    price      = payload.get("price")

    log.info(f"Signal received: {action} {quantity} {symbol}")

    if action == "close_all":
        result = close_all_positions()
    elif action == "close":
        result = close_position(symbol)
    elif action in ("buy", "sell"):
        result = place_order(symbol, action, quantity, order_type, price)
    else:
        log_webhook(payload, "rejected", f"unknown action: {action}")
        return {"status": "error", "message": f"Unknown action: {action}"}

    if "error" in result:
        log_webhook(payload, "error", result["error"])
        return {"status": "error", "message": result["error"]}

    log_webhook(payload, "ok", str(result))
    return {"status": "ok", "result": result}
