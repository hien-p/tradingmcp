"""Opt-in Apify API integration for account diagnostics and cost-capped market scraping.

Reads APIFY_TOKEN strictly from environment variables (never hardcoded).
Uses stdlib urllib so zero heavy Apify SDK dependencies are required.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

_APIFY_BASE = "https://api.apify.com/v2"
_UA = "tradingmcp/1.2.0 apify-intel"


def _scrub_token(msg: str, token: str) -> str:
    return msg.replace(token, "<REDACTED>") if token else msg


def _apify_request(
    path: str,
    token: str,
    method: str = "GET",
    body: Optional[dict[str, Any]] = None,
    timeout: float = 15.0,
) -> Any:
    url = f"{_APIFY_BASE}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "User-Agent": _UA,
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_apify_account_status() -> dict[str, Any]:
    """Check Apify account identity, plan tier, and monthly usage credits without spending compute."""
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        return {
            "ok": False,
            "error": "APIFY_TOKEN environment variable is not configured.",
        }
    try:
        me = _apify_request("/users/me", token)
        limits = _apify_request("/users/me/limits", token)
        u = me.get("data") or {}
        plan = u.get("plan") or {}
        lim = limits.get("data") or {}
        cur = lim.get("current") or {}
        lim_vals = lim.get("limits") or {}
        monthly_cap = plan.get("monthlyUsageCreditsUsd") or lim_vals.get("maxMonthlyUsageUsd")
        used_usd = cur.get("monthlyUsageUsd", 0.0)
        return {
            "ok": True,
            "username": u.get("username"),
            "plan": plan.get("id"),
            "monthly_credits_usd": monthly_cap,
            "monthly_used_usd": round(float(used_usd or 0.0), 4),
            "max_actor_memory_gb": plan.get("maxActorMemoryGbytes"),
            "active_actor_jobs": cur.get("activeActorJobCount", 0),
        }
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"Apify HTTP {exc.code}"}
    except Exception as exc:
        return {"ok": False, "error": _scrub_token(str(exc), token)}


def run_apify_actor(
    actor_id: str,
    run_input: Optional[dict[str, Any]] = None,
    max_items: int = 15,
    timeout_sec: int = 40,
) -> dict[str, Any]:
    """Run an Apify Actor synchronously with strict item & runtime budget caps."""
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        return {
            "ok": False,
            "error": "APIFY_TOKEN environment variable is not configured.",
        }
    clean_actor = (actor_id or "").strip().replace("/", "~")
    if not clean_actor:
        return {"ok": False, "error": "actor_id is required (e.g. apify/web-scraper)."}

    capped_items = max(1, min(int(max_items), 25))
    capped_timeout = max(5, min(int(timeout_sec), 45))
    qs = urllib.parse.urlencode({"limit": capped_items, "timeout": capped_timeout})
    path = f"/acts/{urllib.parse.quote(clean_actor, safe='~')}/run-sync-get-dataset-items?{qs}"

    try:
        items = _apify_request(path, token, method="POST", body=run_input or {}, timeout=float(capped_timeout + 5))
        rows = items if isinstance(items, list) else []
        return {
            "ok": True,
            "actor_id": clean_actor,
            "count": len(rows),
            "items": rows[:capped_items],
        }
    except urllib.error.HTTPError as exc:
        return {"ok": False, "actor_id": clean_actor, "error": f"Apify HTTP {exc.code}"}
    except Exception as exc:
        return {"ok": False, "actor_id": clean_actor, "error": _scrub_token(str(exc), token)}
