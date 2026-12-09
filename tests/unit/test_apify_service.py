"""Unit tests for opt-in Apify API integration."""
from __future__ import annotations

import json
import urllib.error

from tradingmcp.core.services import apify_service


def test_apify_returns_clean_error_when_token_missing(monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    st = apify_service.get_apify_account_status()
    assert st["ok"] is False
    assert "APIFY_TOKEN" in st["error"]

    run = apify_service.run_apify_actor("apify/web-scraper")
    assert run["ok"] is False
    assert "APIFY_TOKEN" in run["error"]


def test_apify_account_status_and_actor_run_caps_and_scrubs_token(monkeypatch):
    monkeypatch.setenv("APIFY_TOKEN", "apify_secret_xyz123")

    class _FakeResp:
        def __init__(self, obj):
            self._data = json.dumps(obj).encode("utf-8")

        def read(self):
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    calls = []

    def _fake_urlopen(req, timeout=15.0):
        calls.append((req.full_url, req.get_method(), req.get_header("Authorization")))
        if req.full_url.endswith("/users/me"):
            return _FakeResp({"data": {"username": "tester", "plan": {"id": "FREE", "monthlyUsageCreditsUsd": 5, "maxActorMemoryGbytes": 16}}})
        if req.full_url.endswith("/users/me/limits"):
            return _FakeResp({"data": {"current": {"monthlyUsageUsd": 0.25, "activeActorJobCount": 0}, "limits": {"maxMonthlyUsageUsd": 5}}})
        return _FakeResp([{"item": idx} for idx in range(30)])

    monkeypatch.setattr(apify_service.urllib.request, "urlopen", _fake_urlopen)

    st = apify_service.get_apify_account_status()
    assert st["ok"] is True
    assert st["username"] == "tester"
    assert st["monthly_used_usd"] == 0.25
    assert calls[0][2] == "Bearer apify_secret_xyz123"

    run = apify_service.run_apify_actor("apify/web-scraper", {"startUrls": []}, max_items=999, timeout_sec=999)
    assert run["ok"] is True
    assert run["actor_id"] == "apify~web-scraper"
    assert "limit=25" in calls[-1][0]
    assert "timeout=45" in calls[-1][0]
    assert len(run["items"]) == 25

    def _failing_urlopen(req, timeout=15.0):
        raise RuntimeError("boom token=apify_secret_xyz123 failed")

    monkeypatch.setattr(apify_service.urllib.request, "urlopen", _failing_urlopen)
    err_res = apify_service.get_apify_account_status()
    assert err_res["ok"] is False
    assert "apify_secret_xyz123" not in err_res["error"]
