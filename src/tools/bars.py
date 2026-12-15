"""Bar clock and path math. Indicator formulas stay in OceanView-API."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from src.models.records import as_float

ET = ZoneInfo("America/New_York")


def parse_et(value: str | None) -> datetime | None:
    """Parse an OceanView timestamp. Naive values are US Eastern."""
    text = str(value or "").strip()
    if not text:
        return None
    normalized = text.replace(" ", "T", 1) if (" " in text and "T" not in text) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=ET)
    return parsed.astimezone(ET)


def bar_open(bar: dict[str, Any]) -> datetime | None:
    return parse_et(str(bar.get("datetime") or bar.get("timestamp") or ""))


def _price(bar: dict[str, Any], field: str) -> float | None:
    value = as_float(bar.get(field))
    if value is None:
        return None
    return value


def bars_on_session(bars: list[dict[str, Any]], entry_at: datetime) -> list[dict[str, Any]]:
    """Keep bars from the entry's Eastern calendar day.

    A later session's high is not the path after this alarm.
    """
    day = entry_at.astimezone(ET).date()
    kept: list[dict[str, Any]] = []
    for bar in bars:
        opened = bar_open(bar)
        if opened is not None and opened.astimezone(ET).date() == day:
            kept.append(bar)
    return kept


def bars_opening_at_or_after(
    bars: list[dict[str, Any]],
    entry_at: datetime,
) -> list[dict[str, Any]]:
    selected: list[tuple[datetime, dict[str, Any]]] = []
    for bar in bars:
        opened = bar_open(bar)
        if opened is None or opened < entry_at:
            continue
        selected.append((opened, bar))
    selected.sort(key=lambda item: item[0])
    return [bar for _, bar in selected]


def last_bar_closed_by(
    bars: list[dict[str, Any]],
    entry_at: datetime,
    bar_minutes: int,
) -> dict[str, Any] | None:
    """Latest bar whose close is at or before ``entry_at``. Its range is not used."""
    best: tuple[datetime, dict[str, Any]] | None = None
    span = timedelta(minutes=bar_minutes)
    for bar in bars:
        opened = bar_open(bar)
        if opened is None:
            continue
        closed = opened + span
        if closed <= entry_at and (best is None or opened > best[0]):
            best = (opened, bar)
    return None if best is None else best[1]


def horizon_bars(
    bars: list[dict[str, Any]],
    entry_at: datetime,
    horizon_minutes: int,
    bar_minutes: int,
) -> list[dict[str, Any]]:
    """Bars that open at or after the entry and close inside the horizon.

    A coarser bar cannot satisfy this. Using its high and low would include
    prices from outside the window.
    """
    if bar_minutes > horizon_minutes:
        return []
    end = entry_at + timedelta(minutes=horizon_minutes)
    span = timedelta(minutes=bar_minutes)
    chosen: list[tuple[datetime, dict[str, Any]]] = []
    for bar in bars:
        opened = bar_open(bar)
        if opened is None or opened < entry_at:
            continue
        if opened + span <= end:
            chosen.append((opened, bar))
    chosen.sort(key=lambda item: item[0])
    return [bar for _, bar in chosen]


def excursion_pct(
    entry_price: float,
    direction: str,
    bars: list[dict[str, Any]],
) -> dict[str, float] | None:
    """Favorable and adverse percent from bar highs and lows. Underlying only."""
    if entry_price <= 0 or not bars:
        return None
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []
    for bar in bars:
        high = _price(bar, "high")
        low = _price(bar, "low")
        close = _price(bar, "close")
        if high is None or low is None or close is None:
            continue
        highs.append(high)
        lows.append(low)
        closes.append(close)
    if not highs:
        return None
    side = direction.upper()
    last = closes[-1]
    if side == "PUT":
        mfe = (entry_price - min(lows)) / entry_price * 100.0
        mae = (max(highs) - entry_price) / entry_price * 100.0
        close_move = (entry_price - last) / entry_price * 100.0
    else:
        mfe = (max(highs) - entry_price) / entry_price * 100.0
        mae = (entry_price - min(lows)) / entry_price * 100.0
        close_move = (last - entry_price) / entry_price * 100.0
    return {
        "mfePct": round(mfe, 4),
        "maePct": round(mae, 4),
        "closeMovePct": round(close_move, 4),
    }


def minutes_between(start: datetime, end: datetime) -> float:
    return round((end - start).total_seconds() / 60.0, 4)


def time_to_favorable_minutes(
    entry_price: float,
    direction: str,
    bars: list[dict[str, Any]],
    entry_at: datetime,
    bar_minutes: int,
    min_mfe_pct: float,
) -> float | None:
    """Minutes from the entry to the close of the first bar that clears the floor.

    The clock is the bar close, so the value is an upper bound at this bar size.
    """
    if entry_price <= 0:
        return None
    span = timedelta(minutes=bar_minutes)
    ordered = sorted(
        ((bar_open(bar), bar) for bar in bars),
        key=lambda item: item[0] or entry_at,
    )
    consumed: list[dict[str, Any]] = []
    for opened, bar in ordered:
        if opened is None:
            continue
        consumed.append(bar)
        path = excursion_pct(entry_price, direction, consumed)
        if path is None:
            continue
        if path["mfePct"] >= min_mfe_pct:
            return minutes_between(entry_at, opened + span)
    return None
