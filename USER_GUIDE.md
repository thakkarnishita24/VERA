# VERA User Guide

This guide is for assessors. All sample vendors and documents are fictional.

## 1. Start the application

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

The sidebar shows the AI engine in use. Without an API key it reads **DEMO ENGINE**.

## 2. Load the sample data (first run)

Go to **Settings** and click **Load synthetic sample dataset**. Three vendors appear in the registry, each with its documents already uploaded.

## 3. Add a vendor

1. Go to **Vendor Registry**, open **Add a vendor**.
2. Enter the name (required), criticality, data access level, data types processed, country, cloud provider and owner.
3. Click **Create vendor**. The action is written to the audit log.

To change details later, open **Edit or delete a vendor**. Deleting a vendor also deletes its documents and assessments, so you must tick the confirmation box first.

## 4. Upload evidence

1. Go to **Vendor Assessment** and pick a vendor.
2. Under **Upload evidence**, add one or more PDF, DOCX, TXT or CSV files.
3. Click **Process uploaded files**. Each file is classified, and you see how many claims and subprocessor rows were found.
4. Warnings appear for files with no text (for example scanned PDFs, which need OCR and are not read in this version).

Tip: name files clearly, such as `vendor_soc2_2026.pdf` or `access_control_policy.docx`. Classification uses both the file name and the content.

## 5. Run an assessment

1. Click **Run evidence and risk assessment**.
2. Review the **Risk summary**: inherent risk, control effectiveness, residual risk, evidence reliability and confidence.
3. Expand **How every score was calculated** to see each step.

Reliability is reported separately. A high reliability score does not reduce residual risk, and a low one does not raise it.

## 6. Read the evidence

**Evidence Intelligence** lists each control with its status, quality score and confidence. Expand a control to see:

- the explanation,
- the missing information,
- the supporting document and page or section references.

Status meanings:

| Status | Meaning |
|---|---|
| Verified support | Several dimensions are strong and at least two documents corroborate the control. |
| Partially supported | Some evidence exists, but it is incomplete, self-declared, or only one document supports it. |
| Unsupported | Claims exist, but no authoritative document supports them. |
| Conflicting evidence | A confirmed contradiction affects this control. |
| Outdated evidence | The supporting document has expired or is very old. |
| Insufficient information | No relevant documents or claims were found. |

A certificate or SOC 2 report alone never produces Verified support. It shows that a scope was audited, not that each control works.

## 7. Review contradictions

**Contradiction Analysis** lists the findings.

- **Confirmed contradiction:** two documents make opposing statements about the same scope. Resolve it with the vendor.
- **Potential inconsistency:** statements overlap but differ in scope or wording. Ask the clarification question to find out which is correct.

Each finding shows both sources. Mark it **Resolved** once you have an answer. Resolved status is kept if you re-run the assessment and the same finding appears again.

## 8. Check fourth parties

**Fourth-Party Risk** shows the subprocessor register, a dependency map and the flags:

- **Undisclosed:** a cloud provider is recorded for the vendor but missing from the register.
- **Critical dependency:** a high or critical subprocessor.
- **Concentration:** several dependencies on one parent or one country.
- **Missing security information:** no assurance report recorded.

You can add or correct a subprocessor manually. Manual entries are labelled as such.

## 9. Work the questionnaire

**Questionnaires** lists follow-up questions with the related control, the reason, the priority and the expected evidence. Set each one to Pending, Received or Resolved. Changes are logged.

## 10. Monitor

The **Overview** page shows alerts from checks that run each time the app loads:

- documents that have expired or expire within 60 days,
- assessments that are overdue (Critical vendors every 180 days, High and Medium every 365, Low every 730),
- risk movement between the last two assessments,
- findings that are new since the previous assessment.

These checks only use data stored in VERA. They do not contact vendors.

## 11. Generate reports

1. Go to **Reports** and pick a vendor with an assessment.
2. Click **Generate PDF report**, then **Download PDF**. The report includes the vendor profile, scores, calculation steps, control summary, findings, missing evidence, fourth parties, follow-up questions, AI observations (labelled), your decisions, and source documents with their references.
3. Click **Download control results (CSV)** for a spreadsheet.

## 12. Record your decision

On **Vendor Assessment**, under **Human review**, add a note and click **Approve assessment** or **Reject assessment**. This is written to the audit log and appears in the PDF report.

## 13. Troubleshooting

| Symptom | Fix |
|---|---|
| "File exceeds the 10 MB limit" | Compress the file or raise `VERA_MAX_UPLOAD_MB` in `.env`. |
| "Unsupported file type" | Convert to PDF, DOCX, TXT or CSV. |
| "Password-protected PDFs are not supported" | Remove the password and upload again. |
| No text found, OCR warning | The PDF is scanned. Upload a text-based version. |
| AI note says provider unavailable | Check the API key and network. The demo narrative is shown in the meantime. |
