"""Environment-backed settings. Defaults keep Phase 1 runnable without a model call."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return float(raw)


@dataclass(frozen=True)
class Settings:
    aws_region: str
    jobs_table: str
    entries_5m_table: str
    entries_15m_table: str
    candles_table: str
    memory_table: str
    reports_bucket: str
    bedrock_model_id: str
    max_llm_tokens: int
    max_experiments: int
    research_only: bool
    success_min_mfe_pct: float
    require_mfe_gt_mae: bool
    min_sample: int


def load_settings() -> Settings:
    research = os.environ.get("RESEARCH_ONLY", "true").strip().lower()
    require = os.environ.get("SUCCESS_REQUIRE_MFE_GT_MAE", "true").strip().lower()
    return Settings(
        aws_region=os.environ.get("AWS_REGION", "us-east-1").strip() or "us-east-1",
        jobs_table=os.environ.get("TABLE_JOBS_STATUS", "OceanView-JobsStatus").strip(),
        entries_5m_table=os.environ.get(
            "TABLE_TREND_CHANGE_5M_ENTRIES", "OceanView-TrendChange5mEntries"
        ).strip(),
        entries_15m_table=os.environ.get(
            "TABLE_TREND_CHANGE_15M_ENTRIES", "OceanView-TrendChange15mEntries"
        ).strip(),
        candles_table=os.environ.get("TABLE_CANDLES", "OceanView-Candles").strip(),
        memory_table=os.environ.get("TABLE_AGENT_MEMORY", "OceanView-AgentMemory").strip(),
        reports_bucket=os.environ.get("REPORTS_BUCKET", "").strip(),
        bedrock_model_id=os.environ.get(
            "BEDROCK_MODEL_ID", "us.amazon.nova-lite-v1:0"
        ).strip(),
        max_llm_tokens=_int("BEDROCK_MAX_TOKENS", 2048),
        max_experiments=_int("MAX_EXPERIMENTS", 0),
        research_only=research not in {"0", "false", "no", "off"},
        success_min_mfe_pct=_float("SUCCESS_MIN_MFE_PCT", 0.10),
        require_mfe_gt_mae=require not in {"0", "false", "no", "off"},
        min_sample=_int("MIN_SAMPLE", 30),
    )
