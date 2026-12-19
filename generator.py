"""Vendor-specific follow-up questions, generated from assessment results and findings.

Each question carries: question, related control, reason, priority and expected evidence.
Response status (Pending / Received / Resolved) is managed in the repository.
"""
from __future__ import annotations

from dataclasses import dataclass

from frameworks.controls import get_control
from modules.evidence_analysis.evidence import (
    STATUS_CONFLICT, STATUS_INSUFFICIENT, STATUS_OUTDATED, STATUS_PARTIAL, STATUS_UNSUPPORTED,
)

PRIORITY_RANK = {"High": 0, "Medium": 1, "Low": 2}


@dataclass
class FollowUpQuestion:
    question: str
    related_control: str
    reason: str
    priority: str
    expected_evidence: str


def generate_questions(vendor_criticality: str, evidence_results, findings, fourth_party_flags,
                       expired_docs: list[str]) -> list[FollowUpQuestion]:
    high_impact = vendor_criticality in ("Critical", "High")
    items: list[FollowUpQuestion] = []

    for r in evidence_results:
        if r.status == "Verified support":
            continue
        control = get_control(r.control_id)
        if r.status in (STATUS_CONFLICT, STATUS_UNSUPPORTED):
            priority = "High" if high_impact else "Medium"
        elif r.status in (STATUS_OUTDATED, STATUS_INSUFFICIENT, STATUS_PARTIAL):
            priority = "High" if (high_impact and r.status == STATUS_INSUFFICIENT) else "Medium"
        else:
            priority = "Low"
        q = control.assessment_questions[0]
        reason = f"Status is '{r.status}'. " + (r.missing_information[0] if r.missing_information else "")
        items.append(FollowUpQuestion(q, r.control_id, reason.strip(), priority, "; ".join(control.expected_evidence)))

    for f in findings:
        if not f.clarification_question:
            continue
        items.append(FollowUpQuestion(
            f.clarification_question, (f.control_ids or [""])[0],
            f"{f.title} ({f.kind.replace('_', ' ')}).", "High" if f.severity == "High" else "Medium",
            "Written confirmation and the relevant configuration or policy extract",
        ))

    for flag in fourth_party_flags:
        if flag.kind in ("undisclosed", "critical_dependency", "missing_security_info", "incomplete_disclosure"):
            items.append(FollowUpQuestion(
                f"Please confirm the security assurance and data location details for {flag.subject}.",
                "Art.28" if flag.kind != "missing_security_info" else "A.5.19",
                flag.detail,
                "High" if flag.severity == "High" else "Medium" if flag.severity == "Medium" else "Low",
                "Current subprocessor register with hosting locations, data categories and assurance reports",
            ))

    for name in expired_docs:
        items.append(FollowUpQuestion(
            f"Please provide a current version of {name}, as the submitted copy has expired.",
            "", "Document expiry detected during intake.", "High" if high_impact else "Medium",
            "Renewed or re-issued document with a new validity date",
        ))

    # De-duplicate by question text and sort by priority.
    seen, unique = set(), []
    for it in sorted(items, key=lambda i: PRIORITY_RANK.get(i.priority, 9)):
        if it.question not in seen:
            seen.add(it.question)
            unique.append(it)
    return unique
