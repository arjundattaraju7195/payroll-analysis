"""
Payroll Analysis — Streamlit app.

Two pages, picked from the sidebar:
  1. Upload      — company demographic form + payroll file upload, saved to SQLite.
  2. Dashboard    — pick a saved run, see every hardcoded analysis as a chart.

Run with:  streamlit run app.py
"""

import streamlit as st
import pandas as pd
import plotly.express as px

import db
import analytics

st.set_page_config(page_title="Payroll Analysis", page_icon="📊", layout="wide")
db.init_db()

REQUIRED_COLUMNS = [
    "employee_id", "department", "job_level", "job_title",
    "gender", "hire_date", "base_salary", "currency",
]
OPTIONAL_COLUMNS = [
    "age", "ethnicity", "location", "bonus",
    "range_min", "range_mid", "range_max", "fte_percent",
]

page = st.sidebar.radio("Navigate", ["Upload", "Dashboard"])


# ---------------------------------------------------------------- Upload page
if page == "Upload":
    st.title("Upload payroll data")
    st.caption("Company details are captured once per upload; the payroll file is one row per employee.")

    with st.form("company_form"):
        st.subheader("Company details")
        c1, c2 = st.columns(2)
        with c1:
            company_name = st.text_input("Company name*")
            industry = st.text_input("Industry")
            hq_region = st.text_input("HQ country / region")
        with c2:
            reported_headcount = st.number_input("Reported headcount", min_value=0, step=1)
            data_as_of = st.date_input("Data as-of date")
            currency = st.text_input("Currency (e.g. USD, INR)", value="USD")

        st.subheader("Payroll file")
        uploaded_file = st.file_uploader("CSV or Excel", type=["csv", "xlsx"])
        with st.expander("Expected columns"):
            st.markdown(
                "**Required:** " + ", ".join(f"`{c}`" for c in REQUIRED_COLUMNS) + "\n\n"
                "**Optional:** " + ", ".join(f"`{c}`" for c in OPTIONAL_COLUMNS)
            )

        submitted = st.form_submit_button("Save to database")

    if submitted:
        if not company_name or uploaded_file is None:
            st.error("Company name and a payroll file are both required.")
        else:
            df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith(".csv") else pd.read_excel(uploaded_file)
            missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
            if missing:
                st.error(f"Missing required columns: {', '.join(missing)}")
            else:
                run_id = db.insert_company_run({
                    "company_name": company_name,
                    "industry": industry,
                    "hq_region": hq_region,
                    "reported_headcount": int(reported_headcount),
                    "data_as_of": str(data_as_of),
                    "currency": currency,
                })
                db.insert_payroll_records(run_id, df)
                st.success(f"Saved run #{run_id} — {len(df)} employees for {company_name}. Head to Dashboard.")


# ------------------------------------------------------------- Dashboard page
else:
    st.title("Payroll dashboard")

    runs = db.list_runs()
    if runs.empty:
        st.info("No data yet — upload a payroll file on the Upload page first.")
        st.stop()

    run_labels = {
        row.run_id: f"#{row.run_id} · {row.company_name} · {row.data_as_of}"
        for row in runs.itertuples()
    }
    run_id = st.sidebar.selectbox(
        "Select run", options=list(run_labels.keys()), format_func=lambda x: run_labels[x]
    )
    company, records = db.load_run(run_id)

    st.caption(
        f"{company['company_name']} · {company['industry'] or '—'} · "
        f"{company['hq_region'] or '—'} · reported HC {company['reported_headcount']} · "
        f"currency {company['currency']}"
    )

    # --- KPI row
    mix = analytics.comp_mix(records)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Employees uploaded", len(records))
    k2.metric("Avg base salary", f"{records['base_salary'].mean():,.0f}")
    k3.metric("Base / bonus split", f"{mix['base_pct']:.0f}% / {mix['bonus_pct']:.0f}%")
    cr_summary = analytics.compa_ratio_summary(records)
    k4.metric("In healthy compa-ratio band", f"{cr_summary.get('pct_in_range', 0):.0f}%" if cr_summary else "n/a")

    tab_overview, tab_comp, tab_equity, tab_outliers = st.tabs(
        ["Workforce overview", "Compensation", "Pay equity", "Outliers"]
    )

    with tab_overview:
        c1, c2 = st.columns(2)
        with c1:
            hc = analytics.headcount_by(records, "department")
            st.plotly_chart(px.bar(hc, x="department", y="headcount", title="Headcount by department"),
                             use_container_width=True)
        with c2:
            hc_level = analytics.headcount_by(records, "job_level")
            st.plotly_chart(px.bar(hc_level, x="job_level", y="headcount", title="Headcount by level"),
                             use_container_width=True)

        tenure_df = analytics.tenure_years(records)
        st.plotly_chart(
            px.histogram(tenure_df, x="tenure_years", nbins=20, title="Tenure distribution (years)"),
            use_container_width=True,
        )

    with tab_comp:
        pay_dept = analytics.pay_summary_by(records, "department")
        st.dataframe(pay_dept, use_container_width=True)
        st.plotly_chart(
            px.box(records, x="department", y="base_salary", title="Base salary distribution by department"),
            use_container_width=True,
        )

        cr = analytics.compa_ratio(records)
        if not cr.empty:
            st.plotly_chart(
                px.histogram(cr, x="compa_ratio", nbins=20, title="Compa-ratio distribution"),
                use_container_width=True,
            )
        else:
            st.caption("Upload range_min / range_mid / range_max columns to see compa-ratio analysis.")

    with tab_equity:
        gap = analytics.gender_pay_gap(records, by_level=True)
        if not gap.empty:
            st.dataframe(gap, use_container_width=True)
            st.caption("Unadjusted gap — not controlled for role, level, or tenure differences within a level.")
        else:
            st.caption("Need a `gender` column with Male/Female values to compute this.")

        age_pay = analytics.age_vs_pay(records)
        if not age_pay.empty:
            st.plotly_chart(
                px.scatter(age_pay, x="age", y="total_comp", color="gender", title="Age vs. total compensation"),
                use_container_width=True,
            )

    with tab_outliers:
        out = analytics.outliers(records)
        if out.empty:
            st.caption("No statistical outliers detected within departments.")
        else:
            st.dataframe(out, use_container_width=True)
