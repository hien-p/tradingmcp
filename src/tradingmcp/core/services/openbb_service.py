"""OpenBB-compatible Macro, Rates, Volatility, and Equity Fundamentals Service.

Supports an optional local or self-hosted OpenBB Platform REST API via
TRADINGMCP_OPENBB_API_URL, while defaulting to zero-key public feeds (CBOE VIX,
Treasury yields, DXY, HYG/LQD credit, Spot vs Futures Gold basis, and equity
quote metadata) so it works out of the box without API keys.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Optional

from tradingmcp.core.services.proxy_manager import build_opener_with_proxy
from tradingmcp.core.services.spot_feed_service import fetch_swissquote_spot
from tradingmcp.core.services.yahoo_finance_service import get_price

_UA = "tradingmcp/1.2.0 openbb-macro"

_MACRO_SYMBOLS: dict[str, str] = {
    "vix": "^VIX",
    "vix3m": "^VIX3M",
    "us10y": "^TNX",
    "us5y": "^FVX",
    "us30y": "^TYX",
    "dxy": "DX-Y.NYB",
    "hyg": "HYG",
    "lqd": "LQD",
    "sp500": "^GSPC",
    "gold_futures": "GC=F",
    "btc": "BTC-USD",
}


def _safe_openbb_url(raw_url: str) -> Optional[str]:
    trimmed = (raw_url or "").strip()
    if not trimmed:
        return None
    try:
        parsed = urllib.parse.urlparse(trimmed)
    except Exception:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return trimmed.rstrip("/")


def _fetch_openbb_rest_fundamentals(base_url: str, symbol: str) -> Optional[dict[str, Any]]:
    """Query an optional OpenBB Platform REST server for equity overview."""
    url = f"{base_url}/api/v1/equity/fundamental/overview?symbol={urllib.parse.quote(symbol)}"
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        results = payload.get("results") if isinstance(payload, dict) else payload
        if isinstance(results, list) and results:
            return results[0]
        if isinstance(results, dict) and results:
            return results
    except Exception:
        return None
    return None


def _fetch_yahoo_quote_summary(symbol: str) -> Optional[dict[str, Any]]:
    """Best-effort fundamental metrics from Yahoo quoteSummary (degrades cleanly if crumb-gated)."""
    url = (
        f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/"
        f"{urllib.parse.quote(symbol)}?modules=summaryDetail,defaultKeyStatistics,financialData"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    data = None
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        try:
            opener = build_opener_with_proxy("Mozilla/5.0")
            with opener.open(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

    try:
        res = (data or {})["quoteSummary"]["result"][0]
    except Exception:
        return None

    def _raw(section: str, key: str) -> Any:
        val = (res.get(section) or {}).get(key)
        if isinstance(val, dict):
            return val.get("raw")
        return val

    return {
        "market_cap": _raw("summaryDetail", "marketCap"),
        "trailing_pe": _raw("summaryDetail", "trailingPE"),
        "forward_pe": _raw("summaryDetail", "forwardPE"),
        "beta": _raw("summaryDetail", "beta"),
        "dividend_yield": _raw("summaryDetail", "dividendYield"),
        "profit_margins": _raw("financialData", "profitMargins"),
        "revenue_growth": _raw("financialData", "revenueGrowth"),
        "target_mean_price": _raw("financialData", "targetMeanPrice"),
        "recommendation_key": _raw("financialData", "recommendationKey"),
        "short_ratio": _raw("defaultKeyStatistics", "shortRatio"),
    }


def get_openbb_macro_fundamentals(symbol: Optional[str] = None) -> dict[str, Any]:
    """Build cross-asset macro regime plus optional equity fundamentals."""
    quotes: dict[str, dict[str, Any]] = {}
    gold_spot: Optional[dict[str, Any]] = None
    openbb_base = _safe_openbb_url(os.environ.get("TRADINGMCP_OPENBB_API_URL", ""))
    openbb_fund: Optional[dict[str, Any]] = None
    yf_summary: Optional[dict[str, Any]] = None
    eq_quote: Optional[dict[str, Any]] = None

    clean_sym = symbol.strip().upper() if symbol and symbol.strip() else None

    with ThreadPoolExecutor(max_workers=10) as pool:
        macro_futs = {key: pool.submit(get_price, ysym) for key, ysym in _MACRO_SYMBOLS.items()}
        sq_fut = pool.submit(fetch_swissquote_spot, "XAU/USD", 2)
        eq_fut = pool.submit(get_price, clean_sym) if clean_sym else None
        sum_fut = pool.submit(_fetch_yahoo_quote_summary, clean_sym) if clean_sym else None
        obb_fut = pool.submit(_fetch_openbb_rest_fundamentals, openbb_base, clean_sym) if (clean_sym and openbb_base) else None

        for key, fut in macro_futs.items():
            try:
                res = fut.result(timeout=7.0)
                if res and "error" not in res:
                    quotes[key] = res
            except Exception:
                continue

        try:
            gold_spot = sq_fut.result(timeout=5.0)
        except Exception:
            gold_spot = None

        if eq_fut is not None:
            try:
                eq_quote = eq_fut.result(timeout=7.0)
            except Exception:
                eq_quote = None
        if sum_fut is not None:
            try:
                yf_summary = sum_fut.result(timeout=5.0)
            except Exception:
                yf_summary = None
        if obb_fut is not None:
            try:
                openbb_fund = obb_fut.result(timeout=5.0)
            except Exception:
                openbb_fund = None

    def _val(key: str, field: str = "price") -> Optional[float]:
        q = quotes.get(key)
        if not q or q.get(field) is None:
            return None
        return float(q[field])

    vix = _val("vix")
    vix3m = _val("vix3m")
    vix_ratio = round(vix / vix3m, 3) if (vix and vix3m) else None
    vix_backwardation = bool(vix_ratio is not None and vix_ratio > 1.0)

    hyg = _val("hyg")
    lqd = _val("lqd")
    hyg_lqd_ratio = round(hyg / lqd, 4) if (hyg and lqd) else None

    us10y = _val("us10y")
    us10y_chg = _val("us10y", "change_pct")
    dxy = _val("dxy")
    dxy_chg = _val("dxy", "change_pct")

    if us10y_chg is not None and dxy_chg is not None:
        if us10y_chg < -0.25 and dxy_chg < -0.1:
            gold_tx = "TAILWIND"
        elif us10y_chg > 0.25 and dxy_chg > 0.1:
            gold_tx = "HEADWIND"
        else:
            gold_tx = "NEUTRAL"
    else:
        gold_tx = "UNKNOWN"

    gold_fut = _val("gold_futures")
    gold_spot_mid = float(gold_spot["mid"]) if gold_spot else None
    gold_basis = round(gold_fut - gold_spot_mid, 2) if (gold_fut and gold_spot_mid) else None

    if vix_backwardation or (vix is not None and vix >= 25.0):
        regime = "RISK_OFF_STRESS"
    elif vix is not None and vix <= 16.0 and not vix_backwardation:
        regime = "RISK_ON_CALM"
    else:
        regime = "BALANCED"

    macro_out = {
        "regime": regime,
        "volatility": {
            "vix": vix,
            "vix3m": vix3m,
            "vix_term_ratio": vix_ratio,
            "backwardation_stress": vix_backwardation,
        },
        "rates_and_dollar": {
            "us5y": _val("us5y"),
            "us10y": us10y,
            "us10y_change_pct": us10y_chg,
            "us30y": _val("us30y"),
            "dxy": dxy,
            "dxy_change_pct": dxy_chg,
        },
        "credit": {
            "hyg": hyg,
            "lqd": lqd,
            "hyg_lqd_ratio": hyg_lqd_ratio,
        },
        "benchmarks": {
            "sp500": _val("sp500"),
            "sp500_change_pct": _val("sp500", "change_pct"),
            "btc_usd": _val("btc"),
            "gold_spot_usd": gold_spot_mid,
            "gold_futures_gc_usd": gold_fut,
            "gold_futures_basis_usd": gold_basis,
            "gold_rates_transmission": gold_tx,
        },
    }

    fundamentals_out: Optional[dict[str, Any]] = None
    if clean_sym:
        fundamentals_out = {
            "symbol": clean_sym,
            "price": eq_quote.get("price") if eq_quote and "error" not in eq_quote else None,
            "change_pct": eq_quote.get("change_pct") if eq_quote and "error" not in eq_quote else None,
            "currency": eq_quote.get("currency") if eq_quote else None,
            "exchange": eq_quote.get("exchange") if eq_quote else None,
            "52w_high": eq_quote.get("52w_high") if eq_quote else None,
            "52w_low": eq_quote.get("52w_low") if eq_quote else None,
        }
        if yf_summary:
            fundamentals_out.update({k: v for k, v in yf_summary.items() if v is not None})
        if openbb_fund:
            fundamentals_out["openbb_overview"] = openbb_fund

    source_mode = "OPENBB_REST_BRIDGE" if openbb_fund else "NATIVE_ZERO_KEY"
    return {
        "ok": True,
        "source_mode": source_mode,
        "openbb_bridge_configured": bool(openbb_base),
        "macro": macro_out,
        "fundamentals": fundamentals_out,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
