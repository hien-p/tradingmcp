"""Unit tests for cross-source price reconciliation and LSE Terminal CSV reader."""
from __future__ import annotations

import json
import time

from tradingmcp.core.services import cross_source_service


def test_lse_csv_load_and_resample_to_4h(tmp_path, monkeypatch):
    lse_dir = tmp_path / "lse_data"
    lse_dir.mkdir()
    csv_file = lse_dir / "OANDA_XAUUSD_M15_1Y.csv"
    base_ts = 1796000400  # aligned 15m grid
    lines = ["ts,open,high,low,close,volume,trades"]
    for i in range(64):
        p = 3750.0 + i * 0.25
        lines.append(f"{base_ts + i * 900},{p},{p+1.0},{p-0.5},{p+0.5},100,10")
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    monkeypatch.setenv("TRADINGMCP_LSE_DATA_DIR", str(lse_dir))
    res = cross_source_service.load_lse_dataset("XAUUSD", interval="4h", period="1mo")
    assert res is not None
    assert res["dataset_file"] == "OANDA_XAUUSD_M15_1Y.csv"
    assert res["total_rows"] == 64
    assert len(res["candles"]) >= 4
    assert res["candles"][-1]["close"] == 3766.25


def test_audit_cross_source_prices_reconciles_brokers_spot_yahoo_and_lse(tmp_path, monkeypatch):
    now_ms = int(time.time() * 1000)

    hb_path = tmp_path / "mt5-hb.json"
    hb_path.write_text(json.dumps({
        "uzo-live": {
            "receivedTs": now_ms - 5_000,
            "symbolQuotesUpdatedTs": now_ms - 5_000,
            "symbolQuotes": {"XAUUSD": {"bid": 3782.1, "ask": 3782.5, "spreadPoints": 40}},
        },
        "stale-demo": {
            "receivedTs": now_ms - 600_000,
            "symbolQuotesUpdatedTs": now_ms - 600_000,
            "symbolQuotes": {"XAUUSD": {"bid": 3775.0, "ask": 3775.6, "spreadPoints": 60}},
        },
    }), encoding="utf-8")

    propr_path = tmp_path / "propr.json"
    propr_path.write_text(json.dumps({
        "updatedAt": "2026-12-09T18:50:00Z",
        "marksByAsset": {"xyz:GOLD": 3781.9},
    }), encoding="utf-8")

    tape_path = tmp_path / "tape.json"
    tape_path.write_text(json.dumps({
        "generatedAtMs": now_ms - 2_000,
        "coins": {"xyz:GOLD": {"midPrice": 3782.4, "lastEventTs": now_ms - 2_000}},
    }), encoding="utf-8")

    lse_dir = tmp_path / "lse"
    lse_dir.mkdir()
    (lse_dir / "OANDA_XAUUSD_M15_1Y.csv").write_text(
        "ts,open,high,low,close,volume\n1796420700,3790.0,3796.0,3788.0,3795.0,1200\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("TRADINGMCP_MT5_HEARTBEAT_PATH", str(hb_path))
    monkeypatch.setenv("TRADINGMCP_PROPR_STATE_PATH", str(propr_path))
    monkeypatch.setenv("TRADINGMCP_FAST_TAPE_PATH", str(tape_path))
    monkeypatch.setenv("TRADINGMCP_LSE_DATA_DIR", str(lse_dir))

    monkeypatch.setattr(
        cross_source_service,
        "fetch_swissquote_spot",
        lambda *_a, **_kw: {"bid": 3782.0, "ask": 3782.6, "mid": 3782.3, "source": "Swissquote Spot"},
    )
    monkeypatch.setattr(
        cross_source_service,
        "fetch_hyperliquid_candles",
        lambda *_a, **_kw: {"candles": [{"time": int(time.time()) - 60, "open": 3781.0, "high": 3783.0, "low": 3780.5, "close": 3782.2, "volume": 10.0}], "precision": 2, "source": "Hyperliquid (xyz:GOLD)"},
    )
    monkeypatch.setattr(
        cross_source_service,
        "get_price",
        lambda sym: {"symbol": sym, "price": 3804.9, "quote_stale": False},
    )

    audit = cross_source_service.audit_cross_source_prices("XAUUSD")
    assert audit["ok"] is True
    assert audit["reference_source"] == "MT5 Broker (uzo-live)"
    assert audit["reference_price"] == 3782.3

    by_src = {row["source"]: row for row in audit["sources"]}
    assert by_src["MT5 Broker (uzo-live)"]["status"] == "MATCH"
    assert by_src["MT5 Broker (stale-demo)"]["status"] == "STALE_HISTORICAL"
    assert by_src["Swissquote Spot"]["status"] == "MATCH"
    assert by_src["Yahoo Finance (GC=F)"]["status"] == "BASIS_OFFSET"
    assert by_src["LSE Terminal (OANDA_XAUUSD_M15_1Y.csv)"]["status"] == "STALE_HISTORICAL"
    assert any("futures GC=F" in n for n in audit["notes"])


def test_audit_works_without_local_env_files(monkeypatch):
    monkeypatch.delenv("TRADINGMCP_MT5_HEARTBEAT_PATH", raising=False)
    monkeypatch.delenv("TRADINGMCP_PROPR_STATE_PATH", raising=False)
    monkeypatch.delenv("TRADINGMCP_FAST_TAPE_PATH", raising=False)
    monkeypatch.setenv("TRADINGMCP_LSE_DATA_DIR", "/nonexistent/lse/dir")

    monkeypatch.setattr(cross_source_service, "fetch_swissquote_spot", lambda *_a, **_kw: None)
    monkeypatch.setattr(cross_source_service, "fetch_hyperliquid_candles", lambda *_a, **_kw: None)
    monkeypatch.setattr(cross_source_service, "get_price", lambda sym: {"symbol": sym, "price": 141.5, "quote_stale": False})

    audit = cross_source_service.audit_cross_source_prices("NVDA")
    assert audit["ok"] is True
    assert audit["reference_source"] == "Yahoo Finance (NVDA)"
    assert audit["reference_price"] == 141.5
