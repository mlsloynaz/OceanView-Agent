"""Explicit underlying-price success rule. Not an options result."""

from __future__ import annotations

from dataclasses import dataclass

from src.config.settings import Settings, load_settings

HORIZON_MINUTES: tuple[int, ...] = (1, 3, 5, 10, 15)


@dataclass(frozen=True)
class SuccessCriteria:
    """A window is successful when favorable excursion clears the floor.

    ``require_mfe_gt_mae`` also demands that the favorable excursion beat the
    adverse one. Both numbers are percent moves of the underlying.
    """

    min_mfe_pct: float = 0.10
    require_mfe_gt_mae: bool = True
    min_sample: int = 30
    horizons: tuple[int, ...] = HORIZON_MINUTES

    def judge(self, mfe_pct: float, mae_pct: float) -> str:
        if mfe_pct < self.min_mfe_pct:
            return "unsuccessful"
        if self.require_mfe_gt_mae and not (mfe_pct > mae_pct):
            return "unsuccessful"
        return "successful"

    def to_dict(self) -> dict[str, object]:
        return {
            "minMfePct": self.min_mfe_pct,
            "requireMfeGreaterThanMae": self.require_mfe_gt_mae,
            "minSample": self.min_sample,
            "horizonsMinutes": list(self.horizons),
            "measures": "underlying_price",
            "notOptionsPnl": True,
        }


def criteria_from_settings(settings: Settings | None = None) -> SuccessCriteria:
    current = settings or load_settings()
    return SuccessCriteria(
        min_mfe_pct=current.success_min_mfe_pct,
        require_mfe_gt_mae=current.require_mfe_gt_mae,
        min_sample=current.min_sample,
    )
