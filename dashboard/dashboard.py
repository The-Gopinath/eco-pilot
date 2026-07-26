"""
Quantitative savings dashboard (deliverable #3). Reads the shared SQLite event log
and plots baseline vs AI-driven energy consumption and comfort (PMV) over the run,
plus a headline percentage-reduction figure.

Run with: streamlit run dashboard/dashboard.py
"""

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import TOPIC_STATE_SUMMARY, TOPIC_ERRORS  # noqa: E402
from logger_store import fetch_events  # noqa: E402

st.set_page_config(page_title="Autonomous building — savings dashboard", layout="wide")
st.title("Closed-loop building control — baseline vs AI-driven")


def load(run_label: str) -> pd.DataFrame:
    events = fetch_events(run_label, TOPIC_STATE_SUMMARY)
    if not events:
        return pd.DataFrame()
    df = pd.DataFrame(events)
    df["cum_energy_wh"] = df["electricity_total_wh"].cumsum()
    return df


baseline_df = load("baseline")
ai_df = load("ai_driven")

if baseline_df.empty or ai_df.empty:
    st.warning("Waiting for data — run both `baseline/run_baseline.py` and `src/main.py` first.")
    st.stop()

col1, col2, col3 = st.columns(3)
baseline_total = baseline_df["electricity_total_wh"].sum()
ai_total = ai_df["electricity_total_wh"].sum()
pct_reduction = (baseline_total - ai_total) / baseline_total * 100 if baseline_total else 0

col1.metric("Baseline total energy (kWh)", f"{baseline_total / 1000:.1f}")
col2.metric("AI-driven total energy (kWh)", f"{ai_total / 1000:.1f}", f"{-pct_reduction:.1f}%")
col3.metric("Max |PMV| (AI-driven)", f"{ai_df['pmv_max_abs'].max():.2f}",
            help="Fanger PMV thermal comfort index; target is within +/-0.5")

st.subheader("Cumulative energy consumption")
fig_energy = go.Figure()
fig_energy.add_trace(go.Scatter(x=baseline_df.index, y=baseline_df["cum_energy_wh"] / 1000,
                                 name="Baseline (static schedule)"))
fig_energy.add_trace(go.Scatter(x=ai_df.index, y=ai_df["cum_energy_wh"] / 1000,
                                 name="AI-driven (closed loop)"))
fig_energy.update_layout(xaxis_title="Control interval", yaxis_title="Cumulative kWh")
st.plotly_chart(fig_energy, use_container_width=True)

st.subheader("Thermal comfort (PMV) over the run")
fig_comfort = go.Figure()
fig_comfort.add_trace(go.Scatter(x=ai_df.index, y=ai_df["pmv_mean"], name="AI-driven mean PMV"))
fig_comfort.add_hrect(y0=-0.5, y1=0.5, fillcolor="green", opacity=0.1, line_width=0,
                       annotation_text="comfort band")
fig_comfort.update_layout(xaxis_title="Control interval", yaxis_title="PMV")
st.plotly_chart(fig_comfort, use_container_width=True)

st.subheader("Pipeline errors / rejected proposals (AI-driven run)")
errors = fetch_events("ai_driven", TOPIC_ERRORS)
if errors:
    st.dataframe(pd.DataFrame(errors))
else:
    st.success("No errors logged for this run.")