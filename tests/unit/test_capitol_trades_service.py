"""Unit tests for US Congress stock trades service (Capitol API)."""
from __future__ import annotations

from tradingmcp.core.services import capitol_trades_service


def test_get_congress_trades_parses_trades_and_summary(monkeypatch):
    def fake_get(url: str, timeout: float = 8.0):
        if "/api/status" in url:
            return {
                "totalTrades": 14318,
                "cacheLastUpdated": "2026-12-08T23:34:24.305Z",
                "cacheYears": [2024, 2025, 2026],
            }
        return {
            "total": 2,
            "returned": 2,
            "trades": [
                {
                    "id": "20036855-6",
                    "owner": "DC",
                    "asset": {"name": "NVIDIA Corporation", "ticker": "NVDA", "type": "ST", "typeDescription": "Stocks"},
                    "transaction": {
                        "type": "P",
                        "description": "Purchase",
                        "category": "buy",
                        "tradeDate": "2026-10-28",
                        "filingDate": "2026-11-18",
                        "amount": "$15,001 - $50,000",
                        "amountMin": 15001,
                        "amountMax": 50000,
                        "price": 217.94,
                    },
                    "filing": {"docId": "20036855", "year": 2026, "pdfUrl": "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2026/20036855.pdf"},
                    "person": {"name": "Sample Rep A", "party": "Republican", "state": "OH"},
                },
                {
                    "id": "20036855-7",
                    "owner": "SP",
                    "asset": {"name": "NVIDIA Corporation", "ticker": "NVDA", "type": "ST", "typeDescription": "Stocks"},
                    "transaction": {
                        "type": "P",
                        "description": "Purchase",
                        "category": "buy",
                        "tradeDate": "2026-11-01",
                        "filingDate": "2026-11-18",
                        "amount": "$1,001 - $15,000",
                        "amountMin": 1001,
                        "amountMax": 15000,
                        "price": 220.0,
                    },
                    "filing": {"docId": "20036855", "year": 2026, "pdfUrl": "https://example.com/ptr.pdf"},
                    "person": {"name": "Sample Rep B", "party": "Democrat", "state": "CA"},
                },
            ],
        }

    monkeypatch.setattr(capitol_trades_service, "_http_get_json", fake_get)
    res = capitol_trades_service.get_congress_trades(ticker="nvda", limit=10)
    assert res["ok"] is True
    assert res["returned"] == 2
    assert res["summary"]["buy_count"] == 2
    assert res["summary"]["sell_count"] == 0
    assert res["summary"]["net_bias"] == "NET_BUYING"
    assert res["summary"]["est_min_usd"] == 16002
    assert res["trades"][0]["reporting_lag_days"] == 21
    assert res["cache_status"]["total_cached_trades"] == 14318


def test_get_congress_trades_handles_upstream_error(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("503 Service Unavailable")

    monkeypatch.setattr(capitol_trades_service, "_http_get_json", boom)
    res = capitol_trades_service.get_congress_trades(ticker="AAPL")
    assert "error" in res
    assert "503 Service Unavailable" in res["error"]["message"]
