"""Interactive chart data service for TradingMCP Antigravity MCP App.

Combines public Spot/Perp feeds (Hyperliquid candleSnapshot, Swissquote BBO
interbank spot) with Yahoo Finance OHLCV, continuous-futures rollover repair,
spot basis alignment, pure-Python indicators, smart-money decomposition, and
in-memory strategy backtest overlays.
"""
from __future__ import annotations

import asyncio
import json
import urllib.request
from datetime import datetime, timezone
from typing import Any, Optional, Union

from tradingmcp.core.errors import ErrorCode, make_error
from tradingmcp.core.services.backtest_service import (
    _SMA200_MIN_BARS,
    _SMA200_STRATEGIES,
    _STRATEGY_LABELS,
    _STRATEGY_MAP,
    _apply_costs,
    _build_equity_curve,
    _build_trade_log,
    _buy_and_hold_return,
    _calc_metrics,
)
from tradingmcp.core.services.indicators_calc import (
    calc_bollinger,
    calc_donchian,
    calc_ema,
    calc_macd,
    calc_rsi,
    calc_sma,
    calc_supertrend,
)
from tradingmcp.core.services.proxy_manager import build_opener_with_proxy
from tradingmcp.core.services.smart_money_service import (
    compute_banker_fund_oscillator,
    compute_mcdx,
    compute_smart_money_composite,
    yahoo_symbol_for,
)
from tradingmcp.core.services.cross_source_service import load_lse_dataset
from tradingmcp.core.services.ict_structure_service import detect_ict_structure, normalize_annotations
from tradingmcp.core.services.spot_feed_service import (
    align_candles_to_spot,
    back_adjust_futures_rollover,
    fetch_hyperliquid_candles,
    fetch_optional_mt5_bridge_candles,
    fetch_swissquote_spot,
    read_optional_mt5_spot,
    resolve_crypto_hl_coin,
    resolve_spot_metal_spec,
    resolve_swissquote_fx_pair,
)
from tradingmcp.core.services.yahoo_finance_service import get_price_async
from tradingmcp.core.utils.validators import normalize_yahoo_symbol, yahoo_metal_futures

_UA = "tradingmcp/1.4.0 chart-service"
_YF_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"
_TIMEOUT = 15
_MAX_CHART_BARS = 600

VALID_PERIODS = ("1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y")
VALID_INTERVALS = ("5m", "15m", "30m", "1h", "4h", "1d", "1wk")
VALID_SOURCES = ("auto", "broker", "spot", "hyperliquid", "lse", "yahoo")
VALID_INDICATORS = (
    "ema20",
    "ema50",
    "sma200",
    "bollinger",
    "supertrend",
    "donchian",
    "volume",
    "rsi",
    "macd",
    "smart_money",
    "ict",
    "pd_ote",
    "sessions",
    "macros",
    "auto_setup",
    "brackets",
)
DEFAULT_INDICATORS = ("ema20", "ema50", "volume", "rsi", "ict", "pd_ote", "sessions", "auto_setup")
DEFAULT_WATCHLIST = ["BTC-USD", "XAUUSD", "ETH-USD", "EURUSD=X", "NVDA", "AAPL", "SPY"]


def _precision_for(ref_price: float) -> int:
    val = abs(ref_price)
    if val < 1.0:
        return 6
    if val < 100.0:
        return 4
    return 2


def _clamp_period_for_interval(period: str, interval: str, using_hl: bool = False) -> tuple[str, Optional[str]]:
    """Adjust period when upstream history caps high-frequency bars."""
    if using_hl:
        if interval == "5m" and period in {"3mo", "6mo", "1y", "2y", "5y"}:
            return "1mo", "5m Hyperliquid candles capped to 1mo for fast chart loading."
        if interval in {"15m", "30m"} and period in {"6mo", "1y", "2y", "5y"}:
            return "1mo", f"{interval} candles capped to 1mo."
        if period == "5y":
            return "2y", "Spot candles support up to 2y."
        return period, None

    if interval in {"5m", "15m", "30m"} and period in {"3mo", "6mo", "1y", "2y", "5y"}:
        return "1mo", f"Yahoo Finance limits {interval} history; adjusted period from {period} to 1mo."
    if interval in {"1h", "4h"} and period == "5y":
        return "2y", f"Yahoo Finance limits {interval} history; adjusted period from 5y to 2y."
    if interval == "1wk" and period in {"1d", "5d"}:
        return "3mo", f"Weekly candles require more history; expanded period from {period} to 3mo."
    return period, None


def parse_indicators(indicators: Union[str, list[str], tuple[str, ...], None]) -> list[str]:
    """Normalize indicator selections into a deduplicated canonical list."""
    if indicators is None:
        return list(DEFAULT_INDICATORS)
    if isinstance(indicators, str):
        raw = [part.strip().lower() for part in indicators.split(",") if part.strip()]
    else:
        raw = [str(part).strip().lower() for part in indicators if str(part).strip()]
    if not raw:
        return list(DEFAULT_INDICATORS)
    valid_set = set(VALID_INDICATORS)
    seen: list[str] = []
    for item in raw:
        if item in valid_set and item not in seen:
            seen.append(item)
    return seen


def _resolve_symbol(symbol: str, exchange: Optional[str]) -> tuple[str, str, Optional[str]]:
    raw = (symbol or "BTC-USD").strip().upper() or "BTC-USD"
    metal = yahoo_metal_futures(raw)
    if metal:
        return metal[0], raw, metal[1]
    if exchange:
        resolved = yahoo_symbol_for(raw, exchange)
        return resolved, raw, None
    return normalize_yahoo_symbol(raw), raw, None


def _resample_1h_to_4h(candles: list[dict[str, Any]], precision: int) -> list[dict[str, Any]]:
    buckets: dict[int, dict[str, Any]] = {}
    for bar in candles:
        bucket_ts = (int(bar["time"]) // 14400) * 14400
        existing = buckets.get(bucket_ts)
        if existing is None:
            buckets[bucket_ts] = {
                "time": bucket_ts,
                "open": bar["open"],
                "high": bar["high"],
                "low": bar["low"],
                "close": bar["close"],
                "volume": bar["volume"],
            }
        else:
            existing["high"] = round(max(existing["high"], bar["high"]), precision)
            existing["low"] = round(min(existing["low"], bar["low"]), precision)
            existing["close"] = bar["close"]
            existing["volume"] = round(existing["volume"] + bar["volume"], 4)
    return [buckets[t] for t in sorted(buckets)]


def fetch_ohlcv_chart(symbol: str, period: str = "6mo", interval: str = "1d") -> dict[str, Any]:
    """Fetch OHLCV candles and instrument metadata from Yahoo Finance chart API."""
    yf_interval = "1h" if interval == "4h" else interval
    url = f"{_YF_BASE}/{symbol}?interval={yf_interval}&range={period}&includeAdjustedClose=true"
    req = urllib.request.Request(url, headers={"User-Agent": _UA})

    data = None
    last_err: Optional[Exception] = None
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        last_err = exc

    if data is None:
        try:
            opener = build_opener_with_proxy(_UA)
            with opener.open(url, timeout=_TIMEOUT + 3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch chart data for {symbol}: {exc or last_err}") from exc

    chart = (data or {}).get("chart") or {}
    if chart.get("error"):
        err_obj = chart["error"]
        raise RuntimeError(err_obj.get("description") or str(err_obj))

    results = chart.get("result") or []
    if not results:
        raise RuntimeError(f"No chart data returned for {symbol}")

    result = results[0]
    meta = result.get("meta") or {}
    timestamps = result.get("timestamp") or []
    quote_list = (result.get("indicators") or {}).get("quote") or []
    if not timestamps or not quote_list:
        raise RuntimeError(f"Empty candle series for {symbol}")

    q = quote_list[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    volumes = q.get("volume") or []

    adj = None
    if yf_interval in {"1d", "1wk"}:
        try:
            adj = result["indicators"]["adjclose"][0]["adjclose"]
        except (KeyError, IndexError, TypeError):
            adj = None

    raw_bars: dict[int, dict[str, Any]] = {}
    sample_closes = [c for c in closes if c is not None]
    ref_price = float(meta.get("regularMarketPrice") or (sample_closes[-1] if sample_closes else 100.0))
    precision = _precision_for(ref_price)

    for i, ts in enumerate(timestamps):
        if ts is None or i >= len(opens) or i >= len(highs) or i >= len(lows) or i >= len(closes):
            continue
        o, h, l, c = opens[i], highs[i], lows[i], closes[i]
        if None in (o, h, l, c):
            continue
        v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0
        if adj is not None and i < len(adj) and adj[i] and c:
            factor = float(adj[i]) / float(c)
            o, h, l, c = float(o) * factor, float(h) * factor, float(l) * factor, float(adj[i])
        t_int = int(ts)
        raw_bars[t_int] = {
            "time": t_int,
            "open": round(float(o), precision),
            "high": round(float(h), precision),
            "low": round(float(l), precision),
            "close": round(float(c), precision),
            "volume": float(v or 0),
        }

    candles = [raw_bars[t] for t in sorted(raw_bars)]
    if interval == "4h" and candles:
        candles = _resample_1h_to_4h(candles, precision)
    if not candles:
        raise RuntimeError(f"No valid OHLC bars for {symbol}")

    return {"meta": meta, "candles": candles, "precision": precision}


def _align_series(candles: list[dict[str, Any]], values: list[Optional[float]], precision: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for bar, val in zip(candles, values):
        if val is None:
            continue
        out.append({"time": bar["time"], "value": round(float(val), precision)})
    return out


def _compute_smart_money_payload(candles: list[dict[str, Any]]) -> dict[str, Any]:
    closes = [c["close"] for c in candles]
    times = [c["time"] for c in candles]

    def _scaled_rsi(period: int, floor: float) -> list[Optional[float]]:
        rsi = calc_rsi(closes, period)
        return [
            None if r is None else round(max(0.0, min(20.0, (r - floor) * 1.5)), 2)
            for r in rsi
        ]

    banker_arr = _scaled_rsi(50, 40.0)
    hot_arr = _scaled_rsi(40, 30.0)
    retail_arr = _scaled_rsi(14, 30.0)

    series = []
    for t, b, h, r in zip(times, banker_arr, hot_arr, retail_arr):
        if b is None and h is None and r is None:
            continue
        series.append({
            "time": t,
            "banker": b if b is not None else 0.0,
            "hot_money": h if h is not None else 0.0,
            "retail": r if r is not None else 0.0,
        })

    mcdx = compute_mcdx(candles)
    osc = compute_banker_fund_oscillator(candles)
    composite = compute_smart_money_composite(candles)
    bullish_votes = sum([
        mcdx["signal"] in ("BANKER_ACCUMULATING",),
        osc["state"] in ("BANKER_ENTRY", "ACCUMULATION", "TREND"),
        composite["verdict"] in ("ACCUMULATION", "STRONG_ACCUMULATION"),
    ])
    bearish_votes = sum([
        mcdx["signal"] in ("BANKER_DISTRIBUTING", "RETAIL_ONLY"),
        osc["state"] in ("BANKER_EXIT", "OVERHEATED"),
        composite["verdict"] in ("DISTRIBUTION", "STRONG_DISTRIBUTION"),
    ])
    if bullish_votes >= 2 and bearish_votes == 0:
        consensus = "SMART_MONEY_IN"
    elif bearish_votes >= 2 and bullish_votes == 0:
        consensus = "SMART_MONEY_OUT"
    elif bullish_votes and bearish_votes:
        consensus = "MIXED"
    else:
        consensus = "NEUTRAL"

    return {
        "series": series,
        "summary": {
            "consensus": consensus,
            "composite_score": composite["score"],
            "composite_verdict": composite["verdict"],
            "banker": mcdx["banker"],
            "hot_money": mcdx["hot_money"],
            "retail": mcdx["retail"],
            "mcdx_signal": mcdx["signal"],
            "oscillator": osc["oscillator"],
            "oscillator_state": osc["state"],
        },
    }


def _parse_trade_ts(date_str: str, date_to_ts: dict[str, int]) -> Optional[int]:
    if date_str in date_to_ts:
        return date_to_ts[date_str]
    try:
        dt = datetime.fromisoformat(date_str.replace(" ", "T"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except Exception:
        return None


def _build_backtest_overlay_from_candles(
    strategy: str,
    interval: str,
    all_candles: list[dict[str, Any]],
    visible_candles: list[dict[str, Any]],
) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """Run strategy backtest directly on the rendered candles so Spot/Futures prices match 1:1."""
    strat = strategy.strip().lower()
    if strat not in _STRATEGY_LABELS:
        return None, f"Unknown strategy {strategy!r}; skipped backtest overlay."
    if interval not in {"15m", "30m", "1h", "4h", "1d"}:
        return None, f"Backtest overlays support 15m to 1d intervals (current: {interval}); skipped."

    min_bars = 30 if interval == "1d" else 60
    if len(all_candles) < min_bars:
        return None, f"Backtest skipped: need >= {min_bars} bars (got {len(all_candles)})."
    if strat in _SMA200_STRATEGIES and len(all_candles) < _SMA200_MIN_BARS:
        return None, f"Strategy {strat!r} needs >= {_SMA200_MIN_BARS} bars for SMA200 warmup (got {len(all_candles)})."

    date_fmt = "%Y-%m-%d" if interval == "1d" else "%Y-%m-%d %H:%M"
    bt_candles = [
        {
            "date": datetime.fromtimestamp(c["time"], tz=timezone.utc).strftime(date_fmt),
            "open": c["open"],
            "high": c["high"],
            "low": c["low"],
            "close": c["close"],
            "volume": c["volume"],
        }
        for c in all_candles
    ]
    date_to_ts = {bt_bar["date"]: c["time"] for bt_bar, c in zip(bt_candles, all_candles)}

    initial_capital = 10_000.0
    commission_pct = 0.1
    slippage_pct = 0.05
    raw_trades = _STRATEGY_MAP[strat](bt_candles)
    trades = _apply_costs(raw_trades, commission_pct, slippage_pct)
    ann_map = {"1d": 252, "4h": 252 * 6, "1h": 252 * 24, "30m": 252 * 48, "15m": 252 * 96}
    metrics = _calc_metrics(
        trades,
        initial_capital,
        interval="1d" if interval == "1d" else "1h",
        candles=bt_candles,
        periods_per_year=ann_map.get(interval, 252),
    )
    bnh = _buy_and_hold_return(bt_candles, commission_pct, slippage_pct)
    trade_log = _build_trade_log(trades, initial_capital)
    raw_eq = _build_equity_curve(trades, initial_capital)

    first_ts = visible_candles[0]["time"]
    last_ts = visible_candles[-1]["time"]

    markers: list[dict[str, Any]] = []
    for trade in trade_log:
        entry_ts = _parse_trade_ts(trade["entry_date"], date_to_ts)
        exit_ts = _parse_trade_ts(trade["exit_date"], date_to_ts)
        if entry_ts is not None and first_ts <= entry_ts <= last_ts:
            markers.append({
                "time": entry_ts,
                "position": "belowBar",
                "shape": "arrowUp",
                "color": "#26a69a",
                "text": f"BUY #{trade['trade_no']}",
                "side": "BUY",
                "price": trade["entry_price"],
            })
        if exit_ts is not None and first_ts <= exit_ts <= last_ts:
            ret = float(trade["return_pct"])
            sign = "+" if ret >= 0 else ""
            markers.append({
                "time": exit_ts,
                "position": "aboveBar",
                "shape": "arrowDown",
                "color": "#ef5350" if ret < 0 else "#26a69a",
                "text": f"EXIT {sign}{ret:.1f}%",
                "side": "SELL",
                "price": trade["exit_price"],
                "pnl_pct": ret,
            })

    markers.sort(key=lambda m: (m["time"], 0 if m["side"] == "BUY" else 1))

    trade_exits: list[tuple[int, float]] = []
    for item in raw_eq:
        if item.get("date") == "start":
            continue
        ts = _parse_trade_ts(str(item.get("date")), date_to_ts)
        if ts is not None:
            trade_exits.append((ts, float(item["equity"])))
    trade_exits.sort(key=lambda x: x[0])

    equity_series: list[dict[str, Any]] = []
    running = initial_capital
    exit_idx = 0
    for bar in visible_candles:
        while exit_idx < len(trade_exits) and trade_exits[exit_idx][0] <= bar["time"]:
            running = trade_exits[exit_idx][1]
            exit_idx += 1
        equity_series.append({"time": bar["time"], "value": round(running, 2)})

    summary = {
        "strategy": strat,
        "strategy_label": _STRATEGY_LABELS[strat],
        "period": f"{len(all_candles)} bars",
        "interval": interval,
        "total_trades": metrics.get("total_trades", 0),
        "win_rate_pct": metrics.get("win_rate_pct", 0.0),
        "total_return_pct": metrics.get("total_return_pct", 0.0),
        "buy_and_hold_return_pct": bnh,
        "sharpe_ratio": metrics.get("sharpe_ratio", 0.0),
        "max_drawdown_pct": metrics.get("max_drawdown_pct", 0.0),
        "profit_factor": metrics.get("profit_factor", 0.0),
    }

    return {
        "summary": summary,
        "markers": markers,
        "equity_curve": equity_series,
    }, None


def get_chart_data(
    symbol: str = "BTC-USD",
    period: str = "6mo",
    interval: str = "1d",
    indicators: Union[str, list[str], tuple[str, ...], None] = "ema20,ema50,volume,rsi,ict,pd_ote,sessions,auto_setup",
    strategy: Optional[str] = None,
    exchange: Optional[str] = None,
    source: str = "auto",
    annotations: Optional[Union[str, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Build complete candlestick, indicator, smart-money, and backtest payload."""
    requested_period = (period or "6mo").strip().lower()
    if requested_period not in VALID_PERIODS:
        return make_error(
            ErrorCode.INVALID_PARAMETER,
            f"Invalid period {period!r}.",
            valid_periods=list(VALID_PERIODS),
        )

    eff_interval = (interval or "1d").strip().lower()
    if eff_interval not in VALID_INTERVALS:
        return make_error(
            ErrorCode.INVALID_PARAMETER,
            f"Invalid interval {interval!r}.",
            valid_intervals=list(VALID_INTERVALS),
        )

    eff_source = (source or "auto").strip().lower()
    if eff_source not in VALID_SOURCES:
        return make_error(
            ErrorCode.INVALID_PARAMETER,
            f"Invalid source {source!r}.",
            valid_sources=list(VALID_SOURCES),
        )

    active_indicators = parse_indicators(indicators)
    raw_upper = (symbol or "BTC-USD").strip().upper() or "BTC-USD"
    metal_spec = resolve_spot_metal_spec(raw_upper) if not exchange else None
    crypto_coin = resolve_crypto_hl_coin(raw_upper) if not exchange else None
    fx_sq = resolve_swissquote_fx_pair(raw_upper) if not exchange else None

    yahoo_symbol, display_symbol, metal_note = _resolve_symbol(raw_upper, exchange)
    notes: list[str] = []

    all_candles: list[dict[str, Any]] = []
    precision = 2
    meta: dict[str, Any] = {}
    data_source = "Yahoo Finance"
    out_symbol = yahoo_symbol
    out_exchange: Optional[str] = None
    live_spot_quote: Optional[dict[str, Any]] = None

    # Resolve live Broker / Spot reference quote when source uses Broker/Spot alignment
    if eff_source in {"auto", "broker", "spot"}:
        if metal_spec is not None:
            live_spot_quote = read_optional_mt5_spot(metal_spec.pair_key)
            if live_spot_quote is None and metal_spec.swissquote_pair:
                live_spot_quote = fetch_swissquote_spot(metal_spec.swissquote_pair, metal_spec.precision)
        elif fx_sq is not None:
            sq_pair, sq_prec = fx_sq
            mt5_key = raw_upper.replace("=X", "").replace("/", "")
            live_spot_quote = read_optional_mt5_spot(mt5_key) or fetch_swissquote_spot(sq_pair, sq_prec)

    # 1. Explicit LSE Terminal local dataset
    if eff_source == "lse":
        eff_period = requested_period
        lse_res = load_lse_dataset(raw_upper, interval=eff_interval, period=eff_period)
        if lse_res and len(lse_res["candles"]) >= 10:
            all_candles = lse_res["candles"]
            precision = lse_res["precision"]
            out_symbol = display_symbol
            out_exchange = "LSE"
            data_source = f"LSE Terminal ({lse_res['dataset_file']})"
            notes.append(
                f"Historical LSE Terminal CSV ({lse_res['total_rows']} rows, latest bar {lse_res['as_of_utc']}, age {lse_res['age_hours']}h)."
            )
        else:
            return make_error(
                ErrorCode.NO_DATA,
                f"No LSE Terminal CSV dataset found for {raw_upper!r}. Set TRADINGMCP_LSE_DATA_DIR or switch Feed to Auto (Broker/Spot).",
            )

    # 1b. Priority 1: Live MT5 Broker 0-delay OHLCV when local bridge env is configured
    if not all_candles and eff_source in {"auto", "broker", "spot"} and (metal_spec is not None or fx_sq is not None):
        mt5_pair = metal_spec.pair_key if metal_spec is not None else raw_upper.replace("=X", "").replace("/", "")
        mt5_prec = metal_spec.precision if metal_spec is not None else (fx_sq[1] if fx_sq is not None else None)
        mt5_res = fetch_optional_mt5_bridge_candles(
            mt5_pair,
            interval=eff_interval,
            period=requested_period,
            precision=mt5_prec,
        )
        if mt5_res and len(mt5_res["candles"]) >= 10:
            eff_period = requested_period
            all_candles = mt5_res["candles"]
            precision = mt5_res["precision"]
            out_symbol = display_symbol
            out_exchange = "BROKER"
            data_source = mt5_res["source"]

    # 1c. Priority 2: 0-delay live Hyperliquid Spot-aligned candles for Spot metals when no MT5 bridge
    if (
        not all_candles
        and eff_source in {"auto", "broker", "spot"}
        and metal_spec is not None
        and eff_interval in {"5m", "15m", "30m", "1h", "4h", "1d"}
        and requested_period in {"1d", "5d", "1mo", "3mo", "6mo"}
    ):
        hl_p, hl_note = _clamp_period_for_interval(requested_period, eff_interval, using_hl=True)
        hl_res = fetch_hyperliquid_candles(
            metal_spec.hl_coin,
            interval=eff_interval,
            period=hl_p,
            precision=metal_spec.precision,
        )
        if hl_res and len(hl_res["candles"]) >= 10:
            eff_period = hl_p
            if hl_note:
                notes.append(hl_note)
            all_candles = hl_res["candles"]
            precision = hl_res["precision"]
            out_symbol = display_symbol
            out_exchange = "SPOT"
            if live_spot_quote:
                all_candles, offset = align_candles_to_spot(
                    all_candles,
                    live_spot_quote["mid"],
                    precision,
                    max_rel_gap=0.02,
                )
                data_source = f"Spot-Aligned Live ({live_spot_quote['source']})"
                if abs(offset) > 0:
                    notes.append(
                        f"0-delay {metal_spec.hl_coin} aligned by {offset:+.{precision}f} USD to match {live_spot_quote['source']}."
                    )
            else:
                data_source = hl_res["source"]

    # 2. Explicit Hyperliquid perp/spot candles (strictly opt-in via source='hyperliquid')
    if not all_candles and eff_source == "hyperliquid":
        hl_target = metal_spec.hl_coin if metal_spec else crypto_coin
        if not hl_target:
            return make_error(
                ErrorCode.NO_DATA,
                f"Symbol {raw_upper!r} is not mapped on Hyperliquid. Switch Feed to Auto (Broker/Spot) or Yahoo Finance.",
            )
        eff_period, clamp_note = _clamp_period_for_interval(requested_period, eff_interval, using_hl=True)
        hl_res = fetch_hyperliquid_candles(
            hl_target,
            interval=eff_interval,
            period=eff_period,
            precision=metal_spec.precision if metal_spec else None,
        )
        if not hl_res or len(hl_res["candles"]) < 5:
            return make_error(
                ErrorCode.UPSTREAM_ERROR,
                f"Hyperliquid returned no candles for {hl_target!r}.",
                retryable=True,
            )
        if clamp_note:
            notes.append(clamp_note)
        all_candles = hl_res["candles"]
        precision = hl_res["precision"]
        out_symbol = display_symbol if metal_spec else yahoo_symbol
        out_exchange = "HYPERLIQUID"
        data_source = hl_res["source"]

    # 3. Yahoo Finance OHLCV + Broker/Spot rollover & basis alignment (or explicit Yahoo)
    if not all_candles:
        eff_period, clamp_note = _clamp_period_for_interval(requested_period, eff_interval, using_hl=False)
        if clamp_note:
            notes.append(clamp_note)
        try:
            fetched = fetch_ohlcv_chart(yahoo_symbol, eff_period, eff_interval)
        except Exception as exc:
            # Fallback to Hyperliquid only if Yahoo failed and symbol has a Hyperliquid feed
            hl_fallback = metal_spec.hl_coin if metal_spec else crypto_coin
            if hl_fallback and eff_source in {"auto", "broker", "spot"}:
                hl_p, hl_note = _clamp_period_for_interval(requested_period, eff_interval, using_hl=True)
                hl_res = fetch_hyperliquid_candles(
                    hl_fallback,
                    interval=eff_interval,
                    period=hl_p,
                    precision=metal_spec.precision if metal_spec else None,
                )
                if hl_res and len(hl_res["candles"]) >= 5:
                    eff_period = hl_p
                    if hl_note:
                        notes.append(hl_note)
                    all_candles = hl_res["candles"]
                    precision = hl_res["precision"]
                    out_symbol = display_symbol if metal_spec else yahoo_symbol
                    out_exchange = "SPOT" if metal_spec else "HYPERLIQUID"
                    data_source = hl_res["source"]
            if not all_candles:
                return make_error(
                    ErrorCode.UPSTREAM_ERROR,
                    str(exc),
                    yahoo_symbol=yahoo_symbol,
                    retryable=True,
                )
        else:
            all_candles = fetched["candles"]
            precision = fetched["precision"]
            meta = fetched["meta"]
            out_exchange = meta.get("fullExchangeName") or meta.get("exchangeName") or (exchange or "").upper() or None

            # Repair continuous-futures rollover steps (`GC=F`, `SI=F`, etc.)
            if yahoo_symbol.endswith("=F"):
                all_candles, roll_count = back_adjust_futures_rollover(all_candles, precision)
                if roll_count > 0:
                    notes.append(f"Back-adjusted {roll_count} futures contract rollover step(s).")

            # Align spot metals or FX to live Broker / Swissquote Spot when in auto/broker/spot mode
            stale_limit = 360.0 if eff_interval in {"5m", "15m", "30m"} else None
            if metal_spec is not None and eff_source in {"auto", "broker", "spot"}:
                if live_spot_quote:
                    all_candles, offset = align_candles_to_spot(
                        all_candles,
                        live_spot_quote["mid"],
                        precision,
                        max_age_sec=stale_limit,
                    )
                    out_symbol = display_symbol
                    out_exchange = "SPOT"
                    data_source = f"Broker Spot-Aligned ({live_spot_quote['source']})"
                    if abs(offset) > 0:
                        notes.append(
                            f"Aligned {yahoo_symbol} by {offset:+.{precision}f} USD to match {live_spot_quote['source']}."
                        )
                    elif abs(float(live_spot_quote["mid"]) - float(all_candles[-1]["close"])) / float(live_spot_quote["mid"]) > 0.005:
                        notes.append(
                            f"{yahoo_symbol} feed is delayed vs live {live_spot_quote['source']} ({live_spot_quote['mid']:.{precision}f}); switch to Live Broker or Hyperliquid."
                        )
                elif metal_note:
                    notes.append(metal_note)
            elif fx_sq is not None and eff_source in {"auto", "broker", "spot"} and live_spot_quote:
                all_candles, offset = align_candles_to_spot(
                    all_candles,
                    live_spot_quote["mid"],
                    precision,
                    min_rel_gap=0.0002,
                    max_age_sec=stale_limit,
                )
                if abs(offset) > 0:
                    data_source = f"Broker Spot-Aligned ({live_spot_quote['source']})"
            elif metal_note:
                notes.append(metal_note)

    closes = [c["close"] for c in all_candles]
    highs = [c["high"] for c in all_candles]
    lows = [c["low"] for c in all_candles]

    visible_candles = all_candles[-_MAX_CHART_BARS:]
    min_visible_time = visible_candles[0]["time"]

    def _clip(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [pt for pt in series if pt["time"] >= min_visible_time]

    overlays: dict[str, Any] = {}
    if "ema20" in active_indicators:
        overlays["ema20"] = _clip(_align_series(all_candles, calc_ema(closes, 20), precision))
    if "ema50" in active_indicators:
        overlays["ema50"] = _clip(_align_series(all_candles, calc_ema(closes, 50), precision))
    if "sma200" in active_indicators:
        overlays["sma200"] = _clip(_align_series(all_candles, calc_sma(closes, 200), precision))
    if "bollinger" in active_indicators:
        bb = calc_bollinger(closes, 20, 2.0)
        overlays["bollinger"] = {
            "upper": _clip(_align_series(all_candles, bb["upper"], precision)),
            "middle": _clip(_align_series(all_candles, bb["middle"], precision)),
            "lower": _clip(_align_series(all_candles, bb["lower"], precision)),
        }
    if "supertrend" in active_indicators:
        st = calc_supertrend(highs, lows, closes, atr_period=10, multiplier=3.0)
        st_pts: list[dict[str, Any]] = []
        for bar, d, u, l in zip(all_candles, st["direction"], st["upper"], st["lower"]):
            if bar["time"] < min_visible_time or d is None:
                continue
            val = l if d == 1 else u
            if val is not None:
                st_pts.append({
                    "time": bar["time"],
                    "value": round(float(val), precision),
                    "direction": int(d),
                })
        overlays["supertrend"] = st_pts
    if "donchian" in active_indicators:
        dc = calc_donchian(highs, lows, 20)
        overlays["donchian"] = {
            "upper": _clip(_align_series(all_candles, dc["upper"], precision)),
            "lower": _clip(_align_series(all_candles, dc["lower"], precision)),
        }

    oscillators: dict[str, Any] = {}
    if "rsi" in active_indicators:
        oscillators["rsi"] = _clip(_align_series(all_candles, calc_rsi(closes, 14), 2))
    if "macd" in active_indicators:
        macd = calc_macd(closes)
        macd_pts: list[dict[str, Any]] = []
        for bar, m_val, s_val, h_val in zip(all_candles, macd["macd"], macd["signal"], macd["histogram"]):
            if bar["time"] < min_visible_time or m_val is None:
                continue
            macd_pts.append({
                "time": bar["time"],
                "macd": round(float(m_val), precision),
                "signal": round(float(s_val), precision) if s_val is not None else None,
                "histogram": round(float(h_val), precision) if h_val is not None else None,
            })
        oscillators["macd"] = macd_pts
    if "smart_money" in active_indicators:
        sm = _compute_smart_money_payload(all_candles)
        sm["series"] = _clip(sm["series"])
        oscillators["smart_money"] = sm

    backtest_payload = None
    active_strategy = strategy.strip().lower() if strategy and strategy.strip() else None
    if active_strategy:
        backtest_payload, bt_note = _build_backtest_overlay_from_candles(
            active_strategy,
            eff_interval,
            all_candles,
            visible_candles,
        )
        if bt_note:
            notes.append(bt_note)

    last_bar = visible_candles[-1]
    last_close = last_bar["close"]
    if eff_interval in {"1d", "1wk"}:
        prev_bar = visible_candles[-2] if len(visible_candles) >= 2 else None
        ref_prev = prev_bar["close"] if prev_bar else (meta.get("chartPreviousClose") or last_close)
    else:
        target_ts = last_bar["time"] - 86400
        earlier = [b for b in all_candles if b["time"] <= target_ts]
        ref_prev = earlier[-1]["close"] if earlier else visible_candles[0]["open"]

    change = round(last_close - float(ref_prev), precision)
    change_pct = round((change / float(ref_prev)) * 100, 2) if ref_prev else 0.0

    period_high = max(c["high"] for c in visible_candles)
    period_low = min(c["low"] for c in visible_candles)

    meta_out: dict[str, Any] = {
        "price": last_close,
        "previous_close": round(float(ref_prev), precision),
        "change": change,
        "change_pct": change_pct,
        "high_period": period_high,
        "low_period": period_low,
        "volume_last": last_bar["volume"],
        "market_state": meta.get("marketState") or ("LIVE" if out_exchange in {"SPOT", "HYPERLIQUID"} else "UNKNOWN"),
        "bar_count": len(visible_candles),
        "as_of_utc": datetime.fromtimestamp(last_bar["time"], tz=timezone.utc).isoformat(),
    }
    if live_spot_quote and "bid" in live_spot_quote and "ask" in live_spot_quote:
        meta_out["bid"] = round(float(live_spot_quote["bid"]), precision)
        meta_out["ask"] = round(float(live_spot_quote["ask"]), precision)

    full_ict = detect_ict_structure(all_candles, precision=precision, interval=eff_interval)
    five_questions = full_ict.get("five_questions")
    ict_payload = full_ict if any(k in active_indicators for k in ("ict", "pd_ote", "sessions", "macros", "auto_setup", "brackets")) else None
    agent_annotations = normalize_annotations(annotations)

    return {
        "ok": True,
        "symbol": out_symbol,
        "display_symbol": display_symbol,
        "exchange": out_exchange,
        "currency": meta.get("currency") or "USD",
        "data_source": data_source,
        "source_mode": eff_source,
        "interval": eff_interval,
        "period": eff_period,
        "requested_period": requested_period,
        "precision": precision,
        "active_indicators": active_indicators,
        "active_strategy": active_strategy if backtest_payload else None,
        "notes": notes,
        "meta": meta_out,
        "candles": visible_candles,
        "overlays": overlays,
        "oscillators": oscillators,
        "backtest": backtest_payload,
        "ict_structure": ict_payload,
        "five_questions": five_questions,
        "agent_annotations": agent_annotations,
    }


def format_chart_summary(payload: dict[str, Any]) -> str:
    """Format a concise text summary for the LLM without dumping raw OHLC arrays."""
    if not payload.get("ok"):
        err = payload.get("error") or {}
        msg = err.get("message") if isinstance(err, dict) else str(err)
        return f"Chart error: {msg}"

    meta = payload["meta"]
    sym = payload["display_symbol"]
    ysym = payload["symbol"]
    label = sym if sym == ysym else f"{sym} ({ysym})"
    sign = "+" if meta["change"] >= 0 else ""
    src = payload.get("data_source") or "Yahoo Finance"
    bid_ask = f" (Bid {meta['bid']} / Ask {meta['ask']})" if "bid" in meta and "ask" in meta else ""
    lines = [
        (
            f"{label} | {payload['interval']} / {payload['period']} | {src} | "
            f"Close {meta['price']} {payload['currency']}{bid_ask} ({sign}{meta['change_pct']}%) | "
            f"{meta['bar_count']} bars"
        ),
        f"Range: Low {meta['low_period']} to High {meta['high_period']} | Market: {meta['market_state']}",
        f"Indicators: {', '.join(payload.get('active_indicators') or [])}",
    ]
    osc = payload.get("oscillators") or {}
    if osc.get("rsi"):
        lines.append(f"RSI(14): {osc['rsi'][-1]['value']}")
    if osc.get("smart_money"):
        sm_sum = osc["smart_money"]["summary"]
        lines.append(
            f"Smart Money: {sm_sum['consensus']} (Composite {sm_sum['composite_score']}/100, "
            f"Banker {sm_sum['banker']}, Retail {sm_sum['retail']})"
        )
    if payload.get("backtest"):
        bt = payload["backtest"]["summary"]
        lines.append(
            f"Backtest ({bt['strategy']}): Return {bt['total_return_pct']}% vs B&H {bt['buy_and_hold_return_pct']}% | "
            f"Win {bt['win_rate_pct']}% | Sharpe {bt['sharpe_ratio']} | Max DD {bt['max_drawdown_pct']}%"
        )
    if payload.get("five_questions"):
        fq = payload["five_questions"]
        lines.append(f"5Q Structure: {fq['what_just_happened']} | {fq['whos_in_control']} | Levels: {fq['what_levels_matter']}")
    if payload.get("notes"):
        lines.append("Notes: " + " ".join(payload["notes"]))
    return "\n".join(lines)


async def get_watchlist_quotes(symbols: Optional[list[str]] = None) -> dict[str, Any]:
    """Fetch compact quotes in parallel for the interactive watchlist bar."""
    targets = [s.strip().upper() for s in (symbols or DEFAULT_WATCHLIST) if s and s.strip()]

    async def _one(raw_sym: str) -> dict[str, Any]:
        metal = resolve_spot_metal_spec(raw_sym)
        if metal is not None:
            mt5_q = read_optional_mt5_spot(metal.pair_key)
            sq = await asyncio.to_thread(fetch_swissquote_spot, metal.swissquote_pair, metal.precision) if (mt5_q is None and metal.swissquote_pair) else None
            hl_daily = await asyncio.to_thread(fetch_hyperliquid_candles, metal.hl_coin, "1d", "5d", metal.precision)
            price = (
                mt5_q["mid"]
                if mt5_q is not None
                else (sq["mid"] if sq else (hl_daily["candles"][-1]["close"] if hl_daily and hl_daily["candles"] else None))
            )
            chg_pct = None
            if hl_daily and len(hl_daily["candles"]) >= 2 and price is not None:
                prev_c = hl_daily["candles"][-2]["close"]
                if prev_c and abs(price - prev_c) / prev_c < 0.2:
                    chg_pct = round((price - prev_c) / prev_c * 100.0, 2)
            if chg_pct is None and price is not None:
                yf_q = await get_price_async(normalize_yahoo_symbol(raw_sym))
                if yf_q.get("change_pct") is not None:
                    chg_pct = float(yf_q["change_pct"])
            if price is not None:
                return {
                    "display_symbol": raw_sym,
                    "symbol": raw_sym,
                    "price": price,
                    "change_pct": chg_pct if chg_pct is not None else 0.0,
                    "currency": "USD",
                }

        fx_sq = resolve_swissquote_fx_pair(raw_sym)
        if fx_sq is not None:
            sq_pair, sq_prec = fx_sq
            mt5_key = raw_sym.replace("=X", "").replace("/", "")
            mt5_q = read_optional_mt5_spot(mt5_key)
            sq = mt5_q or await asyncio.to_thread(fetch_swissquote_spot, sq_pair, sq_prec)
            yf = await get_price_async(normalize_yahoo_symbol(raw_sym))
            if sq is not None:
                prev_c = yf.get("previous_close")
                chg_pct = round((sq["mid"] - float(prev_c)) / float(prev_c) * 100.0, 2) if prev_c else yf.get("change_pct", 0.0)
                return {
                    "display_symbol": raw_sym,
                    "symbol": raw_sym,
                    "price": sq["mid"],
                    "change_pct": chg_pct,
                    "currency": yf.get("currency", "USD"),
                }

        ysym = normalize_yahoo_symbol(raw_sym)
        quote = await get_price_async(ysym)
        if "error" in quote:
            return {"display_symbol": raw_sym, "symbol": ysym, "error": quote["error"]}
        return {
            "display_symbol": raw_sym,
            "symbol": quote.get("symbol", ysym),
            "price": quote.get("price"),
            "change_pct": quote.get("change_pct"),
            "currency": quote.get("currency", "USD"),
        }

    quotes = await asyncio.gather(*(_one(s) for s in targets))
    return {"quotes": list(quotes), "timestamp": datetime.now(timezone.utc).isoformat()}
