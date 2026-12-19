"""Continuous monitoring for the MVP.

Checks run each time the application loads (or when the user presses Refresh).
This is NOT live external vendor monitoring. No external integration exists in this version,
and nothing here contacts a vendor or a third-party data feed.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

REASSESS_DAYS = {"Critical": 180, "High": 365, "Medium": 365, "Low": 730}
EXPIRY_WARNING_DAYS = 60


@dataclass
class MonitorAlert:
    severity: str    # High / Medium / Low / Info
    category: str    # expiry / reassessment / change / new_risk
    vendor: str
    message: str


def check_document_expiry(vendor_name: str, documents, today: dt.date) -> list[MonitorAlert]:
    alerts = []
    for d in documents:
        if not d.expiry_date:
            continue
        days = (d.expiry_date - today).days
        if days < 0:
            alerts.append(MonitorAlert("High", "expiry", vendor_name,
                                       f"{d.filename} expired {-days} day(s) ago ({d.expiry_date.isoformat()})."))
        elif days <= EXPIRY_WARNING_DAYS:
            alerts.append(MonitorAlert("Medium", "expiry", vendor_name,
                                       f"{d.filename} expires in {days} day(s) ({d.expiry_date.isoformat()})."))
    return alerts


def check_reassessment(vendor_name: str, criticality: str, last_assessed: dt.datetime | None,
                       today: dt.date) -> MonitorAlert | None:
    interval = REASSESS_DAYS.get(criticality, 365)
    if last_assessed is None:
        return MonitorAlert("High", "reassessment", vendor_name, "No assessment has been recorded yet.")
    age = (today - last_assessed.date()).days
    if age > interval:
        sev = "High" if criticality in ("Critical", "High") else "Medium"
        return MonitorAlert(sev, "reassessment", vendor_name,
                            f"Reassessment overdue: last assessed {age} days ago (interval for {criticality} is {interval} days).")
    return None


def detect_changes(vendor_name: str, previous, latest) -> list[MonitorAlert]:
    """Compare two assessment records and report movement in risk and newly introduced risks."""
    if previous is None or latest is None:
        return []
    alerts = []
    delta = round(latest.residual_score - previous.residual_score, 2)
    if abs(delta) >= 0.5:
        direction = "increased" if delta > 0 else "decreased"
        sev = "High" if delta > 0 and latest.residual_category in ("High", "Critical") else "Info"
        alerts.append(MonitorAlert(sev, "change", vendor_name,
                                   f"Residual risk {direction} by {abs(delta):.2f} ({previous.residual_score:.2f} -> {latest.residual_score:.2f})."))
    if latest.residual_category != previous.residual_category:
        alerts.append(MonitorAlert("Medium", "change", vendor_name,
                                   f"Residual category changed from {previous.residual_category} to {latest.residual_category}."))
    return alerts


def new_risks(vendor_name: str, previous_titles: set[str], latest_titles: set[str]) -> list[MonitorAlert]:
    return [MonitorAlert("Medium", "new_risk", vendor_name, f"Newly introduced finding: {t}") for t in sorted(latest_titles - previous_titles)]


def run_checks(vendors, repo, today: dt.date) -> list[MonitorAlert]:
    """Run all monitoring checks across the vendor portfolio."""
    import json

    alerts: list[MonitorAlert] = []
    for v in vendors:
        docs = repo.list_documents(v.id)
        alerts += check_document_expiry(v.name, docs, today)
        history = repo.list_assessments(v.id)
        alerts_r = check_reassessment(v.name, v.criticality, history[-1].assessed_at if history else None, today)
        if alerts_r:
            alerts.append(alerts_r)
        if len(history) >= 2:
            alerts += detect_changes(v.name, history[-2], history[-1])
            prev_titles = set(json.loads(history[-2].results_json).get("finding_titles", []))
            latest_titles = set(json.loads(history[-1].results_json).get("finding_titles", []))
            alerts += new_risks(v.name, prev_titles, latest_titles)
    order = {"High": 0, "Medium": 1, "Low": 2, "Info": 3}
    return sorted(alerts, key=lambda a: order.get(a.severity, 9))
