"""Generate the synthetic VERA sample dataset.

ALL organisations, people, certificates, contacts and documents are FICTIONAL and marked SYNTHETIC.
No document here is a real certification, audit report or attestation.

Scenarios built in (see README):
- Vendor A: MFA scope conflict between questionnaire and access control policy; encryption claim without evidence.
- Vendor B: cloud provider missing from subprocessor register (undisclosed fourth party); no incident response
  policy; business continuity policy expired; log retention conflict (90 vs 365 days).
- Vendor C: SOC 2-style report expired; ISO certificate scope does not cover payment processing;
  encryption contradiction (questionnaire vs policy); customer notification timelines differ (24h vs 72h).

Run directly:  python -m sample_data.generate_samples
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOC_DIR = ROOT / "documents"
BANNER = "SYNTHETIC SAMPLE - FICTIONAL CONTENT - NOT A REAL DOCUMENT OR ATTESTATION"

VENDORS = [
    {
        "key": "vendor_a", "name": "Northwind Cloud Hosting (Synthetic)", "industry": "Cloud infrastructure",
        "service_description": "Managed cloud hosting and infrastructure services for customer workloads in EU and India regions",
        "criticality": "Critical", "data_access_level": "Privileged",
        "processes_personal_data": True, "processes_financial_data": False, "processes_confidential_data": True,
        "contact_name": "Sample Contact A", "contact_email": "contact.a@example.test", "country": "India",
        "cloud_provider": "Kestrel Cloud", "business_owner": "Head of Infrastructure (synthetic)",
    },
    {
        "key": "vendor_b", "name": "Lumen HR Suite (Synthetic)", "industry": "HR software",
        "service_description": "Cloud-based HR and payroll SaaS platform holding employee records",
        "criticality": "High", "data_access_level": "Standard",
        "processes_personal_data": True, "processes_financial_data": True, "processes_confidential_data": True,
        "contact_name": "Sample Contact B", "contact_email": "contact.b@example.test", "country": "United Kingdom",
        "cloud_provider": "Kestrel Cloud", "business_owner": "HR Systems Lead (synthetic)",
    },
    {
        "key": "vendor_c", "name": "Ledgerpay Payments (Synthetic)", "industry": "Payment processing",
        "service_description": "Card payment processing and settlement for merchant transactions",
        "criticality": "Critical", "data_access_level": "Privileged",
        "processes_personal_data": True, "processes_financial_data": True, "processes_confidential_data": True,
        "contact_name": "Sample Contact C", "contact_email": "contact.c@example.test", "country": "India",
        "cloud_provider": "Summit Cloud", "business_owner": "Head of Payments Operations (synthetic)",
    },
]

# Each document: (filename, format, lines). Format is "txt", "csv", "pdf" or "docx".
DOCUMENTS: dict[str, list[tuple[str, str, list[str]]]] = {
    "vendor_a": [
        ("A_iso27001_certificate.pdf", "pdf", [
            BANNER, "Certificate of Registration (Synthetic)", "Certificate No: SYN-ISO-A-0001",
            "Standard: ISO/IEC 27001:2022 (synthetic illustration)", "Scope: Design, operation and support of cloud hosting and managed infrastructure services for EU and India regions.",
            "Issue date: 2026-02-10", "Valid until: 2027-02-09", "Certification body: Fictional Assurance Ltd (synthetic)",
        ]),
        ("A_soc2_report.pdf", "pdf", [
            BANNER, "SOC 2-style Independent Service Auditor Report (Synthetic)",
            "Trust Services Criteria: Security and Availability.",
            "Reporting period: 1 October 2025 to 30 September 2026",
            "Report date: 2026-11-15",
            "Scope: managed cloud hosting platform, customer control plane and backup service.",
            "The auditor observed that multi-factor authentication is enforced for remote access. Management states that logical access reviews were performed quarterly.",
            "Exceptions: one access review was completed 9 days late (synthetic exception).",
        ]),
        ("A_information_security_policy.txt", "txt", [
            BANNER, "Information Security Policy - Northwind Cloud Hosting (Synthetic)",
            "Effective date: 2026-04-01", "Approved by: Chief Information Security Officer (synthetic)",
            "Section 1 Purpose: This policy defines the security requirements for the hosting platform.",
            "Section 2 Cryptography: Data at rest is encrypted using AES-256 on all managed storage. Data in transit is protected by TLS 1.2 or higher.",
            "Section 3 Logging: Audit logs are retained for 365 days in a tamper-resistant store.",
            "Section 4 Training: All staff complete security awareness training annually.",
        ]),
        ("A_access_control_policy.docx", "docx", [
            BANNER, "Access Control Policy (Synthetic)", "Effective date: 2026-05-01",
            "Section 1 Principles: Access is granted on least-privilege principles and reviewed quarterly.",
            "Section 2 Authentication: Multi-factor authentication is required for remote access only.",
            "Section 3 Privileged access: Privileged access is approved by the security team and recorded in the privileged access register.",
        ]),
        ("A_incident_response_policy.txt", "txt", [
            BANNER, "Incident Response Policy - Northwind (Synthetic)", "Effective date: 2026-03-01",
            "Section 1 Scope: Covers all production hosting environments.",
            "Section 2 Notification: Customers are notified of a confirmed personal data breach within 48 hours.",
            "Section 3 Testing: The incident response plan is tested through an annual tabletop exercise.",
        ]),
        ("A_business_continuity_policy.txt", "txt", [
            BANNER, "Business Continuity Policy - Northwind (Synthetic)", "Effective date: 2026-01-15",
            "Section 1 Recovery objectives: RTO 4 hours and RPO 1 hour for tier-1 services.",
            "Section 2 Testing: The disaster recovery failover test was completed 2026-09-20 with recorded results.",
        ]),
        ("A_subprocessor_register.csv", "csv", [
            "Subprocessor | Service provided | Hosting country | Criticality | Parent vendor | Security assurance",
            "Kestrel Cloud | Physical data centre and compute hosting | India | Critical | Kestrel Holdings | ISO 27001 certificate available",
            "Sentinel Logging | Centralised log analytics | Singapore | High | Sentinel Inc | SOC 2 report available",
            "Atlas Backup | Encrypted off-site backup storage | Singapore | High | Atlas Data Ltd | Assurance report not provided",
        ]),
        ("A_security_questionnaire.txt", "txt", [
            BANNER, "Vendor Security Questionnaire - Northwind (Synthetic, self-declared)",
            "Q1 Authentication: Multi-factor authentication is enforced for all privileged accounts across all environments.",
            "Q2 Encryption: All customer data is encrypted at rest using AES-256 across all storage.",
            "Q3 Logging: Log records are retained for 365 days.",
            "Q4 Monitoring: A security monitoring service reviews alerts continuously.",
        ]),
    ],
    "vendor_b": [
        ("B_iso27001_certificate.pdf", "pdf", [
            BANNER, "Certificate of Registration (Synthetic)", "Certificate No: SYN-ISO-B-0002",
            "Standard: ISO/IEC 27001:2022 (synthetic illustration)",
            "Scope: Design and operation of the cloud-based HR and payroll SaaS platform.",
            "Issue date: 2026-03-05", "Valid until: 2027-03-04", "Certification body: Fictional Assurance Ltd (synthetic)",
        ]),
        ("B_information_security_policy.txt", "txt", [
            BANNER, "Information Security Policy - Lumen HR (Synthetic)", "Effective date: 2026-02-01",
            "Section 1 Logging: Audit logs are retained for 365 days.",
            "Section 2 Cryptography: Customer payroll data is encrypted at rest with AES-256 and in transit with TLS 1.2.",
            "Section 3 Training: Security awareness training is mandatory and tracked.",
        ]),
        ("B_access_control_policy.txt", "txt", [
            BANNER, "Access Control Policy - Lumen HR (Synthetic)", "Effective date: 2026-04-10",
            "Section 1 Authentication: Multi-factor authentication applies to remote access only.",
            "Section 2 Access reviews: User access rights are reviewed each quarter.",
        ]),
        ("B_business_continuity_policy.txt", "txt", [
            BANNER, "Business Continuity Policy - Lumen HR (Synthetic)", "Effective date: 2025-06-01",
            "Valid until: 2026-06-30",
            "Section 1 Recovery objectives: RTO 8 hours and RPO 4 hours.",
        ]),
        ("B_subprocessor_register.csv", "csv", [
            "Subprocessor | Service provided | Hosting country | Criticality | Parent vendor | Security assurance",
            "Brightwater Analytics | Product analytics for HR dashboards | Ireland | Medium | Brightwater Group | Not provided",
            "Harbor Email Relay | Transactional email delivery | United States | Low | Harbor Messaging | SOC 2 report available",
        ]),
        ("B_security_questionnaire.txt", "txt", [
            BANNER, "Vendor Security Questionnaire - Lumen HR (Synthetic, self-declared)",
            "Q1 Authentication: Multi-factor authentication is enforced for all privileged accounts.",
            "Q2 Logging: Logs are retained for 90 days.",
            "Q3 Incident response: We maintain an incident response procedure and notify customers of confirmed breaches within 72 hours.",
            "Q4 Sub-processors: Our sub-processor list is complete and current.",
        ]),
    ],
    "vendor_c": [
        ("C_soc2_report.pdf", "pdf", [
            BANNER, "SOC 2-style Independent Service Auditor Report (Synthetic)",
            "Trust Services Criteria: Security, Confidentiality and Processing Integrity.",
            "Reporting period: 1 January 2025 to 31 December 2025",
            "Valid until: 2025-12-31",
            "Scope: card payment processing platform and settlement service.",
            "The auditor noted that bridge letter coverage beyond the reporting period was not provided (synthetic).",
        ]),
        ("C_iso27001_certificate.pdf", "pdf", [
            BANNER, "Certificate of Registration (Synthetic)", "Certificate No: SYN-ISO-C-0003",
            "Standard: ISO/IEC 27001:2022 (synthetic illustration)",
            "Scope: Corporate IT helpdesk and office operations at the Mumbai campus.",
            "Issue date: 2026-01-20", "Valid until: 2027-01-19", "Certification body: Fictional Assurance Ltd (synthetic)",
        ]),
        ("C_information_security_policy.txt", "txt", [
            BANNER, "Information Security Policy - Ledgerpay (Synthetic)", "Effective date: 2026-03-15",
            "Section 1 Cryptography: Data at rest encryption is optional for legacy archive storage.",
            "Section 2 Logging: Audit logs are retained for 365 days.",
        ]),
        ("C_incident_response_policy.txt", "txt", [
            BANNER, "Incident Response Policy - Ledgerpay (Synthetic)", "Effective date: 2026-03-20",
            "Section 1 Notification: Customer breach notification within 72 hours of confirmation.",
            "Section 2 Testing: The incident response plan is tested annually.",
        ]),
        ("C_subprocessor_register.csv", "csv", [
            "Subprocessor | Service provided | Hosting country | Criticality | Parent vendor | Security assurance",
            "Summit Cloud | Hosting for the payment application | India | Critical | Summit Holdings | Not provided",
            "Cardvault Tokenisation | Card tokenisation service | Netherlands | High | Cardvault BV | Not provided",
        ]),
        ("C_security_questionnaire.txt", "txt", [
            BANNER, "Vendor Security Questionnaire - Ledgerpay (Synthetic, self-declared)",
            "Q1 Authentication: Multi-factor authentication is enforced for all administrator accounts.",
            "Q2 Encryption: All cardholder data is encrypted at rest with AES-256.",
            "Q3 Incident response: Customers are notified of incidents within 24 hours.",
        ]),
    ],
}


def _write_txt(path: Path, lines: list[str]) -> None:
    path.write_text("\n\n".join(lines) + "\n", encoding="utf-8")


def _write_csv(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_pdf(path: Path, lines: list[str]) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from xml.sax.saxutils import escape

    styles = getSampleStyleSheet()
    story = []
    for line in lines:
        story.append(Paragraph(escape(line), styles["BodyText"]))
        story.append(Spacer(1, 6))
    SimpleDocTemplate(str(path), pagesize=A4, title="Synthetic sample document").build(story)


def _write_docx(path: Path, lines: list[str]) -> None:
    from docx import Document

    doc = Document()
    for i, line in enumerate(lines):
        if i == 1:
            doc.add_heading(line, level=1)
        else:
            doc.add_paragraph(line)
    doc.save(str(path))


WRITERS = {"txt": _write_txt, "csv": _write_csv, "pdf": _write_pdf, "docx": _write_docx}


def generate_files(target: Path | None = None) -> list[Path]:
    target = target or DOC_DIR  # resolved at call time so the location can be overridden
    written = []
    for vendor_key, docs in DOCUMENTS.items():
        folder = target / vendor_key
        folder.mkdir(parents=True, exist_ok=True)
        for filename, fmt, lines in docs:
            p = folder / filename
            WRITERS[fmt](p, lines)
            written.append(p)
    return written


def seed_sample_dataset(repo, settings) -> dict:
    """Create the three synthetic vendors and ingest their documents. Idempotent by vendor name."""
    from modules.vendor_management.service import ingest_document

    summary = {"vendors_created": 0, "documents_ingested": 0, "errors": []}
    generate_files()
    for spec in VENDORS:
        existing = {v.name: v for v in repo.list_vendors()}
        if spec["name"] in existing:
            continue
        fields = {k: v for k, v in spec.items() if k != "key"}
        vendor = repo.create_vendor(is_synthetic=True, **fields)
        summary["vendors_created"] += 1
        for filename, _fmt, _lines in DOCUMENTS[spec["key"]]:
            path = DOC_DIR / spec["key"] / filename
            try:
                ingest_document(repo, vendor.id, filename, path.read_bytes(), settings)
                summary["documents_ingested"] += 1
            except Exception as exc:  # keep seeding even if one file fails
                summary["errors"].append(f"{filename}: {exc.__class__.__name__}")
    repo.log_action("sample_dataset_seeded", None, f"{summary['vendors_created']} vendors")
    return summary


if __name__ == "__main__":
    paths = generate_files()
    print(f"Generated {len(paths)} synthetic documents in {DOC_DIR}")
