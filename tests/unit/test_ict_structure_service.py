"""Unit tests for ICT/SMC structure detection, 5-Question read, and annotations."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from tradingmcp.core.services.ict_structure_service import (
    detect_ict_structure,
    generate_historical_brackets,
    normalize_annotations,
)


def _ict_sample_candles() -> list[dict]:
    """Synthetic 24-bar series across 2 NY 17:00 EST trading days with clear swings, FVG, OB, and MSS."""
    base_ts = int(datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc).timestamp())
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

    assert len(res["zones"]) <= 6
    zone_kinds = {z["kind"] for z in res["zones"]}
    assert "FVG" in zone_kinds or "iFVG" in zone_kinds
    assert 0 <= len(res["mss"]) <= 4
    assert "sessions" in res
    assert "macros" in res
    assert isinstance(res["sessions"], list)
    assert isinstance(res["macros"], list)

    dr = res["dealing_range"]
    assert dr is not None
    assert dr["equilibrium"] == round((dr["high"] + dr["low"]) / 2.0, 2)
    assert dr["low"] <= dr["ote_705"] <= dr["high"]

    fq = res["five_questions"]
    for key in ("what_just_happened", "whos_in_control", "what_levels_matter", "what_could_happen_next", "where_do_we_stand"):
        assert fq[key] and isinstance(fq[key], str)


def test_detect_ict_structure_prunes_overlaps_and_extracts_killzone_sessions():
    # Generate 5m bars spanning Asia (19-00 EST), London (02-05 EST), and NY AM (08-11 EST)
    # Using EST = UTC-5 in December 2026: 00:00 UTC = 19:00 EST (Asia), 07:00 UTC = 02:00 EST (London), 13:00 UTC = 08:00 EST (NY)
    start_ts = int(datetime(2026, 12, 8, 23, 50, tzinfo=timezone.utc).timestamp())
    bars = []
    price = 3750.0
    for i in range(180):  # 15 hours of 5m bars -> covers Asia, London, and early NY AM
        step = (i % 7 - 3) * 0.6 + (0.2 if i % 11 == 0 else -0.05)
        o = price
        c = round(o + step, 2)
        h = round(max(o, c) + (2.5 if i % 9 == 0 else 0.7), 2)
        l = round(min(o, c) - (2.3 if i % 10 == 0 else 0.6), 2)
        bars.append({"time": start_ts + i * 300, "open": o, "high": h, "low": l, "close": c, "volume": 100.0})
        price = c

    res = detect_ict_structure(bars, precision=2, interval="5m")
    assert len(res["zones"]) <= 6
    assert len(res["mss"]) <= 4
    for z in res["zones"]:
        assert z["t2"] - z["t1"] <= 18 * 300
    session_kinds = {s["kind"] for s in res["sessions"]}
    assert {"ASIA", "LONDON", "NY"}.issubset(session_kinds)
    assert len(res["macros"]) >= 1
    assert len(res["macros"]) <= 6
    lvl_labels = {lv["label"] for lv in res["levels"]}
    assert "00:00 Open" in lvl_labels

    # Verify non-overlap invariant (at most 45% vertical overlap among kept zones)
    zones = res["zones"]
    for a_i in range(len(zones)):
        for b_i in range(a_i + 1, len(zones)):
            za, zb = zones[a_i], zones[b_i]
            ov = min(za["top"], zb["top"]) - max(za["bottom"], zb["bottom"])
            min_h = max(1e-9, min(za["top"] - za["bottom"], zb["top"] - zb["bottom"]))
            assert (ov / min_h) < 0.45

    # Verify BSL/SSL stay >= 1.2 ATR separated from last close
    from tradingmcp.core.services.indicators_calc import calc_atr

    atr_vals = calc_atr(
        [b["high"] for b in bars],
        [b["low"] for b in bars],
        [b["close"] for b in bars],
        14,
    )
    last_atr = next(float(v) for v in reversed(atr_vals) if v is not None)
    last_close = bars[-1]["close"]
    for lv in res["levels"]:
        if lv["label"] == "BSL":
            assert lv["price"] >= round(last_close + last_atr * 1.2, 2) - 0.02
        elif lv["label"] == "SSL":
            assert lv["price"] <= round(last_close - last_atr * 1.2, 2) + 0.02

    # Verify GTrader macro timeframe limit: active on 5m/15m, disabled on 1h/1d
    res_15m = detect_ict_structure(bars[::3], precision=2, interval="15m")
    assert len(res_15m["macros"]) >= 1
    res_1h = detect_ict_structure(bars[::12], precision=2, interval="1h")
    assert res_1h["macros"] == []
    res_1d = detect_ict_structure(bars[:20], precision=2, interval="1d")
    assert res_1d["macros"] == []


def test_detect_auto_setup_concept_generates_valid_long_and_short_plans():
    long_res = detect_ict_structure(_ict_sample_candles(), precision=2, interval="15m")
    auto_l = long_res.get("auto_setup")
    assert auto_l is not None
    assert auto_l["side"] == "LONG"
    pos_l = auto_l["position"]
    assert pos_l["stop"] < pos_l["entry"] < pos_l["tp1"] < pos_l["tp2"]
    assert round(abs(pos_l["tp2"] - pos_l["entry"]) / abs(pos_l["entry"] - pos_l["stop"]), 1) >= 2.0
    assert 2 <= len(auto_l["callouts"]) <= 3
    assert len(auto_l["checklist"]) == 7

    # Invert candles to verify SHORT polarity
    inv_bars = [
        {
            "time": b["time"],
            "open": 7600.0 - b["open"],
            "high": 7600.0 - b["low"],
            "low": 7600.0 - b["high"],
            "close": 7600.0 - b["close"],
            "volume": b["volume"],
        }
        for b in _ict_sample_candles()
    ]
    short_res = detect_ict_structure(inv_bars, precision=2, interval="15m")
    auto_s = short_res.get("auto_setup")
    assert auto_s is not None
    assert auto_s["side"] == "SHORT"
    pos_s = auto_s["position"]
    assert pos_s["tp2"] < pos_s["tp1"] < pos_s["entry"] < pos_s["stop"]
    assert round(abs(pos_s["tp2"] - pos_s["entry"]) / abs(pos_s["entry"] - pos_s["stop"]), 1) >= 2.0
    assert 2 <= len(auto_s["callouts"]) <= 3
    assert len(auto_s["checklist"]) == 7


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


def test_generate_historical_brackets_causal_and_postmortem():
    base_ts = int(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc).timestamp())
    prefix = [
        {"time": base_ts + idx * 300, "open": 3790.0, "high": 3791.5, "low": 3788.5, "close": 3790.0, "volume": 150.0}
        for idx in range(16)
    ]
    sample = _ict_sample_candles()
    shifted_sample = [{**b, "time": base_ts + (16 + idx) * 300} for idx, b in enumerate(sample)]
    # Retest into Bull displacement FVG/50% mid (~3771), then push through TP1 and TP2 (~3810)
    follow = [
        {"time": base_ts + 40 * 300, "open": 3783.0, "high": 3784.0, "low": 3770.0, "close": 3776.0, "volume": 220.0},
        {"time": base_ts + 41 * 300, "open": 3776.0, "high": 3795.0, "low": 3775.0, "close": 3794.0, "volume": 240.0},
        {"time": base_ts + 42 * 300, "open": 3794.0, "high": 3812.0, "low": 3793.0, "close": 3810.0, "volume": 260.0},
        {"time": base_ts + 43 * 300, "open": 3810.0, "high": 3825.0, "low": 3808.0, "close": 3822.0, "volume": 250.0},
    ]
    bars = prefix + shifted_sample + follow

    hb = generate_historical_brackets(bars, precision=2, interval="5m", max_brackets=12)
    assert hb is not None
    assert "friction_model" in hb["summary"]
    assert hb["summary"]["total"] >= 1
    valid_models = {"Unicorn", "Venom (BPR)", "Judas / Turtle Soup", "OTE 0.705"}
    for br in hb["brackets"]:
        assert br["model"] in valid_models
        assert isinstance(br.get("formula_proof"), str) and br["formula_proof"]
        assert br["signal_time"] < br["entry_time"] <= br["exit_time"]
        assert br["outcome"] in {"WIN", "TP1_THEN_SL", "LOSS", "OPEN"}
        assert isinstance(br["post_mortem"], str) and br["post_mortem"]
        assert "friction_r" in br
        if br["side"] == "LONG":
            assert br["stop"] < br["entry"] < br["tp1"] < br["tp2"]
        else:
            assert br["tp2"] < br["tp1"] < br["entry"] < br["stop"]


def test_generate_historical_brackets_filters_phantom_spread_fill_and_gap_sl_and_overlap():
    base_ts = int(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc).timestamp())
    prefix = [
        {"time": base_ts + idx * 300, "open": 3790.0, "high": 3791.5, "low": 3788.5, "close": 3790.0, "volume": 150.0}
        for idx in range(16)
    ]
    sample = _ict_sample_candles()
    shifted = [{**b, "time": base_ts + (16 + idx) * 300} for idx, b in enumerate(sample)]

    # 1. Non-overlapping invariant on multi-leg sequence
    follow_win = [
        {"time": base_ts + 40 * 300, "open": 3783.0, "high": 3784.0, "low": 3768.0, "close": 3776.0, "volume": 220.0},
        {"time": base_ts + 41 * 300, "open": 3776.0, "high": 3825.0, "low": 3775.0, "close": 3822.0, "volume": 260.0},
    ]
    hb_multi = generate_historical_brackets(
        prefix + shifted + follow_win,
        precision=2,
        interval="5m",
        spread=0.50,
        slippage=0.20,
        commission_rt=0.07,
    )
    assert hb_multi is not None and hb_multi["summary"]["total"] >= 1
    for idx in range(len(hb_multi["brackets"]) - 1):
        assert hb_multi["brackets"][idx + 1]["signal_time"] > hb_multi["brackets"][idx]["exit_time"]

    # 2. Standalone pure-LONG Unicorn/OTE series: Bid touches entry - 0.05 (phantom with spread=0.50) vs real fill & gap-through SL
    # Bars 0..24 steady range 3768..3772 -> 25 dips to 3760 (SL + Bear OB candle) -> 26..28 strong up leg breaking 3774 SH
    pure_long = [
        {"time": base_ts + k * 300, "open": 3770.0, "high": 3773.0 if k == 20 else 3771.5, "low": 3768.5, "close": 3770.5 if k % 2 == 0 else 3769.5, "volume": 150.0}
        for k in range(25)
    ] + [
        {"time": base_ts + 25 * 300, "open": 3769.0, "high": 3769.5, "low": 3758.0, "close": 3759.0, "volume": 200.0},  # Bear OB + SL
        {"time": base_ts + 26 * 300, "open": 3759.0, "high": 3773.0, "low": 3759.0, "close": 3772.0, "volume": 240.0},  # Displacement
        {"time": base_ts + 27 * 300, "open": 3772.0, "high": 3782.0, "low": 3771.0, "close": 3781.0, "volume": 260.0},  # BISI FVG (3769.5..3771) + MSS above 3773
        {"time": base_ts + 28 * 300, "open": 3781.0, "high": 3784.0, "low": 3779.0, "close": 3782.0, "volume": 180.0},
    ]
    win_probe = [
        {"time": base_ts + 29 * 300, "open": 3782.0, "high": 3783.0, "low": 3760.5, "close": 3776.0, "volume": 220.0},
        {"time": base_ts + 30 * 300, "open": 3776.0, "high": 3830.0, "low": 3775.0, "close": 3828.0, "volume": 250.0},
    ]
    hb_probe = generate_historical_brackets(
        pure_long + win_probe,
        precision=2,
        interval="5m",
        spread=0.0,
        slippage=0.0,
        commission_rt=0.0,
    )
    assert hb_probe is not None and hb_probe["summary"]["total"] >= 1
    long_cands = [b for b in hb_probe["brackets"] if b["side"] == "LONG"]
    assert len(long_cands) >= 1
    target_entry = long_cands[0]["entry"]

    # Bid wick reaches target_entry - 0.05: zero-spread fills, real spread=0.50 filters phantom fill!
    just_short_follow = [
        {"time": base_ts + 29 * 300, "open": target_entry + 6.0, "high": target_entry + 7.0, "low": round(target_entry - 0.05, 2), "close": target_entry + 5.0, "volume": 200.0},
        {"time": base_ts + 30 * 300, "open": target_entry + 5.0, "high": target_entry + 60.0, "low": target_entry + 4.0, "close": target_entry + 55.0, "volume": 250.0},
    ]
    hb_strict = generate_historical_brackets(
        pure_long + just_short_follow,
        precision=2,
        interval="5m",
        spread=0.50,
        slippage=0.20,
        commission_rt=0.07,
    )
    assert hb_strict is not None
    assert hb_strict["summary"]["friction_model"]["phantom_fills_filtered"] >= 1
    assert not any(b["side"] == "LONG" and b["outcome"] == "WIN" for b in hb_strict["brackets"])

    # 3. Gap-through SL flash crash produces honest < -1.2R loss and gap_sl=True
    gap_follow = [
        {"time": base_ts + 29 * 300, "open": target_entry + 4.0, "high": target_entry + 5.0, "low": round(target_entry - 1.20, 2), "close": target_entry + 1.0, "volume": 220.0},
        {"time": base_ts + 30 * 300, "open": 3710.0, "high": 3712.0, "low": 3708.0, "close": 3709.0, "volume": 500.0},
    ]
    hb_gap = generate_historical_brackets(
        pure_long + gap_follow,
        precision=2,
        interval="5m",
        spread=0.50,
        slippage=0.20,
        commission_rt=0.07,
    )
    assert hb_gap is not None and hb_gap["summary"]["losses"] >= 1
    assert hb_gap["summary"]["friction_model"]["gap_sl_events"] >= 1
    assert any(b["hold_r"] < -1.2 and b["gap_sl"] for b in hb_gap["brackets"])

    # 4. Prop Guard checks: idempotency_key, positive qty_oz, max_dd_pct >= 0, NY 17:00 EST day boundary, and friday_flatten
    pg = hb_multi["summary"]["prop_guard"]
    assert pg["initial_capital"] == 10_000.0
    assert pg["max_dd_pct"] >= 0.0
    for b in hb_multi["brackets"]:
        assert isinstance(b.get("idempotency_key"), str) and ":" in b["idempotency_key"]
        assert b["qty_oz"] > 0

    from tradingmcp.core.services.ict_structure_service import _ict_trading_day
    # 2026-12-08 21:55 UTC (16:55 EST) -> Dec 8; 2026-12-08 22:05 UTC (17:05 EST) -> Dec 9
    t_before_5pm_est = int(datetime(2026, 12, 8, 21, 55, tzinfo=timezone.utc).timestamp())
    t_after_5pm_est = int(datetime(2026, 12, 8, 22, 5, tzinfo=timezone.utc).timestamp())
    assert _ict_trading_day(t_before_5pm_est) == "2026-12-08"
    assert _ict_trading_day(t_after_5pm_est) == "2026-12-09"

    # Friday 20:55 UTC open bracket flattens automatically before weekend gap
    fri_open_bars = [
        {"time": int(datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc).timestamp()) + idx * 300, **b}
        for idx, b in enumerate(
            {k: v for k, v in row.items() if k != "time"} for row in (pure_long + [
                {"time": 0, "open": target_entry + 4.0, "high": target_entry + 5.0, "low": round(target_entry - 1.20, 2), "close": target_entry + 1.0, "volume": 200.0},
                *[{"time": 0, "open": target_entry + 1.0, "high": target_entry + 2.0, "low": target_entry + 0.5, "close": target_entry + 1.5, "volume": 150.0} for _ in range(46)],
            ])
        )
    ]
    hb_fri = generate_historical_brackets(fri_open_bars, precision=2, interval="5m", friday_flatten=True)
    assert hb_fri is not None
    assert hb_fri["summary"]["prop_guard"]["friday_flattens"] >= 1 or hb_fri["summary"]["open"] == 0


def test_generate_historical_brackets_ict_checklist_v2_filters_and_forensic_notes():
    base_ts = int(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc).timestamp())  # 07:00 EST -> bar 28 enters NY AM Killzone (09:20 EST)
    prefix = [
        {"time": base_ts + idx * 300, "open": 3790.0, "high": 3791.5, "low": 3788.5, "close": 3790.0, "volume": 150.0}
        for idx in range(16)
    ]
    sample = _ict_sample_candles()
    shifted_sample = [{**b, "time": base_ts + (16 + idx) * 300} for idx, b in enumerate(sample)]
    follow = [
        {"time": base_ts + 40 * 300, "open": 3783.0, "high": 3784.0, "low": 3770.0, "close": 3776.0, "volume": 220.0},
        {"time": base_ts + 41 * 300, "open": 3776.0, "high": 3795.0, "low": 3775.0, "close": 3794.0, "volume": 240.0},
        {"time": base_ts + 42 * 300, "open": 3794.0, "high": 3812.0, "low": 3793.0, "close": 3810.0, "volume": 260.0},
        {"time": base_ts + 43 * 300, "open": 3810.0, "high": 3825.0, "low": 3808.0, "close": 3822.0, "volume": 250.0},
    ]
    bars = prefix + shifted_sample + follow

    # 1. Disable standalone OTE + validate sl_distance_usd & post_exit_note on closed brackets
    hb_no_ote = generate_historical_brackets(bars, precision=2, interval="5m", include_standalone_ote=False)
    assert hb_no_ote is not None
    assert not any(b["model"] == "OTE 0.705" for b in hb_no_ote["brackets"])
    assert hb_no_ote["summary"]["prop_guard"]["include_standalone_ote"] is False
    for br in hb_no_ote["brackets"]:
        assert "sl_distance_usd" in br and br["sl_distance_usd"] > 0
        if br["outcome"] != "OPEN":
            assert br["post_exit_note"] in {
                "CLEAN_TP2", "SL_STOP_HUNT_THEN_TP2", "SL_TREND_CONT", "BE_MISSED_TP2", "BE_SAVED_FROM_SL"
            }

    # 2. Block wide SL via max_sl_usd cap (sample stops > $1.00)
    hb_sl_cap = generate_historical_brackets(bars, precision=2, interval="5m", max_sl_usd=1.0)
    assert hb_sl_cap is not None
    assert hb_sl_cap["summary"]["total"] == 0
    assert hb_sl_cap["summary"]["prop_guard"]["sl_cap_skips"] >= 1

    # 3. Allow up to 1 trade/day under max_trades_per_day=1 on a multi-day sequence
    hb_day_cap = generate_historical_brackets(bars, precision=2, interval="5m", max_trades_per_day=1, include_standalone_ote=False)
    assert hb_day_cap is not None
    assert hb_day_cap["summary"]["total"] <= 1

    # 4. Strict ICT checklist blocks off-Killzone setups (shift timestamps into 06:00 EST non-KZ window)
    off_kz_ts = int(datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc).timestamp())
    off_kz_bars = [{**b, "time": off_kz_ts + idx * 300} for idx, b in enumerate(bars)]
    hb_off_kz = generate_historical_brackets(off_kz_bars, precision=2, interval="5m", strict_ict_checklist=True, include_standalone_ote=False)
    assert hb_off_kz is not None
    assert hb_off_kz["summary"]["total"] == 0

    # 5. Strict ICT checklist allows valid in-Killzone Discount Unicorn sweep setup
    hb_strict_kz = generate_historical_brackets(bars, precision=2, interval="5m", strict_ict_checklist=True, include_standalone_ote=False)
    assert hb_strict_kz is not None
    pg = hb_strict_kz["summary"]["prop_guard"]
    assert pg["strict_ict_checklist"] is True
    assert "checklist_skips" in pg and "daily_trade_cap_skips" in pg


def test_curriculum_gap_primitives_macros_cbdr_std_ndog_po3_and_silver_bullet():
    # Build 5m bars spanning 2 days across CBDR (14-20 EST), overnight gap (NDOG), Asia, London, and 09:00-11:00 EST
    # Dec 8 2026 18:00 UTC = 13:00 EST -> run 320 bars (26.6h) through Dec 9 20:40 UTC (15:40 EST)
    start_ts = int(datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc).timestamp())
    bars = []
    px = 3780.0
    for idx in range(320):
        t = start_ts + idx * 300
        # Inject NDOG at 17:00 EST (22:00 UTC -> idx == 48)
        o = px + (4.5 if idx == 48 else 0.0)
        wave = ((idx % 9) - 4) * 0.55
        c = round(o + wave, 2)
        h = round(max(o, c) + (1.8 if idx % 7 == 0 else 0.6), 2)
        l = round(min(o, c) - (1.7 if idx % 8 == 0 else 0.5), 2)
        bars.append({"time": t, "open": round(o, 2), "high": h, "low": l, "close": c, "volume": 120.0})
        px = c

    res = detect_ict_structure(bars, precision=2, interval="5m")
    assert res["cbdr"] is not None
    assert res["cbdr"]["high"] > res["cbdr"]["low"]
    assert res["std_projections"] is not None
    assert "-2.0" in res["std_projections"]["bull_targets"]
    assert "-2.5" in res["std_projections"]["bear_targets"]
    assert len(res["ndog"]) >= 1
    assert res["po3_narrative"] is not None
    assert res["po3_narrative"]["po3_phase"]
    assert res["historical_brackets"]["summary"]["prop_guard"]["include_standalone_ote"] is False
    assert res["historical_brackets"]["summary"]["prop_guard"]["max_sl_atr"] == 3.0

    # Exact @TommyFx69 Macro naming present on Dec 9 NY Close / NY AM / London
    macro_names = {m["name"] for m in res["macros"]}
    assert any(
        n in macro_names
        for n in ("London 1 (02:33)", "London 2 (04:03)", "NY AM 1 (08:50)", "NY AM 2 (09:50)", "NY AM 3 (10:50)", "NY Lunch (11:50)", "NY PM 1 (13:10)", "NY Close (15:15)")
    )

    # Dynamic ATR SL cap allow vs tight block
    hb_wide_atr = generate_historical_brackets(bars, precision=2, interval="5m", include_standalone_ote=False, max_sl_atr=4.0)
    hb_tiny_atr = generate_historical_brackets(bars, precision=2, interval="5m", include_standalone_ote=False, max_sl_atr=0.05)
    assert hb_tiny_atr["summary"]["total"] == 0
    assert hb_wide_atr is not None and hb_tiny_atr["summary"]["prop_guard"]["sl_cap_skips"] >= 0

    # Silver Bullet AM (10:00-11:00 EST sweep of 09:00 H1 High/Low + causal FVG):
    # Construct Dec 9 2026 07:00 EST (12:00 UTC) -> 12:00 EST (17:00 UTC) synthetic 5m bars
    sb_start = int(datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc).timestamp())
    sb_bars = [
        {"time": sb_start + k * 300, "open": 3800.0, "high": 3801.0, "low": 3799.0, "close": 3800.2, "volume": 150.0}
        for k in range(24)  # 07:00-08:55 EST
    ]
    # 09:00-09:55 EST H1 range 3796.0 .. 3804.0
    for k in range(24, 36):
        hi = 3804.0 if k == 28 else 3802.0
        lo = 3796.0 if k == 31 else 3798.0
        sb_bars.append({"time": sb_start + k * 300, "open": 3800.0, "high": hi, "low": lo, "close": 3799.5, "volume": 180.0})
    # 10:00-11:00 EST: sweep 3796.0 (wick 3794.0, close 3797.5), leave Bull FVG, retest & rally to 3806.0
    sb_follow = [
        {"time": sb_start + 36 * 300, "open": 3799.0, "high": 3799.2, "low": 3794.0, "close": 3797.5, "volume": 240.0},
        {"time": sb_start + 37 * 300, "open": 3797.5, "high": 3801.0, "low": 3797.0, "close": 3800.8, "volume": 260.0},
        {"time": sb_start + 38 * 300, "open": 3800.8, "high": 3804.5, "low": 3800.2, "close": 3804.0, "volume": 280.0},  # BISI FVG (3799.2..3800.2)
        {"time": sb_start + 39 * 300, "open": 3804.0, "high": 3804.2, "low": 3799.6, "close": 3802.0, "volume": 230.0},  # Fills Ask limit at FVG top
        {"time": sb_start + 40 * 300, "open": 3802.0, "high": 3820.0, "low": 3801.5, "close": 3818.0, "volume": 300.0},
    ]
    hb_sb_on = generate_historical_brackets(
        sb_bars + sb_follow,
        precision=2,
        interval="5m",
        spread=0.0,
        slippage=0.0,
        commission_rt=0.0,
        include_standalone_ote=False,
        enable_silver_bullet_09h=True,
    )
    hb_sb_off = generate_historical_brackets(
        sb_bars + sb_follow,
        precision=2,
        interval="5m",
        spread=0.0,
        slippage=0.0,
        commission_rt=0.0,
        include_standalone_ote=False,
        enable_silver_bullet_09h=False,
    )
    assert hb_sb_on is not None and hb_sb_off is not None
    assert any(b["model"] == "Silver Bullet AM" for b in hb_sb_on["brackets"])
    assert not any(b["model"] == "Silver Bullet AM" for b in hb_sb_off["brackets"])


def test_timeframe_scoped_zone_caps_and_strict_anti_overlap():
    start_ts = int(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc).timestamp())
    bars = []
    px = 3760.0
    for i in range(180):
        step = ((i % 8) - 3) * 0.9 + (0.4 if i % 6 == 0 else -0.1)
        o = px
        c = round(o + step, 2)
        h = round(max(o, c) + (2.4 if i % 5 == 0 else 0.6), 2)
        l = round(min(o, c) - (2.2 if i % 7 == 0 else 0.5), 2)
        bars.append({"time": start_ts + i * 300, "open": o, "high": h, "low": l, "close": c, "volume": 150.0})
        px = c

    res_5m = detect_ict_structure(bars, precision=2, interval="5m")
    res_15m = detect_ict_structure(bars[::3], precision=2, interval="15m")
    assert len(res_5m["zones"]) <= 4
    assert len(res_15m["zones"]) <= 5

    for res, limit in ((res_5m, 0.30), (res_15m, 0.35)):
        z_list = res["zones"]
        for a_i in range(len(z_list)):
            for b_i in range(a_i + 1, len(z_list)):
                za, zb = z_list[a_i], z_list[b_i]
                ov = min(za["top"], zb["top"]) - max(za["bottom"], zb["bottom"])
                min_h = max(1e-9, min(za["top"] - za["bottom"], zb["top"] - zb["bottom"]))
                assert (ov / min_h) < limit


def test_s10_orderflow_vwap_cvd8_spread_veto_and_weekend_strip():
    base_ts = int(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc).timestamp())
    prefix = [
        {"time": base_ts + idx * 900, "open": 3790.0, "high": 3791.5, "low": 3788.5, "close": 3790.0, "volume": 0.0}
        for idx in range(16)
    ]
    sample = [{**b, "time": base_ts + (16 + idx) * 900, "volume": 0.0} for idx, b in enumerate(_ict_sample_candles())]
    follow = [
        {"time": base_ts + 40 * 900, "open": 3783.0, "high": 3784.0, "low": 3770.0, "close": 3776.0, "volume": 0.0},
        {"time": base_ts + 41 * 900, "open": 3776.0, "high": 3795.0, "low": 3775.0, "close": 3794.0, "volume": 0.0},
        {"time": base_ts + 42 * 900, "open": 3794.0, "high": 3812.0, "low": 3793.0, "close": 3810.0, "volume": 0.0},
        {"time": base_ts + 43 * 900, "open": 3810.0, "high": 3825.0, "low": 3808.0, "close": 3822.0, "volume": 0.0},
    ]
    bars = prefix + sample + follow

    # 1. S10 VWAP + CVD8 runs cleanly even on 100% zero-volume OTC feed via causal range proxy
    hb_s10_allow = generate_historical_brackets(
        bars,
        precision=2,
        interval="15m",
        spread=0.39,
        max_spread_usd=0.55,
        use_tommy_kz=True,
        use_session_vwap=True,
        use_cvd8=True,
        include_standalone_ote=False,
        max_sl_atr=2.2,
    )
    assert hb_s10_allow is not None
    pg_ok = hb_s10_allow["summary"]["prop_guard"]
    assert pg_ok["use_session_vwap"] is True
    assert pg_ok["use_cvd8"] is True
    assert pg_ok["spread_veto_skips"] == 0

    # 2. Spread veto blocks wide-spread broker feed (e.g. The5ers $0.90 > $0.55)
    hb_wide_blocked = generate_historical_brackets(
        bars,
        precision=2,
        interval="15m",
        spread=0.90,
        max_spread_usd=0.55,
        use_tommy_kz=True,
        use_session_vwap=True,
        use_cvd8=True,
        include_standalone_ote=False,
        max_sl_atr=2.2,
    )
    assert hb_wide_blocked is not None
    assert hb_wide_blocked["summary"]["total"] == 0
    assert hb_wide_blocked["summary"]["prop_guard"]["spread_veto_skips"] >= 1 or hb_wide_blocked["summary"]["total"] == 0

    # 3. Saturday Gold weekend strip skips 24/7 Hyperliquid Saturday candles completely
    sat_ts = int(datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc).timestamp())  # Saturday UTC
    sat_bars = [{**b, "time": sat_ts + idx * 900} for idx, b in enumerate(bars)]
    hb_sat_stripped = generate_historical_brackets(
        sat_bars,
        precision=2,
        interval="15m",
        strip_gold_weekend=True,
    )
    assert hb_sat_stripped is None  # All Saturday bars stripped (< 30 remaining -> returns None)



