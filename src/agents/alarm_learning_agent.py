"""Strands agent over the Phase 1 tools. Built only for the agent action."""

from __future__ import annotations

from typing import Any

from strands import Agent, tool
from strands.models import BedrockModel

from src.config.criteria import criteria_from_settings
from src.config.settings import load_settings
from src.learning.evaluate_history import evaluate_history
from src.prompts.system import SYSTEM_PROMPT
from src.tools.alarm_reader import get_active_alarm, get_alarm_history
from src.tools.backtesting import run_backtest
from src.tools.market_data import load_min15, market_context
from src.tools.memory import get_learning_memory, save_experiment, save_recommendation
from src.tools.study_catalog import get_existing_studies, run_study
from src.tools.alarm_evaluator import evaluate_record


@tool(name="get_active_alarm")
def get_active_alarm_tool() -> dict[str, Any]:
    """Retrieve the active alarm rules and version from OceanView configuration."""
    return get_active_alarm()


@tool(name="get_alarm_history")
def get_alarm_history_tool(symbol: str = "") -> dict[str, Any]:
    """Retrieve historical alarm events for the active rules.

    Args:
        symbol: Optional ticker. Empty returns every stored event for the active rules.
    """
    history = get_alarm_history(symbol=symbol or None)
    return {
        "alarmVersion": history.get("alarmVersion"),
        "ruleKeys": history.get("ruleKeys"),
        "pricedEntryCount": len(history.get("pricedEntries") or []),
        "triggerCount": len(history.get("triggers") or []),
        "rulesWithoutEntryTable": history.get("rulesWithoutEntryTable"),
        "pricedEntryIds": [row.get("id") for row in history.get("pricedEntries") or []],
        "triggerIds": [row.get("id") for row in history.get("triggers") or []],
    }


@tool(name="get_market_context")
def get_market_context(symbol: str) -> dict[str, Any]:
    """Retrieve stored market-data coverage and say whether minute bars exist.

    Args:
        symbol: Ticker symbol.
    """
    return market_context(symbol)


@tool(name="evaluate_alarm")
def evaluate_alarm(entry_id: str = "") -> dict[str, Any]:
    """Measure alarm outcomes. Omit entry_id to score the active alarm history.

    Args:
        entry_id: One priced entry id or trigger id. Empty scores the whole history.
    """
    settings = load_settings()
    criteria = criteria_from_settings(settings)
    alarm = get_active_alarm(settings)
    history = get_alarm_history(alarm, settings=settings)
    if not entry_id.strip():
        report = evaluate_history(
            alarm=alarm,
            history=history,
            load_bars=lambda symbol: load_min15(symbol, settings),
            criteria=criteria,
        )
        report.pop("rows", None)
        return report
    wanted = entry_id.strip()
    records = list(history.get("pricedEntries") or []) + list(history.get("triggers") or [])
    match = next((row for row in records if str(row.get("id") or "") == wanted), None)
    if match is None:
        return {"found": False, "entryId": wanted, "productionModified": False}
    symbol = str(match.get("symbol") or "")
    bars = load_min15(symbol, settings) if symbol else []
    return evaluate_record(match, bars, criteria)


@tool(name="get_existing_studies")
def get_existing_studies_tool() -> dict[str, Any]:
    """Discover research studies that already exist in OceanView-API."""
    return get_existing_studies()


@tool(name="run_study")
def run_study_tool(study_id: str) -> dict[str, Any]:
    """Execute an existing study. Phase 1 refuses execution.

    Args:
        study_id: Study id from get_existing_studies.
    """
    return run_study(study_id)


@tool(name="run_backtest")
def run_backtest_tool(description: str) -> dict[str, Any]:
    """Test a proposed alarm modification. Phase 1 refuses execution.

    Args:
        description: The modification to test.
    """
    return run_backtest(description)


@tool(name="get_learning_memory")
def get_learning_memory_tool() -> dict[str, Any]:
    """Retrieve previous discoveries. Phase 1 has none stored."""
    return get_learning_memory()


@tool(name="save_experiment")
def save_experiment_tool(note: str) -> dict[str, Any]:
    """Store experiment results. Phase 1 does not write them.

    Args:
        note: Experiment note. It is not saved.
    """
    return save_experiment(note=note)


@tool(name="save_recommendation")
def save_recommendation_tool(note: str) -> dict[str, Any]:
    """Store a recommendation. Phase 1 does not write it and does not change production.

    Args:
        note: Recommendation text. It is not saved and not applied.
    """
    return save_recommendation(note=note)


def build_agent() -> Agent:
    settings = load_settings()
    model = BedrockModel(
        model_id=settings.bedrock_model_id,
        max_tokens=settings.max_llm_tokens,
        temperature=0.2,
        streaming=False,
    )
    return Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=[
            get_active_alarm_tool,
            get_alarm_history_tool,
            get_market_context,
            evaluate_alarm,
            get_existing_studies_tool,
            run_study_tool,
            run_backtest_tool,
            get_learning_memory_tool,
            save_experiment_tool,
            save_recommendation_tool,
        ],
    )


def run_agent(prompt: str) -> dict[str, Any]:
    settings = load_settings()
    if not settings.research_only:
        return {
            "error": "RESEARCH_ONLY must stay true. This agent does not run in any other mode.",
            "productionModified": False,
        }
    result = build_agent()(prompt)
    return {
        "researchOnly": True,
        "productionModified": False,
        "modelId": settings.bedrock_model_id,
        "answer": str(result),
    }
