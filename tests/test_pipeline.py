"""PDF generation, monitoring, AI output validation and an end-to-end run on the synthetic sample dataset."""
import datetime as dt
import json

import pytest

from ai.providers import DemoEngine, narrate
from ai.schemas import AssessmentSummary, ClaimExtractionList, parse_model
from modules.monitoring.monitor import check_document_expiry, check_reassessment
from modules.reporting.bundle import build_bundle, controls_csv, generate_pdf
from modules.vendor_management.service import ingest_document, run_assessment
from sample_data.generate_samples import DOCUMENTS, VENDORS, seed_sample_dataset


# ---------- AI validation ----------

def test_invalid_ai_json_is_rejected():
    with pytest.raises(ValueError):
        parse_model(AssessmentSummary, "not json at all")


def test_ai_output_missing_fields_is_rejected():
    with pytest.raises(ValueError):
        parse_model(AssessmentSummary, json.dumps({"executive_summary": "short"}))


def test_ai_output_with_code_fence_is_accepted():
    payload = {"executive_summary": "A sufficiently long executive summary for validation.",
               "key_observations": ["One observation"], "confidence": 0.5, "limitations": []}
    raw = "```json\n" + json.dumps(payload) + "\n```"
    assert parse_model(AssessmentSummary, raw).confidence == 0.5


def test_claim_extraction_schema_validates_structure():
    with pytest.raises(ValueError):
        parse_model(ClaimExtractionList, json.dumps({"claims": [{"topic": "x"}]}))


def test_demo_engine_is_labelled_as_demo():
    ctx = {"vendor_name": "V", "residual_category": "Low", "residual_score": 1.5, "inherent_score": 3.0,
           "control_effectiveness": "Effective", "evidence_reliability": 70, "evidence_reliability_label": "Medium",
           "open_findings": 0, "status_text": "two documents", "confidence": 0.6}
    result = narrate(DemoEngine(), ctx)
    assert "DEMO" in result.engine_label
    assert result.is_ai_generated is False


class _BrokenProvider:
    label = "Broken"

    def summarise(self, context):
        raise RuntimeError("network down")


def test_failed_provider_falls_back_to_labelled_demo():
    ctx = {"vendor_name": "V", "residual_category": "Low", "residual_score": 1.5, "inherent_score": 3.0,
           "control_effectiveness": "Effective", "evidence_reliability": 70, "evidence_reliability_label": "Medium",
           "open_findings": 0, "status_text": "two documents", "confidence": 0.6}
    result = narrate(_BrokenProvider(), ctx)
    assert "DEMO" in result.engine_label
    assert "unavailable" in result.note


# ---------- monitoring ----------

class _Doc:
    def __init__(self, name, exp):
        self.filename = name
        self.expiry_date = exp


def test_expired_and_expiring_documents_are_flagged(today):
    docs = [_Doc("expired.pdf", today - dt.timedelta(days=5)), _Doc("soon.pdf", today + dt.timedelta(days=20)),
            _Doc("fine.pdf", today + dt.timedelta(days=400))]
    alerts = check_document_expiry("V", docs, today)
    msgs = " ".join(a.message for a in alerts)
    assert "expired.pdf expired" in msgs and "soon.pdf expires" in msgs and "fine.pdf" not in msgs


def test_reassessment_overdue_for_critical_vendor(today):
    old = dt.datetime(2026, 1, 1)
    alert = check_reassessment("V", "Critical", old, today)
    assert alert is not None and alert.category == "reassessment"


def test_no_assessment_yet_is_flagged(today):
    assert check_reassessment("V", "Low", None, today).severity == "High"


# ---------- end to end on the synthetic dataset ----------

@pytest.fixture
def seeded(repo, settings, today, monkeypatch):
    # Generate the synthetic files into a temp folder so tests never write into the project tree.
    import sample_data.generate_samples as gs
    monkeypatch.setattr(gs, "DOC_DIR", settings.upload_dir.parent / "samples")
    summary = seed_sample_dataset(repo, settings)
    assert summary["vendors_created"] == len(VENDORS)
    assert summary["errors"] == []
    return summary


def _vendor_id(repo, key):
    name = next(v["name"] for v in VENDORS if v["key"] == key)
    return next(v.id for v in repo.list_vendors() if v.name == name)


def test_sample_dataset_creates_three_synthetic_vendors(repo, seeded):
    names = [v.name for v in repo.list_vendors()]
    assert len(names) == 3
    assert all("Synthetic" in n for n in names)
    assert all(v.is_synthetic for v in repo.list_vendors())


def test_sample_documents_are_ingested_for_every_vendor(repo, seeded):
    for key, docs in DOCUMENTS.items():
        assert len(repo.list_documents(_vendor_id(repo, key))) == len(docs)


def test_assessment_runs_and_saves_results(repo, settings, today, seeded):
    vid = _vendor_id(repo, "vendor_b")
    out = run_assessment(repo, vid, settings, today=today)
    latest = repo.latest_assessment(vid)
    assert latest is not None
    assert latest.residual_score <= latest.inherent_score
    assert out["narrative"].is_ai_generated is False  # demo provider in tests


def test_sample_scenarios_produce_expected_findings(repo, settings, today, seeded):
    kinds = {}
    for key in ("vendor_a", "vendor_b", "vendor_c"):
        vid = _vendor_id(repo, key)
        run_assessment(repo, vid, settings, today=today)
        kinds[key] = [(f.kind, f.title) for f in repo.list_findings(vid)]
    # Vendor A: MFA scope tension between questionnaire and access control policy
    assert any(k == "potential_inconsistency" and "MFA" in t for k, t in kinds["vendor_a"])
    # Vendor B: confirmed log retention conflict and an undisclosed cloud provider
    assert any(k == "confirmed_contradiction" for k, _ in kinds["vendor_b"])
    assert any(k == "fourth_party_undisclosed" for k, _ in kinds["vendor_b"])
    # Vendor C: encryption contradiction and certification scope mismatch
    assert any(k == "confirmed_contradiction" and "Encryption" in t or "Encryption" in t for k, t in kinds["vendor_c"])
    assert any("scope" in t.lower() for _, t in kinds["vendor_c"])


def test_pdf_report_is_generated_with_sources(repo, settings, today, seeded):
    vid = _vendor_id(repo, "vendor_a")
    run_assessment(repo, vid, settings, today=today)
    bundle = build_bundle(repo, vid)
    assert bundle is not None and bundle["sources"]
    path = generate_pdf(repo, vid, settings)
    data = path.read_bytes()
    assert data.startswith(b"%PDF")
    assert len(data) > 2000


def test_controls_csv_export_has_header(repo, settings, today, seeded):
    vid = _vendor_id(repo, "vendor_a")
    run_assessment(repo, vid, settings, today=today)
    text = controls_csv(repo, vid).decode("utf-8")
    assert text.splitlines()[0].startswith("control_id,framework")


def test_rejected_upload_does_not_persist(repo, settings):
    v = repo.create_vendor(name="Upload Test")
    with pytest.raises(Exception):
        ingest_document(repo, v.id, "malware.exe", b"MZ", settings)
    assert repo.list_documents(v.id) == []
