"""Interactive chart data service for TradingMCP Antigravity MCP App.

Fetches Yahoo Finance OHLCV candles, computes technical overlays and oscillators
using pure-Python indicators, attaches smart-money decomposition when requested,
and maps strategy backtest signals onto chart timestamps.
"""
from __future__ import annotations

import asyncio
import json
import urllib.request
from datetime import datetime, timezone
from typing import Any, Optional, Union

from tradingmcp.core.errors import ErrorCode, make_error
from tradingmcp.core.services.backtest_service import (
    _STRATEGY_LABELS,
    run_backtest,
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
from tradingmcp.core.services.yahoo_finance_service import get_price_async
from tradingmcp.core.utils.validators import normalize_yahoo_symbol, yahoo_metal_futures

_UA = "tradingmcp/1.1.0 chart-service"
_YF_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"
_TIMEOUT = 15
_MAX_CHART_BARS = 600

VALID_PERIODS = ("1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y")
VALID_INTERVALS = ("5m", "15m", "30m", "1h", "1d", "1wk")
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
)
DEFAULT_INDICATORS = ("ema20", "ema50", "volume", "rsi")
DEFAULT_WATCHLIST = ["BTC-USD", "XAUUSD", "ETH-USD", "EURUSD=X", "NVDA", "AAPL", "SPY"]


def _precision_for(ref_price: float) -> int:
    val = abs(ref_price)
    if val < 1.0:
        return 6
    if val < 100.0:
        return 4
    return 2


def _round_price(value: Optional[float], precision: int) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), precision)


def _clamp_period_for_interval(period: str, interval: str) -> tuple[str, Optional[str]]:
    """Adjust period when Yahoo Finance caps history for high-frequency bars."""
    if interval in {"5m", "15m", "30m"} and period in {"3mo", "6mo", "1y", "2y", "5y"}:
        return "1mo", f"Yahoo Finance limits {interval} history; adjusted period from {period} to 1mo."
    if interval == "1h" and period == "5y":
        return "2y", "Yahoo Finance limits 1h history; adjusted period from 5y to 2y."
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


def fetch_ohlcv_chart(symbol: str, period: str = "6mo", interval: str = "1d") -> dict[str, Any]:
    """Fetch OHLCV candles and instrument metadata from Yahoo Finance chart API."""
    url = f"{_YF_BASE}/{symbol}?interval={interval}&range={period}&includeAdjustedClose=true"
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
    if interval in {"1d", "1wk"}:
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


def _build_backtest_overlay(
    yahoo_symbol: str,
    strategy: str,
    period: str,
    interval: str,
    candles: list[dict[str, Any]],
) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    strat = strategy.strip().lower()
    if strat not in _STRATEGY_LABELS:
        return None, f"Unknown strategy {strategy!r}; skipped backtest overlay."
    if interval not in {"1d", "1h"}:
        return None, f"Backtest overlays support 1d and 1h intervals (current: {interval}); skipped."

    bt_period = period if period in {"1mo", "3mo", "6mo", "1y", "2y"} else ("1y" if period == "5y" else "3mo")
    if bt_period != period:
        note = f"Strategy backtest ran on {bt_period} ({interval}) to fit backtest window."
    else:
        note = None

    bt = run_backtest(
        yahoo_symbol,
        strat,
        period=bt_period,
        interval=interval,
        include_trade_log=True,
        include_equity_curve=True,
    )
    if "error" in bt:
        return None, f"Backtest skipped: {bt['error']}"

    date_fmt = "%Y-%m-%d %H:%M" if interval == "1h" else "%Y-%m-%d"
    date_to_ts = {
        datetime.fromtimestamp(c["time"], tz=timezone.utc).strftime(date_fmt): c["time"]
        for c in candles
    }
    first_ts = candles[0]["time"]
    last_ts = candles[-1]["time"]

    markers: list[dict[str, Any]] = []
    for trade in bt.get("trade_log") or []:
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

    # Build bar-aligned mark-to-market-like equity curve across visible candles
    trade_exits: list[tuple[int, float]] = []
    for item in bt.get("equity_curve") or []:
        if item.get("date") == "start":
            continue
        ts = _parse_trade_ts(str(item.get("date")), date_to_ts)
        if ts is not None:
            trade_exits.append((ts, float(item["equity"])))
    trade_exits.sort(key=lambda x: x[0])

    equity_series: list[dict[str, Any]] = []
    running = float(bt.get("initial_capital") or 10000.0)
    exit_idx = 0
    for bar in candles:
        while exit_idx < len(trade_exits) and trade_exits[exit_idx][0] <= bar["time"]:
            running = trade_exits[exit_idx][1]
            exit_idx += 1
        equity_series.append({"time": bar["time"], "value": round(running, 2)})

    summary = {
        "strategy": strat,
        "strategy_label": bt.get("strategy_label", _STRATEGY_LABELS[strat]),
        "period": bt.get("period", bt_period),
        "interval": interval,
        "total_trades": bt.get("total_trades", 0),
        "win_rate_pct": bt.get("win_rate_pct", 0.0),
        "total_return_pct": bt.get("total_return_pct", 0.0),
        "buy_and_hold_return_pct": bt.get("buy_and_hold_return_pct", 0.0),
        "sharpe_ratio": bt.get("sharpe_ratio", 0.0),
        "max_drawdown_pct": bt.get("max_drawdown_pct", 0.0),
        "profit_factor": bt.get("profit_factor", 0.0),
    }

    return {
        "summary": summary,
        "markers": markers,
        "equity_curve": equity_series,
    }, note


def get_chart_data(
    symbol: str = "BTC-USD",
    period: str = "6mo",
    interval: str = "1d",
    indicators: Union[str, list[str], tuple[str, ...], None] = "ema20,ema50,volume,rsi",
    strategy: Optional[str] = None,
    exchange: Optional[str] = None,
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

    eff_period, clamp_note = _clamp_period_for_interval(requested_period, eff_interval)
    active_indicators = parse_indicators(indicators)

    yahoo_symbol, display_symbol, metal_note = _resolve_symbol(symbol, exchange)
    notes: list[str] = []
    if metal_note:
        notes.append(metal_note)
    if clamp_note:
        notes.append(clamp_note)

    try:
        fetched = fetch_ohlcv_chart(yahoo_symbol, eff_period, eff_interval)
    except Exception as exc:
        return make_error(
            ErrorCode.UPSTREAM_ERROR,
            str(exc),
            yahoo_symbol=yahoo_symbol,
            retryable=True,
        )

    all_candles = fetched["candles"]
    precision = fetched["precision"]
    meta = fetched["meta"]

    # Compute indicators on the full fetched history first so EMA/SMA warmups are accurate,
    # then slice all aligned series to the latest _MAX_CHART_BARS candles.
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
        backtest_payload, bt_note = _build_backtest_overlay(
            yahoo_symbol,
            active_strategy,
            eff_period,
            eff_interval,
            visible_candles,
        )
        if bt_note:
            notes.append(bt_note)

    last_bar = visible_candles[-1]
    prev_bar = visible_candles[-2] if len(visible_candles) >= 2 else None
    last_close = last_bar["close"]
    ref_prev = prev_bar["close"] if prev_bar else (meta.get("chartPreviousClose") or last_close)
    change = round(last_close - float(ref_prev), precision)
    change_pct = round((change / float(ref_prev)) * 100, 2) if ref_prev else 0.0

    period_high = max(c["high"] for c in visible_candles)
    period_low = min(c["low"] for c in visible_candles)

    return {
        "ok": True,
        "symbol": yahoo_symbol,
        "display_symbol": display_symbol,
        "exchange": meta.get("fullExchangeName") or meta.get("exchangeName") or (exchange or "").upper() or None,
        "currency": meta.get("currency") or "USD",
        "interval": eff_interval,
        "period": eff_period,
        "requested_period": requested_period,
        "precision": precision,
        "active_indicators": active_indicators,
        "active_strategy": active_strategy if backtest_payload else None,
        "notes": notes,
        "meta": {
            "price": last_close,
            "previous_close": round(float(ref_prev), precision),
            "change": change,
            "change_pct": change_pct,
            "high_period": period_high,
            "low_period": period_low,
            "volume_last": last_bar["volume"],
            "market_state": meta.get("marketState") or "UNKNOWN",
            "bar_count": len(visible_candles),
            "as_of_utc": datetime.fromtimestamp(last_bar["time"], tz=timezone.utc).isoformat(),
        },
        "candles": visible_candles,
        "overlays": overlays,
        "oscillators": oscillators,
        "backtest": backtest_payload,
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
    lines = [
        (
            f"{label} | {payload['interval']} / {payload['period']} | "
            f"Close {meta['price']} {payload['currency']} ({sign}{meta['change_pct']}%) | "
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
    if payload.get("notes"):
        lines.append("Notes: " + " ".join(payload["notes"]))
    return "\n".join(lines)


async def get_watchlist_quotes(symbols: Optional[list[str]] = None) -> dict[str, Any]:
    """Fetch compact quotes in parallel for the interactive watchlist bar."""
    targets = [s.strip().upper() for s in (symbols or DEFAULT_WATCHLIST) if s and s.strip()]

    async def _one(raw_sym: str) -> dict[str, Any]:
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
