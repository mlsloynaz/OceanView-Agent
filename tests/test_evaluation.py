"""Path math and the Phase 1 history report. No AWS."""

from __future__ import annotations

from src.config.criteria import SuccessCriteria
from src.learning.evaluate_history import evaluate_history
from src.tools.alarm_evaluator import evaluate_record
from src.tools.alarm_reader import parse_active_alarm


def _criteria() -> SuccessCriteria:
    return SuccessCriteria(min_mfe_pct=0.10, require_mfe_gt_mae=True, min_sample=30)


def _minute(clock: str, high: float, low: float, close: float) -> dict[str, float | str]:
    return {"datetime": f"2026-12-09 {clock}", "open": 100.0, "high": high, "low": low, "close": close}


def test_one_minute_horizons_ignore_the_bar_before_the_alarm() -> None:
    bars = [_minute("09:44", 150.0, 50.0, 100.0)]
    for offset in range(15):
        minute = 45 + offset
        bars.append(_minute(f"09:{minute:02d}", 100.2, 99.9, 100.1))
    bars[1]["high"] = 100.4
    bars[1]["low"] = 99.7
    bars[5]["high"] = 101.0
    bars[5]["low"] = 99.4

    result = evaluate_record(
        {
            "id": "e1",
            "symbol": "MSFT",
            "direction": "CALL",
            "entryAt": "2026-12-09T09:45:00-05:00",
            "entryPrice": 100.0,
            "angle5m": 12.5,
        },
        bars,
        _criteria(),
        bar_minutes=1,
    )

    assert result["entryPriceSource"] == "captured_at_alarm"
    first = result["horizons"]["1"]
    assert first["measurable"] is True
    assert first["mfePct"] == 0.4
    assert first["maePct"] == 0.3
    assert first["outcome"] == "successful"
    fifth = result["horizons"]["5"]
    assert fifth["mfePct"] == 1.0
    assert fifth["maePct"] == 0.6
    assert result["session"]["mfePct"] == 1.0
    assert result["features"]["ema10Angle"] == 12.5
    assert "vwapPosition" in result["missingFeatures"]


def test_put_measures_a_down_move_as_favorable() -> None:
    bars = [_minute("09:45", 101.0, 98.0, 99.0)]
    result = evaluate_record(
        {
            "symbol": "QQQ",
            "side": "bajista",
            "triggeredAt": "2026-12-09T09:45:00-05:00",
            "entryPrice": "100",
        },
        bars,
        _criteria(),
        bar_minutes=1,
    )
    window = result["horizons"]["1"]
    assert result["direction"] == "PUT"
    assert window["mfePct"] == 2.0
    assert window["maePct"] == 1.0
    assert window["outcome"] == "successful"


def test_fifteen_minute_bars_do_not_fill_shorter_horizons() -> None:
    bars = [
        {"datetime": "2026-12-09 09:30:00", "high": 200, "low": 10, "close": 90, "open": 100},
        {"datetime": "2026-12-09 09:45:00", "high": 110, "low": 95, "close": 108, "open": 100},
    ]
    result = evaluate_record(
        {
            "symbol": "AAPL",
            "direction": "CALL",
            "entryAt": "2026-12-09T09:45:00-05:00",
            "entryPrice": 100,
        },
        bars,
        _criteria(),
        bar_minutes=15,
    )
    for minutes in ("1", "3", "5", "10"):
        assert result["horizons"][minutes]["measurable"] is False
    aligned = result["horizons"]["15"]
    assert aligned["measurable"] is True
    assert aligned["mfePct"] == 10.0
    assert aligned["maePct"] == 5.0
    assert result["session"]["mfePct"] == 10.0


def test_late_fifteen_minute_bar_is_not_the_fifteen_minute_horizon() -> None:
    bars = [
        {"datetime": "2026-12-09 09:46:00", "high": 130, "low": 70, "close": 120, "open": 100},
    ]
    result = evaluate_record(
        {
            "symbol": "AAPL",
            "direction": "CALL",
            "entryAt": "2026-12-09T09:45:00-05:00",
            "entryPrice": 100,
        },
        bars,
        _criteria(),
        bar_minutes=15,
    )
    assert result["horizons"]["15"]["measurable"] is False
    assert result["session"]["measurable"] is True
    assert result["session"]["window"] == "session_after_entry"


def test_missing_price_uses_the_prior_close_only() -> None:
    bars = [
        {"datetime": "2026-12-09 09:30:00", "high": 80, "low": 40, "close": 55, "open": 50},
        {"datetime": "2026-12-09 09:45:00", "high": 70, "low": 50, "close": 60, "open": 55},
    ]
    result = evaluate_record(
        {
            "symbol": "DIA",
            "side": "alcista",
            "triggeredAt": "2026-12-09T09:45:00-05:00",
        },
        bars,
        _criteria(),
        bar_minutes=15,
    )
    assert result["entryPrice"] == 55
    assert result["entryPriceSource"] == "last_closed_bar_before_trigger"
    assert result["session"]["mfePct"] == round((70 - 55) / 55 * 100, 4)


def test_floor_rejects_a_small_favorable_move() -> None:
    bars = [_minute("09:45", 100.05, 99.99, 100.02)]
    result = evaluate_record(
        {
            "symbol": "SPY",
            "direction": "CALL",
            "entryAt": "2026-12-09T09:45:00-05:00",
            "entryPrice": 100,
        },
        bars,
        _criteria(),
        bar_minutes=1,
    )
    assert result["horizons"]["1"]["outcome"] == "unsuccessful"


def test_active_alarm_version_comes_from_the_config_row() -> None:
    parsed = parse_active_alarm(
        {
            "ruleKeys": ["trend_change_5m"],
            "hourRegimeBlock": False,
            "updatedAt": "2026-11-03T02:13:26Z",
            "message": "Active movements: trend_change_5m",
        }
    )
    assert parsed["found"] is True
    assert parsed["version"] == "trend_change_5m@2026-11-03T02:13:26Z"
    assert parsed["ruleKeys"] == ["trend_change_5m"]
    assert parse_active_alarm({})["found"] is False


def test_a_later_session_is_not_the_path_after_the_alarm() -> None:
    bars = [
        {"datetime": "2026-12-09 10:00:00", "high": 900, "low": 100, "close": 800, "open": 500},
    ]
    result = evaluate_record(
        {
            "symbol": "MSFT",
            "direction": "PUT",
            "entryAt": "2026-10-14T13:55:00-04:00",
            "entryPrice": 535.0,
        },
        bars,
        _criteria(),
        bar_minutes=15,
    )
    assert result["session"]["measurable"] is False
    assert result["horizons"]["15"]["measurable"] is False


def test_history_reports_the_candle_gap_without_inventing_a_rate() -> None:
    report = evaluate_history(
        alarm={
            "found": True,
            "version": "trend_change_5m@2026-11-03T02:13:26Z",
            "ruleKeys": ["trend_change_5m"],
            "updatedAt": "2026-11-03T02:13:26Z",
            "hourRegimeBlock": False,
            "source": "test",
        },
        history={
            "pricedEntries": [
                {
                    "id": "TC5|MSFT|PUT|2026-10-14T13:55:00-04:00",
                    "symbol": "MSFT",
                    "direction": "PUT",
                    "entryAt": "2026-10-14T13:55:00-04:00",
                    "entryPrice": 535.0,
                    "cohort": "priced_entry",
                    "angle5m": -11.7,
                }
            ],
            "triggers": [],
            "rulesWithoutEntryTable": [],
        },
        load_bars=lambda _symbol: [],
        criteria=_criteria(),
    )
    assert report["productionModified"] is False
    assert report["pricedEntries"]["sessionMeasurable"] == 0
    assert report["baseline"]["cohort"] is None
    ids = {item["id"] for item in report["weaknesses"]}
    assert "priced-entries-outside-candle-window" in ids
    assert "minute-horizons-not-measurable" in ids
