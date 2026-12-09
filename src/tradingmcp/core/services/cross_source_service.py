"""Cross-source price reconciliation and LSE Terminal dataset reader.

Compares live quotes across optional local broker feeds (MT5 heartbeats,
Propr live marks, Hyperliquid WS fast tape), public Spot feeds (Swissquote
BBO, Hyperliquid candleSnapshot), Yahoo Finance, and local LSE Terminal CSVs.
All local file readers are strictly opt-in via environment variables so public
deployments never depend on local workstation files.
"""
from __future__ import annotations

import csv
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from tradingmcp.core.services.spot_feed_service import (
    fetch_hyperliquid_candles,
    fetch_swissquote_spot,
    resolve_crypto_hl_coin,
    resolve_spot_metal_spec,
    resolve_swissquote_fx_pair,
)
from tradingmcp.core.services.yahoo_finance_service import get_price
from tradingmcp.core.utils.validators import normalize_yahoo_symbol

_LSE_SYMBOL_CANDIDATES: dict[str, list[str]] = {
    "XAUUSD": ["OANDA_XAUUSD_M15_1Y.csv", "XAU_USD_15M.csv", "XAU_USD_1H.csv", "GOLD.csv"],
    "GC=F": ["OANDA_XAUUSD_M15_1Y.csv", "GOLD.csv", "XAU_USD_15M.csv"],
    "XAGUSD": ["SILVER.csv"],
    "SI=F": ["SILVER.csv"],
    "BTC-USD": ["BTCUSDT_15M.csv", "BTCUSDT_1H.csv", "BTCUSD.csv"],
    "BTC": ["BTCUSDT_15M.csv", "BTCUSDT_1H.csv", "BTCUSD.csv"],
    "EURUSD": ["EURUSD.csv"],
    "EURUSD=X": ["EURUSD.csv"],
    "USDJPY": ["USDJPY.csv"],
    "USDJPY=X": ["USDJPY.csv"],
    "AUDUSD": ["AUD_USD_1H.csv"],
    "AUDUSD=X": ["AUD_USD_1H.csv"],
    "USDCAD": ["USD_CAD_1H.csv"],
    "USDCAD=X": ["USD_CAD_1H.csv"],
    "GBPJPY": ["GBP_JPY_15M.csv", "GBP_JPY_1H.csv"],
    "GBPJPY=X": ["GBP_JPY_15M.csv", "GBP_JPY_1H.csv"],
    "AUDJPY": ["AUD_JPY_1H.csv"],
    "NZDJPY": ["NZD_JPY_1H.csv"],
    "SP500": ["SPX500.csv"],
    "^GSPC": ["SPX500.csv"],
    "NAS100": ["NAS100.csv"],
    "^NDX": ["NAS100.csv"],
    "QQQ": ["QQQ_1H.csv"],
    "AAPL": ["AAPL.csv"],
}

_INTERVAL_SECONDS: dict[str, int] = {
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
    "1wk": 604800,
}

_PERIOD_LOOKBACK_SEC: dict[str, int] = {
    "1d": 86400,
    "5d": 5 * 86400,
    "1mo": 30 * 86400,
    "3mo": 90 * 86400,
    "6mo": 180 * 86400,
    "1y": 365 * 86400,
    "2y": 730 * 86400,
    "5y": 5 * 365 * 86400,
}


def _canonical_pair_key(raw_symbol: str) -> str:
    raw = (raw_symbol or "").strip().upper()
    bare = raw.split(":", 1)[1] if ":" in raw else raw
    metal = resolve_spot_metal_spec(bare)
    if metal:
        return metal.pair_key
    if bare.endswith("=X"):
        return bare[:-2].replace("/", "").replace("-", "")
    if bare.endswith("-USD"):
        return bare[:-4]
    return bare.replace("/", "")


def _precision_for(val: float) -> int:
    av = abs(val)
    if av < 1.0:
        return 6
    if av < 100.0:
        return 4
    return 2


def read_all_mt5_broker_quotes(pair_key: str) -> list[dict[str, Any]]:
    """Read quotes across all editions in TRADINGMCP_MT5_HEARTBEAT_PATH."""
    hb_path = os.environ.get("TRADINGMCP_MT5_HEARTBEAT_PATH", "").strip()
    if not hb_path or not os.path.isfile(hb_path):
        return []
    try:
        with open(hb_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []

    now_ms = time.time() * 1000.0
    target = (pair_key or "").strip().upper()
    out: list[dict[str, Any]] = []
    for edition, hb in data.items():
        if not isinstance(hb, dict):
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
        ts_ms = float(hb.get("symbolQuotesUpdatedTs") or hb.get("receivedTs") or 0)
        age_sec = round(max(0.0, (now_ms - ts_ms) / 1000.0), 1) if ts_ms > 0 else None
        fresh = age_sec is not None and age_sec <= 60.0
        prec = _precision_for(bid_f)
        out.append({
            "source": f"MT5 Broker ({edition})",
            "kind": "BROKER_LIVE",
            "bid": round(bid_f, prec),
            "ask": round(ask_f, prec),
            "price": round((bid_f + ask_f) / 2.0, prec),
            "spread_points": entry.get("spreadPoints"),
            "m15_close": entry.get("m15Close"),
            "age_sec": age_sec,
            "fresh": fresh,
        })
    out.sort(key=lambda r: (0 if r["fresh"] else 1, r["age_sec"] if r["age_sec"] is not None else 1e9))
    return out


def read_propr_mark(raw_symbol: str) -> Optional[dict[str, Any]]:
    """Read live mark from TRADINGMCP_PROPR_STATE_PATH if configured."""
    state_path = os.environ.get("TRADINGMCP_PROPR_STATE_PATH", "").strip()
    if not state_path or not os.path.isfile(state_path):
        return None
    try:
        with open(state_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None

    marks = data.get("marksByAsset")
    if not isinstance(marks, dict):
        return None

    pair_key = _canonical_pair_key(raw_symbol)
    metal = resolve_spot_metal_spec(raw_symbol)
    hl_coin = metal.hl_coin if metal else resolve_crypto_hl_coin(raw_symbol)
    candidates = [k for k in (hl_coin, pair_key, f"xyz:{pair_key}") if k]

    price_val: Optional[float] = None
    matched_key: Optional[str] = None
    for k in candidates:
        if k in marks and marks[k] is not None:
            try:
                v = float(marks[k])
                if v > 0:
                    price_val = v
                    matched_key = k
                    break
            except (TypeError, ValueError):
                continue
    if price_val is None:
        return None

    age_sec: Optional[float] = None
    updated_str = str(data.get("updatedAt") or data.get("generatedAt") or "").strip()
    if updated_str:
        try:
            dt = datetime.fromisoformat(updated_str.replace("Z", "+00:00"))
            age_sec = round(max(0.0, time.time() - dt.timestamp()), 1)
        except Exception:
            age_sec = None

    prec = _precision_for(price_val)
    return {
        "source": f"Propr Marks ({matched_key})",
        "kind": "BROKER_MARK",
        "price": round(price_val, prec),
        "age_sec": age_sec,
        "fresh": age_sec is None or age_sec <= 180.0,
    }


def read_fast_tape_mark(raw_symbol: str) -> Optional[dict[str, Any]]:
    """Read live mark from TRADINGMCP_FAST_TAPE_PATH if configured."""
    tape_path = os.environ.get("TRADINGMCP_FAST_TAPE_PATH", "").strip()
    if not tape_path or not os.path.isfile(tape_path):
        return None
    try:
        with open(tape_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None

    coins = data.get("coins")
    if not isinstance(coins, dict):
        return None

    pair_key = _canonical_pair_key(raw_symbol)
    metal = resolve_spot_metal_spec(raw_symbol)
    hl_coin = metal.hl_coin if metal else resolve_crypto_hl_coin(raw_symbol)
    candidates = [k for k in (hl_coin, pair_key, f"xyz:{pair_key}") if k]

    now_ms = time.time() * 1000.0
    for k in candidates:
        entry = coins.get(k)
        if not isinstance(entry, dict):
            continue
        mid = entry.get("midPrice")
        if mid is None:
            continue
        mid_f = float(mid)
        if mid_f <= 0:
            continue
        ts_ms = float(entry.get("lastEventTs") or entry.get("bookTs") or data.get("generatedAtMs") or 0)
        age_sec = round(max(0.0, (now_ms - ts_ms) / 1000.0), 1) if ts_ms > 0 else None
        prec = _precision_for(mid_f)
        return {
            "source": f"Hyperliquid WS Tape ({k})",
            "kind": "FAST_TAPE",
            "price": round(mid_f, prec),
            "age_sec": age_sec,
            "fresh": age_sec is not None and age_sec <= 60.0,
        }
    return None


def _resolve_lse_data_dir() -> Optional[Path]:
    env_dir = os.environ.get("TRADINGMCP_LSE_DATA_DIR", "").strip()
    if env_dir:
        p = Path(env_dir).expanduser()
        return p if p.is_dir() else None
    default_dir = Path.home() / ".config" / "lse-terminal" / "data"
    return default_dir if default_dir.is_dir() else None


def _find_lse_csv(raw_symbol: str, interval: Optional[str] = None) -> Optional[Path]:
    data_dir = _resolve_lse_data_dir()
    if data_dir is None:
        return None

    upper = (raw_symbol or "").strip().upper()
    bare = upper.split(":", 1)[1] if ":" in upper else upper
    pair_key = _canonical_pair_key(bare)

    candidates: list[str] = []
    if pair_key == "XAUUSD" and interval == "5m":
        for fast_m1 in ("XAUUSD_M1_WEEKLY.csv", "OANDA_XAUUSD_M1_TO_TODAY.csv", "XAU_USD_1M.csv"):
            candidates.append(fast_m1)
    for key in (upper, bare, pair_key):
        for fname in _LSE_SYMBOL_CANDIDATES.get(key, []):
            if fname not in candidates:
                candidates.append(fname)
    for generic in (f"{bare}.csv", f"{pair_key}.csv", f"{pair_key}_1H.csv", f"{pair_key}_15M.csv"):
        if generic not in candidates:
            candidates.append(generic)

    for fname in candidates:
        fp = data_dir / fname
        if fp.is_file():
            return fp
    return None


def _parse_lse_csv_rows(fp: Path, max_tail_bars: int = 8000) -> list[dict[str, Any]]:
    from collections import deque
    rows: deque[dict[str, Any]] = deque(maxlen=max_tail_bars if max_tail_bars else None)
    with open(fp, "r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if not header:
            return []
        for parts in reader:
            if len(parts) < 5:
                continue
            try:
                ts_raw = float(parts[0])
                ts = int(ts_raw // 1000) if ts_raw > 1e12 else int(ts_raw)
                o = float(parts[1])
                h = float(parts[2])
                l = float(parts[3])
                c = float(parts[4])
                v = float(parts[5]) if len(parts) > 5 and parts[5] else 0.0
            except (TypeError, ValueError):
                continue
            if ts <= 0 or o <= 0 or h <= 0 or l <= 0 or c <= 0:
                continue
            rows.append({"time": ts, "open": o, "high": h, "low": l, "close": c, "volume": v})
    return list(rows)


def _resample_bars(bars: list[dict[str, Any]], bucket_sec: int, precision: int) -> list[dict[str, Any]]:
    if bucket_sec <= 0 or len(bars) < 2:
        return bars
    diffs = sorted(bars[i]["time"] - bars[i - 1]["time"] for i in range(1, min(len(bars), 50)) if bars[i]["time"] > bars[i - 1]["time"])
    native_sec = diffs[len(diffs) // 2] if diffs else 0
    if native_sec >= bucket_sec:
        return [
            {
                "time": b["time"],
                "open": round(b["open"], precision),
                "high": round(b["high"], precision),
                "low": round(b["low"], precision),
                "close": round(b["close"], precision),
                "volume": round(b["volume"], 4),
            }
            for b in bars
        ]
    buckets: dict[int, dict[str, Any]] = {}
    for b in bars:
        bt = (int(b["time"]) // bucket_sec) * bucket_sec
        cur = buckets.get(bt)
        if cur is None:
            buckets[bt] = {
                "time": bt,
                "open": round(b["open"], precision),
                "high": round(b["high"], precision),
                "low": round(b["low"], precision),
                "close": round(b["close"], precision),
                "volume": round(b["volume"], 4),
            }
        else:
            cur["high"] = round(max(cur["high"], b["high"]), precision)
            cur["low"] = round(min(cur["low"], b["low"]), precision)
            cur["close"] = round(b["close"], precision)
            cur["volume"] = round(cur["volume"] + b["volume"], 4)
    return [buckets[t] for t in sorted(buckets)]


def load_lse_dataset(symbol: str, interval: str = "15m", period: str = "1mo") -> Optional[dict[str, Any]]:
    """Load and resample historical candles from a local LSE Terminal CSV dataset."""
    fp = _find_lse_csv(symbol, interval=interval)
    if fp is None:
        return None
    raw = _parse_lse_csv_rows(fp)
    if not raw:
        return None

    precision = _precision_for(raw[-1]["close"])
    bucket_sec = _INTERVAL_SECONDS.get(interval, 900)
    resampled = _resample_bars(raw, bucket_sec, precision)

    lookback = _PERIOD_LOOKBACK_SEC.get(period)
    if lookback and resampled:
        cutoff = resampled[-1]["time"] - lookback
        sliced = [b for b in resampled if b["time"] >= cutoff]
        if len(sliced) >= 10:
            resampled = sliced

    last_ts = resampled[-1]["time"]
    age_hours = round(max(0.0, (time.time() - last_ts) / 3600.0), 2)
    return {
        "candles": resampled,
        "precision": precision,
        "dataset_file": fp.name,
        "total_rows": len(raw),
        "as_of_utc": datetime.fromtimestamp(last_ts, tz=timezone.utc).isoformat(),
        "age_hours": age_hours,
    }


def peek_lse_latest(symbol: str) -> Optional[dict[str, Any]]:
    """Return latest bar metadata from the matching local LSE Terminal CSV."""
    fp = _find_lse_csv(symbol)
    if fp is None:
        return None
    raw = _parse_lse_csv_rows(fp, max_tail_bars=10)
    if not raw:
        return None
    last = raw[-1]
    prec = _precision_for(last["close"])
    age_sec = round(max(0.0, time.time() - last["time"]), 1)
    return {
        "source": f"LSE Terminal ({fp.name})",
        "kind": "LSE_HISTORICAL",
        "price": round(last["close"], prec),
        "age_sec": age_sec,
        "as_of_utc": datetime.fromtimestamp(last["time"], tz=timezone.utc).isoformat(),
        "fresh": False,
    }


def audit_cross_source_prices(symbol: str = "XAUUSD") -> dict[str, Any]:
    """Reconcile quotes across brokers, public Spot feeds, Yahoo Finance, and LSE Terminal."""
    raw = (symbol or "XAUUSD").strip().upper() or "XAUUSD"
    pair_key = _canonical_pair_key(raw)
    metal = resolve_spot_metal_spec(raw)
    hl_coin = metal.hl_coin if metal else resolve_crypto_hl_coin(raw)
    fx_sq = resolve_swissquote_fx_pair(raw)
    yahoo_sym = normalize_yahoo_symbol(raw)

    rows: list[dict[str, Any]] = []

    # Local feeds (fast filesystem reads)
    rows.extend(read_all_mt5_broker_quotes(pair_key))
    tape = read_fast_tape_mark(raw)
    if tape:
        rows.append(tape)
    propr = read_propr_mark(raw)
    if propr:
        rows.append(propr)
    lse = peek_lse_latest(raw)
    if lse:
        rows.append(lse)

    # Public network feeds in parallel
    def _get_sq() -> Optional[dict[str, Any]]:
        if metal and metal.swissquote_pair:
            sq = fetch_swissquote_spot(metal.swissquote_pair, metal.precision)
            if sq:
                return {"source": "Swissquote Spot", "kind": "PUBLIC_SPOT", "price": sq["mid"], "bid": sq["bid"], "ask": sq["ask"], "age_sec": 0.0, "fresh": True}
        elif fx_sq:
            sq = fetch_swissquote_spot(fx_sq[0], fx_sq[1])
            if sq:
                return {"source": "Swissquote Spot", "kind": "PUBLIC_SPOT", "price": sq["mid"], "bid": sq["bid"], "ask": sq["ask"], "age_sec": 0.0, "fresh": True}
        return None

    def _get_hl() -> Optional[dict[str, Any]]:
        if not hl_coin:
            return None
        hl = fetch_hyperliquid_candles(hl_coin, interval="5m", period="1d", precision=metal.precision if metal else None)
        if not hl or not hl["candles"]:
            return None
        last = hl["candles"][-1]
        age_s = round(max(0.0, time.time() - last["time"]), 1)
        return {"source": f"Hyperliquid ({hl_coin})", "kind": "PUBLIC_PERP", "price": last["close"], "age_sec": age_s, "fresh": age_s <= 600.0}

    def _get_yf() -> Optional[dict[str, Any]]:
        q = get_price(yahoo_sym)
        if "error" in q or q.get("price") is None:
            return None
        return {
            "source": f"Yahoo Finance ({yahoo_sym})",
            "kind": "YAHOO_FEED",
            "price": float(q["price"]),
            "age_sec": None,
            "fresh": not bool(q.get("quote_stale")),
        }

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_sq = pool.submit(_get_sq)
        f_hl = pool.submit(_get_hl)
        f_yf = pool.submit(_get_yf)
        for fut in (f_sq, f_hl, f_yf):
            try:
                item = fut.result(timeout=8.0)
                if item:
                    rows.append(item)
            except Exception:
                continue

    if not rows:
        return {
            "ok": False,
            "symbol": raw,
            "error": f"No price sources returned data for {raw!r}.",
            "sources": [],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # Authoritative live reference priority
    priority = {"BROKER_LIVE": 0, "FAST_TAPE": 1, "PUBLIC_SPOT": 2, "BROKER_MARK": 3, "PUBLIC_PERP": 4, "YAHOO_FEED": 5, "LSE_HISTORICAL": 6}
    fresh_candidates = [r for r in rows if r.get("fresh") and r.get("kind") != "LSE_HISTORICAL"]
    pool_ref = fresh_candidates if fresh_candidates else rows
    ref_row = min(pool_ref, key=lambda r: (priority.get(r["kind"], 99), r.get("age_sec") if r.get("age_sec") is not None else 999.0))
    ref_price = float(ref_row["price"])
    prec = _precision_for(ref_price)

    live_bps_list: list[float] = []
    for r in rows:
        p = float(r["price"])
        delta_abs = round(p - ref_price, prec)
        delta_bps = round(((p - ref_price) / ref_price) * 10_000.0, 2) if ref_price else 0.0
        r["delta_abs"] = delta_abs
        r["delta_bps"] = delta_bps

        if r["kind"] == "LSE_HISTORICAL" or (r["kind"] == "BROKER_LIVE" and not r["fresh"]):
            r["status"] = "STALE_HISTORICAL"
        elif abs(delta_bps) <= 15.0:
            r["status"] = "MATCH"
            if r.get("fresh"):
                live_bps_list.append(abs(delta_bps))
        else:
            r["status"] = "BASIS_OFFSET"
            if r.get("fresh"):
                live_bps_list.append(abs(delta_bps))

    max_live_spread_bps = round(max(live_bps_list), 2) if live_bps_list else 0.0
    notes: list[str] = []
    if metal and any(r["kind"] == "YAHOO_FEED" and r["status"] == "BASIS_OFFSET" for r in rows):
        notes.append(f"Yahoo Finance quotes futures {metal.yahoo_futures}, which carries a basis offset relative to live Spot {raw}.")
    if any(r["kind"] == "LSE_HISTORICAL" for r in rows):
        notes.append("LSE Terminal CSV files are archived historical series for backtesting, not real-time tick feeds.")

    return {
        "ok": True,
        "symbol": raw,
        "pair_key": pair_key,
        "reference_source": ref_row["source"],
        "reference_price": round(ref_price, prec),
        "max_live_spread_bps": max_live_spread_bps,
        "source_count": len(rows),
        "sources": rows,
        "notes": notes,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
