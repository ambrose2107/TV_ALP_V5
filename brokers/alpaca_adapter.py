"""Alpaca broker adapter — paper and live trading."""
import alpaca_trade_api as tradeapi
from core.config import Config
from core.logger import get_logger
from core.database import log_trade

log = get_logger(__name__)

def _api():
    return tradeapi.REST(
        Config.ALPACA_API_KEY,
        Config.ALPACA_SECRET_KEY,
        Config.ALPACA_BASE_URL
    )

def get_account():
    try:
        acct = _api().get_account()
        return {
            "equity":        float(acct.equity),
            "cash":          float(acct.cash),
            "buying_power":  float(acct.buying_power),
            "portfolio_value": float(acct.portfolio_value),
            "pattern_day_trader": acct.pattern_day_trader,
            "trading_blocked":    acct.trading_blocked,
            "status":             acct.status,
        }
    except Exception as e:
        log.error(f"get_account failed: {e}")
        return {"error": str(e)}

def get_positions():
    try:
        positions = _api().list_positions()
        return [{
            "symbol":       p.symbol,
            "qty":          float(p.qty),
            "avg_entry":    float(p.avg_entry_price),
            "current_price":float(p.current_price),
            "market_value": float(p.market_value),
            "unrealized_pl":float(p.unrealized_pl),
            "unrealized_plpc": float(p.unrealized_plpc) * 100,
            "side":         p.side,
        } for p in positions]
    except Exception as e:
        log.error(f"get_positions failed: {e}")
        return []

def place_order(symbol, action, quantity, order_type="market", price=None):
    if Config.KILL_SWITCH:
        return {"error": "KILL_SWITCH is active"}
    if quantity > Config.MAX_POSITION_SIZE:
        return {"error": f"Quantity {quantity} exceeds MAX_POSITION_SIZE {Config.MAX_POSITION_SIZE}"}

    today_pnl = 0
    try:
        from core.database import get_today_pnl
        today_pnl = get_today_pnl()
    except Exception:
        pass

    if today_pnl < -Config.DAILY_LOSS_LIMIT:
        return {"error": f"Daily loss limit ${Config.DAILY_LOSS_LIMIT} hit"}

    try:
        api = _api()
        side = "buy" if action.lower() == "buy" else "sell"
        kwargs = dict(
            symbol=symbol.upper(),
            qty=quantity,
            side=side,
            type=order_type,
            time_in_force="day",
        )
        if order_type == "limit" and price:
            kwargs["limit_price"] = str(price)

        order = api.submit_order(**kwargs)
        log_trade(symbol, action, quantity, order_type, price,
                  status="submitted", order_id=order.id)
        return {
            "order_id":  order.id,
            "symbol":    order.symbol,
            "qty":       float(order.qty),
            "side":      order.side,
            "type":      order.type,
            "status":    order.status,
        }
    except Exception as e:
        log.error(f"place_order failed: {e}")
        log_trade(symbol, action, quantity, order_type, price,
                  status="error", notes=str(e))
        return {"error": str(e)}

def close_position(symbol):
    try:
        _api().close_position(symbol.upper())
        log_trade(symbol, "close", 0, notes="position closed")
        return {"status": "closed", "symbol": symbol}
    except Exception as e:
        return {"error": str(e)}

def close_all_positions():
    try:
        _api().close_all_positions()
        log_trade("ALL", "close_all", 0, notes="all positions closed")
        return {"status": "all positions closed"}
    except Exception as e:
        return {"error": str(e)}
