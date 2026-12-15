"""Read indicator fields the alarm already stored. Does not recompute them."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.records import as_float

# Fields the learning spec asked for, and the alarm column that already holds them.
_CAPTURED = (
    ("ema10Angle", "angle5m"),
    ("bollingerWidthPct", "bbWidthPct"),
    ("hourEma10AngleDeg", "hourEma10AngleDeg"),
    ("higherTimeframeTrend", "higherTfConfirm"),
    ("estimatedOptionGainPct", "possibleOptionGainPct"),
    ("ridingDisipador", "ridingDisipador"),
    ("entryPath", "via"),
)

_NOT_STORED = (
    "ema21Angle",
    "emaSeparation",
    "emaAcceleration",
    "bollingerExpansion",
    "vwapPosition",
    "atr",
    "relativeVolume",
    "candleStructure",
    "rejection",
    "distanceToSupportResistance",
    "marketRegime",
)


def features_from_record(record: dict[str, Any], entry_at: datetime | None) -> dict[str, Any]:
    present: dict[str, Any] = {}
    missing = list(_NOT_STORED)
    for name, source in _CAPTURED:
        if source not in record or record.get(source) is None:
            missing.append(name)
            continue
        raw = record.get(source)
        number = as_float(raw)
        present[name] = number if number is not None and not isinstance(raw, bool) else raw
    if entry_at is None:
        missing.append("timeOfDay")
    else:
        present["timeOfDay"] = entry_at.strftime("%H:%M")
        present["weekday"] = entry_at.strftime("%A")
    return {"present": present, "missing": missing}
