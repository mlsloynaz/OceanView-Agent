"""Phase 2 entry. Phase 1 does not write learning memory."""

from __future__ import annotations

from typing import Any


def get_learning_memory(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return {
        "status": "empty",
        "phase": 2,
        "items": [],
        "reason": (
            "OceanView-AgentMemory exists for Phase 2. "
            "This phase does not read or write experiments, so there is nothing learned to retrieve."
        ),
    }


def save_experiment(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return _refused("experiment")


def save_recommendation(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    return _refused("recommendation")


def _refused(kind: str) -> dict[str, Any]:
    return {
        "saved": False,
        "status": "not_available",
        "phase": 2,
        "kind": kind,
        "productionModified": False,
        "reason": (
            f"Saving a {kind} starts in Phase 2. "
            "A saved note would not retrain the model, and this agent never changes production alarm rules."
        ),
    }
