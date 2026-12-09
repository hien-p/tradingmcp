"""US Congress Stock Disclosures Service via Capitol API.

Connects to https://api.capitol.crnicholson.com (or a self-hosted
crnicholson/capitol-api instance via TRADINGMCP_CAPITOL_API_URL) to fetch
official US House Periodic Transaction Reports (PTRs) and summarize net flow.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any, Optional

from tradingmcp.core.errors import ErrorCode, make_error
from tradingmcp.core.services.proxy_manager import build_opener_with_proxy

_UA = "tradingmcp/1.2.0 capitol-api"
_DEFAULT_CAPITOL_BASE = "https://api.capitol.crnicholson.com"
_TIMEOUT = 8.0


def _capitol_base_url() -> str:
    return os.environ.get("TRADINGMCP_CAPITOL_API_URL", _DEFAULT_CAPITOL_BASE).strip().rstrip("/") or _DEFAULT_CAPITOL_BASE


def _http_get_json(url: str, timeout: float = _TIMEOUT) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        opener = build_opener_with_proxy(_UA)
        with opener.open(req, timeout=timeout + 2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))


def _reporting_lag_days(trade_date: Optional[str], filing_date: Optional[str]) -> Optional[int]:
    if not trade_date or not filing_date:
        return None
    try:
        t_dt = date.fromisoformat(str(trade_date)[:10])
        f_dt = date.fromisoformat(str(filing_date)[:10])
        return max(0, (f_dt - t_dt).days)
    except Exception:
        return None


def get_congress_trades(
    ticker: Optional[str] = None,
    person: Optional[str] = None,
    party: Optional[str] = None,
    state: Optional[str] = None,
    category: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 20,
    recent: Optional[int] = None,
) -> dict[str, Any]:
    """Query Congressional stock trades from Capitol API and summarize net flow."""
    base = _capitol_base_url()
    params: dict[str, str] = {}

    if ticker and ticker.strip():
        params["ticker"] = ticker.strip().upper()
    if person and person.strip():
        params["person"] = person.strip()
    if party and party.strip():
        params["party"] = party.strip()
    if state and state.strip():
        params["state"] = state.strip().upper()
    if category and category.strip():
        params["category"] = category.strip().lower()
    if date_from and date_from.strip():
        params["from"] = date_from.strip()
    if date_to and date_to.strip():
        params["to"] = date_to.strip()

    if recent is not None:
        params["recent"] = str(max(1, min(100, int(recent))))
    else:
        params["limit"] = str(max(1, min(100, int(limit))))

    trades_url = f"{base}/api/trades?{urllib.parse.urlencode(params)}"
    try:
        raw = _http_get_json(trades_url, timeout=_TIMEOUT)
    except Exception as exc:
        return make_error(
            ErrorCode.UPSTREAM_ERROR,
            f"Capitol API request failed ({trades_url}): {exc}",
            retryable=True,
        )

    raw_trades = raw.get("trades") if isinstance(raw, dict) else raw
    if not isinstance(raw_trades, list):
        return make_error(
            ErrorCode.UPSTREAM_ERROR,
            "Unexpected Capitol API response format.",
        )

    status_info: Optional[dict[str, Any]] = None
    try:
        status_raw = _http_get_json(f"{base}/api/status", timeout=3.0)
        if isinstance(status_raw, dict):
            status_info = {
                "total_cached_trades": status_raw.get("totalTrades"),
                "cache_last_updated": status_raw.get("cacheLastUpdated"),
                "cache_years": status_raw.get("cacheYears"),
            }
    except Exception:
        status_info = None

    normalized: list[dict[str, Any]] = []
    buy_count = 0
    sell_count = 0
    est_min_total = 0
    est_max_total = 0
    ticker_counts: Counter[str] = Counter()

    for item in raw_trades:
        if not isinstance(item, dict):
            continue
        asset = item.get("asset") or {}
        tx = item.get("transaction") or {}
        filing = item.get("filing") or {}
        member = item.get("person") or {}

        cat = str(tx.get("category") or "").lower().strip()
        if cat == "buy":
            buy_count += 1
        elif cat == "sell":
            sell_count += 1

        amt_min = int(tx.get("amountMin") or 0)
        amt_max = int(tx.get("amountMax") or 0)
        est_min_total += amt_min
        est_max_total += amt_max

        tk = str(asset.get("ticker") or "").upper().strip() or None
        if tk:
            ticker_counts[tk] += 1

        t_date = tx.get("tradeDate")
        f_date = tx.get("filingDate")
        normalized.append({
            "id": item.get("id"),
            "ticker": tk,
            "asset_name": asset.get("name"),
            "asset_type": asset.get("typeDescription") or asset.get("type"),
            "person": member.get("name"),
            "party": member.get("party"),
            "state": member.get("state"),
            "owner": item.get("owner"),
            "category": cat or None,
            "description": tx.get("description"),
            "amount": tx.get("amount"),
            "amount_min": amt_min,
            "amount_max": amt_max,
            "trade_date": t_date,
            "filing_date": f_date,
            "reporting_lag_days": _reporting_lag_days(t_date, f_date),
            "price": tx.get("price"),
            "pdf_url": filing.get("pdfUrl"),
        })

    if buy_count > sell_count:
        net_bias = "NET_BUYING"
    elif sell_count > buy_count:
        net_bias = "NET_SELLING"
    else:
        net_bias = "BALANCED"

    return {
        "ok": True,
        "source": "Capitol API (US House PTR Disclosures)",
        "api_base": base,
        "total_matching": raw.get("total", len(normalized)) if isinstance(raw, dict) else len(normalized),
        "returned": len(normalized),
        "summary": {
            "buy_count": buy_count,
            "sell_count": sell_count,
            "net_bias": net_bias,
            "est_min_usd": est_min_total,
            "est_max_usd": est_max_total,
            "top_tickers": [{"ticker": k, "count": v} for k, v in ticker_counts.most_common(5)],
        },
        "cache_status": status_info,
        "trades": normalized,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
