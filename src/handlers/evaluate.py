"""Phase 1 handler. Default action evaluates history and does not call the model."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from src.config.criteria import criteria_from_settings
from src.config.settings import load_settings
from src.learning.evaluate_history import evaluate_history
from src.tools.alarm_reader import get_active_alarm, get_alarm_history
from src.tools.alpaca_bars import AlpacaReadError, fetch_minute_bars
from src.tools.bars import ET, parse_et
from src.tools.market_data import load_min15

logger = logging.getLogger(__name__)


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Not JSON serializable: {type(value).__name__}")


def _response(payload: dict[str, Any]) -> dict[str, Any]:
    body = json.loads(json.dumps(payload, default=_json_default))
    return {"statusCode": 200, "body": body}


def _load_bars_for_alarms(history: dict[str, Any], settings: Any) -> Any:
    """1-minute bars for every alarm on that symbol. Stored 15-minute bars are the fallback."""
    moments: dict[str, list[Any]] = {}
    for bucket in ("pricedEntries", "triggers"):
        for record in history.get(bucket) or []:
            symbol = str(record.get("symbol") or "").upper()
            moment = parse_et(str(record.get("entryAt") or record.get("triggeredAt") or ""))
            if symbol and moment is not None:
                moments.setdefault(symbol, []).append(moment)

    def load(symbol: str) -> tuple[list[dict[str, Any]], int]:
        stamps = moments.get(symbol.upper()) or []
        days = sorted({stamp.astimezone(ET).date() for stamp in stamps})
        bars: list[dict[str, Any]] = []
        for day in days:
            start = datetime(day.year, day.month, day.day, 9, 30, tzinfo=ET)
            end = datetime(day.year, day.month, day.day, 16, 1, tzinfo=ET)
            try:
                bars.extend(fetch_minute_bars(symbol, start, end, settings))
            except AlpacaReadError:
                logger.exception("1-minute bars unavailable for %s %s", symbol, day)
        if bars:
            return bars, 1
        return load_min15(symbol, settings), 15

    return load


def run_evaluation(symbol: str | None = None) -> dict[str, Any]:
    settings = load_settings()
    alarm = get_active_alarm(settings)
    history = get_alarm_history(alarm, symbol=symbol, settings=settings)
    report = evaluate_history(
        alarm=alarm,
        history=history,
        load_bars=_load_bars_for_alarms(history, settings),
        criteria=criteria_from_settings(settings),
    )
    report["enteredClickRequired"] = False
    _store_report(report, settings.reports_bucket, settings.aws_region)
    return report


def _store_report(report: dict[str, Any], bucket: str, region: str) -> None:
    if not bucket:
        return
    import boto3

    stamp = str((report.get("alarm") or {}).get("version") or "alarm").replace(":", "-").replace("+", "-")
    key = f"evaluations/{stamp}.json"
    boto3.client("s3", region_name=region).put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(report, default=_json_default).encode("utf-8"),
        ContentType="application/json",
    )
    report["reportS3"] = {"bucket": bucket, "key": key}
    logger.info("Wrote evaluation report to s3://%s/%s", bucket, key)


def handler(event: dict[str, Any] | None, _context: Any = None) -> dict[str, Any]:
    payload = event or {}
    action = str(payload.get("action") or "evaluate").strip().lower()
    if action == "evaluate":
        symbol = str(payload.get("symbol") or "").strip() or None
        return _response(run_evaluation(symbol))
    if action == "nightly":
        from src.learning.nightly import run_nightly

        trade_date = str(payload.get("tradeDate") or "").strip() or None
        return _response(run_nightly(trade_date=trade_date))
    if action == "active_alarm":
        return _response(get_active_alarm())
    if action == "agent":
        from src.agents.alarm_learning_agent import run_agent

        prompt = str(payload.get("prompt") or "Evaluate the active alarm and name one measured weakness.")
        return _response(run_agent(prompt))
    return {
        "statusCode": 400,
        "body": {
            "error": "action must be evaluate, nightly, active_alarm, or agent",
            "productionModified": False,
        },
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = handler({"action": "evaluate"})
    print(json.dumps(result["body"], indent=2, default=_json_default))
