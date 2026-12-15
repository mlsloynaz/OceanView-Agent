"""Read the active alarm and its stored history. Never updates the catalog."""

from __future__ import annotations

from typing import Any

from src.config.settings import Settings, load_settings
from src.models.records import as_str_list
from src.tools.dynamo import get_item, query_index, scan_job_types

ACTIVE_JOB = "active_movements"
TRIGGER_JOB = "market_alarm_triggers"
WEEK_PREFIX = "market_alarm_week_"
ENTRY_TABLES = {
    "trend_change_5m": "entries_5m_table",
    "trend_change_15m": "entries_15m_table",
}


def parse_active_alarm(item: dict[str, Any]) -> dict[str, Any]:
    """Build the version from the config row. An empty row is not a guess."""
    if not item:
        return {
            "found": False,
            "source": f"OceanView-JobsStatus/{ACTIVE_JOB}",
            "reason": "active_movements row is missing",
        }
    rule_keys = as_str_list(item.get("ruleKeys"))
    updated = str(item.get("updatedAt") or "").strip() or None
    version = None
    if rule_keys:
        stamp = updated or "unversioned"
        version = f"{'+'.join(rule_keys)}@{stamp}"
    return {
        "found": bool(rule_keys),
        "source": f"OceanView-JobsStatus/{ACTIVE_JOB}",
        "jobType": ACTIVE_JOB,
        "ruleKeys": rule_keys,
        "version": version,
        "updatedAt": updated,
        "hourRegimeBlock": bool(item.get("hourRegimeBlock")),
        "message": item.get("message"),
        "implementation": "OceanView-API src/domain/movement_rules",
    }


def get_active_alarm(settings: Settings | None = None) -> dict[str, Any]:
    current = settings or load_settings()
    item = get_item(current.jobs_table, {"jobType": ACTIVE_JOB}, current)
    alarm = parse_active_alarm(item)
    alarm["researchOnly"] = True
    return alarm


def _entry_record(row: dict[str, Any], rule_key: str) -> dict[str, Any]:
    record = dict(row)
    record["id"] = row.get("entryId")
    record["ruleKeys"] = [rule_key]
    record["cohort"] = "priced_entry"
    return record


def _trigger_record(row: dict[str, Any]) -> dict[str, Any] | None:
    kind = str(row.get("kind") or "").strip().lower()
    if kind != "enter":
        return None
    record = dict(row)
    record["cohort"] = "trigger_log"
    record.setdefault("ruleKeys", as_str_list(row.get("ruleKeys")))
    return record


def get_alarm_history(
    alarm: dict[str, Any] | None = None,
    *,
    symbol: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Priced rows for the active rules, plus enter triggers for those rules."""
    current = settings or load_settings()
    active = alarm if alarm is not None else get_active_alarm(current)
    rule_keys = list(active.get("ruleKeys") or [])
    wanted = {key for key in rule_keys}
    symbol_filter = str(symbol or "").strip().upper()
    priced: list[dict[str, Any]] = []
    missing_tables: list[str] = []
    for key in rule_keys:
        attr = ENTRY_TABLES.get(key)
        if attr is None:
            missing_tables.append(key)
            continue
        table_name = getattr(current, attr)
        rows = query_index(table_name, "OutcomeStatusIndex", "outcomeStatus", "pending", current)
        rows.extend(
            query_index(table_name, "OutcomeStatusIndex", "outcomeStatus", "scored", current)
        )
        for row in rows:
            if symbol_filter and str(row.get("symbol") or "").upper() != symbol_filter:
                continue
            priced.append(_entry_record(row, key))

    triggers: list[dict[str, Any]] = []
    seen: set[str] = set()
    updated_at = None
    for job_type in _trigger_job_types(current):
        item = get_item(current.jobs_table, {"jobType": job_type}, current)
        if job_type == TRIGGER_JOB:
            updated_at = item.get("updatedAt")
        for raw in item.get("entries") or []:
            if not isinstance(raw, dict):
                continue
            keys = set(as_str_list(raw.get("ruleKeys")))
            if wanted and not (keys & wanted):
                continue
            if symbol_filter and str(raw.get("symbol") or "").upper() != symbol_filter:
                continue
            record = _trigger_record(raw)
            if record is None:
                continue
            identity = str(record.get("id") or "") or (
                f"{record.get('symbol')}|{record.get('triggeredAt')}|{record.get('side')}"
            )
            if identity in seen:
                continue
            seen.add(identity)
            triggers.append(record)
    return {
        "alarmVersion": active.get("version"),
        "ruleKeys": rule_keys,
        "symbol": symbol_filter or None,
        "pricedEntries": priced,
        "triggers": triggers,
        "rulesWithoutEntryTable": missing_tables,
        "triggerLogUpdatedAt": updated_at,
        "enteredClickRequired": False,
        "researchOnly": True,
    }


def _trigger_job_types(settings: Settings) -> list[str]:
    """Rolling log plus every weekly archive. The Entered click does not choose the set."""
    found = scan_job_types(settings.jobs_table, settings)
    weeks = sorted(name for name in found if name.startswith(WEEK_PREFIX))
    weeks.append(TRIGGER_JOB)
    return weeks
