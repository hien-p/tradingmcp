"""Unit tests for Spot feed helpers, rollover repair, and basis alignment."""
from __future__ import annotations

import json

from tradingmcp.core.services import spot_feed_service


def test_resolve_spot_metal_spec_and_aliases():
    xau = spot_feed_service.resolve_spot_metal_spec("FX_IDC:XAUUSD")
    assert xau is not None
    assert xau.hl_coin == "xyz:GOLD"
    assert xau.swissquote_pair == "XAU/USD"
    assert xau.yahoo_futures == "GC=F"

    assert spot_feed_service.resolve_spot_metal_spec("GC=F") is None
    assert spot_feed_service.resolve_spot_metal_spec("GOLD") is None


def test_back_adjust_futures_rollover_removes_contract_step():
    bars = []
    price = 3700.0
    for i in range(25):
        if i == 15:
            # Simulate +30 USD contract rollover step gap
            price += 30.0
        bars.append({
            "time": 1700000000 + i * 3600,
            "open": price,
            "high": price + 2.0,
            "low": price - 2.0,
            "close": price + 0.5,
            "volume": 100.0,
        })
        price += 0.5

    repaired, rolls = spot_feed_service.back_adjust_futures_rollover(bars, precision=2)
    assert rolls == 1
    assert abs(repaired[15]["open"] - repaired[14]["close"]) < 1.0


def test_align_candles_to_spot_preserves_returns():
    bars = [
        {"time": 100, "open": 3800.0, "high": 3805.0, "low": 3798.0, "close": 3802.0, "volume": 10.0},
        {"time": 200, "open": 3802.0, "high": 3806.0, "low": 3800.0, "close": 3801.0, "volume": 12.0},
    ]
    aligned, offset = spot_feed_service.align_candles_to_spot(bars, ref_spot=3777.0, precision=2)
    assert offset == -24.0
    assert aligned[-1]["close"] == 3777.0
    assert aligned[0]["close"] == 3778.0
    assert round(aligned[1]["close"] - aligned[0]["close"], 2) == -1.0


def test_read_optional_mt5_spot_reads_only_when_env_set(tmp_path, monkeypatch):
    hb_file = tmp_path / "mt5-hb.json"
    import time
    now_ms = int(time.time() * 1000)
    hb_file.write_text(json.dumps({
        "ftmo-exam": {
            "receivedTs": now_ms,
            "symbolQuotesUpdatedTs": now_ms,
            "symbolQuotes": {
                "XAUUSD": {"bid": 3776.9, "ask": 3777.3},
            },
        }
    }), encoding="utf-8")

    monkeypatch.delenv("TRADINGMCP_MT5_HEARTBEAT_PATH", raising=False)
    assert spot_feed_service.read_optional_mt5_spot("XAUUSD") is None

    monkeypatch.setenv("TRADINGMCP_MT5_HEARTBEAT_PATH", str(hb_file))
    quote = spot_feed_service.read_optional_mt5_spot("XAUUSD")
    assert quote is not None
    assert quote["bid"] == 3776.9
    assert quote["ask"] == 3777.3
    assert quote["source"] == "MT5:ftmo-exam"
