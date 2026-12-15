"""Mag Last entries from 1-minute bars.

The rules follow pine/mag_last.pine: a cross after the angle has already pushed,
a fan out of a compressed bundle, or one 1-minute entry when the closed 5-minute
EMA 10 angle turns through 20° before the 15-minute trend has turned.
Signals are research marks. They do not change the live alarm.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from src.learning.series import atr, ema, percent_angle
from src.tools.bars import parse_et

PCT_AT_45 = 0.10
MIN_ANGLE = 20.0
LOWER_ENTRY_ANGLE = 15.0
PRICE_FOR_LOWER_ANGLE = 400.0
MIN_BODY = 0.25
MAX_CLOSE_ATR = 0.40
FAN_BARS = 20
AVG_CANDLE_BARS = 14


def _bucket(moment: datetime, minutes: int) -> datetime | None:
    clock = moment.hour * 60 + moment.minute
    session_open = 9 * 60 + 30
    if clock < session_open or clock >= 16 * 60:
        return None
    offset = clock - session_open
    start = session_open + (offset // minutes) * minutes
    return moment.replace(hour=start // 60, minute=start % 60, second=0, microsecond=0)


def _in_session(moment: datetime) -> bool:
    clock = moment.hour * 60 + moment.minute
    return 9 * 60 + 45 <= clock < 16 * 60


def _completed(bars: list[dict[str, Any]], minutes: int) -> list[dict[str, Any]]:
    groups: dict[datetime, list[dict[str, Any]]] = {}
    for bar in bars:
        opened = parse_et(str(bar.get("datetime") or ""))
        if opened is None:
            continue
        key = _bucket(opened, minutes)
        if key is None:
            continue
        groups.setdefault(key, []).append(bar)
    finished: list[dict[str, Any]] = []
    for key in sorted(groups):
        chunk = groups[key]
        if len(chunk) < minutes:
            continue
        finished.append(
            {
                "datetime": key,
                "open": float(chunk[0]["open"]),
                "high": max(float(bar["high"]) for bar in chunk),
                "low": min(float(bar["low"]) for bar in chunk),
                "close": float(chunk[-1]["close"]),
            }
        )
    return finished


def _closed_index(higher: list[dict[str, Any]], moment: datetime, minutes: int) -> int | None:
    found: int | None = None
    for index, bar in enumerate(higher):
        opened = bar["datetime"]
        if not isinstance(opened, datetime):
            return found
        if opened + timedelta(minutes=minutes) <= moment:
            found = index
        else:
            break
    return found


def replay_mag_last(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return Call and Put entries. Each row is one confirmed 1-minute signal."""
    ordered = []
    for bar in bars:
        opened = parse_et(str(bar.get("datetime") or ""))
        if opened is None:
            continue
        ordered.append((opened, bar))
    ordered.sort(key=lambda item: item[0])
    if not ordered:
        return []
    moments = [item[0] for item in ordered]
    opens = [float(item[1]["open"]) for item in ordered]
    highs = [float(item[1]["high"]) for item in ordered]
    lows = [float(item[1]["low"]) for item in ordered]
    closes = [float(item[1]["close"]) for item in ordered]
    ema10 = ema(closes, 10)
    ema21 = ema(closes, 21)
    ema50 = ema(closes, 50)
    sma50 = _sma(closes, 50)
    ranges = atr(highs, lows, closes, 14)
    five = _completed([item[1] | {"datetime": item[0].strftime("%Y-%m-%d %H:%M:%S")} for item in ordered], 5)
    fifteen = _completed([item[1] | {"datetime": item[0].strftime("%Y-%m-%d %H:%M:%S")} for item in ordered], 15)
    five_close = [float(bar["close"]) for bar in five]
    fifteen_close = [float(bar["close"]) for bar in fifteen]
    five_ema = ema(five_close, 10)
    fifteen_fast = ema(fifteen_close, 10)
    fifteen_slow = ema(fifteen_close, 21)

    rise_angle = 0.0
    fall_angle = 0.0
    swing_rise = 0.0
    swing_fall = 0.0
    bull5_open = False
    bear5_open = False
    used_bull5 = False
    used_bear5 = False
    packed = False
    since_pack = 0
    direction = 0
    signals: list[dict[str, Any]] = []
    previous_angle5: float | None = None

    for index, moment in enumerate(moments):
        fast = ema10[index]
        slow = ema21[index]
        slow50 = ema50[index]
        mean50 = sma50[index]
        if fast is None or slow is None or slow50 is None or mean50 is None:
            continue
        angle = percent_angle(fast, ema10[index - 1] if index else None, PCT_AT_45)
        if angle is None:
            continue
        bar_range = max(highs[index] - lows[index], 0.0001)
        body_share = abs(closes[index] - opens[index]) / bar_range
        bull_body = closes[index] > opens[index] and body_share >= MIN_BODY
        bear_body = closes[index] < opens[index] and body_share >= MIN_BODY
        band = ranges[index]
        compressed = (
            band is not None
            and band > 0
            and abs(fast - slow50) <= band * MAX_CLOSE_ATR
            and abs(slow - slow50) <= band * MAX_CLOSE_ATR
        )
        bundle = max(fast, slow, mean50) - min(fast, slow, mean50)
        candle = _average_range(highs, lows, index, AVG_CANDLE_BARS)
        stacked = (fast > slow > mean50) or (fast < slow < mean50)
        braided = candle is not None and candle > 0 and bundle <= candle and not stacked
        entry_angle = LOWER_ENTRY_ANGLE if closes[index] < PRICE_FOR_LOWER_ANGLE else MIN_ANGLE
        five_index = _closed_index(five, moment, 5)
        fifteen_index = _closed_index(fifteen, moment, 15)
        angle5 = None
        if five_index is not None and five_ema[five_index] is not None and five_index > 0:
            angle5 = percent_angle(five_ema[five_index], five_ema[five_index - 1], PCT_AT_45)
        side15 = 0
        if (
            fifteen_index is not None
            and fifteen_fast[fifteen_index] is not None
            and fifteen_slow[fifteen_index] is not None
        ):
            if fifteen_fast[fifteen_index] > fifteen_slow[fifteen_index]:
                side15 = 1
            elif fifteen_fast[fifteen_index] < fifteen_slow[fifteen_index]:
                side15 = -1
        previous_fast = ema10[index - 1] if index else None
        previous_slow = ema21[index - 1] if index else None
        bull_cross = (
            previous_fast is not None
            and previous_slow is not None
            and previous_fast <= previous_slow
            and fast > slow
        )
        bear_cross = (
            previous_fast is not None
            and previous_slow is not None
            and previous_fast >= previous_slow
            and fast < slow
        )
        if fast < slow:
            swing_fall = min(swing_fall, angle)
        else:
            swing_fall = 0.0
        if fast > slow:
            swing_rise = max(swing_rise, angle)
        else:
            swing_rise = 0.0
        if angle5 is None or angle5 >= 0:
            bear5_open = False
            used_bear5 = False
        elif angle5 <= -MIN_ANGLE and (previous_angle5 or 0.0) > -MIN_ANGLE:
            bear5_open = True
        if angle5 is None or angle5 <= 0:
            bull5_open = False
            used_bull5 = False
        elif angle5 >= MIN_ANGLE and (previous_angle5 or 0.0) < MIN_ANGLE:
            bull5_open = True
        previous_angle5 = angle5
        new_call = False
        new_put = False
        path = ""
        if bull_cross:
            rise_angle = max(rise_angle, angle)
            if _in_session(moment) and rise_angle >= entry_angle and bull_body and not compressed and not braided and side15 == 1:
                new_call = True
                path = "cross"
            rise_angle = 0.0
            fall_angle = 0.0
        elif bear_cross:
            fall_angle = min(fall_angle, angle)
            if _in_session(moment) and fall_angle <= -entry_angle and bear_body and not compressed and not braided and side15 == -1:
                new_put = True
                path = "cross"
            rise_angle = 0.0
            fall_angle = 0.0
        elif fast < slow:
            rise_angle = max(rise_angle, angle)
        elif fast > slow:
            fall_angle = min(fall_angle, angle)
        if compressed:
            packed = True
            since_pack = 0
        elif packed:
            since_pack += 1
            if since_pack > FAN_BARS:
                packed = False
        previous_sep = 0.0
        if index and ema10[index - 1] is not None and ema21[index - 1] is not None:
            previous_sep = float(ema10[index - 1]) - float(ema21[index - 1])
        fan_call = packed and not compressed and not braided and direction == 0 and closes[index] > fast and closes[index] > slow and closes[index] > slow50 and (fast - slow) > previous_sep and bull_body and side15 == 1
        fan_put = packed and not compressed and not braided and direction == 0 and closes[index] < fast and closes[index] < slow and closes[index] < slow50 and (slow - fast) > -previous_sep and bear_body and side15 == -1
        if _in_session(moment) and fan_call:
            new_call = True
            packed = False
            path = path or "fan"
        elif _in_session(moment) and fan_put:
            new_put = True
            packed = False
            path = path or "fan"
        lead_call = bull5_open and not used_bull5 and side15 != 1 and fast > slow and swing_rise >= entry_angle and bull_body and not compressed and not braided
        lead_put = bear5_open and not used_bear5 and side15 != -1 and fast < slow and swing_fall <= -entry_angle and bear_body and not compressed and not braided
        if _in_session(moment) and lead_call and direction != 1:
            new_call = True
            used_bull5 = True
            path = path or "lead"
        elif _in_session(moment) and lead_put and direction != -1:
            new_put = True
            used_bear5 = True
            path = path or "lead"
        if new_call:
            direction = 1
            signals.append(_signal(moment, "CALL", path or "cross", closes[index], angle))
        elif new_put:
            direction = -1
            signals.append(_signal(moment, "PUT", path or "cross", closes[index], angle))
    return signals


def _signal(moment: datetime, direction: str, path: str, price: float, angle: float) -> dict[str, Any]:
    return {
        "at": moment.isoformat(),
        "direction": direction,
        "path": path,
        "price": round(price, 4),
        "ema10Angle": round(angle, 2),
        "indicator": "mag_last",
    }


def _sma(values: list[float], length: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < length:
        return out
    total = sum(values[:length])
    out[length - 1] = total / length
    for index in range(length, len(values)):
        total += values[index] - values[index - length]
        out[index] = total / length
    return out


def _average_range(highs: list[float], lows: list[float], index: int, length: int) -> float | None:
    start = index - length + 1
    if start < 0:
        return None
    return sum(highs[pos] - lows[pos] for pos in range(start, index + 1)) / length
