"""
AegisAI — Incident Reporting Module Alias.

Redirects to app.modules.incident.pdf_report for backwards and cross-module compatibility.
"""

from app.modules.incident.pdf_report import (
    IncidentReportGenerator,
    generate_incident_ics_pdf,
    generate_incident_report_pdf,
)

__all__ = [
    "IncidentReportGenerator",
    "generate_incident_ics_pdf",
    "generate_incident_report_pdf",
]
