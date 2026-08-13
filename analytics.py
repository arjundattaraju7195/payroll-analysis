"""
Analytics engine — every function is plain pandas. No LLM calls, no
external services: every number here is deterministic and can be
recomputed by hand from the source rows if anyone asks how it works.

Each function takes the payroll DataFrame (as loaded from db.load_run)
and returns a small DataFrame or dict ready to hand to a chart.
"""

import pandas as pd
import numpy as np


def _total_comp(df: pd.DataFrame) -> pd.Series:
    return df["base_salary"].fillna(0) + df["bonus"].fillna(0)


def headcount_by(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Headcount and % of total for any categorical column (department, job_level, ...)."""
    counts = df[column].fillna("Unspecified").value_counts().reset_index()
    counts.columns = [column, "headcount"]
    counts["pct_of_total"] = (counts["headcount"] / counts["headcount"].sum() * 100).round(1)
    return counts.sort_values("headcount", ascending=False)


def pay_summary_by(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Average/median/min/max base salary and total comp per group."""
    work = df.copy()
    work["total_comp"] = _total_comp(work)
    grouped = work.groupby(work[column].fillna("Unspecified")).agg(
        headcount=("base_salary", "count"),
        avg_base=("base_salary", "mean"),
        median_base=("base_salary", "median"),
        avg_total_comp=("total_comp", "mean"),
        min_base=("base_salary", "min"),
        max_base=("base_salary", "max"),
    ).round(0).reset_index()
    return grouped.sort_values("avg_base", ascending=False)


def comp_mix(df: pd.DataFrame) -> dict:
    """Overall base vs. bonus split across the whole population."""
    total_base = df["base_salary"].fillna(0).sum()
    total_bonus = df["bonus"].fillna(0).sum()
    total = total_base + total_bonus
    if total == 0:
        return {"base_pct": 0, "bonus_pct": 0, "total_base": 0, "total_bonus": 0}
    return {
        "base_pct": round(total_base / total * 100, 1),
        "bonus_pct": round(total_bonus / total * 100, 1),
        "total_base": total_base,
        "total_bonus": total_bonus,
    }


def gender_pay_gap(df: pd.DataFrame, by_level: bool = False) -> pd.DataFrame:
    """
    Unadjusted gender pay gap = (male avg - female avg) / male avg, as %.
    Positive = women earn less on average. This is a raw gap, not
    controlled for role/level/tenure — call out that caveat wherever it's shown.
    """
    work = df.copy()
    work["total_comp"] = _total_comp(work)
    group_cols = ["job_level", "gender"] if by_level else ["gender"]
    grouped = work.groupby(group_cols)["total_comp"].mean().reset_index()

    if by_level:
        pivot = grouped.pivot(index="job_level", columns="gender", values="total_comp")
    else:
        pivot = grouped.set_index("gender")["total_comp"].to_frame().T

    if "Male" not in pivot.columns or "Female" not in pivot.columns:
        return pd.DataFrame()

    result = pivot.copy()
    result["gap_pct"] = ((result["Male"] - result["Female"]) / result["Male"] * 100).round(1)
    return result.reset_index()


def compa_ratio(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compa-ratio = base_salary / range_mid. 1.0 = paid exactly at midpoint.
    Only computed for rows that have a range_mid supplied.
    Also flags range penetration: (salary - min) / (max - min).
    """
    work = df.dropna(subset=["range_mid", "base_salary"]).copy()
    if work.empty:
        return pd.DataFrame()
    work["compa_ratio"] = (work["base_salary"] / work["range_mid"]).round(2)
    has_range = work["range_max"].notna() & work["range_min"].notna() & (work["range_max"] != work["range_min"])
    work.loc[has_range, "range_penetration_pct"] = (
        (work.loc[has_range, "base_salary"] - work.loc[has_range, "range_min"])
        / (work.loc[has_range, "range_max"] - work.loc[has_range, "range_min"])
        * 100
    ).round(1)
    return work[[
        "employee_id", "job_level", "department", "base_salary",
        "range_min", "range_mid", "range_max", "compa_ratio", "range_penetration_pct",
    ]]


def compa_ratio_summary(df: pd.DataFrame) -> dict:
    """% of employees below 0.8, in the 0.8-1.2 healthy band, and above 1.2."""
    cr = compa_ratio(df)
    if cr.empty:
        return {}
    total = len(cr)
    below = (cr["compa_ratio"] < 0.8).sum()
    healthy = ((cr["compa_ratio"] >= 0.8) & (cr["compa_ratio"] <= 1.2)).sum()
    above = (cr["compa_ratio"] > 1.2).sum()
    return {
        "pct_below_range": round(below / total * 100, 1),
        "pct_in_range": round(healthy / total * 100, 1),
        "pct_above_range": round(above / total * 100, 1),
        "n": total,
    }


def outliers(df: pd.DataFrame, column: str = "base_salary") -> pd.DataFrame:
    """
    IQR-based outlier detection: flags rows outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR],
    computed within each department so a high earner in Sales isn't compared
    directly to a high earner in Engineering.
    """
    work = df.dropna(subset=[column]).copy()

    by_dept = work.groupby("department")[column]
    q1 = by_dept.transform(lambda s: s.quantile(0.25))
    q3 = by_dept.transform(lambda s: s.quantile(0.75))
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr

    work["is_outlier"] = (work[column] < lower) | (work[column] > upper)
    work["outlier_direction"] = np.select(
        [work[column] < lower, work[column] > upper], ["low", "high"], default=""
    )

    return work[work["is_outlier"]][
        ["employee_id", "department", "job_level", column, "outlier_direction"]
    ].sort_values(column, ascending=False)


def tenure_years(df: pd.DataFrame) -> pd.DataFrame:
    """Adds a tenure_years column computed from hire_date to today."""
    work = df.copy()
    work["hire_date"] = pd.to_datetime(work["hire_date"], errors="coerce")
    work["tenure_years"] = ((pd.Timestamp.now() - work["hire_date"]).dt.days / 365.25).round(1)
    return work


def age_vs_pay(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    work["total_comp"] = _total_comp(work)
    return work.dropna(subset=["age"])[["employee_id", "age", "total_comp", "department", "gender"]]


def tenure_vs_pay(df: pd.DataFrame) -> pd.DataFrame:
    work = tenure_years(df)
    work["total_comp"] = _total_comp(work)
    return work.dropna(subset=["tenure_years"])[
        ["employee_id", "tenure_years", "total_comp", "department", "job_level"]
    ]
