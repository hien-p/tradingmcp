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


def test_back_adjust_futures_rollover_ignores_intraday_crash_candle():
    base_ts = 1700000000
    bars = []
    price = 3780.0
    for i in range(18):
        bars.append({
            "time": base_ts + i * 300,
            "open": price,
            "high": price + 2.0,
            "low": price - 2.0,
            "close": price + 0.3,
            "volume": 500.0,
        })
    # Sudden 5m news dump bar: open jumps/drops slightly, huge 36-point wick range
    bars.append({
        "time": base_ts + 18 * 300,
        "open": 3748.0,
        "high": 3782.0,
        "low": 3722.0,
        "close": 3724.0,
        "volume": 4000.0,
    })
    for j in range(1, 5):
        bars.append({
            "time": base_ts + (18 + j) * 300,
            "open": 3724.0,
            "high": 3727.0,
            "low": 3721.0,
            "close": 3725.0,
            "volume": 800.0,
        })
    out, rolls = spot_feed_service.back_adjust_futures_rollover(bars, precision=2)
    assert rolls == 0
    assert out[-1]["close"] == 3725.0


def test_fetch_optional_mt5_bridge_candles_normalizes_server_timezone(tmp_path, monkeypatch):
    import socket
    import threading
    import time

    monkeypatch.delenv("TRADINGMCP_MT5_BRIDGE_PORT", raising=False)
    assert spot_feed_service.fetch_optional_mt5_bridge_candles("XAUUSD") is None

    now_utc = int(time.time())
    server_offset = 3600  # Simulate broker server UTC+1
    rows = [
        {
            "time": (now_utc - (10 - i) * 300) + server_offset,
            "open": 3730.0 + i,
            "high": 3732.0 + i,
            "low": 3728.0 + i,
            "close": 3731.0 + i,
            "tick_volume": 1200 + i,
        }
        for i in range(10)
    ]

    tok_file = tmp_path / "mt5.token"
    tok_file.write_text("test-secret-token\n", encoding="utf-8")

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def _serve():
        conn, _ = srv.accept()
        with conn:
            req_line = conn.recv(4096).decode("utf-8").strip()
            req = json.loads(req_line)
            assert req["token"] == "test-secret-token"
            assert req["method"] == "copy_rates_from_pos"
            resp = json.dumps({"ok": True, "result": rows}) + "\n"
            conn.sendall(resp.encode("utf-8"))

    t = threading.Thread(target=_serve, daemon=True)
    t.start()

    try:
        monkeypatch.setenv("TRADINGMCP_MT5_BRIDGE_PORT", str(port))
        monkeypatch.setenv("TRADINGMCP_MT5_BRIDGE_TOKEN_FILE", str(tok_file))
        monkeypatch.setenv("TRADINGMCP_MT5_BRIDGE_LABEL", "MT5:TestBroker")
        res = spot_feed_service.fetch_optional_mt5_bridge_candles("XAUUSD", interval="5m", period="5d", precision=2)
        assert res is not None
        assert res["tz_offset_sec"] == 3600
        assert res["source"] == "MT5:TestBroker (Live OHLCV)"
        assert len(res["candles"]) == 10
        assert abs(res["candles"][-1]["time"] - now_utc) <= 310
    finally:
        srv.close()


def test_infer_mt5_tz_offset_live_vs_weekend_closed_market(monkeypatch):
    monkeypatch.delenv("TRADINGMCP_MT5_TZ_OFFSET_SEC", raising=False)
    now_utc = 1796870000

    # Live UTC+1 broker server
    assert spot_feed_service._infer_mt5_tz_offset(now_utc + 3500, "5m", now_ts=now_utc) == 3600
    # Live UTC+3 broker server
    assert spot_feed_service._infer_mt5_tz_offset(now_utc + 10700, "15m", now_ts=now_utc) == 10800
    # Weekend closed market: Friday close 9 hours ago must NEVER shift Friday candles into Saturday
    assert spot_feed_service._infer_mt5_tz_offset(now_utc - 9 * 3600, "5m", now_ts=now_utc) == 0
    assert spot_feed_service._infer_mt5_tz_offset(now_utc - 5 * 3600, "15m", now_ts=now_utc) == 0
