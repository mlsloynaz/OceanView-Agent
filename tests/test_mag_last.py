"""Mag Last angle scale and a rising session."""

from __future__ import annotations

from datetime import datetime, timedelta

from src.learning.benefit import compare_ticker, suggestions
from src.learning.series import percent_angle
from src.learning.mag_last import replay_mag_last


def test_percent_angle_is_45_degrees_at_the_pine_step() -> None:
    assert round(percent_angle(100.10, 100.0, 0.10) or 0.0, 6) == 45.0


def test_a_steep_rise_prints_a_call_and_a_flat_day_does_not() -> None:
    assert replay_mag_last(_session(flat=True)) == []
    signals = replay_mag_last(_session(flat=False))
    assert any(row["direction"] == "CALL" for row in signals)


def test_comparison_counts_an_earlier_mag_signal() -> None:
    mag = []
    alarms = []
    for index in range(5):
        minute = 10 + index
        mag.append({"at": f"2026-12-11T10:{minute:02d}:00-05:00", "direction": "CALL"})
        alarms.append({"entryAt": f"2026-12-11T10:{minute + 6:02d}:00-05:00", "direction": "CALL"})
    row = compare_ticker("AAPL", mag, alarms)
    assert row["magEarlier"] == 5
    text = suggestions([row], [], alarms)
    assert text[0]["applied"] is False
    assert text[0]["target"] == "active_alarm"


def _session(flat: bool) -> list[dict[str, float | str]]:
    start = datetime(2026, 12, 11, 9, 30)
    bars = []
    price = 180.0
    for offset in range(240):
        moment = start + timedelta(minutes=offset)
        if flat:
            nxt = price
        elif offset < 40:
            nxt = price + 0.01
        else:
            nxt = price * 1.004
        bars.append(
            {
                "datetime": moment.strftime("%Y-%m-%d %H:%M:%S"),
                "open": round(price, 4),
                "high": round(max(price, nxt), 4),
                "low": round(min(price, nxt), 4),
                "close": round(nxt, 4),
            }
        )
        price = nxt
    return bars
