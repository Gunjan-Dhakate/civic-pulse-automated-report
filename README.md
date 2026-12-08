# Civic Pulse — Automated Weekly Report & n8n Executive Briefing

**Target Roles:** Data Analyst, Business Analyst, AI Automation Engineer  
**Purpose:** Extends **Project 1 (Civic Pulse)** into an automated weekly intelligence workflow: ingests latest Pune AQI & accident records, computes z-score anomalies and WoW deltas, generates an AI-written executive summary, and dispatches an HTML briefing email via n8n + FastAPI.

## Architecture
```
Weekly AQI & Accident Delta ──▶ n8n Cron Trigger ──▶ FastAPI /webhook/generate-report
                                                           │
    HTML Email Dispatch ◀── AI Executive Summary ◀── Python Anomaly & Root-Cause Engine
```

## Quickstart
```bash
pip install -r requirements.txt
python src/report_generator.py
uvicorn app.main:app --reload
pytest
```
