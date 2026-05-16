"""
Technical Analyzer — pulls OHLCV from yfinance (free), computes all
indicators locally with the `ta` library. No paid API needed.
"""
import yfinance as yf
import pandas as pd
import numpy as np
from ta.momentum import RSIIndicator, StochasticOscillator
from ta.trend import MACD, ADXIndicator, EMAIndicator
from ta.volatility import BollingerBands, AverageTrueRange
from ta.volume import VolumeWeightedAveragePrice
from core.logger import get_logger

log = get_logger(__name__)

def _safe(val):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    return round(float(val), 4)

def get_technical_data(symbol: str, period: str = "3mo") -> dict:
    """
    Returns a dict of all key technical indicators for a symbol.
    Uses yfinance — free, no API key.
    """
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval="1d", auto_adjust=True)
        if df.empty:
            return {"error": f"No data for {symbol}"}

        df.dropna(inplace=True)
        close  = df["Close"]
        high   = df["High"]
        low    = df["Low"]
        volume = df["Volume"]

        # ── RSI ──────────────────────────────────────────────────────────
        rsi = RSIIndicator(close=close, window=14)
        rsi_val = _safe(rsi.rsi().iloc[-1])

        # ── MACD ─────────────────────────────────────────────────────────
        macd_ind  = MACD(close=close)
        macd_val  = _safe(macd_ind.macd().iloc[-1])
        macd_sig  = _safe(macd_ind.macd_signal().iloc[-1])
        macd_hist = _safe(macd_ind.macd_diff().iloc[-1])

        # ── Bollinger Bands ───────────────────────────────────────────────
        bb = BollingerBands(close=close, window=20, window_dev=2)
        bb_upper = _safe(bb.bollinger_hband().iloc[-1])
        bb_mid   = _safe(bb.bollinger_mavg().iloc[-1])
        bb_lower = _safe(bb.bollinger_lband().iloc[-1])
        bb_pct   = _safe(bb.bollinger_pband().iloc[-1])   # 0-1 position within bands

        # ── EMA ───────────────────────────────────────────────────────────
        ema20  = _safe(EMAIndicator(close=close, window=20).ema_indicator().iloc[-1])
        ema50  = _safe(EMAIndicator(close=close, window=50).ema_indicator().iloc[-1])
        ema200 = _safe(EMAIndicator(close=close, window=200).ema_indicator().iloc[-1])

        # ── ADX ───────────────────────────────────────────────────────────
        adx_ind = ADXIndicator(high=high, low=low, close=close, window=14)
        adx     = _safe(adx_ind.adx().iloc[-1])
        adx_pos = _safe(adx_ind.adx_pos().iloc[-1])   # +DI
        adx_neg = _safe(adx_ind.adx_neg().iloc[-1])   # -DI

        # ── ATR ───────────────────────────────────────────────────────────
        atr = _safe(AverageTrueRange(high=high, low=low, close=close, window=14).average_true_range().iloc[-1])

        # ── VWAP (uses daily as proxy — intraday not available in daily df)
        try:
            vwap_series = VolumeWeightedAveragePrice(
                high=high, low=low, close=close, volume=volume, window=14
            ).volume_weighted_average_price()
            vwap = _safe(vwap_series.iloc[-1])
        except Exception:
            vwap = _safe((high + low + close).div(3).iloc[-1])  # manual fallback

        # ── Stochastic ────────────────────────────────────────────────────
        stoch    = StochasticOscillator(high=high, low=low, close=close)
        stoch_k  = _safe(stoch.stoch().iloc[-1])
        stoch_d  = _safe(stoch.stoch_signal().iloc[-1])

        # ── Price info ────────────────────────────────────────────────────
        price_now  = _safe(close.iloc[-1])
        price_prev = _safe(close.iloc[-2]) if len(close) > 1 else price_now
        change_pct = round((price_now - price_prev) / price_prev * 100, 2) if price_prev else 0

        # ── Volume analysis ───────────────────────────────────────────────
        avg_vol_20 = _safe(volume.rolling(20).mean().iloc[-1])
        cur_vol    = _safe(volume.iloc[-1])
        vol_ratio  = round(cur_vol / avg_vol_20, 2) if avg_vol_20 else None

        # ── Signals ───────────────────────────────────────────────────────
        signals = []
        if rsi_val:
            if rsi_val < 30:  signals.append("RSI Oversold — bullish")
            elif rsi_val > 70: signals.append("RSI Overbought — bearish")
        if macd_val and macd_sig:
            if macd_val > macd_sig: signals.append("MACD Bullish crossover")
            else:                   signals.append("MACD Bearish crossover")
        if price_now and ema50:
            if price_now > ema50: signals.append("Above EMA50 — bullish trend")
            else:                 signals.append("Below EMA50 — bearish trend")
        if adx and adx > 25:
            signals.append(f"Strong trend (ADX {adx})")
        if vol_ratio and vol_ratio > 2:
            signals.append(f"Volume surge {vol_ratio}x average")

        # ── OHLCV for chart (last 60 days) ───────────────────────────────
        chart_df = df.tail(60)[["Open","High","Low","Close","Volume"]].copy()
        chart_df = chart_df.reset_index()
        idx_col = chart_df.columns[0]  # "index", "Date", or "Datetime"
        chart_df["Date"] = chart_df[idx_col].astype(str).str[:10]
        if idx_col != "Date":
            chart_df = chart_df.drop(columns=[idx_col])
        chart_data = chart_df.to_dict(orient="records")

        return {
            "symbol":       symbol.upper(),
            "price":        price_now,
            "change_pct":   change_pct,
            "rsi":          rsi_val,
            "macd":         macd_val,
            "macd_signal":  macd_sig,
            "macd_hist":    macd_hist,
            "bb_upper":     bb_upper,
            "bb_mid":       bb_mid,
            "bb_lower":     bb_lower,
            "bb_pct":       bb_pct,
            "ema20":        ema20,
            "ema50":        ema50,
            "ema200":       ema200,
            "adx":          adx,
            "adx_pos":      adx_pos,
            "adx_neg":      adx_neg,
            "atr":          atr,
            "vwap":         vwap,
            "stoch_k":      stoch_k,
            "stoch_d":      stoch_d,
            "volume":       cur_vol,
            "avg_volume":   avg_vol_20,
            "volume_ratio": vol_ratio,
            "signals":      signals,
            "chart":        chart_data,
        }

    except Exception as e:
        log.error(f"Technical analysis error for {symbol}: {e}")
        return {"error": str(e)}
