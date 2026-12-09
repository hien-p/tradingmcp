"""Unit tests for the interactive chart service (no network calls)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from tradingmcp.core.services import chart_service


def _synthetic_candles(n: int = 240, step_sec: int = 86400) -> list[dict]:
    start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
    bars = []
    price = 100.0
    for i in range(n):
        wave = ((i % 20) - 10) * 0.45
        open_p = round(price, 2)
        close_p = round(max(10.0, price + wave + 0.25), 2)
        high_p = round(max(open_p, close_p) + 1.5, 2)
        low_p = round(min(open_p, close_p) - 1.5, 2)
        bars.append({
            "time": start + i * step_sec,
            "open": open_p,
            "high": high_p,
            "low": low_p,
            "close": close_p,
            "volume": 1_000_000 + i * 5_000,
        })
        price = close_p
    return bars


def test_get_chart_data_all_overlays_and_backtest(monkeypatch):
    bars = _synthetic_candles(240, 86400)
    bt_candles = [
        {
            "date": datetime.fromtimestamp(b["time"], tz=timezone.utc).strftime("%Y-%m-%d"),
            "open": b["open"],
            "high": b["high"],
            "low": b["low"],
            "close": b["close"],
            "volume": b["volume"],
        }
        for b in bars
    ]

    monkeypatch.setattr(
        chart_service,
        "fetch_ohlcv_chart",
        lambda symbol, period="6mo", interval="1d": {
            "meta": {"regularMarketPrice": bars[-1]["close"], "currency": "USD", "exchangeName": "CCC", "marketState": "REGULAR"},
            "candles": bars,
            "precision": 2,
        },
    )
    monkeypatch.setattr(
        "tradingmcp.core.services.backtest_service._fetch_ohlcv",
        lambda symbol, period, interval="1d": bt_candles,
    )

    out = chart_service.get_chart_data(
        symbol="BTC-USD",
        period="1y",
        interval="1d",
        indicators="ema20,ema50,sma200,bollinger,supertrend,donchian,volume,rsi,macd,smart_money",
        strategy="supertrend",
    )
    assert out["ok"] is True
    assert out["symbol"] == "BTC-USD"
    assert len(out["candles"]) == 240
    for key in ("ema20", "ema50", "sma200", "bollinger", "supertrend", "donchian"):
        assert key in out["overlays"]
    assert "rsi" in out["oscillators"]
    assert "macd" in out["oscillators"]
    assert "smart_money" in out["oscillators"]
    assert out["oscillators"]["smart_money"]["summary"]["consensus"] in {
        "SMART_MONEY_IN", "SMART_MONEY_OUT", "MIXED", "NEUTRAL",
    }
    assert out["backtest"] is not None
    assert out["backtest"]["summary"]["strategy"] == "supertrend"
    assert len(out["backtest"]["equity_curve"]) == 240
    assert isinstance(out["backtest"]["markers"], list)

    summary = chart_service.format_chart_summary(out)
    assert "BTC-USD" in summary
    assert "Backtest (supertrend)" in summary


def test_spot_metal_maps_to_futures_and_adds_note(monkeypatch):
    bars = _synthetic_candles(80, 86400)
    seen = {}

    def fake_fetch(symbol, period="6mo", interval="1d"):
        seen["symbol"] = symbol
        return {
            "meta": {"regularMarketPrice": bars[-1]["close"], "currency": "USD", "exchangeName": "CMX"},
            "candles": bars,
            "precision": 2,
        }

    monkeypatch.setattr(chart_service, "fetch_ohlcv_chart", fake_fetch)
    out = chart_service.get_chart_data(symbol="XAUUSD", period="3mo", interval="1d")
    assert out["ok"] is True
    assert seen["symbol"] == "GC=F"
    assert out["display_symbol"] == "XAUUSD"
    assert out["symbol"] == "GC=F"
    assert any("futures GC=F" in n for n in out["notes"])


def test_interval_period_clamping_and_exchange_suffix(monkeypatch):
    bars = _synthetic_candles(60, 900)
    seen = {}

    def fake_fetch(symbol, period="6mo", interval="1d"):
        seen["symbol"] = symbol
        seen["period"] = period
        seen["interval"] = interval
        return {
            "meta": {"regularMarketPrice": bars[-1]["close"], "currency": "EGP", "exchangeName": "CAI"},
            "candles": bars,
            "precision": 2,
        }

    monkeypatch.setattr(chart_service, "fetch_ohlcv_chart", fake_fetch)
    out = chart_service.get_chart_data(
        symbol="COMI",
        exchange="EGX",
        period="1y",
        interval="15m",
        strategy="rsi",
    )
    assert out["ok"] is True
    assert seen == {"symbol": "COMI.CA", "period": "1mo", "interval": "15m"}
    assert any("adjusted period from 1y to 1mo" in n for n in out["notes"])
    assert any("Backtest overlays support 1d and 1h" in n for n in out["notes"])
    assert out["backtest"] is None


def test_invalid_parameters_and_upstream_errors(monkeypatch):
    bad_period = chart_service.get_chart_data(symbol="AAPL", period="99y")
    assert "error" in bad_period

    bad_interval = chart_service.get_chart_data(symbol="AAPL", interval="2m")
    assert "error" in bad_interval

    def boom(*_args, **_kwargs):
        raise RuntimeError("Yahoo 404")

    monkeypatch.setattr(chart_service, "fetch_ohlcv_chart", boom)
    failed = chart_service.get_chart_data(symbol="INVALID999")
    assert "error" in failed
    assert "Yahoo 404" in failed["error"]["message"]
