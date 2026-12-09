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
import socket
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
    best: Optional[dict[str, Any]] = None
    best_ts = -1.0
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
        if ts_ms > best_ts:
            best_ts = ts_ms
            best = {
                "bid": bid_f,
                "ask": ask_f,
                "mid": (bid_f + ask_f) / 2.0,
                "source": f"MT5:{edition}",
            }
    return best


_MT5_TIMEFRAMES: dict[str, tuple[str, int]] = {
    "5m": ("M5", 5),
    "15m": ("M15", 15),
    "30m": ("M30", 30),
    "1h": ("H1", 60),
    "4h": ("H4", 240),
    "1d": ("D1", 1440),
    "1wk": ("W1", 10080),
}
_PERIOD_BAR_HOURS: dict[str, int] = {
    "1d": 24,
    "5d": 120,
    "1mo": 24 * 23,
    "3mo": 24 * 66,
    "6mo": 24 * 130,
    "1y": 24 * 252,
    "2y": 24 * 504,
    "5y": 24 * 1260,
}


def _infer_mt5_tz_offset(
    last_bar_ts: int,
    interval: str,
    now_ts: Optional[int] = None,
) -> int:
    """Infer MT5 broker server timezone offset ONLY when market is actively ticking.

    Prevents closed-market gaps (e.g. Saturday morning when Friday close is 9h old)
    from being misinterpreted as a -9h timezone offset shifting Friday bars into Saturday.
    """
    env_tz = os.environ.get("TRADINGMCP_MT5_TZ_OFFSET_SEC", "").strip()
    if env_tz:
        try:
            return int(env_tz)
        except ValueError:
            return 0
    tf_spec = _MT5_TIMEFRAMES.get(interval)
    if interval not in {"5m", "15m", "30m", "1h", "4h"} or not tf_spec:
        return 0
    tf_mins = tf_spec[1]
    ref_now = int(time.time()) if now_ts is None else int(now_ts)
    delta = int(last_bar_ts) - ref_now
    if delta < -2400:
        return 0
    candidate = int(round(delta / 3600.0) * 3600)
    if candidate == 0 or not (-5 * 3600 <= candidate <= 4 * 3600):
        return 0
    if abs(ref_now - (int(last_bar_ts) - candidate)) > max(1800, tf_mins * 60 + 600):
        return 0
    return candidate


def fetch_optional_mt5_bridge_candles(
    pair_key: str,
    interval: str = "5m",
    period: str = "5d",
    precision: Optional[int] = None,
    timeout_sec: float = 4.0,
) -> Optional[dict[str, Any]]:
    """Fetch 0-delay live OHLCV bars from an optional local MT5 TCP bridge when configured."""
    raw_port = os.environ.get("TRADINGMCP_MT5_BRIDGE_PORT", "").strip()
    if not raw_port:
        return None
    try:
        port = int(raw_port)
    except ValueError:
        return None

    token = os.environ.get("TRADINGMCP_MT5_BRIDGE_TOKEN", "").strip()
    if not token:
        token_file = os.environ.get("TRADINGMCP_MT5_BRIDGE_TOKEN_FILE", "").strip()
        if not token_file or not os.path.isfile(token_file):
            return None
        try:
            with open(token_file, "r", encoding="utf-8") as fh:
                token = fh.read().strip()
        except Exception:
            return None
    if not token:
        return None

    host = os.environ.get("TRADINGMCP_MT5_BRIDGE_HOST", "127.0.0.1").strip() or "127.0.0.1"
    label = os.environ.get("TRADINGMCP_MT5_BRIDGE_LABEL", "MT5 Broker").strip() or "MT5 Broker"
    tf_spec = _MT5_TIMEFRAMES.get(interval)
    if not tf_spec:
        return None
    tf_name, tf_mins = tf_spec
    total_mins = _PERIOD_BAR_HOURS.get(period, 120) * 60
    count = max(60, min(600, total_mins // tf_mins))

    payload = json.dumps({
        "id": 1,
        "token": token,
        "method": "copy_rates_from_pos",
        "params": {
            "symbol": (pair_key or "").strip().upper(),
            "timeframe": tf_name,
            "start_pos": 0,
            "count": count,
        },
    }) + "\n"

    resp = None
    for attempt in range(2):
        try:
            with socket.create_connection((host, port), timeout=timeout_sec) as sock:
                sock.settimeout(timeout_sec)
                sock.sendall(payload.encode("utf-8"))
                chunks: list[bytes] = []
                while True:
                    data = sock.recv(65536)
                    if not data:
                        break
                    chunks.append(data)
                    if b"\n" in data:
                        break
            raw_line = b"".join(chunks).split(b"\n", 1)[0].decode("utf-8")
            resp = json.loads(raw_line)
            break
        except Exception:
            if attempt == 0:
                time.sleep(0.15)
            else:
                return None

    if not isinstance(resp, dict) or not resp.get("ok"):
        return None
    rows = resp.get("result")
    if not isinstance(rows, list) or not rows:
        return None

    dedup_raw: dict[int, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        t_raw = row.get("time")
        o, h, l, c = row.get("open"), row.get("high"), row.get("low"), row.get("close")
        if t_raw is None or None in (o, h, l, c):
            continue
        ts = int(t_raw)
        if ts <= 0:
            continue
        vol = row.get("tick_volume") or row.get("real_volume") or 0.0
        dedup_raw[ts] = {
            "time": ts,
            "open": float(o),
            "high": float(h),
            "low": float(l),
            "close": float(c),
            "volume": float(vol),
        }

    ordered = [dedup_raw[t] for t in sorted(dedup_raw)]
    if not ordered:
        return None

    # Normalize broker server local timezone (e.g. UTC+1 / UTC+2 / UTC+3) to true UTC safely
    tz_offset = _infer_mt5_tz_offset(ordered[-1]["time"], interval)

    if precision is not None:
        out_prec = precision
    else:
        ref = ordered[-1]["close"]
        out_prec = 2 if ref >= 100.0 else (3 if ref >= 20.0 else 5)

    candles: list[dict[str, Any]] = []
    for b in ordered:
        candles.append({
            "time": b["time"] - tz_offset,
            "open": round(b["open"], out_prec),
            "high": round(b["high"], out_prec),
            "low": round(b["low"], out_prec),
            "close": round(b["close"], out_prec),
            "volume": round(b["volume"], 2),
        })

    return {
        "candles": candles,
        "precision": out_prec,
        "source": f"{label} (Live OHLCV)",
        "tz_offset_sec": tz_offset,
    }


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
        cur_range = abs(cur["high"] - cur["low"])
        bar_dt = abs(int(cur["time"]) - int(prev["time"]))
        # Ignore sharp intraday news crash candles; rollover steps open with small bar range across boundaries
        if abs(gap) < min_gap_thr or cur_range > abs(gap) * 0.45:
            continue
        if bar_dt < 2700 and abs(gap) < prev["close"] * 0.008:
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
    max_age_sec: Optional[float] = None,
    now_ts: Optional[int] = None,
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

    if max_age_sec is not None:
        ref_now = int(time.time()) if now_ts is None else int(now_ts)
        bar_age = ref_now - int(candles[-1]["time"])
        if bar_age > max_age_sec and rel_gap > 0.005:
            # Feed is delayed during a volatile move; avoid warping history by stale lag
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
