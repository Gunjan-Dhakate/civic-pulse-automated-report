"""Automated anomaly detection, root-cause attribution, and HTML executive report builder."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import pandas as pd


def compute_weekly_anomalies(civic_db_path: Path, lookback_days: int = 14) -> dict:
    """Compare the latest 7-day window against the prior baseline in Civic Pulse SQLite DB."""
    if not civic_db_path.exists():
        raise FileNotFoundError(f"Civic Pulse DB not found at {civic_db_path}. Run 01-civic-pulse ETL first.")

    with sqlite3.connect(civic_db_path) as conn:
        df = pd.read_sql_query(
            """
            SELECT a.date_key, z.zone_name, z.corridor_type, z.road_length_km,
                   a.aqi, a.pm25, acc.accidents_count, acc.fatalities,
                   acc.visibility_km, acc.heavy_vehicle_share_pct, acc.primary_cause
            FROM fact_aqi_daily a
            JOIN fact_accidents_daily acc ON a.zone_id = acc.zone_id AND a.date_key = acc.date_key
            JOIN dim_zone z ON a.zone_id = z.zone_id
            ORDER BY a.date_key ASC
            """,
            conn,
        )

    df["date"] = pd.to_datetime(df["date_key"])
    max_date = df["date"].max()
    recent_start = max_date - pd.Timedelta(days=6)
    baseline_start = recent_start - pd.Timedelta(days=lookback_days)

    recent = df[df["date"] >= recent_start]
    baseline = df[(df["date"] >= baseline_start) & (df["date"] < recent_start)]

    zone_recent = recent.groupby(["zone_name", "corridor_type"], as_index=False).agg(
        recent_aqi=("aqi", "mean"),
        recent_accidents=("accidents_count", "sum"),
        recent_fatalities=("fatalities", "sum"),
        recent_visibility=("visibility_km", "mean"),
        recent_heavy_pct=("heavy_vehicle_share_pct", "mean"),
    )
    zone_base = baseline.groupby("zone_name", as_index=False).agg(
        base_aqi=("aqi", "mean"),
        base_accidents_weekly=("accidents_count", lambda s: s.sum() / max(1.0, lookback_days / 7.0)),
    )

    merged = zone_recent.merge(zone_base, on="zone_name", how="left")
    merged["aqi_wow_pct"] = ((merged["recent_aqi"] - merged["base_aqi"]) / merged["base_aqi"].clip(lower=1.0) * 100.0).round(1)
    merged["acc_wow_pct"] = (
        (merged["recent_accidents"] - merged["base_accidents_weekly"]) / merged["base_accidents_weekly"].clip(lower=1.0) * 100.0
    ).round(1)
    merged["severity_index"] = (merged["recent_aqi"] * 0.4 + merged["recent_accidents"] * 5.0).round(2)
    merged = merged.sort_values("severity_index", ascending=False)

    top_causes = recent["primary_cause"].value_counts().head(3).to_dict()
    flagged_zones = merged[(merged["recent_aqi"] >= 160) | (merged["aqi_wow_pct"] >= 12.0)]

    return {
        "report_window": f"{recent_start.strftime('%Y-%m-%d')} to {max_date.strftime('%Y-%m-%d')}",
        "city_avg_aqi": round(float(recent["aqi"].mean()), 1),
        "baseline_avg_aqi": round(float(baseline["aqi"].mean()), 1),
        "city_total_accidents": int(recent["accidents_count"].sum()),
        "city_total_fatalities": int(recent["fatalities"].sum()),
        "flagged_alert_zones": flagged_zones["zone_name"].tolist(),
        "top_causes": top_causes,
        "zone_breakdown": merged.round(2).to_dict(orient="records"),
    }


def generate_ai_summary(metrics: dict) -> tuple[str, str]:
    """Generate executive summary via Groq LLaMA 3.1 when configured, else deterministic template."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if api_key:
        try:
            from groq import Groq

            client = Groq(api_key=api_key)
            resp = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                temperature=0.2,
                messages=[
                    {"role": "system", "content": "Write a concise 4-bullet executive briefing for Pune civic traffic & pollution officers."},
                    {"role": "user", "content": json.dumps(metrics)},
                ],
            )
            return resp.choices[0].message.content.strip(), "groq-llama-3.1"
        except Exception:
            pass

    top = metrics["zone_breakdown"][0]
    flagged = ", ".join(metrics["flagged_alert_zones"][:3]) or top["zone_name"]
    causes = ", ".join(f"{k} ({v} days)" for k, v in metrics["top_causes"].items())
    summary = (
        f"Weekly Pune Civic Pulse Briefing ({metrics['report_window']}): "
        f"Citywide average AQI is {metrics['city_avg_aqi']} (baseline {metrics['baseline_avg_aqi']}) "
        f"with {metrics['city_total_accidents']} recorded road accidents and {metrics['city_total_fatalities']} fatalities. "
        f"Priority intervention zones are {flagged}, led by {top['zone_name']} "
        f"(Avg AQI {top['recent_aqi']}, {int(top['recent_accidents'])} accidents, visibility {top['recent_visibility']} km, "
        f"heavy vehicle share {top['recent_heavy_pct']}%). "
        f"Dominant incident drivers this week: {causes}. "
        f"Recommended action: deploy night freight speed-calming and dust suppression along {top['zone_name']} and adjacent bypass corridors."
    )
    return summary, "deterministic-template"


def build_weekly_report(project_root: Path, civic_db_path: Path | None = None) -> dict:
    db_path = civic_db_path or (project_root.parent / "01-civic-pulse" / "data" / "civic_pulse.db")
    metrics = compute_weekly_anomalies(db_path)
    summary_text, mode = generate_ai_summary(metrics)

    rows_html = ""
    for z in metrics["zone_breakdown"]:
        rows_html += (
            f"<tr><td><b>{z['zone_name']}</b></td><td>{z['recent_aqi']}</td>"
            f"<td>{z['aqi_wow_pct']:+.1f}%</td><td>{int(z['recent_accidents'])}</td>"
            f"<td>{z['acc_wow_pct']:+.1f}%</td><td>{z['recent_visibility']} km</td>"
            f"<td>{z['recent_heavy_pct']}%</td></tr>\n"
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Civic Pulse Weekly Briefing</title>
<style>
  body {{ font-family: Arial, sans-serif; color: #1e293b; background: #f8fafc; padding: 24px; }}
  .box {{ max-width: 820px; margin: 0 auto; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 24px; }}
  h2 {{ color: #0f172a; margin-top: 0; }}
  .summary {{ background: #eff6ff; border-left: 4px solid #0284c7; padding: 14px; margin: 16px 0; line-height: 1.5; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 14px; }}
  th, td {{ border-bottom: 1px solid #e2e8f0; padding: 8px; text-align: left; }}
  th {{ background: #f1f5f9; }}
</style>
</head>
<body>
<div class="box">
  <h2>Civic Pulse — Automated Weekly Pune Risk Briefing</h2>
  <p><b>Reporting Window:</b> {metrics['report_window']} | <b>City Avg AQI:</b> {metrics['city_avg_aqi']} | <b>Accidents:</b> {metrics['city_total_accidents']}</p>
  <div class="summary"><b>Executive Summary ({mode}):</b><br>{summary_text}</div>
  <table>
    <thead><tr><th>Zone</th><th>Avg AQI</th><th>AQI WoW</th><th>Accidents</th><th>Acc WoW</th><th>Visibility</th><th>Heavy Veh %</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
</div>
</body>
</html>
"""
    reports_dir = project_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    html_path = reports_dir / "weekly_civic_pulse_report.html"
    json_path = reports_dir / "weekly_civic_pulse_metrics.json"
    html_path.write_text(html, encoding="utf-8")
    payload = {"metrics": metrics, "executive_summary": summary_text, "summary_mode": mode, "report_html_path": str(html_path)}
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    out = build_weekly_report(root)
    print(json.dumps(out, indent=2))
