"""Read stored candles. Does not refresh Schwab or write bars."""

from __future__ import annotations

from typing import Any

from src.config.settings import Settings, load_settings
from src.tools.bars import bar_open
from src.tools.dynamo import get_item


def load_min15(symbol: str, settings: Settings | None = None) -> list[dict[str, Any]]:
    current = settings or load_settings()
    item = get_item(current.candles_table, {"symbol": symbol.strip().upper()}, current)
    bars = item.get("min15")
    if not isinstance(bars, list):
        return []
    return [bar for bar in bars if isinstance(bar, dict)]


def market_context(symbol: str, settings: Settings | None = None) -> dict[str, Any]:
    """Coverage of the stored 15-minute series. The series itself stays out of the model."""
    bars = load_min15(symbol, settings)
    opens = [opened for opened in (bar_open(bar) for bar in bars) if opened is not None]
    opens.sort()
    return {
        "symbol": symbol.strip().upper(),
        "storedTimeframes": ["min15", "hourly", "daily"],
        "minuteBarsStored": False,
        "min15Count": len(bars),
        "min15First": None if not opens else opens[0].isoformat(),
        "min15Last": None if not opens else opens[-1].isoformat(),
        "note": (
            "OceanView-Candles does not keep 1-minute bars. "
            "1, 3, 5, 10, and 15 minute horizons need a finer series than these bars."
        ),
        "researchOnly": True,
    }
