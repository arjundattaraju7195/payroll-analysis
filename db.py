"""
Database layer — SQLite.

Two tables:
  companies       one row per uploaded payroll run (the demographic form)
  payroll_records one row per employee, linked to a company via run_id

Every function here is a plain, readable operation: create tables,
insert a run, insert records, read a run back out. No hidden magic —
this is the whole database layer.
"""

import sqlite3
from pathlib import Path
import pandas as pd

DB_PATH = Path(__file__).parent / "payroll.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name    TEXT NOT NULL,
    industry        TEXT,
    hq_region       TEXT,
    reported_headcount INTEGER,
    data_as_of      TEXT,
    currency        TEXT,
    uploaded_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS payroll_records (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES companies(run_id),
    employee_id     TEXT,
    department      TEXT,
    job_level       TEXT,
    job_title       TEXT,
    gender          TEXT,
    age             REAL,
    ethnicity       TEXT,
    location        TEXT,
    hire_date       TEXT,
    base_salary     REAL,
    bonus           REAL,
    range_min       REAL,
    range_mid       REAL,
    range_max       REAL,
    fte_percent     REAL
);
"""


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript(SCHEMA)


def insert_company_run(company_info: dict) -> int:
    """Insert one row into companies, return the new run_id."""
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT INTO companies
               (company_name, industry, hq_region, reported_headcount, data_as_of, currency)
               VALUES (:company_name, :industry, :hq_region, :reported_headcount, :data_as_of, :currency)""",
            company_info,
        )
        return cur.lastrowid


def insert_payroll_records(run_id: int, df: pd.DataFrame):
    """Insert every row of a cleaned payroll DataFrame, tagged with run_id."""
    df = df.copy()
    df["run_id"] = run_id
    expected_cols = [
        "run_id", "employee_id", "department", "job_level", "job_title",
        "gender", "age", "ethnicity", "location", "hire_date",
        "base_salary", "bonus", "range_min", "range_mid", "range_max", "fte_percent",
    ]
    for col in expected_cols:
        if col not in df.columns:
            df[col] = None
    df = df[expected_cols]
    with get_connection() as conn:
        df.to_sql("payroll_records", conn, if_exists="append", index=False)


def list_runs() -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql("SELECT * FROM companies ORDER BY uploaded_at DESC", conn)


def load_run(run_id: int) -> tuple[dict, pd.DataFrame]:
    """Return (company_info dict, payroll DataFrame) for one run."""
    with get_connection() as conn:
        company = pd.read_sql(
            "SELECT * FROM companies WHERE run_id = ?", conn, params=(run_id,)
        ).iloc[0].to_dict()
        records = pd.read_sql(
            "SELECT * FROM payroll_records WHERE run_id = ?", conn, params=(run_id,)
        )
    return company, records
