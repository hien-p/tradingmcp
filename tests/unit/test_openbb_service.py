"""Unit tests for OpenBB macro regime and equity fundamentals service."""
from __future__ import annotations

from tradingmcp.core.services import openbb_service


def test_openbb_macro_and_fundamentals_native_and_bridge(monkeypatch):
    mock_quotes = {
        "^VIX": {"symbol": "^VIX", "price": 21.5, "change_pct": 4.2},
        "^VIX3M": {"symbol": "^VIX3M", "price": 20.1, "change_pct": 1.5},
        "^TNX": {"symbol": "^TNX", "price": 4.18, "change_pct": -1.2},
        "^FVX": {"symbol": "^FVX", "price": 3.95, "change_pct": -0.8},
        "^TYX": {"symbol": "^TYX", "price": 4.42, "change_pct": -0.5},
        "DX-Y.NYB": {"symbol": "DX-Y.NYB", "price": 103.5, "change_pct": -0.4},
        "HYG": {"symbol": "HYG", "price": 78.2, "change_pct": 0.2},
        "LQD": {"symbol": "LQD", "price": 108.5, "change_pct": 0.3},
        "^GSPC": {"symbol": "^GSPC", "price": 5980.0, "change_pct": 0.45},
        "GC=F": {"symbol": "GC=F", "price": 3802.0, "change_pct": 0.2},
        "BTC-USD": {"symbol": "BTC-USD", "price": 50800.0, "change_pct": 2.1},
        "NVDA": {"symbol": "NVDA", "price": 132.4, "change_pct": 1.8, "currency": "USD", "exchange": "NMS", "52w_high": 153.0, "52w_low": 75.6},
    }

    monkeypatch.setattr(openbb_service, "get_price", lambda sym: mock_quotes.get(sym, {"symbol": sym, "error": "not found"}))
    monkeypatch.setattr(openbb_service, "fetch_swissquote_spot", lambda *_a, **_kw: {"bid": 3781.8, "ask": 3782.4, "mid": 3782.1, "source": "Swissquote Spot"})
    monkeypatch.setattr(openbb_service, "_fetch_yahoo_quote_summary", lambda sym: {"trailing_pe": 48.2, "market_cap": 3_200_000_000_000})
    monkeypatch.delenv("TRADINGMCP_OPENBB_API_URL", raising=False)

    out = openbb_service.get_openbb_macro_fundamentals("NVDA")
    assert out["ok"] is True
    assert out["source_mode"] == "NATIVE_ZERO_KEY"
    assert out["macro"]["volatility"]["backwardation_stress"] is True
    assert out["macro"]["regime"] == "RISK_OFF_STRESS"
    assert out["macro"]["benchmarks"]["gold_futures_basis_usd"] == 19.9
    assert out["macro"]["benchmarks"]["gold_rates_transmission"] == "TAILWIND"
    assert out["fundamentals"]["symbol"] == "NVDA"
    assert out["fundamentals"]["trailing_pe"] == 48.2

    # Now test optional OpenBB REST bridge merging
    monkeypatch.setenv("TRADINGMCP_OPENBB_API_URL", "http://127.0.0.1:6900")
    monkeypatch.setattr(openbb_service, "_fetch_openbb_rest_fundamentals", lambda base, sym: {"sector": "Technology", "symbol": sym})
    bridged = openbb_service.get_openbb_macro_fundamentals("NVDA")
    assert bridged["source_mode"] == "OPENBB_REST_BRIDGE"
    assert bridged["fundamentals"]["openbb_overview"]["sector"] == "Technology"
