# Project Payroll Analysis

Upload a payroll file + company details → stored in SQLite → analyzed with
hardcoded pandas functions (no LLM calls) → shown as a Streamlit dashboard.

## Files

- `app.py` — the Streamlit app (Upload page + Dashboard page)
- `db.py` — SQLite schema and read/write functions
- `analytics.py` — every analysis, as a plain pandas function
- `sample_data/sample_payroll.csv` — 20-row synthetic dataset to test with
- `requirements.txt` — Python packages needed

## Run it

```bash
cd "Project Payroll Analysis"
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
streamlit run app.py
```

This opens the app in your browser. Go to **Upload**, fill in company
details, upload `sample_data/sample_payroll.csv`, then switch to
**Dashboard** to see the analysis.

## Required payroll file columns

`employee_id, department, job_level, job_title, gender, hire_date, base_salary, currency`

Optional columns that unlock extra analyses: `age, ethnicity, location, bonus,
range_min, range_mid, range_max, fte_percent`

## Deploy

Push this folder to a GitHub repo, then deploy free on
[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud)
pointing at `app.py`. Note: Community Cloud's filesystem resets on redeploy,
so `payroll.db` won't persist across deploys — fine for demos, not for
production data (a real deployment would swap SQLite for a hosted Postgres,
same `db.py` interface).
