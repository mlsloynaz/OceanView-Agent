"""Evaluate the active alarm's stored history. Read-only."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from src.config.criteria import SuccessCriteria
from src.tools.alarm_evaluator import evaluate_record


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def _cohort_summary(rows: list[dict[str, Any]], min_sample: int) -> dict[str, Any]:
    session_rows = [row for row in rows if (row.get("session") or {}).get("measurable")]
    session_successful = sum(1 for row in session_rows if row["session"].get("outcome") == "successful")
    session_unsuccessful = sum(1 for row in session_rows if row["session"].get("outcome") == "unsuccessful")
    minute_measurable = 0
    horizon_summary: dict[str, Any] = {}
    for label in ("1", "3", "5", "10", "15"):
        measured = [
            row for row in rows
            if ((row.get("horizons") or {}).get(label) or {}).get("measurable")
        ]
        if measured:
            minute_measurable = max(minute_measurable, len(measured))
        horizon_successful = sum(
            1 for row in measured if row["horizons"][label].get("outcome") == "successful"
        )
        horizon_summary[label] = {
            "measurable": len(measured),
            "successful": horizon_successful,
            "unsuccessful": len(measured) - horizon_successful,
            "continuationProbability": _rate(horizon_successful, len(measured)),
            "falseSignalRate": _rate(len(measured) - horizon_successful, len(measured)),
        }
    sample = len(session_rows)
    return {
        "rows": len(rows),
        "sessionMeasurable": sample,
        "sessionSuccessful": session_successful,
        "sessionUnsuccessful": session_unsuccessful,
        "continuationProbability": _rate(session_successful, sample),
        "falseSignalRate": _rate(session_unsuccessful, sample),
        "minuteHorizonMeasurable": minute_measurable,
        "horizons": horizon_summary,
        "sufficientSample": sample >= min_sample,
        "window": "session_after_entry",
        "measures": "underlying_price",
    }


def _weaknesses(
    *,
    alarm: dict[str, Any],
    priced_summary: dict[str, Any],
    trigger_summary: dict[str, Any],
    priced_reasons: Counter[str],
    trigger_reasons: Counter[str],
    rules_without_table: list[str],
    min_sample: int,
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if not alarm.get("found"):
        found.append(
            {
                "id": "active-alarm-missing",
                "statement": "The active_movements configuration row is missing or has no rule keys.",
                "evidence": alarm,
            }
        )
    if priced_summary["rows"] and priced_summary["sessionMeasurable"] == 0:
        found.append(
            {
                "id": "priced-entries-outside-candle-window",
                "statement": (
                    "Priced alarms cannot be scored. No stored 15-minute bar opens at or after them. "
                    "The candle table keeps a short window, and these rows sit outside it."
                ),
                "evidence": {
                    "pricedRows": priced_summary["rows"],
                    "reasons": dict(priced_reasons),
                },
            }
        )
    if (
        (priced_summary["rows"] or trigger_summary["rows"])
        and priced_summary["minuteHorizonMeasurable"] == 0
        and trigger_summary["minuteHorizonMeasurable"] == 0
    ):
        found.append(
            {
                "id": "minute-horizons-not-measurable",
                "statement": (
                    "None of these alarms have a measurable 1, 3, 5, 10, or 15 minute excursion. "
                    "A 15-minute bar is coarser than the shorter horizons. "
                    "It counts for 15 minutes only when it opens on the alarm and closes at the end of that window."
                ),
                "evidence": {"triggerRows": trigger_summary["rows"], "pricedRows": priced_summary["rows"]},
            }
        )
    reconstructed = trigger_reasons.get("uses_reconstructed_price", 0)
    if reconstructed:
        found.append(
            {
                "id": "trigger-log-has-no-entry-price",
                "statement": (
                    "The trigger log does not store the price or the indicator snapshot at the ring. "
                    "Session numbers for those rows use the close of the last bar that had already finished."
                ),
                "evidence": {"reconstructedPrices": reconstructed},
            }
        )
    if rules_without_table:
        found.append(
            {
                "id": "rule-without-entry-table",
                "statement": "An active rule has no priced entry table, so only the trigger log can describe it.",
                "evidence": {"ruleKeys": rules_without_table},
            }
        )
    baseline_sample = priced_summary["sessionMeasurable"] or trigger_summary["sessionMeasurable"]
    if 0 < baseline_sample < min_sample:
        found.append(
            {
                "id": "sample-below-minimum",
                "statement": "The measurable session sample is below the configured minimum. Rates are descriptive only.",
                "evidence": {"measurable": baseline_sample},
            }
        )
    return found


def evaluate_history(
    *,
    alarm: dict[str, Any],
    history: dict[str, Any],
    load_bars: Callable[[str], list[dict[str, Any]]],
    criteria: SuccessCriteria,
    bar_minutes: int = 15,
) -> dict[str, Any]:
    """Score priced entries and trigger-log enters. Does not merge the two cohorts."""
    cache: dict[str, tuple[list[dict[str, Any]], int]] = {}

    def bars_for(symbol: str) -> tuple[list[dict[str, Any]], int]:
        key = symbol.upper()
        if key not in cache:
            loaded = load_bars(key)
            if isinstance(loaded, tuple):
                cache[key] = loaded
            else:
                cache[key] = (loaded, bar_minutes)
        return cache[key]

    def score(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], Counter[str]]:
        scored: list[dict[str, Any]] = []
        reasons: Counter[str] = Counter()
        for record in records:
            symbol = str(record.get("symbol") or "").upper()
            series, minutes = bars_for(symbol) if symbol else ([], bar_minutes)
            row = evaluate_record(record, series, criteria, bar_minutes=minutes)
            row["cohort"] = record.get("cohort")
            scored.append(row)
            session = row.get("session") or {}
            if not session.get("measurable"):
                reasons[str(session.get("reason") or "unmeasurable")] += 1
            elif row.get("entryPriceSource") == "last_closed_bar_before_trigger":
                reasons["uses_reconstructed_price"] += 1
        return scored, reasons

    priced_rows, priced_reasons = score(list(history.get("pricedEntries") or []))
    trigger_rows, trigger_reasons = score(list(history.get("triggers") or []))
    priced_summary = _cohort_summary(priced_rows, criteria.min_sample)
    trigger_summary = _cohort_summary(trigger_rows, criteria.min_sample)
    if priced_summary["sessionMeasurable"]:
        baseline = {"cohort": "priced_entry", **priced_summary}
    elif trigger_summary["sessionMeasurable"]:
        baseline = {
            "cohort": "trigger_log",
            "entryPriceSource": "last_closed_bar_before_trigger",
            "note": "Reference price is the last bar that had already closed, not a price captured when the alarm rang.",
            **trigger_summary,
        }
    else:
        baseline = {"cohort": None, "sessionMeasurable": 0, "sufficientSample": False, "window": None}
    weaknesses = _weaknesses(
        alarm=alarm,
        priced_summary=priced_summary,
        trigger_summary=trigger_summary,
        priced_reasons=priced_reasons,
        trigger_reasons=trigger_reasons,
        rules_without_table=list(history.get("rulesWithoutEntryTable") or []),
        min_sample=criteria.min_sample,
    )
    return {
        "researchOnly": True,
        "productionModified": False,
        "alarm": {
            "version": alarm.get("version"),
            "ruleKeys": alarm.get("ruleKeys"),
            "updatedAt": alarm.get("updatedAt"),
            "hourRegimeBlock": alarm.get("hourRegimeBlock"),
            "source": alarm.get("source"),
        },
        "criteria": criteria.to_dict(),
        "pricedEntries": priced_summary,
        "triggerLog": trigger_summary,
        "baseline": baseline,
        "weaknesses": weaknesses,
        "enteredClickRequired": False,
        "missingData": [
            "Persisted 1-minute bars for 1/3/5/10/15 minute excursions.",
            "Entry price and indicator snapshot on market_alarm_triggers.",
            "Candle history covering priced alarms that predate the current 15-minute window.",
            "Historical option quotes. Underlying excursion is not options profit.",
        ],
        "rows": priced_rows + trigger_rows,
    }
