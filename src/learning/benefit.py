"""Ask whether Mag Last and the 5-minute alarm would have helped each other.

A match is the same ticker and direction within 15 minutes. Lead is positive
when Mag Last printed first. Nothing here changes either rule.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.tools.bars import parse_et

MATCH_MINUTES = 15
MIN_SAMPLE = 5


def compare_ticker(
    symbol: str,
    mag_signals: list[dict[str, Any]],
    alarms: list[dict[str, Any]],
) -> dict[str, Any]:
    earlier = 0
    later = 0
    matched = 0
    leads: list[float] = []
    for signal in mag_signals:
        alarm = _nearest(signal, alarms)
        if alarm is None:
            continue
        matched += 1
        lead = _minutes(signal.get("at"), alarm.get("entryAt") or alarm.get("triggeredAt"))
        if lead is None:
            continue
        leads.append(lead)
        if lead > 0:
            earlier += 1
        elif lead < 0:
            later += 1
    return {
        "symbol": symbol,
        "magSignals": len(mag_signals),
        "alarms": len(alarms),
        "matched": matched,
        "magEarlier": earlier,
        "alarmEarlier": later,
        "medianLeadMinutes": _median(leads),
    }


def suggestions(
    tickers: list[dict[str, Any]],
    spx_signals: list[dict[str, Any]],
    alarm_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    earlier = sum(int(row.get("magEarlier") or 0) for row in tickers)
    later = sum(int(row.get("alarmEarlier") or 0) for row in tickers)
    matched = sum(int(row.get("matched") or 0) for row in tickers)
    if matched >= MIN_SAMPLE and earlier > later:
        found.append(
            {
                "target": "active_alarm",
                "statement": (
                    "Mag Last printed first on more matched signals than the 5-minute alarm. "
                    "The alarm's early path could be checked against the Mag Last lead: "
                    "closed 5-minute EMA 10 angle through 20° (15° under $400) while the 15-minute trend has not turned."
                ),
                "evidence": {"matched": matched, "magEarlier": earlier, "alarmEarlier": later},
                "applied": False,
            }
        )
    elif matched >= MIN_SAMPLE and later > earlier:
        found.append(
            {
                "target": "mag_last",
                "statement": (
                    "The 5-minute alarm printed first more often than Mag Last. "
                    "Mag Last's lead entry could wait for the alarm's 15-minute or hour agreement "
                    "instead of entering while the higher trend has not turned."
                ),
                "evidence": {"matched": matched, "magEarlier": earlier, "alarmEarlier": later},
                "applied": False,
            }
        )
    spx_help = _spx_overlap(spx_signals, alarm_rows)
    if spx_help["alarms"] >= MIN_SAMPLE and spx_help["sameDirectionBefore"] > spx_help["alarms"] / 2:
        found.append(
            {
                "target": "active_alarm",
                "statement": (
                    "The SPX 1-minute indicator was already in the same direction before most of these ticker alarms. "
                    "A ticker alarm that disagrees with that SPX mark is the one to study, not a new rule to turn on."
                ),
                "evidence": spx_help,
                "applied": False,
            }
        )
    if not found:
        found.append(
            {
                "target": "both",
                "statement": (
                    "This session does not have enough matched signals to say that one rule should adopt the other."
                ),
                "evidence": {"matched": matched, "spx": spx_help},
                "applied": False,
            }
        )
    return found


def _nearest(signal: dict[str, Any], alarms: list[dict[str, Any]]) -> dict[str, Any] | None:
    moment = parse_et(str(signal.get("at") or ""))
    if moment is None:
        return None
    best: tuple[float, dict[str, Any]] | None = None
    for alarm in alarms:
        if str(alarm.get("direction") or "") != str(signal.get("direction") or ""):
            continue
        other = parse_et(str(alarm.get("entryAt") or alarm.get("triggeredAt") or ""))
        if other is None:
            continue
        gap = abs((other - moment).total_seconds()) / 60.0
        if gap <= MATCH_MINUTES and (best is None or gap < best[0]):
            best = (gap, alarm)
    return None if best is None else best[1]


def _minutes(left: object, right: object) -> float | None:
    start = parse_et(str(left or ""))
    end = parse_et(str(right or ""))
    if start is None or end is None:
        return None
    return round((end - start).total_seconds() / 60.0, 2)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return round((ordered[mid - 1] + ordered[mid]) / 2.0, 2)


def _spx_overlap(spx_signals: list[dict[str, Any]], alarms: list[dict[str, Any]]) -> dict[str, int]:
    same = 0
    for alarm in alarms:
        moment = parse_et(str(alarm.get("entryAt") or alarm.get("triggeredAt") or ""))
        direction = str(alarm.get("direction") or "")
        if moment is None or direction not in {"CALL", "PUT"}:
            continue
        for signal in spx_signals:
            if signal.get("direction") != direction:
                continue
            other = parse_et(str(signal.get("at") or ""))
            if other is None:
                continue
            lead = (moment - other).total_seconds() / 60.0
            if 0 <= lead <= 10:
                same += 1
                break
    return {"alarms": len(alarms), "sameDirectionBefore": same}
