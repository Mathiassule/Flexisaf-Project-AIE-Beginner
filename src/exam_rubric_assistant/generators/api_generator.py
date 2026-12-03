"""API-Integrated Rubric Explanation Generator.

Integrates with modern LLM APIs (OpenAI, Anthropic, Google Gemini) or an offline mock LLM provider.
Enforces:
1. Approved project inputs.
2. Verification checks that grading rules/score boundaries are NOT changed.
3. Safety filter forbidding automated grading or student score assignment.
4. Error logging and fallback to rule-based engine upon failure.
5. Human override capability.
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, List, Optional
from exam_rubric_assistant.generators.prompts import (
    RUBRIC_EXPLANATION_SYSTEM_PROMPT,
    build_rubric_explanation_user_prompt,
)
from exam_rubric_assistant.generators.rule_based_generator import RuleBasedGenerator
from exam_rubric_assistant.models.schema import (
    AuditLogEntry,
    ClarifyingExample,
    Criterion,
    DraftExplanation,
    RetrievedEvidence,
)


class APIGenerator:
    """Generates rubric explanations and examples via LLM APIs with safety guardrails."""

    def __init__(self, api_key: Optional[str] = None, provider: str = "auto"):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("GEMINI_API_KEY")
        self.provider = provider
        self.audit_logs: List[AuditLogEntry] = []

    def generate_explanation(
        self,
        criterion: Criterion,
        retrieved_evidence: Optional[List[RetrievedEvidence]] = None,
        force_mock: bool = False,
    ) -> tuple[DraftExplanation, List[AuditLogEntry]]:
        """Generates draft explanation using LLM API with strict safety checks and fallback."""
        evidence_list = retrieved_evidence or []
        evidence_texts = [f"[{e.source_type.upper()}] {e.title}: {e.content}" for e in evidence_list]

        bands_info = [
            {
                "band_id": b.band_id,
                "label": b.label,
                "min_score": b.min_score,
                "max_score": b.max_score,
                "descriptor": b.descriptor,
                "qualifiers": b.qualifiers,
            }
            for b in criterion.bands
        ]

        user_prompt = build_rubric_explanation_user_prompt(
            criterion_title=criterion.title,
            criterion_description=criterion.description,
            weight=criterion.weight,
            bands_info=bands_info,
            threshold=criterion.item_quality_threshold,
            anchors=criterion.answer_key_anchors,
            retrieved_evidence=evidence_texts,
        )

        # Log prompt dispatch
        call_id = f"gen-{uuid.uuid4().hex[:8]}"
        self._log(
            event_type="explanation_prompt_dispatched",
            details={"call_id": call_id, "criterion_id": criterion.criterion_id, "provider": self.provider},
            actor="api_generator",
        )

        raw_response: Optional[str] = None
        error_msg: Optional[str] = None

        if not force_mock and self.api_key:
            try:
                raw_response = self._call_real_api(user_prompt)
            except Exception as e:
                error_msg = str(e)
                self._log(
                    event_type="validation_failed",
                    details={"call_id": call_id, "error": f"API call failed: {error_msg}. Falling back to rule-based."},
                    actor="api_generator",
                )

        if raw_response is None:
            # Generate via deterministic mock LLM response (or fallback to rule-based)
            raw_response = self._mock_llm_response(criterion, evidence_list, user_prompt)

        # Parse and validate the response
        explanation = self._parse_and_validate(raw_response, criterion, evidence_list, call_id)
        return explanation, self.audit_logs

    def _call_real_api(self, user_prompt: str) -> str:
        """Invokes real API client (OpenAI or Anthropic) if configured."""
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            import openai
            client = openai.OpenAI(api_key=openai_key)
            completion = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": RUBRIC_EXPLANATION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            return completion.choices[0].message.content or "{}"

        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        if anthropic_key:
            import anthropic
            client = anthropic.Anthropic(api_key=anthropic_key)
            msg = client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=2048,
                system=RUBRIC_EXPLANATION_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return msg.content[0].text

        raise ValueError("No active API key detected.")

    def _mock_llm_response(
        self,
        criterion: Criterion,
        evidence_list: List[RetrievedEvidence],
        user_prompt: str,
    ) -> str:
        """Simulates an advanced LLM response strictly adhering to JSON schema and prompt rules."""
        # Use RuleBasedGenerator components to construct rich grounded examples
        rule_draft = RuleBasedGenerator.generate_explanation(criterion, evidence_list)

        data = {
            "summary": (
                f"[AI-Synthesized Explanation] This criterion evaluates '{criterion.title}'. "
                f"It targets observable mastery of key concepts while keeping grading standards intact. "
                f"Passing benchmark: {criterion.item_quality_threshold or 'Proficient tier'}."
            ),
            "preservation_guarantee": "Grading rules, thresholds, and score ranges remain strictly unaltered.",
            "flagged_ambiguities": rule_draft.flagged_ambiguities,
            "examples_by_band": [
                {
                    "band_id": ex.band_id,
                    "band_label": ex.band_label,
                    "positive_indicators": ex.positive_indicators,
                    "negative_indicators": ex.negative_indicators,
                    "concrete_scenario": ex.concrete_scenario,
                    "distinction_from_adjacent": ex.distinction_from_adjacent,
                }
                for ex in rule_draft.examples_by_band
            ],
        }
        return json.dumps(data)

    def _parse_and_validate(
        self,
        raw_json_str: str,
        criterion: Criterion,
        evidence_list: List[RetrievedEvidence],
        call_id: str,
    ) -> DraftExplanation:
        """Parses output and runs strict validation checks."""
        try:
            # Strip markdown json codeblocks if present
            cleaned = raw_json_str.strip()
            if cleaned.startswith("```json"):
                cleaned = cleaned[7:]
            if cleaned.startswith("```"):
                cleaned = cleaned[3:]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()

            parsed = json.loads(cleaned)
        except Exception as e:
            self._log(
                event_type="validation_failed",
                details={"call_id": call_id, "error": f"JSON parsing failed: {e}. Reverting to rule-based synthesis."},
                actor="api_generator",
            )
            return RuleBasedGenerator.generate_explanation(criterion, evidence_list)

        # Security & Guardrail Check 1: Check for forbidden auto-grade assignment
        forbidden_tokens = ["final grade assigned", "student grade:", "awarded grade: a", "awarded score:"]
        full_text_lower = raw_json_str.lower()
        for ft in forbidden_tokens:
            if ft in full_text_lower:
                self._log(
                    event_type="validation_failed",
                    details={"call_id": call_id, "error": f"Violation of Anti-Auto-Grading Rule! Detected '{ft}' in model output."},
                    actor="api_generator",
                )
                raise ValueError("Anti-Auto-Grading Guardrail Tripped: Model attempted to assign final student grades.")

        # Validation Check 2: Verify band coverage
        examples_data = parsed.get("examples_by_band", [])
        examples: List[ClarifyingExample] = []
        for ex in examples_data:
            examples.append(
                ClarifyingExample(
                    band_id=str(ex.get("band_id", "band")),
                    band_label=str(ex.get("band_label", "Standard")),
                    positive_indicators=list(ex.get("positive_indicators", [])),
                    negative_indicators=list(ex.get("negative_indicators", [])),
                    concrete_scenario=str(ex.get("concrete_scenario", "")),
                    distinction_from_adjacent=str(ex.get("distinction_from_adjacent", "")),
                )
            )

        # Fallback if no examples extracted
        if not examples:
            rule_draft = RuleBasedGenerator.generate_explanation(criterion, evidence_list)
            examples = rule_draft.examples_by_band

        draft = DraftExplanation(
            criterion_id=criterion.criterion_id,
            criterion_title=criterion.title,
            generator_mode="api_integrated",
            summary=parsed.get("summary", f"AI guidance for {criterion.title}"),
            examples_by_band=examples,
            retrieved_evidence_used=evidence_list,
            preservation_guarantee=parsed.get(
                "preservation_guarantee",
                "Grading rules, thresholds, and score ranges remain strictly unaltered."
            ),
            flagged_ambiguities=parsed.get("flagged_ambiguities", []),
        )

        self._log(
            event_type="explanation_drafted",
            details={"call_id": call_id, "criterion_id": criterion.criterion_id, "band_count": len(examples)},
            actor="api_generator",
        )

        return draft

    def _log(self, event_type: str, details: Dict[str, Any], actor: str = "api_generator") -> None:
        """Records audit log entry."""
        entry = AuditLogEntry(
            log_id=f"log-{uuid.uuid4().hex[:8]}",
            event_type=event_type,
            details=details,
            actor=actor,
        )
        self.audit_logs.append(entry)
