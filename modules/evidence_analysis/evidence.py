"""Evidence intelligence.

Scores each control against the vendor's submitted evidence on five dimensions
(completeness, recency, relevance, scope alignment, traceability) and assigns a status.

All scoring is deterministic Python. The AI layer may explain findings but never
sets the numbers. Attestations (ISO certificates, SOC 2 reports) are never treated as
proof that every control is implemented.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from frameworks.controls import ISO, SOC2, Control, list_controls

STATUS_VERIFIED = "Verified support"
STATUS_PARTIAL = "Partially supported"
STATUS_UNSUPPORTED = "Unsupported"
STATUS_CONFLICT = "Conflicting evidence"
STATUS_OUTDATED = "Outdated evidence"
STATUS_INSUFFICIENT = "Insufficient information"
ALL_STATUSES = (STATUS_VERIFIED, STATUS_PARTIAL, STATUS_UNSUPPORTED, STATUS_CONFLICT, STATUS_OUTDATED, STATUS_INSUFFICIENT)

DIMENSION_WEIGHTS = {"completeness": 0.25, "recency": 0.20, "relevance": 0.20, "scope_alignment": 0.20, "traceability": 0.15}
ATTESTATION_TYPES = ("ISO Certificate", "SOC 2 Report")
QUESTIONNAIRE_TYPES = ("Security Questionnaire", "Other")

# Control topic (library) -> claim topic (extractor)
CONTROL_TO_CLAIM_TOPIC = {
    "access control": "Access control",
    "authentication": "MFA",
    "MFA": "MFA",
    "privileged access": "Privileged access",
    "encryption": "Encryption",
    "data leakage": "Encryption",
    "incident response": "Incident response",
    "business continuity": "Business continuity",
    "logging": "Logging",
    "monitoring": "Monitoring",
    "vulnerability": "Vulnerability",
    "subprocessor": "Subprocessor",
    "policy": "Policy",
    "training": "Training",
}

# Expected-evidence phrase keyword -> document types that satisfy it
EVIDENCE_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("access control policy", ("Access Control Policy",)),
    ("incident response", ("Incident Response Policy",)),
    ("incident log", ("Incident Response Policy",)),
    ("business continuity", ("Business Continuity Policy",)),
    ("dr test", ("Business Continuity Policy",)),
    ("backup", ("Business Continuity Policy",)),
    ("recovery plan", ("Business Continuity Policy",)),
    ("information security policy", ("Information Security Policy",)),
    ("soc 2", ("SOC 2 Report",)),
    ("iso", ("ISO Certificate",)),
    ("subprocessor", ("Subprocessor Register",)),
    ("sub-processor", ("Subprocessor Register",)),
    ("dpa", ("Subprocessor Register", "Other")),
    ("data processing agreement", ("Other",)),
)

NOW_DATE_TOKEN = re.compile(r"\b(retain|retention|retained)\b.*?(\d+)\s*(day|month|year)s?", re.I)


@dataclass
class DocRef:
    document_id: int
    filename: str
    doc_type: str
    title: str
    publication_date: dt.date | None
    expiry_date: dt.date | None
    has_scope_text: bool = False
    scope_text: str = ""
    page_refs: list[str] = field(default_factory=list)


@dataclass
class ClaimRef:
    document_id: int
    filename: str
    topic: str
    statement: str
    source_ref: str


@dataclass
class EvidenceResult:
    control_id: str
    control_name: str
    framework: str
    status: str
    quality_score: float
    dimensions: dict
    missing_information: list[str]
    supporting_references: list[dict]
    explanation: str
    confidence: float
    confidence_label: str
    claim_count: int
    scope_issue: bool = False


def _hint_types(expected: tuple[str, ...]) -> set[str]:
    types: set[str] = set()
    for text in expected:
        low = text.lower()
        for key, doc_types in EVIDENCE_HINTS:
            if key in low:
                types.update(doc_types)
    return types


def _service_keywords(service_description: str) -> set[str]:
    stop = {"and", "the", "for", "with", "services", "service", "provider", "platform", "that", "from", "their", "this"}
    words = re.findall(r"[a-zA-Z]{4,}", service_description.lower())
    return {w for w in words if w not in stop}


def _recency_score(doc: DocRef, today: dt.date) -> tuple[float, str | None]:
    if doc.expiry_date and doc.expiry_date < today:
        return 0.0, f"{doc.filename} expired on {doc.expiry_date.isoformat()}."
    if doc.publication_date is None:
        return 2.0, f"No publication date found in {doc.filename}; recency cannot be confirmed."
    age_days = (today - doc.publication_date).days
    if age_days > 540:
        return 1.0, f"{doc.filename} is more than 18 months old (published {doc.publication_date.isoformat()})."
    if age_days > 365:
        return 3.0, f"{doc.filename} is more than 12 months old (published {doc.publication_date.isoformat()})."
    return 5.0, None


class EvidenceEvaluator:
    def __init__(self, today: dt.date | None = None):
        self.today = today or dt.date.today()

    def evaluate(self, vendor_service: str, documents: list[DocRef], claims: list[ClaimRef],
                 contradicted_topics: set[str] | None = None,
                 controls: list[Control] | None = None) -> list[EvidenceResult]:
        contradicted_topics = contradicted_topics or set()
        controls = controls if controls is not None else list_controls()
        return [self._evaluate_control(c, vendor_service, documents, claims, contradicted_topics) for c in controls]

    def _evaluate_control(self, control: Control, vendor_service: str, documents: list[DocRef],
                          claims: list[ClaimRef], contradicted: set[str]) -> EvidenceResult:
        hint_types = _hint_types(control.expected_evidence)
        claim_topic = CONTROL_TO_CLAIM_TOPIC.get(control.topic)
        topic_claims = [c for c in claims if claim_topic and c.topic == claim_topic]
        relevant_docs = [d for d in documents if d.doc_type in hint_types]
        missing: list[str] = []
        notes: list[str] = []

        # 1. Completeness
        if hint_types:
            found_types = {d.doc_type for d in relevant_docs}
            coverage = len(found_types) / len(hint_types)
            completeness = round(5 * coverage, 2)
            for t in sorted(hint_types - found_types):
                missing.append(f"No '{t}' document has been submitted.")
        else:
            completeness = 3.0 if topic_claims else 0.0
            if not topic_claims:
                missing.append("No submitted evidence addresses this control.")
        if topic_claims and not relevant_docs and hint_types:
            completeness = max(completeness, 1.0)

        # 2. Recency
        if relevant_docs:
            scores = []
            for d in relevant_docs:
                s, note = _recency_score(d, self.today)
                scores.append(s)
                if note:
                    notes.append(note)
            recency = min(scores)
        elif topic_claims:
            recency, recency_note = 2.0, "Claims are from undated sources; recency cannot be confirmed."
            notes.append(recency_note)
        else:
            recency = 0.0

        # 3. Relevance: claims from authoritative (non-questionnaire) documents
        authoritative = [c for c in topic_claims if self._doc_type_of(documents, c.document_id) not in QUESTIONNAIRE_TYPES]
        if authoritative:
            relevance = 5.0
        elif topic_claims:
            relevance = 2.0
            notes.append("Claims come only from a questionnaire or unclassified document; they are self-declared.")
        else:
            relevance = 0.0

        # 4. Scope alignment
        scope_issue = False
        # An ISO control is checked against the ISO certificate's scope even when the certificate is not
        # listed as expected evidence, and likewise for SOC 2 controls and SOC 2 reports.
        framework_attestation = {ISO: "ISO Certificate", SOC2: "SOC 2 Report"}.get(control.framework)
        framework_docs = [d for d in documents if framework_attestation and d.doc_type == framework_attestation]
        attestations = list({d.document_id: d for d in
                             [d for d in relevant_docs if d.doc_type in ATTESTATION_TYPES] + framework_docs}.values())
        if attestations:
            svc = _service_keywords(vendor_service)
            scope_scores = []
            for d in attestations:
                if not d.has_scope_text:
                    scope_scores.append(2.0)
                    missing.append(f"{d.filename} does not state its audit or certification scope.")
                    continue
                if svc and not any(k in d.scope_text.lower() for k in svc):
                    scope_scores.append(1.0)
                    scope_issue = True
                    notes.append(f"Scope of {d.filename} does not appear to include the vendor service described in the register.")
                else:
                    scope_scores.append(5.0)
            scope = min(scope_scores)
        elif relevant_docs:
            scope = 4.0
        else:
            scope = 0.0 if not topic_claims else 2.0

        # 5. Traceability
        traceable = [c for c in topic_claims if c.source_ref]
        if topic_claims:
            traceability = round(5.0 * len(traceable) / len(topic_claims), 2)
            if len(traceable) < len(topic_claims):
                missing.append("Some claims have no source page or section reference.")
        else:
            traceability = 0.0

        dims = {"completeness": completeness, "recency": recency, "relevance": relevance,
                "scope_alignment": scope, "traceability": traceability}
        quality = round(100 * sum(dims[k] * DIMENSION_WEIGHTS[k] for k in dims) / 5, 1)

        # Status decision (order matters)
        corroborating = {d.document_id for d in relevant_docs} | {c.document_id for c in topic_claims}
        is_attestation_only = bool(attestations) and not authoritative
        if not relevant_docs and not topic_claims:
            status = STATUS_INSUFFICIENT
        elif control.topic and claim_topic in contradicted:
            status = STATUS_CONFLICT
        elif relevant_docs and recency == 0.0:
            status = STATUS_OUTDATED
        elif topic_claims and not relevant_docs and not authoritative:
            status = STATUS_UNSUPPORTED
        elif topic_claims and not authoritative:
            status = STATUS_UNSUPPORTED
        elif all(v >= 4 for v in dims.values()) and not is_attestation_only and len(corroborating) >= 2:
            # Verified requires corroboration from at least two distinct documents, so a single
            # policy document is never treated as proof that a control operates.
            status = STATUS_VERIFIED
        elif is_attestation_only and not topic_claims:
            status = STATUS_PARTIAL
            notes.append("An attestation covers the organisation's audited scope; it does not prove this specific control is implemented.")
        else:
            status = STATUS_PARTIAL

        if status == STATUS_INSUFFICIENT:
            missing.append("No documents or claims found for this control.")

        supporting = []
        for d in relevant_docs:
            supporting.append({"document": d.filename, "reference": d.page_refs[0] if d.page_refs else "n/a", "type": d.doc_type})
        for c in topic_claims[:5]:
            supporting.append({"document": c.filename, "reference": c.source_ref, "type": "claim"})

        confidence = self._confidence(status, quality, len(relevant_docs) + len(topic_claims))
        explanation = self._explain(control, status, quality, notes, scope_issue)
        return EvidenceResult(
            control_id=control.control_id, control_name=control.name, framework=control.framework,
            status=status, quality_score=quality, dimensions=dims,
            missing_information=_dedupe(missing), supporting_references=supporting,
            explanation=explanation, confidence=confidence[0], confidence_label=confidence[1],
            claim_count=len(topic_claims), scope_issue=scope_issue,
        )

    @staticmethod
    def _doc_type_of(documents: list[DocRef], doc_id: int) -> str:
        for d in documents:
            if d.document_id == doc_id:
                return d.doc_type
        return "Other"

    @staticmethod
    def _confidence(status: str, quality: float, evidence_items: int) -> tuple[float, str]:
        if status == STATUS_INSUFFICIENT or evidence_items == 0:
            return 0.2, "Low"
        base = 0.35 + 0.5 * (quality / 100)
        if status in (STATUS_CONFLICT, STATUS_OUTDATED, STATUS_UNSUPPORTED):
            base = min(base, 0.6)
        base = round(min(base, 0.9), 2)
        return base, ("High" if base >= 0.7 else "Medium" if base >= 0.45 else "Low")

    @staticmethod
    def _explain(control: Control, status: str, quality: float, notes: list[str], scope_issue: bool) -> str:
        head = f"{control.control_id} ({control.name}) is assessed as '{status}' with an evidence quality score of {quality:.0f}/100."
        return " ".join([head] + _dedupe(notes)[:4])


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    for i in items:
        if i not in out:
            out.append(i)
    return out


def detect_retention_conflicts(claims: list[ClaimRef]) -> list[tuple[ClaimRef, ClaimRef]]:
    """Find log-retention statements that disagree on duration across documents."""
    parsed = []
    for c in claims:
        if c.topic != "Logging":
            continue
        m = NOW_DATE_TOKEN.search(c.statement)
        if m:
            n, unit = int(m.group(2)), m.group(3).lower()
            days = n * {"day": 1, "month": 30, "year": 365}[unit]
            parsed.append((days, c))
    conflicts = []
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            (d1, c1), (d2, c2) = parsed[i], parsed[j]
            if c1.document_id != c2.document_id and d1 != d2:
                conflicts.append((c1, c2))
    return conflicts
