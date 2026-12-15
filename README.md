# OceanView-Agent

Research agent for the alarm that is active in OceanView configuration. Phase 1 reads that alarm and scores the history that is actually stored. It does not trade, change alarm rules, or deploy into OceanView-API.

The active alarm is whatever `OceanView-JobsStatus` / `active_movements` contains. On 13 December 2026 that row was `trend_change_5m` at `2026-11-03T02:13:26Z`, not the three-rule code default. See `docs/discovery-report.md`.

## What Phase 1 does

- Read the active rule, version timestamp, and `hourRegimeBlock` flag.
- Read priced rings from `OceanView-TrendChange5mEntries` and enter rows from the trigger log.
- Score underlying-price excursion only when later bars exist and do not include prices from before the alarm.
- Report 1, 3, 5, 10, and 15 minute windows as not measurable when the only stored bars are 15 minutes and they do not line up with the window.
- Leave studies, backtests, and the model unrun on the default history action. Those tools return `not_available`.
- The weekday 7:00 PM job replays Mag Last on each active ticker, scores those marks on the underlying, and compares them with the active alarm and the SPX 1-minute rules on SPY. It writes suggestions to `OceanView-AgentMemory`. It does not change the alarm.

A window is successful when favorable excursion is at least `SUCCESS_MIN_MFE_PCT` (default 0.10) and greater than adverse excursion. That is the underlying price. It is not an options result.

## Layout

OceanView-API keeps its SAM template at the repository root, and this repo does too. `infrastructure/README.md` says why. The rest of the tree matches the requested packages: `src/agents`, `src/tools`, `src/learning`, `src/models`, `src/prompts`, `src/config`, `src/handlers`.

## Run the evaluation locally

```powershell
cd C:\Code\OceanView-Agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
python -m src.handlers.evaluate
```

The last command reads DynamoDB in `us-east-1` and prints the report. It does not write OceanView tables. Set `REPORTS_BUCKET` only when the report should also be stored in this agent's bucket.

Manual Lambda actions after deploy:

| `action` | Behavior |
|---|---|
| `evaluate` | Deterministic history report. No Bedrock call. |
| `nightly` | Mag Last per ticker, the active alarm, and the SPX indicator for the last finished weekday session. Writes the report. Does not apply suggestions. |
| `active_alarm` | The configuration row only. |
| `agent` | Strands agent on Bedrock. Interprets tool results. Still cannot change production. |

`{"action":"evaluate","symbol":"MSFT"}` limits the read to one ticker.

## Deploy

```powershell
copy samconfig.toml.example samconfig.toml
.\scripts\deploy.ps1 -Guided
```

Stack name `oceanview-agent`, region `us-east-1`. The weekday job is 7:00 PM America/New_York (`ScheduleEnabled=true`). If an older `samconfig.toml` still says `ScheduleEnabled=false`, change that before deploy or the job stays off. The Alarms page shows the report on the Learning tab after both this stack and OceanView-API are deployed.

Decisions, the candle gap, and a cost sketch are in `docs/architecture.md`.
