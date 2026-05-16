"""
AI Analyst — sends structured data to Claude for thesis generation.
Uses YOUR existing Anthropic API key. No extra cost beyond what you already have.
"""
import anthropic
import json
from core.config import Config
from core.logger import get_logger

log = get_logger(__name__)

def _call_claude(system: str, user: str, max_tokens: int = 1500) -> str:
    if not Config.ANTHROPIC_API_KEY:
        return "⚠️ Set ANTHROPIC_API_KEY env var to enable AI analysis."
    try:
        client = anthropic.Anthropic(api_key=Config.ANTHROPIC_API_KEY)
        msg = client.messages.create(
            model="claude-opus-4-5",
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}]
        )
        return msg.content[0].text
    except Exception as e:
        log.error(f"Claude API error: {e}")
        return f"AI analysis unavailable: {e}"

# ── Research tab: 4 sections ──────────────────────────────────────────────────

def analyze_institutional_13f(raw_data: list) -> dict:
    system = """You are a quantitative hedge fund analyst specialising in 13F analysis.
Given raw SEC 13F filing data, identify the 5 most compelling stocks where 
smart money appears to be building positions BEFORE the crowd notices.
For each: give entry price range, conviction level (1-10), and a 2-sentence thesis.
Respond ONLY in JSON: {"stocks": [{"symbol","filer","entry_range","conviction","thesis"}]}"""

    user = f"13F filing data:\n{json.dumps(raw_data[:15], indent=2)}"
    result = _call_claude(system, user)
    try:
        clean = result.strip().lstrip("```json").rstrip("```").strip()
        return json.loads(clean)
    except Exception:
        return {"stocks": [], "raw": result}

def analyze_earnings_whiplash(setups: list) -> dict:
    system = """You are an options strategist. Given stocks with upcoming earnings,
identify the 3 best asymmetric setups where IV vs HV mispricing creates edge.
Explain the exact strategy (long straddle, iron condor, etc.), expected move, and risk.
Respond ONLY in JSON: {"setups": [{"symbol","strategy","expected_move_pct","iv","hv","thesis","risk"}]}"""

    user = f"Earnings setups:\n{json.dumps(setups, indent=2)}"
    result = _call_claude(system, user)
    try:
        clean = result.strip().lstrip("```json").rstrip("```").strip()
        return json.loads(clean)
    except Exception:
        return {"setups": [], "raw": result}

def analyze_sector_rotation(rotation_data: dict) -> dict:
    system = """You are a macro portfolio strategist. Given sector ETF performance data
(1-month vs 1-year returns, momentum scores), identify:
1. Which 2 sectors are currently rotating IN (early-stage momentum)
2. Which 2 sectors are rotating OUT (losing relative strength)
3. Three actionable trade ideas (ETF symbol, direction, rationale)
Respond ONLY in JSON: {"rotating_in":[],"rotating_out":[],"trades":[{"symbol","direction","rationale"}]}"""

    user = f"Sector rotation data:\n{json.dumps(rotation_data, indent=2)}"
    result = _call_claude(system, user)
    try:
        clean = result.strip().lstrip("```json").rstrip("```").strip()
        return json.loads(clean)
    except Exception:
        return {"rotating_in": [], "rotating_out": [], "trades": [], "raw": result}

def analyze_insider_options_confluence(insider_trades: list, options_flow: list) -> dict:
    system = """You are a dark-pool and insider activity analyst.
Given recent insider purchases (Form 4 BUYs) and unusual options flow,
find the top 4 stocks where BOTH signals align (confluence).
For each: rate conviction 1-10, explain why both signals matter together.
Respond ONLY in JSON: {"confluence": [{"symbol","insider_signal","options_signal","conviction","thesis"}]}"""

    user = (f"Insider trades:\n{json.dumps(insider_trades[:10], indent=2)}\n\n"
            f"Unusual options:\n{json.dumps(options_flow[:10], indent=2)}")
    result = _call_claude(system, user)
    try:
        clean = result.strip().lstrip("```json").rstrip("```").strip()
        return json.loads(clean)
    except Exception:
        return {"confluence": [], "raw": result}

# ── Analyzer Pro: single stock deep dive ─────────────────────────────────────

def analyze_stock_technical(tech_data: dict) -> str:
    system = """You are a senior technical analyst. Given real computed indicator values,
write a concise (4-6 sentence) trading assessment:
- Current trend and momentum
- Key support/resistance levels (use BB bands, EMA values provided)
- Near-term bias (bullish/bearish/neutral) with specific price targets
- One actionable trade idea with entry, stop, and target
Be specific. Use the numbers given. No vague language."""

    user = (f"Stock: {tech_data.get('symbol')}\n"
            f"Price: {tech_data.get('price')} ({tech_data.get('change_pct')}% today)\n"
            f"RSI: {tech_data.get('rsi')} | MACD: {tech_data.get('macd')} | ADX: {tech_data.get('adx')}\n"
            f"BB Upper: {tech_data.get('bb_upper')} | BB Mid: {tech_data.get('bb_mid')} | BB Lower: {tech_data.get('bb_lower')}\n"
            f"EMA20: {tech_data.get('ema20')} | EMA50: {tech_data.get('ema50')} | EMA200: {tech_data.get('ema200')}\n"
            f"VWAP: {tech_data.get('vwap')} | ATR: {tech_data.get('atr')}\n"
            f"Stoch K/D: {tech_data.get('stoch_k')}/{tech_data.get('stoch_d')}\n"
            f"Volume ratio vs avg: {tech_data.get('volume_ratio')}x\n"
            f"Auto-detected signals: {tech_data.get('signals')}")
    return _call_claude(system, user, max_tokens=500)
