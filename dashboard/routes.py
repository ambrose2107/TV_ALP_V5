from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for
from functools import wraps
from core.config import Config
from core.database import get_trades, get_webhook_log
from core.logger import get_logger

log = get_logger(__name__)
dashboard_bp = Blueprint("dashboard", __name__)

# ── Auth ──────────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("dashboard.login"))
        return f(*args, **kwargs)
    return wrapped

@dashboard_bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("password") == Config.DASHBOARD_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("dashboard.index"))
        error = "Wrong password"
    return render_template("login.html", error=error)

@dashboard_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("dashboard.login"))

# ── Main dashboard ────────────────────────────────────────────────────────────

@dashboard_bp.route("/")
@login_required
def index():
    return render_template("dashboard.html")

# ── Account / positions ───────────────────────────────────────────────────────

@dashboard_bp.route("/api/account")
@login_required
def api_account():
    from brokers.alpaca_adapter import get_account
    return jsonify(get_account())

@dashboard_bp.route("/api/positions")
@login_required
def api_positions():
    from brokers.alpaca_adapter import get_positions
    return jsonify(get_positions())

@dashboard_bp.route("/api/trades")
@login_required
def api_trades():
    return jsonify(get_trades(limit=50))

@dashboard_bp.route("/api/webhooks")
@login_required
def api_webhooks():
    return jsonify(get_webhook_log(limit=20))

# ── Controls ──────────────────────────────────────────────────────────────────

@dashboard_bp.route("/api/close_all", methods=["POST"])
@login_required
def api_close_all():
    from brokers.alpaca_adapter import close_all_positions
    return jsonify(close_all_positions())

@dashboard_bp.route("/api/kill_switch", methods=["POST"])
@login_required
def api_kill_switch():
    import os
    data = request.get_json(silent=True) or {}
    state = data.get("state", True)
    os.environ["KILL_SWITCH"] = str(state).lower()
    Config.KILL_SWITCH = state
    return jsonify({"kill_switch": state})

# ── Analyzer Pro ──────────────────────────────────────────────────────────────

@dashboard_bp.route("/api/analyze", methods=["POST"])
@login_required
def api_analyze():
    """
    Full technical analysis for a symbol using yfinance (free) + Claude AI thesis.
    """
    data   = request.get_json(silent=True) or {}
    symbol = data.get("symbol", "AAPL").upper()

    from analyzer.technical import get_technical_data
    from research.ai_analyst import analyze_stock_technical

    tech = get_technical_data(symbol)
    if "error" in tech:
        return jsonify(tech), 400

    ai_thesis = analyze_stock_technical(tech)
    tech["ai_thesis"] = ai_thesis
    return jsonify(tech)

# ── Research tab: 4 sections ──────────────────────────────────────────────────

@dashboard_bp.route("/api/research/institutional")
@login_required
def api_research_institutional():
    from research.smart_money import get_recent_13f_stocks
    from research.ai_analyst import analyze_institutional_13f
    from core.database import cache_get, cache_set

    cached = cache_get("research_institutional_ai", ttl_minutes=360)
    if cached:
        return jsonify(cached)

    raw  = get_recent_13f_stocks()
    data = analyze_institutional_13f(raw)
    cache_set("research_institutional_ai", data, ttl_minutes=360)
    return jsonify(data)

@dashboard_bp.route("/api/research/earnings")
@login_required
def api_research_earnings():
    from research.smart_money import get_earnings_setups
    from research.ai_analyst import analyze_earnings_whiplash
    from core.database import cache_get, cache_set

    cached = cache_get("research_earnings_ai", ttl_minutes=240)
    if cached:
        return jsonify(cached)

    raw  = get_earnings_setups()
    data = analyze_earnings_whiplash(raw)
    cache_set("research_earnings_ai", data, ttl_minutes=240)
    return jsonify(data)

@dashboard_bp.route("/api/research/sectors")
@login_required
def api_research_sectors():
    from research.smart_money import get_sector_rotation
    from research.ai_analyst import analyze_sector_rotation
    from core.database import cache_get, cache_set

    cached = cache_get("research_sectors_ai", ttl_minutes=180)
    if cached:
        return jsonify(cached)

    raw  = get_sector_rotation()
    data = analyze_sector_rotation(raw)
    data["raw_sectors"] = raw.get("sectors", [])
    cache_set("research_sectors_ai", data, ttl_minutes=180)
    return jsonify(data)

@dashboard_bp.route("/api/research/insider_options")
@login_required
def api_research_insider_options():
    from research.smart_money import get_insider_trades, get_unusual_options
    from research.ai_analyst import analyze_insider_options_confluence
    from core.database import cache_get, cache_set

    cached = cache_get("research_insider_options_ai", ttl_minutes=120)
    if cached:
        return jsonify(cached)

    insiders = get_insider_trades()
    options  = get_unusual_options()
    data     = analyze_insider_options_confluence(insiders, options)
    data["insider_raw"] = insiders[:10]
    data["options_raw"] = options[:10]
    cache_set("research_insider_options_ai", data, ttl_minutes=120)
    return jsonify(data)
