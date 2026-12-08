"""FastAPI webhook endpoint triggered by n8n to generate and return the weekly Civic Pulse briefing."""

from __future__ import annotations

from pathlib import Path
import sys
from fastapi import FastAPI, HTTPException

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from report_generator import build_weekly_report

app = FastAPI(title="Civic Pulse Automated Report API", version="1.0.0")


@app.get("/health")
def health():
    db_exists = (ROOT.parent / "01-civic-pulse" / "data" / "civic_pulse.db").exists()
    return {"status": "ok", "civic_pulse_db_connected": db_exists}


@app.post("/webhook/generate-report")
def generate_report():
    try:
        result = build_weekly_report(ROOT)
        html_body = Path(result["report_html_path"]).read_text(encoding="utf-8")
        return {
            "report_window": result["metrics"]["report_window"],
            "flagged_alert_zones": result["metrics"]["flagged_alert_zones"],
            "executive_summary": result["executive_summary"],
            "summary_mode": result["summary_mode"],
            "email_subject": f"[Civic Pulse Weekly] Pune Risk Briefing ({result['metrics']['report_window']})",
            "email_html_body": html_body,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
