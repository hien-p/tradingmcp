"""Unit tests for ICT/SMC structure detection, 5-Question read, and annotations."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from tradingmcp.core.services.ict_structure_service import (
    detect_ict_structure,
    normalize_annotations,
)


def _ict_sample_candles() -> list[dict]:
    """Synthetic 40-bar series across 2 UTC days with clear swings, FVG, OB, and MSS."""
    base_ts = int(datetime(2026, 12, 8, 22, 0, tzinfo=timezone.utc).timestamp())
    # 20 bars down then displacement up creating FVG + Bullish OB + MSS
    prices = [
        (3790, 3792, 3788, 3789),
        (3789, 3794, 3787, 3793),  # SH
        (3793, 3793, 3785, 3786),
        (3786, 3788, 3780, 3781),
        (3781, 3782, 3774, 3775),
        (3775, 3777, 3771, 3772),
        (3772, 3776, 3770, 3775),
        (3775, 3781, 3774, 3780),  # SH
        (3780, 3780, 3772, 3773),
        (3773, 3775, 3768, 3769),
        (3769, 3770, 3762, 3763),
        (3763, 3765, 3758, 3760),  # SL
        (3760, 3764, 3759, 3763),
        (3763, 3766, 3761, 3765),
        (3765, 3766, 3755, 3756),  # Bearish candle (Bull OB)
        (3756, 3770, 3756, 3769),  # Strong displacement up
        (3769, 3782, 3773, 3781),  # Leaves BISI FVG (3766..3773)
        (3781, 3788, 3780, 3786),  # Breaks SH 3781 -> MSS
        (3786, 3795, 3785, 3792),
        (3792, 3796, 3788, 3789),
        (3789, 3791, 3782, 3783),
        (3783, 3785, 3777, 3778),
        (3778, 3780, 3774, 3779),
        (3779, 3784, 3778, 3783),
    ]
    bars = []
    for i, (o, h, l, c) in enumerate(prices):
        bars.append({
            "time": base_ts + i * 900,
            "open": float(o),
            "high": float(h),
            "low": float(l),
            "close": float(c),
            "volume": 100.0 + i,
        })
    return bars


def test_detect_ict_structure_extracts_swings_fvg_mss_pdh_and_five_q():
    bars = _ict_sample_candles()
    res = detect_ict_structure(bars, precision=2, interval="15m")

    sh_prices = [s["price"] for s in res["swings"] if s["kind"] == "SH"]
    sl_prices = [s["price"] for s in res["swings"] if s["kind"] == "SL"]
    assert 3794.0 in sh_prices
    assert 3755.0 in sl_prices

    lvl_labels = {lv["label"]: lv["price"] for lv in res["levels"]}
    assert "PDH" in lvl_labels
    assert "PDL" in lvl_labels

    zone_kinds = {z["kind"] for z in res["zones"]}
    assert "FVG" in zone_kinds or "iFVG" in zone_kinds
    assert len(res["mss"]) >= 1

    dr = res["dealing_range"]
    assert dr is not None
    assert dr["equilibrium"] == round((dr["high"] + dr["low"]) / 2.0, 2)
    assert dr["low"] <= dr["ote_705"] <= dr["high"]

    fq = res["five_questions"]
    for key in ("what_just_happened", "whos_in_control", "what_levels_matter", "what_could_happen_next", "where_do_we_stand"):
        assert fq[key] and isinstance(fq[key], str)


def test_normalize_annotations_handles_valid_and_invalid_payloads():
    assert normalize_annotations(None) is None
    assert normalize_annotations("not-json") is None
    assert normalize_annotations(json.dumps({"zones": [{"top": "bad"}]})) is None

    valid_json = json.dumps({
        "zones": [{"t1": 1700000000, "t2": 1700003600, "top": 3790.0, "bottom": 3784.0, "label": "Bear FVG", "kind": "FVG"}],
        "levels": [{"price": 3775.0, "label": "SSL Sweep", "style": "dashed"}],
        "positions": [{"side": "LONG", "t1": 1700000000, "entry": 3778.0, "stop": 3772.0, "tp1": 3786.0, "tp2": 3792.0}],
        "callouts": [{"time": 1700000900, "price": 3778.0, "text": "1. Swept SSL + CISD"}],
        "fib": {"t1": 1700000000, "t2": 1700003600, "high": 3800.0, "low": 3760.0, "direction": "BULL"},
    })
    norm = normalize_annotations(valid_json)
    assert norm is not None
    assert len(norm["zones"]) == 1
    assert norm["zones"][0]["mid"] == 3787.0
    assert len(norm["levels"]) == 1
    assert len(norm["positions"]) == 1
    assert len(norm["callouts"]) == 1
    assert norm["fib"]["direction"] == "BULL"
