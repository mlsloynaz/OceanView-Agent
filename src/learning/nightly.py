"""Weekday 7:00 PM report. Mag Last per ticker, the active alarm, and the SPX indicator."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import boto3

from src.config.criteria import criteria_from_settings
from src.config.settings import Settings, load_settings
from src.learning.benefit import compare_ticker, suggestions
from src.learning.mag_last import replay_mag_last
from src.learning.spx_1m import replay_spx
from src.tools.alarm_evaluator import evaluate_record, normalize_direction
from src.tools.alarm_reader import get_active_alarm, get_alarm_history
from src.tools.alpaca_bars import AlpacaReadError, fetch_minute_bars
from src.tools.bars import ET, parse_et

logger = logging.getLogger(__name__)


def run_nightly(settings: Settings | None = None, trade_date: str | None = None) -> dict[str, Any]:
    current = settings or load_settings()
    day = trade_date or _session_date()
    alarm = get_active_alarm(current)
    history = get_alarm_history(alarm, settings=current)
    alarms = [_as_alarm(row) for row in _on_date(history, day)]
    alarms = [row for row in alarms if row.get("direction")]
    symbols = _symbols(current, alarms)
    bars_by_symbol: dict[str, list[dict[str, Any]]] = {}
    tickers: list[dict[str, Any]] = []
    for symbol in symbols:
        bars = _bars(symbol, day, current)
        bars_by_symbol[symbol] = bars
        signals = [row for row in replay_mag_last(bars) if str(row.get("at") or "").startswith(day)]
        ticker_alarms = [row for row in alarms if row["symbol"] == symbol]
        tickers.append(
            {
                "symbol": symbol,
                "magSignals": len(signals),
                "paths": _paths(signals),
                "horizon15": _score(signals, bars, current),
                "alarms": len(ticker_alarms),
                "comparison": compare_ticker(symbol, signals, ticker_alarms),
            }
        )
    spy_bars = bars_by_symbol.get("SPY") or _bars("SPY", day, current)
    spx_signals = [row for row in replay_spx(spy_bars) if str(row.get("at") or "").startswith(day)]
    report = {
        "tradeDate": day,
        "generatedAt": datetime.now(ET).replace(microsecond=0).isoformat(),
        "alarmVersion": alarm.get("version"),
        "ruleKeys": alarm.get("ruleKeys") or [],
        "researchOnly": True,
        "productionModified": False,
        "enteredClickRequired": False,
        "schedule": "19:00 America/New_York, weekdays",
        "tickers": tickers,
        "spx": {
            "symbol": "SPY",
            "note": "1m-spx rules on SPY. The angle is scaled by price/6000 because Alpaca has no $SPX.",
            "signals": len(spx_signals),
            "paths": _paths(spx_signals),
        },
        "suggestions": suggestions(
            [row["comparison"] for row in tickers],
            spx_signals,
            alarms,
        ),
    }
    _save(report, current)
    return report


def _session_date(now: datetime | None = None) -> str:
    moment = now.astimezone(ET) if now else datetime.now(ET)
    if moment.hour < 16:
        moment = moment - timedelta(days=1)
    while moment.weekday() >= 5:
        moment = moment - timedelta(days=1)
    return moment.date().isoformat()


def _on_date(history: dict[str, Any], day: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for bucket in ("pricedEntries", "triggers"):
        for record in history.get(bucket) or []:
            moment = parse_et(str(record.get("entryAt") or record.get("triggeredAt") or ""))
            if moment is not None and moment.astimezone(ET).date().isoformat() == day:
                rows.append(record)
    return rows


def _as_alarm(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": str(record.get("symbol") or "").upper(),
        "direction": normalize_direction(record.get("direction") or record.get("side")),
        "entryAt": record.get("entryAt") or record.get("triggeredAt"),
        "entryPrice": record.get("entryPrice"),
    }


def _symbols(settings: Settings, alarms: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []
    try:
        table = boto3.resource("dynamodb", region_name=settings.aws_region).Table("OceanView-Tickers")
        scan: dict[str, Any] = {"ProjectionExpression": "symbol, active"}
        while True:
            response = table.scan(**scan)
            for item in response.get("Items") or []:
                if item.get("active") is False:
                    continue
                symbol = str(item.get("symbol") or "").upper()
                if symbol and symbol not in found:
                    found.append(symbol)
            last = response.get("LastEvaluatedKey")
            if not last:
                break
            scan["ExclusiveStartKey"] = last
    except Exception:
        logger.exception("Ticker catalog was not readable")
    for alarm in alarms:
        if alarm["symbol"] and alarm["symbol"] not in found:
            found.append(alarm["symbol"])
    if "SPY" not in found:
        found.append("SPY")
    return found


def _bars(symbol: str, day: str, settings: Settings) -> list[dict[str, Any]]:
    start_day = datetime.fromisoformat(day).date() - timedelta(days=12)
    start = datetime(start_day.year, start_day.month, start_day.day, 9, 30, tzinfo=ET)
    end = datetime.fromisoformat(day).replace(hour=16, minute=1, tzinfo=ET)
    try:
        return fetch_minute_bars(symbol, start, end, settings)
    except AlpacaReadError:
        logger.exception("No 1-minute bars for %s", symbol)
        return []


def _paths(signals: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for signal in signals:
        path = str(signal.get("path") or "other")
        counts[path] = counts.get(path, 0) + 1
    return counts


def _score(signals: list[dict[str, Any]], bars: list[dict[str, Any]], settings: Settings) -> dict[str, Any]:
    criteria = criteria_from_settings(settings)
    measurable = 0
    successful = 0
    for signal in signals:
        row = evaluate_record(
            {
                "direction": signal.get("direction"),
                "entryAt": signal.get("at"),
                "entryPrice": signal.get("price"),
            },
            bars,
            criteria,
            bar_minutes=1,
        )
        horizon = (row.get("horizons") or {}).get("15") or {}
        if not horizon.get("measurable"):
            continue
        measurable += 1
        if horizon.get("outcome") == "successful":
            successful += 1
    return {
        "measurable": measurable,
        "successful": successful,
        "unsuccessful": measurable - successful,
    }


def _save(report: dict[str, Any], settings: Settings) -> None:
    table_name = settings.memory_table
    if not table_name:
        report["stored"] = False
        return
    item = {
        "pk": "learning-report",
        "sk": "latest",
        **report,
    }
    dated = dict(item)
    dated["sk"] = str(report.get("tradeDate") or "latest")
    try:
        table = boto3.resource("dynamodb", region_name=settings.aws_region).Table(table_name)
        for row in (item, dated):
            table.put_item(Item=_decimals(row))
    except Exception:
        logger.exception("Learning report was not stored")
        report["stored"] = False
        return
    report["stored"] = True


def _decimals(value: Any) -> Any:
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: _decimals(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_decimals(item) for item in value]
    return value
