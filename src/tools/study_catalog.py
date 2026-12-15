"""Studies that already exist in OceanView-API. Phase 1 does not run them."""

from __future__ import annotations

from typing import Any

STUDIES: tuple[dict[str, Any], ...] = (
    {
        "id": "ema_movement",
        "title": "EMA 10 price-movement backtest",
        "entrypoint": "python -m src.application.research.ema_movement",
        "repository": "OceanView-API",
        "data": "Alpaca 1-minute bars, in memory, not written to OceanView-Candles",
        "changesLiveAlarm": False,
        "runnableHere": False,
    },
    {
        "id": "ema10_slope",
        "title": "EMA 10 slope study",
        "entrypoint": "src/application/research/ema10_slope",
        "repository": "OceanView-API",
        "data": "Research docs under docs/ema10-slope-study",
        "changesLiveAlarm": False,
        "runnableHere": False,
    },
    {
        "id": "angle_cross",
        "title": "1-minute angle before a 5-minute cross",
        "entrypoint": "src/application/research/angle_cross",
        "repository": "OceanView-API",
        "data": "Research docs under docs/research",
        "changesLiveAlarm": False,
        "runnableHere": False,
    },
    {
        "id": "lab_orb_breakout",
        "title": "Lab ORB breakout",
        "entrypoint": "src/domain/lab/lab_orb_breakout.py",
        "repository": "OceanView-API",
        "data": "Alpaca or stored lab bars",
        "changesLiveAlarm": False,
        "runnableHere": False,
    },
    {
        "id": "trend_change_5m_session_score",
        "title": "After-close 5m alarm session score",
        "entrypoint": "src/application/best_fit/trend_change_5m_service.py",
        "repository": "OceanView-API",
        "data": "Stored 15-minute bars after the entry",
        "changesLiveAlarm": False,
        "runnableHere": False,
        "note": "Writes outcome fields on OceanView-TrendChange5mEntries. This agent does not call it.",
    },
)


def get_existing_studies() -> dict[str, Any]:
    return {"studies": list(STUDIES), "researchOnly": True}


def run_study(study_id: str) -> dict[str, Any]:
    known = {item["id"] for item in STUDIES}
    return {
        "status": "not_available",
        "phase": 3,
        "studyId": study_id,
        "known": study_id in known,
        "productionModified": False,
        "reason": "Running an OceanView-API study is Phase 3. Phase 1 only lists the studies.",
    }


def run_backtest(description: str) -> dict[str, Any]:
    return {
        "status": "not_available",
        "phase": 3,
        "description": description,
        "productionModified": False,
        "reason": (
            "A proposed-rule backtest is Phase 3. "
            "Phase 1 compares nothing against a modified alarm, and it does not execute generated code."
        ),
    }
