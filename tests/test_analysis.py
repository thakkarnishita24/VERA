"""Evidence scoring, contradiction detection, risk calculation, control mapping and questionnaire generation."""
import datetime as dt

from frameworks.controls import CONTROLS, get_control, list_controls
from modules.contradiction_detection.detector import KIND_CONFIRMED, KIND_POTENTIAL, detect_contradictions
from modules.evidence_analysis.evidence import (
    STATUS_INSUFFICIENT, STATUS_OUTDATED, STATUS_PARTIAL, STATUS_VERIFIED, ClaimRef, DocRef, EvidenceEvaluator,
)
from modules.risk_engine.calculator import VendorRiskInput, calculate


# ---------- control library ----------

def test_control_library_has_at_least_30_unique_controls():
    assert len(CONTROLS) >= 30
    ids = [c.control_id for c in CONTROLS]
    assert len(ids) == len(set(ids))


def test_control_library_covers_all_required_frameworks():
    frameworks = {c.framework for c in CONTROLS}
    assert {"ISO/IEC 27001:2022", "NIST CSF 2.0", "SOC 2 TSC", "GDPR", "India DPDP Act 2023"} <= frameworks


def test_every_control_has_required_fields():
    for c in list_controls():
        assert c.name and c.description
        assert c.assessment_questions and c.expected_evidence
        assert c.risk_category


def test_get_control_unknown_raises():
    import pytest
    with pytest.raises(KeyError):
        get_control("ZZ.999")


# ---------- evidence intelligence ----------

def _doc(doc_id, name, doc_type, pub=None, exp=None, scope=""):
    return DocRef(document_id=doc_id, filename=name, doc_type=doc_type, title=name,
                  publication_date=pub, expiry_date=exp, has_scope_text=bool(scope), scope_text=scope,
                  page_refs=["Page 1"])


def _claim(doc_id, name, topic, statement, ref="Section 1"):
    return ClaimRef(document_id=doc_id, filename=name, topic=topic, statement=statement, source_ref=ref)


def test_iso_certificate_alone_never_verifies_a_control(today):
    docs = [_doc(1, "iso.pdf", "ISO Certificate", pub=dt.date(2026, 2, 1), exp=dt.date(2027, 2, 1),
                 scope="cloud hosting services")]
    results = EvidenceEvaluator(today).evaluate("cloud hosting services", docs, [])
    assert all(r.status != STATUS_VERIFIED for r in results)


def test_expired_evidence_is_outdated(today):
    docs = [_doc(1, "bcp.txt", "Business Continuity Policy", pub=dt.date(2025, 6, 1), exp=dt.date(2026, 6, 30))]
    claims = [_claim(1, "bcp.txt", "Business continuity", "RTO 8 hours and RPO 4 hours.")]
    results = EvidenceEvaluator(today).evaluate("HR platform", docs, claims)
    bc = [r for r in results if r.control_id == "A.5.30"][0]
    assert bc.status == STATUS_OUTDATED


def test_no_evidence_is_insufficient(today):
    results = EvidenceEvaluator(today).evaluate("anything", [], [])
    assert all(r.status == STATUS_INSUFFICIENT for r in results)


def test_scope_mismatch_is_detected(today):
    docs = [_doc(1, "iso.pdf", "ISO Certificate", pub=dt.date(2026, 1, 20), exp=dt.date(2027, 1, 19),
                 scope="corporate it helpdesk and office operations")]
    results = EvidenceEvaluator(today).evaluate("card payment processing and settlement", docs, [])
    assert any(r.scope_issue for r in results)


def test_dimensions_are_bounded_and_quality_in_range(today):
    docs = [_doc(1, "policy.txt", "Access Control Policy", pub=dt.date(2026, 5, 1))]
    claims = [_claim(1, "policy.txt", "MFA", "Multi-factor authentication is required for remote access only.")]
    for r in EvidenceEvaluator(today).evaluate("hosting", docs, claims):
        assert 0 <= r.quality_score <= 100
        assert all(0 <= v <= 5 for v in r.dimensions.values())


def test_partial_status_for_single_policy_with_claim(today):
    docs = [_doc(1, "policy.txt", "Access Control Policy", pub=dt.date(2026, 5, 1))]
    claims = [_claim(1, "policy.txt", "MFA", "Multi-factor authentication is required for remote access only.")]
    results = EvidenceEvaluator(today).evaluate("hosting", docs, claims)
    mfa = [r for r in results if r.control_id == "A.8.5"][0]
    assert mfa.status == STATUS_PARTIAL


# ---------- contradiction detection ----------

def test_mfa_scope_difference_is_potential_inconsistency_not_contradiction():
    claims = [
        _claim(1, "questionnaire.txt", "MFA", "Multi-factor authentication is enforced for all privileged accounts."),
        _claim(2, "access_policy.txt", "MFA", "Multi-factor authentication is required for remote access only."),
    ]
    findings = detect_contradictions(claims)
    assert len(findings) == 1
    assert findings[0].kind == KIND_POTENTIAL
    assert findings[0].clarification_question


def test_different_scopes_alone_are_not_labelled_contradictions():
    claims = [
        _claim(1, "a.txt", "MFA", "Multi-factor authentication is enforced for all staff accounts."),
        _claim(2, "b.txt", "MFA", "Multi-factor authentication is required for remote access only.", ref="Section 2"),
    ]
    kinds = {f.kind for f in detect_contradictions(claims)}
    assert KIND_CONFIRMED not in kinds


def test_encryption_opposition_is_confirmed_contradiction():
    claims = [
        _claim(1, "q.txt", "Encryption", "All cardholder data is encrypted at rest with AES-256."),
        _claim(2, "policy.txt", "Encryption", "Data at rest encryption is optional for legacy archive storage."),
    ]
    findings = detect_contradictions(claims)
    assert any(f.kind == KIND_CONFIRMED and f.topic == "Encryption" for f in findings)


def test_retention_conflict_is_confirmed():
    claims = [
        _claim(1, "q.txt", "Logging", "Logs are retained for 90 days."),
        _claim(2, "policy.txt", "Logging", "Audit logs are retained for 365 days."),
    ]
    findings = detect_contradictions(claims)
    assert any(f.kind == KIND_CONFIRMED and "retention" in f.title.lower() for f in findings)


def test_notification_timeline_difference_is_potential():
    claims = [
        _claim(1, "q.txt", "Incident response", "Customers are notified of incidents within 24 hours."),
        _claim(2, "ir.txt", "Incident response", "Customer breach notification within 72 hours of confirmation."),
    ]
    findings = detect_contradictions(claims)
    assert any(f.kind == KIND_POTENTIAL and f.topic == "Incident response" for f in findings)


# ---------- risk engine ----------

def _risk_input(**overrides):
    base = dict(criticality="Critical", data_access_level="Privileged", processes_personal_data=True,
                processes_financial_data=False, processes_confidential_data=True, country="India",
                subprocessor_count=3, critical_subprocessor_count=1)
    base.update(overrides)
    return VendorRiskInput(**base)


def test_inherent_risk_matches_documented_formula():
    r = calculate(_risk_input(), {"A": "Verified support", "B": "Verified support"}, [80.0], 0.8)
    # factors: sensitivity 4, criticality 5, access 5, regulatory 4, dependency 3, geography 2
    assert r.factors == {"data_sensitivity": 4, "business_criticality": 5, "system_access": 5,
                         "regulatory_exposure": 4, "operational_dependency": 3, "geographic_exposure": 2}
    assert r.inherent_score == 4.10
    assert r.inherent_category == "High"


def test_residual_uses_effectiveness_credit():
    r = calculate(_risk_input(), {"A": "Verified support", "B": "Verified support"}, [80.0], 0.8)
    assert r.control_effectiveness == "Effective"
    assert r.residual_score == 1.64  # 4.10 x (1 - 0.60)
    assert r.residual_category == "Low"


def test_ineffective_controls_leave_residual_equal_to_inherent():
    r = calculate(_risk_input(), {"A": "Partially supported", "B": "Unsupported"}, [40.0], 0.5)
    assert r.control_effectiveness == "Ineffective"
    assert r.residual_score == r.inherent_score


def test_no_assessed_controls_is_not_assessed():
    r = calculate(_risk_input(), {"A": "Insufficient information"}, [], 0.2)
    assert r.control_effectiveness == "Not assessed"


def test_evidence_reliability_does_not_change_residual():
    high = calculate(_risk_input(), {"A": "Verified support"}, [90.0, 95.0], 0.8)
    low = calculate(_risk_input(), {"A": "Verified support"}, [10.0, 15.0], 0.8)
    assert high.residual_score == low.residual_score
    assert high.evidence_reliability_label != low.evidence_reliability_label


def test_breakdown_steps_are_recorded():
    r = calculate(_risk_input(), {"A": "Verified support"}, [80.0], 0.8)
    assert any("Inherent risk" in s for s in r.steps)
    assert any("Residual risk" in s for s in r.steps)


# ---------- questionnaire ----------

def test_questionnaire_generated_from_gaps(today):
    from modules.questionnaire.generator import generate_questions
    results = EvidenceEvaluator(today).evaluate("hosting", [], [])
    items = generate_questions("High", results, [], [], ["old.pdf"])
    assert items
    assert any("old.pdf" in i.question for i in items)
    assert all(i.priority in ("High", "Medium", "Low") for i in items)
    assert all(i.expected_evidence for i in items)
