# BEFORE AND AFTER
## End of Sprint 3
- Project included files to extract (extract.py), load (load_raw.py), transform (transform_gold.py) and enrich data ( llm_enrichment.py).
- Supporting python files include enrichment_db.py (for enrichment), increment.py (for transformation), and backfill.py (also for transformation, but ultimately not used in the end product).
- A streamlit app shows a map of the stations, as well as graphs about rolling averages, bike health, and and manual vs. ebike rental rate.
- All data is stored in supabase through two schemas (raw & gold), with an additional schema (log) for logging runs and errors.
- Everything runs through run_pipeline.py which uses Prefect to call the four main functions, and updates supabase and streamlit accordingly.

## End of Project
- Programming refiltered through AWS which handles running the pipeline through lambda handlers.
- The first (lambda_handler.py) runs the same way as run_pipeline, while the other (enrich_lamnda_handler.py) manages AI integration.
- The addition of Lambda handlers with event listeners allows the pipeline to be run on a regularly scheduled basis, as opposed to only manually.

### Future Expansion
- The current project only focuses on the Bay Area and could be extended to a wider geographic region.
- We only collected data from Lyft through General Bikeshare Feed Specification (GBFS) and could include other sources for a more thorough understanding of bike rentals in the region.
- The project could be converted into a app that tells users about closest bike stops, bike health, and peak hours of opperation.

# RUNBOOK

This guide is for someone outside the team who needs to understand what was built, run it, and check that it worked. It summarizes the team's detailed docs and links to them for the full steps.

## 1. What was built

The pipeline collects live bike share data for the San Francisco Bay Area from Lyft's public [GBFS](https://github.com/MobilityData/gbfs) feed. It stores the data in Supabase (a hosted PostgreSQL database), calculates station metrics, and shows them in a Streamlit dashboard.

```text
EventBridge Scheduler (every 4 hours)  or  a manual test run
        |
        v
AWS Lambda: bks-ingest-lambda
   1. Extract    download station and bike data from GBFS        -> JSON files in /tmp
   2. Load raw   upsert the JSON into Supabase                    -> raw.stations_raw, raw.bike_information
   3. Transform  clean data and compute metrics for new rows only -> gold.enriched_bks
   4. Log        record the run's counts and status               -> logs.pipeline_runs
        |
        v
AWS Lambda: bks-enrich-lambda (separate, optional)
   asks an LLM (Gemini) to profile each station                   -> gold.station_enrichments
        |
        v
Streamlit dashboard: reads gold.enriched_bks and gold.station_enrichments
```

### What the gold table contains

Each row in `gold.enriched_bks` is one station at one moment (`station_id` + `collected_at`). Key fields:

| Field | Meaning |
|---|---|
| `availability` | Available bikes as a percent of station capacity |
| `availability_status` | `empty` (0%), `low` (up to 20%), `healthy`, or `full` (90% and above) |
| `rolling_avg_score` | Average `availability` over that station's last 3 readings |
| `bike_rent_rate`, `ebike_rent_rate` | Share of available bikes that are manual vs. electric |

See [data_dictionary.md](data_dictionary.md) for every field and [Supabase_tables.md](Supabase_tables.md) for the table definitions.

### How repeated runs avoid duplicates

- Raw tables use upserts, so loading the same snapshot twice doesn't create duplicates.
- The transform reads all of `raw.stations_raw` so that rolling averages can use each station's earlier readings. It then uploads only the rows that aren't in gold yet. `increment.py` finds those rows by comparing `(station_id, collected_at)` keys.
- `backfill.py` can select rows by date range and station for a deliberate rerun. **It is not connected to the pipeline yet.** See [increment_backfill_mode.md](increment_backfill_mode.md).

## 2. Where things are

| Path | What it is |
|---|---|
| `services/pipeline/lambda_handler.py` | Entry point for the ingest Lambda. Runs extract, load, transform, and logging. |
| `services/pipeline/enrich_lambda_handler.py` | Entry point for the LLM enrichment Lambda |
| `services/pipeline/src/pipeline/extract/extract.py` | Downloads the GBFS feeds |
| `services/pipeline/src/pipeline/load/load_raw.py` | Upserts JSON files into the `raw` schema |
| `services/pipeline/src/pipeline/transform/transform_gold.py` | Builds `gold.enriched_bks` |
| `services/pipeline/src/pipeline/transform/increment.py`, `backfill.py` | Choose which raw rows to transform |
| `services/pipeline/src/streamlit_app.py` | The dashboard |
| `services/pipeline/tests/` | Pytest tests (CI runs them on every pull request to `main`) |
| `docs/deployment/` | Full AWS setup guides |

## 3. Runtime settings

These values come from the team's deployment docs. If AWS shows something different, AWS is correct and this table needs updating.

### Ingest Lambda

| Setting | Value |
|---|---|
| AWS region | `us-east-2` (Ohio) |
| Function name | `bks-ingest-lambda` |
| Runtime / architecture | Python 3.11, x86_64 |
| Handler | `lambda_handler.lambda_handler` |
| Memory / timeout | 512 MB / 1 minute (a run takes about 8 seconds) |
| Execution role | `bks-ingest-lambda-role` (CloudWatch logs + `ssm:GetParameter` on the two parameters below) |
| Environment variables | `SUPABASE_URL_PARAM=/bks/SUPABASE_URL`, `SUPABASE_KEY_PARAM=/bks/SUPABASE_KEY` |
| Secrets | SSM Parameter Store, `SecureString`: `/bks/SUPABASE_URL`, `/bks/SUPABASE_KEY` |
| Writable folder | `/tmp` only. The handler switches into it before extract. |

The environment variables hold only the parameter **names**. The handler reads the actual secret values from SSM when it starts.

### Schedules and monitoring

| Setting | Value |
|---|---|
| Ingest schedule | `bks-ingest-schedule`, `rate(4 hours)` (6 runs a day), input `{"source": "eventbridge"}` |
| Ingest schedule status | **Disabled** after testing, until the team turns it back on |
| Scheduler role | `bks-eventbridge-scheduler-role` |
| Error alarm | `bks-ingest-lambda-errors-alarm`: 1 or more Lambda errors in 5 minutes emails the `bks-alerts` SNS topic |
| CloudWatch log group | `/aws/lambda/bks-ingest-lambda` |

### Enrichment Lambda (optional)

| Setting | Value |
|---|---|
| Function name | `bks-enrich-lambda`, Python 3.11, handler `enrich_lambda_handler.lambda_handler` |
| Memory / timeout | 512 MB / 5 minutes |
| Secrets | `/bks/SUPABASE_URL`, `/bks/SUPABASE_KEY`, `/bks/GEMINI_API_KEY` (and optionally `/bks/OPENAI_API_KEY`) |
| Other settings | `GEMINI_MODEL=gemini-3.5-flash-lite`, `BATCH_SIZE=10`, `GEMINI_REQUEST_DELAY_SEC=4.5` |
| Schedule | `bks-enrich-schedule`, `rate(15 minutes)` during the first backfill, no retries |

Full details: [ingest_lambda.md](deployment/ingest_lambda.md), [eventbridge_schedule.md](deployment/eventbridge_schedule.md), [enrich_lambda.md](deployment/enrich_lambda.md), [CloudWatch_alarm.md](collaboration/CloudWatch_alarm.md).

### Local settings

Running locally uses a `.env` file at the repo root. It is gitignored, so ask the team for the values and never commit it.

```text
SUPABASE_URL=https://<your-project>.supabase.co
SUPABASE_KEY=<service role / secret key>
```

The Supabase project's **Data API → Max rows** setting must be higher than the number of rows in `raw.stations_raw`. The default of 1,000 silently cuts off reads, which makes the transform think rows are missing from gold.

## 4. Run it locally

Use Python 3.11 or 3.12. Run everything from the repo root unless a step says otherwise.

**Set up once:**

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python3 -m pip install -r requirements.txt
```

**Run the tests** (these use fake data and don't touch Supabase):

```bash
PYTHONPATH=services/pipeline/src python3 -m pytest services/pipeline/tests
```

**Run the full pipeline once.** This writes real data to Supabase, so use it the same way you'd use a manual Lambda run.

```bash
cd services/pipeline
```

```bash
PYTHONPATH=src python3 -c "from dotenv import load_dotenv; load_dotenv('../../.env'); from lambda_handler import lambda_handler; print(lambda_handler({'source': 'local'}, None))"
```

**Run only the transform step**, still from `services/pipeline`:

```bash
PYTHONPATH=src python3 src/pipeline/transform/transform_gold.py
```

**Open the dashboard**, from the repo root:

```bash
streamlit run services/pipeline/src/streamlit_app.py
```

`PYTHONPATH=src` matters. The code imports itself as `pipeline.…`, and without it Python fails with `ModuleNotFoundError: No module named 'pipeline'`.

## 5. Runbook: from triggering a run to viewing the result

You need access to the AWS console in `us-east-2` and to the Supabase project.

### Step 1. Trigger a run

1. In the AWS console, open **Lambda → `bks-ingest-lambda` → Test**.
2. Use this event and click **Test**:

   ```json
   {"source": "manual"}
   ```

**Expected:** a green **Succeeded** banner within about 10 seconds. The response looks like this:

```json
{
  "status": "ok",
  "source": "manual",
  "run_id": "…",
  "stages": {
    "extract":   {"stations": 375, "bikes": 639},
    "load_raw":  {"stations": 375, "bikes": 639},
    "transform": {"rows": 7765}
  }
}
```

The numbers change every run. `transform.rows` is the number of rows the transform processed (all of raw), not the number of new rows written to gold.

For scheduled runs, enable `bks-ingest-schedule` under **EventBridge → Scheduler → Schedules** instead. Its runs show `"source": "eventbridge"`.

### Step 2. Check the logs

Open **CloudWatch → Log groups → `/aws/lambda/bks-ingest-lambda`** and open the newest log stream.

**Expected:** a line like `Records to classify: 375 (skipping 7390 already enriched)`, a line like `375 rows upserted to gold.enriched_bks`, and a final JSON summary with `"status": "ok"`.

If the run failed, the summary has `"status": "failed"` and `"failed_stage"` (`secrets`, `extract`, `load_raw`, or `transform`), followed by the Python error.

### Step 3. Confirm the data in Supabase

In the Supabase **SQL Editor**, run:

```sql
SELECT run_id, status, extracted, loaded, transformed, message, started_at, ended_at
FROM logs.pipeline_runs
ORDER BY started_at DESC
LIMIT 5;
```

**Expected:** the newest row has `status = success` and a `started_at` from the last few minutes.

```sql
SELECT COUNT(*) AS total_rows, MAX(collected_at) AS latest_snapshot
FROM gold.enriched_bks;
```

**Expected:** `total_rows` went up by about one row per station (roughly 375), and `latest_snapshot` matches the run you just started.

### Step 4. View the result

Start the dashboard (see section 4) and open the URL Streamlit prints, usually `http://localhost:8501`.

**Expected:** the station map, the top and bottom rolling average charts, the availability health chart, and the manual vs. e-bike chart, all including the new snapshot. Use the sidebar filters if the enrichment table has data. The dashboard hasn't been deployed to the cloud yet, so it runs locally only.

### Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `failed_stage: secrets`, `AccessDenied` | Lambda role can't read SSM | Check the inline policy on `bks-ingest-lambda-role` covers both `/bks/…` parameters |
| `failed_stage: secrets`, `KeyError: 'SUPABASE_URL_PARAM'` | Environment variable missing | Add both `…_PARAM` variables in Lambda configuration |
| `failed_stage: extract`, network or timeout error | GBFS feed down or slow | Wait and rerun. Nothing was written to Supabase. |
| `FileNotFoundError: /tmp/station_information.json` | Extract wrote files somewhere other than `/tmp` | Make sure the handler still calls `os.chdir("/tmp")` before extract |
| `Runtime.ImportModuleError` / `No module named …` | Zip is missing code or dependencies, or was built on a Mac | Rebuild the zip for Linux x86_64 using [ingest_lambda.md](deployment/ingest_lambda.md) step 3 |
| `Task timed out after 60 seconds` | Raw table has grown | Raise the Lambda timeout and memory |
| `null value in column …` in `logs.pipeline_runs` | Run dict is missing a required log field | Every NOT NULL column in `logs.pipeline_runs` needs a value in the `run` dict |
| Run succeeds but gold count doesn't change | No new snapshot, or reads capped at 1,000 rows | Check CloudWatch for `Records to classify: 0`, and check Supabase **Max rows** |
| `ModuleNotFoundError: No module named 'pipeline'` locally | `src` not on the Python path | Run with `PYTHONPATH=src` from `services/pipeline` |
| Dashboard says the table has no records | Wrong `.env` or empty gold table | Check `.env` at the repo root, then run Step 3 |

## 6. Known gaps (as of 2026-11-30)

- **5 tests fail on branch `kan-40-before-and-after`.** They're in `test_transform.py`, with `KeyError: 'collected_at'` raised in `increment.py`. Those tests' sample data has no `collected_at`, and `increment_load` requires it. Fix this before merging.
- The ingest schedule is disabled.
- Backfill mode exists in `backfill.py` but nothing calls it yet.
- The Lambdas run Python 3.11 and CI uses 3.12. Keep code compatible with both, or align them.
- `run_pipeline.py` (a Prefect version of the pipeline) imports `src.pipeline.…`, which differs from the rest of the code. The Lambda path above is the one that has been deployed and tested.
- The Streamlit dashboard and the enrichment Lambda aren't verified as deployed in AWS.
- `services/pipeline/lambda_handler.py.zip` and several extract output JSON files are committed. They're build/run output, not source, and aren't the deployed package.
