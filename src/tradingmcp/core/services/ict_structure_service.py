"""ICT / SMC Auto-Structure Detector, Dealing Range OTE, 5-Question Read, and Annotation Normalizer.

Implements pure-Python, causal market-structure detection matching the desk's
playbook:
  - 3-candle Swing Highs & Swing Lows (middle candle strictly extreme)
  - Previous Day High/Low (PDH / PDL) and nearest unswept BSL / SSL
  - Fair Value Gaps (BISI / SIBI) with 50% Consequent Encroachment (C.E.),
    Inversion FVGs (iFVG), and Balanced Price Ranges (BPR)
  - Order Blocks (OB), Breaker Blocks (BB), and Unicorn overlaps (BB + FVG)
  - Market Structure Shifts (MSS / BOS)
  - Dealing Range Premium / Equilibrium (50%) / Discount + OTE (0.62, 0.705, 0.79)
  - 5-Question Desk Read (What Just Happened, Who's In Control, What Levels Matter,
    What Could Happen Next, Where Do We Stand)
"""
from __future__ import annotations

import bisect
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Union
from zoneinfo import ZoneInfo

from tradingmcp.core.services.indicators_calc import calc_atr, calc_ema, calc_rsi


def _r(val: float, precision: int) -> float:
    return round(float(val), precision)


def _detect_3bar_swings(candles: list[dict[str, Any]], precision: int) -> list[dict[str, Any]]:
    """3-candle Swing High / Swing Low (middle candle is strictly extreme)."""
    swings: list[dict[str, Any]] = []
    if len(candles) < 3:
        return swings
    for i in range(1, len(candles) - 1):
        prev_b, cur_b, next_b = candles[i - 1], candles[i], candles[i + 1]
        if cur_b["high"] > prev_b["high"] and cur_b["high"] > next_b["high"]:
            swings.append({
                "kind": "SH",
                "idx": i,
                "time": cur_b["time"],
                "price": _r(cur_b["high"], precision),
            })
        if cur_b["low"] < prev_b["low"] and cur_b["low"] < next_b["low"]:
            swings.append({
                "kind": "SL",
                "idx": i,
                "time": cur_b["time"],
                "price": _r(cur_b["low"], precision),
            })
    return swings


_NY_TZ = ZoneInfo("America/New_York")


def _ict_trading_day(ts_sec: int) -> str:
    """Return NY FX/Gold trading date rolling cleanly at 17:00 EST (New York close)."""
    ny_dt = datetime.fromtimestamp(int(ts_sec), tz=timezone.utc).astimezone(_NY_TZ)
    return (ny_dt + timedelta(hours=7)).strftime("%Y-%m-%d")


def _compute_pdh_pdl(candles: list[dict[str, Any]], precision: int) -> tuple[Optional[float], Optional[float], Optional[int], Optional[int]]:
    if not candles:
        return None, None, None, None
    by_day: dict[str, tuple[float, float, int, int]] = {}
    day_order: list[str] = []
    for b in candles:
        d = _ict_trading_day(int(b["time"]))
        hi, lo, t_val = float(b["high"]), float(b["low"]), int(b["time"])
        if d not in by_day:
            by_day[d] = (hi, lo, t_val, t_val)
            day_order.append(d)
        else:
            p_hi, p_lo, t_hi, t_lo = by_day[d]
            if hi > p_hi:
                p_hi, t_hi = hi, t_val
            if lo < p_lo:
                p_lo, t_lo = lo, t_val
            by_day[d] = (p_hi, p_lo, t_hi, t_lo)
    if len(day_order) < 2:
        return None, None, None, None
    prev_day = day_order[-2]
    pdh, pdl, pdh_t, pdl_t = by_day[prev_day]
    return _r(pdh, precision), _r(pdl, precision), pdh_t, pdl_t


def _detect_fvgs_and_bpr(
    candles: list[dict[str, Any]],
    atr_vals: list[Optional[float]],
    precision: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    fvgs: list[dict[str, Any]] = []
    if len(candles) < 5:
        return fvgs, []

    last_time = int(candles[-1]["time"])
    bar_step = max(60, int(candles[-1]["time"]) - int(candles[-2]["time"]))
    max_span = bar_step * 18
    min_idx = max(2, len(candles) - 160)
    for i in range(min_idx, len(candles)):
        c1, c3 = candles[i - 2], candles[i]
        atr_ref = atr_vals[i] if i < len(atr_vals) and atr_vals[i] else max(1e-6, abs(candles[i]["high"] - candles[i]["low"]))
        min_gap = atr_ref * 0.35

        if c3["low"] > c1["high"] + min_gap:
            top = _r(c3["low"], precision)
            bot = _r(c1["high"], precision)
            t1 = int(c1["time"])
            fvgs.append({
                "kind": "FVG",
                "direction": "BULL",
                "label": "BISI FVG",
                "idx": i,
                "t1": t1,
                "t2": min(last_time, t1 + max_span),
                "top": top,
                "bottom": bot,
                "mid": _r((top + bot) / 2.0, precision),
                "inverted": False,
                "mitigated": False,
            })
        elif c3["high"] < c1["low"] - min_gap:
            top = _r(c1["low"], precision)
            bot = _r(c3["high"], precision)
            t1 = int(c1["time"])
            fvgs.append({
                "kind": "FVG",
                "direction": "BEAR",
                "label": "SIBI FVG",
                "idx": i,
                "t1": t1,
                "t2": min(last_time, t1 + max_span),
                "top": top,
                "bottom": bot,
                "mid": _r((top + bot) / 2.0, precision),
                "inverted": False,
                "mitigated": False,
            })

    # Track inversion (iFVG) and full mitigation over subsequent bars
    for f in fvgs:
        f_cap = min(last_time, f["t1"] + max_span)
        for k in range(f["idx"] + 1, len(candles)):
            bar = candles[k]
            bar_t = int(bar["time"])
            if f["direction"] == "BULL" and not f["inverted"]:
                if bar["close"] < f["bottom"]:
                    f["inverted"] = True
                    f["kind"] = "iFVG"
                    f["direction"] = "BEAR"
                    f["label"] = "Bear iFVG"
                elif bar["low"] <= f["bottom"]:
                    f["mitigated"] = True
                    f["t2"] = min(f_cap, bar_t)
                    break
            elif f["direction"] == "BEAR" and not f["inverted"]:
                if bar["close"] > f["top"]:
                    f["inverted"] = True
                    f["kind"] = "iFVG"
                    f["direction"] = "BULL"
                    f["label"] = "Bull iFVG"
                elif bar["high"] >= f["top"]:
                    f["mitigated"] = True
                    f["t2"] = min(f_cap, bar_t)
                    break
            else:
                if f["direction"] == "BEAR" and bar["close"] > f["top"]:
                    f["mitigated"] = True
                    f["t2"] = min(f_cap, bar_t)
                    break
                elif f["direction"] == "BULL" and bar["close"] < f["bottom"]:
                    f["mitigated"] = True
                    f["t2"] = min(f_cap, bar_t)
                    break

    # Detect Balanced Price Ranges (overlapping recent Bull + Bear FVGs)
    bprs: list[dict[str, Any]] = []
    recent_fvgs = fvgs[-24:]
    for a_idx in range(len(recent_fvgs)):
        fa = recent_fvgs[a_idx]
        for b_idx in range(a_idx + 1, len(recent_fvgs)):
            fb = recent_fvgs[b_idx]
            if fb["idx"] - fa["idx"] > 12:
                continue
            if fa["label"].startswith(("BISI", "Bull")) == fb["label"].startswith(("BISI", "Bull")):
                continue
            ov_top = min(fa["top"], fb["top"])
            ov_bot = max(fa["bottom"], fb["bottom"])
            if ov_top > ov_bot:
                t1 = min(fa["t1"], fb["t1"])
                bprs.append({
                    "kind": "BPR",
                    "direction": fb["direction"],
                    "label": "BPR",
                    "t1": t1,
                    "t2": min(last_time, t1 + max_span),
                    "top": _r(ov_top, precision),
                    "bottom": _r(ov_bot, precision),
                    "mid": _r((ov_top + ov_bot) / 2.0, precision),
                })

    active_fvgs = [
        {k: v for k, v in f.items() if k != "idx"}
        for f in fvgs[-40:]
        if not f["mitigated"]
    ]
    if not active_fvgs:
        inv = [f for f in fvgs if f["inverted"]]
        pool = inv[-1:] if inv else fvgs[-1:]
        active_fvgs = [{k: v for k, v in f.items() if k != "idx"} for f in pool]
    return active_fvgs[-2:], bprs[-1:]


def _detect_order_blocks_and_breakers(
    candles: list[dict[str, Any]],
    fvgs: list[dict[str, Any]],
    precision: int,
) -> list[dict[str, Any]]:
    obs: list[dict[str, Any]] = []
    if len(candles) < 8:
        return obs

    bodies = [abs(b["close"] - b["open"]) for b in candles]
    avg_body = sum(bodies[-60:]) / max(1, len(bodies[-60:]))
    last_time = int(candles[-1]["time"])
    bar_step = max(60, int(candles[-1]["time"]) - int(candles[-2]["time"]))
    max_span = bar_step * 18
    start_idx = max(1, len(candles) - 160)

    for i in range(start_idx, len(candles) - 2):
        cur = candles[i]
        nxt = candles[i + 1]
        nxt2 = candles[i + 2]
        nxt_body = abs(nxt["close"] - nxt["open"])
        if nxt_body < avg_body * 1.15:
            continue

        t1 = int(cur["time"])
        # Bullish OB: bearish candle followed by strong bullish displacement
        if cur["close"] < cur["open"] and nxt["close"] > nxt["open"] and nxt2["close"] > cur["high"]:
            top = _r(cur["open"], precision)
            bot = _r(cur["low"], precision)
            if top > bot:
                obs.append({
                    "kind": "OB",
                    "direction": "BULL",
                    "label": "Bull OB",
                    "idx": i,
                    "t1": t1,
                    "t2": min(last_time, t1 + max_span),
                    "top": top,
                    "bottom": bot,
                    "mid": _r((top + bot) / 2.0, precision),
                    "unicorn": False,
                })
        # Bearish OB: bullish candle followed by strong bearish displacement
        elif cur["close"] > cur["open"] and nxt["close"] < nxt["open"] and nxt2["close"] < cur["low"]:
            top = _r(cur["high"], precision)
            bot = _r(cur["open"], precision)
            if top > bot:
                obs.append({
                    "kind": "OB",
                    "direction": "BEAR",
                    "label": "Bear OB",
                    "idx": i,
                    "t1": t1,
                    "t2": min(last_time, t1 + max_span),
                    "top": top,
                    "bottom": bot,
                    "mid": _r((top + bot) / 2.0, precision),
                    "unicorn": False,
                })

    # Upgrade breached OBs into Breaker Blocks (BB), track retest mitigation, and detect Unicorn (BB + FVG)
    cleaned: list[dict[str, Any]] = []
    for ob in obs[-20:]:
        broken_dir: Optional[str] = None
        broken_at: Optional[int] = None
        ob_cap = min(last_time, ob["t1"] + max_span)
        for k in range(ob["idx"] + 3, len(candles)):
            c = candles[k]["close"]
            if ob["direction"] == "BULL" and c < ob["bottom"]:
                broken_dir = "BEAR"
                broken_at = k
                break
            if ob["direction"] == "BEAR" and c > ob["top"]:
                broken_dir = "BULL"
                broken_at = k
                break
        if broken_dir and broken_at is not None:
            ob["kind"] = "BB"
            ob["direction"] = broken_dir
            ob["label"] = f"{'Bull' if broken_dir == 'BULL' else 'Bear'} BB"
            for k in range(broken_at + 1, len(candles)):
                bar = candles[k]
                if (broken_dir == "BULL" and bar["low"] <= ob["top"]) or (broken_dir == "BEAR" and bar["high"] >= ob["bottom"]):
                    ob["t2"] = min(ob_cap, int(bar["time"]))
                    break
            for f in fvgs:
                if f["direction"] == broken_dir and min(ob["top"], f["top"]) > max(ob["bottom"], f["bottom"]):
                    ob["kind"] = "UNICORN"
                    ob["unicorn"] = True
                    ob["label"] = f"{'Bull' if broken_dir == 'BULL' else 'Bear'} Unicorn"
                    break
        else:
            for k in range(ob["idx"] + 3, len(candles)):
                bar = candles[k]
                if (ob["direction"] == "BULL" and bar["low"] <= ob["top"]) or (ob["direction"] == "BEAR" and bar["high"] >= ob["bottom"]):
                    ob["t2"] = min(ob_cap, int(bar["time"]))
                    break
        cleaned.append({k: v for k, v in ob.items() if k != "idx"})

    return cleaned[-2:]


def _prune_overlapping_zones(
    zones: list[dict[str, Any]],
    max_total: int = 2,
    cur_close: Optional[float] = None,
    atr_ref: Optional[float] = None,
    recent_after_time: Optional[int] = None,
    max_overlap_ratio: float = 0.35,
) -> list[dict[str, Any]]:
    """Keep top-priority, localized, non-overlapping ICT zones scaled cleanly per timeframe."""
    priority = {"UNICORN": 5, "BPR": 4, "FVG": 3, "BB": 2, "OB": 1, "iFVG": 0}
    atr = max(float(atr_ref), 1e-6) if atr_ref is not None else None

    def _score(z: dict[str, Any]) -> tuple[int, int, int, float, int]:
        in_window = 1 if (recent_after_time is None or int(z.get("t1") or 0) >= recent_after_time) else 0
        near_price = 1
        neg_dist = 0.0
        if cur_close is not None and atr is not None:
            dist = abs(float(z.get("mid", (float(z["top"]) + float(z["bottom"])) / 2.0)) - cur_close)
            near_price = 1 if dist <= atr * 4.5 else 0
            neg_dist = -dist
        return (
            in_window,
            near_price,
            priority.get(str(z.get("kind") or ""), 0),
            neg_dist,
            int(z.get("t1") or 0),
        )

    ordered = sorted(zones, key=_score, reverse=True)
    kept: list[dict[str, Any]] = []
    seen_dirs: set[str] = set()

    def _overlaps(cand: dict[str, Any]) -> bool:
        c_top = float(cand["top"])
        c_bot = float(cand["bottom"])
        c_h = max(1e-9, c_top - c_bot)
        for k in kept:
            k_top = float(k["top"])
            k_bot = float(k["bottom"])
            ov = min(c_top, k_top) - max(c_bot, k_bot)
            if ov > 0 and (ov / min(c_h, max(1e-9, k_top - k_bot))) >= max_overlap_ratio:
                return True
        return False

    # Pass 1: pick at most 1 best BULL and 1 best BEAR PDA zone
    for cand in ordered:
        d = str(cand.get("direction") or "")
        if d in seen_dirs or _overlaps(cand):
            continue
        kept.append(cand)
        if d:
            seen_dirs.add(d)
        if len(kept) >= max_total:
            break

    # Pass 2: fill remaining budget if only one direction was present
    if len(kept) < max_total:
        for cand in ordered:
            if cand in kept or _overlaps(cand):
                continue
            kept.append(cand)
            if len(kept) >= max_total:
                break

    kept.sort(key=lambda z: int(z.get("t1") or 0))
    return kept


def _filter_prominent_swings(
    swings: list[dict[str, Any]],
    atr_ref: float,
    min_bar_gap: int = 3,
) -> list[dict[str, Any]]:
    """Filter out adjacent micro-swings so MSS/BOS reflects structural breaks."""
    if not swings:
        return []
    kept: list[dict[str, Any]] = []
    last_by_kind: dict[str, dict[str, Any]] = {}
    for s in swings:
        kind = s["kind"]
        prev = last_by_kind.get(kind)
        if prev is not None:
            gap = int(s["idx"]) - int(prev["idx"])
            pdiff = abs(float(s["price"]) - float(prev["price"]))
            if gap < min_bar_gap and pdiff < atr_ref * 0.35:
                # Keep the more extreme swing
                is_more_extreme = (
                    (kind == "SH" and s["price"] > prev["price"])
                    or (kind == "SL" and s["price"] < prev["price"])
                )
                if is_more_extreme:
                    kept = [x for x in kept if x is not prev]
                    kept.append(s)
                    last_by_kind[kind] = s
                continue
        kept.append(s)
        last_by_kind[kind] = s
    return kept


def _detect_sessions(
    candles: list[dict[str, Any]],
    interval: str,
    precision: int,
) -> list[dict[str, Any]]:
    """Detect ICT Killzones (EST): Asia (20-00), London (02-05), Forex NY Open (07-10), NY PM (13:30-16:00)."""
    if interval not in {"5m", "15m", "30m", "1h"} or not candles:
        return []
    ny_tz = _NY_TZ
    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    day_order: list[str] = []

    for idx, b in enumerate(candles):
        ny_dt = datetime.fromtimestamp(b["time"], tz=timezone.utc).astimezone(ny_tz)
        hr, mn = ny_dt.hour, ny_dt.minute
        mins = hr * 60 + mn
        kind: Optional[str] = None
        name = ""
        trade_day = ny_dt.strftime("%Y-%m-%d")

        if hr >= 20:
            kind = "ASIA"
            name = "Asia"
            trade_day = (ny_dt + timedelta(days=1)).strftime("%Y-%m-%d")
        elif 120 <= mins < 300:
            kind = "LONDON"
            name = "London"
        elif 420 <= mins < 660:
            kind = "NY"
            name = "New York"
        elif 810 <= mins < 960:
            kind = "NY_PM"
            name = "NY PM"

        if not kind:
            continue
        if trade_day not in day_order:
            day_order.append(trade_day)
        key = (trade_day, kind)
        entry = buckets.get(key)
        if entry is None:
            buckets[key] = {
                "name": name,
                "kind": kind,
                "day": trade_day,
                "t1": int(b["time"]),
                "t2": int(b["time"]),
                "end_idx": idx,
                "high": float(b["high"]),
                "low": float(b["low"]),
                "count": 1,
            }
        else:
            entry["t2"] = int(b["time"])
            entry["end_idx"] = idx
            entry["high"] = max(entry["high"], float(b["high"]))
            entry["low"] = min(entry["low"], float(b["low"]))
            entry["count"] += 1

    recent_days = set(day_order[-2:])
    min_bars = 1 if interval == "1h" else 2
    last_time = int(candles[-1]["time"])
    sessions: list[dict[str, Any]] = []
    for (_, _), entry in buckets.items():
        if entry["day"] not in recent_days or entry["count"] < min_bars:
            continue
        hi, lo = float(entry["high"]), float(entry["low"])
        hi_ext_t2 = last_time
        lo_ext_t2 = last_time
        for k in range(entry["end_idx"] + 1, len(candles)):
            kb = candles[k]
            if hi_ext_t2 == last_time and float(kb["high"]) > hi:
                hi_ext_t2 = int(kb["time"])
            if lo_ext_t2 == last_time and float(kb["low"]) < lo:
                lo_ext_t2 = int(kb["time"])
            if hi_ext_t2 != last_time and lo_ext_t2 != last_time:
                break
        sessions.append({
            "name": entry["name"],
            "kind": entry["kind"],
            "t1": entry["t1"],
            "t2": entry["t2"],
            "high": _r(hi, precision),
            "low": _r(lo, precision),
            "hi_ext_t2": hi_ext_t2,
            "lo_ext_t2": lo_ext_t2,
        })
    sessions.sort(key=lambda s: s["t1"])
    return sessions


def _detect_macros(
    candles: list[dict[str, Any]],
    interval: str,
    precision: int,
) -> list[dict[str, Any]]:
    """Detect exact @TommyFx69 8 ICT Macro windows (EST) on 5m/15m charts."""
    if interval not in {"5m", "15m"} or not candles:
        return []
    ny_tz = _NY_TZ
    bar_minutes = 15 if interval == "15m" else 5
    bar_step = max(60, int(candles[-1]["time"]) - int(candles[-2]["time"])) if len(candles) >= 2 else bar_minutes * 60
    last_time = int(candles[-1]["time"])

    # Exact @TommyFx69 EST Macros: London 02:33-03:00, 04:03-04:30; NY AM 08:50-09:10, 09:50-10:10, 10:50-11:10;
    # NY Lunch + PM 11:50-12:10, 13:10-13:40, 15:15-15:45
    macro_defs = (
        ("LON_1", "London 1 (02:33)", "LONDON", 153, 180),
        ("LON_2", "London 2 (04:03)", "LONDON", 243, 270),
        ("NY_AM_1", "NY AM 1 (08:50)", "NY_AM", 530, 550),
        ("NY_AM_2", "NY AM 2 (09:50)", "NY_AM", 590, 610),
        ("NY_AM_3", "NY AM 3 (10:50)", "NY_AM", 650, 670),
        ("NY_LUNCH", "NY Lunch (11:50)", "NY_LUNCH", 710, 730),
        ("NY_PM_1", "NY PM 1 (13:10)", "NY_PM", 790, 820),
        ("NY_CLOSE", "NY Close (15:15)", "NY_PM", 915, 945),
    )

    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for idx, b in enumerate(candles):
        ny_dt = datetime.fromtimestamp(int(b["time"]), tz=timezone.utc).astimezone(ny_tz)
        b_start = ny_dt.hour * 60 + ny_dt.minute
        b_end = b_start + bar_minutes
        ny_day = ny_dt.strftime("%Y-%m-%d")
        for m_id, m_name, m_kind, w_start, w_end in macro_defs:
            if b_start < w_end and b_end > w_start:
                key = (ny_day, m_id)
                entry = buckets.get(key)
                if entry is None:
                    buckets[key] = {
                        "name": m_name,
                        "kind": m_kind,
                        "t1": int(b["time"]),
                        "t2": int(b["time"]),
                        "end_idx": idx,
                        "high": float(b["high"]),
                        "low": float(b["low"]),
                    }
                else:
                    entry["t2"] = int(b["time"])
                    entry["end_idx"] = idx
                    entry["high"] = max(entry["high"], float(b["high"]))
                    entry["low"] = min(entry["low"], float(b["low"]))
                break

    ordered = sorted(buckets.values(), key=lambda m: m["t1"])[-6:]
    macros: list[dict[str, Any]] = []
    for entry in ordered:
        hi, lo = float(entry["high"]), float(entry["low"])
        cap_t = min(last_time, entry["t2"] + bar_step * 24)
        hi_ext_t2 = cap_t
        lo_ext_t2 = cap_t
        for k in range(entry["end_idx"] + 1, len(candles)):
            kb = candles[k]
            kt = int(kb["time"])
            if kt > cap_t:
                break
            if hi_ext_t2 == cap_t and float(kb["high"]) > hi:
                hi_ext_t2 = kt
            if lo_ext_t2 == cap_t and float(kb["low"]) < lo:
                lo_ext_t2 = kt
            if hi_ext_t2 != cap_t and lo_ext_t2 != cap_t:
                break
        macros.append({
            "name": entry["name"],
            "kind": entry["kind"],
            "t1": entry["t1"],
            "t2": entry["t2"],
            "high": _r(hi, precision),
            "low": _r(lo, precision),
            "hi_ext_t2": hi_ext_t2,
            "lo_ext_t2": lo_ext_t2,
        })
    return macros


def _detect_mss(
    candles: list[dict[str, Any]],
    swings: list[dict[str, Any]],
    precision: int,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if len(swings) < 2 or not candles:
        return events

    last_sh: Optional[dict[str, Any]] = None
    last_sl: Optional[dict[str, Any]] = None
    swing_by_idx = {s["idx"]: s for s in swings}
    trend_bias: Optional[str] = None
    broken_sh: set[int] = set()
    broken_sl: set[int] = set()

    for i, bar in enumerate(candles):
        if i - 1 in swing_by_idx:
            s = swing_by_idx[i - 1]
            if s["kind"] == "SH":
                last_sh = s
            else:
                last_sl = s

        if last_sh and last_sh["idx"] not in broken_sh and bar["close"] > last_sh["price"]:
            broken_sh.add(last_sh["idx"])
            label = "MSS" if trend_bias == "BEAR" else "BOS"
            trend_bias = "BULL"
            events.append({
                "t1": last_sh["time"],
                "t2": bar["time"],
                "price": _r(last_sh["price"], precision),
                "direction": "BULL",
                "label": f"Bull {label}",
            })
        elif last_sl and last_sl["idx"] not in broken_sl and bar["close"] < last_sl["price"]:
            broken_sl.add(last_sl["idx"])
            label = "MSS" if trend_bias == "BULL" else "BOS"
            trend_bias = "BEAR"
            events.append({
                "t1": last_sl["time"],
                "t2": bar["time"],
                "price": _r(last_sl["price"], precision),
                "direction": "BEAR",
                "label": f"Bear {label}",
            })
    return events[-4:]


def _compute_dealing_range(
    candles: list[dict[str, Any]],
    swings: list[dict[str, Any]],
    precision: int,
) -> Optional[dict[str, Any]]:
    if len(candles) < 10:
        return None
    recent = candles[-min(160, len(candles)):]
    min_t = recent[0]["time"]
    recent_sh = [s for s in swings if s["kind"] == "SH" and s["time"] >= min_t]
    recent_sl = [s for s in swings if s["kind"] == "SL" and s["time"] >= min_t]

    if recent_sh and recent_sl:
        hi_s = max(recent_sh, key=lambda s: s["price"])
        lo_s = min(recent_sl, key=lambda s: s["price"])
        high_p, low_p = hi_s["price"], lo_s["price"]
        direction = "BULL" if lo_s["time"] < hi_s["time"] else "BEAR"
        t1 = min(hi_s["time"], lo_s["time"])
    else:
        high_p = _r(max(b["high"] for b in recent), precision)
        low_p = _r(min(b["low"] for b in recent), precision)
        direction = "BULL"
        t1 = recent[0]["time"]

    span = high_p - low_p
    if span <= 0:
        return None

    eq = _r(low_p + 0.5 * span, precision)
    if direction == "BULL":
        ote_62 = _r(high_p - 0.62 * span, precision)
        ote_705 = _r(high_p - 0.705 * span, precision)
        ote_79 = _r(high_p - 0.79 * span, precision)
    else:
        ote_62 = _r(low_p + 0.62 * span, precision)
        ote_705 = _r(low_p + 0.705 * span, precision)
        ote_79 = _r(low_p + 0.79 * span, precision)

    cur_close = candles[-1]["close"]
    pos_pct = (cur_close - low_p) / span * 100.0
    if pos_pct >= 79.0:
        zone = "DEEP_PREMIUM"
    elif pos_pct >= 52.0:
        zone = "PREMIUM"
    elif pos_pct <= 21.0:
        zone = "DEEP_DISCOUNT"
    elif pos_pct <= 48.0:
        zone = "DISCOUNT"
    else:
        zone = "EQUILIBRIUM"

    return {
        "t1": t1,
        "t2": candles[-1]["time"],
        "high": _r(high_p, precision),
        "low": _r(low_p, precision),
        "equilibrium": eq,
        "direction": direction,
        "ote_62": ote_62,
        "ote_705": ote_705,
        "ote_79": ote_79,
        "position_pct": round(pos_pct, 1),
        "current_zone": zone,
    }


def _detect_cisd(
    candles: list[dict[str, Any]],
    side: str,
    anchor_idx: int,
    precision: int,
) -> Optional[dict[str, Any]]:
    """Find the Change in State of Delivery (open of last opposing candle before displacement)."""
    if len(candles) < 4:
        return None
    start = max(1, anchor_idx - 25)
    end = min(len(candles) - 1, anchor_idx)
    last_time = candles[-1]["time"]
    if side == "LONG":
        for idx in range(end - 1, start - 1, -1):
            cur = candles[idx]
            nxt = candles[idx + 1]
            if cur["close"] < cur["open"] and nxt["close"] > cur["open"]:
                return {
                    "price": _r(cur["open"], precision),
                    "t1": cur["time"],
                    "t2": last_time,
                    "label": "CISD",
                    "color": "#10b981",
                    "style": "dashed",
                }
    else:
        for idx in range(end - 1, start - 1, -1):
            cur = candles[idx]
            nxt = candles[idx + 1]
            if cur["close"] > cur["open"] and nxt["close"] < cur["open"]:
                return {
                    "price": _r(cur["open"], precision),
                    "t1": cur["time"],
                    "t2": last_time,
                    "label": "CISD",
                    "color": "#ef5350",
                    "style": "dashed",
                }
    return None


def _detect_auto_setup_concept(
    candles: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    mss_events: list[dict[str, Any]],
    levels: list[dict[str, Any]],
    dealing_range: Optional[dict[str, Any]],
    sessions: list[dict[str, Any]],
    last_atr: float,
    precision: int,
    interval: str,
) -> Optional[dict[str, Any]]:
    """Build causal GTrader A+ setup box, numbered Chart-Example callouts, CISD, and 7-point checklist."""
    if len(candles) < 12:
        return None

    atr = max(last_atr, abs(candles[-1]["close"]) * 0.0005, 1e-4)
    cur_bar = candles[-1]
    cur_close = float(cur_bar["close"])
    bar_step = int(cur_bar["time"] - candles[-2]["time"]) if len(candles) >= 2 else 300
    bar_step = max(60, bar_step)

    if mss_events:
        side = "LONG" if mss_events[-1]["direction"] == "BULL" else "SHORT"
    elif dealing_range:
        side = "LONG" if dealing_range["direction"] == "BULL" else "SHORT"
    else:
        side = "LONG" if cur_close >= candles[0]["open"] else "SHORT"

    dir_key = "BULL" if side == "LONG" else "BEAR"
    recent_start = max(0, len(candles) - 65)
    recent_slice = candles[recent_start:]
    if side == "LONG":
        rel_idx = min(range(len(recent_slice)), key=lambda i: float(recent_slice[i]["low"]))
    else:
        rel_idx = max(range(len(recent_slice)), key=lambda i: float(recent_slice[i]["high"]))
    sweep_idx = recent_start + rel_idx
    sweep_bar = candles[sweep_idx]

    swept_level_name = ""
    level_refs = [(lv["label"], float(lv["price"])) for lv in levels]
    for s in sessions[-4:]:
        level_refs.append((f"{s['name']} High" if side == "SHORT" else f"{s['name']} Low", float(s["high"] if side == "SHORT" else s["low"])))
    if side == "LONG":
        for name, val in level_refs:
            if float(sweep_bar["low"]) <= val <= float(sweep_bar["high"]) + atr * 0.25:
                swept_level_name = name
                break
        sweep_label = f"Swept {swept_level_name}" if swept_level_name else "SSL Sweep + Rejection"
    else:
        for name, val in level_refs:
            if float(sweep_bar["high"]) >= val >= float(sweep_bar["low"]) - atr * 0.25:
                swept_level_name = name
                break
        sweep_label = f"Swept {swept_level_name}" if swept_level_name else "BSL Sweep + Rejection"

    cisd = _detect_cisd(candles, side, min(len(candles) - 1, sweep_idx + 12), precision)
    if cisd is None:
        cisd = _detect_cisd(candles, side, len(candles) - 1, precision)

    matching_zones = [z for z in zones if z.get("direction") == dir_key]
    unicorns = [z for z in matching_zones if z.get("kind") == "UNICORN"]
    bprs = [z for z in matching_zones if z.get("kind") == "BPR"]
    pda_zones = [z for z in matching_zones if z.get("kind") in {"FVG", "iFVG", "OB", "BB"}]

    ote_near_pda = False
    if dealing_range and pda_zones:
        ote_lo = min(dealing_range["ote_62"], dealing_range["ote_79"])
        ote_hi = max(dealing_range["ote_62"], dealing_range["ote_79"])
        for z in pda_zones:
            if min(float(z["top"]), ote_hi) >= max(float(z["bottom"]), ote_lo):
                ote_near_pda = True
                break

    if unicorns:
        model_name = "Unicorn (BB+FVG)"
        model_short = "Unicorn"
        chosen_zone = unicorns[-1]
    elif bprs:
        model_name = "Venom (BPR)"
        model_short = "Venom BPR"
        chosen_zone = bprs[-1]
    elif ote_near_pda:
        model_name = "OTE 0.705"
        model_short = "OTE"
        chosen_zone = pda_zones[-1]
    elif swept_level_name and cisd is not None:
        model_name = "Turtle Soup (CISD)"
        model_short = "Turtle Soup"
        chosen_zone = pda_zones[-1] if pda_zones else None
    else:
        model_name = "MSS + CISD Retest"
        model_short = "MSS Retest"
        chosen_zone = pda_zones[-1] if pda_zones else None

    # Compute strictly directional Entry, SL, TP1 (1R), TP2 (>= 2.0R)
    candidate_entry = cur_close
    if chosen_zone is not None and abs(float(chosen_zone["mid"]) - cur_close) <= atr * 3.0:
        candidate_entry = float(chosen_zone["top"] if side == "LONG" else chosen_zone["bottom"])
    elif cisd is not None and abs(float(cisd["price"]) - cur_close) <= atr * 2.5:
        candidate_entry = float(cisd["price"])

    if side == "LONG":
        entry = _r(min(cur_close + atr * 0.4, max(candidate_entry, cur_close - atr * 1.5)), precision)
        raw_risk = max(entry - (float(sweep_bar["low"]) - atr * 0.25), atr * 0.9)
        risk = min(raw_risk, atr * 4.5)
        stop = _r(entry - risk, precision)
        tp1 = _r(entry + risk, precision)
        erl_cands = [
            float(lv["price"]) for lv in levels if float(lv["price"]) > entry + risk * 1.9
        ]
        if dealing_range and dealing_range["high"] > entry + risk * 1.9:
            erl_cands.append(float(dealing_range["high"]))
        valid_tps = [p for p in erl_cands if 2.0 <= (p - entry) / risk <= 4.5]
        tp2 = _r(min(valid_tps), precision) if valid_tps else _r(entry + risk * 2.5, precision)
        if not (stop < entry < tp1 < tp2):
            stop = _r(entry - max(atr, 1e-4), precision)
            tp1 = _r(entry + abs(entry - stop), precision)
            tp2 = _r(entry + abs(entry - stop) * 2.0, precision)
    else:
        entry = _r(max(cur_close - atr * 0.4, min(candidate_entry, cur_close + atr * 1.5)), precision)
        raw_risk = max((float(sweep_bar["high"]) + atr * 0.25) - entry, atr * 0.9)
        risk = min(raw_risk, atr * 4.5)
        stop = _r(entry + risk, precision)
        tp1 = _r(entry - risk, precision)
        erl_cands = [
            float(lv["price"]) for lv in levels if float(lv["price"]) < entry - risk * 1.9
        ]
        if dealing_range and dealing_range["low"] < entry - risk * 1.9:
            erl_cands.append(float(dealing_range["low"]))
        valid_tps = [p for p in erl_cands if 2.0 <= (entry - p) / risk <= 4.5]
        tp2 = _r(max(valid_tps), precision) if valid_tps else _r(entry - risk * 2.5, precision)
        if not (tp2 < tp1 < entry < stop):
            stop = _r(entry + max(atr, 1e-4), precision)
            tp1 = _r(entry - abs(stop - entry), precision)
            tp2 = _r(entry - abs(stop - entry) * 2.0, precision)

    eff_risk = max(1e-6, abs(entry - stop))
    rr = round(abs(tp2 - entry) / eff_risk, 1)

    pos_t1 = candles[-min(14, len(candles))]["time"]
    pos_t2 = int(cur_bar["time"]) + bar_step * 10
    position = {
        "side": side,
        "t1": pos_t1,
        "t2": pos_t2,
        "entry": entry,
        "stop": stop,
        "tp1": tp1,
        "tp2": tp2,
        "label": model_short,
    }

    # Build 3 numbered GTrader / Chart-Example story callouts with curved arrow pointers
    callouts: list[dict[str, Any]] = [
        {
            "time": sweep_bar["time"],
            "price": _r(float(sweep_bar["low"]) - atr * 1.1 if side == "LONG" else float(sweep_bar["high"]) + atr * 1.1, precision),
            "text": f"1. {sweep_label}",
            "target_time": sweep_bar["time"],
            "target_price": _r(float(sweep_bar["low"]) if side == "LONG" else float(sweep_bar["high"]), precision),
            "color": "#3b82f6",
        },
    ]

    if mss_events:
        last_m = mss_events[-1]
        shift_label = f"2. {last_m['label']}" + (" + CISD" if cisd else "")
        shift_time = last_m["t2"]
        shift_price = float(last_m["price"])
    elif cisd:
        shift_label = "2. CISD Confirmed"
        shift_time = cisd["t1"]
        shift_price = float(cisd["price"])
    else:
        shift_label = f"2. Structure Shift ({interval})"
        shift_time = candles[-min(8, len(candles))]["time"]
        shift_price = entry

    callouts.append({
        "time": shift_time,
        "price": _r(shift_price + atr * 1.2 if side == "LONG" else shift_price - atr * 1.2, precision),
        "text": shift_label,
        "target_time": shift_time,
        "target_price": shift_price,
        "color": "#10b981" if side == "LONG" else "#ef4444",
    })

    entry_callout_t = candles[-min(24, len(candles))]["time"]
    callouts.append({
        "time": entry_callout_t,
        "price": _r(entry + atr * 1.3 if side == "LONG" else entry - atr * 1.3, precision),
        "text": f"3. {model_short} {side} (1:{rr:.1f})",
        "target_time": pos_t1,
        "target_price": entry,
        "color": "#f59e0b",
    })

    # Build 7-point GTrader A+ Setup Checklist
    ny_dt = datetime.fromtimestamp(int(cur_bar["time"]), tz=timezone.utc).astimezone(ZoneInfo("America/New_York"))
    hr = ny_dt.hour
    in_killzone = (hr >= 19) or (2 <= hr < 5) or (8 <= hr < 12) or (13 <= hr < 15)
    pos_pct = float(dealing_range["position_pct"]) if dealing_range else 50.0
    pd_aligned = (side == "LONG" and pos_pct <= 52.0) or (side == "SHORT" and pos_pct >= 48.0)
    checklist = [
        {
            "step": 1,
            "label": "Killzone / Time Window",
            "status": "PASS" if in_killzone else "WAIT",
            "detail": f"{ny_dt.strftime('%H:%M')} EST ({'Killzone active' if in_killzone else 'Outside KZ'})",
        },
        {
            "step": 2,
            "label": "Bias & P/D Zone",
            "status": "PASS" if pd_aligned else "WAIT",
            "detail": f"{dealing_range['current_zone']} ({pos_pct:.0f}%)" if dealing_range else side,
        },
        {
            "step": 3,
            "label": "Liquidity Sweep (ERL)",
            "status": "PASS" if swept_level_name else "WAIT",
            "detail": sweep_label,
        },
        {
            "step": 4,
            "label": "PD Array (FVG/OB/BPR)",
            "status": "PASS" if matching_zones else "WAIT",
            "detail": chosen_zone["label"] if chosen_zone else "Awaiting fresh PDA",
        },
        {
            "step": 5,
            "label": "MSS / CISD Confirmation",
            "status": "PASS" if (mss_events or cisd) else "WAIT",
            "detail": shift_label.replace("2. ", ""),
        },
        {
            "step": 6,
            "label": "A+ Entry Confluence",
            "status": "PASS" if (unicorns or bprs or ote_near_pda) else "WAIT",
            "detail": model_name,
        },
        {
            "step": 7,
            "label": "Risk & R:R >= 1:2",
            "status": "PASS" if rr >= 2.0 else "WAIT",
            "detail": f"SL {stop} / TP {tp2} (1:{rr:.1f})",
        },
    ]

    return {
        "model": model_name,
        "side": side,
        "position": position,
        "cisd": cisd,
        "callouts": callouts,
        "checklist": checklist,
        "score": sum(1 for c in checklist if c["status"] == "PASS"),
    }


def _detect_ndog_nwog(
    candles: list[dict[str, Any]],
    atr_vals: list[Optional[float]],
    precision: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Detect NDOG (17:00 EST daily open gaps) and NWOG (weekend open gaps) with 50% C.E. midpoints."""
    ndog_list: list[dict[str, Any]] = []
    nwog_list: list[dict[str, Any]] = []
    if len(candles) < 2:
        return ndog_list, nwog_list
    last_time = int(candles[-1]["time"])
    for idx in range(1, len(candles)):
        prev_b, cur_b = candles[idx - 1], candles[idx]
        t_prev, t_cur = int(prev_b["time"]), int(cur_b["time"])
        prev_c, cur_o = float(prev_b["close"]), float(cur_b["open"])
        atr_ref = atr_vals[idx] if idx < len(atr_vals) and atr_vals[idx] else max(abs(cur_o) * 0.001, 1e-4)
        gap_size = abs(cur_o - prev_c)
        dt_diff = t_cur - t_prev
        if dt_diff >= 3600 * 24:
            if gap_size >= float(atr_ref) * 0.15:
                top, bot = max(prev_c, cur_o), min(prev_c, cur_o)
                nwog_list.append({
                    "kind": "NWOG",
                    "t1": t_prev,
                    "t2": last_time,
                    "top": _r(top, precision),
                    "bottom": _r(bot, precision),
                    "ce_50": _r((top + bot) * 0.5, precision),
                    "gap_usd": _r(gap_size, precision),
                })
        elif _ict_trading_day(t_cur) != _ict_trading_day(t_prev):
            if gap_size >= float(atr_ref) * 0.25:
                top, bot = max(prev_c, cur_o), min(prev_c, cur_o)
                ndog_list.append({
                    "kind": "NDOG",
                    "t1": t_prev,
                    "t2": last_time,
                    "top": _r(top, precision),
                    "bottom": _r(bot, precision),
                    "ce_50": _r((top + bot) * 0.5, precision),
                    "gap_usd": _r(gap_size, precision),
                })
    return ndog_list, nwog_list


def _compute_cbdr_and_std_projections(
    candles: list[dict[str, Any]],
    interval: str,
    precision: int,
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    """Compute Central Bank Dealing Range (14:00-20:00 EST) and STD projections (-1, -2, -2.5, -4)."""
    if interval not in {"5m", "15m", "30m", "1h"} or len(candles) < 8:
        return None, None
    buckets: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for b in candles:
        ny_dt = datetime.fromtimestamp(int(b["time"]), tz=timezone.utc).astimezone(_NY_TZ)
        if 14 <= ny_dt.hour < 20:
            day_key = ny_dt.strftime("%Y-%m-%d")
            entry = buckets.get(day_key)
            if entry is None:
                order.append(day_key)
                buckets[day_key] = {
                    "day": day_key,
                    "t1": int(b["time"]),
                    "t2": int(b["time"]),
                    "high": float(b["high"]),
                    "low": float(b["low"]),
                    "bars": 1,
                }
            else:
                entry["t2"] = int(b["time"])
                entry["high"] = max(entry["high"], float(b["high"]))
                entry["low"] = min(entry["low"], float(b["low"]))
                entry["bars"] += 1
    valid = [buckets[d] for d in order if buckets[d]["bars"] >= 2]
    if not valid:
        return None, None
    latest = valid[-1]
    hi, lo = float(latest["high"]), float(latest["low"])
    span = max(1e-6, hi - lo)
    cbdr = {
        "day": latest["day"],
        "t1": latest["t1"],
        "t2": latest["t2"],
        "high": _r(hi, precision),
        "low": _r(lo, precision),
        "mid": _r((hi + lo) * 0.5, precision),
        "range_usd": _r(span, precision),
    }
    std_projections = {
        "anchor": "CBDR (14:00-20:00 EST)",
        "bull_targets": {
            "-1.0": _r(hi + 1.0 * span, precision),
            "-2.0": _r(hi + 2.0 * span, precision),
            "-2.5": _r(hi + 2.5 * span, precision),
            "-4.0": _r(hi + 4.0 * span, precision),
        },
        "bear_targets": {
            "-1.0": _r(lo - 1.0 * span, precision),
            "-2.0": _r(lo - 2.0 * span, precision),
            "-2.5": _r(lo - 2.5 * span, precision),
            "-4.0": _r(lo - 4.0 * span, precision),
        },
    }
    return cbdr, std_projections


def _classify_po3_narrative(
    candles: list[dict[str, Any]],
    midnight_open: Optional[dict[str, Any]],
    pdh: Optional[float],
    pdl: Optional[float],
    precision: int,
) -> Optional[dict[str, Any]]:
    """Classify Power of Three (PO3 / AMD: OLHC bullish vs OHLC bearish) and PCH/PCL daily bias."""
    if not candles:
        return None
    cur_close = float(candles[-1]["close"])
    ny_day = datetime.fromtimestamp(int(candles[-1]["time"]), tz=timezone.utc).astimezone(_NY_TZ).strftime("%Y-%m-%d")
    day_bars = [
        b for b in candles
        if datetime.fromtimestamp(int(b["time"]), tz=timezone.utc).astimezone(_NY_TZ).strftime("%Y-%m-%d") == ny_day
    ]
    if not day_bars:
        return None
    day_hi = max(float(b["high"]) for b in day_bars)
    day_lo = min(float(b["low"]) for b in day_bars)
    mo_px = float(midnight_open["price"]) if midnight_open else float(day_bars[0]["open"])
    swept_below_mo = day_lo < mo_px
    swept_above_mo = day_hi > mo_px

    if cur_close >= mo_px and swept_below_mo:
        po3_state = "OLHC_BULLISH_EXPANSION"
    elif cur_close <= mo_px and swept_above_mo:
        po3_state = "OHLC_BEARISH_EXPANSION"
    elif cur_close > mo_px:
        po3_state = "MANIPULATION_UP_OR_TREND_UP"
    elif cur_close < mo_px:
        po3_state = "MANIPULATION_DOWN_OR_TREND_DOWN"
    else:
        po3_state = "ACCUMULATION_AT_MIDNIGHT_OPEN"

    daily_bias = "NEUTRAL"
    if pdh is not None and pdl is not None:
        if day_hi > pdh and cur_close < pdh:
            daily_bias = "BEARISH_PDH_SWEEP_FAILURE"
        elif day_lo < pdl and cur_close > pdl:
            daily_bias = "BULLISH_PDL_SWEEP_FAILURE"
        elif cur_close > pdh:
            daily_bias = "BULLISH_PDH_DISPLACEMENT"
        elif cur_close < pdl:
            daily_bias = "BEARISH_PDL_DISPLACEMENT"

    return {
        "ny_day": ny_day,
        "midnight_open": _r(mo_px, precision),
        "day_high": _r(day_hi, precision),
        "day_low": _r(day_lo, precision),
        "po3_phase": po3_state,
        "daily_bias": daily_bias,
    }


def _is_gold_weekend_closed(ts_sec: int) -> bool:
    """Return True when TradFi FX/Gold Spot markets are closed for the weekend (UTC)."""
    dt = datetime.fromtimestamp(int(ts_sec), tz=timezone.utc)
    wd = dt.weekday()
    if wd == 5:
        return True
    if wd == 4 and dt.hour >= 22:
        return True
    if wd == 6:
        reopen_hour = 21 if 3 <= dt.month <= 10 else 22
        return dt.hour < reopen_hour
    return False


def _default_friction(ref_price: float) -> tuple[float, float, float]:
    """Return realistic default (spread, slippage, commission_rt) in quote price units."""
    p = abs(float(ref_price))
    if 1500.0 <= p <= 6000.0:
        # Metals (Spot Gold ~3750): ~$0.50 spread, $0.20 slippage, $0.07 commission/rt
        return 0.50, 0.20, 0.07
    if 0.3 <= p < 200.0:
        # FX pairs: ~1.5 pip spread, 0.5 pip slippage, 0.7 pip commission/rt
        return round(p * 0.00015, 6), round(p * 0.00005, 6), round(p * 0.00007, 6)
    return round(p * 0.0002, 6), round(p * 0.0001, 6), round(p * 0.0002, 6)


def generate_historical_brackets(
    candles: list[dict[str, Any]],
    precision: int = 2,
    interval: str = "5m",
    max_brackets: int = 12,
    spread: Optional[float] = None,
    slippage: Optional[float] = None,
    commission_rt: Optional[float] = None,
    allow_overlap: bool = False,
    max_sl_per_day: int = 2,
    friday_flatten: bool = True,
    risk_pct: float = 0.5,
    initial_capital: float = 10_000.0,
    include_standalone_ote: bool = True,
    max_sl_usd: Optional[float] = None,
    max_sl_atr: Optional[float] = None,
    max_trades_per_day: int = 0,
    strict_ict_checklist: bool = False,
    enable_silver_bullet_09h: bool = False,
    use_tommy_kz: bool = False,
    use_po3_bias: bool = False,
    use_cbdr_std_target: bool = False,
    require_body_mss: bool = False,
    use_session_vwap: bool = False,
    use_cvd8: bool = False,
    strip_gold_weekend: bool = False,
    max_spread_usd: Optional[float] = None,
) -> Optional[dict[str, Any]]:
    """Causally scan OHLCV history for ICT Playbook setups with Bid/Ask friction, Prop Guards, Orderflow (VWAP/CVD8), and curriculum ablations."""
    weekend_bars_skipped = 0
    if strip_gold_weekend and candles:
        ref_px = abs(float(candles[-1]["close"]))
        if 1500.0 <= ref_px <= 6000.0:
            filtered_candles = [b for b in candles if not _is_gold_weekend_closed(int(b["time"]))]
            weekend_bars_skipped = len(candles) - len(filtered_candles)
            candles = filtered_candles

    if len(candles) < 30:
        return None

    closes = [float(b["close"]) for b in candles]
    highs = [float(b["high"]) for b in candles]
    lows = [float(b["low"]) for b in candles]
    atr_vals = calc_atr(highs, lows, closes, 14)
    raw_swings = _detect_3bar_swings(candles, precision)
    swing_sh = [s for s in raw_swings if s["kind"] == "SH"]
    swing_sl = [s for s in raw_swings if s["kind"] == "SL"]

    def_spread, def_slippage, def_comm = _default_friction(closes[-1])
    eff_spread = def_spread if spread is None else max(0.0, float(spread))
    eff_slippage = def_slippage if slippage is None else max(0.0, float(slippage))
    eff_comm = def_comm if commission_rt is None else max(0.0, float(commission_rt))

    vols_raw = [float(b.get("volume") or 0.0) for b in candles]
    zero_vol_frac = sum(1 for v in vols_raw if v <= 0.0) / max(1, len(vols_raw))
    use_range_proxy = zero_vol_frac > 0.20
    bar_acts = [
        max(1e-6, (2.0 * max(0.0, highs[idx_v] - lows[idx_v]) - abs(closes[idx_v] - float(candles[idx_v]["open"]))))
        if (use_range_proxy or vols_raw[idx_v] <= 0.0)
        else max(1e-6, vols_raw[idx_v])
        for idx_v in range(len(candles))
    ]
    cvd8_vals: list[float] = []
    delta_hist: list[float] = []
    for idx_d in range(len(candles)):
        rng_d = max(1e-6, highs[idx_d] - lows[idx_d])
        clv_d = ((closes[idx_d] - lows[idx_d]) - (highs[idx_d] - closes[idx_d])) / rng_d
        delta_hist.append(clv_d * bar_acts[idx_d])
        cvd8_vals.append(sum(delta_hist[max(0, idx_d - 7):idx_d + 1]))

    phantom_fills_filtered = 0
    overlap_skips = 0
    gap_sl_events = 0
    same_bar_sl_events = 0
    daily_sl_skips = 0
    friday_flattens = 0
    duplicate_blocked = 0
    sl_cap_skips = 0
    daily_trade_cap_skips = 0
    checklist_skips = 0
    spread_veto_skips = 0
    seen_idem_keys: set[str] = set()
    day_sl_counts: dict[str, int] = {}
    day_trade_counts: dict[str, int] = {}
    equity = max(100.0, float(initial_capital))
    peak_equity = equity
    max_dd_pct = 0.0

    # Precompute causal H1 EMA20/EMA50 series using strictly completed prior H1 candles
    h1_buckets: list[tuple[int, float]] = []
    cur_hb = -1
    cur_hc = 0.0
    for b in candles:
        hb = (int(b["time"]) // 3600) * 3600
        if hb != cur_hb:
            if cur_hb >= 0:
                h1_buckets.append((cur_hb + 3600, cur_hc))
            cur_hb = hb
        cur_hc = float(b["close"])
    if cur_hb >= 0:
        h1_buckets.append((cur_hb + 3600, cur_hc))
    h1_cts = [x[0] for x in h1_buckets]
    h1_cls = [x[1] for x in h1_buckets]
    h1_e20: list[float] = []
    h1_e50: list[float] = []
    if h1_cls:
        e20_cur = h1_cls[0]
        e50_cur = h1_cls[0]
        k20, k50 = 2.0 / 21.0, 2.0 / 51.0
        for hc_val in h1_cls:
            e20_cur = hc_val * k20 + e20_cur * (1.0 - k20)
            e50_cur = hc_val * k50 + e50_cur * (1.0 - k50)
            h1_e20.append(e20_cur)
            h1_e50.append(e50_cur)

    # 1. Precompute causal EST Killzone / Pre-market / Midnight Open / Eq 50% / 17:00 EST PDH / PDL per bar
    ny_tz = _NY_TZ
    intraday = interval in {"5m", "15m", "30m", "1h"}
    bar_ctx: list[dict[str, Any]] = []

    cur_day = ""
    cur_hi, cur_lo = -1.0, 1e12
    prev_pdh: Optional[float] = None
    prev_pdl: Optional[float] = None
    cum_pv = 0.0
    cum_v = 0.0

    m0_day = ""
    cur_m0_open: Optional[float] = None

    asia_day = ""
    asia_hi, asia_lo = -1.0, 1e12
    done_asia_hi: Optional[float] = None
    done_asia_lo: Optional[float] = None

    lon_day = ""
    lon_hi, lon_lo = -1.0, 1e12
    done_lon_hi: Optional[float] = None
    done_lon_lo: Optional[float] = None

    pm_day = ""
    pm_hi, pm_lo = -1.0, 1e12
    done_pm_hi: Optional[float] = None
    done_pm_lo: Optional[float] = None

    h09_day = ""
    h09_hi, h09_lo = -1.0, 1e12
    done_h09_hi: Optional[float] = None
    done_h09_lo: Optional[float] = None

    cbdr_day = ""
    cbdr_hi, cbdr_lo = -1.0, 1e12
    done_cbdr_hi: Optional[float] = None
    done_cbdr_lo: Optional[float] = None

    tommy_macros = (
        (153, 180),
        (243, 270),
        (530, 550),
        (590, 610),
        (650, 670),
        (710, 730),
        (790, 820),
        (915, 945),
    )

    for idx_b, b in enumerate(candles):
        dt_utc = datetime.fromtimestamp(int(b["time"]), tz=timezone.utc)
        d_str = _ict_trading_day(int(b["time"]))
        tp_bar = (float(b["high"]) + float(b["low"]) + float(b["close"])) / 3.0
        act_b = bar_acts[idx_b]
        if cur_day and d_str != cur_day:
            prev_pdh, prev_pdl = cur_hi, cur_lo
            cur_hi, cur_lo = float(b["high"]), float(b["low"])
            cum_pv = tp_bar * act_b
            cum_v = act_b
        else:
            cur_hi = max(cur_hi, float(b["high"])) if cur_hi >= 0 else float(b["high"])
            cur_lo = min(cur_lo, float(b["low"])) if cur_lo < 1e11 else float(b["low"])
            cum_pv += tp_bar * act_b
            cum_v += act_b
        cur_day = d_str
        session_vwap = cum_pv / max(1e-9, cum_v)

        ny_dt = dt_utc.astimezone(ny_tz)
        hr, mn = ny_dt.hour, ny_dt.minute
        mins = hr * 60 + mn
        ny_day = ny_dt.strftime("%Y-%m-%d")

        if ny_day != m0_day:
            m0_day = ny_day
            cur_m0_open = float(b["open"])

        if hr >= 20:
            t_day = (ny_dt + timedelta(days=1)).strftime("%Y-%m-%d")
            if t_day != asia_day:
                asia_hi, asia_lo = float(b["high"]), float(b["low"])
                asia_day = t_day
            else:
                asia_hi = max(asia_hi, float(b["high"]))
                asia_lo = min(asia_lo, float(b["low"]))
        elif asia_day and ny_day >= asia_day and hr < 20:
            done_asia_hi, done_asia_lo = asia_hi, asia_lo

        if 2 <= hr < 5:
            if ny_day != lon_day:
                lon_hi, lon_lo = float(b["high"]), float(b["low"])
                lon_day = ny_day
            else:
                lon_hi = max(lon_hi, float(b["high"]))
                lon_lo = min(lon_lo, float(b["low"]))
        elif lon_day and (ny_day > lon_day or hr >= 5):
            done_lon_hi, done_lon_lo = lon_hi, lon_lo

        if hr == 8 or (hr == 9 and mn < 30):
            if ny_day != pm_day:
                pm_hi, pm_lo = float(b["high"]), float(b["low"])
                pm_day = ny_day
            else:
                pm_hi = max(pm_hi, float(b["high"]))
                pm_lo = min(pm_lo, float(b["low"]))
        elif pm_day and (ny_day > pm_day or hr > 9 or (hr == 9 and mn >= 30)):
            done_pm_hi, done_pm_lo = pm_hi, pm_lo

        if hr == 9:
            if ny_day != h09_day:
                h09_hi, h09_lo = float(b["high"]), float(b["low"])
                h09_day = ny_day
            else:
                h09_hi = max(h09_hi, float(b["high"]))
                h09_lo = min(h09_lo, float(b["low"]))
        elif h09_day and (ny_day > h09_day or hr >= 10):
            done_h09_hi, done_h09_lo = h09_hi, h09_lo

        if 14 <= hr < 20:
            if ny_day != cbdr_day:
                cbdr_hi, cbdr_lo = float(b["high"]), float(b["low"])
                cbdr_day = ny_day
            else:
                cbdr_hi = max(cbdr_hi, float(b["high"]))
                cbdr_lo = min(cbdr_lo, float(b["low"]))
        elif cbdr_day and (ny_day > cbdr_day or hr >= 20):
            done_cbdr_hi, done_cbdr_lo = cbdr_hi, cbdr_lo

        in_london_kz = 2 <= hr < 6 or (hr == 5 and mn <= 30)
        in_ny_am_kz = (8 <= hr < 12) or (hr == 11 and mn <= 30)
        in_ny_pm_kz = (hr == 13 and mn >= 30) or (14 <= hr < 16)
        in_aplus_kz = ((2 <= hr < 5) or (8 <= hr < 11) or (hr == 13 and mn >= 30) or (14 <= hr < 15)) if intraday else True
        in_tommy_kz = ((2 <= hr < 5) or (7 <= hr < 12) or any(ms <= mins < me for ms, me in tommy_macros)) if intraday else True
        in_sb_am = (hr == 10) and h09_day == ny_day and done_h09_hi is not None
        in_venom_win = ((hr == 9 and mn >= 30) or (10 <= hr <= 12)) and pm_day == ny_day and done_pm_hi is not None
        eq_start = max(0, idx_b - 48)
        dealing_eq = (max(highs[eq_start:idx_b + 1]) + min(lows[eq_start:idx_b + 1])) * 0.5

        bar_ctx.append({
            "pdh": prev_pdh,
            "pdl": prev_pdl,
            "asia_hi": done_asia_hi,
            "asia_lo": done_asia_lo,
            "lon_hi": done_lon_hi,
            "lon_lo": done_lon_lo,
            "pm_hi": done_pm_hi if pm_day == ny_day else None,
            "pm_lo": done_pm_lo if pm_day == ny_day else None,
            "h09_hi": done_h09_hi if h09_day == ny_day else None,
            "h09_lo": done_h09_lo if h09_day == ny_day else None,
            "cbdr_hi": done_cbdr_hi,
            "cbdr_lo": done_cbdr_lo,
            "midnight_open": cur_m0_open,
            "dealing_eq": dealing_eq,
            "session_vwap": session_vwap,
            "cvd8": cvd8_vals[idx_b],
            "in_kz": (in_tommy_kz if use_tommy_kz else (in_london_kz or in_ny_am_kz or in_ny_pm_kz)) if intraday else True,
            "in_aplus_kz": in_tommy_kz if use_tommy_kz else in_aplus_kz,
            "in_sb_am": in_sb_am if intraday else False,
            "in_venom": in_venom_win if intraday else False,
        })

    # Track causal Order Blocks and FVGs incrementally as i advances
    causal_obs: list[dict[str, Any]] = []
    causal_fvgs: list[dict[str, Any]] = []
    brackets: list[dict[str, Any]] = []
    next_allowed_idx = 25
    busy_until_idx = -1

    for i in range(2, len(candles) - 2):
        atr = atr_vals[i] if i < len(atr_vals) and atr_vals[i] else max(abs(closes[i]) * 0.001, 1e-4)
        atr = max(float(atr), abs(closes[i]) * 0.0004, 1e-4)

        # Record completed 3-bar FVG ending at bar i
        c1, cur, nxt = candles[i - 2], candles[i], candles[i + 1]
        if float(cur["low"]) > float(c1["high"]) + atr * 0.18:
            causal_fvgs.append({
                "idx": i,
                "dir": "LONG",
                "top": float(cur["low"]),
                "bot": float(c1["high"]),
            })
        elif float(cur["high"]) < float(c1["low"]) - atr * 0.18:
            causal_fvgs.append({
                "idx": i,
                "dir": "SHORT",
                "top": float(c1["low"]),
                "bot": float(cur["high"]),
            })

        # Record Order Block formed at bar i-1 when bar i is displacement
        prev_b = candles[i - 1]
        imp_body = abs(float(cur["close"]) - float(cur["open"]))
        if imp_body >= atr * 0.85:
            if float(prev_b["close"]) < float(prev_b["open"]) and float(cur["close"]) > float(cur["open"]):
                causal_obs.append({"idx": i - 1, "dir": "LONG", "top": float(prev_b["open"]), "bot": float(prev_b["low"]), "broken": False})
            elif float(prev_b["close"]) > float(prev_b["open"]) and float(cur["close"]) < float(cur["open"]):
                causal_obs.append({"idx": i - 1, "dir": "SHORT", "top": float(prev_b["high"]), "bot": float(prev_b["open"]), "broken": False})

        if i < 25 or i < next_allowed_idx:
            continue
        if not allow_overlap and i <= busy_until_idx:
            overlap_skips += 1
            continue

        cur_close = float(cur["close"])
        cur_open = float(cur["open"])
        ctx = bar_ctx[i]

        # Update newly breached Breaker Blocks at bar i
        newly_broken_bb: list[dict[str, Any]] = []
        for ob in causal_obs[-18:]:
            if ob["broken"] or ob["idx"] > i - 2:
                continue
            if ob["dir"] == "SHORT" and cur_close > ob["top"]:
                ob["broken"] = True
                newly_broken_bb.append({"dir": "LONG", "top": ob["top"], "bot": ob["bot"], "idx": ob["idx"]})
            elif ob["dir"] == "LONG" and cur_close < ob["bot"]:
                ob["broken"] = True
                newly_broken_bb.append({"dir": "SHORT", "top": ob["top"], "bot": ob["bot"], "idx": ob["idx"]})

        recent_fvgs = [f for f in causal_fvgs if f["idx"] >= i - 6]
        prior_sh = [s for s in swing_sh if 2 <= (i - s["idx"]) <= 28]
        prior_sl = [s for s in swing_sl if 2 <= (i - s["idx"]) <= 28]
        last_sh = prior_sh[-1] if prior_sh else None
        last_sl = prior_sl[-1] if prior_sl else None
        bull_body_ok = (cur_close > cur_open) if require_body_mss else True
        bear_body_ok = (cur_close < cur_open) if require_body_mss else True
        bull_mss = last_sh is not None and bull_body_ok and cur_close > float(last_sh["price"]) and float(candles[i - 1]["close"]) <= float(last_sh["price"])
        bear_mss = last_sl is not None and bear_body_ok and cur_close < float(last_sl["price"]) and float(candles[i - 1]["close"]) >= float(last_sl["price"])

        # Candidate setup output tuple from strict ICT formulas
        chosen: Optional[dict[str, Any]] = None

        # --- Formula 1: Unicorn (Breaker Block + contemporaneous FVG overlap after sweep) ---
        if not strict_ict_checklist or ctx["in_aplus_kz"]:
            for bb in reversed(newly_broken_bb):
                for f in reversed(recent_fvgs):
                    if f["dir"] != bb["dir"] or f["idx"] < i - 3:
                        continue
                    ov_top = min(bb["top"], f["top"])
                    ov_bot = max(bb["bot"], f["bot"])
                    if ov_top > ov_bot:
                        s_side = bb["dir"]
                        w_slice = candles[max(0, i - 18):i + 1]
                        if strict_ict_checklist:
                            if s_side == "LONG":
                                erl_lvls = [float(s["price"]) for s in prior_sl if s["idx"] < i - 2] + [
                                    float(v) for v in (ctx["asia_lo"], ctx["lon_lo"], ctx["pdl"]) if v is not None
                                ]
                                w_lo = min(float(x["low"]) for x in w_slice)
                                if not erl_lvls or not any(w_lo <= lvl for lvl in erl_lvls):
                                    checklist_skips += 1
                                    continue
                            else:
                                erl_lvls = [float(s["price"]) for s in prior_sh if s["idx"] < i - 2] + [
                                    float(v) for v in (ctx["asia_hi"], ctx["lon_hi"], ctx["pdh"]) if v is not None
                                ]
                                w_hi = max(float(x["high"]) for x in w_slice)
                                if not erl_lvls or not any(w_hi >= lvl for lvl in erl_lvls):
                                    checklist_skips += 1
                                    continue
                        sw_b = min(w_slice, key=lambda x: float(x["low"])) if s_side == "LONG" else max(w_slice, key=lambda x: float(x["high"]))
                        chosen = {
                            "model": "Unicorn",
                            "side": s_side,
                            "entry": _r((ov_top + ov_bot) / 2.0, precision),
                            "sweep_bar": sw_b,
                            "sweep_price": float(sw_b["low"] if s_side == "LONG" else sw_b["high"]),
                            "swept_label": "SSL Sweep" if s_side == "LONG" else "BSL Sweep",
                            "tp_hint": None,
                            "formula_proof": "Sweep -> Displacement MSS + BB/FVG overlap (Unicorn)",
                        }
                        break
                if chosen:
                    break

        # --- Formula 2: Venom (08:00-09:30 EST Pre-Mkt Sweep + BPR + CISD) ---
        if chosen is None and ctx["in_venom"] and ctx["pm_hi"] is not None and ctx["pm_lo"] is not None:
            bull_fvgs = [f for f in recent_fvgs if f["dir"] == "LONG"]
            bear_fvgs = [f for f in recent_fvgs if f["dir"] == "SHORT"]
            bpr_box: Optional[tuple[float, float]] = None
            for fb in bull_fvgs:
                for fs in bear_fvgs:
                    ov_t, ov_b = min(fb["top"], fs["top"]), max(fb["bot"], fs["bot"])
                    if ov_t > ov_b:
                        bpr_box = (ov_t, ov_b)
            if bpr_box is not None:
                w_slice = candles[max(0, i - 12):i + 1]
                swept_pm_hi = [x for x in w_slice if float(x["high"]) >= ctx["pm_hi"]]
                swept_pm_lo = [x for x in w_slice if float(x["low"]) <= ctx["pm_lo"]]
                if swept_pm_lo and cur_close > cur_open:
                    sw_b = min(swept_pm_lo, key=lambda x: float(x["low"]))
                    chosen = {
                        "model": "Venom (BPR)",
                        "side": "LONG",
                        "entry": _r((bpr_box[0] + bpr_box[1]) / 2.0, precision),
                        "sweep_bar": sw_b,
                        "sweep_price": ctx["pm_lo"],
                        "swept_label": "Pre-Mkt Low",
                        "tp_hint": ctx["pm_hi"],
                        "formula_proof": "Swept 08:00-09:30 Pre-Mkt Low -> BPR + CISD -> Pre-Mkt High",
                    }
                elif swept_pm_hi and cur_close < cur_open:
                    sw_b = max(swept_pm_hi, key=lambda x: float(x["high"]))
                    chosen = {
                        "model": "Venom (BPR)",
                        "side": "SHORT",
                        "entry": _r((bpr_box[0] + bpr_box[1]) / 2.0, precision),
                        "sweep_bar": sw_b,
                        "sweep_price": ctx["pm_hi"],
                        "swept_label": "Pre-Mkt High",
                        "tp_hint": ctx["pm_lo"],
                        "formula_proof": "Swept 08:00-09:30 Pre-Mkt High -> BPR + CISD -> Pre-Mkt Low",
                    }

        # --- Formula 3: Judas / Turtle Soup (Killzone Sweep of Asia/London/PDH/PDL + Rejection -> MSS/CISD) ---
        judas_kz = ctx["in_aplus_kz"] if strict_ict_checklist else ctx["in_kz"]
        if chosen is None and judas_kz and (bull_mss or bear_mss or recent_fvgs):
            w_slice = candles[max(0, i - 10):i + 1]
            # Collect active named ERL references (Asia H/L, London H/L, PDH/PDL)
            hi_refs = [(lbl, val) for lbl, val in (("Asia High", ctx["asia_hi"]), ("London High", ctx["lon_hi"]), ("PDH", ctx["pdh"])) if val is not None]
            lo_refs = [(lbl, val) for lbl, val in (("Asia Low", ctx["asia_lo"]), ("London Low", ctx["lon_lo"]), ("PDL", ctx["pdl"])) if val is not None]

            bull_match = [f for f in recent_fvgs if f["dir"] == "LONG"]
            bear_match = [f for f in recent_fvgs if f["dir"] == "SHORT"]

            if (bull_mss or bull_match) and lo_refs and cur_close > cur_open:
                for lbl, lvl in lo_refs:
                    # True Turtle Soup: wicked at/below level and closed strictly back above level
                    rej = [x for x in w_slice if float(x["low"]) <= lvl and float(x["close"]) > lvl]
                    if rej:
                        sw_b = min(rej, key=lambda x: float(x["low"]))
                        raw_e = bull_match[-1]["top"] if bull_match else (cur_open + cur_close) / 2.0
                        opp_hi = next((v for _, v in hi_refs if v > cur_close), None)
                        chosen = {
                            "model": "Judas / Turtle Soup",
                            "side": "LONG",
                            "entry": _r(raw_e, precision),
                            "sweep_bar": sw_b,
                            "sweep_price": lvl,
                            "swept_label": lbl,
                            "tp_hint": opp_hi,
                            "formula_proof": f"Killzone sweep of {lbl} + Rejection -> MSS/CISD retest",
                        }
                        break
            if chosen is None and (bear_mss or bear_match) and hi_refs and cur_close < cur_open:
                for lbl, lvl in hi_refs:
                    rej = [x for x in w_slice if float(x["high"]) >= lvl and float(x["close"]) < lvl]
                    if rej:
                        sw_b = max(rej, key=lambda x: float(x["high"]))
                        raw_e = bear_match[-1]["bot"] if bear_match else (cur_open + cur_close) / 2.0
                        opp_lo = next((v for _, v in lo_refs if v < cur_close), None)
                        chosen = {
                            "model": "Judas / Turtle Soup",
                            "side": "SHORT",
                            "entry": _r(raw_e, precision),
                            "sweep_bar": sw_b,
                            "sweep_price": lvl,
                            "swept_label": lbl,
                            "tp_hint": opp_lo,
                            "formula_proof": f"Killzone sweep of {lbl} + Rejection -> MSS/CISD retest",
                        }
                        break

        # --- Formula 4: OTE 0.705 (Confirmed MSS leg >= 2.2 ATR + Fib 0.62-0.79 overlapping FVG/OB) ---
        ote_kz_ok = ctx["in_aplus_kz"] if strict_ict_checklist else True
        if chosen is None and include_standalone_ote and ote_kz_ok and (bull_mss or bear_mss):
            leg_dir = "LONG" if bull_mss else "SHORT"
            w_slice = candles[max(0, i - 18):i + 1]
            if leg_dir == "LONG":
                sw_b = min(w_slice, key=lambda x: float(x["low"]))
                leg_lo = float(sw_b["low"])
                leg_hi = float(cur["high"])
                span = leg_hi - leg_lo
                if span >= atr * 2.2:
                    o62, o705, o79 = leg_hi - 0.62 * span, leg_hi - 0.705 * span, leg_hi - 0.79 * span
                    pda_hit = any(
                        min(p["top"], o62) >= max(p["bot"], o79)
                        for p in [*recent_fvgs, *[o for o in causal_obs[-8:] if o["dir"] == "LONG"]]
                    )
                    if pda_hit:
                        chosen = {
                            "model": "OTE 0.705",
                            "side": "LONG",
                            "entry": _r(o705, precision),
                            "sweep_bar": sw_b,
                            "sweep_price": leg_lo,
                            "swept_label": "Fib 1.0 Low",
                            "tp_hint": round(leg_hi + 0.27 * span, precision),
                            "formula_proof": "MSS leg (>=2.2 ATR) -> Fib 0.705 OTE + FVG/OB (SL @ 1.0)",
                        }
            else:
                sw_b = max(w_slice, key=lambda x: float(x["high"]))
                leg_hi = float(sw_b["high"])
                leg_lo = float(cur["low"])
                span = leg_hi - leg_lo
                if span >= atr * 2.2:
                    o62, o705, o79 = leg_lo + 0.62 * span, leg_lo + 0.705 * span, leg_lo + 0.79 * span
                    pda_hit = any(
                        min(p["top"], o79) >= max(p["bot"], o62)
                        for p in [*recent_fvgs, *[o for o in causal_obs[-8:] if o["dir"] == "SHORT"]]
                    )
                    if pda_hit:
                        chosen = {
                            "model": "OTE 0.705",
                            "side": "SHORT",
                            "entry": _r(o705, precision),
                            "sweep_bar": sw_b,
                            "sweep_price": leg_hi,
                            "swept_label": "Fib 1.0 High",
                            "tp_hint": round(leg_lo - 0.27 * span, precision),
                            "formula_proof": "MSS leg (>=2.2 ATR) -> Fib 0.705 OTE + FVG/OB (SL @ 1.0)",
                        }

        # --- Formula 5: Silver Bullet AM (10:00-11:00 EST sweep of 09:00 H1 High/Low + causal FVG) ---
        if chosen is None and enable_silver_bullet_09h and ctx["in_sb_am"] and ctx["h09_hi"] is not None and ctx["h09_lo"] is not None:
            w_slice = candles[max(0, i - 10):i + 1]
            bull_match = [f for f in recent_fvgs if f["dir"] == "LONG"]
            bear_match = [f for f in recent_fvgs if f["dir"] == "SHORT"]
            if bull_match and cur_close > cur_open:
                swept_09_lo = [x for x in w_slice if float(x["low"]) <= ctx["h09_lo"] and float(x["close"]) > ctx["h09_lo"]]
                if swept_09_lo:
                    sw_b = min(swept_09_lo, key=lambda x: float(x["low"]))
                    chosen = {
                        "model": "Silver Bullet AM",
                        "side": "LONG",
                        "entry": _r(bull_match[-1]["top"], precision),
                        "sweep_bar": sw_b,
                        "sweep_price": ctx["h09_lo"],
                        "swept_label": "09:00 H1 Low",
                        "tp_hint": ctx["h09_hi"],
                        "formula_proof": "10-11 EST Silver Bullet: Swept 09:00 H1 Low + Bull FVG -> 09:00 H1 High",
                    }
            if chosen is None and bear_match and cur_close < cur_open:
                swept_09_hi = [x for x in w_slice if float(x["high"]) >= ctx["h09_hi"] and float(x["close"]) < ctx["h09_hi"]]
                if swept_09_hi:
                    sw_b = max(swept_09_hi, key=lambda x: float(x["high"]))
                    chosen = {
                        "model": "Silver Bullet AM",
                        "side": "SHORT",
                        "entry": _r(bear_match[-1]["bot"], precision),
                        "sweep_bar": sw_b,
                        "sweep_price": ctx["h09_hi"],
                        "swept_label": "09:00 H1 High",
                        "tp_hint": ctx["h09_lo"],
                        "formula_proof": "10-11 EST Silver Bullet: Swept 09:00 H1 High + Bear FVG -> 09:00 H1 Low",
                    }

        if chosen is None:
            continue

        sig_day = _ict_trading_day(int(cur["time"]))
        if max_sl_per_day > 0 and day_sl_counts.get(sig_day, 0) >= max_sl_per_day:
            daily_sl_skips += 1
            continue

        if friday_flatten:
            sig_dt = datetime.fromtimestamp(int(cur["time"]), tz=timezone.utc)
            if sig_dt.weekday() == 4 and (sig_dt.hour > 20 or (sig_dt.hour == 20 and sig_dt.minute >= 30)):
                continue

        side = chosen["side"]
        model = chosen["model"]
        if max_spread_usd is not None and eff_spread > float(max_spread_usd):
            spread_veto_skips += 1
            continue
        if use_cvd8 and ((side == "LONG" and float(ctx["cvd8"]) <= 0.0) or (side == "SHORT" and float(ctx["cvd8"]) >= 0.0)):
            checklist_skips += 1
            continue
        if use_session_vwap and ((side == "LONG" and cur_close < float(ctx["session_vwap"])) or (side == "SHORT" and cur_close > float(ctx["session_vwap"]))):
            checklist_skips += 1
            continue
        if strict_ict_checklist:
            h1_i = bisect.bisect_right(h1_cts, int(cur["time"])) - 1
            h1_bias = 0
            if h1_i >= 19:
                if h1_cls[h1_i] > h1_e50[h1_i] and h1_e20[h1_i] >= h1_e50[h1_i]:
                    h1_bias = 1
                elif h1_cls[h1_i] < h1_e50[h1_i] and h1_e20[h1_i] <= h1_e50[h1_i]:
                    h1_bias = -1
            if h1_bias != 0 and ((side == "LONG" and h1_bias < 0) or (side == "SHORT" and h1_bias > 0)):
                checklist_skips += 1
                continue

        idem_key = f"{model}:{side}:{int(cur['time'])}"
        if idem_key in seen_idem_keys:
            duplicate_blocked += 1
            continue
        sweep_bar = chosen["sweep_bar"]
        entry = float(chosen["entry"])

        if side == "LONG":
            entry = _r(min(cur_close - atr * 0.08, max(entry, float(sweep_bar["low"]) + atr * 0.35)), precision)
            raw_risk = max(entry - (float(sweep_bar["low"]) - atr * 0.20), atr * 0.8)
            risk = min(raw_risk, atr * 4.0)
            stop = _r(entry - risk, precision)
            tp1 = _r(entry + risk, precision)
            tp_cands = [float(b["high"]) for b in candles[max(0, i - 60):i] if 2.0 <= (float(b["high"]) - entry) / risk <= 4.0]
            if chosen["tp_hint"] and 1.8 <= (float(chosen["tp_hint"]) - entry) / risk <= 4.5:
                tp2 = _r(float(chosen["tp_hint"]), precision)
            elif tp_cands:
                tp2 = _r(min(tp_cands), precision)
            else:
                tp2 = _r(entry + risk * 2.0, precision)
            if not (stop < entry < tp1 < tp2):
                continue
        else:
            entry = _r(max(cur_close + atr * 0.08, min(entry, float(sweep_bar["high"]) - atr * 0.35)), precision)
            raw_risk = max((float(sweep_bar["high"]) + atr * 0.20) - entry, atr * 0.8)
            risk = min(raw_risk, atr * 4.0)
            stop = _r(entry + risk, precision)
            tp1 = _r(entry - risk, precision)
            tp_cands = [float(b["low"]) for b in candles[max(0, i - 60):i] if 2.0 <= (entry - float(b["low"])) / risk <= 4.0]
            if chosen["tp_hint"] and 1.8 <= (entry - float(chosen["tp_hint"])) / risk <= 4.5:
                tp2 = _r(float(chosen["tp_hint"]), precision)
            elif tp_cands:
                tp2 = _r(max(tp_cands), precision)
            else:
                tp2 = _r(entry - risk * 2.0, precision)
            if not (tp2 < tp1 < entry < stop):
                continue

        if strict_ict_checklist or use_po3_bias:
            m0 = ctx["midnight_open"]
            deq = ctx["dealing_eq"]
            if use_po3_bias and m0 is not None:
                # PO3 OLHC buys at/below 00:00 Open (manipulation below MO); OHLC sells at/above 00:00 Open
                pd_ok = entry <= m0 if side == "LONG" else entry >= m0
            else:
                pd_ok = (entry <= deq or (m0 is not None and entry <= m0)) if side == "LONG" else (entry >= deq or (m0 is not None and entry >= m0))
            if not pd_ok:
                checklist_skips += 1
                continue

        if use_cbdr_std_target and ctx["cbdr_hi"] is not None and ctx["cbdr_lo"] is not None:
            cbdr_span = max(1e-4, float(ctx["cbdr_hi"]) - float(ctx["cbdr_lo"]))
            std_t = (float(ctx["cbdr_hi"]) + 2.0 * cbdr_span) if side == "LONG" else (float(ctx["cbdr_lo"]) - 2.0 * cbdr_span)
            std_rr = ((std_t - entry) if side == "LONG" else (entry - std_t)) / max(1e-6, abs(entry - stop))
            if 1.8 <= std_rr <= 4.5:
                tp2 = _r(std_t, precision)

        eff_risk = max(1e-6, abs(entry - stop))
        if (max_sl_usd is not None and eff_risk > float(max_sl_usd)) or (max_sl_atr is not None and eff_risk > float(max_sl_atr) * atr):
            sl_cap_skips += 1
            continue
        seen_idem_keys.add(idem_key)
        rr = round(abs(tp2 - entry) / eff_risk, 2)

        # Strict causal Bid/Ask limit fill check over next 18 bars (zero fill-bar close lookahead)
        fill_idx: Optional[int] = None
        fill_price = entry
        fill_end = min(len(candles) - 1, i + 18)
        for j in range(i + 1, fill_end + 1):
            jb = candles[j]
            j_open, j_low, j_high = float(jb["open"]), float(jb["low"]), float(jb["high"])
            if side == "LONG":
                if j_open <= stop:
                    break
                # Buy Limit fills on Ask = Bid + eff_spread
                if j_open + eff_spread <= entry:
                    fill_idx = j
                    fill_price = _r(j_open + eff_spread, precision)
                    break
                if j_low + eff_spread <= entry <= j_high + eff_spread:
                    fill_idx = j
                    fill_price = entry
                    break
                if j_low <= entry <= j_high:
                    phantom_fills_filtered += 1
                if j_low <= stop:
                    break
            else:
                if j_open + eff_spread >= stop:
                    break
                # Sell Limit fills on Bid; SL triggers on Ask = Bid + eff_spread
                if j_open >= entry:
                    fill_idx = j
                    fill_price = _r(j_open, precision)
                    break
                if j_low <= entry <= j_high:
                    fill_idx = j
                    fill_price = entry
                    break
                if j_high + eff_spread >= stop:
                    break

        if fill_idx is None:
            continue

        eff_risk = max(1e-6, abs(fill_price - stop))
        if (max_sl_usd is not None and eff_risk > float(max_sl_usd)) or (max_sl_atr is not None and eff_risk > float(max_sl_atr) * atr):
            sl_cap_skips += 1
            continue
        fill_day = _ict_trading_day(int(candles[fill_idx]["time"]))
        if max_trades_per_day > 0 and day_trade_counts.get(fill_day, 0) >= max_trades_per_day:
            daily_trade_cap_skips += 1
            continue
        day_trade_counts[fill_day] = day_trade_counts.get(fill_day, 0) + 1
        rr = round(abs(tp2 - fill_price) / eff_risk, 2)
        fric_r = (eff_slippage + eff_comm) / eff_risk

        # Conservative same-bar SL-before-TP + gap-through stop slippage outcome walk
        hit_tp1 = False
        tp1_idx: Optional[int] = None
        be_stopped = False
        outcome = "OPEN"
        hold_r = 0.0
        be_r = 0.0
        exit_idx = len(candles) - 1
        gap_sl_hit = False

        for k in range(fill_idx, len(candles)):
            kb = candles[k]
            k_open, k_low, k_high = float(kb["open"]), float(kb["low"]), float(kb["high"])
            if side == "LONG":
                sl_hit = k_low <= stop
                if k > fill_idx and k_open < stop:
                    sl_exit = k_open
                    gap_sl_hit = True
                else:
                    sl_exit = stop
                tp1_hit = k > fill_idx and k_high >= tp1
                tp2_hit = k > fill_idx and k_high >= tp2
                be_touch = k > fill_idx and k_low <= fill_price
            else:
                sl_hit = (k_high + eff_spread) >= stop
                if k > fill_idx and (k_open + eff_spread) > stop:
                    sl_exit = k_open + eff_spread
                    gap_sl_hit = True
                else:
                    sl_exit = stop
                tp1_hit = k > fill_idx and (k_low + eff_spread) <= tp1
                tp2_hit = k > fill_idx and (k_low + eff_spread) <= tp2
                be_touch = k > fill_idx and (k_high + eff_spread) >= fill_price

            if sl_hit:
                loss_r = -abs(fill_price - sl_exit) / eff_risk - fric_r
                if gap_sl_hit:
                    gap_sl_events += 1
                if k == fill_idx:
                    same_bar_sl_events += 1
                exit_idx = k
                if hit_tp1:
                    outcome = "TP1_THEN_SL"
                    hold_r = round(loss_r, 2)
                    be_r = round(0.5 - fric_r, 2)
                else:
                    outcome = "LOSS"
                    hold_r = round(loss_r, 2)
                    be_r = round(loss_r, 2)
                break

            if hit_tp1 and be_touch and not be_stopped:
                be_stopped = True

            if tp1_hit and not hit_tp1:
                hit_tp1 = True
                tp1_idx = k
                if be_touch:
                    be_stopped = True

            if tp2_hit:
                exit_idx = k
                outcome = "WIN"
                hold_r = round(rr - fric_r, 2)
                be_r = round((0.5 - fric_r) if be_stopped else (0.5 + 0.5 * rr - fric_r), 2)
                break

            if friday_flatten and k > fill_idx:
                k_dt = datetime.fromtimestamp(int(kb["time"]), tz=timezone.utc)
                if k_dt.weekday() == 4 and (k_dt.hour > 20 or (k_dt.hour == 20 and k_dt.minute >= 55)):
                    exit_idx = k
                    friday_flattens += 1
                    exit_mark = float(kb["close"]) if side == "LONG" else float(kb["close"]) + eff_spread
                    raw_r = ((exit_mark - fill_price) if side == "LONG" else (fill_price - exit_mark)) / eff_risk - fric_r
                    outcome = "WIN" if raw_r > 0 else "LOSS"
                    hold_r = round(raw_r, 2)
                    be_r = round(0.5 - fric_r, 2) if hit_tp1 else round(raw_r, 2)
                    break

        risk_usd = equity * max(0.05, float(risk_pct)) / 100.0
        qty_oz = round(risk_usd / eff_risk, 4)
        realized_r = hold_r if outcome != "OPEN" else 0.0
        pnl_usd = round(risk_usd * realized_r, 2)
        if outcome != "OPEN":
            equity = max(1.0, equity + pnl_usd)
            peak_equity = max(peak_equity, equity)
            dd_now = (peak_equity - equity) / peak_equity * 100.0 if peak_equity > 0 else 0.0
            max_dd_pct = max(max_dd_pct, dd_now)
        if outcome in {"LOSS", "TP1_THEN_SL"}:
            ex_day = _ict_trading_day(int(candles[exit_idx]["time"]))
            day_sl_counts[ex_day] = day_sl_counts.get(ex_day, 0) + 1

        unrealized_r = round(
            ((float(candles[-1]["close"]) - fill_price) if side == "LONG" else (fill_price - float(candles[-1]["close"]) - eff_spread)) / eff_risk,
            2,
        )
        if outcome == "OPEN" and hit_tp1:
            be_r = round(0.5 - fric_r, 2)

        post_slice = candles[exit_idx + 1:min(len(candles), exit_idx + 13)]
        post_slice_24 = candles[exit_idx + 1:min(len(candles), exit_idx + 25)]
        if outcome in {"LOSS", "TP1_THEN_SL"}:
            if gap_sl_hit:
                post_mortem = f"Gap-through SL ({hold_r:+.2f}R after friction)"
            elif outcome == "TP1_THEN_SL":
                post_mortem = f"TP1 secured ({be_r:+.2f}R BE vs {hold_r:+.2f}R Hold)"
            else:
                reversed_to_tp2 = any(
                    (float(b["high"]) >= tp2 if side == "LONG" else (float(b["low"]) + eff_spread) <= tp2)
                    for b in post_slice
                )
                post_mortem = "Stopped then hit TP2 (wider SL)" if reversed_to_tp2 else "Clean invalidation"

            if outcome == "LOSS":
                rev_24 = any(
                    (float(b["high"]) >= tp2 if side == "LONG" else (float(b["low"]) + eff_spread) <= tp2)
                    for b in post_slice_24
                )
                post_exit_note = "SL_STOP_HUNT_THEN_TP2" if rev_24 else "SL_TREND_CONT"
            else:
                hit_tp2_before_sl = False
                for b in post_slice_24:
                    if side == "LONG":
                        if float(b["low"]) <= stop:
                            break
                        if float(b["high"]) >= tp2:
                            hit_tp2_before_sl = True
                            break
                    else:
                        if (float(b["high"]) + eff_spread) >= stop:
                            break
                        if (float(b["low"]) + eff_spread) <= tp2:
                            hit_tp2_before_sl = True
                            break
                post_exit_note = "BE_MISSED_TP2" if hit_tp2_before_sl else "BE_SAVED_FROM_SL"
        elif outcome == "WIN":
            if post_slice:
                extra_excursion = (
                    (max(float(b["high"]) for b in post_slice) - tp2) / eff_risk
                    if side == "LONG"
                    else (tp2 - min(float(b["low"]) + eff_spread for b in post_slice)) / eff_risk
                )
                post_mortem = f"Ran +{extra_excursion:.1f}R past TP2" if extra_excursion >= 0.8 else "Clean TP2 hit"
            else:
                post_mortem = "Clean TP2 hit"
            post_exit_note = "CLEAN_TP2"
        else:
            post_mortem = f"Live {unrealized_r:+.1f}R" + (" (TP1 locked)" if hit_tp1 else "")
            post_exit_note = "LIVE_OPEN"

        brackets.append({
            "id": len(brackets) + 1,
            "model": model,
            "side": side,
            "signal_time": int(cur["time"]),
            "entry_time": int(candles[fill_idx]["time"]),
            "exit_time": int(candles[exit_idx]["time"]),
            "sweep_time": int(sweep_bar["time"]),
            "sweep_price": _r(float(chosen["sweep_price"]), precision),
            "swept_label": str(chosen["swept_label"]),
            "formula_proof": str(chosen["formula_proof"]),
            "entry": fill_price,
            "stop": stop,
            "sl_distance_usd": round(eff_risk, precision),
            "tp1": tp1,
            "tp2": tp2,
            "rr": round(rr, 1),
            "qty_oz": qty_oz,
            "pnl_usd": pnl_usd,
            "idempotency_key": idem_key,
            "friction_r": round(fric_r, 3),
            "gap_sl": bool(gap_sl_hit and outcome in {"LOSS", "TP1_THEN_SL"}),
            "outcome": outcome,
            "hold_r": hold_r,
            "be_r": be_r,
            "unrealized_r": unrealized_r,
            "hit_tp1": hit_tp1,
            "post_mortem": post_mortem,
            "post_exit_note": post_exit_note,
        })
        busy_until_idx = exit_idx
        next_allowed_idx = max(i + 8, exit_idx + 1) if not allow_overlap else max(i + 8, fill_idx + 3)

    closed = [b for b in brackets if b["outcome"] != "OPEN"]
    wins = [b for b in closed if b["outcome"] == "WIN"]
    tp1_be = [b for b in closed if b["outcome"] == "TP1_THEN_SL"]
    losses = [b for b in closed if b["outcome"] == "LOSS"]

    hold_pos = sum(b["hold_r"] for b in closed if b["hold_r"] > 0)
    hold_neg = abs(sum(b["hold_r"] for b in closed if b["hold_r"] < 0))
    be_pos = sum(b["be_r"] for b in closed if b["be_r"] > 0)
    be_neg = abs(sum(b["be_r"] for b in closed if b["be_r"] < 0))

    by_model: dict[str, dict[str, Any]] = {}
    for b in brackets:
        m = by_model.setdefault(b["model"], {"count": 0, "wins": 0, "tp1_be": 0, "losses": 0, "open": 0, "hold_r": 0.0, "be_r": 0.0})
        m["count"] += 1
        if b["outcome"] == "WIN":
            m["wins"] += 1
        elif b["outcome"] == "TP1_THEN_SL":
            m["tp1_be"] += 1
        elif b["outcome"] == "LOSS":
            m["losses"] += 1
        else:
            m["open"] += 1
        m["hold_r"] = round(m["hold_r"] + b["hold_r"], 2)
        m["be_r"] = round(m["be_r"] + b["be_r"], 2)

    closed_n = len(closed)
    summary = {
        "total": len(brackets),
        "closed": closed_n,
        "open": len(brackets) - closed_n,
        "wins": len(wins),
        "tp1_then_sl": len(tp1_be),
        "losses": len(losses),
        "win_rate_hold_pct": round((len(wins) / closed_n * 100.0), 1) if closed_n else 0.0,
        "win_rate_be_pct": round(((len(wins) + len(tp1_be)) / closed_n * 100.0), 1) if closed_n else 0.0,
        "hold_total_r": round(sum(b["hold_r"] for b in closed), 2),
        "be_after_tp1_total_r": round(sum(b["be_r"] for b in closed), 2),
        "profit_factor_hold": round(hold_pos / hold_neg, 2) if hold_neg > 0 else (99.0 if hold_pos > 0 else 0.0),
        "profit_factor_be": round(be_pos / be_neg, 2) if be_neg > 0 else (99.0 if be_pos > 0 else 0.0),
        "by_model": by_model,
        "friction_model": {
            "spread": eff_spread,
            "slippage": eff_slippage,
            "commission_rt": eff_comm,
            "phantom_fills_filtered": phantom_fills_filtered,
            "overlap_skips": overlap_skips,
            "gap_sl_events": gap_sl_events,
            "same_bar_sl_events": same_bar_sl_events,
        },
        "prop_guard": {
            "initial_capital": round(float(initial_capital), 2),
            "final_equity": round(equity, 2),
            "max_dd_pct": round(max_dd_pct, 2),
            "risk_pct": float(risk_pct),
            "max_sl_per_day": int(max_sl_per_day),
            "friday_flatten": bool(friday_flatten),
            "daily_sl_skips": daily_sl_skips,
            "friday_flattens": friday_flattens,
            "duplicate_blocked": duplicate_blocked,
            "sl_cap_skips": sl_cap_skips,
            "daily_trade_cap_skips": daily_trade_cap_skips,
            "checklist_skips": checklist_skips,
            "strict_ict_checklist": bool(strict_ict_checklist),
            "include_standalone_ote": bool(include_standalone_ote),
            "max_sl_usd": max_sl_usd,
            "max_sl_atr": max_sl_atr,
            "max_trades_per_day": int(max_trades_per_day),
            "enable_silver_bullet_09h": bool(enable_silver_bullet_09h),
            "use_tommy_kz": bool(use_tommy_kz),
            "use_po3_bias": bool(use_po3_bias),
            "use_cbdr_std_target": bool(use_cbdr_std_target),
            "require_body_mss": bool(require_body_mss),
            "use_session_vwap": bool(use_session_vwap),
            "use_cvd8": bool(use_cvd8),
            "strip_gold_weekend": bool(strip_gold_weekend),
            "max_spread_usd": max_spread_usd,
            "weekend_bars_skipped": weekend_bars_skipped,
            "spread_veto_skips": spread_veto_skips,
        },
    }
    return {
        "brackets": brackets[-max_brackets:],
        "all_count": len(brackets),
        "summary": summary,
    }


def _compute_midnight_open(candles: list[dict[str, Any]], interval: str, precision: int) -> Optional[dict[str, Any]]:
    """Find 00:00 EST Midnight Open on the latest NY trading day for intraday charts."""
    if interval not in {"5m", "15m", "30m", "1h"} or not candles:
        return None
    ny_tz = ZoneInfo("America/New_York")
    latest_ny_day = datetime.fromtimestamp(int(candles[-1]["time"]), tz=timezone.utc).astimezone(ny_tz).strftime("%Y-%m-%d")
    for b in candles:
        ny_dt = datetime.fromtimestamp(int(b["time"]), tz=timezone.utc).astimezone(ny_tz)
        if ny_dt.strftime("%Y-%m-%d") == latest_ny_day and ny_dt.hour >= 0:
            if ny_dt.hour == 0:
                return {"price": _r(float(b["open"]), precision), "t1": int(b["time"])}
    return None


def _sweep_end_time(candles: list[dict[str, Any]], t1: int, price: float, is_high: bool, fallback_t2: int) -> int:
    for b in candles:
        bt = int(b["time"])
        if bt <= t1:
            continue
        if is_high and float(b["high"]) > price:
            return bt
        if not is_high and float(b["low"]) < price:
            return bt
    return fallback_t2


def detect_ict_structure(
    candles: list[dict[str, Any]],
    precision: int = 2,
    interval: str = "5m",
) -> dict[str, Any]:
    """Compute ICT/SMC structure, Dealing Range OTE, Killzones, Macros, and 5-Question Desk Read."""
    if len(candles) < 12:
        return {
            "swings": [],
            "levels": [],
            "zones": [],
            "mss": [],
            "sessions": [],
            "macros": [],
            "ndog": [],
            "nwog": [],
            "cbdr": None,
            "std_projections": None,
            "po3_narrative": None,
            "dealing_range": None,
            "auto_setup": None,
            "historical_brackets": None,
            "five_questions": {
                "what_just_happened": "Insufficient bars for ICT structure detection.",
                "whos_in_control": "Neutral",
                "what_levels_matter": "Await >= 12 candles.",
                "what_could_happen_next": "Wait for swing structure formation.",
                "where_do_we_stand": "Flat / observing.",
            },
        }

    closes = [b["close"] for b in candles]
    highs = [b["high"] for b in candles]
    lows = [b["low"] for b in candles]
    atr_vals = calc_atr(highs, lows, closes, 14)
    ema20 = calc_ema(closes, 20)
    ema50 = calc_ema(closes, 50)
    rsi14 = calc_rsi(closes, 14)

    raw_swings = _detect_3bar_swings(candles, precision)
    last_atr = next((float(v) for v in reversed(atr_vals) if v is not None), max(1e-6, closes[-1] * 0.001))
    is_m5 = interval == "5m"
    swings = _filter_prominent_swings(raw_swings, last_atr, min_bar_gap=4 if is_m5 else 3)
    pdh, pdl, pdh_t, pdl_t = _compute_pdh_pdl(candles, precision)
    fvgs, bprs = _detect_fvgs_and_bpr(candles, atr_vals, precision)
    obs = _detect_order_blocks_and_breakers(candles, fvgs, precision)
    mss_events = _detect_mss(candles, swings, precision)
    dealing_range = _compute_dealing_range(candles, swings, precision)
    sessions = _detect_sessions(candles, interval, precision)
    macros = _detect_macros(candles, interval, precision)
    ndog_list, nwog_list = _detect_ndog_nwog(candles, atr_vals, precision)
    cbdr, std_projections = _compute_cbdr_and_std_projections(candles, interval, precision)

    cur_close = float(candles[-1]["close"])
    last_time = int(candles[-1]["time"])
    recent_after = int(candles[-min(80, len(candles))]["time"])

    # Clean GTrader liquidity lines (max 7 total, >= 0.8-1.2 ATR separated)
    levels: list[dict[str, Any]] = []

    def _too_close(price: float, min_sep: float) -> bool:
        return any(abs(price - float(lv["price"])) < min_sep for lv in levels)

    if pdh is not None and pdh_t is not None:
        levels.append({
            "price": pdh,
            "label": "PDH",
            "t1": pdh_t,
            "t2": _sweep_end_time(candles, pdh_t, pdh, True, last_time),
            "color": "#dc2626",
            "style": "solid",
        })
    if pdl is not None and pdl_t is not None:
        levels.append({
            "price": pdl,
            "label": "PDL",
            "t1": pdl_t,
            "t2": _sweep_end_time(candles, pdl_t, pdl, False, last_time),
            "color": "#dc2626",
            "style": "solid",
        })

    # Latest completed/active Asia High/Low & London High/Low (kept clean like GTrader charts)
    for kind, hi_lbl, lo_lbl in (("ASIA", "Asia high", "Asia low"), ("LONDON", "London high", "London low")):
        matches = [s for s in sessions if s["kind"] == kind]
        if not matches or len(levels) >= 7:
            continue
        s = matches[-1]
        if len(levels) < 7 and not _too_close(float(s["high"]), last_atr * 0.8):
            levels.append({
                "price": s["high"],
                "label": hi_lbl,
                "t1": s["t1"],
                "t2": s.get("hi_ext_t2", last_time),
                "color": "#dc2626",
                "style": "solid",
            })
        if len(levels) < 7 and not _too_close(float(s["low"]), last_atr * 0.8):
            levels.append({
                "price": s["low"],
                "label": lo_lbl,
                "t1": s["t1"],
                "t2": s.get("lo_ext_t2", last_time),
                "color": "#dc2626",
                "style": "solid",
            })

    above_swings = [s for s in swings if s["kind"] == "SH" and s["price"] >= cur_close + last_atr * 1.2]
    below_swings = [s for s in swings if s["kind"] == "SL" and s["price"] <= cur_close - last_atr * 1.2]
    bsl = min(above_swings, key=lambda s: s["price"]) if above_swings else None
    ssl = max(below_swings, key=lambda s: s["price"]) if below_swings else None
    if bsl and len(levels) < 7 and not _too_close(float(bsl["price"]), last_atr * 0.9):
        levels.append({"price": bsl["price"], "label": "BSL", "t1": bsl["time"], "t2": last_time, "color": "#dc2626", "style": "solid"})
    if ssl and len(levels) < 7 and not _too_close(float(ssl["price"]), last_atr * 0.9):
        levels.append({"price": ssl["price"], "label": "SSL", "t1": ssl["time"], "t2": last_time, "color": "#dc2626", "style": "solid"})

    mo = _compute_midnight_open(candles, interval, precision)
    if mo is not None and not _too_close(float(mo["price"]), last_atr * 0.12):
        levels.append({"price": mo["price"], "label": "00:00 Open", "t1": mo["t1"], "t2": last_time, "color": "#64748b", "style": "dashed"})
    if nwog_list and len(levels) < 8 and not _too_close(float(nwog_list[-1]["ce_50"]), last_atr * 0.6):
        nw = nwog_list[-1]
        levels.append({"price": nw["ce_50"], "label": "NWOG 50% C.E.", "t1": nw["t1"], "t2": last_time, "color": "#7c3aed", "style": "dashed"})
    elif ndog_list and len(levels) < 8 and not _too_close(float(ndog_list[-1]["ce_50"]), last_atr * 0.6):
        nd = ndog_list[-1]
        levels.append({"price": nd["ce_50"], "label": "NDOG 50% C.E.", "t1": nd["t1"], "t2": last_time, "color": "#0284c7", "style": "dashed"})

    po3_narrative = _classify_po3_narrative(candles, mo, pdh, pdl, precision)

    zones = _prune_overlapping_zones(
        [*fvgs, *bprs, *obs],
        max_total=4 if is_m5 else 5,
        cur_close=cur_close,
        atr_ref=last_atr,
        recent_after_time=recent_after,
        max_overlap_ratio=0.30 if is_m5 else 0.35,
    )
    auto_setup = _detect_auto_setup_concept(
        candles=candles,
        zones=zones,
        mss_events=mss_events,
        levels=levels,
        dealing_range=dealing_range,
        sessions=sessions,
        last_atr=last_atr,
        precision=precision,
        interval=interval,
    )
    historical_brackets = generate_historical_brackets(
        candles=candles,
        precision=precision,
        interval=interval,
        include_standalone_ote=False,
        max_sl_atr=3.0,
    )

    # Build 5-Question Desk Read
    last_mss = mss_events[-1] if mss_events else None
    e20 = next((v for v in reversed(ema20) if v is not None), None)
    e50 = next((v for v in reversed(ema50) if v is not None), None)
    r14 = next((v for v in reversed(rsi14) if v is not None), None)

    if last_mss:
        q1 = f"{last_mss['label']} at {last_mss['price']} ({interval})."
    else:
        q1 = f"Consolidating around {cur_close} without fresh MSS."

    if e20 and e50:
        if cur_close > e20 > e50:
            ctrl = "Buyers in control (Price > EMA20 > EMA50)"
        elif cur_close < e20 < e50:
            ctrl = "Sellers in control (Price < EMA20 < EMA50)"
        else:
            ctrl = "Mixed / transitional control (Price inside EMA20/50)"
    else:
        ctrl = "Balanced / awaiting trend alignment"
    if dealing_range:
        ctrl += f"; {dealing_range['current_zone']} ({dealing_range['position_pct']}% of range)."

    lvl_parts: list[str] = []
    if bsl:
        lvl_parts.append(f"BSL {bsl['price']}")
    if ssl:
        lvl_parts.append(f"SSL {ssl['price']}")
    if pdh is not None and pdl is not None:
        lvl_parts.append(f"PDH {pdh} / PDL {pdl}")
    if mo is not None:
        lvl_parts.append(f"00:00 Open {mo['price']}")
    if dealing_range:
        lvl_parts.append(f"Eq {dealing_range['equilibrium']} / OTE {dealing_range['ote_705']}")
    q3 = ", ".join(lvl_parts) if lvl_parts else "Recent 3-bar swing extremes."

    next_parts: list[str] = []
    if bprs:
        next_parts.append(f"Watch BPR {bprs[-1]['bottom']}..{bprs[-1]['top']} reaction")
    elif fvgs:
        f = fvgs[-1]
        next_parts.append(f"Watch {f['label']} C.E. {f['mid']}")
    if bsl and ssl:
        next_parts.append(f"break above {bsl['price']} opens BSL run; loss of {ssl['price']} targets SSL")
    q4 = "; ".join(next_parts) if next_parts else "Wait for sweep + CISD/MSS confirmation before entry."

    rsi_txt = f"RSI {round(r14, 1)}" if r14 is not None else "RSI n/a"
    unicorn_count = sum(1 for z in zones if z.get("kind") == "UNICORN")
    q5 = f"Spot {cur_close} ({rsi_txt}), active zones: {len(fvgs)} FVG/iFVG, {len(obs)} OB/BB ({unicorn_count} Unicorn)."

    return {
        "swings": raw_swings[-14:],
        "levels": levels,
        "zones": zones,
        "mss": mss_events,
        "sessions": sessions,
        "macros": macros,
        "ndog": ndog_list[-3:],
        "nwog": nwog_list[-2:],
        "cbdr": cbdr,
        "std_projections": std_projections,
        "po3_narrative": po3_narrative,
        "dealing_range": dealing_range,
        "auto_setup": auto_setup,
        "historical_brackets": historical_brackets,
        "five_questions": {
            "what_just_happened": q1,
            "whos_in_control": ctrl,
            "what_levels_matter": q3,
            "what_could_happen_next": q4,
            "where_do_we_stand": q5,
        },
    }


def normalize_annotations(raw: Union[str, dict[str, Any], None]) -> Optional[dict[str, Any]]:
    """Validate and normalize agent-provided drawing annotations JSON/dict."""
    if raw is None:
        return None
    data: Any = raw
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return None
        try:
            data = json.loads(stripped)
        except Exception:
            return None
    if not isinstance(data, dict):
        return None

    out: dict[str, Any] = {
        "zones": [],
        "levels": [],
        "positions": [],
        "callouts": [],
        "fib": None,
    }

    for z in (data.get("zones") or [])[:20]:
        if not isinstance(z, dict):
            continue
        try:
            top = float(z["top"])
            bot = float(z["bottom"])
            t1 = int(z["t1"])
            t2 = int(z["t2"])
        except (KeyError, TypeError, ValueError):
            continue
        out["zones"].append({
            "t1": min(t1, t2),
            "t2": max(t1, t2),
            "top": max(top, bot),
            "bottom": min(top, bot),
            "mid": (top + bot) / 2.0,
            "label": str(z.get("label") or z.get("kind") or "Zone")[:40],
            "kind": str(z.get("kind") or "ZONE").upper()[:12],
            "color": str(z["color"]) if z.get("color") else None,
            "show_midline": bool(z.get("show_midline", True)),
        })

    for lv in (data.get("levels") or [])[:20]:
        if not isinstance(lv, dict) or lv.get("price") is None:
            continue
        try:
            price = float(lv["price"])
        except (TypeError, ValueError):
            continue
        out["levels"].append({
            "price": price,
            "label": str(lv.get("label") or f"{price}")[:40],
            "t1": int(lv["t1"]) if lv.get("t1") is not None else None,
            "t2": int(lv["t2"]) if lv.get("t2") is not None else None,
            "color": str(lv.get("color") or "#4b8bff"),
            "style": "dashed" if lv.get("style") == "dashed" else "solid",
        })

    for pos in (data.get("positions") or [])[:10]:
        if not isinstance(pos, dict):
            continue
        try:
            entry = float(pos["entry"])
            stop = float(pos["stop"])
            t1 = int(pos["t1"])
        except (KeyError, TypeError, ValueError):
            continue
        side = "SHORT" if str(pos.get("side") or "").upper() == "SHORT" else "LONG"
        tp1 = float(pos["tp1"]) if pos.get("tp1") is not None else None
        tp2 = float(pos["tp2"]) if pos.get("tp2") is not None else None
        tp3 = float(pos["tp3"]) if pos.get("tp3") is not None else None
        out["positions"].append({
            "side": side,
            "t1": t1,
            "t2": int(pos["t2"]) if pos.get("t2") is not None else None,
            "entry": entry,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "label": str(pos.get("label") or side)[:40],
        })

    for co in (data.get("callouts") or [])[:30]:
        if not isinstance(co, dict):
            continue
        try:
            t = int(co["time"])
            p = float(co["price"])
        except (KeyError, TypeError, ValueError):
            continue
        text = str(co.get("text") or "").strip()
        if not text:
            continue
        out["callouts"].append({
            "time": t,
            "price": p,
            "text": text[:120],
            "target_time": int(co["target_time"]) if co.get("target_time") is not None else None,
            "target_price": float(co["target_price"]) if co.get("target_price") is not None else None,
            "color": str(co.get("color") or "#4b8bff"),
        })

    fib = data.get("fib")
    if isinstance(fib, dict):
        try:
            out["fib"] = {
                "t1": int(fib["t1"]),
                "t2": int(fib["t2"]),
                "high": float(fib["high"]),
                "low": float(fib["low"]),
                "direction": "BEAR" if str(fib.get("direction") or "").upper() == "BEAR" else "BULL",
                "label": str(fib.get("label") or "OTE")[:32],
            }
        except (KeyError, TypeError, ValueError):
            out["fib"] = None

    if not any([out["zones"], out["levels"], out["positions"], out["callouts"], out["fib"]]):
        return None
    return out
