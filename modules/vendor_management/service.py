"""Application services: document intake and the end-to-end assessment pipeline.

UI code calls these functions; they coordinate the repository and the analysis modules.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
from pathlib import Path

from providers import DemoEngine, narrate
from config.settings import Settings, get_settings
from database.repository import Repository
from frameworks.controls import list_controls
from modules.contradiction_detection.detector import contradicted_claim_topics, detect_contradictions
from modules.evidence_analysis.evidence import (
    ClaimRef, DocRef, EvidenceEvaluator, detect_retention_conflicts,
)
from modules.document_intelligence.extractor import DocumentError, extract_document, safe_filename, validate_upload
from modules.fourth_party_risk.analysis import analyse as analyse_fourth_party
from generator import generate_questions
from modules.risk_engine.calculator import VendorRiskInput, calculate

log = logging.getLogger(__name__)


# ---------- intake ----------

def ingest_document(repo: Repository, vendor_id: int, filename: str, data: bytes,
                    settings: Settings | None = None) -> dict:
    s = settings or get_settings()
    ext = validate_upload(filename, data, s.max_upload_bytes)  # raises DocumentError
    extracted = extract_document(filename, data)
    vendor_dir = Path(s.upload_dir) / str(vendor_id)
    vendor_dir.mkdir(parents=True, exist_ok=True)
    stored = vendor_dir / f"{extracted.sha256[:12]}_{safe_filename(filename)}"
    stored.write_bytes(data)

    meta = {
        "filename": extracted.filename,
        "stored_path": str(stored),
        "doc_type": extracted.doc_type,
        "title": extracted.title,
        "sha256": extracted.sha256,
        "page_count": extracted.page_count,
        "publication_date": extracted.publication_date,
        "expiry_date": extracted.expiry_date,
        "reporting_period": extracted.reporting_period,
    }
    claims = [{"control_id": "", "topic": c.topic, "statement": c.statement, "source_ref": c.source_ref,
               "scope": ""} for c in extracted.claims]
    doc = repo.add_document(vendor_id, meta, extracted.sections, claims)

    if extracted.subprocessor_rows:
        existing = repo.list_subprocessors(vendor_id)
        merged = {r.name.lower(): {
            "name": r.name, "service_provided": r.service_provided, "data_handled": r.data_handled,
            "hosting_country": r.hosting_country, "criticality": r.criticality, "parent_vendor": r.parent_vendor,
            "security_info_provided": r.security_info_provided, "disclosed_in_document": r.disclosed_in_document,
            "source_ref": r.source_ref} for r in existing}
        for row in extracted.subprocessor_rows:
            merged.setdefault(row["name"].lower(), row)
        repo.replace_subprocessors(vendor_id, list(merged.values()))

    return {"document_id": doc.id, "doc_type": doc.doc_type, "claims": len(extracted.claims),
            "subprocessors": len(extracted.subprocessor_rows), "warnings": extracted.warnings,
            "fields": extracted.extraction_fields}


# ---------- assessment pipeline ----------

SCOPE_RE = re.compile(r"scope[^\n]{0,20}[:\-]?\s*([^\n]{10,300})", re.I)


def _doc_refs(repo: Repository, vendor_id: int) -> tuple[list[DocRef], list[ClaimRef]]:
    docs, claim_refs = [], []
    for d in repo.list_documents(vendor_id):
        sections = repo.get_document_sections(d.id)
        scope_text = ""
        for sec in sections:
            m = SCOPE_RE.search(sec.text)
            if m:
                scope_text = m.group(1)
                break
        docs.append(DocRef(
            document_id=d.id, filename=d.filename, doc_type=d.doc_type, title=d.title,
            publication_date=d.publication_date, expiry_date=d.expiry_date,
            has_scope_text=bool(scope_text), scope_text=scope_text,
            page_refs=[s.ref for s in sections][:3],
        ))
    for c in repo.list_claims(vendor_id):
        claim_refs.append(ClaimRef(document_id=c.document_id, filename=_doc_name(docs, c.document_id),
                                   topic=c.topic, statement=c.statement, source_ref=c.source_ref))
    return docs, claim_refs


def _doc_name(docs: list[DocRef], doc_id: int) -> str:
    for d in docs:
        if d.document_id == doc_id:
            return d.filename
    return "unknown"


def run_assessment(repo: Repository, vendor_id: int, settings: Settings | None = None,
                   today: dt.date | None = None, provider=None) -> dict:
    s = settings or get_settings()
    today = today or dt.date.today()
    vendor = repo.get_vendor(vendor_id)
    if vendor is None:
        raise ValueError("Vendor not found")

    docs, claim_refs = _doc_refs(repo, vendor_id)
    findings = detect_contradictions(claim_refs)  # includes log-retention and notification-timeline conflicts
    contradicted = contradicted_claim_topics(findings)

    evaluator = EvidenceEvaluator(today)
    results = evaluator.evaluate(vendor.service_description, docs, claim_refs, contradicted)

    subs = repo.list_subprocessors(vendor_id)
    sub_dicts = [{
        "name": x.name, "service_provided": x.service_provided, "data_handled": x.data_handled,
        "hosting_country": x.hosting_country, "criticality": x.criticality, "parent_vendor": x.parent_vendor,
        "security_info_provided": x.security_info_provided, "disclosed_in_document": x.disclosed_in_document,
        "source_ref": x.source_ref} for x in subs]
    fp = analyse_fourth_party(vendor.name, vendor.cloud_provider, sub_dicts)

    expired = [d.filename for d in repo.list_documents(vendor_id) if d.expiry_date and d.expiry_date < today]
    risk_input = VendorRiskInput(
        criticality=vendor.criticality, data_access_level=vendor.data_access_level,
        processes_personal_data=vendor.processes_personal_data,
        processes_financial_data=vendor.processes_financial_data,
        processes_confidential_data=vendor.processes_confidential_data,
        country=vendor.country, subprocessor_count=len(sub_dicts),
        critical_subprocessor_count=sum(1 for x in sub_dicts if x["criticality"] in ("Critical", "High")),
        cloud_provider=vendor.cloud_provider,
    )
    statuses = {r.control_id: r.status for r in results}
    quality = [r.quality_score for r in results if r.claim_count or r.status != "Insufficient information"]
    confidence = round(sum(r.confidence for r in results) / len(results), 2)
    risk = calculate(risk_input, statuses, quality, confidence)

    # Findings: contradictions, evidence gaps and fourth-party flags
    finding_rows = [{"kind": f.kind, "severity": f.severity, "title": f.title, "detail": f.detail,
                     "source_a": f.source_a, "source_b": f.source_b,
                     "clarification_question": f.clarification_question} for f in findings]
    scoped = [r for r in results if r.scope_issue]
    if scoped:
        finding_rows.append({"kind": "evidence_gap", "severity": "High" if vendor.criticality in ("Critical", "High") else "Medium",
                             "title": "Certification scope does not appear to cover the vendor service",
                             "detail": f"{len(scoped)} control(s) are tested against a certificate whose stated scope does not mention the vendor service. " + scoped[0].explanation,
                             "source_a": "", "source_b": "",
                             "clarification_question": "Please provide the certificate scope statement and confirm whether the service described in the register is inside the certified scope."})
    for r in results:
        if r.status in ("Unsupported", "Conflicting evidence", "Outdated evidence", "Insufficient information"):
            sev = "High" if vendor.criticality in ("Critical", "High") and r.status != "Outdated evidence" else "Medium"
            finding_rows.append({"kind": "evidence_gap", "severity": sev,
                                 "title": f"{r.control_id} {r.control_name}: {r.status}",
                                 "detail": r.explanation, "source_a": "", "source_b": "",
                                 "clarification_question": next(
                                     (q for q in _control_questions(r.control_id)), "")})
    for flag in fp.flags:
        finding_rows.append({"kind": f"fourth_party_{flag.kind}", "severity": flag.severity,
                             "title": f"{flag.subject}: {flag.kind.replace('_', ' ')}", "detail": flag.detail,
                             "source_a": "", "source_b": "", "clarification_question": ""})
    repo.replace_findings(vendor_id, finding_rows)

    questions = generate_questions(vendor.criticality, results, findings, fp.flags, expired)
    repo.replace_questionnaire(vendor_id, [{
        "question": q.question, "related_control": q.related_control, "reason": q.reason,
        "priority": q.priority, "expected_evidence": q.expected_evidence} for q in questions])

    status_counts: dict[str, int] = {}
    for r in results:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1
    open_titles = [f["title"] for f in finding_rows]
    ctx_fields = {
        "vendor_name": vendor.name, "criticality": vendor.criticality,
        "residual_score": risk.residual_score, "residual_category": risk.residual_category,
        "inherent_score": risk.inherent_score, "inherent_category": risk.inherent_category,
        "control_effectiveness": risk.control_effectiveness,
        "evidence_reliability": risk.evidence_reliability, "evidence_reliability_label": risk.evidence_reliability_label,
        "status_counts": json.dumps(status_counts), "findings": json.dumps(open_titles[:12]),
        "fourth_party_flags": json.dumps([f.detail for f in fp.flags][:8]),
    }
    context = {"prompt_fields": ctx_fields, "residual_category": risk.residual_category,
               "residual_score": risk.residual_score, "inherent_score": risk.inherent_score,
               "control_effectiveness": risk.control_effectiveness, "evidence_reliability": risk.evidence_reliability,
               "evidence_reliability_label": risk.evidence_reliability_label, "open_findings": len(finding_rows),
               "vendor_name": vendor.name, "confidence": confidence,
               "status_text": f"{len(docs)} submitted document(s) and {len(claim_refs)} extracted claim(s)"}
    narrative = narrate(provider or DemoEngine(), context)

    breakdown = risk.to_dict()
    results_payload = {
        "controls": [r.__dict__ | {"supporting_references": r.supporting_references} for r in results],
        "finding_titles": open_titles,
        "status_counts": status_counts,
        "ai": {
            "engine_label": narrative.engine_label, "is_ai_generated": narrative.is_ai_generated,
            "note": narrative.note, "executive_summary": narrative.summary.executive_summary,
            "key_observations": narrative.summary.key_observations, "limitations": narrative.summary.limitations,
        },
        "assessment_date": today.isoformat(),
    }
    assessment = repo.save_assessment(
        vendor_id,
        values={
            "inherent_score": risk.inherent_score, "inherent_category": risk.inherent_category,
            "control_effectiveness": risk.control_effectiveness, "residual_score": risk.residual_score,
            "residual_category": risk.residual_category, "evidence_reliability": risk.evidence_reliability,
            "evidence_reliability_label": risk.evidence_reliability_label, "confidence": risk.confidence,
            "engine_label": narrative.engine_label,
        },
        breakdown=breakdown, results=results_payload,
    )
    return {"assessment": assessment, "risk": risk, "results": results, "findings": finding_rows,
            "fourth_party": fp, "questions": questions, "narrative": narrative, "docs": docs, "claims": claim_refs}


def _control_questions(control_id: str) -> list[str]:
    for c in list_controls():
        if c.control_id == control_id:
            return [c.assessment_questions[0]]
    return []
