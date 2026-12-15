"""Judgement used by the evaluator. See ``SuccessCriteria``."""

from __future__ import annotations

from src.config.criteria import SuccessCriteria


def judge_outcome(mfe_pct: float, mae_pct: float, criteria: SuccessCriteria) -> str:
    return criteria.judge(mfe_pct, mae_pct)
