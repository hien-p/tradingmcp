"""Unit tests for TradingMCP Antigravity MCP App integration."""
from __future__ import annotations

import asyncio

from mcp.types import CallToolResult

from tradingmcp import server
from tradingmcp.core.services import chart_service


def test_chart_resource_is_registered_and_self_contained():
    resources = asyncio.run(server.mcp.list_resources())
    chart_res = next((r for r in resources if str(r.uri) == server.CHART_APP_URI), None)
    assert chart_res is not None
    assert chart_res.mimeType == "text/html;profile=mcp-app"
    assert chart_res.meta == {"ui": {"prefersBorder": False}}

    html = server.trading_chart_app_html()
    assert html.startswith("<!doctype html>") or "<html" in html.lower()
    assert len(html.encode("utf-8")) < 10 * 1024 * 1024
    # Must be self-contained (no external CDN scripts)
    assert "https://unpkg.com" not in html
    assert "https://cdn." not in html


def test_chart_tool_metadata_and_entrypoints():
    tools = asyncio.run(server.mcp.list_tools())
    by_name = {t.name: t for t in tools}

    chart_tool = by_name["trading_chart"]
    assert chart_tool.meta is not None
    assert chart_tool.meta["ui"]["resourceUri"] == server.CHART_APP_URI
    entrypoints = chart_tool.meta["com.google.antigravity/ui"]["entrypoints"]
    types = {e["type"] for e in entrypoints}
    assert types == {"aux_pane", "global"}

    app_loader = by_name["app_chart_data"]
    assert app_loader.meta == {"ui": {"visibility": ["app"]}}

    wl_loader = by_name["app_watchlist_quotes"]
    assert wl_loader.meta == {"ui": {"visibility": ["app"]}}


def test_trading_chart_works_with_empty_args(monkeypatch):
    fake_payload = {
        "ok": True,
        "symbol": "BTC-USD",
        "display_symbol": "BTC-USD",
        "exchange": "CCC",
        "currency": "USD",
        "interval": "1d",
        "period": "6mo",
        "requested_period": "6mo",
        "precision": 2,
        "active_indicators": ["ema20", "ema50", "volume", "rsi"],
        "active_strategy": None,
        "notes": [],
        "meta": {
            "price": 98500.0,
            "previous_close": 97000.0,
            "change": 1500.0,
            "change_pct": 1.55,
            "high_period": 102000.0,
            "low_period": 65000.0,
            "volume_last": 123456.0,
            "market_state": "REGULAR",
            "bar_count": 10,
            "as_of_utc": "2026-12-09T00:00:00+00:00",
        },
        "candles": [{"time": 1760000000 + i * 86400, "open": 97000.0, "high": 99000.0, "low": 96500.0, "close": 98500.0, "volume": 1000.0} for i in range(10)],
        "overlays": {},
        "oscillators": {},
        "backtest": None,
    }
    monkeypatch.setattr(server, "get_chart_data", lambda **_kwargs: fake_payload)

    res = asyncio.run(server.mcp._tool_manager.get_tool("trading_chart").fn())
    assert isinstance(res, CallToolResult)
    assert res.isError is False
    assert res.structuredContent["symbol"] == "BTC-USD"
    assert "BTC-USD" in res.content[0].text
