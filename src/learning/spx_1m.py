"""1m-spx entries.

The chart indicator measures EMA slope in index points. Alpaca has no $SPX
series, so the same rules run on SPY with the point ratio scaled by
price / 6000. A degree then means about the same percent move it means on
the index. This does not change the live alarm.
"""

from __future__ import annotations

from typing import Any

from src.learning.mag_last import _closed_index, _completed
from src.learning.series import atr, ema, point_angle
from src.tools.bars import parse_et

VISUAL_RATIO = 1.256975
SPX_LEVEL = 6000.0
EMA10_MIN = 40.0
EMA21_MIN = 10.0
FLAT_ANGLE = 15.0
MAX_CLOSE_ATR = 0.40
FAN_BARS = 20
MIN_BODY = 0.25
BB_LENGTH = 20
BB_MULT = 2.0
MAX_OUTSIDE = 75.0


def replay_spx(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = []
    for bar in bars:
        opened = parse_et(str(bar.get("datetime") or ""))
        if opened is None:
            continue
        ordered.append((opened, bar))
    ordered.sort(key=lambda item: item[0])
    if len(ordered) < 60:
        return []
    moments = [item[0] for item in ordered]
    opens = [float(item[1]["open"]) for item in ordered]
    highs = [float(item[1]["high"]) for item in ordered]
    lows = [float(item[1]["low"]) for item in ordered]
    closes = [float(item[1]["close"]) for item in ordered]
    prepared = [item[1] | {"datetime": item[0].strftime("%Y-%m-%d %H:%M:%S")} for item in ordered]
    five = _completed(prepared, 5)
    fifteen = _completed(prepared, 15)
    ema10 = ema(closes, 10)
    ema21 = ema(closes, 21)
    ema50 = ema(closes, 50)
    ranges = atr(highs, lows, closes, 14)
    packed = False
    since_pack = 0
    direction = 0
    signals: list[dict[str, Any]] = []
    for index, moment in enumerate(moments):
        clock = moment.hour * 60 + moment.minute
        if not (9 * 60 + 45 <= clock < 16 * 60):
            direction = 0
            continue
        fast, slow, slow50 = ema10[index], ema21[index], ema50[index]
        if fast is None or slow is None or slow50 is None or index == 0:
            continue
        ratio = VISUAL_RATIO * (closes[index] / SPX_LEVEL)
        angle10 = point_angle(fast, ema10[index - 1], ratio)
        angle21 = point_angle(slow, ema21[index - 1], ratio * 5.0)
        angle50 = point_angle(slow50, ema50[index - 1], ratio)
        if angle10 is None or angle21 is None or angle50 is None:
            continue
        band = ranges[index]
        compressed = (
            band is not None
            and band > 0
            and abs(fast - slow50) <= band * MAX_CLOSE_ATR
            and abs(slow - slow50) <= band * MAX_CLOSE_ATR
            and abs(angle50) < FLAT_ANGLE
        )
        if compressed:
            packed = True
            since_pack = 0
        elif packed:
            since_pack += 1
            if since_pack > FAN_BARS:
                packed = False
        five_index = _closed_index(five, moment, 5)
        fifteen_index = _closed_index(fifteen, moment, 15)
        cross5 = _cross_sign(five, five_index)
        side15 = _side(fifteen, fifteen_index)
        block_bull = _outside(five, five_index, "high") or _outside(fifteen, fifteen_index, "high")
        block_bear = _outside(five, five_index, "low") or _outside(fifteen, fifteen_index, "low")
        span = max(highs[index] - lows[index], 0.0001)
        body = abs(closes[index] - opens[index]) / span
        bull_body = closes[index] > opens[index] and body >= MIN_BODY
        bear_body = closes[index] < opens[index] and body >= MIN_BODY
        previous_fast = ema10[index - 1]
        previous_slow = ema21[index - 1]
        bull_cross = previous_fast is not None and previous_slow is not None and previous_fast <= previous_slow and fast > slow
        bear_cross = previous_fast is not None and previous_slow is not None and previous_fast >= previous_slow and fast < slow
        five_call = cross5 > 0 and not compressed and not block_bull
        five_put = cross5 < 0 and not compressed and not block_bear
        trend_call = angle10 >= EMA10_MIN and slow > float(ema21[index - 1] or slow) and (angle21 >= EMA21_MIN or bull_cross) and not block_bull and not compressed and (side15 == 1 or five_call)
        trend_put = angle10 <= -EMA10_MIN and slow < float(ema21[index - 1] or slow) and (angle21 <= -EMA21_MIN or bear_cross) and not block_bear and not compressed and (side15 == -1 or five_put)
        fan_call = packed and not compressed and not block_bull and side15 == 1 and fast > slow > slow50 and angle10 >= EMA10_MIN and bull_body
        fan_put = packed and not compressed and not block_bear and side15 == -1 and fast < slow < slow50 and angle10 <= -EMA10_MIN and bear_body
        if direction != 0:
            continue
        if five_call or trend_call or fan_call:
            direction = 1
            path = "5m" if five_call else "fan" if fan_call and not trend_call else "trend"
            signals.append(_row(moment, "CALL", path, closes[index], angle10))
            if fan_call:
                packed = False
        elif five_put or trend_put or fan_put:
            direction = -1
            path = "5m" if five_put else "fan" if fan_put and not trend_put else "trend"
            signals.append(_row(moment, "PUT", path, closes[index], angle10))
            if fan_put:
                packed = False
    return signals


def _row(moment: Any, direction: str, path: str, price: float, angle: float) -> dict[str, Any]:
    return {
        "at": moment.isoformat(),
        "direction": direction,
        "path": path,
        "price": round(price, 4),
        "ema10Angle": round(angle, 2),
        "indicator": "spx_1m",
        "scale": "SPY proxy, point angle scaled by price/6000",
    }


def _cross_sign(higher: list[dict[str, Any]], index: int | None) -> int:
    if index is None or index < 1:
        return 0
    closes = [float(bar["close"]) for bar in higher[: index + 1]]
    fast = ema(closes, 10)
    slow = ema(closes, 21)
    if fast[index] is None or slow[index] is None or fast[index - 1] is None or slow[index - 1] is None:
        return 0
    if fast[index - 1] <= slow[index - 1] and fast[index] > slow[index]:
        return 1
    if fast[index - 1] >= slow[index - 1] and fast[index] < slow[index]:
        return -1
    return 0


def _side(higher: list[dict[str, Any]], index: int | None) -> int:
    if index is None:
        return 0
    closes = [float(bar["close"]) for bar in higher[: index + 1]]
    fast = ema(closes, 10)
    slow = ema(closes, 21)
    if fast[index] is None or slow[index] is None:
        return 0
    if fast[index] > slow[index]:
        return 1
    if fast[index] < slow[index]:
        return -1
    return 0


def _outside(higher: list[dict[str, Any]], index: int | None, edge: str) -> bool:
    if index is None or index + 1 < BB_LENGTH:
        return False
    window = higher[index + 1 - BB_LENGTH : index + 1]
    closes = [float(bar["close"]) for bar in window]
    mean = sum(closes) / len(closes)
    variance = sum((price - mean) ** 2 for price in closes) / len(closes)
    deviation = variance ** 0.5
    upper = mean + BB_MULT * deviation
    lower = mean - BB_MULT * deviation
    bar = higher[index]
    span = max(float(bar["high"]) - float(bar["low"]), 0.0001)
    if edge == "high":
        outside = max(0.0, float(bar["high"]) - max(float(bar["low"]), upper)) / span * 100.0
    else:
        outside = max(0.0, min(float(bar["high"]), lower) - float(bar["low"])) / span * 100.0
    return outside >= MAX_OUTSIDE
