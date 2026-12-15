"""Phase 3. Phase 1 does not generate a rule change."""

from __future__ import annotations

from typing import Any

PHASE = 3


def generate_hypothesis(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return {
        "status": "not_available",
        "phase": PHASE,
        "productionModified": False,
        "reason": (
            "Hypothesis generation starts in Phase 3, after evaluations are stored. "
            "Phase 1 does not propose an alarm change."
        ),
    }
