# VERA: Vendor Evidence & Risk Analyst

An AI-assisted Third-Party Risk Management (TPRM) platform built with Streamlit. VERA checks whether a vendor's security claims are backed by the evidence they submitted, and it reports where documents disagree, where evidence is outdated, and where it does not cover the control being claimed.

> **Synthetic data only.** Every vendor, person, certificate and document in the sample dataset is fictional and marked SYNTHETIC. VERA does not verify certificates externally.

## Project overview

Most TPRM tools collect questionnaire answers and stop there. VERA's focus is **evidence intelligence**. For each control it asks five questions:

| Dimension | Question |
|---|---|
| Completeness | Is enough of the expected evidence present? |
| Recency | Is the document current, or has it expired? |
| Relevance | Do the claims come from documents that address the control? |
| Scope alignment | Does the audit or certificate scope cover the vendor's service? |
| Traceability | Can each claim be traced to a page or section? |

## Problem statement

Vendor security reviews are slow and easy to fool. A certificate on file is taken as proof that every control is in place. A questionnaire answer is accepted even when the policy beside it says something different. Expired reports stay in the file for months. Subprocessors that are never listed still process data. VERA exists to make those gaps visible, traceable and auditable.

## Unique contribution

- **Evidence status, not a pass/fail.** Each control gets one of six statuses (Verified support, Partially supported, Unsupported, Conflicting evidence, Outdated evidence, Insufficient information).
- **Attestations are never over-read.** An ISO certificate or SOC 2 report is never enough on its own to verify a control, and a single policy document is never enough to verify one either. Verification requires corroboration from at least two documents.
- **Contradictions are separated from gaps.** Confirmed contradictions are opposing statements about the same scope. Potential inconsistencies are overlapping statements with different scopes that need clarification. Different scopes alone are never called contradictions.
- **Transparent risk maths.** Python computes every number, and the breakdown shows each step. Evidence reliability is reported separately and never changes the residual score.
- **AI is optional and bounded.** Without an API key the app runs in a clearly labelled deterministic demo mode. When a key is set, the model writes narrative only, from structured results, and its output must pass schema validation.

## Features

- **Vendor management:** create, edit and delete vendors, with criticality, data types, contacts, country, cloud provider and owner.
- **Document intelligence:** upload PDF, DOCX, TXT and CSV files, with size and signature checks. Extracts title, type, publication and expiry dates, reporting periods, claims, and subprocessor tables. Every claim keeps its page or section reference. Missing dates are left empty, never guessed.
- **Evidence intelligence:** scores each control on five dimensions and assigns a status, with missing information, supporting references, an explanation and a confidence level.
- **Contradiction analysis:** MFA scope, encryption, log retention and notification-timeline checks, each with severity and a suggested clarification question.
- **Fourth-party risk:** subprocessor register, undisclosed cloud providers, critical dependencies, concentration, missing assurance, and an interactive dependency map.
- **Risk engine:** inherent risk from six weighted factors (1–5 scale), control effectiveness, residual risk with a documented credit formula, evidence reliability and confidence.
- **Questionnaire:** vendor-specific follow-up questions with related control, reason, priority and expected evidence. Each question is marked Pending, Received or Resolved.
- **Monitoring:** document expiry, overdue reassessment, change detection between assessments, and newly introduced risks. Checks run each time the app loads.
- **Reporting:** a PDF report with all required sections, a CSV export of control results, and an audit log of uploads, assessments, findings and approvals.
- **Control library:** 32 controls across ISO/IEC 27001:2022, NIST CSF 2.0, SOC 2 TSC, GDPR and India's DPDP Act 2023, with framework mappings listed only where there is a real topical overlap.

##Tool Screenshots
<img width="1866" height="892" alt="1" src="https://github.com/user-attachments/assets/a3ed9314-0c8f-4197-a6df-c57967946f75" />
<img width="1886" height="827" alt="2" src="https://github.com/user-attachments/assets/85f56999-8d94-4e2c-aced-cbd46ef95340" />
<img width="1862" height="847" alt="3" src="https://github.com/user-attachments/assets/0b800642-c971-476a-9f85-b9bd65a77840" />
<img width="1876" height="837" alt="4" src="https://github.com/user-attachments/assets/c16d15db-440f-4519-87bd-7306d5300728" />
<img width="1840" height="815" alt="5" src="https://github.com/user-attachments/assets/fcff1c25-b6a8-460b-8dc7-98fff3bfe0e4" />
<img width="1840" height="792" alt="6" src="https://github.com/user-attachments/assets/68cffc30-bc5a-4451-b36a-89467d7f151b" />
<img width="1856" height="860" alt="7" src="https://github.com/user-attachments/assets/5b2c9db5-7942-45fb-94bb-1aee5bd10766" />

## Architecture diagram

```mermaid
flowchart LR
    UI[app.py Streamlit UI] --> SVC[vendor_management/service.py]
    SVC --> DOC[document_intelligence<br/>extractor]
    SVC --> EV[evidence_analysis<br/>evidence scoring]
    SVC --> CD[contradiction_detection]
    SVC --> FP[fourth_party_risk]
    SVC --> RISK[risk_engine<br/>deterministic maths]
    SVC --> Q[questionnaire]
    SVC --> AI[ai/providers<br/>demo / Claude / Gemini]
    UI --> MON[monitoring]
    UI --> REP[reporting<br/>PDF / CSV]
    SVC --> DB[(SQLite via<br/>SQLAlchemy)]
    REP --> DB
    MON --> DB
    EV --> FW[frameworks<br/>control library]
```

See `SYSTEM_ARCHITECTURE.md` for detail.

## Technology stack

Python 3.11+, Streamlit, SQLite with SQLAlchemy 2, PyMuPDF, python-docx, Plotly, ReportLab, Pydantic, Anthropic SDK (optional), Google Generative AI SDK (optional), pytest.

## Installation

### Windows setup (PowerShell)

```powershell
cd path\to\VERA
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

If PowerShell blocks activation, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### macOS / Linux

```bash
cd VERA
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Environment variable configuration

Set these in `.env`. Never commit `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `VERA_AI_PROVIDER` | `demo` | `demo`, `anthropic` or `gemini` |
| `ANTHROPIC_API_KEY` | empty | Claude API key (used only when provider is `anthropic`) |
| `VERA_ANTHROPIC_MODEL` | `claude-sonnet-5-5` | Claude model name |
| `GOOGLE_API_KEY` | empty | Gemini key (optional) |
| `VERA_DB_PATH` | `data/vera.db` | SQLite database location |
| `VERA_MAX_UPLOAD_MB` | `10` | Upload size limit |

## How to run the application

```powershell
streamlit run app.py
```

Open the URL Streamlit prints (usually http://localhost:8501).

## How to use the sample vendors

1. Open **Settings** and click **Load synthetic sample dataset**. This creates three fictional vendors and their documents.
2. Open **Vendor Assessment**, choose a vendor and click **Run evidence and risk assessment**.
3. Review **Evidence Intelligence** for control-level statuses, and **Contradiction Analysis** for the cross-document findings.
4. Open **Fourth-Party Risk** for the dependency map and flags, and **Questionnaires** for the follow-up items.
5. Open **Reports** to download the PDF and the CSV.

| Vendor | Scenario built in |
|---|---|
| A: Northwind Cloud Hosting (cloud hosting) | Questionnaire says MFA applies to all privileged accounts; access control policy says remote access only. Encryption claim has no policy evidence. |
| B: Lumen HR Suite (HR SaaS) | Cloud provider missing from the subprocessor register. No incident response policy. Business continuity policy expired. Log retention 90 days versus 365 days. |
| C: Ledgerpay Payments (payment processing) | SOC 2-style report expired. ISO certificate scope covers corporate IT, not payment processing. Encryption contradiction. Customer notification 24 hours versus 72 hours. |

## How to configure the Claude API

1. Create a key in the Anthropic console (never paste it into source code).
2. In `.env` set `VERA_AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=<your key>`.
3. Restart Streamlit. The sidebar and assessment page show which engine produced the narrative.

The model receives structured results only (scores, statuses, finding titles). It never receives raw vendor document text, which limits prompt-injection exposure. If the API fails, VERA falls back to the labelled demo narrative and says so.

## How to generate reports

1. Run an assessment for the vendor.
2. Open **Reports**, choose the vendor and click **Generate PDF report**. Files are saved to `generated_reports/`.
3. Use **Download control results (CSV)** for a spreadsheet-friendly export.

## Risk scoring methodology

Summary (full detail in `RISK_METHODOLOGY.md`):

- Inherent risk = weighted average of six factors on a 1–5 scale (data sensitivity 25%, business criticality 25%, system access 15%, regulatory exposure 15%, operational dependency 10%, geographic exposure 10%).
- Control effectiveness is the mean of assessed controls, mapped to Effective, Partially effective or Ineffective.
- Residual risk = inherent × (1 − credit), where credit is 0.60 for Effective, 0.30 for Partially effective, and 0 otherwise. Residual is floored at 1.0.
- Evidence reliability is the mean evidence quality (0–100), reported separately.

## Running the tests

```powershell
pytest
```

The suite covers vendor CRUD and persistence, document extraction, evidence scoring, contradiction detection, risk calculation, control mapping, questionnaire generation, PDF generation, monitoring, AI output validation, and an end-to-end run on the sample dataset. Synthetic fixtures are generated in code, and test files are written to temporary folders.

## Limitations

- **OCR is not performed.** Scanned PDFs with no text layer are flagged, not read.
- **Claim extraction is rule-based.** Keyword and sentence rules find claims in this version. The AI schema for LLM-based claim extraction is defined, but it is not wired into the pipeline.
- **No vector retrieval.** ChromaDB is not used. Claims are linked to their sources through SQLite and matched by topic.
- **No live vendor monitoring.** Monitoring checks run on load against stored data only. Nothing contacts a vendor or external feed.
- **Certificates are not verified externally.** VERA reads what is in the document and does not check a certification body's register.
- **Rule-based contradiction detection** covers MFA scope, encryption, log retention and notification timelines. It will not find every inconsistency, and it can miss contradictions phrased in unusual ways.
- **Risk weights and thresholds are configuration choices**, not industry-calibrated values. Review them before relying on the output.
- **Not tested in every environment.** The test suite should be run on your machine before you rely on it.

## Future enhancements

- Wire LLM-based claim extraction through the existing schema, with source-grounded validation.
- Add OCR (for example Tesseract) for scanned documents.
- Add ChromaDB retrieval for large document sets.
- Connect to certification body registers and external threat feeds, with clear labels on what is live.
- Role-based access control and multi-user review workflows.
- Richer PDF charts and per-control evidence snippets.

## Documentation

- `SYSTEM_ARCHITECTURE.md`: module design and data flow
- `RISK_METHODOLOGY.md`: scoring formulas and worked example
- `AI_DESIGN.md`: AI use, guardrails and prompt-injection defences
- `USER_GUIDE.md`: step-by-step workflows for assessors
