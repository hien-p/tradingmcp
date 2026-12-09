"""Unit tests for the interactive chart service (no network calls)."""
from __future__ import annotations

from datetime import datetime, timezone

from tradingmcp.core.services import chart_service


def _synthetic_candles(n: int = 240, step_sec: int = 86400, base: float = 100.0) -> list[dict]:
    start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
    bars = []
    price = base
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

    monkeypatch.setattr(chart_service, "fetch_hyperliquid_candles", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "fetch_swissquote_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "read_optional_mt5_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        chart_service,
        "fetch_ohlcv_chart",
        lambda symbol, period="6mo", interval="1d": {
            "meta": {"regularMarketPrice": bars[-1]["close"], "currency": "USD", "exchangeName": "CCC", "marketState": "REGULAR"},
            "candles": bars,
            "precision": 2,
        },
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


def test_spot_metal_auto_aligns_yahoo_to_broker_and_hyperliquid_is_optional(monkeypatch):
    hl_bars = _synthetic_candles(120, 300, base=3775.0)
    yf_bars = _synthetic_candles(120, 300, base=3800.0)
    monkeypatch.setattr(
        chart_service,
        "read_optional_mt5_spot",
        lambda *_a, **_kw: {"bid": 3781.9, "ask": 3782.3, "mid": 3782.1, "source": "MT5:uzo-live"},
    )
    monkeypatch.setattr(chart_service, "fetch_swissquote_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        chart_service,
        "fetch_hyperliquid_candles",
        lambda *_a, **_kw: {"candles": hl_bars, "precision": 2, "source": "Hyperliquid (xyz:GOLD)"},
    )
    monkeypatch.setattr(
        chart_service,
        "fetch_ohlcv_chart",
        lambda symbol, period="6mo", interval="1d": {
            "meta": {"regularMarketPrice": yf_bars[-1]["close"], "currency": "USD", "exchangeName": "CMX"},
            "candles": yf_bars,
            "precision": 2,
        },
    )

    # Auto/Broker aligns Yahoo futures to live MT5 broker Spot without forcing Hyperliquid
    auto_out = chart_service.get_chart_data(symbol="XAUUSD", period="5d", interval="5m", source="auto")
    assert auto_out["ok"] is True
    assert auto_out["symbol"] == "XAUUSD"
    assert auto_out["exchange"] == "SPOT"
    assert "MT5:uzo-live" in auto_out["data_source"]
    assert auto_out["meta"]["bid"] == 3781.9
    assert auto_out["candles"][-1]["close"] == 3782.1

    # Explicit Hyperliquid option returns Hyperliquid xyz:GOLD candles directly
    hl_out = chart_service.get_chart_data(symbol="XAUUSD", period="5d", interval="5m", source="hyperliquid")
    assert hl_out["ok"] is True
    assert hl_out["exchange"] == "HYPERLIQUID"
    assert hl_out["data_source"] == "Hyperliquid (xyz:GOLD)"
    assert hl_out["candles"][-1]["close"] == hl_bars[-1]["close"]


def test_lse_feed_and_explicit_yahoo_feed(tmp_path, monkeypatch):
    futures_bars = _synthetic_candles(80, 86400, base=3800.0)
    lse_dir = tmp_path / "lse"
    lse_dir.mkdir()
    lines = ["ts,open,high,low,close,volume"]
    for i in range(25):
        p = 3760.0 + i * 0.5
        lines.append(f"{1796000400 + i * 900},{p},{p+1.0},{p-0.5},{p+0.25},100")
    (lse_dir / "OANDA_XAUUSD_M15_1Y.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    monkeypatch.setenv("TRADINGMCP_LSE_DATA_DIR", str(lse_dir))
    monkeypatch.setattr(chart_service, "read_optional_mt5_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "fetch_hyperliquid_candles", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        chart_service,
        "fetch_swissquote_spot",
        lambda *_a, **_kw: {"bid": 3776.5, "ask": 3777.1, "mid": 3776.8, "source": "Swissquote Spot"},
    )
    monkeypatch.setattr(
        chart_service,
        "fetch_ohlcv_chart",
        lambda symbol, period="6mo", interval="1d": {
            "meta": {"regularMarketPrice": futures_bars[-1]["close"], "currency": "USD", "exchangeName": "CMX"},
            "candles": futures_bars,
            "precision": 2,
        },
    )

    lse_out = chart_service.get_chart_data(symbol="XAUUSD", period="1mo", interval="15m", source="lse")
    assert lse_out["ok"] is True
    assert lse_out["exchange"] == "LSE"
    assert "LSE Terminal" in lse_out["data_source"]

    raw_yf = chart_service.get_chart_data(symbol="XAUUSD", period="3mo", interval="1d", source="yahoo")
    assert raw_yf["ok"] is True
    assert raw_yf["symbol"] == "GC=F"
    assert any("futures GC=F" in n for n in raw_yf["notes"])


def test_interval_period_clamping_4h_and_exchange_suffix(monkeypatch):
    bars = _synthetic_candles(60, 900)
    seen = {}

    monkeypatch.setattr(chart_service, "fetch_hyperliquid_candles", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "fetch_swissquote_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "read_optional_mt5_spot", lambda *_a, **_kw: None)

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
    assert out["backtest"] is not None

    out_5m = chart_service.get_chart_data(symbol="AAPL", period="5d", interval="5m", strategy="rsi")
    assert out_5m["backtest"] is None
    assert any("Backtest overlays support 15m to 1d" in n for n in out_5m["notes"])


def test_invalid_parameters_and_upstream_errors(monkeypatch):
    assert "error" in chart_service.get_chart_data(symbol="AAPL", period="99y")
    assert "error" in chart_service.get_chart_data(symbol="AAPL", interval="2m")
    assert "error" in chart_service.get_chart_data(symbol="AAPL", source="bogus")

    monkeypatch.setattr(chart_service, "fetch_hyperliquid_candles", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "fetch_swissquote_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(chart_service, "read_optional_mt5_spot", lambda *_a, **_kw: None)

    def boom(*_args, **_kwargs):
        raise RuntimeError("Yahoo 404")

    monkeypatch.setattr(chart_service, "fetch_ohlcv_chart", boom)
    failed = chart_service.get_chart_data(symbol="INVALID999")
    assert "error" in failed
    assert "Yahoo 404" in failed["error"]["message"]
