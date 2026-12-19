"""Document intelligence: safe parsing of PDF, DOCX, TXT and CSV vendor documents.

Design rules:
- Uploaded content is untrusted data. It is parsed as text and never executed or
  passed to an AI system as instructions.
- Every extracted claim keeps its source reference (e.g. "Page 3" or "Section 2").
- Missing information stays missing. Dates and fields are left empty rather than guessed.
- OCR is not performed. Scanned PDFs with no text layer are flagged as needing OCR.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = (".pdf", ".docx", ".txt", ".csv")
MAX_CSV_ROWS = 5000

# Topic keywords used to tag control-related claim sentences.
CLAIM_TOPICS: dict[str, tuple[str, ...]] = {
    "MFA": ("multi-factor", "multifactor", "mfa", "two-factor", "2fa"),
    "Encryption": ("encrypt", "aes-", "tls", "encryption at rest", "in transit"),
    "Access control": ("access control", "least privilege", "least-privilege", "access review", "role-based"),
    "Privileged access": ("privileged", "administrator account", "admin account"),
    "Incident response": ("incident response", "incident", "breach notification", "security incident"),
    "Business continuity": ("business continuity", "disaster recovery", "rto", "rpo", "failover"),
    "Logging": ("audit log", "logging", "log retention", "logs are retained"),
    "Monitoring": ("monitoring", "siem", "alert"),
    "Vulnerability": ("vulnerability", "penetration test", "patch"),
    "Subprocessor": ("subprocessor", "sub-processor", "third-party provider", "fourth party"),
    "Backup": ("backup", "restore"),
    "Training": ("training", "awareness"),
    "Policy": ("policy", "policies", "procedure"),
}

DOC_TYPE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("SOC 2 Report", ("soc 2", "soc2", "trust services criteria", "service auditor")),
    ("ISO Certificate", ("certificate of registration", "iso/iec 27001", "iso 27001", "certificate no")),
    ("Subprocessor Register", ("subprocessor register", "sub-processor list", "subprocessor list")),
    ("Incident Response Policy", ("incident response policy", "incident response plan")),
    ("Business Continuity Policy", ("business continuity",)),
    ("Access Control Policy", ("access control policy",)),
    ("Information Security Policy", ("information security policy",)),
    ("Security Questionnaire", ("security questionnaire", "questionnaire")),
)

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DATE_TEXT = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})\b", re.I)
PUB_LABEL = re.compile(r"(issued|issue date|published|publication date|date of issue|effective date|date)\s*[:\-]?\s*", re.I)
EXP_LABEL = re.compile(r"(expir\w*|valid until|valid to|expires on|renewal due|next review)\s*[:\-]?\s*", re.I)
PERIOD = re.compile(r"(reporting period|audit period|observation period)\s*[:\-]?\s*([^\n]{5,120})", re.I)
SUBPROC_LINE = re.compile(r"^\s*[-*|]?\s*([A-Z][\w&.\- ]{2,60}?)\s*[|,:\-]\s*(.{3,200})$")


class DocumentError(ValueError):
    """Raised when an upload is rejected or cannot be parsed."""


@dataclass
class ExtractedClaim:
    topic: str
    statement: str
    source_ref: str


@dataclass
class ExtractedDocument:
    filename: str
    doc_type: str
    title: str
    sha256: str
    page_count: int
    sections: list[tuple[str, str]]
    publication_date: dt.date | None
    expiry_date: dt.date | None
    reporting_period: str
    claims: list[ExtractedClaim] = field(default_factory=list)
    subprocessor_rows: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    extraction_fields: dict = field(default_factory=dict)


# ---------- validation ----------

def validate_upload(filename: str, data: bytes, max_bytes: int) -> str:
    """Validate extension, size and basic file signature. Returns the lower-case extension."""
    if not filename:
        raise DocumentError("A file name is required.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentError(f"Unsupported file type '{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}")
    if not data:
        raise DocumentError("The uploaded file is empty.")
    if len(data) > max_bytes:
        raise DocumentError(f"File exceeds the {max_bytes // (1024 * 1024)} MB limit.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise DocumentError("File content does not match a PDF signature.")
    if ext == ".docx" and not data.startswith(b"PK"):
        raise DocumentError("File content does not match a DOCX (zip) signature.")
    return ext


def safe_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "document"


# ---------- public API ----------

def extract_document(filename: str, data: bytes) -> ExtractedDocument:
    ext = Path(filename).suffix.lower()
    sha = hashlib.sha256(data).hexdigest()
    warnings: list[str] = []
    if ext == ".pdf":
        sections, page_count = _read_pdf(data, warnings)
    elif ext == ".docx":
        sections, page_count = _read_docx(data), 0
    elif ext == ".csv":
        sections, page_count = _read_csv(data, warnings), 0
    else:
        sections, page_count = _read_txt(data), 0

    full_text = "\n".join(text for _, text in sections)
    if not full_text.strip():
        warnings.append("No extractable text found. The document may be scanned; OCR is not performed in this version.")

    title = _guess_title(sections, filename)
    doc_type = _classify(filename, full_text)
    pub, exp = _find_dates(full_text)
    period = _find_period(full_text)
    claims = _extract_claims(sections)
    subs = _extract_subprocessors(sections) if doc_type == "Subprocessor Register" or "subprocessor" in full_text.lower() else []

    fields = {
        "title": title,
        "doc_type": doc_type,
        "publication_date": pub.isoformat() if pub else None,
        "expiry_date": exp.isoformat() if exp else None,
        "reporting_period": period or None,
        "claim_count": len(claims),
        "subprocessor_count": len(subs),
    }
    return ExtractedDocument(
        filename=Path(filename).name, doc_type=doc_type, title=title, sha256=sha,
        page_count=page_count, sections=sections, publication_date=pub, expiry_date=exp,
        reporting_period=period, claims=claims, subprocessor_rows=subs, warnings=warnings,
        extraction_fields=fields,
    )


# ---------- readers ----------

def _read_pdf(data: bytes, warnings: list[str]) -> tuple[list[tuple[str, str]], int]:
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("PyMuPDF is not installed.") from exc
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentError(f"Could not open PDF: {exc}") from exc
    if doc.needs_pass:
        doc.close()
        raise DocumentError("Password-protected PDFs are not supported.")
    sections: list[tuple[str, str]] = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        if text:
            sections.append((f"Page {i}", text))
    count = doc.page_count
    doc.close()
    if count and not sections:
        warnings.append("PDF has no text layer on any page (likely scanned).")
    return sections, count


def _read_docx(data: bytes) -> list[tuple[str, str]]:
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("python-docx is not installed.") from exc
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:
        raise DocumentError(f"Could not open DOCX: {exc}") from exc
    sections: list[tuple[str, str]] = []
    current_ref, buf = "Section 1", []
    section_no = 1
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if style.startswith("heading"):
            if buf:
                sections.append((current_ref, "\n".join(buf)))
                buf = []
            section_no += 1
            current_ref = f"Section {section_no}: {text[:60]}"
        else:
            buf.append(text)
    if buf:
        sections.append((current_ref, "\n".join(buf)))
    for t_index, table in enumerate(doc.tables, start=1):
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        if rows:
            sections.append((f"Table {t_index}", "\n".join(rows)))
    return sections


def _read_txt(data: bytes) -> list[tuple[str, str]]:
    text = data.decode("utf-8", errors="replace")
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
    return [(f"Section {i}", c) for i, c in enumerate(chunks, start=1)]


def _read_csv(data: bytes, warnings: list[str]) -> list[tuple[str, str]]:
    text = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = []
    for i, row in enumerate(reader):
        if i >= MAX_CSV_ROWS:
            warnings.append(f"CSV truncated to {MAX_CSV_ROWS} rows.")
            break
        rows.append(" | ".join(cell.strip() for cell in row))
    return [("Table 1", "\n".join(rows))] if rows else []


# ---------- analysis helpers ----------

def _guess_title(sections: list[tuple[str, str]], filename: str) -> str:
    for _, text in sections:
        for line in text.splitlines():
            line = line.strip()
            if 4 <= len(line) <= 150:
                return line
    return Path(filename).stem


def _classify(filename: str, text: str) -> str:
    normalised_name = re.sub(r"[_\-]+", " ", Path(filename).stem)
    haystack = f"{normalised_name}\n{text[:4000]}".lower()
    for doc_type, keywords in DOC_TYPE_RULES:
        if any(k in haystack for k in keywords):
            return doc_type
    return "Other"


def _parse_date(text: str) -> dt.date | None:
    m = DATE_ISO.search(text)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = DATE_TEXT.search(text)
    if m:
        try:
            return dt.date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
        except ValueError:
            return None
    return None


def _find_dates(text: str) -> tuple[dt.date | None, dt.date | None]:
    """Only dates that sit next to an explicit label are used. Nothing is guessed."""
    pub = exp = None
    for line in text.splitlines():
        m_pub = PUB_LABEL.search(line)
        m_exp = EXP_LABEL.search(line)
        if pub is None and m_pub and not m_exp:
            pub = _parse_date(line[m_pub.end():])
        if exp is None and m_exp:
            exp = _parse_date(line[m_exp.end():])
    return pub, exp


def _find_period(text: str) -> str:
    m = PERIOD.search(text)
    return m.group(2).strip() if m else ""


def _extract_claims(sections: list[tuple[str, str]]) -> list[ExtractedClaim]:
    claims: list[ExtractedClaim] = []
    seen = set()
    for ref, text in sections:
        for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
            s = sentence.strip()
            if len(s) < 20:
                continue
            low = s.lower()
            for topic, keywords in CLAIM_TOPICS.items():
                if any(k in low for k in keywords):
                    key = (topic, s[:120])
                    if key in seen:
                        continue
                    seen.add(key)
                    claims.append(ExtractedClaim(topic=topic, statement=s[:600], source_ref=ref))
    return claims


def _extract_subprocessors(sections: list[tuple[str, str]]) -> list[dict]:
    rows: list[dict] = []
    for ref, text in sections:
        if "subprocessor" not in text.lower() and "sub-processor" not in text.lower() and "Table" not in ref:
            continue
        for line in text.splitlines():
            if "|" not in line:  # only table-style rows are treated as register entries, never prose
                continue
            m = SUBPROC_LINE.match(line)
            if not m:
                continue
            name, rest = m.group(1).strip(), m.group(2).strip()
            if name.lower() in ("name", "vendor", "subprocessor", "sub-processor") or "service" in name.lower():
                continue  # header row
            country = ""
            cm = re.search(r"\b(United States|USA|Ireland|Germany|India|Singapore|Netherlands|United Kingdom|Canada|Australia|Japan|France)\b", rest)
            if cm:
                country = cm.group(1)
            rows.append({
                "name": name,
                "service_provided": rest[:200],
                "data_handled": "",
                "hosting_country": country,
                "criticality": "Unknown",
                "parent_vendor": "",
                "security_info_provided": "soc 2" in rest.lower() or "iso" in rest.lower(),
                "disclosed_in_document": ref,
                "source_ref": ref,
            })
    return rows
