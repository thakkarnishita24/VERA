"""Deterministic, transparent risk engine.

The LLM never produces these numbers. Every value is computed here and the full
breakdown is returned so it can be shown and audited.

Scales: factor scores 1-5. Inherent risk is a weighted average on 1-5.
Control effectiveness is mapped to a credit between 0 and 1 and applied to inherent risk:

    residual = inherent * (1 - credit[effectiveness])
    credit: Effective 0.60, Partially effective 0.30, Ineffective 0.00, Not assessed 0.00

Residual is floored at 1.0. Evidence reliability is reported separately and never changes
the residual score. Confidence is also separate.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

DEFAULT_CONFIG = {
    "inherent_weights": {
        "data_sensitivity": 0.25,
        "business_criticality": 0.25,
        "system_access": 0.15,
        "regulatory_exposure": 0.15,
        "operational_dependency": 0.10,
        "geographic_exposure": 0.10,
    },
    "control_credit": {
        "Effective": 0.60,
        "Partially effective": 0.30,
        "Ineffective": 0.00,
        "Not assessed": 0.00,
    },
    # Lower bound of each category on the 1-5 scale, checked in descending order.
    "category_thresholds": [("Critical", 4.25), ("High", 3.5), ("Medium", 2.5), ("Low", 1.0)],
    "effectiveness_thresholds": {"Effective": 0.75, "Partially effective": 0.40},
    "reliability_thresholds": [("High", 75.0), ("Medium", 50.0), ("Low", 0.0)],
    "home_countries": ["India"],
}

CRITICALITY_SCORE = {"Critical": 5, "High": 4, "Medium": 3, "Low": 2}
ACCESS_SCORE = {"None": 1, "Read-only": 2, "Limited": 3, "Standard": 4, "Privileged": 5, "Admin": 5}
EFFECTIVE_STATUS_MAP = {
    "Verified support": "Effective",
    "Partially supported": "Partially effective",
    "Unsupported": "Ineffective",
    "Conflicting evidence": "Ineffective",
    "Outdated evidence": "Not assessed",
    "Insufficient information": "Not assessed",
}


@dataclass
class VendorRiskInput:
    criticality: str
    data_access_level: str
    processes_personal_data: bool
    processes_financial_data: bool
    processes_confidential_data: bool
    country: str
    subprocessor_count: int
    critical_subprocessor_count: int
    cloud_provider: str = ""


@dataclass
class RiskResult:
    factors: dict
    weights: dict
    inherent_score: float
    inherent_category: str
    control_effectiveness: str
    effectiveness_ratio: float | None
    credit: float
    residual_score: float
    residual_category: str
    evidence_reliability: float
    evidence_reliability_label: str
    confidence: float
    assessed_controls: int
    total_controls: int
    steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _category(score: float, thresholds) -> str:
    for label, lower in thresholds:
        if score >= lower:
            return label
    return thresholds[-1][0]


def score_factors(v: VendorRiskInput, config: dict = DEFAULT_CONFIG) -> dict:
    sensitivity = 1 + (2 if v.processes_personal_data else 0) + (1 if v.processes_financial_data else 0) + (1 if v.processes_confidential_data else 0)
    sensitivity = min(5, sensitivity)
    criticality = CRITICALITY_SCORE.get(v.criticality, 3)
    access = ACCESS_SCORE.get(v.data_access_level, 3)
    regulatory = 2
    if v.processes_personal_data or v.processes_financial_data:
        regulatory = 4 if v.processes_personal_data else 3
    geo = 2 if (v.country or "") in config["home_countries"] or not v.country else 3
    dependency = min(5, 1 + v.subprocessor_count // 2 + v.critical_subprocessor_count)
    return {
        "data_sensitivity": sensitivity,
        "business_criticality": criticality,
        "system_access": access,
        "regulatory_exposure": regulatory,
        "operational_dependency": dependency,
        "geographic_exposure": geo,
    }


def calculate(v: VendorRiskInput, control_statuses: dict[str, str], evidence_quality: list[float],
              confidence: float, config: dict = DEFAULT_CONFIG) -> RiskResult:
    """control_statuses: control_id -> evidence status string. evidence_quality: per-control 0-100 scores."""
    steps: list[str] = []
    factors = score_factors(v, config)
    weights = config["inherent_weights"]
    total_w = sum(weights.values())
    if abs(total_w - 1.0) > 1e-6:
        raise ValueError("Inherent risk weights must sum to 1.0")

    inherent = 0.0
    for name, score in factors.items():
        contribution = weights[name] * score
        inherent += contribution
        steps.append(f"{name}: score {score} x weight {weights[name]:.2f} = {contribution:.3f}")
    inherent = round(inherent, 2)
    inherent_cat = _category(inherent, config["category_thresholds"])
    steps.append(f"Inherent risk = sum of weighted factors = {inherent:.2f} -> {inherent_cat}")

    effectiveness_values = []
    for status in control_statuses.values():
        mapped = EFFECTIVE_STATUS_MAP.get(status, "Not assessed")
        if mapped != "Not assessed":
            effectiveness_values.append({"Effective": 1.0, "Partially effective": 0.5, "Ineffective": 0.0}[mapped])
    assessed = len(effectiveness_values)
    total = len(control_statuses)
    if assessed == 0:
        effectiveness, ratio = "Not assessed", None
        steps.append("Control effectiveness: no controls with usable evidence -> Not assessed")
    else:
        ratio = round(sum(effectiveness_values) / assessed, 3)
        thr = config["effectiveness_thresholds"]
        if ratio >= thr["Effective"]:
            effectiveness = "Effective"
        elif ratio >= thr["Partially effective"]:
            effectiveness = "Partially effective"
        else:
            effectiveness = "Ineffective"
        steps.append(f"Control effectiveness ratio = mean of {assessed} assessed controls = {ratio:.3f} -> {effectiveness}")

    credit = config["control_credit"][effectiveness]
    residual = max(1.0, round(inherent * (1 - credit), 2))
    residual_cat = _category(residual, config["category_thresholds"])
    steps.append(f"Residual risk = inherent {inherent:.2f} x (1 - credit {credit:.2f}) = {residual:.2f} -> {residual_cat}")

    reliability = round(sum(evidence_quality) / len(evidence_quality), 1) if evidence_quality else 0.0
    reliability_label = _category(reliability, config["reliability_thresholds"])
    steps.append(f"Evidence reliability = mean evidence quality = {reliability:.1f}/100 -> {reliability_label} (reported separately; does not change residual)")

    return RiskResult(
        factors=factors, weights=dict(weights), inherent_score=inherent, inherent_category=inherent_cat,
        control_effectiveness=effectiveness, effectiveness_ratio=ratio, credit=credit,
        residual_score=residual, residual_category=residual_cat,
        evidence_reliability=reliability, evidence_reliability_label=reliability_label,
        confidence=round(confidence, 2), assessed_controls=assessed, total_controls=total, steps=steps,
    )
