"""EMA and ATR used by the chart indicators. Pine seeds both with a simple average."""

from __future__ import annotations

import math


def ema(values: list[float], length: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if length <= 0 or len(values) < length:
        return out
    seed = sum(values[:length]) / length
    out[length - 1] = seed
    weight = 2.0 / (length + 1)
    prev = seed
    for index in range(length, len(values)):
        prev = values[index] * weight + prev * (1.0 - weight)
        out[index] = prev
    return out


def wilder(values: list[float], length: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if length <= 0 or len(values) < length:
        return out
    seed = sum(values[:length]) / length
    out[length - 1] = seed
    prev = seed
    for index in range(length, len(values)):
        prev = (prev * (length - 1) + values[index]) / length
        out[index] = prev
    return out


def true_ranges(highs: list[float], lows: list[float], closes: list[float]) -> list[float]:
    ranges: list[float] = []
    for index, (high, low) in enumerate(zip(highs, lows)):
        if index == 0:
            ranges.append(high - low)
            continue
        previous = closes[index - 1]
        ranges.append(max(high - low, abs(high - previous), abs(low - previous)))
    return ranges


def atr(highs: list[float], lows: list[float], closes: list[float], length: int = 14) -> list[float | None]:
    return wilder(true_ranges(highs, lows, closes), length)


def percent_angle(current: float | None, previous: float | None, pct_at_45: float = 0.10) -> float | None:
    """Mag Last scale. A one-bar move of pct_at_45 percent is 45 degrees."""
    if current is None or previous is None or previous == 0 or pct_at_45 <= 0:
        return None
    step = (current - previous) / previous * 100.0
    return math.atan(step / pct_at_45) * 180.0 / math.pi


def point_angle(current: float | None, previous: float | None, visual_ratio: float) -> float | None:
    """1m-spx scale. The ratio is in price points, not percent."""
    if current is None or previous is None or visual_ratio <= 0:
        return None
    slope = current - previous
    return math.atan(slope / visual_ratio) * 180.0 / math.pi
