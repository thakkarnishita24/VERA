"""SQLAlchemy ORM models for VERA."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    industry: Mapped[str] = mapped_column(String(120), default="")
    service_description: Mapped[str] = mapped_column(Text, default="")
    criticality: Mapped[str] = mapped_column(String(20), default="Medium")  # Critical/High/Medium/Low
    data_access_level: Mapped[str] = mapped_column(String(40), default="None")
    processes_personal_data: Mapped[bool] = mapped_column(Boolean, default=False)
    processes_financial_data: Mapped[bool] = mapped_column(Boolean, default=False)
    processes_confidential_data: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_name: Mapped[str] = mapped_column(String(120), default="")
    contact_email: Mapped[str] = mapped_column(String(200), default="")
    country: Mapped[str] = mapped_column(String(80), default="")
    cloud_provider: Mapped[str] = mapped_column(String(80), default="")
    business_owner: Mapped[str] = mapped_column(String(120), default="")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)

    documents: Mapped[list["Document"]] = relationship(back_populates="vendor", cascade="all, delete-orphan")
    assessments: Mapped[list["Assessment"]] = relationship(back_populates="vendor", cascade="all, delete-orphan")
    subprocessors: Mapped[list["Subprocessor"]] = relationship(back_populates="vendor", cascade="all, delete-orphan")
    findings: Mapped[list["Finding"]] = relationship(back_populates="vendor", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    doc_type: Mapped[str] = mapped_column(String(80), default="Other")
    title: Mapped[str] = mapped_column(String(300), default="")
    sha256: Mapped[str] = mapped_column(String(64), default="")
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    publication_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    reporting_period: Mapped[str] = mapped_column(String(120), default="")
    uploaded_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)

    vendor: Mapped[Vendor] = relationship(back_populates="documents")
    sections: Mapped[list["DocumentSection"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    claims: Mapped[list["Claim"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class DocumentSection(Base):
    """A page or text section of a document. Used for source references and retrieval."""
    __tablename__ = "document_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    ref: Mapped[str] = mapped_column(String(60))  # e.g. "Page 3" or "Section 2"
    text: Mapped[str] = mapped_column(Text)

    document: Mapped[Document] = relationship(back_populates="sections")


class Claim(Base):
    """A security claim extracted from a vendor document, always linked to its source."""
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    control_id: Mapped[str] = mapped_column(String(20), default="")
    topic: Mapped[str] = mapped_column(String(60), default="")  # e.g. "MFA", "Encryption"
    statement: Mapped[str] = mapped_column(Text)
    source_ref: Mapped[str] = mapped_column(String(60), default="")
    scope: Mapped[str] = mapped_column(String(300), default="")

    document: Mapped[Document] = relationship(back_populates="claims")


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    assessed_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    inherent_score: Mapped[float] = mapped_column(Float)
    inherent_category: Mapped[str] = mapped_column(String(20))
    control_effectiveness: Mapped[str] = mapped_column(String(40))
    residual_score: Mapped[float] = mapped_column(Float)
    residual_category: Mapped[str] = mapped_column(String(20))
    evidence_reliability: Mapped[float] = mapped_column(Float)
    evidence_reliability_label: Mapped[str] = mapped_column(String(20))
    confidence: Mapped[float] = mapped_column(Float)
    breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    results_json: Mapped[str] = mapped_column(Text, default="{}")
    engine_label: Mapped[str] = mapped_column(String(120), default="")

    vendor: Mapped[Vendor] = relationship(back_populates="assessments")


class Subprocessor(Base):
    __tablename__ = "subprocessors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    service_provided: Mapped[str] = mapped_column(Text, default="")
    data_handled: Mapped[str] = mapped_column(Text, default="")
    hosting_country: Mapped[str] = mapped_column(String(80), default="")
    criticality: Mapped[str] = mapped_column(String(20), default="Unknown")
    parent_vendor: Mapped[str] = mapped_column(String(200), default="")
    security_info_provided: Mapped[bool] = mapped_column(Boolean, default=False)
    disclosed_in_document: Mapped[str] = mapped_column(String(300), default="")
    source_ref: Mapped[str] = mapped_column(String(60), default="")

    vendor: Mapped[Vendor] = relationship(back_populates="subprocessors")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))  # contradiction / potential_inconsistency / evidence_gap / ...
    severity: Mapped[str] = mapped_column(String(20), default="Medium")
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str] = mapped_column(Text, default="")
    source_a: Mapped[str] = mapped_column(String(300), default="")
    source_b: Mapped[str] = mapped_column(String(300), default="")
    clarification_question: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="Open")  # Open / Resolved
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)

    vendor: Mapped[Vendor] = relationship(back_populates="findings")


class Questionnaire(Base):
    __tablename__ = "questionnaire_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    related_control: Mapped[str] = mapped_column(String(20), default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20), default="Medium")
    expected_evidence: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="Pending")  # Pending / Received / Resolved
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    action: Mapped[str] = mapped_column(String(80))
    vendor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")
