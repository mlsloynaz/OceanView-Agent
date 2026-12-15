"""Measure one alarm against later bars. Does not place trades or write rules."""

from __future__ import annotations

from typing import Any

from src.config.criteria import SuccessCriteria
from src.models.records import as_float
from src.tools.bars import (
    bars_on_session,
    bars_opening_at_or_after,
    excursion_pct,
    horizon_bars,
    last_bar_closed_by,
    minutes_between,
    parse_et,
    time_to_favorable_minutes,
    bar_open,
)
from src.tools.indicator_reader import features_from_record

DIRECTION = {
    "call": "CALL",
    "put": "PUT",
    "alcista": "CALL",
    "bajista": "PUT",
    "long": "CALL",
    "short": "PUT",
}


def normalize_direction(value: object) -> str | None:
    key = str(value or "").strip().lower()
    return DIRECTION.get(key)


def _unmeasurable(reason: str) -> dict[str, Any]:
    return {"measurable": False, "reason": reason}


def _measure_window(
    *,
    entry_price: float,
    direction: str,
    window: list[dict[str, Any]],
    entry_at: Any,
    bar_minutes: int,
    criteria: SuccessCriteria,
    empty_reason: str,
) -> dict[str, Any]:
    path = excursion_pct(entry_price, direction, window)
    if path is None:
        return _unmeasurable(empty_reason)
    opened = bar_open(window[0])
    delay = None if opened is None else minutes_between(entry_at, opened)
    reached = time_to_favorable_minutes(
        entry_price,
        direction,
        window,
        entry_at,
        bar_minutes,
        criteria.min_mfe_pct,
    )
    verdict = criteria.judge(path["mfePct"], path["maePct"])
    return {
        "measurable": True,
        "mfePct": path["mfePct"],
        "maePct": path["maePct"],
        "closeMovePct": path["closeMovePct"],
        "outcome": verdict,
        "entryDelayMinutes": delay,
        "timeToFavorableMinutes": reached,
        "barCount": len(window),
    }


def evaluate_record(
    record: dict[str, Any],
    bars: list[dict[str, Any]],
    criteria: SuccessCriteria,
    *,
    bar_minutes: int = 15,
) -> dict[str, Any]:
    """Evaluate horizons and the session path for one alarm record.

    ``entryPrice`` on the record is the price captured when the alarm rang.
    When it is missing, the close of the last bar that had already closed is
    used and labeled. That reconstructed price is not the alarm's own print.
    """
    entry_at = parse_et(str(record.get("entryAt") or record.get("triggeredAt") or ""))
    direction = normalize_direction(record.get("direction") or record.get("side"))
    features = features_from_record(record, entry_at)
    base = {
        "id": record.get("id") or record.get("entryId"),
        "symbol": str(record.get("symbol") or "").upper(),
        "direction": direction,
        "entryAt": None if entry_at is None else entry_at.isoformat(),
        "ruleKeys": record.get("ruleKeys") or [],
        "features": features["present"],
        "missingFeatures": features["missing"],
        "barMinutes": bar_minutes,
        "optionsPnl": None,
        "optionsPnlReason": "No historical option quotes are stored on the alarm.",
    }
    if entry_at is None:
        base["horizons"] = {}
        base["session"] = _unmeasurable("missing timestamp")
        return base
    if direction is None:
        base["horizons"] = {}
        base["session"] = _unmeasurable("missing direction")
        return base

    session_bars = bars_on_session(bars, entry_at)
    captured = as_float(record.get("entryPrice"))
    price_source = "captured_at_alarm"
    entry_price = captured
    if entry_price is None or entry_price <= 0:
        closed = last_bar_closed_by(session_bars, entry_at, bar_minutes)
        reconstructed = None if closed is None else as_float(closed.get("close"))
        if reconstructed is None or reconstructed <= 0:
            base["entryPrice"] = None
            base["entryPriceSource"] = None
            base["horizons"] = {
                str(minutes): _unmeasurable("no entry price and no same-session bar closed before the alarm")
                for minutes in criteria.horizons
            }
            base["session"] = _unmeasurable("no entry price and no same-session bar closed before the alarm")
            return base
        entry_price = reconstructed
        price_source = "last_closed_bar_before_trigger"

    horizons: dict[str, Any] = {}
    for minutes in criteria.horizons:
        if bar_minutes > minutes:
            horizons[str(minutes)] = _unmeasurable(
                f"{bar_minutes}m bars are coarser than the {minutes}m horizon"
            )
            continue
        window = horizon_bars(session_bars, entry_at, minutes, bar_minutes)
        horizons[str(minutes)] = _measure_window(
            entry_price=entry_price,
            direction=direction,
            window=window,
            entry_at=entry_at,
            bar_minutes=bar_minutes,
            criteria=criteria,
            empty_reason=(
                f"no {bar_minutes}m bar opens at or after the alarm and closes within {minutes}m"
            ),
        )

    after = bars_opening_at_or_after(session_bars, entry_at)
    session = _measure_window(
        entry_price=entry_price,
        direction=direction,
        window=after,
        entry_at=entry_at,
        bar_minutes=bar_minutes,
        criteria=criteria,
        empty_reason="no stored bar on this session opens at or after the alarm",
    )
    if session.get("measurable"):
        session["window"] = "session_after_entry"
    base.update(
        {
            "entryPrice": round(entry_price, 6),
            "entryPriceSource": price_source,
            "horizons": horizons,
            "session": session,
        }
    )
    return base
