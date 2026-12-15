"""Read Alpaca 1-minute bars for alarm measurement. Nothing is written back."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from typing import Any

import boto3

from src.config.settings import Settings, load_settings
from src.tools.bars import ET, parse_et

logger = logging.getLogger(__name__)

ALPACA_DATA_BASE = "https://data.alpaca.markets/v2"
SECRET_NAME = "oceanview/alpaca"


class AlpacaReadError(RuntimeError):
    pass


_credentials_cache: tuple[str, str] | None = None


def _credentials(settings: Settings) -> tuple[str, str]:
    global _credentials_cache
    if _credentials_cache is not None:
        return _credentials_cache
    client = boto3.client("secretsmanager", region_name=settings.aws_region)
    raw = client.get_secret_value(SecretId=SECRET_NAME)["SecretString"]
    data = json.loads(raw)
    key_id = data.get("keyId") or data.get("apiKey") or data.get("APCA-API-KEY-ID") or data.get("key")
    secret = (
        data.get("secretKey")
        or data.get("apiSecret")
        or data.get("APCA-API-SECRET-KEY")
        or data.get("secret")
    )
    if not key_id or not secret:
        raise AlpacaReadError("oceanview/alpaca is missing keyId or secretKey")
    _credentials_cache = (str(key_id).strip(), str(secret).strip())
    return _credentials_cache


def _get(key_id: str, secret_key: str, path: str, params: dict[str, str]) -> dict[str, Any]:
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(
        f"{ALPACA_DATA_BASE}{path}?{query}",
        headers={
            "APCA-API-KEY-ID": key_id,
            "APCA-API-SECRET-KEY": secret_key,
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise AlpacaReadError(f"Alpaca HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise AlpacaReadError(f"Alpaca request failed: {exc}") from exc
    if not isinstance(payload, dict):
        raise AlpacaReadError("Unexpected Alpaca response")
    return payload


def fetch_minute_bars(
    symbol: str,
    start: datetime,
    end: datetime,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """1-minute bars from the session window. In memory only."""
    current = settings or load_settings()
    key_id, secret_key = _credentials(current)
    upper = symbol.strip().upper()
    path = f"/stocks/{urllib.parse.quote(upper)}/bars"
    bars: list[dict[str, Any]] = []
    page: str | None = None
    while True:
        params = {
            "timeframe": "1Min",
            "start": start.astimezone(ET).isoformat(),
            "end": end.astimezone(ET).isoformat(),
            "limit": "10000",
            "adjustment": "raw",
            "feed": "iex",
            "sort": "asc",
        }
        if page:
            params["page_token"] = page
        payload = _get(key_id, secret_key, path, params)
        for row in payload.get("bars") or []:
            if not isinstance(row, dict):
                continue
            opened = parse_et(str(row.get("t") or ""))
            if opened is None:
                continue
            try:
                bars.append(
                    {
                        "datetime": opened.astimezone(ET).strftime("%Y-%m-%d %H:%M:%S"),
                        "open": float(row["o"]),
                        "high": float(row["h"]),
                        "low": float(row["l"]),
                        "close": float(row["c"]),
                        "volume": float(row.get("v") or 0),
                    }
                )
            except (KeyError, TypeError, ValueError):
                continue
        page = payload.get("next_page_token")
        if not page:
            break
    logger.info("Alpaca 1m %s bars=%s", upper, len(bars))
    return bars


def minute_window(moments: list[datetime]) -> tuple[datetime, datetime] | None:
    if not moments:
        return None
    first = min(moments).astimezone(ET)
    last = max(moments).astimezone(ET)
    start = first.replace(hour=9, minute=30, second=0, microsecond=0)
    end = last.replace(hour=16, minute=0, second=0, microsecond=0) + timedelta(minutes=1)
    if end <= start:
        end = start + timedelta(hours=7)
    return start, end
