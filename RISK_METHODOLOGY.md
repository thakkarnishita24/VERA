# VERA Risk Methodology

This document describes exactly how VERA calculates each score. All arithmetic is performed in Python (`modules/risk_engine/calculator.py`). No language model sets or changes a number.

## 1. Inherent risk (1–5)

Six factors are each scored 1–5:

| Factor | Weight | How it is scored |
|---|---|---|
| Data sensitivity | 0.25 | 1, plus 2 for personal data, 1 for financial data, 1 for confidential data. Capped at 5. |
| Business criticality | 0.25 | Critical 5, High 4, Medium 3, Low 2 |
| System access | 0.15 | None 1, Read-only 2, Limited 3, Standard 4, Privileged 5, Admin 5 |
| Regulatory exposure | 0.15 | 4 if personal data, 3 if financial data only, 2 otherwise |
| Operational dependency | 0.10 | 1 + (number of subprocessors ÷ 2, rounded down) + (number of critical or high subprocessors). Capped at 5. |
| Geographic exposure | 0.10 | 2 if the vendor's country is a home country (India by default) or not stated, otherwise 3 |

Inherent risk = Σ (weight × factor score). Weights must sum to 1.0, and the engine raises an error if they do not.

Category thresholds: Critical ≥ 4.25, High ≥ 3.50, Medium ≥ 2.50, Low ≥ 1.00.

## 2. Control effectiveness

Each assessed control status maps to an effectiveness value:

| Evidence status | Effectiveness | Value |
|---|---|---|
| Verified support | Effective | 1.0 |
| Partially supported | Partially effective | 0.5 |
| Unsupported, Conflicting evidence | Ineffective | 0.0 |
| Outdated evidence, Insufficient information | Not assessed (excluded) | — |

The ratio is the mean value across assessed controls. Ratio ≥ 0.75 is Effective, ≥ 0.40 is Partially effective, otherwise Ineffective. If no control is assessed, the result is Not assessed.

## 3. Residual risk

Residual = Inherent × (1 − credit), floored at 1.00.

| Effectiveness | Credit |
|---|---|
| Effective | 0.60 |
| Partially effective | 0.30 |
| Ineffective | 0.00 |
| Not assessed | 0.00 |

The credit is a configuration choice, not an industry-calibrated constant. Review it against your own policy.

## 4. Evidence reliability (reported separately)

Reliability is the mean evidence quality across controls, on a 0–100 scale.

Evidence quality for each control = 100 × Σ(dimension score × weight) ÷ 5, using these dimension weights:

| Dimension | Weight |
|---|---|
| Completeness | 0.25 |
| Recency | 0.20 |
| Relevance | 0.20 |
| Scope alignment | 0.20 |
| Traceability | 0.15 |

Reliability labels: High ≥ 75, Medium ≥ 50, Low below 50.

**Reliability never changes residual risk.** A vendor with excellent evidence and high inherent risk still has a high residual score when controls are weak. The two are reported side by side so that a reviewer can see both.

## 5. Confidence in assessment

Confidence is calculated per control from the status and quality score, then averaged. It is capped for Conflicting, Outdated and Unsupported statuses, and set to 0.20 for Insufficient information. It is reported separately from the risk scores.

## 6. Worked example (synthetic, Vendor A profile)

Inputs: Critical criticality, Privileged access, personal and confidential data, India, 3 subprocessors with 1 critical.

- Sensitivity = 1 + 2 (personal) + 1 (confidential) = 4
- Criticality = 5; access = 5; regulatory = 4 (personal data); geography = 2 (home country); dependency = 1 + 1 + 1 = 3
- Inherent = 0.25×4 + 0.25×5 + 0.15×5 + 0.15×4 + 0.10×3 + 0.10×2 = **4.10 (High)**
- If every assessed control is Verified support, effectiveness = Effective, credit = 0.60
- Residual = 4.10 × 0.40 = **1.64 (Low)**
- If the controls are mostly Unsupported, effectiveness = Ineffective, credit = 0, and residual stays at **4.10 (High)**

Each run stores these steps in the assessment record and shows them in the UI under "How every score was calculated".

## 7. Limitations

- The factor scales, weights, thresholds and credit values are documented defaults. They are not calibrated against loss data.
- Factor scores are coarse. A single data-type flag can move a factor by a full point.
- Control effectiveness is inferred from documentary evidence only. It is not a test of operating effectiveness.
