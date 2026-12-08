"""Interactive Streamlit Viewer for Civic Pulse Weekly Automated Briefing."""

from pathlib import Path
import sys
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from report_generator import build_weekly_report

st.set_page_config(page_title="Civic Pulse Weekly Briefing", layout="wide")
st.title("Civic Pulse — Automated Weekly Pune Risk Briefing")

if st.button("Regenerate Weekly Briefing Now", type="primary") or not (ROOT / "reports" / "weekly_civic_pulse_metrics.json").exists():
    payload = build_weekly_report(ROOT)
else:
    import json
    payload = json.loads((ROOT / "reports" / "weekly_civic_pulse_metrics.json").read_text(encoding="utf-8"))

m = payload["metrics"]
c1, c2, c3 = st.columns(3)
c1.metric("Reporting Window", m["report_window"])
c2.metric("City Avg AQI", m["city_avg_aqi"], delta=f"vs {m['baseline_avg_aqi']} baseline")
c3.metric("Weekly Accidents", m["city_total_accidents"])

st.info(payload["executive_summary"])
st.subheader("Zone Week-over-Week Breakdown")
st.dataframe(pd.DataFrame(m["zone_breakdown"]), use_container_width=True)
