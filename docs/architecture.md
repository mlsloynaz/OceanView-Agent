# Architecture — Phase 1

Phase 1 identifies the active alarm and evaluates the history that is actually stored. It does not run the research cycle, write learning memory, or change OceanView-API.

## Decisions

**Separate stack.** `oceanview-agent` is its own SAM stack. It does not add functions to `template.yaml` in OceanView-API. A deploy of this repo cannot change alarm rules, candle rows, or orders.

**Read DynamoDB, not the HTTP API.** `GET /market/alarm/active-movements` is the logical read, and it requires a Cognito user token. A scheduled Lambda should not hold a user password. The agent reads the same items the API reads: `active_movements`, `market_alarm_triggers`, `OceanView-TrendChange5mEntries`, and `OceanView-Candles`. The role allows `GetItem` and `Query` on those tables, `Scan` on `OceanView-Tickers`, and `PutObject` only on this agent's report bucket. `PutItem` is allowed only on `OceanView-AgentMemory`. There is no write on the jobs row, the entry tables, or candles, and no permission to call `POST /operations/buy`.

**Deterministic evaluation, model for later reasoning.** The default Lambda action `evaluate` does not call Bedrock. Statistics are plain Python. `action=agent` builds a Strands agent on Amazon Bedrock when someone asks for an interpretation. Saving a note is not treated as retraining.

**Stored alarm features stay stored.** The history report reads the fields the alarm saved at the ring. It does not recompute EMA, Bollinger, or VWAP for those rows. The 7:00 PM report is separate: it replays Mag Last and the 1-minute SPX entry rules on Alpaca 1-minute bars so the two can be compared. Those replays are research marks. They do not replace the Pine scripts or the live alarm. Minute-level path math runs only on bars small enough for that horizon.

**No look-ahead.** A bar contributes to an excursion only when it opens at or after the entry, on the same Eastern session date, and closes at or before the end of the horizon. A later day's bars are not the path after an older alarm. A 15-minute bar that opened before the alarm is dropped, because its high and low include earlier prices. Session excursion uses the later bars of that same session and is labeled `session_after_entry_15m_bars`, not "15 minutes."

**Success is underlying price, and it is explicit.** A measurable window is successful when maximum favorable excursion is at least `SUCCESS_MIN_MFE_PCT` (default 0.10 percent) and, by default, greater than maximum adverse excursion. This is not an options result. `possibleOptionGainPct` on the October rows is the alarm's estimate at the ring, not a realized option trade.

**Trigger-log prices are reconstructed.** Those rows have no price. When a 15-minute bar has fully closed at or before the trigger, its close is the reference, labeled `last_closed_15m_before_trigger`. Priced entry rows stay a separate cohort. Rates are not pooled across the two, because the price source differs. The priced cohort is the baseline when any of it is measurable. Otherwise the reconstructed cohort is the baseline, marked as such.

**Sample size.** A rate is `sufficientSample: false` below 30 measurable sessions. The report still shows the counts.

**Weekday 7:00 PM report.** The schedule is `cron(0 19 ? * MON-FRI *)` in America/New_York and `ScheduleEnabled` defaults to `true`. It runs after the 17:00 candle refresh. There is no exchange-holiday calendar: a weekday holiday still runs, finds no session, and says the sample is too small to change either rule. The action is `nightly`. It scores Mag Last on each active ticker for the session that just finished, compares those marks with the active alarm, and runs the SPX 1-minute rules on SPY with the point angle scaled by price/6000. Alpaca has no `$SPX` series. The report is written to `OceanView-AgentMemory` (`pk=learning-report`, `sk=latest` and `sk=<trade date>`). Suggestions include the sample they came from and `applied: false`. The function can `PutItem` only on that table.

**History tools still refuse experiments.** `hypothesis`, `feature_analysis`, `recommendations`, `run_study`, `run_backtest`, `save_experiment`, and `save_recommendation` return `not_available`. The nightly report is the one write, and it does not change a production rule. `evaluate` still writes only to the report bucket.

**Template location.** OceanView-API keeps `template.yaml` at the repository root and SAM rejects a `CodeUri` above the template directory. This repo follows that layout. `infrastructure/` holds this note's companion, the example SAM config, and the deploy script lives in `scripts/` like the API.

## Limits

| Limit | Default | Where |
|---|---|---|
| Experiments per execution | 0 | Phase 1 does not run experiments |
| LLM output tokens | 2048 | `BEDROCK_MAX_TOKENS`, agent action only |
| Lambda duration | 900 seconds | SAM timeout, so the 7:00 PM 1-minute replay can finish |
| Daily model cost | not metered in Phase 1 | Evaluate does not call the model. One manual agent run is a single bounded Bedrock conversation. |

## Assumptions

- The account of the deployed OceanView tables is the account this agent will use.
- Bar timestamps without an offset are US Eastern, matching `parse_timestamp` in OceanView-API.
- A stored 15-minute `datetime` is the bar open. The API describes the last regular bar as 15:45–16:00.
- `CALL` / `alcista` is up and `PUT` / `bajista` is down.
- Human approval is required before any alarm change. This repository has no writer for that change.

## Estimated monthly cost

Phase 1, one manual evaluation on a weekday, no Bedrock:

- Lambda 1024 MB. A history evaluation is a few seconds, well under $0.01. The 7:00 PM job pulls about two weeks of 1-minute bars per active ticker and can run for several minutes. Twenty weekdays at a few minutes each stay on the order of a dollar or less of Lambda, plus Alpaca data already used by OceanView.
- DynamoDB on-demand reads of the jobs row, the entry index, the ticker list, and two small report writes: a few cents, usually inside the free request tier.
- S3 for one small JSON report per history run: negligible.
- EventBridge Scheduler: one weekday invocation. The schedule itself is a fraction of a cent.
- Bedrock: $0 on the default action. If `action=agent` is used, Amazon Nova Lite is about $0.06 per million input tokens and $0.24 per million output tokens (list price, subject to change). A 2,048-token cap keeps one interpretation under a cent of output, plus whatever history the tools return.

The memory table, while empty, has no on-demand charge beyond storage of the table itself, which is $0 until items exist.

## Not in this phase

Hypothesis generation, study execution, backtests of a proposed rule, and walk-forward comparison. Those tools still return `not_available`. The weekday report is the Mag Last comparison above. It stores suggestions and does not apply them.
