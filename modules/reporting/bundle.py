"""Assembles everything a report needs from the repository, so the PDF builder stays pure."""
from __future__ import annotations

import json
from pathlib import Path

from config.settings import Settings
from database.repository import Repository
from modules.reporting.report import assessment_csv, build_pdf_report

DISCLAIMER = (
    "VERA produces decision-support analysis from the documents supplied. It does not verify certificates "
    "externally, does not confirm that controls operate effectively, and does not replace human assessment. "
    "All sample organisations and documents are fictional."
)


def build_bundle(repo: Repository, vendor_id: int) -> dict | None:
    vendor = repo.get_vendor(vendor_id)
    latest = repo.latest_assessment(vendor_id)
    if vendor is None or latest is None:
        return None
    results = json.loads(latest.results_json)
    breakdown = json.loads(latest.breakdown_json)
    docs = repo.list_documents(vendor_id)
    decisions = [
        {"timestamp": a.timestamp.strftime("%Y-%m-%d %H:%M"), "action": a.action, "detail": a.detail}
        for a in repo.list_audit(500) if a.vendor_id == vendor_id and a.action.startswith("assessor_")
    ]
    return {
        "vendor": {
            "name": vendor.name, "industry": vendor.industry, "service_description": vendor.service_description,
            "criticality": vendor.criticality, "data_access_level": vendor.data_access_level,
            "processes_personal_data": "Yes" if vendor.processes_personal_data else "No",
            "processes_financial_data": "Yes" if vendor.processes_financial_data else "No",
            "processes_confidential_data": "Yes" if vendor.processes_confidential_data else "No",
            "country": vendor.country, "cloud_provider": vendor.cloud_provider, "business_owner": vendor.business_owner,
        },
        "assessment": {
            "assessed_at": latest.assessed_at.strftime("%Y-%m-%d %H:%M"),
            "inherent_score": latest.inherent_score, "inherent_category": latest.inherent_category,
            "control_effectiveness": latest.control_effectiveness, "residual_score": latest.residual_score,
            "residual_category": latest.residual_category, "evidence_reliability": latest.evidence_reliability,
            "evidence_reliability_label": latest.evidence_reliability_label, "confidence": latest.confidence,
            "steps": breakdown.get("steps", []),
        },
        "controls": results.get("controls", []),
        "findings": [{"kind": f.kind.replace("_", " "), "severity": f.severity, "title": f.title,
                      "source_a": f.source_a, "source_b": f.source_b,
                      "clarification_question": f.clarification_question}
                     for f in repo.list_findings(vendor_id)],
        "subprocessors": [{"name": s.name, "service_provided": s.service_provided[:80], "hosting_country": s.hosting_country,
                           "criticality": s.criticality, "parent_vendor": s.parent_vendor, "source_ref": s.source_ref}
                          for s in repo.list_subprocessors(vendor_id)],
        "questions": [{"question": q.question, "priority": q.priority, "expected_evidence": q.expected_evidence}
                      for q in repo.list_questionnaire(vendor_id) if q.status != "Resolved"],
        "decisions": decisions,
        "sources": [{"filename": d.filename, "doc_type": d.doc_type,
                     "publication_date": d.publication_date.isoformat() if d.publication_date else None,
                     "expiry_date": d.expiry_date.isoformat() if d.expiry_date else None,
                     "refs": f"{d.page_count} page(s)" if d.page_count else "text sections"} for d in docs],
        "ai": results.get("ai", {"engine_label": latest.engine_label, "executive_summary": "", "key_observations": []}),
        "disclaimer": DISCLAIMER,
    }


def generate_pdf(repo: Repository, vendor_id: int, settings: Settings) -> Path | None:
    bundle = build_bundle(repo, vendor_id)
    if bundle is None:
        return None
    safe = "".join(ch if ch.isalnum() else "_" for ch in bundle["vendor"]["name"])[:60]
    path = Path(settings.report_dir) / f"VERA_{safe}_{bundle['assessment']['assessed_at'][:10]}.pdf"
    build_pdf_report(path, bundle)
    repo.log_action("report_generated", vendor_id, path.name)
    return path


def controls_csv(repo: Repository, vendor_id: int) -> bytes:
    latest = repo.latest_assessment(vendor_id)
    if latest is None:
        return b""
    rows = []
    for c in json.loads(latest.results_json).get("controls", []):
        rows.append({
            "control_id": c["control_id"], "framework": c["framework"], "control_name": c["control_name"],
            "status": c["status"], "quality_score": c["quality_score"],
            "completeness": c["dimensions"]["completeness"], "recency": c["dimensions"]["recency"],
            "relevance": c["dimensions"]["relevance"], "scope_alignment": c["dimensions"]["scope_alignment"],
            "traceability": c["dimensions"]["traceability"], "confidence": c["confidence"],
            "missing_information": " | ".join(c["missing_information"]),
            "references": "; ".join(f"{r['document']} {r['reference']}" for r in c["supporting_references"]),
        })
    return assessment_csv(rows)
