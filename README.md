# Bike Rental Tracker

## Overview
By collecting data from Lyft through General Bikeshare Feed Specification (GBFS) we analyzed Bay Area bike rental rates. This includes popularity of manual vs. ebikes, rolling averages for individual stations, and bike availabilty. Through LLM enrichment we predicted community density and create profile zones. We incorporated machine learning classifiers to predict bike availability based on usage at various times of day. Results can be seen through our streamlit app.

## How it works
```text
EventBridge (every 4 hours) -> AWS Lambda: extract GBFS -> load raw -> transform gold -> log run
                                                                  |
                                     Supabase (raw, gold, logs) <-+-> Streamlit dashboard
```

## Start here
New to the project? Read **[docs/before_after.md](docs/before_after.md)**. It covers what changed throughout the project followed by a runbook containing what was built, the AWS runtime settings, how to run everything locally, and a runbook from triggering a run to viewing the result.

Quick local commands, from the repo root, with a `.env` at the root that holds `SUPABASE_URL` and `SUPABASE_KEY`:

```bash
python3 -m pip install -r requirements.txt
PYTHONPATH=services/pipeline/src python3 -m pytest services/pipeline/tests
streamlit run services/pipeline/src/streamlit_app.py
```

## Team Members
Alevtina Babinskaya
Geetha Balaji
Larrenz Carino
Bouchaib Jarir
Gaby Messino