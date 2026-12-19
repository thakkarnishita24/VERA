# VERA System Architecture

## Layers

| Layer | Folder | Responsibility |
|---|---|---|
| UI | `app.py` | Streamlit pages and navigation. Calls services only; no analysis logic. |
| Services | `modules/vendor_management/service.py` | Intake and the end-to-end assessment pipeline. Coordinates the modules below. |
| Document processing | `modules/document_intelligence/` | Validation, safe parsing, dates, classification, claims and subprocessor rows. |
| Evidence scoring | `modules/evidence_analysis/` | Five-dimension scoring and status per control. |
| Contradictions | `modules/contradiction_detection/` | Cross-document rules. Confirmed contradictions vs potential inconsistencies. |
| Fourth party | `modules/fourth_party_risk/` | Flags and the dependency map. |
| Risk scoring | `modules/risk_engine/` | Deterministic inherent, effectiveness, residual, reliability. |
| Questionnaire | `modules/questionnaire/` | Follow-up questions from gaps and findings. |
| Monitoring | `modules/monitoring/` | Expiry, reassessment due dates, change and new-risk detection. |
| Reporting | `modules/reporting/` | PDF (ReportLab), CSV, and the report bundle builder. |
| AI | `ai/` | Providers, prompt templates, Pydantic schemas. |
| Database | `database/` | SQLAlchemy models and a single repository class. The UI never writes raw SQL. |
| Frameworks | `frameworks/` | Control library and framework lists. |
| Configuration | `config/` | Environment-based settings. No secrets in code. |
| Sample data | `sample_data/` | Generator for the synthetic vendors and documents. |

## Data model

- `vendors` 1—n `documents` 1—n `document_sections` (page or section text)
- `documents` 1—n `claims` (topic, statement, `source_ref`)
- `vendors` 1—n `assessments` (scores, breakdown JSON, results JSON)
- `vendors` 1—n `subprocessors`, `findings`, `questionnaire_items`
- `audit_log` records every important action with a timestamp and vendor ID

Assessment results and breakdowns are stored as JSON, so a past assessment can be re-read exactly as it was calculated, even after the rules change.

## Assessment pipeline

```
upload -> validate (type, size, signature) -> extract (pages, dates, claims, subprocessors)
       -> store document, sections, claims, audit entry
run assessment:
  load documents, claims and subprocessors
  -> contradiction detection (findings)
  -> evidence evaluation per control (statuses, quality, explanations)
  -> fourth-party analysis (flags)
  -> risk calculation (Python only)
  -> findings and questionnaire regenerated (resolved findings keep their status by title)
  -> AI narrative (demo or provider, labelled)
  -> assessment saved + audit entry
```

## Security controls

- Upload allow-list (PDF, DOCX, TXT, CSV), size limit, and file-signature checks for PDF and DOCX.
- Filenames are sanitised before storage, and each file is stored under a hash prefix in a per-vendor folder.
- Documents are parsed as data. The parser never executes macros, scripts or embedded content.
- Password-protected PDFs are rejected.
- CSV parsing is row-capped (5,000 rows).
- AI inputs are structured results only, never raw document text.
- API keys come only from environment variables.

## Error handling and logging

- Domain errors (`DocumentError`, `ValueError`) are shown to the user as messages.
- Database transactions roll back on any exception and are logged.
- AI failures fall back to the labelled demo narrative and are logged.
- Standard `logging` is configured in `app.py`.

## Known architectural limits

- SQLite is single-writer. It suits a single assessor or small team, not concurrent multi-user writes.
- The Streamlit session model is single-process. Scheduled checks run on load, not on a timer.
- Claims are matched by topic keywords. A richer model would need a retrieval index (for example ChromaDB), which is not included.
