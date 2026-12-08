from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import generate_report, health


def test_civic_pulse_automated_report_endpoint():
    h_body = health()
    assert h_body["civic_pulse_db_connected"] is True

    data = generate_report()
    assert "Pune" in data["executive_summary"]
    assert "<table" in data["email_html_body"]
    assert (ROOT / "reports" / "weekly_civic_pulse_report.html").exists()
