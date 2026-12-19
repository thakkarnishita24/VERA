"""Document extraction: validation, page/section references, dates, classification and claims."""
import datetime as dt
import io

import pytest

from modules.document_intelligence.extractor import DocumentError, extract_document, validate_upload
from tests.helpers import make_pdf_bytes


def test_rejects_unsupported_extension():
    with pytest.raises(DocumentError):
        validate_upload("payload.exe", b"MZ....", 1000)


def test_rejects_oversized_file():
    with pytest.raises(DocumentError):
        validate_upload("policy.txt", b"x" * 2000, 1000)


def test_rejects_pdf_with_wrong_signature():
    with pytest.raises(DocumentError):
        validate_upload("fake.pdf", b"not a pdf", 1000)


def test_rejects_empty_file():
    with pytest.raises(DocumentError):
        validate_upload("empty.txt", b"", 1000)


def test_txt_extraction_keeps_section_references_and_dates():
    text = (b"Information Security Policy - Test (Synthetic)\n\n"
            b"Effective date: 2026-04-01\n\n"
            b"Multi-factor authentication is enforced for all privileged accounts.\n\n"
            b"Valid until: 2027-04-01\n")
    doc = extract_document("policy.txt", text)
    assert doc.doc_type == "Information Security Policy"
    assert doc.publication_date == dt.date(2026, 4, 1)
    assert doc.expiry_date == dt.date(2027, 4, 1)
    mfa = [c for c in doc.claims if c.topic == "MFA"]
    assert mfa and mfa[0].source_ref.startswith("Section")


def test_missing_dates_are_not_invented():
    doc = extract_document("note.txt", b"A short note about access control that has no dates in it at all.")
    assert doc.publication_date is None
    assert doc.expiry_date is None


def test_pdf_extraction_reports_page_numbers(today):
    pdf = make_pdf_bytes(["Certificate of Registration (Synthetic)", "Scope: cloud hosting services",
                          "Issue date: 2026-02-10", "Valid until: 2027-02-09"])
    doc = extract_document("iso_cert.pdf", pdf)
    assert doc.page_count == 1
    assert doc.sections[0][0] == "Page 1"
    assert doc.expiry_date == dt.date(2027, 2, 9)
    assert doc.doc_type == "ISO Certificate"


def test_csv_subprocessor_register_is_parsed_without_header_row():
    csv_bytes = (b"Subprocessor | Service provided | Hosting country | Criticality | Parent vendor | Security assurance\n"
                 b"Kestrel Cloud | Physical data centre hosting | India | Critical | Kestrel Holdings | ISO 27001 certificate available\n"
                 b"Atlas Backup | Encrypted backup storage | Singapore | High | Atlas Data Ltd | Assurance report not provided\n")
    doc = extract_document("subprocessor_register.csv", csv_bytes)
    names = [r["name"] for r in doc.subprocessor_rows]
    assert "Kestrel Cloud" in names and "Atlas Backup" in names
    assert "Subprocessor" not in names
    assert doc.doc_type == "Subprocessor Register"


def test_docx_extraction_reads_paragraphs():
    from docx import Document

    d = Document()
    d.add_heading("Access Control Policy", level=1)
    d.add_paragraph("Multi-factor authentication is required for remote access only.")
    buf = io.BytesIO()
    d.save(buf)
    doc = extract_document("access_control_policy.docx", buf.getvalue())
    assert doc.doc_type == "Access Control Policy"
    assert any(c.topic == "MFA" for c in doc.claims)


def test_scanned_pdf_without_text_is_flagged():
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.showPage()
    c.save()
    doc = extract_document("scan.pdf", buf.getvalue())
    assert any("OCR" in w or "text layer" in w for w in doc.warnings)
