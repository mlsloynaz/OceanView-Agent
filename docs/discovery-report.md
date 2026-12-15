# Discovery report — active OceanView alarm

Read-only inspection of `C:\Code\OceanView-API` and the deployed `us-east-1` tables on 13 December 2026. No table was written. The active alarm was taken from configuration, not from the code default.

## Active alarm

The live catalog is the DynamoDB item `OceanView-JobsStatus` / `jobType = active_movements`, read by `get_active_movements()` in `src/application/market/active_movements.py`.

| Field | Value |
|---|---|
| `ruleKeys` | `trend_change_5m` only |
| `hourRegimeBlock` | `false` |
| `updatedAt` | `2026-11-03T02:13:26Z` |
| `message` | `Active movements: trend_change_5m` |

There is no semantic version field. This agent treats the version as `trend_change_5m@2026-11-03T02:13:26Z`.

The code default is all three movement rules (`trend_change_5m`, `trend_change_15m`, `ema_cross_5m`). Production is not on that default. Movement Watch was last cancelled at `2026-12-11T15:59:08Z` and its stored `ruleKeys` were also only `trend_change_5m`. It is not running (`live = false`).

The rolling trigger log (`jobType = market_alarm_triggers`, 120 rows, updated `2026-12-09`) is 113 `trend_change_5m` and 7 `breakout_quality`. Those seven breakout rows are history, not the configured alarm. `OceanView-TrendChange15mEntries` has 24 pending rows. That rule is not active.

## What the alarm does

`trend_change_5m` is a movement rule, separate from ORB. The alarm document and `src/domain/movement_rules/trend_change_5m/config.py` describe it as follows.

It rings on a reversal sequence or an already-ordered EMA 10 touch, timed on the 1-minute chart. A miss of less than 0.6 points still counts as a touch. EMA 10 must be on the correct side of EMA 21. The entry needs hour context, or a 15-minute confirmation when the hour disagrees. A strong opposite 1-hour trend blocks the entry even when `hourRegimeBlock` is off. Early continuation and early reversal flags default off (`TREND_CHANGE_5M_EARLY_CONTINUATION`, `TREND_CHANGE_5M_EARLY_REVERSAL`). A calculated option gain under 10% blocks a confirmed entry. An unknown gain does not. The same watch stores each entry once.

Direction on a stored entry is `CALL` or `PUT`. The trigger log uses `alcista` / `bajista`.

## Records that already exist

| Store | What it holds | Count observed |
|---|---|---|
| `OceanView-TrendChange5mEntries` | One row the first time the 5m alarm rings. Price, 5m angle, Bollinger width, hour EMA 10 angle, higher-timeframe confirm, option-gain estimate. | 38 `pending`, 0 `scored`. All 38 are session `2026-10-14`. |
| `OceanView-JobsStatus` `market_alarm_triggers` | Last 120 enter/exit notices. Symbol, time, side, rule key, evidence text. | 70 enter, 50 exit. 66 enters are `trend_change_5m`. No entry price. |
| `OceanView-JobsStatus` `best_fit_trend_change_5m` | After-close score job. | `completed`, message: no scored entries yet. |
| `OceanView-Candles` | `daily`, `hourly`, `min15`, `millionHourlyCloses`. | MSFT `min15` is 180 bars, `2026-12-03 10:00:00` through `2026-12-11 15:30:00` (naive US Eastern). No 1-minute series. |

The 5:12 PM ET job (`cron(12 17 ? * MON-FRI *)` in `template.yaml`) is supposed to score pending 5m entries with `measure_session_move` in `src/domain/best_fit/trend_change_15m_angle.py`. That function uses 15-minute bars that open after the entry, through the session close. Favorable excursion farther than adverse excursion, and greater than zero, is `achieved`. It does not measure 1, 3, 5, 10, or 15 minutes, and it does not use option quotes.

Those 38 priced rows cannot be scored from the candles that remain. The candle window starts in December. The alarms are from 14 October. The score job's "no scored entries" message matches that gap.

## Indicators and timeframes

Captured on every 14 October entry: `angle5m`, `bbWidthPct`, `hourEma10AngleDeg`, `higherTfConfirm`, `possibleOptionGainPct`, `ridingDisipador`, `via`, `entryPrice`, `direction`, `entryAt`.

Not on those rows: EMA 21 angle, EMA separation, acceleration, Bollinger expansion, VWAP, ATR, relative volume, candle structure, rejection, distance to support or resistance, `hourRegime` (present in the writer, empty on all 38 rows).

The trigger log has none of those fields. Evidence is a sentence. Some sentences mention an EMA 10 touch, a 1-minute EMA cross, a disipador, or a resistance line. That text is not a structured snapshot.

Live detection uses 1-minute bars for timing and 5-minute structure. Stored candles keep 15-minute, hourly, and daily bars. Research studies load 1-minute bars from Alpaca into memory and do not write them to `OceanView-Candles`.

## Studies and backtests already in OceanView-API

| Study | Entry | Data | Changes the live alarm |
|---|---|---|---|
| EMA 10 movement | `python -m src.application.research.ema_movement` | Alpaca 1-minute, in memory. Walk-forward 60/20/20. | No |
| EMA 10 slope | `src/application/research/ema10_slope` | Study docs under `docs/ema10-slope-study` | No |
| 1-minute angle vs 5-minute cross | `src/application/research/angle_cross` | Research docs under `docs/research` | No |
| Lab ORB breakout | `src/domain/lab/lab_orb_breakout.py` | Lab bars, Alpaca or stored | No. The module says it does not change live scoring. |
| 5m / 15m after-close score | `evaluate_trend_change_5m_entries` | Stored 15-minute bars | Writes outcome fields on entry rows. This agent will not call it. |

HTTP routes for the EMA-movement study are not wired. Admin Lab is the intended UI.

## Market data and APIs

- Schwab candles feed `OceanView-Candles` (15-minute and higher).
- Alpaca (`oceanview/alpaca`, feed `iex` by default) is used for research and the market board session. It is not the alarm record.
- HTTP API base: `https://7bko9drijd.execute-api.us-east-1.amazonaws.com/prod`. Cognito JWT on every route except `GET /health`. Relevant reads: `GET /market/alarm/active-movements`, `GET /market/alarm/triggers`, `GET /tickers/best-fit/trend-change-5m`. Writes this agent must not call include `PUT /market/alarm/active-movements`, `POST /operations/buy`, and candle reset.
- Stack `oceanview-api`, Python 3.12, SAM, EventBridge `ScheduleV2` with `America/New_York`. Tables are on-demand and use fixed `OceanView-*` names.

## What Phase 1 can reuse

- The `active_movements` row as the only source of the active rule.
- `OceanView-TrendChange5mEntries` as the priced alarm record for that rule.
- The trigger log as a newer, unpriced record of the same rule.
- The session excursion rule already used by the API: bars that open at or after the entry, favorable vs adverse percent, no option P&L unless option quotes exist. They do not.
- SAM, Python 3.12, EventBridge cron after the cash session, and a separate stack so this agent does not deploy into `oceanview-api`.

## Missing for the evaluation the spec describes

1. Persisted 1-minute bars. Horizons of 1, 3, 5, 10, and 15 minutes cannot be measured from 15-minute candles without mixing pre-entry prices into the bar, or stretching past the horizon.
2. Candle retention that covers the priced alarms. All 38 priced rows are outside the current 15-minute window.
3. Entry price and indicator values on the trigger log, which is the record that overlaps December candles.
4. An alarm version other than the config timestamp.
5. Any scored outcome. Pending is 38 and scored is 0.
6. Historical option quotes. Underlying movement is not options profit.
7. A machine credential for the HTTP API. Unattended reads use DynamoDB `GetItem` / `Query` on the tables above. The agent role has no write on those tables.
8. An entry table for `ema_cross_5m`. It is not active. If it is turned on later, only the trigger log would show it.

Phase 1 evaluates what those stores can support and reports the rest as not measurable. It does not invent minute-level results from 15-minute bars.
