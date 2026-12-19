"""Validated JSON schemas for AI outputs. Anything that fails validation is rejected."""
from __future__ import annotations

from pydantic import BaseModel, Field, ValidationError, field_validator


class AssessmentSummary(BaseModel):
    executive_summary: str = Field(min_length=20, max_length=1200)
    key_observations: list[str] = Field(min_length=1, max_length=8)
    confidence: float = Field(ge=0.0, le=1.0)
    limitations: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("key_observations", "limitations")
    @classmethod
    def _strip(cls, values: list[str]) -> list[str]:
        return [v.strip()[:400] for v in values if v and v.strip()]


class ClaimExtraction(BaseModel):
    """Optional AI-assisted claim extraction. Every claim must cite a source reference."""
    topic: str = Field(min_length=2, max_length=60)
    statement: str = Field(min_length=5, max_length=600)
    source_ref: str = Field(min_length=1, max_length=60)


class ClaimExtractionList(BaseModel):
    claims: list[ClaimExtraction] = Field(default_factory=list, max_length=200)


def parse_model(model: type[BaseModel], raw: str) -> BaseModel:
    """Parse and validate a JSON string. Strips code fences if present."""
    import json

    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        return model.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(f"AI output failed validation: {exc.__class__.__name__}") from exc
