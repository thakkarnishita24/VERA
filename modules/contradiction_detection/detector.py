"""Cross-document contradiction detection.

Outputs three kinds of finding:
- confirmed_contradiction: two documents make opposing statements about the SAME scope.
- potential_inconsistency: statements overlap but differ in scope or wording, so they need clarification.
- missing_information: a claim has no counterpart or no source reference (reported elsewhere).

Different scopes alone are never labelled as contradictions. For example, a policy
limiting MFA to remote access does not contradict a claim about a different population.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from modules.evidence_analysis.evidence import ClaimRef

KIND_CONFIRMED = "confirmed_contradiction"
KIND_POTENTIAL = "potential_inconsistency"

ALL_SCOPE = re.compile(r"(all|every)\s+(privileged|administrat\w*|admin\w*|users|accounts|staff|employees|personnel)|enforced for all|mandatory for all", re.I)
REMOTE_ONLY = re.compile(r"remote access", re.I)
ONLY_WORD = re.compile(r"\bonly\b|\blimited to\b|\bexclusively\b", re.I)
NEGATED = re.compile(r"\bnot (enforced|enabled|implemented|encrypted|in place|currently)\b|\bunencrypted\b|\boptional\b|\bnot yet\b|\bplanned\b", re.I)
ENCRYPTED = re.compile(r"\bencrypt(ed|ion)?\b|\bAES-?\d{3}\b", re.I)
HOURS = re.compile(r"within\s+(\d{1,3})\s*(hours|hour|h)\b", re.I)
RETENTION = re.compile(r"(retain\w*|retention)[^.\n]{0,60}?(\d+)\s*(day|month|year)s?", re.I)


@dataclass
class Finding:
    kind: str
    severity: str
    topic: str
    title: str
    detail: str
    source_a: str
    source_b: str
    clarification_question: str
    control_ids: list[str] = field(default_factory=list)


def _mfa_scope(text: str) -> str | None:
    if ALL_SCOPE.search(text) and not ONLY_WORD.search(text):
        return "all privileged accounts" if re.search(r"privileged", text, re.I) else "all accounts"
    if REMOTE_ONLY.search(text) and ONLY_WORD.search(text):
        return "remote access only"
    return None


def _source(c: ClaimRef) -> str:
    return f"{c.filename} ({c.source_ref})"


def detect_contradictions(claims: list[ClaimRef]) -> list[Finding]:
    findings: list[Finding] = []
    by_topic: dict[str, list[ClaimRef]] = {}
    for c in claims:
        by_topic.setdefault(c.topic, []).append(c)

    # MFA: scope comparison
    mfa = by_topic.get("MFA", [])
    for i, a in enumerate(mfa):
        for b in mfa[i + 1:]:
            if a.document_id == b.document_id:
                continue
            sa, sb = _mfa_scope(a.statement), _mfa_scope(b.statement)
            if sa and sb and sa != sb:
                # Overlapping population: "all privileged" includes privileged users reached remotely.
                if "all" in sa and "remote" in sb or "all" in sb and "remote" in sa:
                    findings.append(Finding(
                        KIND_POTENTIAL, "High", "MFA",
                        "MFA coverage for privileged accounts is described differently across documents",
                        f"One document states MFA applies to {sa if 'all' in sa else sb}; another limits MFA to remote access. "
                        "The statements overlap for privileged accounts that connect remotely, so the coverage cannot be confirmed from the documents.",
                        _source(a), _source(b),
                        "Does MFA apply to all privileged accounts, including those used on-premises and by service or admin consoles? If not, which accounts are excluded?",
                        ["A.8.5", "CC6.1"],
                    ))
            elif sa and sb and sa == sb:
                continue
            elif (NEGATED.search(a.statement) and ENCRYPTED.search(b.statement) is None and re.search(r"mfa|multi-factor", b.statement, re.I)
                  and re.search(r"mfa|multi-factor", a.statement, re.I) and not sa and not sb):
                findings.append(_confirmed_mfa(a, b))

    # Encryption: opposing statements about the same data
    enc = by_topic.get("Encryption", [])
    for i, a in enumerate(enc):
        for b in enc[i + 1:]:
            if a.document_id == b.document_id:
                continue
            a_neg, b_neg = bool(NEGATED.search(a.statement)), bool(NEGATED.search(b.statement))
            a_enc, b_enc = bool(ENCRYPTED.search(a.statement)), bool(ENCRYPTED.search(b.statement))
            if (a_enc and b_neg and not a_neg) or (b_enc and a_neg and not b_neg):
                findings.append(Finding(
                    KIND_CONFIRMED, "High", "Encryption",
                    "Encryption statements conflict across documents",
                    "One document describes encryption as applied while another describes it as not applied or optional for the same data.",
                    _source(a), _source(b),
                    "Which data stores are encrypted at rest, and is that encryption enforced for all of them? Please provide the key management configuration evidence.",
                    ["A.8.24", "CC6.7"],
                ))

    # Logging retention: conflicting durations
    ret = []
    for c in by_topic.get("Logging", []) + by_topic.get("Policy", []):
        m = RETENTION.search(c.statement)
        if m:
            days = int(m.group(2)) * {"day": 1, "month": 30, "year": 365}[m.group(3).lower()]
            ret.append((days, c))
    for i, (d1, a) in enumerate(ret):
        for d2, b in ret[i + 1:]:
            if a.document_id != b.document_id and d1 != d2:
                findings.append(Finding(
                    KIND_CONFIRMED, "Medium", "Logging",
                    "Log retention periods conflict",
                    f"Documents state different retention periods for logs (about {d1} days versus about {d2} days).",
                    _source(a), _source(b),
                    "What is the authoritative audit log retention period, and does it apply to all production systems?",
                    ["A.8.15", "CC7.2"],
                ))

    # Incident notification timelines
    hrs = []
    for c in by_topic.get("Incident response", []):
        m = HOURS.search(c.statement)
        if m and re.search(r"notif", c.statement, re.I):
            hrs.append((int(m.group(1)), c))
    for i, (h1, a) in enumerate(hrs):
        for h2, b in hrs[i + 1:]:
            if a.document_id != b.document_id and h1 != h2:
                findings.append(Finding(
                    KIND_POTENTIAL, "Medium", "Incident response",
                    "Customer breach notification timelines differ",
                    f"One document states notification within {h1} hours and another within {h2} hours. The scopes may differ, so this needs clarification.",
                    _source(a), _source(b),
                    "What is the contractual breach notification timeline for customers, and does it differ by data category or region?",
                    ["A.5.26", "Art.33"],
                ))
    return findings


def _confirmed_mfa(a: ClaimRef, b: ClaimRef) -> Finding:
    return Finding(
        KIND_CONFIRMED, "High", "MFA",
        "MFA stated as enforced in one document and as not enforced in another",
        "The two documents make opposing statements about MFA enforcement.",
        _source(a), _source(b),
        "Please confirm the current MFA enforcement status and attach the configuration export.",
        ["A.8.5"],
    )


def contradicted_claim_topics(findings: list[Finding]) -> set[str]:
    """Only confirmed contradictions change evidence status. Potential inconsistencies stay as findings."""
    return {f.topic for f in findings if f.kind == KIND_CONFIRMED}
