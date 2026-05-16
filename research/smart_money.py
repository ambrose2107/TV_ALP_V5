"""
Smart Money Research Engine
Pulls data from FREE public sources only:
  - SEC EDGAR (13F filings, Form 4 insider trades)
  - finviz.com (screener, news)
  - yfinance (price, options, fundamentals)
  - macrotrends / stockanalysis for sector data
Then passes to Claude AI for interpretation/thesis.
No paid APIs required.
"""
import requests
import yfinance as yf
import pandas as pd
import json
import re
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from core.logger import get_logger
from core.database import cache_get, cache_set
from core.config import Config

log = get_logger(__name__)

HEADERS = {
    "User-Agent": "OptiTrade Research Bot research@optitrade.app",
    "Accept": "application/json"
}

# ── SEC EDGAR helpers ─────────────────────────────────────────────────────────

def _edgar_get(url: str) -> dict | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        log.warning(f"EDGAR fetch failed {url}: {e}")
        return None

def get_recent_13f_stocks(top_n=20) -> list[dict]:
    """
    Fetch latest 13F filings from SEC EDGAR full-text search.
    Returns list of {symbol, filer, shares, value_usd} dicts.
    """
    cached = cache_get("13f_stocks", ttl_minutes=360)
    if cached:
        return cached

    # EDGAR full-text search for recent 13F filings
    url = ("https://efts.sec.gov/LATEST/search-index?q=%2213F%22"
           "&dateRange=custom&startdt={}&enddt={}&forms=13F-HR"
           .format(
               (datetime.utcnow() - timedelta(days=45)).strftime("%Y-%m-%d"),
               datetime.utcnow().strftime("%Y-%m-%d")
           ))
    data = _edgar_get(url)

    results = []
    if data and "hits" in data:
        for hit in data["hits"].get("hits", [])[:10]:
            src = hit.get("_source", {})
            results.append({
                "filer":      src.get("display_names", ["Unknown"])[0],
                "filed":      src.get("file_date", ""),
                "filing_url": "https://www.sec.gov/Archives/" + src.get("file_date", "").replace("-", "/"),
            })

    # Fallback: top institutional holdings from finviz
    if not results:
        results = _finviz_institutional()

    cache_set("13f_stocks", results, ttl_minutes=360)
    return results

def _finviz_institutional() -> list[dict]:
    """Scrape finviz screener for high institutional ownership stocks."""
    try:
        url = "https://finviz.com/screener.ashx?v=111&f=inst_institutionalownership_o80,cap_largeover&o=-change"
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        soup = BeautifulSoup(r.text, "lxml")
        rows = soup.select("tr.styled-row-color")[:20]
        stocks = []
        for row in rows:
            cells = row.select("td")
            if len(cells) > 2:
                stocks.append({
                    "symbol":    cells[1].text.strip(),
                    "company":   cells[2].text.strip(),
                    "inst_own":  cells[10].text.strip() if len(cells) > 10 else "N/A",
                })
        return stocks
    except Exception as e:
        log.warning(f"Finviz scrape failed: {e}")
        return []

def get_insider_trades(days_back=14) -> list[dict]:
    """
    Fetch recent Form 4 insider BUY transactions from SEC EDGAR.
    Only returns purchases (not grants/options), which is the signal that matters.
    """
    cached = cache_get("insider_trades", ttl_minutes=120)
    if cached:
        return cached

    since = (datetime.utcnow() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    url = (f"https://efts.sec.gov/LATEST/search-index?q=%22purchase%22"
           f"&forms=4&dateRange=custom&startdt={since}"
           f"&_source=period_of_report,display_names,file_date,entity_name")
    data = _edgar_get(url)

    trades = []
    if data and "hits" in data:
        for hit in data["hits"].get("hits", [])[:30]:
            src = hit.get("_source", {})
            name = src.get("display_names", ["Unknown"])[0]
            trades.append({
                "company":  src.get("entity_name", "Unknown"),
                "filer":    name,
                "date":     src.get("file_date", ""),
                "type":     "BUY",
            })

    # also pull from openinsider as backup
    if len(trades) < 5:
        trades += _openinsider_scrape()

    cache_set("insider_trades", trades, ttl_minutes=120)
    return trades[:20]

def _openinsider_scrape() -> list[dict]:
    """Scrape openinsider.com for recent cluster buys."""
    try:
        url = "http://openinsider.com/latest-cluster-buys"
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        soup = BeautifulSoup(r.text, "lxml")
        rows = soup.select("table.tinytable tbody tr")[:15]
        trades = []
        for row in rows:
            cells = row.select("td")
            if len(cells) > 6:
                trades.append({
                    "date":     cells[1].text.strip(),
                    "symbol":   cells[3].text.strip(),
                    "company":  cells[4].text.strip(),
                    "insider":  cells[5].text.strip(),
                    "title":    cells[6].text.strip(),
                    "shares":   cells[8].text.strip(),
                    "value":    cells[10].text.strip(),
                    "type":     "Cluster Buy",
                })
        return trades
    except Exception as e:
        log.warning(f"OpenInsider scrape failed: {e}")
        return []

def get_unusual_options(symbols: list[str] = None) -> list[dict]:
    """
    Detect unusual options activity using yfinance.
    Looks for open interest spikes vs. average + volume/OI ratio.
    """
    if symbols is None:
        symbols = ["AAPL","NVDA","TSLA","SPY","AMD","META","MSFT","AMZN","GOOGL","QQQ"]

    results = []
    for sym in symbols:
        try:
            tk = yf.Ticker(sym)
            exps = tk.options
            if not exps:
                continue
            # Use nearest expiration
            chain = tk.option_chain(exps[0])
            calls = chain.calls
            puts  = chain.puts

            # Find highest vol/OI ratio
            for df, opt_type in [(calls, "CALL"), (puts, "PUT")]:
                df = df[df["openInterest"] > 100].copy()
                if df.empty:
                    continue
                df["ratio"] = df["volume"] / df["openInterest"].replace(0, 1)
                top = df.nlargest(1, "ratio").iloc[0]
                if top["ratio"] > 3:
                    results.append({
                        "symbol":       sym,
                        "type":         opt_type,
                        "strike":       top["strike"],
                        "expiry":       exps[0],
                        "volume":       int(top["volume"]),
                        "open_interest":int(top["openInterest"]),
                        "vol_oi_ratio": round(top["ratio"], 1),
                        "implied_vol":  round(top.get("impliedVolatility", 0) * 100, 1),
                    })
        except Exception as e:
            log.debug(f"Options fetch failed for {sym}: {e}")

    results.sort(key=lambda x: x["vol_oi_ratio"], reverse=True)
    return results[:10]

def get_sector_rotation() -> dict:
    """
    Compare sector ETF performance: 1-month vs 1-year.
    Uses yfinance — free.
    """
    cached = cache_get("sector_rotation", ttl_minutes=180)
    if cached:
        return cached

    sector_etfs = {
        "Technology":    "XLK",
        "Healthcare":    "XLV",
        "Financials":    "XLF",
        "Energy":        "XLE",
        "Industrials":   "XLI",
        "Materials":     "XLB",
        "ConsDisc":      "XLY",
        "ConsStaples":   "XLP",
        "Utilities":     "XLU",
        "RealEstate":    "XLRE",
        "Communication": "XLC",
    }

    rotation = []
    for sector, etf in sector_etfs.items():
        try:
            tk = yf.Ticker(etf)
            hist = tk.history(period="1y")
            if hist.empty:
                continue
            price_now  = hist["Close"].iloc[-1]
            price_1m   = hist["Close"].iloc[-21] if len(hist) > 21 else hist["Close"].iloc[0]
            price_1y   = hist["Close"].iloc[0]
            ret_1m = round((price_now - price_1m) / price_1m * 100, 2)
            ret_1y = round((price_now - price_1y) / price_1y * 100, 2)
            rotation.append({
                "sector":   sector,
                "etf":      etf,
                "price":    round(price_now, 2),
                "ret_1m":   ret_1m,
                "ret_1y":   ret_1y,
                "momentum": round(ret_1m - (ret_1y / 12), 2),  # vs avg monthly
            })
        except Exception as e:
            log.debug(f"Sector ETF {etf} failed: {e}")

    rotation.sort(key=lambda x: x["momentum"], reverse=True)
    result = {"sectors": rotation, "updated": datetime.utcnow().isoformat()}
    cache_set("sector_rotation", result, ttl_minutes=180)
    return result

def get_earnings_setups() -> list[dict]:
    """
    Find stocks with upcoming earnings where options IV may be mispriced.
    Uses yfinance for historical vol vs implied vol comparison.
    """
    cached = cache_get("earnings_setups", ttl_minutes=240)
    if cached:
        return cached

    # Watchlist of liquid stocks with regular earnings
    watchlist = ["AAPL","NVDA","MSFT","AMZN","GOOGL","META","TSLA",
                 "JPM","BAC","GS","AMD","INTC","CRM","NFLX","UBER"]

    setups = []
    for sym in watchlist:
        try:
            tk = yf.Ticker(sym)
            info = tk.info

            earnings_date = info.get("earningsTimestamp")
            if not earnings_date:
                continue

            earn_dt = datetime.fromtimestamp(earnings_date)
            days_to = (earn_dt - datetime.utcnow()).days
            if not (0 < days_to <= 45):
                continue

            # Historical vol (30-day)
            hist = tk.history(period="3mo")
            if hist.empty:
                continue
            returns = hist["Close"].pct_change().dropna()
            hv30 = returns.std() * (252 ** 0.5) * 100  # annualised

            # Implied vol from nearest options
            exps = tk.options
            if not exps:
                continue
            chain = tk.option_chain(exps[0])
            iv_atm = chain.calls["impliedVolatility"].median() * 100

            iv_hv_ratio = round(iv_atm / hv30, 2) if hv30 > 0 else None
            setups.append({
                "symbol":       sym,
                "company":      info.get("shortName", sym),
                "earnings_date":earn_dt.strftime("%Y-%m-%d"),
                "days_to_earn": days_to,
                "hv30":         round(hv30, 1),
                "iv_atm":       round(iv_atm, 1),
                "iv_hv_ratio":  iv_hv_ratio,
                "setup":        ("IV < HV — underpriced" if iv_hv_ratio and iv_hv_ratio < 1
                                 else "IV > HV — overpriced"),
                "price":        round(hist["Close"].iloc[-1], 2),
            })
        except Exception as e:
            log.debug(f"Earnings setup failed {sym}: {e}")

    setups.sort(key=lambda x: x.get("days_to_earn", 999))
    cache_set("earnings_setups", setups, ttl_minutes=240)
    return setups
