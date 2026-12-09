"""Public Spot & Multi-Source Feed Service for TradingMCP.

Provides real-time interbank spot quotes (Swissquote BBO), 24/7 perpetual/spot
OHLCV candles (Hyperliquid candleSnapshot), continuous futures rollover step
back-adjustment, and uniform basis alignment so spot metal symbols like XAUUSD
match live Spot prices (~3,777) instead of unadjusted COMEX futures (~3,801).
"""
from __future__ import annotations

import json
import os
import re
import statistics
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

from tradingmcp.core.services.proxy_manager import build_opener_with_proxy

_UA = "tradingmcp/1.2.0 spot-feed"
_HL_URL = "https://api.hyperliquid.xyz/info"
_SQ_BASE = "https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument"

_METAL_RE = re.compile(r"(XAU|XAG|XPT|XPD)(?:[-/]?USDT?(?:=X)?|=X)")


@dataclass(frozen=True)
class SpotMetalSpec:
    code: str
    label: str
    hl_coin: str
    swissquote_pair: Optional[str]
    yahoo_futures: str
    precision: int
    pair_key: str


_SPOT_METALS: dict[str, SpotMetalSpec] = {
    "XAU": SpotMetalSpec("XAU", "Spot Gold", "xyz:GOLD", "XAU/USD", "GC=F", 2, "XAUUSD"),
    "XAG": SpotMetalSpec("XAG", "Spot Silver", "xyz:SILVER", "XAG/USD", "SI=F", 3, "XAGUSD"),
    "XPT": SpotMetalSpec("XPT", "Spot Platinum", "xyz:PLATINUM", None, "PL=F", 2, "XPTUSD"),
    "XPD": SpotMetalSpec("XPD", "Spot Palladium", "xyz:PALLADIUM", None, "PA=F", 2, "XPDUSD"),
}

_CRYPTO_HL_COINS: dict[str, str] = {
    "BTC-USD": "BTC",
    "ETH-USD": "ETH",
    "SOL-USD": "SOL",
    "BNB-USD": "BNB",
    "XRP-USD": "XRP",
    "DOGE-USD": "DOGE",
    "AVAX-USD": "AVAX",
    "SUI-USD": "SUI",
    "HYPE-USD": "HYPE",
    "LINK-USD": "LINK",
    "ADA-USD": "ADA",
}

_FX_SWISSQUOTE_PAIRS: dict[str, tuple[str, int]] = {
    "EURUSD": ("EUR/USD", 5),
    "EURUSD=X": ("EUR/USD", 5),
    "GBPUSD": ("GBP/USD", 5),
    "GBPUSD=X": ("GBP/USD", 5),
    "USDJPY": ("USD/JPY", 3),
    "USDJPY=X": ("USD/JPY", 3),
    "AUDUSD": ("AUD/USD", 5),
    "AUDUSD=X": ("AUD/USD", 5),
    "USDCAD": ("USD/CAD", 5),
    "USDCAD=X": ("USD/CAD", 5),
    "USDCHF": ("USD/CHF", 5),
    "USDCHF=X": ("USD/CHF", 5),
    "NZDUSD": ("NZD/USD", 5),
    "NZDUSD=X": ("NZD/USD", 5),
}

_PERIOD_DAYS: dict[str, int] = {
    "1d": 1,
    "5d": 5,
    "1mo": 30,
    "3mo": 90,
    "6mo": 180,
    "1y": 365,
    "2y": 730,
}

_HL_INTERVALS: dict[str, str] = {
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
    "1wk": "1w",
}


def resolve_spot_metal_spec(raw_symbol: str) -> Optional[SpotMetalSpec]:
    """Return SpotMetalSpec for spot metal aliases (XAUUSD, XAG/USD, OANDA:XAUUSD), else None."""
    raw = (raw_symbol or "").strip().upper()
    bare = raw.split(":", 1)[1] if ":" in raw else raw
    m = _METAL_RE.fullmatch(bare)
    if not m:
        return None
    return _SPOT_METALS.get(m.group(1))


def resolve_crypto_hl_coin(raw_symbol: str) -> Optional[str]:
    raw = (raw_symbol or "").strip().upper()
    return _CRYPTO_HL_COINS.get(raw)


def resolve_swissquote_fx_pair(raw_symbol: str) -> Optional[tuple[str, int]]:
    raw = (raw_symbol or "").strip().upper()
    bare = raw.split(":", 1)[1] if ":" in raw else raw
    return _FX_SWISSQUOTE_PAIRS.get(bare)


def _open_json(url: str, data: Optional[bytes] = None, timeout: float = 5.0) -> Any:
    headers = {"User-Agent": _UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        opener = build_opener_with_proxy(_UA)
        with opener.open(req, timeout=timeout + 2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))


def fetch_swissquote_spot(pair: str, precision: int = 2, timeout: float = 4.0) -> Optional[dict[str, Any]]:
    """Fetch live interbank BBO spot quote from Swissquote public feed."""
    if not pair:
        return None
    url = f"{_SQ_BASE}/{pair}"
    try:
        payload = _open_json(url, timeout=timeout)
    except Exception:
        return None

    if not isinstance(payload, list) or not payload:
        return None
    for entry in payload:
        prices = entry.get("spreadProfilePrices") if isinstance(entry, dict) else None
        if not isinstance(prices, list) or not prices:
            continue
        best = prices[0]
        bid = best.get("bid")
        ask = best.get("ask")
        if bid is None or ask is None:
            continue
        bid_f = float(bid)
        ask_f = float(ask)
        if bid_f <= 0 or ask_f <= 0:
            continue
        mid = round((bid_f + ask_f) / 2.0, precision)
        return {
            "bid": round(bid_f, precision),
            "ask": round(ask_f, precision),
            "mid": mid,
            "source": "Swissquote Spot",
        }
    return None


def fetch_hyperliquid_candles(
    hl_coin: str,
    interval: str = "1h",
    period: str = "1mo",
    precision: Optional[int] = None,
    timeout: float = 6.0,
) -> Optional[dict[str, Any]]:
    """Fetch OHLCV candles from Hyperliquid public candleSnapshot endpoint."""
    hl_interval = _HL_INTERVALS.get(interval)
    days = _PERIOD_DAYS.get(period)
    if not hl_coin or not hl_interval or not days:
        return None

    end_ms = int(time.time() * 1000)
    start_ms = end_ms - days * 86_400_000
    body = json.dumps({
        "type": "candleSnapshot",
        "req": {
            "coin": hl_coin,
            "interval": hl_interval,
            "startTime": start_ms,
            "endTime": end_ms,
        },
    }).encode("utf-8")

    try:
        raw = _open_json(_HL_URL, data=body, timeout=timeout)
    except Exception:
        return None

    if not isinstance(raw, list) or not raw:
        return None

    sample_close = float(raw[-1].get("c") or 0)
    if precision is None:
        if sample_close < 1.0:
            precision = 6
        elif sample_close < 100.0:
            precision = 4
        else:
            precision = 2

    dedup: dict[int, dict[str, Any]] = {}
    for row in raw:
        try:
            t_ms = int(row["t"])
            o = float(row["o"])
            h = float(row["h"])
            l = float(row["l"])
            c = float(row["c"])
            v = float(row.get("v") or 0.0)
        except (KeyError, TypeError, ValueError):
            continue
        if o <= 0 or h <= 0 or l <= 0 or c <= 0:
            continue
        t_sec = t_ms // 1000
        dedup[t_sec] = {
            "time": t_sec,
            "open": round(o, precision),
            "high": round(h, precision),
            "low": round(l, precision),
            "close": round(c, precision),
            "volume": round(v, 4),
        }

    candles = [dedup[t] for t in sorted(dedup)]
    if not candles:
        return None
    return {"candles": candles, "precision": precision, "source": f"Hyperliquid ({hl_coin})"}


def read_optional_mt5_spot(pair_key: str, max_age_sec: float = 60.0) -> Optional[dict[str, Any]]:
    """Read fresh local MT5 broker quote ONLY when TRADINGMCP_MT5_HEARTBEAT_PATH is explicitly set."""
    hb_path = os.environ.get("TRADINGMCP_MT5_HEARTBEAT_PATH", "").strip()
    if not hb_path or not os.path.isfile(hb_path):
        return None
    try:
        with open(hb_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None

    now_ms = time.time() * 1000.0
    target = (pair_key or "").strip().upper()
    for edition, hb in data.items():
        if not isinstance(hb, dict):
            continue
        ts_ms = float(hb.get("symbolQuotesUpdatedTs") or hb.get("receivedTs") or 0)
        if ts_ms <= 0 or (now_ms - ts_ms) > max_age_sec * 1000.0:
            continue
        quotes = hb.get("symbolQuotes")
        if not isinstance(quotes, dict):
            continue
        entry = quotes.get(target)
        if not isinstance(entry, dict):
            continue
        bid = entry.get("bid")
        ask = entry.get("ask")
        if bid is None or ask is None:
            continue
        bid_f, ask_f = float(bid), float(ask)
        if bid_f <= 0 or ask_f < bid_f:
            continue
        return {
            "bid": bid_f,
            "ask": ask_f,
            "mid": (bid_f + ask_f) / 2.0,
            "source": f"MT5:{edition}",
        }
    return None


def back_adjust_futures_rollover(candles: list[dict[str, Any]], precision: int = 2) -> tuple[list[dict[str, Any]], int]:
    """Strip continuous-futures rollover step discontinuities (e.g., GC=F contract roll jumps)."""
    if len(candles) < 10:
        return [dict(b) for b in candles], 0

    bars = [dict(b) for b in candles]
    roll_count = 0

    for i in range(6, len(bars)):
        prev = bars[i - 1]
        cur = bars[i]
        if prev["close"] <= 0 or cur["open"] <= 0:
            continue

        lookback = bars[max(0, i - 16):i]
        ranges = sorted(abs(b["high"] - b["low"]) for b in lookback if abs(b["high"] - b["low"]) > 0)
        med_range = max(prev["close"] * 0.0008, statistics.median(ranges) if ranges else 0.0)
        gap = cur["open"] - prev["close"]
        min_gap_thr = max(med_range * 4.2, prev["close"] * 0.0055)
        if abs(gap) < min_gap_thr:
            continue

        post = bars[i + 1:min(len(bars), i + 5)]
        if len(post) < 2:
            continue
        post_closes = [b["close"] for b in post]
        post_ranges = [abs(b["high"] - b["low"]) for b in post]
        post_med_close = statistics.median(post_closes)
        post_med_range = statistics.median(post_ranges)

        same_dir = (post_med_close - prev["close"]) * gap > 0
        held = same_dir and abs(post_med_close - prev["close"]) >= abs(gap) * 0.68
        quiet_after = post_med_range <= abs(gap) * 0.40
        if held and quiet_after:
            for k in range(i, len(bars)):
                bars[k]["open"] = round(bars[k]["open"] - gap, precision)
                bars[k]["high"] = round(bars[k]["high"] - gap, precision)
                bars[k]["low"] = round(bars[k]["low"] - gap, precision)
                bars[k]["close"] = round(bars[k]["close"] - gap, precision)
            roll_count += 1

    return bars, roll_count


def align_candles_to_spot(
    candles: list[dict[str, Any]],
    ref_spot: float,
    precision: int = 2,
    min_rel_gap: float = 0.0003,
    max_rel_gap: float = 0.045,
) -> tuple[list[dict[str, Any]], float]:
    """Uniformly align OHLC bars to a live Spot reference quote while preserving bar-to-bar moves."""
    if not candles or ref_spot <= 0:
        return [dict(b) for b in candles], 0.0

    last_close = float(candles[-1]["close"])
    if last_close <= 0:
        return [dict(b) for b in candles], 0.0

    offset = float(ref_spot) - last_close
    rel_gap = abs(offset) / float(ref_spot)
    if rel_gap < min_rel_gap or rel_gap > max_rel_gap:
        return [dict(b) for b in candles], 0.0

    shifted: list[dict[str, Any]] = []
    for bar in candles:
        shifted.append({
            **bar,
            "open": max(1e-8, round(bar["open"] + offset, precision)),
            "high": max(1e-8, round(bar["high"] + offset, precision)),
            "low": max(1e-8, round(bar["low"] + offset, precision)),
            "close": max(1e-8, round(bar["close"] + offset, precision)),
        })
    return shifted, round(offset, precision)
