"""Phase 3. Phase 1 only lists features the alarm already captured."""

from __future__ import annotations

from typing import Any

PHASE = 3


def analyze_features(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return {
        "status": "not_available",
        "phase": PHASE,
        "reason": "Interaction studies start in Phase 3. Phase 1 does not refit thresholds.",
    }
