"""Phase 4. A recommendation is never applied from this process."""

from __future__ import annotations

from typing import Any

PHASE = 4


def draft_recommendation(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return {
        "status": "not_available",
        "phase": PHASE,
        "productionModified": False,
        "reason": (
            "Recommendations start after a stored experiment. "
            "Nothing in this agent writes OceanView alarm rules."
        ),
    }
