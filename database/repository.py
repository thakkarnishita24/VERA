"""Database engine and data-access functions. The UI and modules call these, never raw SQL."""
from __future__ import annotations

import datetime as dt
import json
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from database.models import Assessment, AuditLog, Base, Claim, Document, DocumentSection, Finding, Questionnaire, Subprocessor, Vendor

log = logging.getLogger(__name__)
CRITICALITIES = ("Critical", "High", "Medium", "Low")


class Repository:
    def __init__(self, db_path: Path | str):
        db_path = Path(db_path)
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{db_path}"
        else:
            url = "sqlite://"
        self.engine: Engine = create_engine(url, future=True)
        Base.metadata.create_all(self.engine)
        self._Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Iterator[Session]:
        s = self._Session()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            log.exception("Database transaction failed")
            raise
        finally:
            s.close()

    # ----- audit -----
    def audit(self, s: Session, action: str, vendor_id: int | None = None, detail: str = "") -> None:
        s.add(AuditLog(action=action, vendor_id=vendor_id, detail=detail))

    # ----- vendors -----
    def create_vendor(self, **fields) -> Vendor:
        crit = fields.get("criticality", "Medium")
        if crit not in CRITICALITIES:
            raise ValueError(f"criticality must be one of {CRITICALITIES}")
        name = (fields.get("name") or "").strip()
        if not name:
            raise ValueError("Vendor name is required")
        fields["name"] = name
        with self.session() as s:
            if s.scalar(select(Vendor).where(Vendor.name == name)):
                raise ValueError(f"A vendor named '{name}' already exists")
            v = Vendor(**fields)
            s.add(v)
            s.flush()
            self.audit(s, "vendor_created", v.id, name)
            s.refresh(v)
            return v

    def update_vendor(self, vendor_id: int, **fields) -> Vendor:
        if "criticality" in fields and fields["criticality"] not in CRITICALITIES:
            raise ValueError(f"criticality must be one of {CRITICALITIES}")
        with self.session() as s:
            v = s.get(Vendor, vendor_id)
            if v is None:
                raise ValueError("Vendor not found")
            for k, val in fields.items():
                setattr(v, k, val)
            self.audit(s, "vendor_updated", vendor_id, ", ".join(sorted(fields)))
            return v

    def delete_vendor(self, vendor_id: int) -> None:
        with self.session() as s:
            v = s.get(Vendor, vendor_id)
            if v is None:
                return
            name = v.name
            for d in v.documents:
                Path(d.stored_path).unlink(missing_ok=True)
            s.delete(v)
            self.audit(s, "vendor_deleted", None, name)

    def list_vendors(self) -> list[Vendor]:
        with self.session() as s:
            return list(s.scalars(select(Vendor).order_by(Vendor.name)))

    def get_vendor(self, vendor_id: int) -> Vendor | None:
        with self.session() as s:
            return s.get(Vendor, vendor_id)

    # ----- documents -----
    def add_document(self, vendor_id: int, meta: dict, sections: list[tuple[str, str]], claims: list[dict]) -> Document:
        with self.session() as s:
            doc = Document(vendor_id=vendor_id, **meta)
            s.add(doc)
            s.flush()
            for ref, text in sections:
                s.add(DocumentSection(document_id=doc.id, ref=ref, text=text))
            for c in claims:
                s.add(Claim(document_id=doc.id, **c))
            self.audit(s, "document_uploaded", vendor_id, f"{meta.get('filename')} ({len(claims)} claims)")
            s.refresh(doc)
            return doc

    def list_documents(self, vendor_id: int) -> list[Document]:
        with self.session() as s:
            return list(s.scalars(select(Document).where(Document.vendor_id == vendor_id).order_by(Document.id)))

    def all_documents(self) -> list[Document]:
        with self.session() as s:
            return list(s.scalars(select(Document).order_by(Document.id)))

    def get_document_sections(self, document_id: int) -> list[DocumentSection]:
        with self.session() as s:
            return list(s.scalars(select(DocumentSection).where(DocumentSection.document_id == document_id).order_by(DocumentSection.id)))

    def list_claims(self, vendor_id: int) -> list[Claim]:
        with self.session() as s:
            q = select(Claim).join(Document).where(Document.vendor_id == vendor_id).order_by(Claim.id)
            return list(s.scalars(q))

    def delete_document(self, document_id: int) -> None:
        with self.session() as s:
            d = s.get(Document, document_id)
            if d:
                Path(d.stored_path).unlink(missing_ok=True)
                vid = d.vendor_id
                s.delete(d)
                self.audit(s, "document_deleted", vid, d.filename)

    # ----- subprocessors -----
    def replace_subprocessors(self, vendor_id: int, rows: list[dict]) -> None:
        with self.session() as s:
            for old in s.scalars(select(Subprocessor).where(Subprocessor.vendor_id == vendor_id)):
                s.delete(old)
            for r in rows:
                s.add(Subprocessor(vendor_id=vendor_id, **r))
            self.audit(s, "fourth_party_updated", vendor_id, f"{len(rows)} subprocessors")

    def list_subprocessors(self, vendor_id: int) -> list[Subprocessor]:
        with self.session() as s:
            return list(s.scalars(select(Subprocessor).where(Subprocessor.vendor_id == vendor_id).order_by(Subprocessor.name)))

    # ----- findings -----
    def replace_findings(self, vendor_id: int, rows: list[dict]) -> None:
        """Replace AI/rule-generated findings but keep the status of previously resolved ones by title."""
        with self.session() as s:
            resolved_titles = {f.title for f in s.scalars(select(Finding).where(Finding.vendor_id == vendor_id, Finding.status == "Resolved"))}
            for old in s.scalars(select(Finding).where(Finding.vendor_id == vendor_id)):
                s.delete(old)
            for r in rows:
                status = "Resolved" if r["title"] in resolved_titles else "Open"
                s.add(Finding(vendor_id=vendor_id, status=status, **r))
            self.audit(s, "findings_generated", vendor_id, f"{len(rows)} findings")

    def list_findings(self, vendor_id: int | None = None) -> list[Finding]:
        with self.session() as s:
            q = select(Finding).order_by(Finding.id)
            if vendor_id is not None:
                q = q.where(Finding.vendor_id == vendor_id)
            return list(s.scalars(q))

    def set_finding_status(self, finding_id: int, status: str) -> None:
        with self.session() as s:
            f = s.get(Finding, finding_id)
            if f:
                f.status = status
                self.audit(s, "finding_status_changed", f.vendor_id, f"{f.title} -> {status}")

    # ----- questionnaire -----
    def replace_questionnaire(self, vendor_id: int, rows: list[dict]) -> None:
        with self.session() as s:
            for old in s.scalars(select(Questionnaire).where(Questionnaire.vendor_id == vendor_id)):
                s.delete(old)
            for r in rows:
                s.add(Questionnaire(vendor_id=vendor_id, **r))
            self.audit(s, "questionnaire_generated", vendor_id, f"{len(rows)} questions")

    def list_questionnaire(self, vendor_id: int) -> list[Questionnaire]:
        with self.session() as s:
            return list(s.scalars(select(Questionnaire).where(Questionnaire.vendor_id == vendor_id).order_by(Questionnaire.id)))

    def set_questionnaire_status(self, item_id: int, status: str) -> None:
        if status not in ("Pending", "Received", "Resolved"):
            raise ValueError("Invalid status")
        with self.session() as s:
            q = s.get(Questionnaire, item_id)
            if q:
                q.status = status
                self.audit(s, "questionnaire_status_changed", q.vendor_id, f"item {item_id} -> {status}")

    # ----- assessments -----
    def save_assessment(self, vendor_id: int, values: dict, breakdown: dict, results: dict) -> Assessment:
        with self.session() as s:
            a = Assessment(
                vendor_id=vendor_id,
                breakdown_json=json.dumps(breakdown, default=str),
                results_json=json.dumps(results, default=str),
                **values,
            )
            s.add(a)
            s.flush()
            self.audit(s, "assessment_saved", vendor_id, f"residual={values['residual_score']} {values['residual_category']}")
            s.refresh(a)
            return a

    def list_assessments(self, vendor_id: int | None = None) -> list[Assessment]:
        with self.session() as s:
            q = select(Assessment).order_by(Assessment.assessed_at, Assessment.id)
            if vendor_id is not None:
                q = q.where(Assessment.vendor_id == vendor_id)
            return list(s.scalars(q))

    def latest_assessment(self, vendor_id: int) -> Assessment | None:
        items = self.list_assessments(vendor_id)
        return items[-1] if items else None

    # ----- audit log -----
    def list_audit(self, limit: int = 200) -> list[AuditLog]:
        with self.session() as s:
            return list(s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)))

    def log_action(self, action: str, vendor_id: int | None = None, detail: str = "") -> None:
        with self.session() as s:
            self.audit(s, action, vendor_id, detail)


def utc_today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()
