"""AI providers with retry handling, JSON validation and a clearly labelled demo engine.

- DemoEngine: deterministic template. It is labelled as DEMO everywhere it is shown and is
  never presented as genuine AI output.
- AnthropicProvider: Claude API via the Anthropic SDK (needs ANTHROPIC_API_KEY).
- GeminiProvider: optional Google Generative AI integration (needs GOOGLE_API_KEY).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from prompts import SYSTEM_RULES, render_summary_prompt
from schemas import AssessmentSummary, parse_model
from config.settings import Settings, get_settings

log = logging.getLogger(__name__)

DEMO_LABEL = "DEMO ENGINE (deterministic template, not AI-generated)"


@dataclass
class NarrativeResult:
    summary: AssessmentSummary
    engine_label: str
    is_ai_generated: bool
    note: str = ""


class DemoEngine:
    label = DEMO_LABEL

    def summarise(self, context: dict) -> AssessmentSummary:
        obs = [
            f"Residual risk is {context['residual_category']} ({context['residual_score']}) "
            f"from an inherent score of {context['inherent_score']}.",
            f"Control effectiveness is assessed as '{context['control_effectiveness']}'.",
            f"Evidence reliability is {context['evidence_reliability_label']} ({context['evidence_reliability']}/100).",
        ]
        if context.get("open_findings", 0):
            obs.append(f"{context['open_findings']} open finding(s) require follow-up.")
        return AssessmentSummary(
            executive_summary=(
                f"{context['vendor_name']} is assessed at {context['residual_category']} residual risk. "
                f"Evidence reliability is {context['evidence_reliability_label'].lower()}, and the assessment "
                f"rests on {context['status_text']}. Review open findings and outstanding questionnaire items before relying on this result."
            ),
            key_observations=obs,
            confidence=min(0.8, max(0.2, context.get("confidence", 0.5))),
            limitations=["Demo mode uses fixed wording. It does not analyse documents with a language model."],
        )


class AnthropicProvider:
    label_prefix = "Claude API"

    def __init__(self, api_key: str, model: str, max_retries: int = 2):
        import anthropic  # imported lazily so demo mode works without the SDK configured

        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._max_retries = max_retries

    @property
    def label(self) -> str:
        return f"{self.label_prefix} ({self._model})"

    def _call(self, prompt: str) -> str:
        msg = self._client.messages.create(
            model=self._model, max_tokens=900, system=SYSTEM_RULES,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")

    def summarise(self, context: dict) -> AssessmentSummary:
        prompt = render_summary_prompt(**context["prompt_fields"])
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                raw = self._call(prompt)
                return parse_model(AssessmentSummary, raw)  # type: ignore[return-value]
            except ValueError as exc:  # validation failure: retry with a fresh call
                last_error = exc
                log.warning("AI output rejected on attempt %s: %s", attempt + 1, exc)
            except Exception as exc:  # transport/API errors: back off then retry
                last_error = exc
                log.warning("AI call failed on attempt %s: %s", attempt + 1, exc.__class__.__name__)
                time.sleep(min(2 ** attempt, 4))
        raise RuntimeError(f"AI provider failed after retries: {last_error.__class__.__name__}")


class GeminiProvider:
    def __init__(self, api_key: str, model: str, max_retries: int = 2):
        import google.generativeai as genai  # optional dependency

        genai.configure(api_key=api_key)
        self._model = genai.GenerativeModel(model_name=model, system_instruction=SYSTEM_RULES)
        self._max_retries = max_retries
        self.label = f"Google Gemini ({model})"

    def summarise(self, context: dict) -> AssessmentSummary:
        prompt = render_summary_prompt(**context["prompt_fields"])
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                raw = self._model.generate_content(prompt).text or ""
                return parse_model(AssessmentSummary, raw)  # type: ignore[return-value]
            except Exception as exc:
                last_error = exc
                time.sleep(min(2 ** attempt, 4))
        raise RuntimeError(f"AI provider failed after retries: {last_error.__class__.__name__}")


def build_narrator(settings: Settings | None = None):
    """Return (provider) based on settings. Falls back to the demo engine when keys are missing."""
    s = settings or get_settings()
    if s.ai_provider == "anthropic" and s.anthropic_api_key:
        return AnthropicProvider(s.anthropic_api_key, s.anthropic_model, s.ai_max_retries)
    if s.ai_provider == "gemini" and s.google_api_key:
        try:
            return GeminiProvider(s.google_api_key, s.gemini_model, s.ai_max_retries)
        except ImportError:
            log.warning("google-generativeai not installed; using demo engine")
    return DemoEngine()


def narrate(provider, context: dict) -> NarrativeResult:
    """Run the narrator. Any failure falls back to the demo engine and says so."""
    label = getattr(provider, "label", DEMO_LABEL)
    if isinstance(provider, DemoEngine):
        return NarrativeResult(provider.summarise(context), DEMO_LABEL, False)
    try:
        return NarrativeResult(provider.summarise(context), label, True)
    except Exception as exc:
        log.error("Falling back to demo narrative: %s", exc)
        fallback = DemoEngine().summarise(context)
        return NarrativeResult(fallback, DEMO_LABEL, False,
                               note=f"AI provider unavailable ({exc.__class__.__name__}); demo narrative shown instead.")
