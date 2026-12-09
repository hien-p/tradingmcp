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

import json
from datetime import datetime, timezone
from typing import Any, Optional, Union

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


def _compute_pdh_pdl(candles: list[dict[str, Any]], precision: int) -> tuple[Optional[float], Optional[float]]:
    if not candles:
        return None, None
    by_day: dict[str, tuple[float, float]] = {}
    day_order: list[str] = []
    for b in candles:
        d = datetime.fromtimestamp(b["time"], tz=timezone.utc).strftime("%Y-%m-%d")
        if d not in by_day:
            by_day[d] = (b["high"], b["low"])
            day_order.append(d)
        else:
            hi, lo = by_day[d]
            by_day[d] = (max(hi, b["high"]), min(lo, b["low"]))
    if len(day_order) < 2:
        return None, None
    prev_day = day_order[-2]
    pdh, pdl = by_day[prev_day]
    return _r(pdh, precision), _r(pdl, precision)


def _detect_fvgs_and_bpr(
    candles: list[dict[str, Any]],
    atr_vals: list[Optional[float]],
    precision: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    fvgs: list[dict[str, Any]] = []
    if len(candles) < 5:
        return fvgs, []

    last_time = candles[-1]["time"]
    for i in range(2, len(candles)):
        c1, c3 = candles[i - 2], candles[i]
        atr_ref = atr_vals[i] if i < len(atr_vals) and atr_vals[i] else max(1e-6, abs(candles[i]["high"] - candles[i]["low"]))
        min_gap = atr_ref * 0.15

        if c3["low"] > c1["high"] + min_gap:
            top = _r(c3["low"], precision)
            bot = _r(c1["high"], precision)
            fvgs.append({
                "kind": "FVG",
                "direction": "BULL",
                "label": "BISI FVG",
                "idx": i,
                "t1": c1["time"],
                "t2": last_time,
                "top": top,
                "bottom": bot,
                "mid": _r((top + bot) / 2.0, precision),
                "inverted": False,
                "mitigated": False,
            })
        elif c3["high"] < c1["low"] - min_gap:
            top = _r(c1["low"], precision)
            bot = _r(c3["high"], precision)
            fvgs.append({
                "kind": "FVG",
                "direction": "BEAR",
                "label": "SIBI FVG",
                "idx": i,
                "t1": c1["time"],
                "t2": last_time,
                "top": top,
                "bottom": bot,
                "mid": _r((top + bot) / 2.0, precision),
                "inverted": False,
                "mitigated": False,
            })

    # Track inversion (iFVG) and full mitigation over subsequent bars
    for f in fvgs:
        for k in range(f["idx"] + 1, len(candles)):
            bar = candles[k]
            if f["direction"] == "BULL" and not f["inverted"]:
                if bar["close"] < f["bottom"]:
                    f["inverted"] = True
                    f["kind"] = "iFVG"
                    f["direction"] = "BEAR"
                    f["label"] = "Bear iFVG"
                elif bar["low"] <= f["bottom"]:
                    f["mitigated"] = True
            elif f["direction"] == "BEAR" and not f["inverted"]:
                if bar["close"] > f["top"]:
                    f["inverted"] = True
                    f["kind"] = "iFVG"
                    f["direction"] = "BULL"
                    f["label"] = "Bull iFVG"
                elif bar["high"] >= f["top"]:
                    f["mitigated"] = True
            else:
                # Already inverted; check if re-broken
                if f["direction"] == "BEAR" and bar["close"] > f["top"]:
                    f["mitigated"] = True
                elif f["direction"] == "BULL" and bar["close"] < f["bottom"]:
                    f["mitigated"] = True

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
                bprs.append({
                    "kind": "BPR",
                    "direction": fb["direction"],
                    "label": "BPR",
                    "t1": min(fa["t1"], fb["t1"]),
                    "t2": last_time,
                    "top": _r(ov_top, precision),
                    "bottom": _r(ov_bot, precision),
                    "mid": _r((ov_top + ov_bot) / 2.0, precision),
                })

    active_fvgs = [
        {k: v for k, v in f.items() if k != "idx"}
        for f in fvgs[-40:]
        if not f["mitigated"]
    ]
    if len(active_fvgs) < 4:
        # Include freshest iFVGs or recent FVGs for context
        active_fvgs = [{k: v for k, v in f.items() if k != "idx"} for f in fvgs[-6:]]
    return active_fvgs[-6:], bprs[-2:]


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
    last_time = candles[-1]["time"]

    for i in range(1, len(candles) - 2):
        cur = candles[i]
        nxt = candles[i + 1]
        nxt2 = candles[i + 2]
        nxt_body = abs(nxt["close"] - nxt["open"])
        if nxt_body < avg_body * 1.15:
            continue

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
                    "t1": cur["time"],
                    "t2": last_time,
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
                    "t1": cur["time"],
                    "t2": last_time,
                    "top": top,
                    "bottom": bot,
                    "mid": _r((top + bot) / 2.0, precision),
                    "unicorn": False,
                })

    # Upgrade breached OBs into Breaker Blocks (BB) and detect Unicorn overlap (BB + FVG)
    cleaned: list[dict[str, Any]] = []
    for ob in obs[-20:]:
        broken_dir: Optional[str] = None
        for k in range(ob["idx"] + 3, len(candles)):
            c = candles[k]["close"]
            if ob["direction"] == "BULL" and c < ob["bottom"]:
                broken_dir = "BEAR"
                break
            if ob["direction"] == "BEAR" and c > ob["top"]:
                broken_dir = "BULL"
                break
        if broken_dir:
            ob["kind"] = "BB"
            ob["direction"] = broken_dir
            ob["label"] = f"{'Bull' if broken_dir == 'BULL' else 'Bear'} BB"
            for f in fvgs:
                if f["direction"] == broken_dir and min(ob["top"], f["top"]) > max(ob["bottom"], f["bottom"]):
                    ob["kind"] = "UNICORN"
                    ob["unicorn"] = True
                    ob["label"] = f"{'Bull' if broken_dir == 'BULL' else 'Bear'} Unicorn"
                    break
        cleaned.append({k: v for k, v in ob.items() if k != "idx"})

    return cleaned[-4:]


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


def detect_ict_structure(
    candles: list[dict[str, Any]],
    precision: int = 2,
    interval: str = "5m",
) -> dict[str, Any]:
    """Compute ICT/SMC structure, Dealing Range OTE, and 5-Question Desk Read."""
    if len(candles) < 12:
        return {
            "swings": [],
            "levels": [],
            "zones": [],
            "mss": [],
            "dealing_range": None,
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

    swings = _detect_3bar_swings(candles, precision)
    pdh, pdl = _compute_pdh_pdl(candles, precision)
    fvgs, bprs = _detect_fvgs_and_bpr(candles, atr_vals, precision)
    obs = _detect_order_blocks_and_breakers(candles, fvgs, precision)
    mss_events = _detect_mss(candles, swings, precision)
    dealing_range = _compute_dealing_range(candles, swings, precision)

    cur_close = candles[-1]["close"]
    last_time = candles[-1]["time"]
    first_time = candles[-min(120, len(candles))]["time"]

    # Nearest unswept BSL (above price) and SSL (below price)
    levels: list[dict[str, Any]] = []
    if pdh is not None:
        levels.append({"price": pdh, "label": "PDH", "t1": first_time, "t2": last_time, "color": "#ef5350", "style": "dashed"})
    if pdl is not None:
        levels.append({"price": pdl, "label": "PDL", "t1": first_time, "t2": last_time, "color": "#26a69a", "style": "dashed"})

    above_swings = [s for s in swings if s["kind"] == "SH" and s["price"] > cur_close]
    below_swings = [s for s in swings if s["kind"] == "SL" and s["price"] < cur_close]
    bsl = min(above_swings, key=lambda s: s["price"]) if above_swings else None
    ssl = max(below_swings, key=lambda s: s["price"]) if below_swings else None
    if bsl:
        levels.append({"price": bsl["price"], "label": "BSL", "t1": bsl["time"], "t2": last_time, "color": "#f59e0b", "style": "solid"})
    if ssl:
        levels.append({"price": ssl["price"], "label": "SSL", "t1": ssl["time"], "t2": last_time, "color": "#38bdf8", "style": "solid"})

    zones = [*fvgs, *bprs, *obs]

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
        "swings": swings[-14:],
        "levels": levels,
        "zones": zones,
        "mss": mss_events,
        "dealing_range": dealing_range,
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
