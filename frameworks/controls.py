"""Predefined control library.

Controls are paraphrased, simplified summaries for assessment purposes. They are not
reproductions of the framework texts. Framework mappings are only listed where a
real topical overlap exists; the frameworks are NOT treated as equivalent.
"""
from __future__ import annotations

from dataclasses import dataclass, field

ISO = "ISO/IEC 27001:2022"
NIST = "NIST CSF 2.0"
SOC2 = "SOC 2 TSC"
GDPR = "GDPR"
DPDP = "India DPDP Act 2023"


@dataclass(frozen=True)
class Control:
    control_id: str
    framework: str
    name: str
    description: str
    assessment_questions: tuple[str, ...]
    expected_evidence: tuple[str, ...]
    risk_category: str          # Access / Data / Resilience / Governance / Vendor / Monitoring / Compliance
    topic: str                  # keyword topic used to match document claims
    mappings: tuple[str, ...] = field(default_factory=tuple)  # topical cross-references only


CONTROLS: tuple[Control, ...] = (
    Control("A.5.15", ISO, "Access control", "Access to information is restricted based on business and security requirements.",
            ("Is an access control policy documented and reviewed?", "Is access granted on least-privilege principles?"),
            ("Access control policy", "Access review records"), "Access", "access control", ("PR.AA", "CC6.1")),
    Control("A.5.17", ISO, "Authentication information", "Authentication credentials are allocated and managed through a formal process.",
            ("How are initial and reset credentials issued?", "Is password policy enforced?"),
            ("Password / authentication standard",), "Access", "authentication", ("PR.AA",)),
    Control("A.8.5", ISO, "Secure authentication", "Secure authentication is implemented based on access rules, including multi-factor where appropriate.",
            ("Is MFA enforced for all privileged accounts?", "Is MFA enforced for remote access only, or more broadly?", "Which account types are excluded from MFA?"),
            ("MFA configuration export", "Access control policy stating MFA scope", "Privileged access review"), "Access", "MFA", ("PR.AA", "CC6.1")),
    Control("A.8.2", ISO, "Privileged access rights", "Privileged access rights are restricted and managed.",
            ("How are privileged accounts approved and reviewed?", "Are privileged sessions logged?"),
            ("Privileged access register", "Quarterly privileged access review"), "Access", "privileged access", ("PR.AA", "CC6.2")),
    Control("A.8.24", ISO, "Use of cryptography", "Rules for effective use of cryptography, including key management, are defined and implemented.",
            ("What encryption algorithms and key lengths are used at rest and in transit?", "Who manages encryption keys?"),
            ("Encryption standard", "Key management procedure", "TLS configuration report"), "Data", "encryption", ("PR.DS", "CC6.7")),
    Control("A.8.12", ISO, "Data leakage prevention", "Data leakage prevention measures are applied to systems handling sensitive information.",
            ("Are DLP controls deployed for sensitive data?",), ("DLP policy / tool configuration",), "Data", "data leakage", ("PR.DS",)),
    Control("A.5.24", ISO, "Incident management planning", "Responsibilities and procedures for managing information security incidents are planned and prepared.",
            ("Is there a documented incident response plan?", "When was it last tested?"),
            ("Incident response policy", "Tabletop exercise record"), "Resilience", "incident response", ("RS.MA", "CC7.4")),
    Control("A.5.26", ISO, "Response to incidents", "Information security incidents are responded to in accordance with documented procedures.",
            ("What is the incident escalation path?", "What is the customer notification timeline?"),
            ("Incident response procedure", "Sample incident record"), "Resilience", "incident response", ("RS.RP", "CC7.4")),
    Control("A.5.29", ISO, "Information security during disruption", "Security is maintained during disruption.",
            ("Are security controls maintained during DR failover?",), ("DR test report",), "Resilience", "business continuity", ("RC.RP",)),
    Control("A.5.30", ISO, "ICT readiness for business continuity", "ICT readiness is planned, implemented, maintained and tested.",
            ("What are the RTO and RPO targets?", "When was the last DR test?"),
            ("Business continuity policy", "DR test results"), "Resilience", "business continuity", ("RC.RP", "A1.3")),
    Control("A.5.19", ISO, "Supplier relationships security", "Information security requirements are agreed with suppliers.",
            ("Which subprocessors have access to customer data?", "Are subprocessors bound by equivalent security terms?"),
            ("Subprocessor register", "Supplier security requirements"), "Vendor", "subprocessor", ("GV.SC",)),
    Control("A.5.20", ISO, "Addressing security in supplier agreements", "Relevant security requirements are addressed in supplier agreements.",
            ("Do contracts include security and breach notification obligations?",), ("Data processing agreement",), "Vendor", "subprocessor", ("GV.SC",)),
    Control("A.8.8", ISO, "Management of technical vulnerabilities", "Information about technical vulnerabilities is obtained and acted upon.",
            ("How often are vulnerability scans run?", "What is the remediation SLA for critical findings?"),
            ("Vulnerability management procedure", "Recent scan summary"), "Resilience", "vulnerability", ("ID.RA",)),
    Control("A.8.15", ISO, "Logging", "Logs recording activities, exceptions and security events are produced, stored and protected.",
            ("How long are audit logs retained?", "Are logs protected from tampering?"),
            ("Logging standard", "Log retention schedule"), "Monitoring", "logging", ("DE.CM", "CC7.2")),
    Control("A.8.16", ISO, "Monitoring activities", "Networks, systems and applications are monitored for anomalous behaviour.",
            ("Is there a SIEM or equivalent?", "Who reviews alerts and how fast?"),
            ("Monitoring procedure", "Alert triage metrics"), "Monitoring", "monitoring", ("DE.CM", "CC7.2")),
    Control("A.8.9", ISO, "Configuration management", "Configurations including security settings are established, documented and reviewed.",
            ("Are hardening baselines documented?",), ("Hardening standard",), "Governance", "configuration", ("PR.PS",)),
    Control("A.5.1", ISO, "Policies for information security", "A set of information security policies is defined, approved and reviewed.",
            ("Who approved the information security policy and when?", "How often is it reviewed?"),
            ("Information security policy with approval record",), "Governance", "policy", ("GV.PO",)),
    Control("A.6.3", ISO, "Information security awareness", "Personnel receive appropriate security awareness education.",
            ("Is security awareness training mandatory and tracked?",), ("Training completion report",), "Governance", "training", ("PR.AT", "CC1.4")),
    Control("A.5.31", ISO, "Legal and regulatory requirements", "Legal, statutory and contractual requirements are identified and met.",
            ("Which privacy regulations apply to processing?",), ("Compliance register",), "Compliance", "regulatory", ("GV.OC",)),
    Control("ID.AM-1", NIST, "Asset inventory", "Physical devices and systems within the organisation are inventoried.",
            ("Is there a maintained asset inventory covering cloud resources?",), ("Asset inventory extract",), "Governance", "asset inventory", ("ID.AM",)),
    Control("GV.RR-1", NIST, "Cybersecurity governance", "Cybersecurity risk management is part of organisational governance.",
            ("Who is accountable for cybersecurity risk at board level?",), ("Governance charter",), "Governance", "governance", ("GV.RR",)),
    Control("DE.CM-1", NIST, "Continuous network monitoring", "The network is monitored to detect potential cybersecurity events.",
            ("What network monitoring covers ingress and egress?",), ("Network monitoring description",), "Monitoring", "monitoring", ("DE.CM", "A.8.16")),
    Control("RC.RP-1", NIST, "Recovery plan execution", "The recovery plan is executed during or after an incident.",
            ("Is there a documented recovery plan with owners?",), ("Recovery plan",), "Resilience", "business continuity", ("A.5.30",)),
    Control("CC6.1", SOC2, "Logical access security", "Logical access to systems is restricted through identity and access mechanisms.",
            ("Are user access rights reviewed periodically?",), ("Access review evidence", "SOC 2 report period"), "Access", "access control", ("A.5.15", "A.8.5")),
    Control("CC6.7", SOC2, "Restricted data transmission", "Data transmission is restricted and protected.",
            ("Is data in transit protected with current TLS?",), ("TLS configuration evidence",), "Data", "encryption", ("A.8.24",)),
    Control("CC7.4", SOC2, "Incident response", "The entity responds to identified security incidents.",
            ("Is incident response tested?",), ("Incident log", "IR test records"), "Resilience", "incident response", ("A.5.24", "A.5.26")),
    Control("A1.2", SOC2, "Recovery infrastructure", "Environmental and recovery infrastructure supports availability commitments.",
            ("Are backups tested for restoration?",), ("Backup restoration test",), "Resilience", "business continuity", ("A.5.30",)),
    Control("Art.32", GDPR, "Security of processing", "Appropriate technical and organisational measures ensure a level of security appropriate to the risk, including pseudonymisation and encryption.",
            ("Which technical measures are applied to personal data?",), ("Security measures description", "Encryption evidence"), "Data", "encryption", ("A.8.24",)),
    Control("Art.28", GDPR, "Processor obligations", "A processor is engaged under a contract covering instructions, confidentiality and sub-processor controls.",
            ("Does the DPA cover sub-processor approval?",), ("Signed DPA", "Sub-processor list"), "Vendor", "subprocessor", ("A.5.20",)),
    Control("Art.33", GDPR, "Breach notification to processor", "The processor notifies the controller of personal data breaches without undue delay.",
            ("What is the breach notification timeline to customers?",), ("Breach notification clause",), "Compliance", "incident response", ("A.5.26",)),
    Control("S.8", DPDP, "Security safeguards", "Data fiduciaries and processors implement reasonable security safeguards to prevent personal data breaches.",
            ("Which reasonable safeguards protect personal data in processing?",), ("Security safeguards description",), "Data", "encryption", ("A.8.24", "Art.32")),
    Control("S.8(6)", DPDP, "Breach intimation", "Personal data breaches are intimated to the Data Protection Board and affected principals.",
            ("What is the breach intimation process for India-regulated data?",), ("Breach response procedure",), "Compliance", "incident response", ("A.5.26",)),
)

CONTROL_INDEX: dict[str, Control] = {c.control_id: c for c in CONTROLS}


def list_controls(framework: str | None = None) -> list[Control]:
    return [c for c in CONTROLS if framework is None or c.framework == framework]


def get_control(control_id: str) -> Control:
    try:
        return CONTROL_INDEX[control_id]
    except KeyError as exc:
        raise KeyError(f"Unknown control: {control_id}") from exc


def frameworks() -> list[str]:
    seen: list[str] = []
    for c in CONTROLS:
        if c.framework not in seen:
            seen.append(c.framework)
    return seen
